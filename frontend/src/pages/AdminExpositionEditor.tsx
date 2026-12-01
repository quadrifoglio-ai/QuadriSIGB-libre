/**
 * Éditeur d'une exposition virtuelle : métadonnées + étapes + notices liées.
 *
 * Charge l'exposition complète (avec étapes et notices), permet d'éditer
 * le titre / sous-titre / description, d'ajouter / supprimer / réordonner
 * les étapes, et d'attacher des notices du catalogue à chaque étape.
 */
import { useEffect, useState } from 'react'
import { useParams, Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ArrowLeft, Plus, Trash2, Eye, ChevronUp, ChevronDown, BookOpen, Save } from 'lucide-react'
import { clsx } from 'clsx'
import RichTextEditor from '../components/RichTextEditor'
import { demander } from '../lib/dialogue'

interface NoticeLink { notice_id: number; position: number; titre: string | null; auteur: string | null; type_doc: string; commentaire: string | null }
interface Etape {
  id: number
  position: number
  titre: string | null
  contenu: string | null
  etape_type: 'texte' | 'galerie' | 'document' | 'video_externe'
  lien_externe: string | null
  notices: NoticeLink[]
}
interface Expo {
  id: number
  titre: string
  slug: string
  sous_titre: string | null
  description: string | null
  couverture_image_id: number | null
  statut: 'brouillon' | 'publie' | 'archive'
  etapes: Etape[]
}

export default function AdminExpositionEditor() {
  const { id } = useParams<{ id: string }>()
  const expoId = Number(id)
  const nav = useNavigate()
  const qc = useQueryClient()

  const { data: expo } = useQuery<Expo>({
    queryKey: ['admin-exposition', expoId],
    queryFn: () => axios.get(`/api/admin/expositions/${expoId}`).then(r => r.data),
    enabled: !!expoId,
  })

  const [draft, setDraft] = useState<Partial<Expo>>({})
  useEffect(() => {
    if (expo) setDraft({
      titre: expo.titre, sous_titre: expo.sous_titre,
      description: expo.description, couverture_image_id: expo.couverture_image_id,
    })
  }, [expo?.id])

  const saveMut = useMutation({
    mutationFn: () => axios.put(`/api/admin/expositions/${expoId}`, draft),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-exposition', expoId] }),
  })

  const addEtapeMut = useMutation({
    mutationFn: () => axios.post(`/api/admin/expositions/${expoId}/etapes`, { etape_type: 'texte', titre: 'Nouvelle étape' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-exposition', expoId] }),
  })

  const updateEtapeMut = useMutation({
    mutationFn: (payload: { etape_id: number; data: Partial<Etape> }) =>
      axios.put(`/api/admin/expositions/${expoId}/etapes/${payload.etape_id}`, payload.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-exposition', expoId] }),
  })

  const deleteEtapeMut = useMutation({
    mutationFn: (etape_id: number) =>
      axios.delete(`/api/admin/expositions/${expoId}/etapes/${etape_id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-exposition', expoId] }),
  })

  const addNoticeMut = useMutation({
    mutationFn: (payload: { etape_id: number; notice_id: number }) =>
      axios.post(`/api/admin/expositions/${expoId}/etapes/${payload.etape_id}/notices`, { notice_id: payload.notice_id }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-exposition', expoId] }),
  })

  const removeNoticeMut = useMutation({
    mutationFn: (payload: { etape_id: number; notice_id: number }) =>
      axios.delete(`/api/admin/expositions/${expoId}/etapes/${payload.etape_id}/notices/${payload.notice_id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-exposition', expoId] }),
  })

  if (!expo) return <div className="p-6 text-gray-400">Chargement…</div>

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <Link to="/admin/expositions" className="text-sm text-gray-400 hover:text-gray-700 inline-flex items-center gap-1">
          <ArrowLeft size={14} /> Retour à la liste
        </Link>
        <div className="flex items-center gap-2">
          {expo.statut === 'publie' && (
            <a
              href={`/expositions/${expo.slug}`}
              target="_blank"
              rel="noopener"
              className="text-sm text-gray-500 hover:text-primary inline-flex items-center gap-1"
            >
              <Eye size={14} /> Aperçu public
            </a>
          )}
          <button
            onClick={() => saveMut.mutate()}
            disabled={saveMut.isPending}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary text-white text-sm hover:bg-primary/90 disabled:opacity-50"
          >
            <Save size={14} /> Enregistrer
          </button>
        </div>
      </div>

      {/* Métadonnées principales */}
      <section className="bg-white rounded-xl border border-gray-100 p-6 space-y-4">
        <label className="block">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Titre</span>
          <input
            type="text"
            value={draft.titre ?? ''}
            onChange={e => setDraft(d => ({ ...d, titre: e.target.value }))}
            className="mt-1 w-full px-3 py-2 border border-gray-200 rounded-lg text-base focus:outline-none focus:ring-2 focus:ring-primary/30"
          />
        </label>
        <label className="block">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Sous-titre</span>
          <input
            type="text"
            value={draft.sous_titre ?? ''}
            onChange={e => setDraft(d => ({ ...d, sous_titre: e.target.value }))}
            className="mt-1 w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
          />
        </label>
        <div>
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide block mb-2">Introduction</span>
          <RichTextEditor
            value={draft.description ?? ''}
            onChange={(html) => setDraft(d => ({ ...d, description: html }))}
            minHeight="160px"
            placeholder="Présentez l'exposition en quelques paragraphes…"
          />
        </div>
        <label className="block">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Couverture (notice_image_id)</span>
          <input
            type="number"
            value={draft.couverture_image_id ?? ''}
            onChange={e => setDraft(d => ({ ...d, couverture_image_id: e.target.value ? Number(e.target.value) : null }))}
            className="mt-1 w-48 px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
          />
          <p className="text-[10px] text-gray-400 mt-1">
            Identifiant d'une image rattachée à une notice (visible côté admin notices).
          </p>
        </label>
      </section>

      {/* Étapes */}
      <section>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-gray-700">
            Étapes du parcours ({expo.etapes.length})
          </h2>
          <button
            onClick={() => addEtapeMut.mutate()}
            className="inline-flex items-center gap-1 text-sm text-primary hover:text-primary/80"
          >
            <Plus size={14} /> Ajouter une étape
          </button>
        </div>
        <ol className="space-y-4">
          {expo.etapes.map((etape, idx) => (
            <EtapeCard
              key={etape.id}
              etape={etape}
              num={idx + 1}
              onUpdate={(data) => updateEtapeMut.mutate({ etape_id: etape.id, data })}
              onDelete={async () => {
                if (await demander('Supprimer cette étape ?')) deleteEtapeMut.mutate(etape.id)
              }}
              onAddNotice={(notice_id) => addNoticeMut.mutate({ etape_id: etape.id, notice_id })}
              onRemoveNotice={(notice_id) => removeNoticeMut.mutate({ etape_id: etape.id, notice_id })}
            />
          ))}
        </ol>
        {expo.etapes.length === 0 && (
          <p className="text-sm text-gray-300 italic text-center py-8">
            Aucune étape. Ajoutez la première pour commencer le parcours.
          </p>
        )}
      </section>
    </div>
  )
}


function EtapeCard({
  etape, num, onUpdate, onDelete, onAddNotice, onRemoveNotice,
}: {
  etape: Etape
  num: number
  onUpdate: (data: Partial<Etape>) => void
  onDelete: () => void
  onAddNotice: (notice_id: number) => void
  onRemoveNotice: (notice_id: number) => void
}) {
  const [titre, setTitre] = useState(etape.titre ?? '')
  const [contenu, setContenu] = useState(etape.contenu ?? '')
  const [lien, setLien] = useState(etape.lien_externe ?? '')
  const [newNoticeId, setNewNoticeId] = useState('')

  return (
    <li className="bg-white rounded-xl border border-gray-100 p-5 space-y-3">
      <div className="flex items-center gap-3">
        <span className="w-7 h-7 rounded-full bg-primary/10 text-primary flex items-center justify-center text-sm font-semibold">
          {num}
        </span>
        <input
          type="text"
          value={titre}
          onChange={e => setTitre(e.target.value)}
          onBlur={() => onUpdate({ titre })}
          placeholder="Titre de l'étape"
          className="flex-1 px-3 py-1.5 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
        />
        <select
          value={etape.etape_type}
          onChange={e => onUpdate({ etape_type: e.target.value as Etape['etape_type'] })}
          className="px-3 py-1.5 border border-gray-200 rounded-lg text-sm bg-white"
        >
          <option value="texte">Texte</option>
          <option value="galerie">Galerie de notices</option>
          <option value="document">Document</option>
          <option value="video_externe">Vidéo externe</option>
        </select>
        <button onClick={onDelete} title="Supprimer" className="p-1.5 rounded-md hover:bg-red-50 text-red-500">
          <Trash2 size={14} />
        </button>
      </div>

      <div>
        <RichTextEditor
          value={contenu}
          onChange={(html) => { setContenu(html); onUpdate({ contenu: html }) }}
          minHeight="120px"
          placeholder="Contenu éditorial de l'étape…"
        />
      </div>

      {(etape.etape_type === 'video_externe' || etape.etape_type === 'document') && (
        <label className="block">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
            {etape.etape_type === 'video_externe' ? 'URL de la vidéo (YouTube, Vimeo…)' : 'Lien vers le document'}
          </span>
          <input
            type="url"
            value={lien}
            onChange={e => setLien(e.target.value)}
            onBlur={() => onUpdate({ lien_externe: lien })}
            placeholder="https://…"
            className="mt-1 w-full px-3 py-1.5 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
          />
        </label>
      )}

      {/* Notices liées */}
      <div className="border-t border-gray-50 pt-3">
        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
          Notices liées ({etape.notices.length})
        </p>
        {etape.notices.length > 0 && (
          <ul className="space-y-1 mb-2">
            {etape.notices.map(n => (
              <li key={n.notice_id} className="flex items-center gap-2 text-sm text-gray-700 bg-gray-50 px-3 py-1.5 rounded-md">
                <BookOpen size={12} className="text-primary shrink-0" />
                <Link to={`/catalogue/${n.notice_id}`} target="_blank" className="flex-1 truncate hover:text-primary">
                  {n.titre ?? `Notice #${n.notice_id}`}
                  {n.auteur && <span className="text-gray-400"> : {n.auteur}</span>}
                </Link>
                <button onClick={() => onRemoveNotice(n.notice_id)} className="text-gray-300 hover:text-red-500" title="Détacher">
                  <Trash2 size={12} />
                </button>
              </li>
            ))}
          </ul>
        )}
        <form onSubmit={e => { e.preventDefault(); const id = parseInt(newNoticeId, 10); if (id) { onAddNotice(id); setNewNoticeId('') } }} className="flex items-center gap-2">
          <input
            type="number"
            value={newNoticeId}
            onChange={e => setNewNoticeId(e.target.value)}
            placeholder="Identifiant de notice"
            className="flex-1 px-3 py-1.5 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
          />
          <button type="submit" className="px-3 py-1.5 rounded-lg bg-primary/10 text-primary text-sm hover:bg-primary/20">
            Lier
          </button>
        </form>
      </div>
    </li>
  )
}
