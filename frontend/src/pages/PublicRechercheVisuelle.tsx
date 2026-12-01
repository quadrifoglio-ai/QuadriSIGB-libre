/**
 * Page publique « Recherche visuelle » : image inversée + recherche par
 * description textuelle. Consomme les endpoints CLIP du backend :
 *
 *   POST /api/public/clip/search/by-image  (multipart, fichier image)
 *   GET  /api/public/clip/search/by-text?q=…
 *
 * Tant que ces endpoints ne sont pas exposés (déploiement antérieur au
 * module CLIP), la page reste fonctionnelle et affiche un message
 * d'indisponibilité (HTTP 503/404).
 */
import { useCallback, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Image as ImageIcon, Search, Upload, X, Sparkles } from 'lucide-react'

interface VisualHit {
  image_id: number
  notice_id: number
  titre: string | null
  legende: string | null
  score: number
  thumbnail: string
  url: string
}

interface VisualResponse {
  count: number
  results: VisualHit[]
}

type Mode = 'image' | 'text'

export default function PublicRechercheVisuelle() {
  const [mode, setMode] = useState<Mode>('image')
  const [textQuery, setTextQuery] = useState('')
  const [activeQuery, setActiveQuery] = useState('')
  const [imageFile, setImageFile] = useState<File | null>(null)
  const [imagePreview, setImagePreview] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // ── Recherche par image (mutation : un POST par soumission) ─────────────────
  const imageSearch = useMutation<VisualResponse, Error, File>({
    mutationFn: async (file: File) => {
      const fd = new FormData()
      fd.append('file', file)
      const r = await axios.post('/api/public/clip/search/by-image', fd, {
        params: { k: 30 },
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      return r.data
    },
  })

  // ── Recherche par texte (cache useQuery sur activeQuery) ────────────────────
  const textSearch = useQuery<VisualResponse>({
    queryKey: ['clip-by-text', activeQuery],
    enabled: mode === 'text' && activeQuery.length >= 2,
    queryFn: () =>
      axios
        .get('/api/public/clip/search/by-text', { params: { q: activeQuery, k: 30 } })
        .then(r => r.data),
  })

  const onPickFile = useCallback((file: File) => {
    setImageFile(file)
    const url = URL.createObjectURL(file)
    setImagePreview(url)
    imageSearch.mutate(file)
  }, [imageSearch])

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const f = e.dataTransfer.files?.[0]
    if (f && f.type.startsWith('image/')) onPickFile(f)
  }, [onPickFile])

  const onClear = () => {
    if (imagePreview) URL.revokeObjectURL(imagePreview)
    setImageFile(null)
    setImagePreview(null)
    imageSearch.reset()
  }

  const isUnavailable = (err: unknown) => {
    const status = (err as { response?: { status?: number } })?.response?.status
    return status === 404 || status === 503
  }

  const results: VisualHit[] =
    mode === 'image' ? (imageSearch.data?.results ?? []) : (textSearch.data?.results ?? [])

  return (
    <div className="max-w-4xl mx-auto px-4 py-10 space-y-8">
      <header className="flex items-start gap-3">
        <Sparkles size={28} className="text-primary mt-1" />
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Recherche visuelle</h1>
          <p className="text-gray-500 text-sm mt-1">
            Retrouvez une image dans le fonds en téléversant une image similaire,
            ou en la décrivant en français.
          </p>
        </div>
      </header>

      {/* Bascule mode */}
      <div className="inline-flex rounded-xl border border-gray-200 bg-white p-1 text-sm">
        <button
          onClick={() => setMode('image')}
          className={`px-4 py-1.5 rounded-lg transition-colors ${
            mode === 'image' ? 'bg-primary text-white' : 'text-gray-500 hover:text-gray-800'
          }`}
        >
          Par image
        </button>
        <button
          onClick={() => setMode('text')}
          className={`px-4 py-1.5 rounded-lg transition-colors ${
            mode === 'text' ? 'bg-primary text-white' : 'text-gray-500 hover:text-gray-800'
          }`}
        >
          Par description
        </button>
      </div>

      {/* Bloc de saisie selon mode */}
      {mode === 'image' ? (
        <div
          onDragOver={e => { e.preventDefault(); setDragging(true) }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={`rounded-2xl border-2 border-dashed transition-colors p-6 text-center ${
            dragging ? 'border-primary bg-primary/5' : 'border-gray-200 bg-white'
          }`}
        >
          {imagePreview ? (
            <div className="flex items-center gap-6 justify-center">
              <img
                src={imagePreview}
                alt="aperçu"
                className="max-h-44 rounded-lg shadow-sm"
              />
              <div className="text-left space-y-2">
                <p className="text-sm text-gray-600">
                  <strong>Image téléversée :</strong> {imageFile?.name}
                </p>
                <button
                  onClick={onClear}
                  className="inline-flex items-center gap-1.5 text-xs text-gray-400 hover:text-gray-700"
                >
                  <X size={13} /> Effacer
                </button>
              </div>
            </div>
          ) : (
            <>
              <Upload size={28} className="text-gray-300 mx-auto mb-3" />
              <p className="text-sm text-gray-600 mb-2">
                Glissez-déposez une image ici, ou cliquez pour en sélectionner une.
              </p>
              <button
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 text-sm text-gray-700"
              >
                <ImageIcon size={14} /> Choisir un fichier
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={e => {
                  const f = e.target.files?.[0]
                  if (f) onPickFile(f)
                }}
              />
            </>
          )}
        </div>
      ) : (
        <form
          onSubmit={e => {
            e.preventDefault()
            setActiveQuery(textQuery.trim())
          }}
          className="relative"
        >
          <Search size={16} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-300" />
          <input
            type="text"
            value={textQuery}
            onChange={e => setTextQuery(e.target.value)}
            placeholder="Ex. « gravure ancienne d'une cour de prison »"
            className="w-full pl-10 pr-4 py-3 rounded-xl border border-gray-200 focus:outline-none focus:ring-2 focus:ring-primary/30 text-sm"
          />
        </form>
      )}

      {/* États transitoires */}
      {(imageSearch.isPending || textSearch.isFetching) && (
        <p className="text-sm text-gray-400 italic">Recherche en cours…</p>
      )}
      {((mode === 'image' && imageSearch.isError) || (mode === 'text' && textSearch.isError)) && (
        <p className="text-sm text-amber-600 bg-amber-50 border border-amber-100 rounded-lg px-4 py-3">
          {isUnavailable(imageSearch.error ?? textSearch.error)
            ? "Le module de recherche visuelle n'est pas encore activé sur cette installation."
            : "La recherche a échoué : réessayez."}
        </p>
      )}

      {/* Résultats en mosaïque */}
      {results.length > 0 && (
        <section>
          <p className="text-xs text-gray-400 uppercase tracking-wide mb-3">
            {results.length} résultat{results.length > 1 ? 's' : ''}
          </p>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {results.map(hit => (
              <a
                key={hit.image_id}
                href={`/catalogue/${hit.notice_id}`}
                className="group block rounded-xl overflow-hidden border border-gray-100 bg-white hover:shadow-md transition-shadow"
              >
                <div className="aspect-square bg-gray-50 overflow-hidden">
                  <img
                    src={hit.thumbnail}
                    alt={hit.legende ?? hit.titre ?? ''}
                    className="w-full h-full object-cover group-hover:scale-105 transition-transform"
                  />
                </div>
                <div className="p-3">
                  <p className="text-sm text-gray-800 line-clamp-2">
                    {hit.titre ?? `Notice #${hit.notice_id}`}
                  </p>
                  <p className="text-[10px] text-gray-400 mt-1">
                    similarité&nbsp;{(hit.score * 100).toFixed(0)}&nbsp;%
                  </p>
                </div>
              </a>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
