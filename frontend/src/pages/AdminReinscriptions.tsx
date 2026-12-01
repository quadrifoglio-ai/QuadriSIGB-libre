import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { RefreshCw, Check, X, Mail, Calendar } from 'lucide-react'
import { clsx } from 'clsx'
import { dateFr } from '../lib/format'
import { demander, notifier, saisir } from '../lib/dialogue'

interface Reinscription {
  id: number; usager_id: number; date_demande: string
  statut: 'en_attente' | 'validee' | 'rejetee'; motif: string | null
  numero: string; nom: string; prenom: string | null; email: string | null
  date_expiration: string | null
}

const STATUTS = [
  { key: 'en_attente', label: 'En attente' },
  { key: 'validee', label: 'Validées' },
  { key: 'rejetee', label: 'Rejetées' },
]

export default function AdminReinscriptions() {
  const qc = useQueryClient()
  const [filtre, setFiltre] = useState<string>('en_attente')

  const { data: demandes = [], isLoading } = useQuery<Reinscription[]>({
    queryKey: ['reinscriptions', filtre],
    queryFn: () => api.get(`/admin/reinscriptions?statut=${filtre}`).then(r => r.data),
  })

  const valider = useMutation({
    mutationFn: (id: number) => api.post(`/admin/reinscriptions/${id}/valider`),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['reinscriptions'] })
      if (r.data?.date_expiration) demander(`Réinscription validée. Nouvelle date d'expiration : ${dateFr(r.data.date_expiration)}`, 'Compris')
    },
    onError: (e: any) => notifier(e?.response?.data?.detail || 'Erreur lors de la validation', 'erreur'),
  })

  const rejeter = useMutation({
    mutationFn: ({ id, motif }: { id: number; motif: string }) =>
      api.post(`/admin/reinscriptions/${id}/rejeter?motif=${encodeURIComponent(motif)}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['reinscriptions'] }),
  })

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <RefreshCw size={20} className="text-primary" /> Demandes de réinscription
      </h1>
      <p className="text-sm text-gray-500 mb-5">
        Valider une demande prolonge l'abonnement de l'usager de la durée de son type d'abonnement.
      </p>

      <div className="flex gap-2 mb-5">
        {STATUTS.map(s => (
          <button key={s.key} onClick={() => setFiltre(s.key)}
            className={clsx('px-3 py-1.5 rounded-full text-sm font-medium',
              filtre === s.key ? 'bg-primary text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200')}>
            {s.label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <p className="text-sm text-gray-400">Chargement…</p>
      ) : demandes.length === 0 ? (
        <p className="text-sm text-gray-400">Aucune demande.</p>
      ) : (
        <div className="space-y-3">
          {demandes.map(d => (
            <div key={d.id} className="border border-gray-200 rounded-xl p-4 bg-white">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <p className="font-semibold text-gray-900">
                    {d.prenom} {d.nom}
                    <span className="text-sm font-normal text-gray-400"> · carte {d.numero}</span>
                  </p>
                  <div className="text-sm text-gray-600 mt-1 space-y-0.5">
                    {d.email && <p className="flex items-center gap-1.5"><Mail size={13} className="text-gray-400" /> {d.email}</p>}
                    <p className="flex items-center gap-1.5"><Calendar size={13} className="text-gray-400" /> Expire le {dateFr(d.date_expiration)}</p>
                  </div>
                  {d.statut === 'rejetee' && d.motif && <p className="text-sm text-red-600 mt-2">Rejetée : {d.motif}</p>}
                  {d.statut === 'validee' && <p className="text-sm text-green-700 mt-2">Validée</p>}
                  <p className="text-xs text-gray-400 mt-2">Demande du {new Date(d.date_demande).toLocaleString('fr-FR')}</p>
                </div>
                {d.statut === 'en_attente' && (
                  <div className="flex flex-col gap-2 shrink-0">
                    <button onClick={() => valider.mutate(d.id)} disabled={valider.isPending}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-green-600 text-white text-sm font-medium rounded-lg hover:bg-green-700 disabled:opacity-50">
                      <Check size={14} /> Valider
                    </button>
                    <button onClick={async () => { const m = await saisir('Motif du rejet (facultatif) :'); if (m !== null) rejeter.mutate({ id: d.id, motif: m }) }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-gray-100 text-gray-700 text-sm font-medium rounded-lg hover:bg-gray-200">
                      <X size={14} /> Rejeter
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
