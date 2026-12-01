import { useState, useEffect, useRef, useCallback } from 'react'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  Bus, WifiOff, Wifi, RefreshCw, CheckCircle2, AlertTriangle,
  Search, ArrowUpRight, ArrowDownLeft, User, BookOpen, Clock,
  Loader2, Database, XCircle,
} from 'lucide-react'
import { useSite } from '../contexts/SiteContext'
import { useOffline } from '../contexts/OfflineContext'
import { syncBibliobusData, replayBibliobusQueue, type SyncResult } from '../lib/bibliobusSync'
import {
  searchUsagersBibliobus, getUsagerByIdBibliobus,
  getExemplaireByCodeBarresBibliobus,
  getPretsUsagerBibliobus, countPretsEnCoursBibliobus,
  getBibliobusSyncMeta, countCachedUsagers, countCachedExemplaires,
  countCachedPrets, addBibliobusOp, getBibliobusPending,
  getBibliobusConflicts, countBibliobusPending,
  updateExemplaireBibliobus, addPretCacheBibliobus, deletePretCacheBibliobus,
  getPretByExemplaireBibliobus, updateBibliobusOp,
  type CachedUsager, type CachedExemplaire, type CachedPret,
  type BibliobusPendingOp,
} from '../lib/offlineDb'
import { dateFr } from '../lib/format'

// ── Types ────────────────────────────────────────────────────────────────────

interface OnlineUsager {
  id: number; nom: string; prenom?: string; numero: string
  date_expiration?: string; actif: boolean
  type_abonnement?: { nom: string; quota_pret: number; duree_pret_jours?: number }
}

interface OnlinePret {
  id: number; exemplaire_id: number; usager_id: number
  date_pret: string; date_retour_prevue?: string; statut: string
  code_barres?: string; cote?: string; titre: string
  nb_prolongations: number
}

// ── ID synthetique negatif ───────────────────────────────────────────────────

let nextSyntheticId = -1
function nextOfflineId(): number {
  return nextSyntheticId--
}

// ── Helpers ──────────────────────────────────────────────────────────────────

function addDays(date: Date, days: number): string {
  const d = new Date(date)
  d.setDate(d.getDate() + days)
  return d.toISOString().slice(0, 10)
}

function todayStr(): string {
  return new Date().toISOString().slice(0, 10)
}

// ── Composant principal ──────────────────────────────────────────────────────

export default function Bibliobus() {
  const { isOnline } = useOffline()
  const { siteActif } = useSite()
  const siteId = siteActif?.id ?? 1

  // Sync state
  const [syncing, setSyncing] = useState(false)
  const [syncResult, setSyncResult] = useState<SyncResult | null>(null)
  const [lastSync, setLastSync] = useState<string | null>(null)
  const [cachedCounts, setCachedCounts] = useState({ usagers: 0, exemplaires: 0, prets: 0 })

  // Circulation state
  const [mode, setMode] = useState<'pret' | 'retour'>('pret')
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState<(CachedUsager | OnlineUsager)[]>([])
  const [selectedUsager, setSelectedUsager] = useState<(CachedUsager & { _online?: boolean }) | null>(null)
  const [usagerPrets, setUsagerPrets] = useState<(CachedPret | OnlinePret)[]>([])
  const [codeBarres, setCodeBarres] = useState('')
  const [message, setMessage] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)
  const [searching, setSearching] = useState(false)

  // Queue state
  const [pendingOps, setPendingOps] = useState<BibliobusPendingOp[]>([])
  const [conflictOps, setConflictOps] = useState<BibliobusPendingOp[]>([])
  const [pendingCount, setPendingCount] = useState(0)

  // Replay state
  const [replaying, setReplaying] = useState(false)
  const [replayResult, setReplayResult] = useState<{ done: number; conflicts: number } | null>(null)

  const searchRef = useRef<HTMLInputElement>(null)
  const barcodeRef = useRef<HTMLInputElement>(null)
  const prevOnline = useRef(isOnline)

  // ── Load cached counts + last sync ──────────────────────────────────────

  const refreshCounts = useCallback(async () => {
    const [u, e, p, ls, pc] = await Promise.all([
      countCachedUsagers(), countCachedExemplaires(), countCachedPrets(),
      getBibliobusSyncMeta('last_sync'),
      countBibliobusPending(),
    ])
    setCachedCounts({ usagers: u, exemplaires: e, prets: p })
    setLastSync(ls ?? null)
    setPendingCount(pc)
  }, [])

  const refreshQueue = useCallback(async () => {
    const [pend, conf, count] = await Promise.all([
      getBibliobusPending(), getBibliobusConflicts(), countBibliobusPending(),
    ])
    setPendingOps(pend)
    setConflictOps(conf)
    setPendingCount(count)
  }, [])

  useEffect(() => { refreshCounts(); refreshQueue() }, [refreshCounts, refreshQueue])

  // ── Auto-replay on reconnect ────────────────────────────────────────────

  useEffect(() => {
    if (isOnline && !prevOnline.current) {
      ;(async () => {
        const count = await countBibliobusPending()
        if (count > 0) {
          setReplaying(true)
          const result = await replayBibliobusQueue()
          setReplayResult({ done: result.done, conflicts: result.conflicts })
          setReplaying(false)
          await refreshQueue()
          await refreshCounts()
          // Re-sync fresh data
          await handleSync()
        }
      })()
    }
    prevOnline.current = isOnline
  }, [isOnline]) // eslint-disable-line react-hooks/exhaustive-deps

  // ── Sync ────────────────────────────────────────────────────────────────

  async function handleSync() {
    setSyncing(true)
    setSyncResult(null)
    const result = await syncBibliobusData()
    setSyncResult(result)
    setSyncing(false)
    await refreshCounts()
  }

  // ── User search ─────────────────────────────────────────────────────────

  useEffect(() => {
    const q = searchQuery.trim()
    if (q.length < 2) { setSearchResults([]); return }

    const timer = setTimeout(async () => {
      setSearching(true)
      try {
        if (isOnline) {
          const { data } = await axios.get('/api/usagers', { params: { q, limit: 10 } })
          setSearchResults(data.items ?? data)
        } else {
          const results = await searchUsagersBibliobus(q)
          setSearchResults(results)
        }
      } catch {
        // Fallback to IndexedDB
        const results = await searchUsagersBibliobus(q)
        setSearchResults(results)
      }
      setSearching(false)
    }, 200)
    return () => clearTimeout(timer)
  }, [searchQuery, isOnline])

  async function selectUsager(u: any) {
    setSelectedUsager(u)
    setSearchQuery('')
    setSearchResults([])
    setMessage(null)

    // Load prets
    try {
      if (isOnline) {
        const { data } = await axios.get(`/api/circulation/prets/usager/${u.id}`)
        setUsagerPrets(data)
      } else {
        const prets = await getPretsUsagerBibliobus(u.id)
        setUsagerPrets(prets)
      }
    } catch {
      const prets = await getPretsUsagerBibliobus(u.id)
      setUsagerPrets(prets)
    }

    setTimeout(() => barcodeRef.current?.focus(), 100)
  }

  function clearUsager() {
    setSelectedUsager(null)
    setUsagerPrets([])
    setCodeBarres('')
    setMessage(null)
    setTimeout(() => searchRef.current?.focus(), 100)
  }

  // ── Flash message ──────────────────────────────────────────────────────

  function flash(type: 'ok' | 'err', text: string) {
    setMessage({ type, text })
    setTimeout(() => setMessage(null), 6000)
  }

  // ── Pret ────────────────────────────────────────────────────────────────

  async function handlePret() {
    const cb = codeBarres.trim()
    if (!cb || !selectedUsager) return

    if (isOnline) {
      // Online: API directe
      try {
        await axios.post('/api/circulation/pret', {
          code_barres: cb,
          usager_id: selectedUsager.id,
          site_pret_id: siteId,
        })
        flash('ok', `Pret enregistre : ${cb}`)
        setCodeBarres('')
        // Reload prets
        const { data } = await axios.get(`/api/circulation/prets/usager/${selectedUsager.id}`)
        setUsagerPrets(data)
        barcodeRef.current?.focus()
      } catch (e: any) {
        flash('err', e.response?.data?.detail || 'Erreur lors du pret')
      }
      return
    }

    // Offline: validation locale + IndexedDB
    const exemplaire = await getExemplaireByCodeBarresBibliobus(cb)
    if (!exemplaire) {
      flash('err', `Exemplaire inconnu : ${cb}`)
      setCodeBarres('')
      barcodeRef.current?.focus()
      return
    }

    if (exemplaire.statut !== 'disponible') {
      flash('err', `Exemplaire non disponible (statut: ${exemplaire.statut})`)
      setCodeBarres('')
      barcodeRef.current?.focus()
      return
    }

    if (!exemplaire.pret_possible) {
      flash('err', 'Cet exemplaire n\'est pas autorise au pret')
      setCodeBarres('')
      barcodeRef.current?.focus()
      return
    }

    // Verifier usager actif
    const usagerActif = selectedUsager.actif === true || selectedUsager.actif === 1
    if (!usagerActif) {
      flash('err', 'Usager inactif')
      setCodeBarres('')
      barcodeRef.current?.focus()
      return
    }

    // Verifier date expiration
    if (selectedUsager.date_expiration && selectedUsager.date_expiration < todayStr()) {
      flash('err', `Abonnement expiré le ${dateFr(selectedUsager.date_expiration)}`)
      setCodeBarres('')
      barcodeRef.current?.focus()
      return
    }

    // Calculer date retour prevue (duree par defaut: 21 jours)
    let dureePret = 21
    try {
      const typesJson = await getBibliobusSyncMeta('types_abonnement')
      if (typesJson && selectedUsager.type_abonnement_id) {
        const types = JSON.parse(typesJson)
        const typeAbo = types.find((t: any) => t.id === selectedUsager.type_abonnement_id)
        if (typeAbo?.duree_pret_jours) dureePret = typeAbo.duree_pret_jours
      }
    } catch { /* default 21 */ }

    const dateRetourPrevue = addDays(new Date(), dureePret)
    const pretLocalId = nextOfflineId()

    // Ajouter le pret au cache local
    const newPret: CachedPret = {
      id: pretLocalId,
      exemplaire_id: exemplaire.id,
      usager_id: selectedUsager.id,
      date_pret: todayStr(),
      date_retour_prevue: dateRetourPrevue,
      statut: 'en_cours',
      nb_prolongations: 0,
      site_pret_id: siteId,
      code_barres: cb,
      cote: exemplaire.cote,
      type_doc: exemplaire.type_doc,
    }
    await addPretCacheBibliobus(newPret)

    // Mettre a jour le statut de l'exemplaire
    await updateExemplaireBibliobus(exemplaire.id, { statut: 'en_pret' })

    // Ajouter a la queue
    await addBibliobusOp({
      type: 'pret',
      usager_id: selectedUsager.id,
      usager_numero: selectedUsager.numero,
      usager_nom: `${selectedUsager.prenom ?? ''} ${selectedUsager.nom}`.trim(),
      code_barres: cb,
      titre: exemplaire.titre,
      site_id: siteId,
      timestamp: new Date().toISOString(),
      status: 'pending',
      date_retour_prevue: dateRetourPrevue,
      pret_local_id: pretLocalId,
    })

    flash('ok', `Pret enregistre (hors-ligne) : ${exemplaire.titre ?? cb}`)
    setCodeBarres('')
    // Reload prets from cache
    const prets = await getPretsUsagerBibliobus(selectedUsager.id)
    setUsagerPrets(prets)
    await refreshQueue()
    barcodeRef.current?.focus()
  }

  // ── Retour ──────────────────────────────────────────────────────────────

  async function handleRetour() {
    const cb = codeBarres.trim()
    if (!cb) return

    if (isOnline) {
      try {
        const { data } = await axios.post('/api/circulation/retour', {
          code_barres: cb,
          site_retour_id: siteId,
        })
        flash('ok', `Retour enregistre : ${data.titre ?? cb}`)
        setCodeBarres('')
        // Reload prets si usager selectionne
        if (selectedUsager) {
          const { data: prets } = await axios.get(`/api/circulation/prets/usager/${selectedUsager.id}`)
          setUsagerPrets(prets)
        }
        barcodeRef.current?.focus()
      } catch (e: any) {
        flash('err', e.response?.data?.detail || 'Erreur lors du retour')
      }
      return
    }

    // Offline: chercher le pret dans le cache
    const exemplaire = await getExemplaireByCodeBarresBibliobus(cb)
    if (!exemplaire) {
      flash('err', `Exemplaire inconnu : ${cb}`)
      setCodeBarres('')
      barcodeRef.current?.focus()
      return
    }

    const pretEnCours = await getPretByExemplaireBibliobus(exemplaire.id)
    if (!pretEnCours) {
      flash('err', `Aucun pret en cours pour cet exemplaire`)
      setCodeBarres('')
      barcodeRef.current?.focus()
      return
    }

    // Supprimer le pret du cache local
    await deletePretCacheBibliobus(pretEnCours.id)

    // Remettre l'exemplaire en disponible
    await updateExemplaireBibliobus(exemplaire.id, { statut: 'disponible' })

    // Ajouter a la queue
    await addBibliobusOp({
      type: 'retour',
      usager_id: pretEnCours.usager_id,
      code_barres: cb,
      titre: exemplaire.titre,
      site_id: siteId,
      timestamp: new Date().toISOString(),
      status: 'pending',
    })

    flash('ok', `Retour enregistre (hors-ligne) : ${exemplaire.titre ?? cb}`)
    setCodeBarres('')
    // Reload prets si usager selectionne
    if (selectedUsager) {
      const prets = await getPretsUsagerBibliobus(selectedUsager.id)
      setUsagerPrets(prets)
    }
    await refreshQueue()
    barcodeRef.current?.focus()
  }

  // ── Barcode handler ─────────────────────────────────────────────────────

  function handleBarcodeKey(e: React.KeyboardEvent) {
    if (e.key === 'Enter') {
      e.preventDefault()
      if (mode === 'pret') handlePret()
      else handleRetour()
    }
  }

  // ── Acknowledge conflict ────────────────────────────────────────────────

  async function ackConflict(id: number) {
    await updateBibliobusOp(id, { status: 'done' })
    const { cleanupBibliobusDone } = await import('../lib/offlineDb')
    await cleanupBibliobusDone()
    await refreshQueue()
  }

  // ── Render ──────────────────────────────────────────────────────────────

  return (
    <div className="flex flex-col h-full bg-surface">
      {/* Header */}
      <div className={clsx(
        'px-8 pt-6 pb-4 border-b',
        isOnline ? 'border-gray-100' : 'bg-amber-50 border-amber-200',
      )}>
        <div className="flex items-center gap-3">
          <Bus size={24} className={isOnline ? 'text-primary' : 'text-amber-600'} />
          <h1 className={clsx('text-2xl font-bold', isOnline ? 'text-gray-900' : 'text-amber-700')}>
            Bibliobus{!isOnline && ' : mode autonome'}
          </h1>
          {isOnline
            ? <Wifi size={16} className="text-green-500 ml-2" />
            : <WifiOff size={16} className="text-amber-500 ml-2" />
          }
          {pendingCount > 0 && (
            <span className="ml-auto bg-amber-100 text-amber-700 text-xs font-semibold px-2.5 py-1 rounded-full">
              {pendingCount} op. en attente
            </span>
          )}
        </div>
      </div>

      {/* Replay result */}
      {replayResult && (
        <div className="mx-8 mt-4 px-4 py-3 rounded-xl text-sm font-medium flex items-center gap-2 bg-blue-50 border border-blue-200 text-blue-700">
          <Wifi size={15} />
          Reseau retrouve : {replayResult.done} operation{replayResult.done > 1 ? 's' : ''} synchronisee{replayResult.done > 1 ? 's' : ''}
          {replayResult.conflicts > 0 && <span className="text-red-600 ml-1">({replayResult.conflicts} conflit{replayResult.conflicts > 1 ? 's' : ''})</span>}
          <button onClick={() => setReplayResult(null)} className="ml-auto text-blue-400 hover:text-blue-600 text-xs">Fermer</button>
        </div>
      )}

      {/* Conflicts */}
      {conflictOps.length > 0 && (
        <div className="mx-8 mt-4 px-4 py-3 rounded-xl text-sm bg-red-50 border border-red-200 text-red-700">
          <div className="flex items-center gap-2 font-medium mb-2">
            <AlertTriangle size={15} /> {conflictOps.length} operation{conflictOps.length > 1 ? 's' : ''} en conflit
          </div>
          {conflictOps.map(c => (
            <div key={c.id} className="flex items-center justify-between text-xs bg-red-100/50 rounded-lg px-3 py-2 mb-1">
              <span className="font-mono">
                {c.type === 'pret' ? 'Pret' : 'Retour'} : {c.code_barres}
                {c.usager_nom && ` (${c.usager_nom})`}
              </span>
              <span className="text-red-500 mr-2">{c.error}</span>
              <button onClick={() => c.id && ackConflict(c.id)} className="text-red-400 hover:text-red-600">
                <XCircle size={14} />
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="flex-1 overflow-auto p-8">
        <div className="max-w-6xl mx-auto space-y-6">

          {/* Sync card (always visible) */}
          <div className="bg-white rounded-2xl border border-gray-200 p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <Database size={18} className="text-gray-400" />
                <h2 className="text-base font-semibold text-gray-800">Synchronisation</h2>
              </div>
              <button
                onClick={handleSync}
                disabled={syncing || !isOnline}
                className={clsx(
                  'flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold transition-colors',
                  isOnline
                    ? 'bg-amber-500 hover:bg-amber-600 text-white disabled:bg-amber-300'
                    : 'bg-gray-200 text-gray-400 cursor-not-allowed',
                )}
              >
                {syncing ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
                {syncing ? 'Synchronisation...' : 'Synchroniser'}
              </button>
            </div>

            <div className="grid grid-cols-4 gap-4 text-center">
              <div className="bg-gray-50 rounded-xl p-3">
                <div className="text-2xl font-bold text-gray-800">{cachedCounts.usagers.toLocaleString('fr-FR')}</div>
                <div className="text-xs text-gray-500">Usagers</div>
              </div>
              <div className="bg-gray-50 rounded-xl p-3">
                <div className="text-2xl font-bold text-gray-800">{cachedCounts.exemplaires.toLocaleString('fr-FR')}</div>
                <div className="text-xs text-gray-500">Exemplaires</div>
              </div>
              <div className="bg-gray-50 rounded-xl p-3">
                <div className="text-2xl font-bold text-gray-800">{cachedCounts.prets.toLocaleString('fr-FR')}</div>
                <div className="text-xs text-gray-500">Prets en cours</div>
              </div>
              <div className="bg-gray-50 rounded-xl p-3">
                <div className="text-2xl font-bold text-gray-800">{pendingCount}</div>
                <div className="text-xs text-gray-500">En attente</div>
              </div>
            </div>

            {lastSync && (
              <div className="mt-3 text-xs text-gray-400">
                Derniere synchronisation : {new Date(lastSync).toLocaleString('fr-FR')}
              </div>
            )}

            {syncResult && (
              <div className={clsx(
                'mt-3 flex items-center gap-2 text-sm rounded-lg px-3 py-2',
                syncResult.success
                  ? 'bg-green-50 text-green-700 border border-green-200'
                  : 'bg-red-50 text-red-700 border border-red-200',
              )}>
                {syncResult.success ? <CheckCircle2 size={15} /> : <AlertTriangle size={15} />}
                {syncResult.success
                  ? `Donnees a jour : ${syncResult.counts.usagers} usagers, ${syncResult.counts.exemplaires} exemplaires, ${syncResult.counts.prets} prets${syncResult.incremental ? ' (incremental)' : ''}`
                  : syncResult.error
                }
              </div>
            )}
          </div>

          {/* Circulation interface */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">

            {/* Left column: user search + info */}
            <div className="space-y-4">
              {/* Mode toggle */}
              <div className="flex gap-1 bg-gray-100 p-1 rounded-xl">
                <button
                  onClick={() => { setMode('pret'); setMessage(null) }}
                  className={clsx(
                    'flex-1 flex items-center justify-center gap-2 py-2.5 rounded-lg text-sm font-medium transition-colors',
                    mode === 'pret' ? 'bg-white text-primary shadow-sm' : 'text-gray-500 hover:text-gray-700',
                  )}
                >
                  <ArrowUpRight size={15} />
                  Preter
                </button>
                <button
                  onClick={() => { setMode('retour'); setMessage(null) }}
                  className={clsx(
                    'flex-1 flex items-center justify-center gap-2 py-2.5 rounded-lg text-sm font-medium transition-colors',
                    mode === 'retour' ? 'bg-white text-primary shadow-sm' : 'text-gray-500 hover:text-gray-700',
                  )}
                >
                  <ArrowDownLeft size={15} />
                  Retourner
                </button>
              </div>

              {/* User search */}
              <div className="bg-white rounded-2xl border border-gray-200 p-5">
                <h3 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
                  <User size={14} />
                  {selectedUsager ? 'Usager selectionne' : 'Rechercher un usager'}
                </h3>

                {!selectedUsager ? (
                  <div className="relative">
                    <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                    <input
                      ref={searchRef}
                      type="text"
                      value={searchQuery}
                      onChange={e => setSearchQuery(e.target.value)}
                      placeholder="Nom, prenom ou numero..."
                      className="w-full pl-9 pr-4 py-3 border border-gray-200 rounded-xl text-sm focus:border-primary focus:ring-1 focus:ring-primary outline-none"
                      autoFocus
                    />
                    {searching && <Loader2 size={14} className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 animate-spin" />}

                    {searchResults.length > 0 && (
                      <div className="absolute left-0 right-0 top-full mt-1 bg-white rounded-xl border border-gray-200 shadow-lg z-20 max-h-60 overflow-y-auto">
                        {searchResults.map((u: any) => (
                          <button
                            key={u.id}
                            onClick={() => selectUsager(u)}
                            className="w-full text-left px-4 py-3 hover:bg-gray-50 border-b border-gray-50 last:border-0"
                          >
                            <div className="text-sm font-medium text-gray-800">
                              {u.prenom} {u.nom}
                            </div>
                            <div className="text-xs text-gray-400">N{'\u00B0'} {u.numero}</div>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <div>
                    <div className="flex items-start justify-between">
                      <div>
                        <div className="text-base font-semibold text-gray-900">
                          {selectedUsager.prenom} {selectedUsager.nom}
                        </div>
                        <div className="text-xs text-gray-500 mt-0.5 font-mono">N{'\u00B0'} {selectedUsager.numero}</div>
                        {selectedUsager.date_expiration && (
                          <div className={clsx(
                            'text-xs mt-1',
                            selectedUsager.date_expiration < todayStr() ? 'text-red-500 font-medium' : 'text-gray-400',
                          )}>
                            {selectedUsager.date_expiration < todayStr() ? 'Expiré le' : 'Valide jusqu\'au'} {dateFr(selectedUsager.date_expiration)}
                          </div>
                        )}
                      </div>
                      <button onClick={clearUsager} className="text-xs text-gray-400 hover:text-gray-600">Changer</button>
                    </div>

                    {/* Current loans */}
                    {usagerPrets.length > 0 && (
                      <div className="mt-4">
                        <div className="text-xs font-medium text-gray-500 mb-2 flex items-center gap-1.5">
                          <BookOpen size={12} />
                          {usagerPrets.length} pret{usagerPrets.length > 1 ? 's' : ''} en cours
                        </div>
                        <div className="space-y-1 max-h-48 overflow-y-auto">
                          {usagerPrets.map((p: any) => (
                            <div key={p.id} className="flex items-center justify-between text-xs bg-gray-50 rounded-lg px-3 py-2">
                              <div className="flex-1 min-w-0">
                                <div className="truncate font-medium text-gray-700">{p.titre || p.code_barres || ''}</div>
                                {p.cote && <div className="text-gray-400">{p.cote}</div>}
                              </div>
                              <div className="flex items-center gap-1 text-gray-400 shrink-0 ml-2">
                                <Clock size={10} />
                                {p.date_retour_prevue ?? ''}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* Right column: barcode input */}
            <div className="space-y-4">
              <div className="bg-white rounded-2xl border border-gray-200 p-5">
                <h3 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
                  <BookOpen size={14} />
                  {mode === 'pret' ? 'Scanner pour preter' : 'Scanner pour retourner'}
                </h3>

                <input
                  ref={barcodeRef}
                  type="text"
                  value={codeBarres}
                  onChange={e => setCodeBarres(e.target.value)}
                  onKeyDown={handleBarcodeKey}
                  placeholder="Code-barres exemplaire..."
                  disabled={mode === 'pret' && !selectedUsager}
                  className="w-full px-4 py-3 border border-gray-200 rounded-xl text-lg font-mono focus:border-primary focus:ring-1 focus:ring-primary outline-none disabled:bg-gray-50 disabled:text-gray-300"
                />

                {mode === 'pret' && !selectedUsager && (
                  <p className="text-xs text-gray-400 mt-2">Selectionnez d'abord un usager</p>
                )}

                <button
                  onClick={() => mode === 'pret' ? handlePret() : handleRetour()}
                  disabled={!codeBarres.trim() || (mode === 'pret' && !selectedUsager)}
                  className={clsx(
                    'w-full mt-3 py-3 rounded-xl text-white font-semibold transition-colors text-sm',
                    mode === 'pret'
                      ? 'bg-primary hover:bg-primary/90 disabled:bg-gray-300'
                      : 'bg-emerald-600 hover:bg-emerald-700 disabled:bg-gray-300',
                    'disabled:cursor-not-allowed',
                  )}
                >
                  {mode === 'pret' ? 'Enregistrer le pret' : 'Enregistrer le retour'}
                </button>

                {/* Flash message */}
                {message && (
                  <div className={clsx(
                    'mt-3 flex items-center gap-2 text-sm rounded-lg px-3 py-2',
                    message.type === 'ok'
                      ? 'bg-green-50 text-green-700 border border-green-200'
                      : 'bg-red-50 text-red-700 border border-red-200',
                  )}>
                    {message.type === 'ok' ? <CheckCircle2 size={14} /> : <AlertTriangle size={14} />}
                    {message.text}
                  </div>
                )}
              </div>

              {/* Pending operations queue */}
              {pendingOps.length > 0 && (
                <div className="bg-white rounded-2xl border border-gray-200 p-5">
                  <h3 className="text-sm font-semibold text-gray-700 mb-3">
                    File d'attente ({pendingOps.length})
                  </h3>
                  <div className="space-y-1.5 max-h-60 overflow-y-auto">
                    {pendingOps.map((op, i) => (
                      <div key={op.id || i} className="flex items-center justify-between text-xs bg-gray-50 rounded-lg px-3 py-2">
                        <div className="flex items-center gap-2 min-w-0">
                          {op.type === 'pret'
                            ? <ArrowUpRight size={12} className="text-primary shrink-0" />
                            : <ArrowDownLeft size={12} className="text-emerald-600 shrink-0" />
                          }
                          <span className="font-mono text-gray-600 truncate">
                            {op.titre ?? op.code_barres}
                          </span>
                          {op.usager_nom && <span className="text-gray-400 truncate">({op.usager_nom})</span>}
                        </div>
                        <span className="text-gray-400 shrink-0 ml-2">
                          {new Date(op.timestamp).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
