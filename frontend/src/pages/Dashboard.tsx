import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { useSite } from '../contexts/SiteContext'
import { useNavigate } from 'react-router-dom'
import { BookOpen, Users, Library, AlertTriangle, TrendingUp, Clock, CheckCircle2, RefreshCw } from 'lucide-react'
import { clsx } from 'clsx'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

interface Retard { usager: string; numero: string; titre: string; date_retour_prevue: string; retard_jours: number }

interface Stats {
  fonds: { notices: number; exemplaires: number; disponibles: number }
  usagers: { total: number; expires_bientot: number; expires_depasses: number }
  circulation: { prets_aujourd_hui: number; retours_aujourd_hui: number; en_cours: number; retards: number }
  serie_7j: { date: string; prets: number; retours: number }[]
  top_retards: Retard[]
  top_expirations: { nom: string; numero: string; date_expiration: string; jours_restants: number }[]
}

const JOURS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.']

function fmtDate(s: string) {
  const d = new Date(s); return `${d.getDate()}/${d.getMonth()+1}`
}
function fmtJour(s: string) {
  return JOURS[new Date(s).getDay()]
}

export default function Dashboard() {
  const nav = useNavigate()
  const { siteActif, sites } = useSite()
  const { data, isLoading, isError, refetch } = useQuery<Stats>({
    queryKey: ['dashboard', siteActif?.id],
    queryFn: () => axios.get('/api/dashboard/stats', { params: { site_id: siteActif?.id || undefined } }).then(r => r.data),
    refetchInterval: 60_000,
  })

  if (isLoading) return (
    <div className="flex items-center justify-center h-full text-gray-300">
      <RefreshCw size={20} className="animate-spin mr-2" /> Chargement…
    </div>
  )
  if (isError || (!isLoading && !data)) return (
    <div className="flex flex-col items-center justify-center h-full gap-3 text-gray-400">
      <AlertTriangle size={24} className="text-red-400"/>
      <p className="text-sm">Impossible de charger le tableau de bord</p>
      <button onClick={() => refetch()} className="text-xs text-primary hover:underline flex items-center gap-1">
        <RefreshCw size={12}/> Réessayer
      </button>
    </div>
  )

  if (!data) return null
  const { fonds, usagers, circulation, serie_7j, top_retards, top_expirations } = data
  const maxBar = Math.max(...serie_7j.map(d => Math.max(d.prets, d.retours)), 1)

  return (
    <div className="p-6 space-y-6 overflow-auto h-full bg-surface">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Tableau de bord{siteActif && sites.length > 1 ? <span className="text-lg font-normal text-gray-400 ml-2"> : {siteActif.nom}</span> : null}</h1>
          <p className="text-sm text-gray-400 mt-0.5">{new Date().toLocaleDateString('fr-FR', { weekday:'long', day:'numeric', month:'long', year:'numeric' })}</p>
        </div>
        <button onClick={() => refetch()} className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-gray-600 px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-white transition-colors">
          <RefreshCw size={12}/> Actualiser
        </button>
      </div>

      {/* KPIs ligne 1 : Activité du jour */}
      <div>
        <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">Aujourd'hui</p>
        <div className="grid grid-cols-4 gap-4">
          <KPI icon={TrendingUp} label="Prêtés" value={circulation.prets_aujourd_hui} color="primary" onClick={() => nav('/pret')} />
          <KPI icon={CheckCircle2} label="Retournés" value={circulation.retours_aujourd_hui} color="green" onClick={() => nav('/pret')} />
          <KPI icon={Library} label="En cours" value={circulation.en_cours} color="blue" onClick={() => nav('/pret')} />
          <KPI icon={AlertTriangle} label="En retard" value={circulation.retards} color={circulation.retards > 0 ? 'red' : 'gray'} onClick={() => nav('/pret')} />
        </div>
      </div>

      {/* KPIs ligne 2 : Fonds + Usagers */}
      <div className="grid grid-cols-2 gap-4">
        {/* Fonds */}
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <div className="flex items-center gap-2 mb-4">
            <BookOpen size={15} className="text-primary"/>
            <span className="text-sm font-semibold text-gray-700">Fonds documentaire</span>
          </div>
          <div className="grid grid-cols-3 gap-3 text-center">
            <div>
              <p className="text-2xl font-bold text-gray-900">{fonds.notices.toLocaleString('fr')}</p>
              <p className="text-xs text-gray-400 mt-0.5">Notices</p>
            </div>
            <div>
              <p className="text-2xl font-bold text-gray-900">{fonds.exemplaires.toLocaleString('fr')}</p>
              <p className="text-xs text-gray-400 mt-0.5">Exemplaires</p>
            </div>
            <div>
              <p className="text-2xl font-bold text-green-600">{fonds.disponibles.toLocaleString('fr')}</p>
              <p className="text-xs text-gray-400 mt-0.5">Disponibles</p>
            </div>
          </div>
        </div>

        {/* Usagers */}
        <div className="bg-white rounded-xl border border-gray-200 p-5 cursor-pointer hover:border-primary/30 transition-colors" onClick={() => nav('/usagers')}>
          <div className="flex items-center gap-2 mb-4">
            <Users size={15} className="text-primary"/>
            <span className="text-sm font-semibold text-gray-700">Usagers</span>
          </div>
          <div className="grid grid-cols-3 gap-3 text-center">
            <div>
              <p className="text-2xl font-bold text-gray-900">{usagers.total.toLocaleString('fr')}</p>
              <p className="text-xs text-gray-400 mt-0.5">Actifs</p>
            </div>
            <div>
              <p className={clsx('text-2xl font-bold', usagers.expires_bientot > 0 ? 'text-orange-500' : 'text-gray-900')}>{usagers.expires_bientot}</p>
              <p className="text-xs text-gray-400 mt-0.5">Expirent &lt;30j</p>
            </div>
            <div>
              <p className={clsx('text-2xl font-bold', usagers.expires_depasses > 0 ? 'text-red-500' : 'text-gray-900')}>{usagers.expires_depasses}</p>
              <p className="text-xs text-gray-400 mt-0.5">Expirés</p>
            </div>
          </div>
        </div>
      </div>

      {/* Graphe 7 jours + tableaux */}
      <div className="grid grid-cols-3 gap-4">
        {/* Graphe */}
        <div className="col-span-2 bg-white rounded-xl border border-gray-200 p-5">
          <p className="text-sm font-semibold text-gray-700 mb-4">Activité : 7 derniers jours</p>
          <div className="flex items-end gap-2 h-32">
            {serie_7j.map((d, i) => (
              <div key={i} className="flex-1 flex flex-col items-center gap-1">
                <div className="w-full flex gap-0.5 items-end" style={{height: '96px'}}>
                  <div
                    className="flex-1 bg-primary/70 rounded-t-sm transition-all"
                    style={{height: `${Math.round((d.prets / maxBar) * 96)}px`, minHeight: d.prets > 0 ? '3px' : '0'}}
                    title={`${d.prets} prêt${d.prets > 1 ? 's' : ''}`}
                  />
                  <div
                    className="flex-1 bg-green-400/70 rounded-t-sm transition-all"
                    style={{height: `${Math.round((d.retours / maxBar) * 96)}px`, minHeight: d.retours > 0 ? '3px' : '0'}}
                    title={`${d.retours} retour${d.retours > 1 ? 's' : ''}`}
                  />
                </div>
                <p className="text-xs text-gray-400">{fmtJour(d.date)}</p>
                <p className="text-xs text-gray-300">{fmtDate(d.date)}</p>
              </div>
            ))}
          </div>
          <div className="flex gap-4 mt-3">
            <span className="flex items-center gap-1.5 text-xs text-gray-400"><span className="w-3 h-2 bg-primary/70 rounded-sm inline-block"/>Prêts</span>
            <span className="flex items-center gap-1.5 text-xs text-gray-400"><span className="w-3 h-2 bg-green-400/70 rounded-sm inline-block"/>Retours</span>
          </div>
        </div>

        {/* Expirations proches */}
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <p className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
            <Clock size={14} className="text-orange-400"/>
            Abonnements expirant
          </p>
          {top_expirations.length === 0
            ? <p className="text-xs text-gray-300 text-center mt-6">Aucun dans les 30 jours</p>
            : <ul className="space-y-2">
                {top_expirations.map((e, i) => (
                  <li key={i} className="flex items-center justify-between gap-2 cursor-pointer hover:bg-orange-50/50 rounded-lg px-2 py-1 -mx-2 transition-colors" onClick={() => nav('/usagers')}>
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-gray-700 truncate">{e.nom}</p>
                      <p className="text-xs text-gray-400">#{e.numero}</p>
                    </div>
                    <span className={clsx('text-xs font-semibold shrink-0 px-2 py-0.5 rounded-full',
                      e.jours_restants <= 7 ? 'bg-red-100 text-red-600' : 'bg-orange-100 text-orange-600'
                    )}>
                      {e.jours_restants}j
                    </span>
                  </li>
                ))}
              </ul>
          }
        </div>
      </div>

      {/* Retards */}
      {top_retards.length > 0 && (
        <RetardsTable retards={top_retards} onRowClick={() => nav('/pret')} />
      )}
    </div>
  )
}

function RetardsTable({ retards, onRowClick }: { retards: Retard[]; onRowClick: () => void }) {
  const { sorted, sort, toggle: sortBy } = useSort<Retard>(retards)
  return (
    <div className="bg-white rounded-xl border border-red-100 p-5">
      <p className="text-sm font-semibold text-red-600 mb-3 flex items-center gap-2">
        <AlertTriangle size={14}/>
        Retards les plus anciens
      </p>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-xs text-gray-400 border-b border-gray-100">
            <SortHeader label="Usager" sortKey="usager" sort={sort} onSort={sortBy} className="text-left pb-2" />
            <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={sortBy} className="text-left pb-2" />
            <SortHeader label="Retour prévu" sortKey="date_retour_prevue" sort={sort} onSort={sortBy} className="text-right pb-2" />
            <SortHeader label="Retard" sortKey="retard_jours" sort={sort} onSort={sortBy} className="text-right pb-2" />
          </tr>
        </thead>
        <tbody>
          {sorted.map((r, i) => (
            <tr key={i} className="border-b border-gray-50 hover:bg-red-50/30 cursor-pointer" onClick={onRowClick}>
              <td className="py-2 text-gray-700 font-medium">{r.usager}<span className="text-gray-400 text-xs ml-1">#{r.numero}</span></td>
              <td className="py-2 text-gray-500 max-w-xs truncate">{r.titre}</td>
              <td className="py-2 text-right text-gray-400 text-xs">{fmtDate(r.date_retour_prevue)}</td>
              <td className="py-2 text-right font-bold text-red-500">{r.retard_jours}j</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function KPI({ icon: Icon, label, value, color, onClick }: {
  icon: any; label: string; value: number; color: string; onClick?: () => void
}) {
  const colors: Record<string, string> = {
    primary: 'border-primary/20 hover:border-primary/40',
    green:   'border-green-200 hover:border-green-300',
    blue:    'border-blue-200 hover:border-blue-300',
    red:     'border-red-200 hover:border-red-300',
    gray:    'border-gray-200 hover:border-gray-300',
  }
  const iconColors: Record<string, string> = {
    primary: 'text-primary', green: 'text-green-500',
    blue: 'text-blue-500', red: 'text-red-500', gray: 'text-gray-400',
  }
  const valColors: Record<string, string> = {
    primary: 'text-gray-900', green: 'text-green-600',
    blue: 'text-blue-600', red: 'text-red-600', gray: 'text-gray-500',
  }
  return (
    <div onClick={onClick} className={clsx(
      'bg-white rounded-xl border p-4 cursor-pointer transition-colors',
      colors[color] ?? colors.gray
    )}>
      <Icon size={16} className={iconColors[color] ?? 'text-gray-400'}/>
      <p className={clsx('text-3xl font-bold mt-2', valColors[color])}>{value}</p>
      <p className="text-xs text-gray-400 mt-0.5">{label}</p>
    </div>
  )
}
