import { demander, notifier } from '../../lib/dialogue'
import { useState, ReactNode, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import {
  Pencil, Plus, GripVertical, Trash2, X, EyeOff, Eye,
  Settings, Check, Globe, GlobeLock, Monitor,
} from 'lucide-react'
import {
  DndContext, closestCenter, PointerSensor, useSensor, useSensors,
  DragEndEvent,
} from '@dnd-kit/core'
import {
  SortableContext, useSortable, verticalListSortingStrategy, arrayMove,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { useAuth } from '../../contexts/AuthContext'
import { BlocEditor, Bloc, PanierPublic } from './BlocEditor'
import HistoryPanel from './HistoryPanel'
import { dateFr } from '../../lib/format'

interface PageMeta {
  id: number
  slug: string
  titre: string
  type: 'builtin' | 'custom'
  actif: boolean
  dans_nav: boolean
  meta_description?: string | null
  og_title?: string | null
  og_image?: string | null
  lang?: string
  translation_of?: number | null
  updated_at?: string | null
  source_updated_at?: string | null
}

function pageDesyncDays(p: PageMeta): number | null {
  if (!p.translation_of || !p.updated_at || !p.source_updated_at) return null
  const u = new Date(p.updated_at.replace(' ', 'T')).getTime()
  const s = new Date(p.source_updated_at.replace(' ', 'T')).getTime()
  if (s <= u) return 0
  return Math.floor((s - u) / (1000 * 60 * 60 * 24))
}

const LANG_LABELS: Record<string, string> = {
  fr: 'Français', en: 'English', es: 'Español', de: 'Deutsch', it: 'Italiano',
  nl: 'Nederlands', ar: 'العربية', 'zh-CN': '中文', pt: 'Português', ru: 'Русский',
}

interface Props {
  slug: string
  blocs: Bloc[]
  page?: PageMeta | null
  renderBloc: (b: Bloc) => ReactNode
  /** queryKeys to invalidate after a mutation (the parent component's bloc query) */
  publicQueryKey: unknown[]
}

function SortableWrap({ id, extraStyle, children }: { id: string; extraStyle?: React.CSSProperties; children: (handle: ReactNode, isDragging: boolean) => ReactNode }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id })
  const style: React.CSSProperties = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.4 : 1,
    ...extraStyle,
  }
  const handle = (
    <button {...attributes} {...listeners}
      className="flex items-center gap-1 px-2 py-1 bg-white border border-gray-200 rounded-lg shadow-sm text-gray-400 hover:text-gray-700 cursor-grab active:cursor-grabbing touch-none text-xs"
      title="Glisser pour réordonner">
      <GripVertical size={13} /> Déplacer
    </button>
  )
  return <div ref={setNodeRef} style={style}>{children(handle, isDragging)}</div>
}

/** Masque un bloc selon le terminal : la page s'allège sur petit écran sans changer d'adresse. */
function classeTerminal(b: Bloc): string {
  return [b.masque_mobile && 'max-sm:hidden', b.masque_tablette && 'sm:max-lg:hidden', b.masque_ordinateur && 'lg:hidden']
    .filter(Boolean).join(' ')
}

/** Calcule le style CSS Grid d'un bloc selon column_span et row_break */
function blocGridStyle(b: Bloc): React.CSSProperties {
  const span = Math.max(1, Math.min(12, b.column_span ?? 12))
  const style: React.CSSProperties = { gridColumn: `span ${span} / span ${span}` }
  if (b.row_break) style.gridColumnStart = 1
  return style
}

export default function CmsBlocsArea({ slug, blocs, page, renderBloc, publicQueryKey }: Props) {
  const uid = useId()
  const auth = useAuth()
  const canEdit = auth.hasModuleAdmin('site_public')
  const [editMode, setEditMode] = useState(false)
  const [editingBloc, setEditingBloc] = useState<Bloc | null>(null)
  const [editingBlocTab, setEditingBlocTab] = useState<'edit' | 'history'>('edit')
  const [showPageSettings, setShowPageSettings] = useState(false)
  const [pageSettingsTab, setPageSettingsTab] = useState<'settings' | 'history'>('settings')
  const [previewing, setPreviewing] = useState(false)
  const qc = useQueryClient()

  const { data: paniers = [] } = useQuery<PanierPublic[]>({
    queryKey: ['public-paniers-list'],
    queryFn: () => axios.get('/api/public/paniers').then(r => r.data),
    enabled: canEdit && editMode,
  })

  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 5 } }))

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: publicQueryKey })
    qc.invalidateQueries({ queryKey: ['public-nav'] })
    qc.invalidateQueries({ queryKey: ['admin-blocs'] })
    qc.invalidateQueries({ queryKey: ['admin-pages'] })
  }

  const saveBlocMut = useMutation({
    mutationFn: (b: Partial<Bloc>) =>
      b.id ? axios.put(`/api/admin/site-public/blocs/${b.id}`, b)
           : axios.post('/api/admin/site-public/blocs', b),
    onSuccess: () => { invalidate(); setEditingBloc(null) },
  })
  const saveDraftMut = useMutation({
    mutationFn: (b: Partial<Bloc>) =>
      axios.post(`/api/admin/site-public/blocs/${b.id}/draft`, b),
    onSuccess: () => { invalidate(); setEditingBloc(null) },
  })
  const delBlocMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/site-public/blocs/${id}`),
    onSuccess: invalidate,
  })
  const updatePageMut = useMutation({
    mutationFn: (body: Partial<PageMeta>) =>
      axios.put(`/api/admin/site-public/pages/${page!.id}`, body),
    onSuccess: invalidate,
  })
  const translatePageMut = useMutation({
    mutationFn: (lang: string) =>
      axios.post(`/api/admin/site-public/pages/${page!.id}/translate`, { lang }),
    onSuccess: () => { invalidate(); notifier('Traduction créée. Rendez-vous dans Pages et menu pour la compléter et la publier.', 'succes') },
    onError: (err: any) => notifier(err?.response?.data?.detail || 'La création de la traduction a échoué.', 'erreur'),
  })

  function addBloc() {
    saveBlocMut.mutate({
      slug,
      titre: '',
      contenu: '',
      type: 'texte',
      actif: true,
      ordre: blocs.length,
    })
  }

  function handleDragEnd(e: DragEndEvent) {
    const { active, over } = e
    if (!over || active.id === over.id) return
    const oldIdx = blocs.findIndex(b => `bloc-${b.id}` === active.id)
    const newIdx = blocs.findIndex(b => `bloc-${b.id}` === over.id)
    if (oldIdx < 0 || newIdx < 0) return
    const reordered = arrayMove(blocs, oldIdx, newIdx)
    const items = reordered.map((b, i) => ({ id: b.id, ordre: i }))
    axios.put('/api/admin/site-public/blocs/reorder', items).then(invalidate)
  }

  // Mode normal : non admin OU mode édition désactivé
  if (!canEdit || !editMode) {
    return (
      <>
        <div className="cms-row">
          {blocs.map(b => (
            <div key={b.id} style={blocGridStyle(b)} className={classeTerminal(b)}>{renderBloc(b)}</div>
          ))}
        </div>
        {canEdit && (
          <button onClick={() => setEditMode(true)}
            className="fixed bottom-6 right-6 z-40 flex items-center gap-2 px-4 py-3 bg-primary text-white rounded-full shadow-lg hover:bg-primary/90 text-sm font-medium"
            title="Activer le mode édition">
            <Pencil size={15} /> Mode édition
          </button>
        )}
      </>
    )
  }

  // Mode aperçu : on rend les blocs sans overlay, avec un bandeau de retour
  if (previewing) {
    return (
      <>
        <div className="rounded-2xl bg-amber-50 border border-amber-200 px-4 py-2 flex items-center gap-3 mb-4">
          <Pencil size={14} className="text-amber-700" />
          <span className="text-sm text-amber-800 font-medium">Mode aperçu : la page est affichée comme la verraient les visiteurs.</span>
          <button onClick={() => setPreviewing(false)}
            className="ml-auto text-xs text-amber-700 hover:text-amber-900 font-medium underline">
            Reprendre l'édition
          </button>
        </div>
        <div className="cms-row">
          {blocs.map(b => (
            <div key={b.id} style={blocGridStyle(b)} className={classeTerminal(b)}>{renderBloc(b)}</div>
          ))}
        </div>
      </>
    )
  }

  // Mode édition
  return (
    <>
      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
        <SortableContext items={blocs.map(b => `bloc-${b.id}`)} strategy={verticalListSortingStrategy}>
          <div className="cms-row">
          {blocs.map(b => (
            <SortableWrap key={b.id} id={`bloc-${b.id}`} extraStyle={blocGridStyle(b)}>
              {(handle, isDragging) => (
                <div className={`relative group ring-2 ring-dashed ${b.actif ? 'ring-primary/40' : 'ring-amber-300'} rounded-2xl ${isDragging ? '' : ''}`}>
                  {/* Overlay contrôles : au-dessus, à gauche et à droite */}
                  <div className="absolute -top-3 left-3 z-10">{handle}</div>
                  <div className="absolute -top-3 right-3 z-10 flex items-center gap-1">
                    {!b.actif && (
                      <span className="px-2 py-0.5 bg-amber-100 text-amber-700 rounded-full text-xs font-medium">
                        Masqué
                      </span>
                    )}
                    {b.draft_id && (
                      <span className="px-2 py-0.5 bg-orange-100 text-orange-700 rounded-full text-xs font-medium" title="Un brouillon non publié existe pour ce bloc : accéder à l'historique pour le publier ou l'ignorer">
                        Brouillon
                      </span>
                    )}
                    {(b.date_debut || b.date_fin) && (() => {
                      const today = new Date().toISOString().slice(0, 10)
                      const before = b.date_debut && today < b.date_debut
                      const after = b.date_fin && today > b.date_fin
                      const label = before ? `À partir du ${dateFr(b.date_debut)}` : after ? `Terminé le ${dateFr(b.date_fin)}` : 'Programmé'
                      const cls = before ? 'bg-blue-100 text-blue-700' : after ? 'bg-gray-100 text-gray-500' : 'bg-emerald-100 text-emerald-700'
                      return (
                        <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${cls}`} title={`Affiché du ${dateFr(b.date_debut, '…')} au ${dateFr(b.date_fin, '…')}`}>
                          {label}
                        </span>
                      )
                    })()}
                    <button onClick={() => saveBlocMut.mutate({ ...b, actif: !b.actif })}
                      className="flex items-center gap-1 px-2 py-1 bg-white border border-gray-200 rounded-lg shadow-sm text-gray-500 hover:text-gray-900 text-xs"
                      title={b.actif ? 'Masquer ce bloc' : 'Afficher ce bloc'}>
                      {b.actif ? <Eye size={13} /> : <EyeOff size={13} />}
                    </button>
                    <button onClick={() => setEditingBloc(b)}
                      className="flex items-center gap-1 px-2 py-1 bg-white border border-gray-200 rounded-lg shadow-sm text-primary hover:bg-primary/5 text-xs font-medium"
                      title="Éditer">
                      <Pencil size={13} /> Éditer
                    </button>
                    <button onClick={async () => { if (await demander('Supprimer ce bloc ?', 'Supprimer')) delBlocMut.mutate(b.id) }}
                      className="flex items-center gap-1 px-2 py-1 bg-white border border-gray-200 rounded-lg shadow-sm text-gray-400 hover:text-red-500 text-xs"
                      title="Supprimer">
                      <Trash2 size={13} />
                    </button>
                  </div>
                  {renderBloc(b)}
                </div>
              )}
            </SortableWrap>
          ))}
          </div>
        </SortableContext>
      </DndContext>

      {blocs.length === 0 && (
        <div className="rounded-2xl border-2 border-dashed border-gray-200 px-6 py-10 text-center text-sm text-gray-400">
          Aucun bloc sur cette page. Cliquez sur « Ajouter un bloc » pour commencer.
        </div>
      )}

      <button onClick={addBloc}
        className="w-full flex items-center justify-center gap-2 mt-2 py-3 border-2 border-dashed border-primary/30 hover:border-primary/60 hover:bg-primary/5 text-primary rounded-2xl text-sm font-medium">
        <Plus size={14} /> Ajouter un bloc
      </button>

      {/* Toolbar flottante en bas */}
      <div className="fixed bottom-6 left-1/2 -translate-x-1/2 z-40 flex items-center gap-2 bg-white border border-gray-200 rounded-full shadow-lg px-2 py-1.5">
        <span className="px-3 text-xs font-medium text-primary flex items-center gap-1.5">
          <Pencil size={12} /> Mode édition
        </span>
        {page && (
          <button onClick={() => setShowPageSettings(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-gray-600 hover:bg-gray-100 rounded-full font-medium"
            title="Réglages de la page">
            <Settings size={13} /> Réglages page
          </button>
        )}
        <button onClick={() => setPreviewing(true)}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-gray-600 hover:bg-gray-100 rounded-full font-medium"
          title="Voir la page comme un visiteur (sans les contrôles d'édition)">
          <Monitor size={13} /> Aperçu
        </button>
        {page && (
          <span className="flex items-center gap-1.5 px-3 py-1.5 text-xs">
            {page.actif ? (
              <><Globe size={12} className="text-green-600" /> <span className="text-green-700 font-medium">En ligne</span></>
            ) : (
              <><GlobeLock size={12} className="text-amber-600" /> <span className="text-amber-700 font-medium">Hors ligne</span></>
            )}
          </span>
        )}
        <button onClick={() => setEditMode(false)}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-gray-600 hover:bg-gray-100 rounded-full font-medium">
          <Check size={13} /> Terminer
        </button>
      </div>

      {/* Drawer édition bloc */}
      {editingBloc && (
        <div className="fixed inset-0 z-50 flex">
          <div className="flex-1 bg-black/30" onClick={() => { setEditingBloc(null); setEditingBlocTab('edit') }} />
          <div className="w-full max-w-xl h-full bg-gray-50 shadow-2xl overflow-y-auto">
            <div className="sticky top-0 bg-white border-b border-gray-200 px-5 pt-3 flex items-center justify-between">
              <div className="flex items-center gap-1">
                <button onClick={() => setEditingBlocTab('edit')}
                  className={`px-3 py-2 text-sm font-medium border-b-2 ${editingBlocTab === 'edit' ? 'text-primary border-primary' : 'text-gray-500 border-transparent hover:text-gray-700'}`}>
                  Édition
                </button>
                {editingBloc.id && (
                  <button onClick={() => setEditingBlocTab('history')}
                    className={`px-3 py-2 text-sm font-medium border-b-2 ${editingBlocTab === 'history' ? 'text-primary border-primary' : 'text-gray-500 border-transparent hover:text-gray-700'}`}>
                    Historique
                  </button>
                )}
              </div>
              <button onClick={() => { setEditingBloc(null); setEditingBlocTab('edit') }} className="p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-lg">
                <X size={16} />
              </button>
            </div>
            <div className="p-5">
              {editingBlocTab === 'edit' ? (
                <BlocEditor bloc={editingBloc}
                  onSave={b => saveBlocMut.mutate(b)}
                  onSaveDraft={editingBloc.id ? b => saveDraftMut.mutate(b) : undefined}
                  hasUnpublishedDraft={!!editingBloc.draft_id}
                  paniers={paniers}
                  onImageUploaded={(id, url) => setEditingBloc(prev => prev && prev.id === id ? { ...prev, image_url: url } : prev)}
                />
              ) : editingBloc.id ? (
                <HistoryPanel kind="bloc" id={editingBloc.id}
                  onRestored={() => { setEditingBloc(null); setEditingBlocTab('edit') }} />
              ) : null}
            </div>
          </div>
        </div>
      )}

      {/* Modal réglages page */}
      {showPageSettings && page && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/30" onClick={() => { setShowPageSettings(false); setPageSettingsTab('settings') }}>
          <div className="bg-white rounded-2xl shadow-xl max-w-md w-full p-6 space-y-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1 -mb-1">
                <button onClick={() => setPageSettingsTab('settings')}
                  className={`px-3 py-2 text-sm font-semibold border-b-2 ${pageSettingsTab === 'settings' ? 'text-primary border-primary' : 'text-gray-500 border-transparent hover:text-gray-700'}`}>
                  Réglages
                </button>
                <button onClick={() => setPageSettingsTab('history')}
                  className={`px-3 py-2 text-sm font-semibold border-b-2 ${pageSettingsTab === 'history' ? 'text-primary border-primary' : 'text-gray-500 border-transparent hover:text-gray-700'}`}>
                  Historique
                </button>
              </div>
              <button onClick={() => { setShowPageSettings(false); setPageSettingsTab('settings') }} className="p-1 text-gray-400 hover:text-gray-700">
                <X size={16} />
              </button>
            </div>
            {pageSettingsTab === 'history' ? (
              <HistoryPanel kind="page" id={page.id}
                onRestored={() => { setShowPageSettings(false); setPageSettingsTab('settings') }} />
            ) : (
            <div className="space-y-3">
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-500 block mb-1">Titre de la page</label>
                <input id={`${uid}-1`} defaultValue={page.titre}
                  onBlur={e => { const v = e.target.value.trim(); if (v && v !== page.titre) updatePageMut.mutate({ titre: v }) }}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
              </div>
              <button onClick={() => updatePageMut.mutate({ actif: !page.actif })}
                className={`w-full flex items-center justify-between px-4 py-3 rounded-xl border ${page.actif ? 'border-green-200 bg-green-50' : 'border-amber-200 bg-amber-50'}`}>
                <span className="flex items-center gap-2 text-sm font-medium">
                  {page.actif ? <><Globe size={14} className="text-green-700" /> <span className="text-green-800">En ligne</span></>
                              : <><GlobeLock size={14} className="text-amber-700" /> <span className="text-amber-800">Hors ligne</span></>}
                </span>
                <span className="text-xs text-gray-500">{page.actif ? 'Cliquer pour dépublier' : 'Cliquer pour publier'}</span>
              </button>
              <button onClick={() => updatePageMut.mutate({ dans_nav: !page.dans_nav })}
                className="w-full flex items-center justify-between px-4 py-3 rounded-xl border border-gray-200 hover:bg-gray-50">
                <span className="flex items-center gap-2 text-sm font-medium">
                  {page.dans_nav ? <><Eye size={14} className="text-gray-700" /> Visible dans le menu</>
                                 : <><EyeOff size={14} className="text-gray-400" /> Masqué du menu</>}
                </span>
                <span className="text-xs text-gray-500">Cliquer pour basculer</span>
              </button>
              {page.type === 'builtin' && (
                <p className="text-xs text-gray-400 italic">Cette page est une page système. Elle ne peut pas être supprimée.</p>
              )}
              <div className="pt-2 mt-2 border-t border-gray-100">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Langue</p>
                <select defaultValue={page.lang || 'fr'}
                  onBlur={e => { const v = e.target.value; if (v !== (page.lang || 'fr')) updatePageMut.mutate({ lang: v }) }}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  {Object.entries(LANG_LABELS).map(([code, label]) => (
                    <option key={code} value={code}>{label} ({code})</option>
                  ))}
                </select>
                {page.translation_of && (
                  <p className="text-xs text-gray-400 italic mt-1">Cette page est une traduction de la page #{page.translation_of}.</p>
                )}
                {(() => {
                  const d = pageDesyncDays(page)
                  if (d === null || d <= 0) return null
                  return (
                    <div className="mt-2 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
                      <strong>Traduction désynchronisée</strong> : la page source a été modifiée il y a {d} jour{d > 1 ? 's' : ''} sans répercussion sur cette version. Pensez à la mettre à jour pour éviter une dérive de contenu.
                    </div>
                  )
                })()}
                <div className="flex flex-wrap gap-2 mt-3">
                  <p className="text-xs text-gray-500 w-full">Créer une version dans une autre langue (duplique cette page et ses blocs) :</p>
                  {Object.entries(LANG_LABELS)
                    .filter(([code]) => code !== (page.lang || 'fr'))
                    .map(([code, label]) => (
                    <button key={code}
                      onClick={async () => { if (await demander(`Créer une version ${label} de cette page ? La nouvelle page sera créée hors ligne, à compléter avant publication.`)) translatePageMut.mutate(code) }}
                      disabled={translatePageMut.isPending}
                      className="px-2 py-1 border border-gray-200 rounded-lg text-xs hover:bg-gray-50 disabled:opacity-40">
                      {label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="pt-2 mt-2 border-t border-gray-100">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Référencement (SEO)</p>
                <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-500 block mb-1">Description meta (160 caractères max)</label>
                <textarea id={`${uid}-2`} defaultValue={page.meta_description ?? ''}
                  rows={2}
                  maxLength={300}
                  onBlur={e => { const v = e.target.value.trim() || null; if (v !== (page.meta_description ?? null)) updatePageMut.mutate({ meta_description: v }) }}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
                  placeholder="Apparaît dans les résultats Google sous le titre de la page" />
                <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-500 block mt-3 mb-1">Titre OpenGraph (réseaux sociaux)</label>
                <input id={`${uid}-3`} defaultValue={page.og_title ?? ''}
                  maxLength={200}
                  onBlur={e => { const v = e.target.value.trim() || null; if (v !== (page.og_title ?? null)) updatePageMut.mutate({ og_title: v }) }}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
                  placeholder="Par défaut : titre de la page" />
                <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-500 block mt-3 mb-1">Image OpenGraph (1200×630 px recommandé)</label>
                <input id={`${uid}-4`} defaultValue={page.og_image ?? ''}
                  onBlur={e => { const v = e.target.value.trim() || null; if (v !== (page.og_image ?? null)) updatePageMut.mutate({ og_image: v }) }}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm font-mono text-xs focus:outline-none focus:ring-2 focus:ring-primary/30"
                  placeholder="https://… ou /uploads/…" />
              </div>
            </div>
            )}
          </div>
        </div>
      )}
    </>
  )
}
