import { demander } from '../../lib/dialogue'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { History, RotateCcw, FilePlus2, Pencil, Trash2, FileEdit, Send } from 'lucide-react'

interface BlocVersion {
  id: number
  bloc_id: number
  version_at: string
  user_id: number | null
  user_login: string | null
  action: 'create' | 'update' | 'delete' | 'draft' | 'publish'
  slug: string
  type: string
  titre: string | null
  contenu: string | null
  image_url: string | null
  actif: number
  ordre: number
  date_debut: string | null
  date_fin: string | null
}

interface PageVersion {
  id: number
  page_id: number
  version_at: string
  user_id: number | null
  user_login: string | null
  action: 'create' | 'update' | 'delete' | 'draft' | 'publish'
  type: string
  slug: string
  titre: string
  parent_id: number | null
  ordre: number
  dans_nav: number
  actif: number
}

type Props =
  | { kind: 'bloc'; id: number; onRestored?: () => void }
  | { kind: 'page'; id: number; onRestored?: () => void }

function formatDate(iso: string): string {
  // ISO sans TZ → on suppose le serveur en local du client
  const d = new Date(iso.replace(' ', 'T'))
  return d.toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
}

function actionLabel(action: 'create' | 'update' | 'delete' | 'draft' | 'publish') {
  if (action === 'create')  return { icon: <FilePlus2 size={11} />, label: 'Création',     cls: 'bg-emerald-50 text-emerald-700' }
  if (action === 'delete')  return { icon: <Trash2 size={11} />,    label: 'Suppression',  cls: 'bg-red-50 text-red-700' }
  if (action === 'draft')   return { icon: <FileEdit size={11} />,  label: 'Brouillon',    cls: 'bg-orange-50 text-orange-700' }
  if (action === 'publish') return { icon: <Send size={11} />,      label: 'Publication',  cls: 'bg-emerald-50 text-emerald-700' }
  return { icon: <Pencil size={11} />, label: 'Modification', cls: 'bg-blue-50 text-blue-700' }
}

function stripHtml(html: string | null): string {
  if (!html) return ''
  return html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim()
}

export default function HistoryPanel(props: Props) {
  const qc = useQueryClient()
  const base = props.kind === 'bloc'
    ? `/api/admin/site-public/blocs/${props.id}`
    : `/api/admin/site-public/pages/${props.id}`

  const { data: versions = [], isLoading } = useQuery<BlocVersion[] | PageVersion[]>({
    queryKey: [`history-${props.kind}`, props.id],
    queryFn: () => axios.get(`${base}/history`).then(r => r.data),
  })

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: [`history-${props.kind}`, props.id] })
    qc.invalidateQueries({ queryKey: ['admin-blocs'] })
    qc.invalidateQueries({ queryKey: ['admin-pages'] })
    qc.invalidateQueries({ queryKey: ['public-blocs'] })
    qc.invalidateQueries({ queryKey: ['public-blocs-accueil'] })
    qc.invalidateQueries({ queryKey: ['public-nav'] })
    props.onRestored?.()
  }
  const restoreMut = useMutation({
    mutationFn: (history_id: number) => axios.post(`${base}/restore/${history_id}`),
    onSuccess: invalidate,
  })
  const publishDraftMut = useMutation({
    mutationFn: (history_id: number) => axios.post(`${base}/publish-draft/${history_id}`),
    onSuccess: invalidate,
  })
  const discardDraftsMut = useMutation({
    mutationFn: () => axios.delete(`${base}/draft`),
    onSuccess: invalidate,
  })

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 text-sm font-semibold text-gray-700">
        <History size={14} /> Historique des versions
      </div>
      {isLoading && <p className="text-xs text-gray-400 italic">Chargement…</p>}
      {!isLoading && versions.length === 0 && (
        <p className="text-xs text-gray-400 italic">Aucune version archivée pour cet élément.</p>
      )}
      <ul className="space-y-2 max-h-96 overflow-y-auto pr-1">
        {versions.map(v => {
          const a = actionLabel(v.action)
          const preview = props.kind === 'bloc'
            ? (((v as BlocVersion).titre ? `« ${(v as BlocVersion).titre} » : ` : '') + stripHtml((v as BlocVersion).contenu)).slice(0, 140)
            : `${(v as PageVersion).titre}${(v as PageVersion).actif ? '' : ' (hors ligne)'}${(v as PageVersion).dans_nav ? '' : ' (masquée du menu)'}`
          return (
            <li key={v.id} className="border border-gray-100 rounded-xl bg-white p-3 text-xs space-y-1.5">
              <div className="flex items-center gap-2 flex-wrap">
                <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs ${a.cls}`}>
                  {a.icon} {a.label}
                </span>
                <span className="text-gray-700 font-medium">{formatDate(v.version_at)}</span>
                <span className="text-gray-400">par {v.user_login ?? ' : inconnu : '}</span>
              </div>
              <p className="text-gray-600 line-clamp-2">{preview || <span className="italic text-gray-300"> : vide : </span>}</p>
              <div className="flex justify-end gap-1">
                {v.action === 'draft' && props.kind === 'bloc' && (
                  <>
                    <button
                      onClick={() => discardDraftsMut.mutate()}
                      disabled={discardDraftsMut.isPending}
                      className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium text-gray-500 hover:bg-gray-100 disabled:opacity-40">
                      <Trash2 size={11} /> Ignorer
                    </button>
                    <button
                      onClick={async () => {
                        if (await demander('Publier ce brouillon ? Il deviendra immédiatement visible sur le site public.')) {
                          publishDraftMut.mutate(v.id)
                        }
                      }}
                      disabled={publishDraftMut.isPending}
                      className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium text-white bg-primary hover:bg-primary/90 disabled:opacity-40">
                      <Send size={11} /> Publier ce brouillon
                    </button>
                  </>
                )}
                {v.action !== 'draft' && (
                  <button
                    onClick={async () => {
                      if (await demander("Restaurer cette version ? L'état actuel sera enregistré dans l'historique avant restauration.")) {
                        restoreMut.mutate(v.id)
                      }
                    }}
                    disabled={restoreMut.isPending}
                    className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium text-primary hover:bg-primary/5 disabled:opacity-40">
                    <RotateCcw size={11} /> Restaurer
                  </button>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
