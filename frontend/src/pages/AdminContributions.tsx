/**
 * Modération des contributions participatives portail public.
 *
 * Liste avec filtres par statut (en attente / validées / rejetées) et par
 * type. Validation / rejet rapide par contribution, suppression
 * définitive possible.
 */
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { Check, X, Trash2, Users, MessageSquare, ScanText, Eye, Type as TypeIcon, ExternalLink } from 'lucide-react'
import { clsx } from 'clsx'
import { demander, saisir } from '../lib/dialogue'

type Type = 'transcription' | 'correction_ocr' | 'identification' | 'temoignage' | 'annotation'
type Statut = 'en_attente' | 'valide' | 'rejete'

interface Contribution {
  id: number
  type_contribution: Type
  notice_id: number
  notice_image_id: number | null
  page: number | null
  usager_id: number | null
  usager_nom: string | null
  usager_prenom: string | null
  usager_numero: string | null
  auteur_libelle: string | null
  contenu: string
  statut: Statut
  motif_rejet: string | null
  modere_at: string | null
  created_at: string
  notice_titre: string | null
}

const LABELS: Record<Type, string> = {
  transcription: 'Transcription',
  correction_ocr: 'Correction OCR',
  identification: 'Identification',
  temoignage: 'Témoignage',
  annotation: 'Annotation',
}
const ICONS: Record<Type, any> = {
  transcription: TypeIcon,
  correction_ocr: ScanText,
  identification: Eye,
  temoignage: MessageSquare,
  annotation: MessageSquare,
}

export default function AdminContributions() {
  const qc = useQueryClient()
  const [statut, setStatut] = useState<Statut>('en_attente')
  const [typeFilter, setTypeFilter] = useState<Type | ''>('')

  const { data: contribs = [] } = useQuery<Contribution[]>({
    queryKey: ['admin-contributions', statut, typeFilter],
    queryFn: () => axios.get('/api/admin/contributions', {
      params: { statut, ...(typeFilter ? { type_contribution: typeFilter } : {}) },
    }).then(r => r.data),
  })

  const validerMut = useMutation({
    mutationFn: (id: number) => axios.post(`/api/admin/contributions/${id}/valider`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-contributions'] }),
  })
  const rejeterMut = useMutation({
    mutationFn: ({ id, motif }: { id: number; motif: string }) =>
      axios.post(`/api/admin/contributions/${id}/rejeter`, { motif }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-contributions'] }),
  })
  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/contributions/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-contributions'] }),
  })

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-6">
      <header>
        <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2">
          <Users size={20} className="text-primary" /> Contributions des lecteurs
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          Modération des transcriptions, corrections, identifications et témoignages soumis par les usagers du portail.
        </p>
      </header>

      {/* Filtres */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded-lg border border-gray-200 bg-white p-1 text-sm">
          {(['en_attente', 'valide', 'rejete'] as const).map(s => (
            <button key={s} onClick={() => setStatut(s)}
              className={clsx('px-3 py-1.5 rounded-md',
                statut === s ? 'bg-primary text-white' : 'text-gray-500 hover:text-gray-800')}>
              {s === 'en_attente' ? 'En attente' : s === 'valide' ? 'Validées' : 'Rejetées'}
            </button>
          ))}
        </div>
        <select
          value={typeFilter}
          onChange={e => setTypeFilter(e.target.value as Type | '')}
          className="px-3 py-1.5 border border-gray-200 rounded-lg text-sm bg-white"
        >
          <option value="">Tous les types</option>
          {(Object.keys(LABELS) as Type[]).map(t => (
            <option key={t} value={t}>{LABELS[t]}</option>
          ))}
        </select>
        <span className="text-xs text-gray-400 ml-auto">{contribs.length} résultat(s)</span>
      </div>

      {/* Liste */}
      <div className="space-y-3">
        {contribs.length === 0 && (
          <p className="text-sm text-gray-300 italic text-center py-8">Aucune contribution dans cet état.</p>
        )}
        {contribs.map(c => {
          const Icon = ICONS[c.type_contribution] ?? MessageSquare
          const auteur = c.usager_numero
            ? `${c.usager_prenom ?? ''} ${c.usager_nom ?? ''}`.trim() + ` (#${c.usager_numero})`
            : c.auteur_libelle ?? 'Anonyme'
          return (
            <div key={c.id} className="bg-white rounded-xl border border-gray-100 p-5">
              <div className="flex items-start gap-3 mb-3">
                <Icon size={16} className="text-primary mt-1 shrink-0" />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 text-sm">
                    <span className="font-medium text-gray-800">{LABELS[c.type_contribution]}</span>
                    <span className="text-gray-400">·</span>
                    <Link to={`/catalogue/${c.notice_id}`} target="_blank"
                      className="text-primary hover:underline inline-flex items-center gap-1">
                      {c.notice_titre ?? `Notice #${c.notice_id}`}
                      <ExternalLink size={11} />
                    </Link>
                    {c.page && <><span className="text-gray-400">·</span><span className="text-gray-500">page {c.page}</span></>}
                  </div>
                  <p className="text-xs text-gray-400 mt-0.5">
                    {auteur} · {new Date(c.created_at).toLocaleString('fr-FR')}
                  </p>
                </div>
              </div>

              <pre className="whitespace-pre-wrap text-sm text-gray-700 bg-gray-50 border border-gray-100 rounded-lg p-3 font-sans">
{c.contenu}
              </pre>

              {c.statut === 'rejete' && c.motif_rejet && (
                <p className="text-xs text-red-600 mt-2 italic">Motif de rejet : {c.motif_rejet}</p>
              )}

              <div className="flex items-center gap-2 mt-3">
                {c.statut !== 'valide' && (
                  <button onClick={() => validerMut.mutate(c.id)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-green-50 text-green-700 hover:bg-green-100 text-sm">
                    <Check size={13} /> Valider
                  </button>
                )}
                {c.statut !== 'rejete' && (
                  <button onClick={async () => {
                    const motif = await saisir('Motif de rejet (optionnel) :')
                    if (motif !== null) rejeterMut.mutate({ id: c.id, motif })
                  }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-50 text-amber-700 hover:bg-amber-100 text-sm">
                    <X size={13} /> Rejeter
                  </button>
                )}
                <button onClick={async () => {
                  if (await demander('Supprimer définitivement cette contribution ?')) deleteMut.mutate(c.id)
                }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-red-500 hover:bg-red-50 text-sm ml-auto">
                  <Trash2 size={13} /> Supprimer
                </button>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
