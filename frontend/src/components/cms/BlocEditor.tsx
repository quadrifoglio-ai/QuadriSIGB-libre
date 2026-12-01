import { useState, useRef, useId } from 'react'
import axios from 'axios'
import { Save, Trash2, ImagePlus, X } from 'lucide-react'
import RichTextEditor from '../RichTextEditor'

export interface Bloc {
  id: number
  slug: string
  type: 'texte' | 'carousel' | 'widget'
  titre: string | null
  contenu: string | null
  image_url: string | null
  panier_id: number | null
  site_id: number | null
  actif: boolean
  ordre: number
  date_debut?: string | null  // YYYY-MM-DD (NULL = pas de borne)
  date_fin?: string | null    // YYYY-MM-DD (NULL = pas de borne)
  draft_id?: number | null    // id du brouillon en cours dans blocs_contenu_history (NULL = aucun)
  column_span?: number        // 1-12, grille à 12 colonnes (12 = pleine largeur)
  row_break?: boolean         // force le passage à la ligne avant ce bloc
  heure_debut?: string | null // HH:MM
  heure_fin?: string | null   // HH:MM
  masque_mobile?: boolean | number
  masque_tablette?: boolean | number
  masque_ordinateur?: boolean | number
}

export interface PanierPublic { id: number; titre_public: string|null; nb_items: number }

export function BlocEditor({ bloc, onSave, onSaveDraft, onDelete, onImageUploaded, paniers, dragHandle, compact, hasUnpublishedDraft }: {
  bloc: Partial<Bloc>
  onSave: (b: Partial<Bloc>) => void
  onSaveDraft?: (b: Partial<Bloc>) => void
  onDelete?: () => void
  onImageUploaded?: (id: number, url: string) => void
  paniers: PanierPublic[]
  dragHandle?: React.ReactNode
  compact?: boolean
  hasUnpublishedDraft?: boolean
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
  const isWidget = local.type === 'widget'

  return (
    <div className={`bg-white rounded-xl border border-gray-200 overflow-hidden ${compact ? '' : ''}`}>
      {hasUnpublishedDraft && (
        <div className="px-3 py-2 bg-amber-50 border-b border-amber-200 text-xs text-amber-800 flex items-center gap-2">
          <span className="font-semibold">Brouillon en cours.</span>
          <span>Vous éditez la dernière version <strong>publiée</strong>. Les valeurs ci-dessous écraseront le brouillon non publié à la prochaine publication.</span>
        </div>
      )}
      <div className="px-3 py-2 border-b border-gray-100 flex items-center gap-2">
        {dragHandle}
        <input value={local.titre ?? ''} onChange={e => setLocal(p => ({ ...p, titre: e.target.value }))}
          placeholder={isCarousel ? "Titre du carrousel (optionnel)" : "Titre du bloc (optionnel)"}
          className="flex-1 text-sm font-medium border-0 focus:outline-none focus:ring-0 placeholder-gray-300 bg-transparent" />
        <div className="flex items-center gap-1 shrink-0">
          <select value={local.type ?? 'texte'} onChange={e => setLocal(p => ({ ...p, type: e.target.value as 'texte'|'carousel'|'widget' }))}
            className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-primary/30 text-gray-500">
            <option value="texte">Texte</option>
            <option value="carousel">Carrousel</option>
            <option value="widget">Widget (vidéo / carte…)</option>
          </select>
          <label className="flex items-center gap-1.5 text-xs text-gray-400 cursor-pointer px-2.5 py-1.5 rounded-lg hover:bg-gray-100">
            <input type="checkbox" checked={local.actif ?? true} onChange={e => setLocal(p => ({ ...p, actif: e.target.checked }))} />
            Actif
          </label>
          {dirty && onSaveDraft && (
            <button onClick={() => onSaveDraft(local)}
              className="flex items-center gap-1.5 px-2.5 py-1.5 border border-gray-200 text-gray-700 bg-white rounded-lg text-xs font-medium hover:bg-gray-50"
              title="Enregistre une version intermédiaire visible uniquement par les administrateurs">
              <Save size={12} /> Brouillon
            </button>
          )}
          {dirty && (
            <button onClick={() => onSave(local)}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-primary text-white rounded-lg text-xs font-medium hover:bg-primary/90"
              title="Publie immédiatement la version éditée sur le site public">
              <Save size={12} /> {onSaveDraft ? 'Publier' : 'Enregistrer'}
            </button>
          )}
          {onDelete && (
            <button onClick={onDelete} className="p-1.5 text-gray-300 hover:text-red-500 hover:bg-red-50 rounded-lg">
              <Trash2 size={13} />
            </button>
          )}
        </div>
      </div>

      {/* Programmation temporelle : visible quel que soit le type */}
      <div className="px-4 pt-3 pb-1 flex flex-wrap items-center gap-3 border-b border-gray-100">
        <span className="text-xs text-gray-500">Affichage :</span>
        <label className="flex items-center gap-1.5 text-xs text-gray-500">
          du
          <input type="date" value={local.date_debut ?? ''}
            onChange={e => setLocal(p => ({ ...p, date_debut: e.target.value || null }))}
            className="border border-gray-200 rounded-md px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-primary/30" />
          <input type="time" aria-label="Heure de début d'affichage" value={local.heure_debut ?? ''} disabled={!local.date_debut}
            onChange={e => setLocal(p => ({ ...p, heure_debut: e.target.value || null }))}
            className="border border-gray-200 rounded-md px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-primary/30 disabled:opacity-40" />
        </label>
        <label className="flex items-center gap-1.5 text-xs text-gray-500">
          au
          <input type="date" value={local.date_fin ?? ''}
            onChange={e => setLocal(p => ({ ...p, date_fin: e.target.value || null }))}
            className="border border-gray-200 rounded-md px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-primary/30" />
          <input type="time" aria-label="Heure de fin d'affichage" value={local.heure_fin ?? ''} disabled={!local.date_fin}
            onChange={e => setLocal(p => ({ ...p, heure_fin: e.target.value || null }))}
            className="border border-gray-200 rounded-md px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-primary/30 disabled:opacity-40" />
        </label>
        {(local.date_debut || local.date_fin) && (
          <button onClick={() => setLocal(p => ({ ...p, date_debut: null, date_fin: null, heure_debut: null, heure_fin: null }))}
            className="text-xs text-gray-400 hover:text-red-500 underline">
            retirer la programmation
          </button>
        )}
        <span className="text-xs text-gray-300 italic">Laisser vide = visible en permanence</span>
      </div>

      {/* Terminal : alléger l'interface sur petits écrans */}
      <div className="px-4 pt-3 pb-1 flex flex-wrap items-center gap-3 border-b border-gray-100">
        <span className="text-xs text-gray-500">Masquer sur :</span>
        {([['masque_mobile', 'téléphone'], ['masque_tablette', 'tablette'], ['masque_ordinateur', 'ordinateur']] as const).map(([cle, libelle]) => (
          <label key={cle} className="flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer">
            <input type="checkbox" checked={!!local[cle]} onChange={e => setLocal(p => ({ ...p, [cle]: e.target.checked }))} />
            {libelle}
          </label>
        ))}
      </div>

      {/* Largeur dans la grille + saut de ligne */}
      <div className="px-4 pt-3 pb-1 flex flex-wrap items-center gap-2 border-b border-gray-100">
        <span className="text-xs text-gray-500 mr-1">Largeur :</span>
        {[
          { value: 3,  label: '1/4' },
          { value: 4,  label: '1/3' },
          { value: 6,  label: '1/2' },
          { value: 8,  label: '2/3' },
          { value: 9,  label: '3/4' },
          { value: 12, label: 'Plein' },
        ].map(opt => {
          const active = (local.column_span ?? 12) === opt.value
          return (
            <button key={opt.value}
              onClick={() => setLocal(p => ({ ...p, column_span: opt.value }))}
              className={`px-2 py-1 text-xs rounded border ${active ? 'bg-primary text-white border-primary' : 'border-gray-200 text-gray-600 hover:bg-gray-50'}`}>
              {opt.label}
            </button>
          )
        })}
        <label className="flex items-center gap-1.5 text-xs text-gray-500 ml-2 cursor-pointer">
          <input type="checkbox"
            checked={!!local.row_break}
            onChange={e => setLocal(p => ({ ...p, row_break: e.target.checked }))} />
          Forcer un retour à la ligne avant ce bloc
        </label>
      </div>

      {isWidget ? (
        <div className="px-4 py-4 space-y-2">
          <label htmlFor={`${uid}-1`} className="text-xs text-gray-500">URL à intégrer (vidéo, carte, audio…)</label>
          <input id={`${uid}-1`} value={local.contenu ?? ''} onChange={e => setLocal(p => ({ ...p, contenu: e.target.value }))}
            placeholder="https://www.youtube.com/watch?v=…  ·  https://umap.openstreetmap.fr/…"
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
          <p className="text-xs text-gray-400">Seuls les domaines de confiance (liste blanche) sont acceptés. Les liens YouTube / Vimeo / Dailymotion sont convertis automatiquement en lecteur intégré.</p>
        </div>
      ) : isCarousel ? (
        <div className="px-4 py-4 space-y-2">
          {paniers.length === 0 ? (
            <p className="text-xs text-amber-600 bg-amber-50 rounded-lg px-3 py-2">
              Aucun panier "site public" disponible. Allez dans Paniers, créez un panier de notices et activez l'option "Afficher sur le site".
            </p>
          ) : (
            <div className="space-y-1">
              <label htmlFor={`${uid}-2`} className="text-xs text-gray-500">Panier à afficher</label>
              <select id={`${uid}-2`} value={local.panier_id ?? ''} onChange={e => setLocal(p => ({ ...p, panier_id: e.target.value ? Number(e.target.value) : null }))}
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
