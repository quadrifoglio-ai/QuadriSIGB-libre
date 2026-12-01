import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { AlertTriangle, Ban, CheckCircle2, XCircle, RefreshCw } from 'lucide-react'
import { clsx } from 'clsx'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { montantFr } from '../lib/format'

interface Amende {
  id: number; usager_id: number; jours_retard: number; montant: number
  statut: string; note?: string; created_at: string; nom: string; prenom: string; numero: string
}
interface Suspension {
  id: number; usager_id: number; date_debut: string; date_fin: string
  motif: string; levee: boolean; nom: string; prenom: string; numero: string
}

const STATUT_AMENDE: Record<string, string> = {
  en_cours: 'En cours', payee: 'Payée', annulee: 'Annulée', dispensee: 'Dispensée'
}

export default function Amendes() {
  const [tab, setTab] = useState<'amendes' | 'suspensions'>('amendes')
  const qc = useQueryClient()

  const { data: amendes = [] } = useQuery<Amende[]>({
    queryKey: ['amendes', 'en_cours'],
    queryFn: () => axios.get('/api/amendes?statut=en_cours&limit=200').then(r => r.data),
  })
  const { data: suspensions = [] } = useQuery<Suspension[]>({
    queryKey: ['suspensions'],
    queryFn: () => axios.get('/api/amendes/suspensions?actives_only=true').then(r => r.data),
  })

  const patchAmende = useMutation({
    mutationFn: ({ id, statut }: { id: number; statut: string }) =>
      axios.patch('/api/amendes/' + id, { statut }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['amendes'] }),
  })

  const leverSusp = useMutation({
    mutationFn: (id: number) =>
      axios.post('/api/amendes/suspensions/' + id + '/lever', { note: 'Levée manuelle' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['suspensions'] }),
  })

  const nomComplet = (x: any) => `${x.prenom ?? ''} ${x.nom ?? ''}`.trim()
  const { sorted, sort, toggle } = useSort<any>(amendes, 'usager', 'asc', { usager: nomComplet })
  // Les suspensions ont leur propre tableau, donc leur propre état de tri.
  const { sorted: suspSortees, sort: triSusp, toggle: trierSusp } =
    useSort<any>(suspensions, 'date_fin', 'asc', { usager: nomComplet })


  return (
    <div className="flex flex-col h-full bg-surface">
      <div className="px-8 pt-6 pb-4">
        <h1 className="text-2xl font-bold text-gray-900">Amendes &amp; Suspensions</h1>
        <div className="flex gap-1 mt-4 border-b border-gray-200">
          {(['amendes', 'suspensions'] as const).map(t => (
            <button key={t} onClick={() => setTab(t)}
              className={clsx('px-5 py-2.5 text-sm font-medium rounded-t-lg transition-colors',
                tab === t ? 'bg-white border border-b-white border-gray-200 text-primary -mb-px'
                          : 'text-gray-500 hover:text-gray-700')}>
              {t === 'amendes'
                ? <><AlertTriangle size={13} className="inline mr-1.5"/>Amendes{amendes.length > 0 ? ` (${amendes.length})` : ''}</>
                : <><Ban size={13} className="inline mr-1.5"/>Suspensions{suspensions.length > 0 ? ` (${suspensions.length})` : ''}</>
              }
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 overflow-auto px-8 pb-6">
        {tab === 'amendes' && (
          amendes.length === 0
            ? <p className="text-gray-300 text-sm text-center mt-8">Aucune amende en cours.</p>
            : <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-gray-50 border-b border-gray-100">
                    <tr>
                      <SortHeader label="Usager" sortKey="usager" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                      <SortHeader label="Retard" sortKey="jours_retard" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs font-semibold text-gray-500" />
                      <SortHeader label="Montant" sortKey="montant" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs font-semibold text-gray-500" />
                      <SortHeader label="Date" sortKey="created_at" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                      <th className="px-4 py-3"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-50">
                    {sorted.map(a => (
                      <tr key={a.id} className="hover:bg-gray-50">
                        <td className="px-4 py-3">
                          <p className="font-medium text-gray-900">{a.prenom} {a.nom}</p>
                          <p className="text-xs text-gray-400">#{a.numero}</p>
                        </td>
                        <td className="px-4 py-3 text-right text-red-500 font-medium">{a.jours_retard}j</td>
                        <td className="px-4 py-3 text-right font-semibold text-gray-900">{montantFr(a.montant)}</td>
                        <td className="px-4 py-3 text-xs text-gray-400">{new Date(a.created_at).toLocaleDateString('fr-FR')}</td>
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-1 justify-end">
                            <button onClick={() => patchAmende.mutate({ id: a.id, statut: 'payee' })}
                              disabled={patchAmende.isPending}
                              title="Marquer payée"
                              className="p-1.5 text-green-500 hover:bg-green-50 rounded transition-colors disabled:opacity-40">
                              <CheckCircle2 size={15}/>
                            </button>
                            <button onClick={() => patchAmende.mutate({ id: a.id, statut: 'dispensee' })}
                              disabled={patchAmende.isPending}
                              title="Dispenser"
                              className="p-1.5 text-blue-400 hover:bg-blue-50 rounded transition-colors disabled:opacity-40">
                              <XCircle size={15}/>
                            </button>
                            <button onClick={() => patchAmende.mutate({ id: a.id, statut: 'annulee' })}
                              disabled={patchAmende.isPending}
                              title="Annuler"
                              className="p-1.5 text-gray-400 hover:bg-gray-100 rounded transition-colors disabled:opacity-40">
                              <XCircle size={15}/>
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
        )}

        {tab === 'suspensions' && (
          suspensions.length === 0
            ? <p className="text-gray-300 text-sm text-center mt-8">Aucune suspension active.</p>
            : <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-gray-50 border-b border-gray-100">
                    <tr>
                      <SortHeader label="Usager" sortKey="usager" sort={triSusp} onSort={trierSusp} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                      <SortHeader label="Motif" sortKey="motif" sort={triSusp} onSort={trierSusp} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                      <SortHeader label="Du" sortKey="date_debut" sort={triSusp} onSort={trierSusp} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                      <SortHeader label="Au" sortKey="date_fin" sort={triSusp} onSort={trierSusp} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                      <th className="px-4 py-3"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-50">
                    {suspSortees.map(s => {
                      const restant = Math.ceil((new Date(s.date_fin).getTime() - Date.now()) / 86400000)
                      return (
                        <tr key={s.id} className="hover:bg-gray-50">
                          <td className="px-4 py-3">
                            <p className="font-medium text-gray-900">{s.prenom} {s.nom}</p>
                            <p className="text-xs text-gray-400">#{s.numero}</p>
                          </td>
                          <td className="px-4 py-3 text-gray-500 text-xs max-w-xs truncate">{s.motif}</td>
                          <td className="px-4 py-3 text-xs text-gray-500">{new Date(s.date_debut).toLocaleDateString('fr-FR')}</td>
                          <td className="px-4 py-3">
                            <span className="text-xs font-medium text-red-600">
                              {new Date(s.date_fin).toLocaleDateString('fr-FR')}
                            </span>
                            <span className="text-xs text-gray-400 ml-1">({restant}j restants)</span>
                          </td>
                          <td className="px-4 py-3">
                            <button onClick={() => leverSusp.mutate(s.id)}
                              disabled={leverSusp.isPending}
                              className="flex items-center gap-1.5 text-xs text-orange-600 hover:bg-orange-50 px-2.5 py-1.5 rounded-lg border border-orange-200 transition-colors disabled:opacity-40">
                              {leverSusp.isPending ? <RefreshCw size={11} className="animate-spin"/> : null}
                              Lever
                            </button>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
        )}
      </div>
    </div>
  )
}
