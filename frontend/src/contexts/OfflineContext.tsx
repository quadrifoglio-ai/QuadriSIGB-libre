/**
 * Prêt de secours : context React.
 * Détecte la perte de réseau, stocke les prêts localement, replay au retour.
 * Zéro overhead en fonctionnement normal (pas de sync, pas de ping, pas de cache).
 */
import { createContext, useContext, useState, useEffect, useCallback, useRef, ReactNode } from 'react'
import type { PretSecours } from '../lib/offlineDb'
import { replayPretsSecours } from '../lib/offlineSync'

interface OfflineCtx {
  isOnline: boolean
  pendingCount: number
  conflicts: PretSecours[]
  replayStatus: 'idle' | 'replaying' | 'done'
  replayResult: { done: number; conflicts: number; rapportId?: number } | null
  refresh: () => void
  replayNow: () => void
  acknowledgeConflict: (id: number) => void
  dismissReplayResult: () => void
}

const Ctx = createContext<OfflineCtx | null>(null)

export function OfflineProvider({ children }: { children: ReactNode }) {
  const [isOnline, setIsOnline] = useState(navigator.onLine)
  const [pendingCount, setPendingCount] = useState(0)
  const [conflicts, setConflicts] = useState<PretSecours[]>([])
  const [replayStatus, setReplayStatus] = useState<'idle' | 'replaying' | 'done'>('idle')
  const [replayResult, setReplayResult] = useState<{ done: number; conflicts: number; rapportId?: number } | null>(null)
  const wasOnline = useRef(navigator.onLine)

  const refresh = useCallback(async () => {
    try {
      const { countPending, getPretsConflicts } = await import('../lib/offlineDb')
      const [count, conf] = await Promise.all([countPending(), getPretsConflicts()])
      setPendingCount(count)
      setConflicts(conf)
    } catch { /* IndexedDB pas prêt, on ignore */ }
  }, [])

  // Rejeu des prêts de secours en attente. Réutilisé par : retour réseau,
  // démarrage de l'application (après un reboot réseau déjà présent) et bouton manuel.
  const replaying = useRef(false)
  const replayNow = useCallback(async () => {
    if (replaying.current || !navigator.onLine) return
    const { countPending } = await import('../lib/offlineDb')
    if ((await countPending()) === 0) return
    replaying.current = true
    setReplayStatus('replaying')
    try {
      const result = await replayPretsSecours()
      setReplayResult({ done: result.done, conflicts: result.conflicts, rapportId: result.rapportId })
      setReplayStatus('done')
    } catch {
      setReplayStatus('idle')
    } finally {
      replaying.current = false
      await refresh()
    }
  }, [refresh])

  // Détection réseau : événements natifs seulement, zéro ping
  useEffect(() => {
    const goOnline = () => setIsOnline(true)
    const goOffline = () => setIsOnline(false)
    window.addEventListener('online', goOnline)
    window.addEventListener('offline', goOffline)
    return () => {
      window.removeEventListener('online', goOnline)
      window.removeEventListener('offline', goOffline)
    }
  }, [])

  // Offline → Online : rejeu automatique
  useEffect(() => {
    if (isOnline && !wasOnline.current) replayNow()
    wasOnline.current = isOnline
  }, [isOnline, replayNow])

  // Au montage : compter, demander un stockage persistant (anti-éviction), et
  // rejouer si le réseau est présent et des prêts sont en attente (cas reboot en ligne).
  useEffect(() => {
    ;(async () => {
      try { await navigator.storage?.persist?.() } catch { /* non supporté */ }
      await refresh()
      if (navigator.onLine) await replayNow()
    })()
  }, [refresh, replayNow])

  const acknowledgeConflict = useCallback(async (id: number) => {
    const { updatePretSecours } = await import('../lib/offlineDb')
    await updatePretSecours(id, { status: 'done' })
    const { cleanupDone } = await import('../lib/offlineDb')
    await cleanupDone()
    await refresh()
  }, [refresh])

  const dismissReplayResult = useCallback(() => {
    setReplayResult(null)
    setReplayStatus('idle')
  }, [])

  return (
    <Ctx.Provider value={{
      isOnline, pendingCount, conflicts, replayStatus, replayResult,
      refresh, replayNow, acknowledgeConflict, dismissReplayResult,
    }}>
      {children}
    </Ctx.Provider>
  )
}

export function useOffline() {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useOffline must be used within OfflineProvider')
  return ctx
}
