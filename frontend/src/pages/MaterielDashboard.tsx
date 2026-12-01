import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Link } from 'react-router-dom'
import {
  Package, CheckCircle2, AlertTriangle, Wrench, XCircle,
  Calendar, Clock, Shield, BarChart3,
} from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { dateFr } from '../lib/format'

function Card({ label, value, icon: Icon, color = 'text-gray-900', sub }: {
  label: string; value: number | string; icon: any; color?: string; sub?: string
}) {
  return (
    <div className="bg-white rounded-xl border border-gray-100 p-4 shadow-card">
      <div className="flex items-center gap-3">
        <div className={clsx('p-2 rounded-lg', color.includes('green') ? 'bg-green-50' : color.includes('red') ? 'bg-red-50' : color.includes('amber') ? 'bg-amber-50' : 'bg-gray-50')}>
          <Icon size={18} className={color} />
        </div>
        <div>
          <p className={clsx('text-2xl font-bold', color)}>{value}</p>
          <p className="text-xs text-gray-400">{label}</p>
          {sub && <p className="text-[10px] text-gray-300 mt-0.5">{sub}</p>}
        </div>
      </div>
    </div>
  )
}

export default function MaterielDashboard() {
  const { data: stats } = useQuery({
    queryKey: ['materiel-stats'],
    queryFn: () => axios.get('/api/materiel/stats').then(r => r.data),
  })
  const { data: alertes } = useQuery({
    queryKey: ['materiel-alertes'],
    queryFn: () => axios.get('/api/materiel/alertes').then(r => r.data),
  })
  const { sorted: retardsSorted, sort: retardsSort, toggle: retardsSortBy } = useSort<any>(alertes?.retards ?? [])

  if (!stats) return <div className="p-8 text-gray-400 text-sm">Chargement…</div>

  const etats = stats.items_par_etat ?? {}

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <BarChart3 size={24} className="text-primary" /> Tableau de bord matériel
        </h1>
      </div>

      {/* Cards stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
        <Card label="Total équipements" value={stats.total_items} icon={Package} />
        <Card label="Fonctionnels" value={etats.fonctionnel ?? 0} icon={CheckCircle2} color="text-green-600" />
        <Card label="En panne" value={etats.en_panne ?? 0} icon={AlertTriangle} color="text-red-500" />
        <Card label="En réparation" value={etats.en_reparation ?? 0} icon={Wrench} color="text-amber-500" />
        <Card label="Réservations en cours" value={stats.reservations_en_cours} icon={Calendar} color="text-blue-600" />
        <Card label="À venir" value={stats.reservations_a_venir} icon={Clock} />
        <Card label="Retards retour" value={stats.retards} icon={AlertTriangle} color={stats.retards > 0 ? "text-red-500" : "text-gray-400"} />
        <Card label="Garanties expirées" value={stats.garanties_expirees} icon={Shield} color={stats.garanties_expirees > 0 ? "text-amber-500" : "text-gray-400"} />
      </div>

      {/* Alertes */}
      {alertes && (
        <div className="space-y-6">
          {/* Retards */}
          {alertes.retards.length > 0 && (
            <div>
              <h2 className="text-sm font-semibold text-red-600 uppercase tracking-wide mb-3 flex items-center gap-2">
                <AlertTriangle size={14} /> Retards retour matériel ({alertes.retards.length})
              </h2>
              <div className="bg-white rounded-xl border border-red-200 overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-red-50 text-xs text-red-600">
                    <tr>
                      <SortHeader label="Équipement" sortKey="item_nom" sort={retardsSort} onSort={retardsSortBy} className="text-left px-4 py-2" />
                      <SortHeader label="Réservé par" sortKey="reserveur_login" sort={retardsSort} onSort={retardsSortBy} className="text-left px-4 py-2" />
                      <SortHeader label="Date fin prévue" sortKey="date_fin" sort={retardsSort} onSort={retardsSortBy} className="text-left px-4 py-2" />
                      <SortHeader label="Retard" sortKey="jours_retard" sort={retardsSort} onSort={retardsSortBy} className="text-left px-4 py-2" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-red-50">
                    {retardsSorted.map((r: any) => (
                      <tr key={r.id}>
                        <td className="px-4 py-2 font-medium">{r.item_nom}</td>
                        <td className="px-4 py-2 text-gray-500">{r.reserveur_login}</td>
                        <td className="px-4 py-2 text-gray-500">{dateFr(r.date_fin)}</td>
                        <td className="px-4 py-2 text-red-600 font-semibold">{r.jours_retard}j</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Garanties bientôt expirées */}
          {alertes.garanties_bientot.length > 0 && (
            <div>
              <h2 className="text-sm font-semibold text-amber-600 uppercase tracking-wide mb-3 flex items-center gap-2">
                <Shield size={14} /> Garanties expirant sous 30 jours ({alertes.garanties_bientot.length})
              </h2>
              <div className="bg-white rounded-xl border border-amber-200 overflow-hidden">
                <table className="w-full text-sm">
                  <tbody className="divide-y divide-amber-50">
                    {alertes.garanties_bientot.map((g: any) => (
                      <tr key={g.id}>
                        <td className="px-4 py-2 font-medium">{g.nom}</td>
                        <td className="px-4 py-2 text-gray-500">{[g.marque, g.modele].filter(Boolean).join(' ')}</td>
                        <td className="px-4 py-2 text-amber-600">{dateFr(g.date_fin_garantie)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Items en panne */}
          {alertes.en_panne.length > 0 && (
            <div>
              <h2 className="text-sm font-semibold text-red-500 uppercase tracking-wide mb-3 flex items-center gap-2">
                <XCircle size={14} /> Équipements en panne ({alertes.en_panne.length})
              </h2>
              <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
                <table className="w-full text-sm">
                  <tbody className="divide-y divide-gray-50">
                    {alertes.en_panne.map((p: any) => (
                      <tr key={p.id}>
                        <td className="px-4 py-2 font-medium">{p.nom}</td>
                        <td className="px-4 py-2 text-gray-500">{[p.marque, p.modele].filter(Boolean).join(' ')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {alertes.retards.length === 0 && alertes.en_panne.length === 0 && alertes.garanties_bientot.length === 0 && (
            <div className="text-center py-12 text-gray-300 text-sm">
              <CheckCircle2 size={32} className="mx-auto mb-2 opacity-30" />
              Aucune alerte
            </div>
          )}
        </div>
      )}
    </div>
  )
}
