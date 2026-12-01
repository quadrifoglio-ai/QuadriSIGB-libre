import { useEffect, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { UserPlus, Check, X, Trash2, Mail, Phone, MapPin, AlertTriangle } from 'lucide-react'
import { clsx } from 'clsx'
import { dateFr } from '../lib/format'
import { demander, notifier, saisir } from '../lib/dialogue'

interface Preinscription {
  id: number; nom: string; prenom: string | null; date_naissance: string | null
  email: string | null; telephone: string | null; adresse: string | null
  code_postal: string | null; ville: string | null; message: string | null
  site_souhaite_id: number | null; statut: 'en_attente' | 'validee' | 'rejetee'
  motif_rejet: string | null; usager_id: number | null; created_at: string
}

const STATUTS = [
  { key: 'en_attente', label: 'En attente' },
  { key: 'validee', label: 'Validées' },
  { key: 'rejetee', label: 'Rejetées' },
]

interface Doublon {
  id: number; numero: string; nom: string; prenom: string | null
  date_naissance: string | null; email: string | null
  actif: number | boolean; niveau: string; motifs: string[]
}

/** Contrôle de rapprochement sur une demande en attente : l'agent voit les
 *  comptes déjà inscrits avant de créer un compte de plus. Le bouton Valider
 *  reste actif : c'est un avertissement, pas un verrou. */
function ComptesProches({ demandeId, onNombre }: { demandeId: number; onNombre: (n: number) => void }) {
  const { data } = useQuery<{ items: Doublon[] }>({
    queryKey: ['preinscription-doublons', demandeId],
    queryFn: () => api.get(`/admin/preinscriptions/${demandeId}/doublons`).then(r => r.data),
  })
  const items = data?.items ?? []
  useEffect(() => { onNombre(items.length) }, [items.length, demandeId])
  if (items.length === 0) return null
  return (
    <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3">
      <p className="flex items-center gap-1.5 text-sm font-medium text-amber-800">
        <AlertTriangle size={14} className="text-amber-500" />
        {items.length === 1
          ? 'Un compte proche est déjà inscrit'
          : `${items.length} comptes proches sont déjà inscrits`}
      </p>
      <ul className="mt-1.5 space-y-1 text-xs text-amber-900">
        {items.map(c => (
          <li key={c.id}>
            <a href={`/usagers/${c.id}`} className="underline hover:no-underline">
              {c.nom} {c.prenom ?? ''} : n° {c.numero}
            </a>
            {c.date_naissance ? ` · né(e) le ${dateFr(c.date_naissance)}` : ''}
            {c.email ? ` · ${c.email}` : ''}
            {c.motifs?.length ? ` · ${c.motifs.join(' · ')}` : ''}
            {!c.actif ? ' · compte inactif' : ''}
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function AdminPreinscriptions() {
  const qc = useQueryClient()
  const [filtre, setFiltre] = useState<string>('en_attente')
  const [proches, setProches] = useState<Record<number, number>>({})

  const { data: demandes = [], isLoading } = useQuery<Preinscription[]>({
    queryKey: ['preinscriptions', filtre],
    queryFn: () => api.get(`/admin/preinscriptions${filtre ? `?statut=${filtre}` : ''}`).then(r => r.data),
  })

  const valider = useMutation({
    mutationFn: (id: number) => api.post(`/admin/preinscriptions/${id}/valider`),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['preinscriptions'] })
      const num = r.data?.usager?.numero
      if (num) demander(`Usager créé. Numéro de carte : ${num}`, 'Compris')
    },
    onError: (e: any) => notifier(e?.response?.data?.detail || 'Erreur lors de la validation', 'erreur'),
  })

  const rejeter = useMutation({
    mutationFn: ({ id, motif }: { id: number; motif: string }) =>
      api.post(`/admin/preinscriptions/${id}/rejeter`, { motif }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['preinscriptions'] }),
  })

  const supprimer = useMutation({
    mutationFn: (id: number) => api.delete(`/admin/preinscriptions/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['preinscriptions'] }),
  })

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <UserPlus size={20} className="text-primary" /> Demandes d'inscription en ligne
      </h1>
      <p className="text-sm text-gray-500 mb-5">
        Valider une demande crée l'usager et lui attribue un numéro de carte.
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
                    {d.date_naissance && <span className="text-sm font-normal text-gray-400"> · né(e) le {dateFr(d.date_naissance)}</span>}
                  </p>
                  <div className="text-sm text-gray-600 mt-1 space-y-0.5">
                    {d.email && <p className="flex items-center gap-1.5"><Mail size={13} className="text-gray-400" /> {d.email}</p>}
                    {d.telephone && <p className="flex items-center gap-1.5"><Phone size={13} className="text-gray-400" /> {d.telephone}</p>}
                    {(d.adresse || d.ville) && <p className="flex items-center gap-1.5"><MapPin size={13} className="text-gray-400" /> {[d.adresse, d.code_postal, d.ville].filter(Boolean).join(', ')}</p>}
                  </div>
                  {d.message && <p className="text-sm text-gray-500 italic mt-2">« {d.message} »</p>}
                  {d.statut === 'rejetee' && d.motif_rejet && <p className="text-sm text-red-600 mt-2">Rejetée : {d.motif_rejet}</p>}
                  {d.statut === 'validee' && d.usager_id && <p className="text-sm text-green-700 mt-2">Validée : usager #{d.usager_id}</p>}
                  <p className="text-xs text-gray-400 mt-2">Demande du {new Date(d.created_at).toLocaleString('fr-FR')}</p>
                  {d.statut === 'en_attente' && (
                    <ComptesProches demandeId={d.id}
                      onNombre={n => setProches(p => (p[d.id] === n ? p : { ...p, [d.id]: n }))} />
                  )}
                </div>
                {d.statut === 'en_attente' && (
                  <div className="flex flex-col gap-2 shrink-0">
                    <button onClick={async () => {
                      // Avertissement avant création, sans blocage : l'agent tranche.
                      const n = proches[d.id] ?? 0
                      if (n > 0 && !await demander(
                        `${n} compte(s) proche(s) de cette demande sont déjà inscrits. Créer quand même un nouveau compte ?`)) return
                      valider.mutate(d.id)
                    }} disabled={valider.isPending}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-green-600 text-white text-sm font-medium rounded-lg hover:bg-green-700 disabled:opacity-50">
                      <Check size={14} /> Valider
                    </button>
                    <button onClick={async () => { const m = await saisir('Motif du rejet (facultatif) :') ; if (m !== null) rejeter.mutate({ id: d.id, motif: m }) }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-gray-100 text-gray-700 text-sm font-medium rounded-lg hover:bg-gray-200">
                      <X size={14} /> Rejeter
                    </button>
                  </div>
                )}
                {d.statut !== 'en_attente' && (
                  <button onClick={async () => { if (await demander('Supprimer cette demande ?')) supprimer.mutate(d.id) }}
                    className="text-gray-300 hover:text-red-500 shrink-0" title="Supprimer">
                    <Trash2 size={16} />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
