import { useState, useRef, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { demander } from '../lib/dialogue'
import { useDebounce } from '../hooks/useDebounce'
import {
  Plus, Trash2, Save, FileText, ExternalLink,
  ChevronDown, ChevronRight, ImagePlus, X, GripVertical,
  EyeOff as Hide, Eye as Show, Lock, Search,
} from 'lucide-react'
import {
  DndContext, closestCenter, PointerSensor, useSensor, useSensors,
  DragEndEvent,
} from '@dnd-kit/core'
import {
  SortableContext, useSortable, verticalListSortingStrategy, arrayMove,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import RichTextEditor from '../components/RichTextEditor'

interface Page {
  id: number; type: 'builtin'|'custom'; slug: string; titre: string;
  parent_id: number|null; ordre: number; dans_nav: boolean; actif: boolean;
  lang?: string; translation_of?: number|null;
  updated_at?: string|null; source_updated_at?: string|null; gabarit?: string|null; masque_mobile?: boolean|number;
}

/** Calcule le retard de traduction en jours (négatif ou 0 = à jour, positif = désynchronisée) */
export function desyncDays(p: Page): number | null {
  if (!p.translation_of || !p.updated_at || !p.source_updated_at) return null
  const u = new Date(p.updated_at.replace(' ', 'T')).getTime()
  const s = new Date(p.source_updated_at.replace(' ', 'T')).getTime()
  if (s <= u) return 0
  return Math.floor((s - u) / (1000 * 60 * 60 * 24))
}
interface Bloc { id: number; slug: string; type: 'texte'|'carousel'; titre: string|null; contenu: string|null; image_url: string|null; panier_id: number|null; site_id: number|null; actif: boolean; ordre: number }
interface PanierPublic { id: number; titre_public: string|null; nb_items: number }

const BUILTIN_URLS: Record<string, string> = {
  accueil: '/', catalogue: '/catalogue', bibliotheque: '/bibliotheque',
  agenda: '/agenda', 'mon-compte': '/mon-compte',
}
function pageUrl(slug: string, type: string) {
  return BUILTIN_URLS[slug] ?? (type === 'builtin' ? `/${slug}` : `/page/${slug}`)
}

const inputCls = "w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"

// ── BlocEditor ───────────────────────────────────────────────────────────────

function BlocEditor({ bloc, onSave, onDelete, onImageUploaded, paniers, dragHandle }: {
  bloc: Partial<Bloc>; onSave: (b: Partial<Bloc>) => void; onDelete?: () => void
  onImageUploaded?: (id: number, url: string) => void
  paniers: PanierPublic[]
  dragHandle?: React.ReactNode
}) {
  const uid = useId()
  const [local, setLocal] = useState({ ...bloc })
  const [uploading, setUploading] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const dirty = JSON.stringify(local) !== JSON.stringify(bloc)

  async function handleImageUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file || !bloc.id) return
    setUploading(true)
    const fd = new FormData()
    fd.append('file', file)
    try {
      const r = await axios.post(`/api/admin/site-public/blocs/${bloc.id}/image`, fd)
      setLocal(p => ({ ...p, image_url: r.data.url }))
      onImageUploaded?.(bloc.id!, r.data.url)
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  const isCarousel = local.type === 'carousel'

  return (
    <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
      <div className="px-3 py-2 border-b border-gray-100 flex items-center gap-2">
        {dragHandle}
        <input value={local.titre ?? ''} onChange={e => setLocal(p => ({ ...p, titre: e.target.value }))}
          placeholder={isCarousel ? "Titre du carrousel (optionnel)" : "Titre du bloc (optionnel)"}
          className="flex-1 text-sm font-medium border-0 focus:outline-none focus:ring-0 placeholder-gray-300" />
        <div className="flex items-center gap-1 shrink-0">
          <select value={local.type ?? 'texte'} onChange={e => setLocal(p => ({ ...p, type: e.target.value as 'texte'|'carousel' }))}
            className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-primary/30 text-gray-500">
            <option value="texte">Texte</option>
            <option value="carousel">Carrousel</option>
          </select>
          <label className="flex items-center gap-1.5 text-xs text-gray-400 cursor-pointer px-2.5 py-1.5 rounded-lg hover:bg-gray-100">
            <input type="checkbox" checked={local.actif ?? true} onChange={e => setLocal(p => ({ ...p, actif: e.target.checked }))} />
            Actif
          </label>
          {dirty && (
            <button onClick={() => onSave(local)}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-primary text-white rounded-lg text-xs font-medium hover:bg-primary/90">
              <Save size={12} /> Enregistrer
            </button>
          )}
          {onDelete && (
            <button onClick={onDelete} className="p-1.5 text-gray-300 hover:text-red-500 hover:bg-red-50 rounded-lg">
              <Trash2 size={13} />
            </button>
          )}
        </div>
      </div>

      {isCarousel ? (
        <div className="px-4 py-4 space-y-2">
          {paniers.length === 0 ? (
            <p className="text-xs text-amber-600 bg-amber-50 rounded-lg px-3 py-2">
              Aucun panier "site public" disponible. Allez dans Paniers, créez un panier de notices et activez l'option "Afficher sur le site".
            </p>
          ) : (
            <div className="space-y-1">
              <label htmlFor={`${uid}-1`} className="text-xs text-gray-500">Panier à afficher</label>
              <select id={`${uid}-1`} value={local.panier_id ?? ''} onChange={e => setLocal(p => ({ ...p, panier_id: e.target.value ? Number(e.target.value) : null }))}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                <option value="">Choisir un panier</option>
                {paniers.map(p => (
                  <option key={p.id} value={p.id}>{p.titre_public || `Panier #${p.id}`} ({p.nb_items} notices)</option>
                ))}
              </select>
            </div>
          )}
        </div>
      ) : (
        <>
          <div className="px-4 pt-3">
            {local.image_url ? (
              <div className="relative inline-block mb-2">
                <img src={local.image_url} alt="" className="max-h-40 rounded-lg border border-gray-200 object-cover" />
                <button onClick={() => { setLocal(p => ({ ...p, image_url: null })); onSave({ ...local, image_url: null }) }}
                  className="absolute -top-2 -right-2 bg-white border border-gray-200 rounded-full p-0.5 text-gray-400 hover:text-red-500 shadow-sm">
                  <X size={12} />
                </button>
              </div>
            ) : (
              <button onClick={() => fileRef.current?.click()} disabled={!bloc.id || uploading}
                className="flex items-center gap-2 text-xs text-gray-400 hover:text-primary border border-dashed border-gray-300 hover:border-primary/40 rounded-lg px-3 py-2 mb-2 disabled:opacity-40">
                <ImagePlus size={13} />
                {uploading ? 'Envoi…' : 'Ajouter une image'}
                {!bloc.id && <span className="text-gray-300">(enregistrez d'abord)</span>}
              </button>
            )}
            <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={handleImageUpload} />
          </div>
          <div className="px-3 pb-3">
            <RichTextEditor
              value={local.contenu ?? ''}
              onChange={html => setLocal(p => ({ ...p, contenu: html }))}
              placeholder="Rédigez votre contenu ici…"
              minHeight="100px"
            />
          </div>
        </>
      )}
    </div>
  )
}

// ── Sortable wrappers ────────────────────────────────────────────────────────

function SortableBloc({ bloc, ...rest }: { bloc: Bloc } & Omit<Parameters<typeof BlocEditor>[0], 'bloc' | 'dragHandle'>) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: `bloc-${bloc.id}` })
  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.4 : 1,
  }
  const handle = (
    <button {...attributes} {...listeners}
      className="p-1 text-gray-300 hover:text-gray-600 cursor-grab active:cursor-grabbing touch-none"
      title="Déplacer">
      <GripVertical size={14} />
    </button>
  )
  return (
    <div ref={setNodeRef} style={style}>
      <BlocEditor bloc={bloc} {...rest} dragHandle={handle} />
    </div>
  )
}

// ── PageSection ──────────────────────────────────────────────────────────────

function PageSection({ page, blocs, allPages, paniers, onSaveBloc, onDeleteBloc, onAddBloc, onImageUploaded, onUpdatePage, onDeletePage, onReorderBlocs, dragHandle }: {
  page: Page; blocs: Bloc[]; allPages: Page[]; paniers: PanierPublic[]
  onSaveBloc: (b: Partial<Bloc>) => void; onDeleteBloc: (id: number) => void; onAddBloc: (slug: string) => void
  onImageUploaded: (id: number, url: string) => void
  onUpdatePage: (p: Partial<Page> & { id: number }) => void
  onDeletePage: (id: number) => void
  onReorderBlocs: (slug: string, newOrder: Bloc[]) => void
  dragHandle?: React.ReactNode
}) {
  const [open, setOpen] = useState(false)
  const [editingTitle, setEditingTitle] = useState(false)
  const [title, setTitle] = useState(page.titre)
  const { data: gabarits = [] } = useQuery<{ code: string; libelle: string }[]>({
    queryKey: ['public-gabarits'],
    queryFn: () => axios.get('/api/public/gabarits').then(r => r.data),
    staleTime: 10 * 60 * 1000,
  })

  const children = allPages.filter(p => p.parent_id === page.id)
  const url = pageUrl(page.slug, page.type)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }))

  function handleDragEnd(e: DragEndEvent) {
    const { active, over } = e
    if (!over || active.id === over.id) return
    const oldIdx = blocs.findIndex(b => `bloc-${b.id}` === active.id)
    const newIdx = blocs.findIndex(b => `bloc-${b.id}` === over.id)
    if (oldIdx < 0 || newIdx < 0) return
    onReorderBlocs(page.slug, arrayMove(blocs, oldIdx, newIdx))
  }

  return (
    <div className={`border rounded-2xl overflow-hidden ${page.parent_id !== null ? 'ml-8 border-gray-100' : 'border-gray-200'}`}>
      <div className="flex items-center gap-2 px-4 py-3 bg-white hover:bg-gray-50">
        {dragHandle}
        <button onClick={() => setOpen(o => !o)} className="p-1 text-gray-400 hover:text-gray-600">
          {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>

        {editingTitle ? (
          <input autoFocus value={title} onChange={e => setTitle(e.target.value)}
            onBlur={() => { onUpdatePage({ id: page.id, titre: title }); setEditingTitle(false) }}
            onKeyDown={e => { if (e.key === 'Enter') { onUpdatePage({ id: page.id, titre: title }); setEditingTitle(false) } if (e.key === 'Escape') { setTitle(page.titre); setEditingTitle(false) } }}
            className="flex-1 text-sm font-semibold border-b border-primary focus:outline-none bg-transparent" />
        ) : (
          <span className="flex-1 text-sm font-semibold text-gray-900 cursor-pointer hover:text-primary"
            onClick={() => setEditingTitle(true)}>
            {page.titre}
          </span>
        )}

        {page.type === 'builtin' && (
          <span className="text-xs bg-gray-100 text-gray-400 px-2 py-0.5 rounded-full flex items-center gap-1">
            <Lock size={9} /> système
          </span>
        )}

        <div className="flex flex-wrap items-center justify-end gap-1">
          <label className="flex items-center gap-1 text-xs text-gray-600 px-1 cursor-pointer" title="Retire cette page du menu sur téléphone, pour alléger l'interface">
            <input type="checkbox" checked={!!page.masque_mobile} onChange={e => onUpdatePage({ id: page.id, masque_mobile: e.target.checked })} /> Masquée sur téléphone
          </label>
          {gabarits.length > 0 && (
            <select value={page.gabarit || 'standard'} aria-label={`Gabarit de la page ${page.titre}`} title="Gabarit de la page"
              onChange={e => onUpdatePage({ id: page.id, gabarit: e.target.value })}
              className="text-xs border border-gray-200 rounded-lg px-1.5 py-1 max-w-36">
              {gabarits.map(g => <option key={g.code} value={g.code}>{g.libelle}</option>)}
            </select>
          )}
          <button onClick={() => onUpdatePage({ id: page.id, actif: !page.actif })}
            className={`px-2 py-1 rounded-lg text-xs font-medium ${page.actif ? 'bg-green-50 text-green-700 hover:bg-green-100' : 'bg-gray-100 text-gray-400 hover:bg-gray-200'}`}
            title={page.actif ? 'Page publiée, cliquer pour dépublier' : 'Page hors ligne, cliquer pour publier'}>
            {page.actif ? 'En ligne' : 'Hors ligne'}
          </button>
          <button onClick={() => onUpdatePage({ id: page.id, dans_nav: !page.dans_nav })}
            className={`p-1.5 rounded-lg ${page.dans_nav ? 'text-green-500 hover:bg-green-50' : 'text-gray-300 hover:bg-gray-100'}`}
            title={page.dans_nav ? 'Visible dans le menu' : 'Masqué du menu'}>
            {page.dans_nav ? <Show size={13} /> : <Hide size={13} />}
          </button>
          <a href={url} target="_blank" rel="noopener noreferrer"
            className="p-1.5 text-gray-300 hover:text-primary rounded-lg hover:bg-gray-100" title="Voir la page">
            <ExternalLink size={13} />
          </a>
          {page.type === 'custom' && (
            <button onClick={async () => { if (await demander(`Supprimer la page « ${page.titre} » et tout son contenu ?`, 'Supprimer')) onDeletePage(page.id) }}
              className="p-1.5 text-gray-300 hover:text-red-500 hover:bg-red-50 rounded-lg">
              <Trash2 size={13} />
            </button>
          )}
        </div>
      </div>

      {open && (
        <div className="border-t border-gray-100 bg-gray-50 px-5 py-4 space-y-3">
          {blocs.length === 0 && <p className="text-xs text-gray-300 italic">Aucun bloc de contenu.</p>}
          <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
            <SortableContext items={blocs.map(b => `bloc-${b.id}`)} strategy={verticalListSortingStrategy}>
              <div className="space-y-3">
                {blocs.map(b => (
                  <SortableBloc key={b.id} bloc={b}
                    onSave={onSaveBloc}
                    onDelete={async () => { if (await demander('Supprimer ce bloc ?', 'Supprimer')) onDeleteBloc(b.id) }}
                    onImageUploaded={onImageUploaded} paniers={paniers} />
                ))}
              </div>
            </SortableContext>
          </DndContext>
          <button onClick={() => onAddBloc(page.slug)}
            className="flex items-center gap-2 text-xs text-primary hover:text-primary/80 px-3 py-2 rounded-lg border border-dashed border-primary/30 hover:border-primary/60 w-full justify-center">
            <Plus size={12} /> Ajouter un bloc de contenu
          </button>

          {children.length > 0 && (
            <div className="pt-2 space-y-2">
              <p className="text-xs font-medium text-gray-400 uppercase tracking-wide">Sous-pages</p>
              {children.map(child => (
                <SubPageEntry key={child.id} page={child} allPages={allPages} depth={1} />
              ))}
              <p className="text-xs text-gray-400 italic pt-1">L'édition complète d'une sous-page se fait via le bouton « Mode édition » directement sur la page publique (icône <ExternalLink size={10} className="inline -mt-0.5" />).</p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// Barre de recherche dans le contenu CMS
function CmsSearchBar() {
  const [q, setQ] = useState('')
  const debounced = useDebounce(q, 250)
  const { data, isFetching } = useQuery<{ pages: any[]; blocs: any[] }>({
    queryKey: ['cms-search', debounced],
    queryFn: () => axios.get('/api/admin/site-public/search', { params: { q: debounced } }).then(r => r.data),
    enabled: debounced.trim().length >= 2,
  })
  const total = (data?.pages?.length ?? 0) + (data?.blocs?.length ?? 0)
  return (
    <div className="bg-white rounded-2xl border border-gray-200 p-5">
      <div className="relative">
        <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
        <input value={q} onChange={e => setQ(e.target.value)}
          placeholder="Rechercher dans les pages et les blocs (titres et contenu)…"
          className="w-full pl-9 pr-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
      </div>
      {debounced.trim().length >= 2 && (
        <div className="mt-3 text-xs">
          {isFetching && <p className="text-gray-400 italic">Recherche…</p>}
          {!isFetching && total === 0 && <p className="text-gray-400 italic">Aucun résultat pour <strong>« {debounced} »</strong></p>}
          {data?.pages?.length ? (
            <div className="space-y-1 mt-2">
              <p className="text-gray-400 uppercase tracking-wide font-semibold">Pages ({data.pages.length})</p>
              {data.pages.map((p: any) => (
                <a key={`p-${p.id}`} href={pageUrl(p.slug, p.type)} target="_blank" rel="noopener noreferrer"
                  className="flex items-center gap-2 px-3 py-1.5 rounded hover:bg-gray-50 text-sm">
                  <FileText size={11} className="text-gray-400" />
                  <span className="text-gray-700 hover:text-primary">{p.titre}</span>
                  <span className="ml-auto text-gray-300 font-mono">{pageUrl(p.slug, p.type)}</span>
                </a>
              ))}
            </div>
          ) : null}
          {data?.blocs?.length ? (
            <div className="space-y-1 mt-3">
              <p className="text-gray-400 uppercase tracking-wide font-semibold">Blocs ({data.blocs.length})</p>
              {data.blocs.map((b: any) => (
                <a key={`b-${b.id}`} href={pageUrl(b.slug, 'custom')} target="_blank" rel="noopener noreferrer"
                  className="block px-3 py-2 rounded hover:bg-gray-50 text-sm border border-gray-100">
                  <div className="flex items-center gap-2">
                    <span className="text-gray-700 font-medium">{b.titre || <span className="italic text-gray-400">Bloc sans titre</span>}</span>
                    {!b.actif && <span className="text-xs px-1.5 py-0.5 bg-amber-50 text-amber-700 rounded">masqué</span>}
                    <span className="ml-auto text-gray-300 font-mono">{b.slug}</span>
                  </div>
                  {b.extrait && <p className="text-gray-500 mt-1 text-xs leading-relaxed">{b.extrait}</p>}
                </a>
              ))}
            </div>
          ) : null}
        </div>
      )}
    </div>
  )
}

// Affichage récursif d'une sous-page dans la section Sous-pages d'un parent
function SubPageEntry({ page, allPages, depth }: { page: Page; allPages: Page[]; depth: number }) {
  const grandchildren = allPages.filter(p => p.parent_id === page.id).sort((a, b) => a.ordre - b.ordre)
  const indent = depth === 1 ? 'ml-4' : 'ml-8'
  return (
    <>
      <div className={`${indent} border border-gray-100 rounded-xl bg-white px-4 py-2 flex items-center gap-2`}>
        <span className="flex-1 text-sm text-gray-700">{page.titre}</span>
        <span className={`text-xs px-1.5 py-0.5 rounded-full ${page.actif ? 'text-green-700 bg-green-50' : 'text-amber-700 bg-amber-50'}`}>
          {page.actif ? 'En ligne' : 'Hors ligne'}
        </span>
        <a href={pageUrl(page.slug, page.type)} target="_blank" rel="noopener noreferrer"
          className="p-1 text-gray-300 hover:text-primary" title="Ouvrir la page"><ExternalLink size={12} /></a>
      </div>
      {grandchildren.map(gc => (
        <SubPageEntry key={gc.id} page={gc} allPages={allPages} depth={depth + 1} />
      ))}
    </>
  )
}

// Affichage récursif d'une page dans le plan du site (3 niveaux d'indentation)
function PageMapEntry({ page, allPages, depth }: { page: Page; allPages: Page[]; depth: number }) {
  const children = allPages.filter(p => p.parent_id === page.id).sort((a, b) => a.ordre - b.ordre)
  const url = pageUrl(page.slug, page.type)
  const indent = depth === 0 ? '' : depth === 1 ? 'ml-6' : 'ml-12'
  const dot = !page.actif ? 'bg-red-300' : page.dans_nav ? 'bg-green-400' : 'bg-gray-300'
  const titleCls = depth === 0
    ? `font-medium ${page.actif ? 'text-gray-700' : 'text-gray-400 line-through'}`
    : `${page.actif ? 'text-gray-600' : 'text-gray-400 line-through'}`
  const desync = desyncDays(page)
  return (
    <>
      <a href={url} target="_blank" rel="noopener noreferrer"
        className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm hover:bg-gray-50 group ${indent}`}>
        <span className={`w-1.5 h-1.5 rounded-full ${dot}`} />
        <span className={`group-hover:text-primary ${titleCls}`}>{page.titre}</span>
        {page.lang && page.lang !== 'fr' && (
          <span className="text-xs px-1.5 py-0.5 bg-gray-100 text-gray-600 rounded uppercase">{page.lang}</span>
        )}
        {desync !== null && desync > 0 && (
          <span className="text-xs px-1.5 py-0.5 bg-amber-100 text-amber-700 rounded font-medium"
            title={`La page source a été modifiée plus récemment que cette traduction.`}>
            désynchronisée : {desync} j
          </span>
        )}
        <span className="text-xs text-gray-300 font-mono ml-auto">{url}</span>
      </a>
      {children.map(child => (
        <PageMapEntry key={child.id} page={child} allPages={allPages} depth={depth + 1} />
      ))}
    </>
  )
}

function SortablePageSection(props: Parameters<typeof PageSection>[0]) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: `page-${props.page.id}` })
  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.4 : 1,
  }
  const handle = (
    <button {...attributes} {...listeners}
      className="p-1 text-gray-300 hover:text-gray-600 cursor-grab active:cursor-grabbing touch-none"
      title="Déplacer la page">
      <GripVertical size={14} />
    </button>
  )
  return (
    <div ref={setNodeRef} style={style}>
      <PageSection {...props} dragHandle={handle} />
    </div>
  )
}

// ── Main ─────────────────────────────────────────────────────────────────────

export default function AdminBlocsCms() {
  const qc = useQueryClient()
  const [showNewPage, setShowNewPage] = useState(false)
  const [newTitle, setNewTitle] = useState('')
  const [newParent, setNewParent] = useState<number|''>('')

  const { data: pages = [] } = useQuery<Page[]>({
    queryKey: ['admin-pages'],
    queryFn: () => axios.get('/api/admin/site-public/pages').then(r => r.data),
  })
  const { data: blocs = [] } = useQuery<Bloc[]>({
    queryKey: ['admin-blocs'],
    queryFn: () => axios.get('/api/admin/site-public/blocs').then(r => r.data),
  })
  const { data: paniers = [] } = useQuery<PanierPublic[]>({
    queryKey: ['public-paniers-list'],
    queryFn: () => axios.get('/api/public/paniers').then(r => r.data),
  })

  const invalidatePublic = () => {
    qc.invalidateQueries({ queryKey: ['admin-blocs'] })
    qc.invalidateQueries({ queryKey: ['public-blocs'] })
    qc.invalidateQueries({ queryKey: ['public-blocs-accueil'] })
  }

  const saveBlocMut = useMutation({
    mutationFn: (b: Partial<Bloc>) =>
      b.id ? axios.put(`/api/admin/site-public/blocs/${b.id}`, b)
           : axios.post('/api/admin/site-public/blocs', b),
    onSuccess: invalidatePublic,
  })
  const delBlocMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/site-public/blocs/${id}`),
    onSuccess: invalidatePublic,
  })
  const createPageMut = useMutation({
    mutationFn: (body: { titre: string; parent_id?: number }) =>
      axios.post('/api/admin/site-public/pages', body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-pages'] }); qc.invalidateQueries({ queryKey: ['public-nav'] }) },
  })
  const updatePageMut = useMutation({
    // La route attend la page entière : un réglage isolé (en ligne, menu, gabarit) repart avec le reste de la fiche.
    mutationFn: ({ id, ...body }: Partial<Page> & { id: number }) =>
      axios.put(`/api/admin/site-public/pages/${id}`, { ...pages.find(p => p.id === id), ...body }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-pages'] }); qc.invalidateQueries({ queryKey: ['public-nav'] }) },
  })
  const deletePageMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/site-public/pages/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-pages'] }); qc.invalidateQueries({ queryKey: ['public-nav'] }) },
  })

  function addBloc(slug: string) {
    saveBlocMut.mutate({ slug, titre: '', contenu: '', actif: true, ordre: blocs.filter(b => b.slug === slug).length })
  }
  function handleImageUploaded(id: number, url: string) {
    qc.setQueryData<Bloc[]>(['admin-blocs'], old => old ? old.map(b => b.id === id ? { ...b, image_url: url } : b) : old)
  }

  function reorderBlocsForSlug(slug: string, newOrder: Bloc[]) {
    qc.setQueryData<Bloc[]>(['admin-blocs'], old => {
      if (!old) return old
      const updated = newOrder.map((b, i) => ({ ...b, ordre: i }))
      const rest = old.filter(b => b.slug !== slug)
      return [...rest, ...updated]
    })
    const items = newOrder.map((b, i) => ({ id: b.id, ordre: i }))
    axios.put('/api/admin/site-public/blocs/reorder', items)
      .then(invalidatePublic)
  }

  const rootPages = pages.filter(p => p.parent_id === null).sort((a, b) => a.ordre - b.ordre)
  // Profondeur de chaque page (1 = top-level, 2 = sous-page, 3 = sous-sous-page)
  const depthOf = (p: Page): number => {
    let depth = 1, cur = p
    while (cur.parent_id != null && depth < 5) {
      const parent = pages.find(x => x.id === cur.parent_id)
      if (!parent) break
      cur = parent
      depth++
    }
    return depth
  }
  // Parents autorisés : niveau 1 ou 2 : pas niveau 3 (sinon profondeur 4 >= 3 niveaux d'enfants, dépasse la limite UX)
  const parentCandidates = pages
    .filter(p => depthOf(p) <= 2)
    .sort((a, b) => {
      // Tri hiérarchique : parent d'abord, puis ses enfants directs
      const da = depthOf(a), db = depthOf(b)
      if (da !== db) return da - db
      return a.ordre - b.ordre
    })
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }))

  function handlePageDragEnd(e: DragEndEvent) {
    const { active, over } = e
    if (!over || active.id === over.id) return
    const oldIdx = rootPages.findIndex(p => `page-${p.id}` === active.id)
    const newIdx = rootPages.findIndex(p => `page-${p.id}` === over.id)
    if (oldIdx < 0 || newIdx < 0) return
    const reordered = arrayMove(rootPages, oldIdx, newIdx)
    qc.setQueryData<Page[]>(['admin-pages'], old => {
      if (!old) return old
      const others = old.filter(p => p.parent_id !== null)
      const updated = reordered.map((p, i) => ({ ...p, ordre: i }))
      return [...updated, ...others]
    })
    const items = reordered.map((p, i) => ({ id: p.id, ordre: i, parent_id: p.parent_id }))
    axios.put('/api/admin/site-public/pages/reorder', items)
      .then(() => { qc.invalidateQueries({ queryKey: ['admin-pages'] }); qc.invalidateQueries({ queryKey: ['public-nav'] }) })
  }

  return (
    <div className="p-8 max-w-3xl space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
            <FileText size={20} className="text-primary" /> Pages
          </h1>
          <p className="text-sm text-gray-400 mt-1">
            Glissez les pages et les blocs pour les réordonner. Cliquez pour éditer le contenu, ou utilisez le bouton « Mode édition » directement sur une page publique.
          </p>
        </div>
        <button onClick={() => setShowNewPage(p => !p)}
          className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90">
          <Plus size={14} /> Nouvelle page
        </button>
      </div>

      <CmsSearchBar />

      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-3">Plan du site</h2>
        <div className="space-y-0.5">
          {rootPages.map(page => (
            <PageMapEntry key={page.id} page={page} allPages={pages} depth={0} />
          ))}
        </div>
        <p className="text-xs text-gray-300 mt-3 flex items-center gap-3">
          <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-green-400" /> visible</span>
          <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-gray-300" /> masqué du menu</span>
          <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-red-300" /> hors ligne</span>
        </p>
      </div>

      {showNewPage && (
        <div className="border border-dashed border-gray-300 rounded-2xl p-5 bg-white space-y-3">
          <p className="text-sm font-medium text-gray-700">Nouvelle page</p>
          <input value={newTitle} onChange={e => setNewTitle(e.target.value)}
            placeholder="Titre de la page (ex : Nos services)" className={inputCls} autoFocus />
          <div className="flex gap-3 items-center">
            <select value={newParent} onChange={e => setNewParent(e.target.value ? Number(e.target.value) : '')}
              className={inputCls + ' flex-1'}>
              <option value="">Page principale (niveau supérieur)</option>
              {parentCandidates.map(p => {
                const indent = '  '.repeat(Math.max(0, depthOf(p) - 1))
                return <option key={p.id} value={p.id}>{indent}Sous-page de : {p.titre}</option>
              })}
            </select>
          </div>
          {newTitle && (
            <p className="text-xs text-gray-400">
              Adresse : <span className="font-mono text-gray-600">/{newTitle.toLowerCase().replace(/[^a-z0-9]+/gi, '-').replace(/^-|-$/g, '')}</span>
            </p>
          )}
          <div className="flex gap-2">
            <button
              onClick={() => {
                if (!newTitle.trim()) return
                createPageMut.mutate({ titre: newTitle.trim(), ...(newParent ? { parent_id: newParent as number } : {}) })
                setNewTitle(''); setNewParent(''); setShowNewPage(false)
              }}
              disabled={!newTitle.trim()}
              className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
              Créer la page
            </button>
            <button onClick={() => { setShowNewPage(false); setNewTitle(''); setNewParent('') }}
              className="px-3 py-2 text-gray-400 hover:text-gray-600 text-sm">
              Annuler
            </button>
          </div>
        </div>
      )}

      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handlePageDragEnd}>
        <SortableContext items={rootPages.map(p => `page-${p.id}`)} strategy={verticalListSortingStrategy}>
          <div className="space-y-4">
            {rootPages.map(page => (
              <SortablePageSection key={page.id} page={page}
                blocs={blocs.filter(b => b.slug === page.slug).sort((a, b) => a.ordre - b.ordre)}
                allPages={pages}
                paniers={paniers}
                onSaveBloc={b => saveBlocMut.mutate(b)}
                onDeleteBloc={id => delBlocMut.mutate(id)}
                onAddBloc={addBloc}
                onImageUploaded={handleImageUploaded}
                onUpdatePage={updatePageMut.mutate}
                onDeletePage={deletePageMut.mutate}
                onReorderBlocs={reorderBlocsForSlug}
              />
            ))}
          </div>
        </SortableContext>
      </DndContext>
    </div>
  )
}
