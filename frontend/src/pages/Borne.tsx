import { useState, useEffect, useCallback, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { BookOpen, ArrowDownLeft, ArrowUpRight, User, X, CheckCircle2, AlertTriangle, LogOut, Camera, Bell, Settings, RefreshCw, Lock } from 'lucide-react'
import { clsx } from 'clsx'
import { useAuth } from '../contexts/AuthContext'
import ScanButton from '../components/ScanButton'
import { dateFr } from '../lib/format'

/* ── Types ─────────────────────────────────────────────────────────────────── */

interface Usager {
  id: number; numero: string; nom: string; prenom: string
  date_expiration: string | null; actif: boolean
}

interface PretResult {
  titre: string; date_retour_prevue?: string; retard_jours?: number
  resa_activee?: boolean; transit?: { en_transit: boolean; site_destination?: string }
}

type Mode = 'home' | 'pret' | 'retour' | 'technicien' | 'tech-auth'
type ToastType = 'ok' | 'error' | 'resa' | 'transit'
type Toast = { type: ToastType; text: string }

const IDLE_TIMEOUT = 60_000 // 60s

/* ── Composant principal ───────────────────────────────────────────────────── */

export default function Borne() {
  const { token, user } = useAuth()
  const siteId = (user as any)?.site_defaut_id ?? undefined
  const [mode, setMode] = useState<Mode>('home')
  const [usager, setUsager] = useState<Usager | null>(null)
  const [cb, setCb] = useState('')
  const [results, setResults] = useState<Toast[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [techCode, setTechCode] = useState('')
  const [techError, setTechError] = useState(false)
  const cbRef = useRef<HTMLInputElement>(null)
  const timerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  const { data: params } = useQuery({
    queryKey: ['admin-params-borne'],
    queryFn: () => axios.get('/api/admin/params').then(r => r.data),
    enabled: !!token,
    staleTime: 60_000,
  })
  const codeTechnicien = params?.borne_code_technicien?.valeur ?? '1234'

  // ── Idle timeout → retour accueil ────────────────────────────────────────
  const resetTimer = useCallback(() => {
    if (timerRef.current) clearTimeout(timerRef.current)
    timerRef.current = setTimeout(() => {
      setMode('home'); setUsager(null); setResults([]); setError(null); setCb('')
    }, IDLE_TIMEOUT)
  }, [])

  useEffect(() => {
    const handler = () => resetTimer()
    window.addEventListener('touchstart', handler)
    window.addEventListener('click', handler)
    window.addEventListener('keydown', handler)
    return () => {
      window.removeEventListener('touchstart', handler)
      window.removeEventListener('click', handler)
      window.removeEventListener('keydown', handler)
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [resetTimer])

  useEffect(() => { if (mode !== 'home' && mode !== 'technicien' && mode !== 'tech-auth') resetTimer() }, [mode, resetTimer])

  // ── Focus auto ───────────────────────────────────────────────────────────
  useEffect(() => { cbRef.current?.focus() }, [mode, usager])

  // ── Identification usager ────────────────────────────────────────────────
  async function identifyUsager(numero: string) {
    if (!numero.trim()) return
    setError(null)
    setLoading(true)
    try {
      const r = await axios.get('/api/usagers', { params: { q: numero.trim(), limit: 1 } })
      const items = r.data.items ?? r.data
      if (!items?.length) {
        setError('Carte non reconnue')
        setCb('')
        return
      }
      const u = items[0]
      if (!u.actif) { setError('Compte désactivé'); setCb(''); return }
      const today = new Date().toISOString().slice(0, 10)
      if (u.date_expiration && u.date_expiration < today) {
        setError('Abonnement expiré'); setCb(''); return
      }
      setUsager(u)
      setCb('')
      setResults([])
    } catch {
      setError('Erreur de lecture')
      setCb('')
    } finally { setLoading(false) }
  }

  // ── Prêt ─────────────────────────────────────────────────────────────────
  async function doPret(code: string) {
    if (!usager || !code.trim()) return
    setError(null)
    setLoading(true)
    try {
      const body: any = { code_barres: code.trim(), usager_id: usager.id }
      if (siteId) body.site_pret_id = siteId
      const r = await axios.post('/api/circulation/pret', body)
      const p = r.data as PretResult
      setResults(prev => [...prev, { type: 'ok', text: `${p.titre} : retour le ${dateFr(p.date_retour_prevue)}` }])
      setCb('')
    } catch (err: any) {
      const msg = err.response?.data?.detail ?? 'Erreur'
      setResults(prev => [...prev, { type: 'error', text: msg }])
      setCb('')
    } finally { setLoading(false) }
  }

  // ── Retour ───────────────────────────────────────────────────────────────
  async function doRetour(code: string) {
    if (!code.trim()) return
    setError(null)
    setLoading(true)
    try {
      const body: any = { code_barres: code.trim() }
      if (siteId) body.site_retour_id = siteId
      const r = await axios.post('/api/circulation/retour', body)
      const p = r.data as PretResult
      if (p.resa_activee) {
        setResults(prev => [...prev, { type: 'resa', text: `📚 ${p.titre}, RÉSERVÉ, Merci de déposer ce document au bureau d'accueil` }])
      } else if (p.transit?.en_transit) {
        setResults(prev => [...prev, { type: 'transit', text: `${p.titre} : En transit vers ${p.transit?.site_destination}` }])
      } else {
        let text = `${p.titre} : retour enregistré`
        if (p.retard_jours && p.retard_jours > 0) text += ` (${p.retard_jours}j de retard)`
        setResults(prev => [...prev, { type: 'ok', text }])
      }
      setCb('')
    } catch (err: any) {
      const msg = err.response?.data?.detail ?? 'Erreur'
      setResults(prev => [...prev, { type: 'error', text: msg }])
      setCb('')
    } finally { setLoading(false) }
  }

  // ── Scan handler ─────────────────────────────────────────────────────────
  function handleScan(code: string) {
    setCb(code)
    if (mode === 'retour' && !usager) doRetour(code)
    else if (mode === 'retour' && usager) doRetour(code)
    else if (mode === 'pret' && !usager) identifyUsager(code)
    else if (mode === 'pret' && usager) doPret(code)
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    handleScan(cb)
  }

  function reset() {
    setMode('home'); setUsager(null); setResults([]); setError(null); setCb('')
    setTechCode(''); setTechError(false)
  }

  function tryTechLogin() {
    if (techCode === codeTechnicien) {
      setMode('technicien'); setTechError(false); setTechCode('')
    } else {
      setTechError(true); setTechCode('')
    }
  }

  // ── Auth check ───────────────────────────────────────────────────────────
  if (!token) {
    return (
      <div className="min-h-screen bg-gray-900 flex items-center justify-center">
        <div className="text-center">
          <p className="text-white/60 text-lg">Borne non configurée</p>
          <p className="text-white/30 text-sm mt-2">Connectez-vous sur /login puis revenez sur /borne</p>
        </div>
      </div>
    )
  }

  /* ═══════════════════════════════════════════════════════════════════════════
     ÉCRAN D'ACCUEIL
     ═══════════════════════════════════════════════════════════════════════════ */
  if (mode === 'home') {
    return (
      <div className="min-h-screen bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900 flex flex-col items-center justify-center p-8 select-none">
        <div className="mb-12 text-center">
          <BookOpen size={48} className="text-primary mx-auto mb-4" />
          <h1 className="text-4xl font-bold text-white">Bienvenue</h1>
          <p className="text-white/40 text-lg mt-2">Que souhaitez-vous faire ?</p>
        </div>

        <div className="grid grid-cols-2 gap-8 max-w-2xl w-full">
          <button onClick={() => setMode('pret')}
            className="bg-primary/20 hover:bg-primary/30 border-2 border-primary/40 rounded-3xl p-12 text-center transition-all duration-200 hover:scale-[1.02] active:scale-[0.98]">
            <ArrowUpRight size={48} className="text-primary mx-auto mb-4" />
            <span className="text-2xl font-bold text-white block">Emprunter</span>
            <span className="text-white/40 text-sm mt-2 block">Prêt de documents</span>
          </button>

          <button onClick={() => setMode('retour')}
            className="bg-emerald-500/20 hover:bg-emerald-500/30 border-2 border-emerald-500/40 rounded-3xl p-12 text-center transition-all duration-200 hover:scale-[1.02] active:scale-[0.98]">
            <ArrowDownLeft size={48} className="text-emerald-400 mx-auto mb-4" />
            <span className="text-2xl font-bold text-white block">Rendre</span>
            <span className="text-white/40 text-sm mt-2 block">Retour de documents</span>
          </button>
        </div>

        <button onClick={() => { setMode('tech-auth'); setTechCode(''); setTechError(false) }}
          className="text-white/10 text-xs mt-16 hover:text-white/20 transition-colors">
          QuadriSIGB : Borne libre-service
        </button>
      </div>
    )
  }

  /* ═══════════════════════════════════════════════════════════════════════════
     ÉCRAN AUTH TECHNICIEN
     ═══════════════════════════════════════════════════════════════════════════ */
  if (mode === 'tech-auth') {
    return (
      <div className="min-h-screen bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900 flex flex-col items-center justify-center p-8 select-none">
        <Lock size={32} className="text-white/30 mb-6" />
        <h2 className="text-xl font-bold text-white mb-6">Accès technicien</h2>
        <form onSubmit={e => { e.preventDefault(); tryTechLogin() }} className="w-full max-w-xs space-y-4">
          <input type="password" value={techCode} onChange={e => { setTechCode(e.target.value); setTechError(false) }}
            autoFocus placeholder="Code technicien"
            className="w-full px-6 py-4 bg-white/10 border-2 border-white/20 rounded-2xl text-white text-lg text-center font-mono focus:outline-none focus:border-primary placeholder:text-white/20"
          />
          {techError && <p className="text-red-400 text-sm text-center">Code incorrect</p>}
          <div className="flex gap-3">
            <button type="button" onClick={reset}
              className="flex-1 px-4 py-3 rounded-xl bg-white/10 text-white/60 hover:text-white hover:bg-white/20 text-sm">
              Annuler
            </button>
            <button type="submit"
              className="flex-1 px-4 py-3 rounded-xl bg-primary text-white text-sm font-medium hover:bg-primary/90">
              Valider
            </button>
          </div>
        </form>
      </div>
    )
  }

  /* ═══════════════════════════════════════════════════════════════════════════
     ÉCRAN TECHNICIEN
     ═══════════════════════════════════════════════════════════════════════════ */
  if (mode === 'technicien') {
    return (
      <div className="min-h-screen bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900 flex flex-col items-center justify-center p-8 select-none">
        <Settings size={32} className="text-white/30 mb-6" />
        <h2 className="text-xl font-bold text-white mb-8">Menu technicien</h2>
        <div className="w-full max-w-sm space-y-3">
          <div className="bg-white/5 rounded-xl p-4 space-y-1 text-sm">
            <p className="text-white/40">Compte : <span className="text-white/70">{user?.login}</span></p>
            <p className="text-white/40">Site par défaut : <span className="text-white/70">{siteId ?? 'Non défini'}</span></p>
            <p className="text-white/40">Token : <span className="text-white/70">{token ? 'Actif' : 'Absent'}</span></p>
          </div>
          <button onClick={() => window.location.reload()}
            className="w-full flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-white/10 text-white hover:bg-white/20 transition-colors">
            <RefreshCw size={16} /> Recharger la page
          </button>
          <a href="/login"
            className="w-full flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-white/10 text-white hover:bg-white/20 transition-colors">
            <User size={16} /> Changer de compte
          </a>
          <a href="/dashboard"
            className="w-full flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-white/10 text-white hover:bg-white/20 transition-colors">
            <Settings size={16} /> Interface pro
          </a>
          <button onClick={reset}
            className="w-full px-4 py-3 rounded-xl bg-primary text-white font-medium hover:bg-primary/90 transition-colors mt-4">
            Retour à la borne
          </button>
        </div>
      </div>
    )
  }

  /* ═══════════════════════════════════════════════════════════════════════════
     ÉCRAN PRÊT / RETOUR
     ═══════════════════════════════════════════════════════════════════════════ */
  const isPret = mode === 'pret'
  const needsUsager = isPret && !usager
  const accent = isPret ? 'primary' : 'emerald-500'
  const label = isPret ? 'Emprunter' : 'Rendre'
  const Icon = isPret ? ArrowUpRight : ArrowDownLeft

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900 flex flex-col select-none">
      {/* Header */}
      <div className="flex items-center justify-between px-8 py-5 border-b border-white/10">
        <div className="flex items-center gap-4">
          <Icon size={24} className={clsx(isPret ? 'text-primary' : 'text-emerald-400')} />
          <h1 className="text-xl font-bold text-white">{label}</h1>
        </div>
        <div className="flex items-center gap-4">
          {usager && (
            <div className="flex items-center gap-2 bg-white/10 rounded-xl px-4 py-2">
              <User size={16} className="text-white/60" />
              <span className="text-white font-medium">{usager.prenom} {usager.nom}</span>
              <span className="text-white/40 text-sm">#{usager.numero}</span>
            </div>
          )}
          <button onClick={reset}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-white/10 text-white/60 hover:text-white hover:bg-white/20 transition-colors">
            <LogOut size={16} /> Terminer
          </button>
        </div>
      </div>

      {/* Corps */}
      <div className="flex-1 flex flex-col items-center justify-center p-8 gap-8">
        {/* Instructions */}
        <div className="text-center">
          {needsUsager ? (
            <>
              <User size={40} className="text-white/30 mx-auto mb-3" />
              <p className="text-xl text-white/60">Scannez votre carte de bibliothèque</p>
            </>
          ) : (
            <>
              <BookOpen size={40} className={clsx('mx-auto mb-3', isPret ? 'text-primary/60' : 'text-emerald-400/60')} />
              <p className="text-xl text-white/60">
                {isPret ? 'Scannez le code-barres du document à emprunter' : 'Scannez le code-barres du document à rendre'}
              </p>
            </>
          )}
        </div>

        {/* Champ de scan */}
        <form onSubmit={handleSubmit} className="w-full max-w-md">
          <div className="relative">
            <input ref={cbRef} value={cb} onChange={e => setCb(e.target.value)}
              autoFocus
              placeholder={needsUsager ? 'Numéro de carte…' : 'Code-barres du document…'}
              className="w-full px-6 pr-14 py-4 bg-white/10 border-2 border-white/20 rounded-2xl text-white text-lg font-mono text-center focus:outline-none focus:border-primary placeholder:text-white/20"
            />
            <div className="absolute right-2 top-1/2 -translate-y-1/2">
              <ScanButton onScan={handleScan}
                className="p-3 text-white/40 hover:text-white hover:bg-white/10 rounded-xl transition-colors" />
            </div>
          </div>
        </form>

        {/* Erreur */}
        {error && (
          <div className="flex items-center gap-3 bg-red-500/20 border border-red-500/30 rounded-2xl px-6 py-4 max-w-md w-full">
            <AlertTriangle size={20} className="text-red-400 shrink-0" />
            <span className="text-red-300 text-lg">{error}</span>
          </div>
        )}

        {/* Résultats */}
        {results.length > 0 && (
          <div className="w-full max-w-lg space-y-2">
            <p className="text-white/30 text-sm text-center mb-2">
              {results.filter(r => r.type === 'ok').length} document{results.filter(r => r.type === 'ok').length > 1 ? 's' : ''} traité{results.filter(r => r.type === 'ok').length > 1 ? 's' : ''}
            </p>
            {results.map((r, i) => (
              <div key={i} className={clsx(
                'flex items-center gap-3 rounded-xl px-5 py-3',
                r.type === 'ok' && 'bg-emerald-500/15 border border-emerald-500/30',
                r.type === 'error' && 'bg-red-500/15 border border-red-500/30',
                r.type === 'resa' && 'bg-amber-500/20 border-2 border-amber-400/60 animate-pulse',
                r.type === 'transit' && 'bg-blue-500/15 border border-blue-500/30',
              )}>
                {r.type === 'ok' && <CheckCircle2 size={18} className="text-emerald-400 shrink-0" />}
                {r.type === 'error' && <AlertTriangle size={18} className="text-red-400 shrink-0" />}
                {r.type === 'resa' && <Bell size={22} className="text-amber-400 shrink-0" />}
                {r.type === 'transit' && <ArrowUpRight size={18} className="text-blue-400 shrink-0" />}
                <span className={clsx(
                  r.type === 'ok' && 'text-sm text-emerald-300',
                  r.type === 'error' && 'text-sm text-red-300',
                  r.type === 'resa' && 'text-base font-bold text-amber-300',
                  r.type === 'transit' && 'text-sm text-blue-300',
                )}>{r.text}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Footer : barre de progression idle */}
      <div className="px-8 py-4 border-t border-white/10 text-center">
        <p className="text-white/15 text-xs">L'écran reviendra à l'accueil après 60 secondes d'inactivité</p>
      </div>
    </div>
  )
}
