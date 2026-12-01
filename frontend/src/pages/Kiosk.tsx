import { useState, useEffect, useCallback, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  Monitor, Plus, Trash2, Edit2, X, Clock, Users, Wifi, Copy,
  CheckCircle2, XCircle, AlertTriangle, Calendar, Search, Play, Square,
  BarChart3, Settings, Shield, Download, Printer, BookUser, SlidersHorizontal, Lock, KeyRound,
} from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { dateFr } from '../lib/format'
import { BilanUsage, DroitsTab, ImpressionTab, LecteursTab, ReglagesTab } from './KioskGestion'

// ── Types ────────────────────────────────────────────────────────────────────

interface Poste {
  id: number; nom: string; adresse_ip: string | null; adresse_mac: string | null;
  site_id: number | null; emplacement: string | null; statut: string;
  profil_filtrage: string; mode_acces: string; actif: number; derniere_activite: string | null;
  enrole: number; secret_cree_le: string | null; attente_code: number | null;
  site_nom: string | null; session_id: number | null; usager_id: number | null;
  debut: string | null; fin_prevue: string | null; minutes_restantes: number | null; profil_code: string | null; minutes_prolongees: number | null;
  usager_nom: string | null; usager_prenom: string | null; usager_numero: string | null;
}

interface Session {
  id: number; poste_id: number; usager_id: number; debut: string; fin_prevue: string;
  fin_effective: string | null; statut: string; minutes_utilisees: number; minutes_restantes: number | null;
  poste_nom: string; usager_nom: string; usager_prenom: string; usager_numero: string;
}

interface Reservation {
  id: number; poste_id: number | null; usager_id: number; site_id: number;
  date_resa: string; heure_debut: string; heure_fin: string; statut: string;
  poste_nom: string | null; usager_nom: string; usager_prenom: string;
  usager_numero: string; site_nom: string;
}

interface Stats {
  postes_total: number; postes_libres: number;
  sessions_aujourd_hui: number; temps_moyen_minutes: number;
}

interface Site { id: number; nom: string }

interface LogEntry {
  id: number; usager_id: number | null; poste_id: number | null; session_id: number | null;
  type_evenement: string; adresse_ip: string | null; numero_carte: string | null;
  details: Record<string, any> | null; created_at: string;
  usager_nom: string | null; usager_prenom: string | null; usager_numero: string | null;
  poste_nom: string | null;
}

// ── Helpers ──────────────────────────────────────────────────────────────────

const STATUS_COLORS: Record<string, { bg: string; text: string; dot: string }> = {
  libre:        { bg: 'bg-green-50',  text: 'text-green-700',  dot: 'bg-green-500' },
  occupe:       { bg: 'bg-blue-50',   text: 'text-blue-700',   dot: 'bg-blue-500' },
  reserve:      { bg: 'bg-amber-50',  text: 'text-amber-700',  dot: 'bg-amber-500' },
  hors_service: { bg: 'bg-gray-100',  text: 'text-gray-500',   dot: 'bg-gray-400' },
}

function StatusBadge({ statut }: { statut: string }) {
  const c = STATUS_COLORS[statut] || STATUS_COLORS.libre
  const labels: Record<string, string> = {
    libre: 'Libre', occupe: 'Occupé', reserve: 'Réservé', hors_service: 'Hors service',
  }
  return (
    <span className={clsx('inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium', c.bg, c.text)}>
      <span className={clsx('w-1.5 h-1.5 rounded-full', c.dot)} />
      {labels[statut] || statut}
    </span>
  )
}

const MODES_ACCES: Record<string, string> = {
  libre: 'Libre accès',
  reservation: 'Sur réservation',
  mixte: 'Libre accès et réservation',
}

const STATUTS_RESERVATION: Record<string, string> = {
  confirmee: 'Confirmée', annulee: 'Annulée', utilisee: 'Honorée', expiree: 'Non honorée',
}

interface ProfilKiosk { id: number; code: string; libelle: string; pour_poste: number; pour_usager: number; actif: number }

function useProfils() {
  return useQuery<ProfilKiosk[]>({
    queryKey: ['kiosk-profils'],
    queryFn: () => axios.get('/api/kiosk/profils').then(r => r.data),
  })
}

// ── Main Component ───────────────────────────────────────────────────────────

export default function Kiosk() {
  const [tab, setTab] = useState<'dashboard' | 'postes' | 'reservations' | 'droits' | 'lecteurs' | 'impression' | 'stats' | 'logs' | 'reglages' | 'pxe'>('dashboard')

  const tabs = [
    { key: 'dashboard' as const, label: 'Tableau de bord', icon: Monitor },
    { key: 'postes' as const, label: 'Postes', icon: Wifi },
    { key: 'reservations' as const, label: 'Réservations', icon: Calendar },
    { key: 'droits' as const, label: 'Droits', icon: Lock },
    { key: 'lecteurs' as const, label: 'Lecteurs', icon: BookUser },
    { key: 'impression' as const, label: 'Impression', icon: Printer },
    { key: 'stats' as const, label: 'Statistiques', icon: BarChart3 },
    { key: 'logs' as const, label: 'Journal', icon: Shield },
    { key: 'reglages' as const, label: 'Réglages', icon: SlidersHorizontal },
    { key: 'pxe' as const, label: 'Démarrage réseau', icon: Settings },
  ]

  return (
    <div className="p-8 max-w-7xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Monitor size={24} className="text-primary" /> QuadriKiosk : Postes Internet
        </h1>
        <p className="text-sm text-gray-400 mt-1">Gestion des espaces publics numériques</p>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 mb-6 bg-gray-100 rounded-xl p-1 w-fit">
        {tabs.map(t => (
          <button key={t.key} onClick={() => setTab(t.key)}
            className={clsx(
              'flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors',
              tab === t.key ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-500 hover:text-gray-700'
            )}>
            <t.icon size={14} />
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'dashboard' && <DashboardTab />}
      {tab === 'postes' && <PostesTab />}
      {tab === 'reservations' && <ReservationsTab />}
      {tab === 'droits' && <DroitsTab />}
      {tab === 'lecteurs' && <LecteursTab />}
      {tab === 'impression' && <ImpressionTab />}
      {tab === 'stats' && <StatsTab />}
      {tab === 'logs' && <LogsTab />}
      {tab === 'reglages' && <ReglagesTab />}
      {tab === 'pxe' && <PxeTab />}
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  TAB: Dashboard
// ══════════════════════════════════════════════════════════════════════════════

function DashboardTab() {
  const qc = useQueryClient()
  const { data: postes = [], isLoading } = useQuery<Poste[]>({
    queryKey: ['kiosk-postes'],
    queryFn: () => axios.get('/api/kiosk/postes').then(r => r.data),
    refetchInterval: 30000,
  })
  const { data: stats } = useQuery<Stats>({
    queryKey: ['kiosk-stats'],
    queryFn: () => axios.get('/api/kiosk/stats').then(r => r.data),
    refetchInterval: 30000,
  })

  const [showStartModal, setShowStartModal] = useState<number | null>(null)
  const [sessionOuverte, setSessionOuverte] = useState<Poste | null>(null)

  if (isLoading) return <div className="text-gray-400 text-sm">Chargement...</div>

  return (
    <>
      {/* Stats row */}
      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          <StatCard label="Postes actifs" value={stats.postes_total} icon={Monitor} />
          <StatCard label="Postes libres" value={stats.postes_libres} icon={CheckCircle2} color="text-green-600" />
          <StatCard label="Sessions aujourd'hui" value={stats.sessions_aujourd_hui} icon={Users} color="text-blue-600" />
          <StatCard label="Temps moyen" value={`${stats.temps_moyen_minutes} min`} icon={Clock} />
        </div>
      )}

      {/* Grid of poste cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {postes.map(p => (
          <div key={p.id}
            className={clsx(
              'bg-white rounded-xl border p-4 transition-all hover:shadow-md cursor-pointer',
              p.statut === 'libre' ? 'border-green-200 hover:border-green-300' :
              p.statut === 'occupe' ? 'border-blue-200 hover:border-blue-300' :
              p.statut === 'reserve' ? 'border-amber-200 hover:border-amber-300' :
              'border-gray-200'
            )}
            onClick={() => {
              if (p.statut === 'occupe' && p.session_id) setSessionOuverte(p)
              else if (p.statut === 'libre' || p.statut === 'reserve') setShowStartModal(p.id)
            }}
          >
            <div className="flex items-start justify-between mb-3">
              <div>
                <h3 className="font-semibold text-gray-900">{p.nom}</h3>
                {p.emplacement && <p className="text-xs text-gray-400">{p.emplacement}</p>}
              </div>
              <StatusBadge statut={p.statut} />
            </div>

            <p className="text-xs text-gray-500 mb-1">{MODES_ACCES[p.mode_acces] || p.mode_acces}</p>
            {p.adresse_ip && (
              <p className="text-xs text-gray-400 font-mono mb-2">{p.adresse_ip}</p>
            )}

            {p.statut === 'occupe' && p.usager_nom && (
              <div className="bg-blue-50 rounded-lg p-2 mt-2">
                <p className="text-xs font-medium text-blue-800">
                  {p.usager_prenom} {p.usager_nom}
                </p>
                <p className="text-xs text-blue-600">
                  {p.minutes_restantes ?? 0} min restantes
                </p>
                {!!p.attente_code && <p className="text-xs text-amber-700">Code non saisi</p>}
              </div>
            )}

            {p.statut === 'libre' && (
              <p className="text-xs text-green-600 mt-2 flex items-center gap-1">
                <Play size={10} /> Cliquer pour démarrer une session
              </p>
            )}
            {p.statut === 'occupe' && (
              <p className="text-xs text-blue-600 mt-1 flex items-center gap-1">
                <Square size={10} /> Cliquer pour prolonger ou terminer
              </p>
            )}
          </div>
        ))}
      </div>

      {/* Start session modal */}
      {showStartModal && (
        <StartSessionModal posteId={showStartModal} onClose={() => setShowStartModal(null)} />
      )}

      {sessionOuverte && sessionOuverte.session_id && (
        <SessionModal poste={sessionOuverte} onClose={() => setSessionOuverte(null)} />
      )}
    </>
  )
}

function StatCard({ label, value, icon: Icon, color = 'text-gray-900' }: {
  label: string; value: number | string; icon: any; color?: string
}) {
  return (
    <div className="bg-white rounded-xl border border-gray-100 p-4 shadow-card">
      <div className="flex items-center gap-3">
        <div className={clsx('p-2 rounded-lg',
          color.includes('green') ? 'bg-green-50' :
          color.includes('blue') ? 'bg-blue-50' :
          color.includes('red') ? 'bg-red-50' : 'bg-gray-50'
        )}>
          <Icon size={18} className={color} />
        </div>
        <div>
          <p className={clsx('text-2xl font-bold', color)}>{value}</p>
          <p className="text-xs text-gray-400">{label}</p>
        </div>
      </div>
    </div>
  )
}

// ── Session en cours : prolonger ou terminer ─────────────────────────────────

function CodePoste({ code, minutes }: { code: string; minutes: number }) {
  return (
    <div role="status" className="bg-amber-50 border border-amber-200 rounded-lg p-4 mb-4 text-center">
      <p className="text-xs text-amber-800 mb-1">Code à remettre au lecteur, à saisir sur le poste</p>
      <p className="text-3xl font-mono font-bold tracking-widest text-gray-900 select-all">{code}</p>
      <p className="text-xs text-amber-800 mt-1">Il sert une seule fois, pendant {minutes} minute{minutes > 1 ? 's' : ''}, sur ce poste seulement.</p>
    </div>
  )
}

function SessionModal({ poste, onClose }: { poste: Poste; onClose: () => void }) {
  const qc = useQueryClient()
  const [minutes, setMinutes] = useState(30)
  const [restant, setRestant] = useState(poste.minutes_restantes ?? 0)
  const [conflit, setConflit] = useState<string | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [confirmerFin, setConfirmerFin] = useState(false)
  const rafraichir = () => {
    qc.invalidateQueries({ queryKey: ['kiosk-postes'] })
    qc.invalidateQueries({ queryKey: ['kiosk-stats'] })
  }

  const prolonger = useMutation({
    mutationFn: ({ duree, forcer }: { duree: number; forcer: boolean }) =>
      axios.post(`/api/kiosk/sessions/${poste.session_id}/prolonger`, { minutes: duree, forcer }),
    onSuccess: r => { setRestant(r.data.minutes_restantes); setConflit(null); setErreur(null); rafraichir() },
    onError: (e: any) => {
      const detail = e?.response?.data?.detail || 'Prolongation impossible'
      if (e?.response?.status === 409 && String(detail).includes('réservé')) setConflit(detail)
      else setErreur(detail)
    },
  })
  const [code, setCode] = useState<{ code: string; minutes: number } | null>(null)
  const nouveauCode = useMutation({
    mutationFn: () => axios.post(`/api/kiosk/sessions/${poste.session_id}/code`).then(r => r.data),
    onSuccess: d => { setCode({ code: d.code_poste, minutes: d.code_valable_minutes }); setErreur(null); rafraichir() },
    onError: (e: any) => setErreur(e?.response?.data?.detail || 'Code indisponible'),
  })
  const terminer = useMutation({
    mutationFn: () => axios.post(`/api/kiosk/sessions/${poste.session_id}/terminer`),
    onSuccess: () => { rafraichir(); onClose() },
    onError: (e: any) => setErreur(e?.response?.data?.detail || 'Fermeture impossible'),
  })

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={onClose}>
      <div role="dialog" aria-modal="true" className="bg-white rounded-2xl p-6 w-full max-w-md shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-gray-900">{poste.nom} : session en cours</h3>
          <button onClick={onClose} aria-label="Fermer" className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
        </div>
        <div className="bg-blue-50 rounded-lg p-3 mb-4 text-sm">
          <p className="font-medium text-blue-900">{poste.usager_prenom} {poste.usager_nom}</p>
          <p className="text-xs text-blue-700">
            Carte {poste.usager_numero}, profil appliqué : {poste.profil_code || 'non renseigné'}.
            Fin prévue dans {restant} min{poste.minutes_prolongees ? `, déjà prolongée de ${poste.minutes_prolongees} min` : ''}.
          </p>
        </div>
        {code && <CodePoste code={code.code} minutes={code.minutes} />}
        <div className="flex flex-wrap items-center gap-2 mb-4 text-xs text-gray-600">
          {poste.attente_code ? <span className="flex-1 min-w-40">Le lecteur n’a pas encore saisi son code sur le poste.</span> : <span className="flex-1 min-w-40">Le lecteur a changé de poste ou a perdu son accès ?</span>}
          <button className="btn-secondary text-sm inline-flex items-center gap-2" disabled={nouveauCode.isPending} onClick={() => nouveauCode.mutate()}>
            <KeyRound size={13} aria-hidden /> Nouveau code
          </button>
        </div>
        <p className="text-xs font-medium text-gray-600 mb-2">Prolonger la session</p>
        <div className="flex flex-wrap items-center gap-2 mb-3">
          {[15, 30, 60].map(m => (
            <button key={m} className="btn-secondary text-sm" disabled={prolonger.isPending}
              onClick={() => { setErreur(null); setMinutes(m); prolonger.mutate({ duree: m, forcer: false }) }}>
              + {m} min
            </button>
          ))}
          <input type="number" min={1} aria-label="Minutes à ajouter" value={minutes} onChange={e => setMinutes(Number(e.target.value))} className="input w-20" />
          <button className="btn-primary text-sm" disabled={prolonger.isPending || minutes < 1}
            onClick={() => { setErreur(null); prolonger.mutate({ duree: minutes, forcer: false }) }}>
            Prolonger
          </button>
        </div>
        {conflit && (
          <div className="bg-amber-50 border border-amber-200 text-amber-800 text-xs rounded-lg p-3 mb-3">
            <p className="mb-2">{conflit}</p>
            <button className="btn-secondary text-xs" onClick={() => prolonger.mutate({ duree: minutes, forcer: true })}>Prolonger malgré tout</button>
          </div>
        )}
        {erreur && <div className="bg-red-50 border border-red-200 text-red-700 text-xs rounded-lg p-3 mb-3">{erreur}</div>}
        <div className="border-t border-gray-100 pt-4">
          {!confirmerFin ? (
            <button className="btn-secondary w-full" onClick={() => setConfirmerFin(true)}>Terminer la session</button>
          ) : (
            <div className="flex items-center gap-3 text-sm">
              <span className="flex-1 text-gray-600">Le lecteur perd ce qu’il n’a pas enregistré.</span>
              <button className="btn-secondary" onClick={() => setConfirmerFin(false)}>Annuler</button>
              <button className="btn-primary" disabled={terminer.isPending} onClick={() => terminer.mutate()}>Terminer</button>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

// ── Start Session Modal ──────────────────────────────────────────────────────

function StartSessionModal({ posteId, onClose }: { posteId: number; onClose: () => void }) {
  const uid = useId()
  const qc = useQueryClient()
  const [search, setSearch] = useState('')
  const [results, setResults] = useState<any[]>([])
  const [selected, setSelected] = useState<any>(null)
  const { data: reglages } = useQuery<any>({
    queryKey: ['kiosk-reglages'],
    queryFn: () => axios.get('/api/kiosk/reglages').then(r => r.data),
  })
  const [duree, setDuree] = useState<number | null>(null)
  const dureeAffichee = duree ?? reglages?.valeurs?.kiosk_duree_session ?? 60
  const [searching, setSearching] = useState(false)

  const doSearch = useCallback(async () => {
    if (search.length < 2) return
    setSearching(true)
    try {
      const r = await axios.get('/api/usagers', { params: { q: search, limit: 10 } })
      setResults(r.data.items || r.data || [])
    } catch { setResults([]) }
    setSearching(false)
  }, [search])

  useEffect(() => {
    const t = setTimeout(doSearch, 400)
    return () => clearTimeout(t)
  }, [doSearch])

  const startMut = useMutation({
    mutationFn: () => axios.post('/api/kiosk/sessions', { poste_id: posteId, usager_id: selected.id, duree_minutes: dureeAffichee }).then(r => r.data),
    onSuccess: d => {
      qc.invalidateQueries({ queryKey: ['kiosk-postes'] })
      qc.invalidateQueries({ queryKey: ['kiosk-stats'] })
      setCode({ code: d.code_poste, minutes: d.code_valable_minutes })
    },
  })
  const [code, setCode] = useState<{ code: string; minutes: number } | null>(null)

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={onClose}>
      <div className="bg-white rounded-2xl p-6 w-full max-w-md shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-gray-900">Démarrer une session</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
        </div>

        {code ? (
          <>
            <p className="text-sm text-gray-600 mb-3">La session de {selected.prenom} {selected.nom} est ouverte.</p>
            <CodePoste code={code.code} minutes={code.minutes} />
            <button onClick={onClose} className="btn-primary w-full">Fermer</button>
          </>
        ) : !selected ? (
          <>
            <div className="relative mb-3">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input value={search} onChange={e => setSearch(e.target.value)}
                placeholder="Rechercher un usager (nom, carte...)"
                className="input pl-9" autoFocus />
            </div>
            <div className="max-h-60 overflow-y-auto space-y-1">
              {searching && <p className="text-xs text-gray-400 p-2">Recherche...</p>}
              {results.map((u: any) => (
                <button key={u.id} onClick={() => setSelected(u)}
                  className="w-full text-left px-3 py-2 rounded-lg hover:bg-gray-50 transition-colors">
                  <p className="text-sm font-medium text-gray-900">{u.prenom} {u.nom}</p>
                  <p className="text-xs text-gray-400">{u.numero}</p>
                </button>
              ))}
            </div>
          </>
        ) : (
          <>
            <div className="bg-gray-50 rounded-lg p-3 mb-4">
              <p className="text-sm font-medium text-gray-900">{selected.prenom} {selected.nom}</p>
              <p className="text-xs text-gray-400">Carte : {selected.numero}</p>
            </div>
            <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Durée (minutes)</label>
            <input id={`${uid}-1`} type="number" value={dureeAffichee} onChange={e => setDuree(Number(e.target.value))}
              min={reglages?.valeurs?.kiosk_duree_min} max={reglages?.valeurs?.kiosk_duree_max} className="input mb-4" />

            {startMut.isError && (
              <div className="bg-red-50 border border-red-200 text-red-700 text-xs rounded-lg p-3 mb-4">
                {(startMut.error as any)?.response?.data?.detail || 'Erreur'}
              </div>
            )}

            <div className="flex gap-3">
              <button onClick={() => setSelected(null)} className="btn-secondary flex-1">Retour</button>
              <button onClick={() => startMut.mutate()}
                disabled={startMut.isPending}
                className="btn-primary flex-1">
                {startMut.isPending ? 'En cours...' : 'Démarrer'}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  TAB: Postes CRUD
// ══════════════════════════════════════════════════════════════════════════════

function PostesTab() {
  const qc = useQueryClient()
  const { data: postes = [] } = useQuery<Poste[]>({
    queryKey: ['kiosk-postes'],
    queryFn: () => axios.get('/api/kiosk/postes').then(r => r.data),
  })
  const { data: sites = [] } = useQuery<Site[]>({
    queryKey: ['sites'],
    queryFn: () => axios.get('/api/sites').then(r => r.data),
  })
  const { sorted: sortedPostes, sort, toggle: sortBy } = useSort<Poste>(postes)

  const [editing, setEditing] = useState<Partial<Poste> | null>(null)
  const [isNew, setIsNew] = useState(false)

  const saveMut = useMutation({
    mutationFn: (data: any) => {
      if (data.id) return axios.put(`/api/kiosk/postes/${data.id}`, data)
      return axios.post('/api/kiosk/postes', data)
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['kiosk-postes'] }); setEditing(null) },
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/kiosk/postes/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['kiosk-postes'] }); setSuppression(null) },
  })
  const [suppression, setSuppression] = useState<Poste | null>(null)
  const [enrolement, setEnrolement] = useState<{ poste: Poste; code: string; minutes: number } | null>(null)
  const [revocation, setRevocation] = useState<Poste | null>(null)
  const [erreurSecret, setErreurSecret] = useState<string | null>(null)
  const enroler = useMutation({
    mutationFn: (poste: Poste) => axios.post(`/api/kiosk/postes/${poste.id}/enrolement`).then(r => ({ poste, ...r.data })),
    onSuccess: d => { setErreurSecret(null); setEnrolement({ poste: d.poste, code: d.code, minutes: d.valable_minutes }) },
    onError: (e: any) => setErreurSecret(e?.response?.data?.detail || 'Enrôlement impossible'),
  })
  const revoquer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/kiosk/postes/${id}/secret`),
    onSuccess: () => { setErreurSecret(null); qc.invalidateQueries({ queryKey: ['kiosk-postes'] }); setRevocation(null) },
    onError: (e: any) => { setErreurSecret(e?.response?.data?.detail || 'Révocation impossible'); setRevocation(null) },
  })
  const { data: profils = [] } = useProfils()
  const libelleProfil = (code: string) => profils.find(p => p.code === code)?.libelle || code

  const toggleStatut = useMutation({
    mutationFn: ({ id, statut }: { id: number; statut: string }) =>
      axios.patch(`/api/kiosk/postes/${id}/statut`, { statut }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['kiosk-postes'] }),
  })

  return (
    <>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-gray-900">Postes internet</h2>
        <button onClick={() => { setEditing({ profil_filtrage: 'adulte', mode_acces: 'mixte' }); setIsNew(true) }}
          className="btn-primary flex items-center gap-2">
          <Plus size={14} /> Ajouter un poste
        </button>
      </div>

      {erreurSecret && <p role="alert" className="text-sm bg-red-50 text-red-700 rounded-lg px-3 py-2 mb-3">{erreurSecret}</p>}
      <div className="bg-white rounded-xl border border-gray-100 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100">
            <tr>
              <SortHeader label="Nom" sortKey="nom" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="IP" sortKey="adresse_ip" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="MAC" sortKey="adresse_mac" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Site" sortKey="site_nom" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Profil" sortKey="profil_filtrage" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Accès" sortKey="mode_acces" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Statut" sortKey="statut" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Enrôlement" sortKey="enrole" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <th className="text-right px-4 py-3 text-xs font-medium text-gray-500">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {sortedPostes.map(p => (
              <tr key={p.id} className="hover:bg-gray-50/50">
                <td className="px-4 py-3 font-medium text-gray-900 whitespace-nowrap">{p.nom}</td>
                <td className="px-4 py-3 font-mono text-gray-500 text-xs">{p.adresse_ip || ''}</td>
                <td className="px-4 py-3 font-mono text-gray-500 text-xs">{p.adresse_mac || ''}</td>
                <td className="px-4 py-3 text-gray-500">{[p.site_nom, p.emplacement].filter(Boolean).join(', ')}</td>
                <td className="px-4 py-3">
                  <span className="text-xs px-2 py-0.5 rounded-full bg-blue-50 text-blue-700">
                    {libelleProfil(p.profil_filtrage)}
                  </span>
                </td>
                <td className="px-4 py-3 text-xs text-gray-500">{MODES_ACCES[p.mode_acces] || p.mode_acces}</td>
                <td className="px-4 py-3">
                  <StatusBadge statut={p.statut} />
                </td>
                <td className="px-4 py-3 text-xs">
                  {p.enrole
                    ? <span className="text-green-700">Enrôlé{p.secret_cree_le ? ` le ${dateFr(p.secret_cree_le)}` : ''}</span>
                    : <span className="text-amber-700">À enrôler</span>}
                </td>
                <td className="px-4 py-3 text-right">
                  <div className="flex items-center justify-end gap-1">
                    <button onClick={() => enroler.mutate(p)} disabled={enroler.isPending}
                      className="p-1.5 rounded-lg hover:bg-blue-50 text-gray-400 hover:text-blue-600" title={p.enrole ? 'Enrôler de nouveau' : 'Enrôler'} aria-label={p.enrole ? `Enrôler de nouveau ${p.nom}` : `Enrôler ${p.nom}`}>
                      <KeyRound size={14} />
                    </button>
                    {!!p.enrole && (
                      <button onClick={() => setRevocation(p)}
                        className="p-1.5 rounded-lg hover:bg-red-50 text-gray-400 hover:text-red-600" title="Révoquer le secret" aria-label={`Révoquer le secret de ${p.nom}`}>
                        <Lock size={14} />
                      </button>
                    )}
                    {p.statut !== 'hors_service' && (
                      <button onClick={() => toggleStatut.mutate({ id: p.id, statut: 'hors_service' })}
                        className="p-1.5 rounded-lg hover:bg-amber-50 text-gray-400 hover:text-amber-600" title="Mettre hors service">
                        <AlertTriangle size={14} />
                      </button>
                    )}
                    {p.statut === 'hors_service' && (
                      <button onClick={() => toggleStatut.mutate({ id: p.id, statut: 'libre' })}
                        className="p-1.5 rounded-lg hover:bg-green-50 text-gray-400 hover:text-green-600" title="Remettre en service">
                        <CheckCircle2 size={14} />
                      </button>
                    )}
                    <button onClick={() => { setEditing(p); setIsNew(false) }}
                      className="p-1.5 rounded-lg hover:bg-blue-50 text-gray-400 hover:text-blue-600" title="Modifier">
                      <Edit2 size={14} />
                    </button>
                    <button onClick={() => setSuppression(p)}
                      className="p-1.5 rounded-lg hover:bg-red-50 text-gray-400 hover:text-red-600" title="Supprimer">
                      <Trash2 size={14} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {postes.length === 0 && (
              <tr><td colSpan={9} className="px-4 py-8 text-center text-gray-400 text-sm">Aucun poste configuré</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {suppression && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={() => setSuppression(null)}>
          <div role="dialog" aria-modal="true" className="bg-white rounded-2xl p-6 w-full max-w-sm shadow-2xl" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-bold text-gray-900 mb-2">Supprimer {suppression.nom} ?</h3>
            <p className="text-sm text-gray-500 mb-5">Ses sessions disparaissent avec lui. Le journal légal garde ses lignes, sans le nom du poste. Pour une panne, préférez « hors service ».</p>
            <div className="flex gap-3">
              <button onClick={() => setSuppression(null)} className="btn-secondary flex-1">Annuler</button>
              <button onClick={() => deleteMut.mutate(suppression.id)} disabled={deleteMut.isPending} className="btn-primary flex-1">Supprimer</button>
            </div>
          </div>
        </div>
      )}

      {enrolement && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 px-4" onClick={() => setEnrolement(null)}>
          <div role="dialog" aria-modal="true" className="bg-white rounded-2xl p-6 w-full max-w-md shadow-2xl" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-bold text-gray-900 mb-2">Enrôler {enrolement.poste.nom}</h3>
            <p className="text-sm text-gray-500 mb-4">Saisissez ce code sur l’écran du poste. Le poste reçoit alors son secret, que personne d’autre ne voit. Le code sert une seule fois, pendant {enrolement.minutes} minutes.</p>
            <p className="text-2xl font-mono font-bold tracking-widest text-center bg-amber-50 border border-amber-200 rounded-lg p-4 mb-4 select-all break-all" role="status">{enrolement.code}</p>
            {!!enrolement.poste.enrole && <p className="text-xs text-amber-800 mb-4">Le secret actuel reste valable jusqu’à la saisie de ce code, puis cesse de valoir.</p>}
            <button onClick={() => { setEnrolement(null); qc.invalidateQueries({ queryKey: ['kiosk-postes'] }) }} className="btn-primary w-full">Fermer</button>
          </div>
        </div>
      )}

      {revocation && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 px-4" onClick={() => setRevocation(null)}>
          <div role="dialog" aria-modal="true" className="bg-white rounded-2xl p-6 w-full max-w-sm shadow-2xl" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-bold text-gray-900 mb-2">Révoquer le secret de {revocation.nom} ?</h3>
            <p className="text-sm text-gray-500 mb-5">Le poste cesse aussitôt d’être reconnu, et la session en cours sur ce poste se ferme. Il faudra l’enrôler de nouveau pour le remettre en service.</p>
            <div className="flex gap-3">
              <button onClick={() => setRevocation(null)} className="btn-secondary flex-1">Annuler</button>
              <button onClick={() => revoquer.mutate(revocation.id)} disabled={revoquer.isPending} className="btn-primary flex-1">Révoquer</button>
            </div>
          </div>
        </div>
      )}

      {/* Edit/Create modal */}
      {editing && (
        <PosteModal
          poste={editing}
          isNew={isNew}
          sites={sites}
          profils={profils}
          onSave={(data) => saveMut.mutate(data)}
          onClose={() => setEditing(null)}
          saving={saveMut.isPending}
          error={saveMut.isError ? ((saveMut.error as any)?.response?.data?.detail || 'Erreur') : null}
        />
      )}
    </>
  )
}

function PosteModal({ poste, isNew, sites, profils, onSave, onClose, saving, error }: {
  poste: Partial<Poste>; isNew: boolean; sites: Site[]; profils: ProfilKiosk[];
  onSave: (data: any) => void; onClose: () => void; saving: boolean; error: string | null;
}) {
  const uid = useId()
  const [form, setForm] = useState({
    id: poste.id,
    nom: poste.nom || '',
    adresse_ip: poste.adresse_ip || '',
    adresse_mac: poste.adresse_mac || '',
    site_id: poste.site_id || '',
    emplacement: poste.emplacement || '',
    profil_filtrage: poste.profil_filtrage || 'adulte',
    mode_acces: poste.mode_acces || 'mixte',
  })

  const set = (k: string, v: any) => setForm(f => ({ ...f, [k]: v }))

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={onClose}>
      <div className="bg-white rounded-2xl p-6 w-full max-w-md shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-gray-900">{isNew ? 'Ajouter un poste' : 'Modifier le poste'}</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
        </div>

        <div className="space-y-3">
          <div>
            <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Nom *</label>
            <input id={`${uid}-1`} value={form.nom} onChange={e => set('nom', e.target.value)} className="input" placeholder="ex: Poste 1" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-600 block mb-1">Adresse IP</label>
              <input id={`${uid}-2`} value={form.adresse_ip} onChange={e => set('adresse_ip', e.target.value)}
                className="input font-mono" placeholder="192.168.1.100" />
            </div>
            <div>
              <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-600 block mb-1">Adresse MAC</label>
              <input id={`${uid}-3`} value={form.adresse_mac} onChange={e => set('adresse_mac', e.target.value)}
                className="input font-mono" placeholder="AA:BB:CC:DD:EE:FF" />
            </div>
          </div>
          <div>
            <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-600 block mb-1">Site</label>
            <select id={`${uid}-4`} value={form.site_id} onChange={e => set('site_id', e.target.value ? Number(e.target.value) : null)} className="input">
              <option value="">Aucun</option>
              {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor={`${uid}-5`} className="text-xs font-medium text-gray-600 block mb-1">Emplacement</label>
            <input id={`${uid}-5`} value={form.emplacement} onChange={e => set('emplacement', e.target.value)}
              className="input" placeholder="ex: Salle multimédia, RDC" />
          </div>
          <div>
            <label htmlFor={`${uid}-6`} className="text-xs font-medium text-gray-600 block mb-1">Profil de filtrage</label>
            <select id={`${uid}-6`} value={form.profil_filtrage} onChange={e => set('profil_filtrage', e.target.value)} className="input">
              {profils.filter(p => (p.pour_poste && p.actif) || p.code === form.profil_filtrage).map(p => (
                <option key={p.code} value={p.code}>{p.libelle}</option>
              ))}
            </select>
            <p className="text-xs text-gray-400 mt-1">Le plus strict du poste et du lecteur s'applique. Les profils se règlent dans l'onglet Droits.</p>
          </div>
          <div>
            <label htmlFor={`${uid}-7`} className="text-xs font-medium text-gray-600 block mb-1">Accès</label>
            <select id={`${uid}-7`} value={form.mode_acces} onChange={e => set('mode_acces', e.target.value)} className="input">
              {Object.entries(MODES_ACCES).map(([code, libelle]) => <option key={code} value={code}>{libelle}</option>)}
            </select>
          </div>
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-xs rounded-lg p-3 mt-4">{error}</div>
        )}

        <div className="flex gap-3 mt-6">
          <button onClick={onClose} className="btn-secondary flex-1">Annuler</button>
          <button onClick={() => onSave(form)} disabled={saving || !form.nom}
            className="btn-primary flex-1">
            {saving ? 'Enregistrement...' : isNew ? 'Créer' : 'Enregistrer'}
          </button>
        </div>
      </div>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  TAB: Réservations
// ══════════════════════════════════════════════════════════════════════════════

function ReservationsTab() {
  const qc = useQueryClient()
  const [dateFilter, setDateFilter] = useState(new Date().toISOString().slice(0, 10))
  const [siteFilter, setSiteFilter] = useState('')
  const [showForm, setShowForm] = useState(false)

  const { data: sites = [] } = useQuery<Site[]>({
    queryKey: ['sites'],
    queryFn: () => axios.get('/api/sites').then(r => r.data),
  })

  const params: any = {}
  if (dateFilter) params.date = dateFilter
  if (siteFilter) params.site_id = siteFilter

  const { data: reservations = [] } = useQuery<Reservation[]>({
    queryKey: ['kiosk-reservations', dateFilter, siteFilter],
    queryFn: () => axios.get('/api/kiosk/reservations', { params }).then(r => r.data),
  })
  const { sorted: sortedResas, sort, toggle: sortBy } = useSort<Reservation>(reservations)

  const cancelMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/kiosk/reservations/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['kiosk-reservations'] }),
  })

  const RESA_COLORS: Record<string, string> = {
    confirmee: 'bg-green-50 text-green-700',
    annulee: 'bg-gray-100 text-gray-500',
    utilisee: 'bg-blue-50 text-blue-700',
    expiree: 'bg-amber-50 text-amber-700',
  }

  return (
    <>
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-3">
          <input type="date" value={dateFilter} onChange={e => setDateFilter(e.target.value)}
            className="input w-auto" />
          <select value={siteFilter} onChange={e => setSiteFilter(e.target.value)} className="input w-auto">
            <option value="">Tous les sites</option>
            {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
        </div>
        <button onClick={() => setShowForm(true)} className="btn-primary flex items-center gap-2">
          <Plus size={14} /> Nouvelle réservation
        </button>
      </div>

      <div className="bg-white rounded-xl border border-gray-100 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100">
            <tr>
              <SortHeader label="Usager" sortKey="usager_nom" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Poste" sortKey="poste_nom" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Site" sortKey="site_nom" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Date" sortKey="date_resa" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Horaire" sortKey="heure_debut" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <SortHeader label="Statut" sortKey="statut" sort={sort} onSort={sortBy} className="text-left px-4 py-3 text-xs font-medium text-gray-500" />
              <th className="text-right px-4 py-3 text-xs font-medium text-gray-500">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {sortedResas.map(r => (
              <tr key={r.id} className="hover:bg-gray-50/50">
                <td className="px-4 py-3">
                  <p className="font-medium text-gray-900">{r.usager_prenom} {r.usager_nom}</p>
                  <p className="text-xs text-gray-400">{r.usager_numero}</p>
                </td>
                <td className="px-4 py-3 text-gray-500">{r.poste_nom || ''}</td>
                <td className="px-4 py-3 text-gray-500">{r.site_nom}</td>
                <td className="px-4 py-3 text-gray-500">{dateFr(r.date_resa)}</td>
                <td className="px-4 py-3 text-gray-500">
                  de {r.heure_debut?.slice(0, 5)} à {r.heure_fin?.slice(0, 5)}
                </td>
                <td className="px-4 py-3">
                  <span className={clsx('text-xs px-2 py-0.5 rounded-full font-medium', RESA_COLORS[r.statut] || 'bg-gray-100 text-gray-600')}>
                    {STATUTS_RESERVATION[r.statut] || r.statut}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  {r.statut === 'confirmee' && (
                    <button onClick={() => cancelMut.mutate(r.id)}
                      className="p-1.5 rounded-lg hover:bg-red-50 text-gray-400 hover:text-red-600" title="Annuler">
                      <XCircle size={14} />
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {reservations.length === 0 && (
              <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400 text-sm">Aucune réservation pour cette date</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {showForm && <ReservationModal sites={sites} onClose={() => setShowForm(false)} />}
    </>
  )
}

function ReservationModal({ sites, onClose }: { sites: Site[]; onClose: () => void }) {
  const uid = useId()
  const qc = useQueryClient()
  const [search, setSearch] = useState('')
  const [results, setResults] = useState<any[]>([])
  const [selected, setSelected] = useState<any>(null)
  const [form, setForm] = useState({
    site_id: sites[0]?.id || '',
    date_resa: new Date().toISOString().slice(0, 10),
    heure_debut: '09:00',
    heure_fin: '10:00',
    poste_id: '',
  })

  const { data: postes = [] } = useQuery<Poste[]>({
    queryKey: ['kiosk-postes'],
    queryFn: () => axios.get('/api/kiosk/postes').then(r => r.data),
  })

  const doSearch = useCallback(async () => {
    if (search.length < 2) return
    try {
      const r = await axios.get('/api/usagers', { params: { q: search, limit: 10 } })
      setResults(r.data.items || r.data || [])
    } catch { setResults([]) }
  }, [search])

  useEffect(() => {
    const t = setTimeout(doSearch, 400)
    return () => clearTimeout(t)
  }, [doSearch])

  const saveMut = useMutation({
    mutationFn: () => axios.post('/api/kiosk/reservations', {
      usager_id: selected.id,
      site_id: Number(form.site_id),
      date_resa: form.date_resa,
      heure_debut: form.heure_debut,
      heure_fin: form.heure_fin,
      poste_id: form.poste_id ? Number(form.poste_id) : null,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['kiosk-reservations'] })
      onClose()
    },
  })

  const filteredPostes = postes.filter(p => !form.site_id || p.site_id === Number(form.site_id))

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={onClose}>
      <div className="bg-white rounded-2xl p-6 w-full max-w-md shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-gray-900">Nouvelle réservation</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
        </div>

        {!selected ? (
          <>
            <div className="relative mb-3">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input value={search} onChange={e => setSearch(e.target.value)}
                placeholder="Rechercher un usager..." className="input pl-9" autoFocus />
            </div>
            <div className="max-h-48 overflow-y-auto space-y-1">
              {results.map((u: any) => (
                <button key={u.id} onClick={() => setSelected(u)}
                  className="w-full text-left px-3 py-2 rounded-lg hover:bg-gray-50">
                  <p className="text-sm font-medium text-gray-900">{u.prenom} {u.nom}</p>
                  <p className="text-xs text-gray-400">{u.numero}</p>
                </button>
              ))}
            </div>
          </>
        ) : (
          <>
            <div className="bg-gray-50 rounded-lg p-3 mb-4">
              <p className="text-sm font-medium text-gray-900">{selected.prenom} {selected.nom}</p>
              <p className="text-xs text-gray-400">Carte : {selected.numero}</p>
              <button onClick={() => setSelected(null)} className="text-xs text-primary mt-1">Changer</button>
            </div>

            <div className="space-y-3">
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Site</label>
                <select id={`${uid}-1`} value={form.site_id} onChange={e => setForm(f => ({ ...f, site_id: e.target.value }))} className="input">
                  {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-600 block mb-1">Poste (optionnel)</label>
                <select id={`${uid}-2`} value={form.poste_id} onChange={e => setForm(f => ({ ...f, poste_id: e.target.value }))} className="input">
                  <option value="">Premier poste libre</option>
                  {filteredPostes.map(p => <option key={p.id} value={p.id}>{p.nom}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-600 block mb-1">Date</label>
                <input id={`${uid}-3`} type="date" value={form.date_resa}
                  onChange={e => setForm(f => ({ ...f, date_resa: e.target.value }))} className="input" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-600 block mb-1">Début</label>
                  <input id={`${uid}-4`} type="time" value={form.heure_debut}
                    onChange={e => setForm(f => ({ ...f, heure_debut: e.target.value }))} className="input" />
                </div>
                <div>
                  <label htmlFor={`${uid}-5`} className="text-xs font-medium text-gray-600 block mb-1">Fin</label>
                  <input id={`${uid}-5`} type="time" value={form.heure_fin}
                    onChange={e => setForm(f => ({ ...f, heure_fin: e.target.value }))} className="input" />
                </div>
              </div>
            </div>

            {saveMut.isError && (
              <div className="bg-red-50 border border-red-200 text-red-700 text-xs rounded-lg p-3 mt-4">
                {(saveMut.error as any)?.response?.data?.detail || 'Erreur'}
              </div>
            )}

            <div className="flex gap-3 mt-6">
              <button onClick={onClose} className="btn-secondary flex-1">Annuler</button>
              <button onClick={() => saveMut.mutate()} disabled={saveMut.isPending}
                className="btn-primary flex-1">
                {saveMut.isPending ? 'En cours...' : 'Réserver'}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  TAB: Statistiques
// ══════════════════════════════════════════════════════════════════════════════

function StatsTab() {
  const { data: stats } = useQuery<Stats>({
    queryKey: ['kiosk-stats'],
    queryFn: () => axios.get('/api/kiosk/stats').then(r => r.data),
  })
  const { data: sessions = [] } = useQuery<Session[]>({
    queryKey: ['kiosk-sessions-today'],
    queryFn: () => axios.get('/api/kiosk/sessions', { params: { statut: 'en_cours' } }).then(r => r.data),
  })
  const { data: sites = [] } = useQuery<Site[]>({
    queryKey: ['sites'],
    queryFn: () => axios.get('/api/sites').then(r => r.data),
  })
  const { sorted: sortedSessions, sort, toggle: sortBy } = useSort<Session>(sessions, '', 'asc', {
    usager: (s: Session) => `${s.usager_prenom ?? ''} ${s.usager_nom ?? ''}`.trim(),
  })

  if (!stats) return <div className="text-gray-400 text-sm">Chargement...</div>

  return (
    <div className="space-y-6">
      {/* Stats cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Postes actifs" value={stats.postes_total} icon={Monitor} />
        <StatCard label="Postes libres" value={stats.postes_libres} icon={CheckCircle2} color="text-green-600" />
        <StatCard label="Sessions aujourd'hui" value={stats.sessions_aujourd_hui} icon={Users} color="text-blue-600" />
        <StatCard label="Temps moyen" value={`${stats.temps_moyen_minutes} min`} icon={Clock} />
      </div>

      {/* Current sessions */}
      <div className="bg-white rounded-xl border border-gray-100 overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-100">
          <h3 className="text-sm font-semibold text-gray-800">Sessions en cours</h3>
        </div>
        {sessions.length > 0 ? (
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b border-gray-100">
              <tr>
                <SortHeader label="Poste" sortKey="poste_nom" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                <SortHeader label="Usager" sortKey="usager" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                <SortHeader label="Début" sortKey="debut" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                <SortHeader label="Fin prévue" sortKey="fin_prevue" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                <SortHeader label="Restant" sortKey="fin_prevue" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {sortedSessions.map(s => (
                <tr key={s.id}>
                  <td className="px-4 py-2 font-medium text-gray-900">{s.poste_nom}</td>
                  <td className="px-4 py-2 text-gray-600">{s.usager_prenom} {s.usager_nom}</td>
                  <td className="px-4 py-2 text-gray-500 text-xs">{new Date(s.debut).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}</td>
                  <td className="px-4 py-2 text-gray-500 text-xs">{new Date(s.fin_prevue).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}</td>
                  <td className="px-4 py-2">
                    <span className={clsx('text-xs font-medium',
                      (s.minutes_restantes ?? 0) < 10 ? 'text-red-600' : 'text-blue-600'
                    )}>
                      {s.minutes_restantes ?? 0} min
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="px-4 py-6 text-sm text-gray-400 text-center">Aucune session en cours</p>
        )}
      </div>

      <BilanUsage sites={sites} />
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  TAB: Logs (traçabilité légale)
// ══════════════════════════════════════════════════════════════════════════════

const EVENT_LABELS: Record<string, { label: string; color: string }> = {
  connexion:    { label: 'Connexion',    color: 'bg-green-100 text-green-700' },
  deconnexion:  { label: 'Déconnexion',  color: 'bg-blue-100 text-blue-700' },
  echec_auth:   { label: 'Échec d’identification', color: 'bg-red-100 text-red-700' },
  expiration:   { label: 'Expiration',   color: 'bg-amber-100 text-amber-700' },
  prolongation: { label: 'Prolongation', color: 'bg-purple-100 text-purple-700' },
}

function LogsTab() {
  const uid = useId()
  const today = new Date().toISOString().slice(0, 10)
  const [filters, setFilters] = useState({ date_debut: today, date_fin: today, type_evenement: '', numero_carte: '' })
  const params: Record<string, string> = {}
  if (filters.date_debut) params.date_debut = filters.date_debut
  if (filters.date_fin) params.date_fin = filters.date_fin
  if (filters.type_evenement) params.type_evenement = filters.type_evenement
  if (filters.numero_carte) params.numero_carte = filters.numero_carte

  const { data: logs = [], isLoading } = useQuery<LogEntry[]>({
    queryKey: ['kiosk-logs', params],
    queryFn: () => axios.get('/api/kiosk/logs', { params }).then(r => r.data),
  })
  const { sorted: sortedLogs, sort, toggle: sortBy } = useSort<LogEntry>(logs)

  const { data: logStats } = useQuery<{ periode_jours: number; par_type: Record<string, number>; cartes_distinctes_echec: number }>({
    queryKey: ['kiosk-logs-stats'],
    queryFn: () => axios.get('/api/kiosk/logs/stats', { params: { jours: 30 } }).then(r => r.data),
  })

  const exportCSV = () => {
    const header = 'Date;Type;Carte;Usager;Poste;Adresse IP;Détails\n'
    const rows = logs.map(l => [
      l.created_at, l.type_evenement, l.numero_carte || '',
      l.usager_prenom && l.usager_nom ? `${l.usager_prenom} ${l.usager_nom}` : '',
      l.poste_nom || '', l.adresse_ip || '',
      l.details ? JSON.stringify(l.details) : '',
    ].join(';')).join('\n')
    const blob = new Blob([header + rows], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = `kiosk-logs-${filters.date_debut}.csv`; a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      {/* Stats 30 jours */}
      {logStats && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
          <StatCard label="Connexions (30j)" value={logStats.par_type.connexion || 0} icon={CheckCircle2} color="text-green-600" />
          <StatCard label="Déconnexions (30j)" value={logStats.par_type.deconnexion || 0} icon={XCircle} color="text-blue-600" />
          <StatCard label="Expirations (30j)" value={logStats.par_type.expiration || 0} icon={Clock} color="text-amber-600" />
          <StatCard label="Échecs d’identification (30j)" value={logStats.par_type.echec_auth || 0} icon={AlertTriangle} color="text-red-600" />
          <StatCard label="Cartes en échec" value={logStats.cartes_distinctes_echec} icon={Shield} color="text-red-600" />
        </div>
      )}

      {/* Filtres */}
      <div className="bg-white rounded-xl border border-gray-100 p-4">
        <div className="flex items-center gap-4 flex-wrap">
          <div>
            <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-500 block mb-1">Du</label>
            <input id={`${uid}-1`} type="date" value={filters.date_debut}
              onChange={e => setFilters(f => ({ ...f, date_debut: e.target.value }))}
              className="input text-sm" />
          </div>
          <div>
            <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-500 block mb-1">Au</label>
            <input id={`${uid}-2`} type="date" value={filters.date_fin}
              onChange={e => setFilters(f => ({ ...f, date_fin: e.target.value }))}
              className="input text-sm" />
          </div>
          <div>
            <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-500 block mb-1">Type</label>
            <select id={`${uid}-3`} value={filters.type_evenement}
              onChange={e => setFilters(f => ({ ...f, type_evenement: e.target.value }))}
              className="input text-sm">
              <option value="">Tous</option>
              <option value="connexion">Connexion</option>
              <option value="deconnexion">Déconnexion</option>
              <option value="echec_auth">Échec d’identification</option>
              <option value="expiration">Expiration</option>
              <option value="prolongation">Prolongation</option>
            </select>
          </div>
          <div>
            <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-500 block mb-1">N° carte</label>
            <input id={`${uid}-4`} value={filters.numero_carte}
              onChange={e => setFilters(f => ({ ...f, numero_carte: e.target.value }))}
              placeholder="Recherche..." className="input text-sm" />
          </div>
          <div className="ml-auto self-end">
            <button onClick={exportCSV} className="btn-secondary flex items-center gap-2 text-xs">
              <Download size={13} /> Export CSV
            </button>
          </div>
        </div>
      </div>

      {/* Table logs */}
      <div className="bg-white rounded-xl border border-gray-100 overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-100 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-gray-800 flex items-center gap-2">
            <Shield size={14} className="text-gray-400" />
            Journal de traçabilité : {logs.length} entrée{logs.length > 1 ? 's' : ''}
          </h3>
          <span className="text-[10px] text-gray-400">Décret n°2006-358 : conservation 1 an</span>
        </div>

        {isLoading ? (
          <p className="px-4 py-6 text-sm text-gray-400 text-center">Chargement...</p>
        ) : logs.length === 0 ? (
          <p className="px-4 py-6 text-sm text-gray-400 text-center">Aucun événement sur cette période</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 border-b border-gray-100">
                <tr>
                  <SortHeader label="Date/Heure" sortKey="created_at" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                  <SortHeader label="Type" sortKey="type_evenement" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                  <SortHeader label="N° Carte" sortKey="numero_carte" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                  <SortHeader label="Usager" sortKey="usager_nom" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                  <SortHeader label="Poste" sortKey="poste_nom" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                  <SortHeader label="Adresse IP" sortKey="adresse_ip" sort={sort} onSort={sortBy} className="text-left px-4 py-2 text-xs font-medium text-gray-500" />
                  <th className="text-left px-4 py-2 text-xs font-medium text-gray-500">Détails</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {sortedLogs.map(l => {
                  const ev = EVENT_LABELS[l.type_evenement] || { label: l.type_evenement, color: 'bg-gray-100 text-gray-700' }
                  return (
                    <tr key={l.id} className={l.type_evenement === 'echec_auth' ? 'bg-red-50/30' : ''}>
                      <td className="px-4 py-2 text-xs text-gray-500 whitespace-nowrap">
                        {new Date(l.created_at).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                      </td>
                      <td className="px-4 py-2">
                        <span className={clsx('px-2 py-0.5 rounded-full text-xs font-medium', ev.color)}>{ev.label}</span>
                      </td>
                      <td className="px-4 py-2 text-xs font-mono text-gray-600">{l.numero_carte || ''}</td>
                      <td className="px-4 py-2 text-xs text-gray-600">
                        {l.usager_prenom && l.usager_nom ? `${l.usager_prenom} ${l.usager_nom}` : ''}
                      </td>
                      <td className="px-4 py-2 text-xs text-gray-600">{l.poste_nom || ''}</td>
                      <td className="px-4 py-2 text-xs font-mono text-gray-500">{l.adresse_ip || ''}</td>
                      <td className="px-4 py-2 text-xs text-gray-400">
                        {l.details ? Object.entries(l.details).map(([k, v]) => `${k}: ${v}`).join(', ') : ''}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Info légale */}
      <div className="bg-amber-50 border border-amber-100 rounded-xl p-4">
        <h4 className="text-sm font-semibold text-amber-800 mb-2 flex items-center gap-2">
          <Shield size={14} /> Obligations légales
        </h4>
        <ul className="space-y-1 text-xs text-amber-700">
          <li>Décret n°2006-358 du 24 mars 2006 : conservation des données de connexion pendant 1 an.</li>
          <li>Les données enregistrées : identifiant usager, date/heure, durée, poste utilisé, adresse IP.</li>
          <li>Ces données ne peuvent être communiquées qu'aux autorités judiciaires sur réquisition.</li>
          <li>Export CSV disponible pour répondre aux réquisitions judiciaires.</li>
        </ul>
      </div>
    </div>
  )
}

// ══════════════════════════════════════════════════════════════════════════════
//  TAB: PXE Configuration
// ══════════════════════════════════════════════════════════════════════════════

function PxeTab() {
  const { data } = useQuery<{ config: string; config_dnsmasq: string; count: number }>({
    queryKey: ['kiosk-pxe'],
    queryFn: () => axios.get('/api/kiosk/pxe-config').then(r => r.data),
  })
  const [format, setFormat] = useState<'dnsmasq' | 'isc'>('dnsmasq')
  const [copied, setCopied] = useState(false)
  const texte = format === 'dnsmasq' ? data?.config_dnsmasq : data?.config

  const copyConfig = () => {
    if (texte) {
      navigator.clipboard.writeText(texte)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    }
  }

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-gray-100 overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-100 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-gray-800">Adresses fixes des postes</h3>
            <p className="text-xs text-gray-400 mt-0.5">{data?.count ?? 0} poste(s) avec adresses MAC et IP</p>
          </div>
          <div className="flex items-center gap-2">
            <select aria-label="Format de la configuration" value={format} onChange={e => setFormat(e.target.value as 'dnsmasq' | 'isc')} className="input w-auto text-xs">
              <option value="dnsmasq">dnsmasq</option>
              <option value="isc">ISC dhcpd</option>
            </select>
            <button onClick={copyConfig} className="btn-secondary flex items-center gap-2 text-xs">
              {copied ? <CheckCircle2 size={13} className="text-green-600" /> : <Copy size={13} />}
              {copied ? 'Copié' : 'Copier'}
            </button>
          </div>
        </div>
        <div className="p-4">
          {texte ? (
            <pre className="bg-gray-900 text-green-300 text-xs rounded-xl p-4 overflow-x-auto font-mono leading-relaxed whitespace-pre-wrap">
              {texte}
            </pre>
          ) : (
            <p className="text-sm text-gray-400 text-center py-6">
              Aucun poste avec adresse MAC et IP configurées.
              Ajoutez des postes avec ces informations dans l'onglet Postes.
            </p>
          )}
        </div>
      </div>

      <div className="bg-blue-50 border border-blue-100 rounded-xl p-4">
        <h4 className="text-sm font-semibold text-blue-800 mb-2">Mise en service du démarrage réseau</h4>
        <ol className="space-y-1.5 text-xs text-blue-700 list-decimal list-inside">
          <li>Sur le serveur de démarrage, lancez <code className="bg-blue-100 px-1 rounded">kiosk/pxe/installer-serveur-pxe.sh</code>.</li>
          <li>Construisez l'image avec <code className="bg-blue-100 px-1 rounded">kiosk/image/build-image.sh --serveur …</code> : l'image ne porte aucun secret.</li>
          <li>Copiez la configuration ci-dessus dans <code className="bg-blue-100 px-1 rounded">/etc/dnsmasq.d/quadrikiosk-postes.conf</code> et relancez dnsmasq.</li>
          <li>Activez le démarrage réseau dans le BIOS ou l'UEFI de chaque poste, et créez sur son disque une partition étiquetée <code className="bg-blue-100 px-1 rounded">QKPOSTE</code>.</li>
          <li>Enrôlez chaque poste depuis l'onglet Postes : le code se saisit sur l'écran du poste.</li>
        </ol>
        <p className="text-xs text-blue-700 mt-2">La procédure détaillée se trouve dans Documentation, Postes Internet, Image de démarrage.</p>
        <p className="text-xs text-blue-700 mt-2">Postes Windows existants : sans démarrage réseau, lancez sur chaque poste <code className="bg-blue-100 px-1 rounded">kiosk/windows/installer-poste.ps1 -Serveur …</code> en administrateur, puis enrôlez-le de même. Voir Documentation, Postes Internet, Postes sous Windows.</p>
      </div>
    </div>
  )
}
