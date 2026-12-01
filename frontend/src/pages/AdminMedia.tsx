import { useState, useRef } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useDebounce } from '../hooks/useDebounce'
import { Image as ImageIcon, Search, Upload, Trash2, Copy, Check } from 'lucide-react'
import { nombreFr } from '../lib/format'
import { demander } from '../lib/dialogue'

interface Media {
  id: number
  filename: string
  url: string
  content_type: string
  size_bytes: number | null
  alt: string | null
  uploaded_at: string
  uploaded_by_login: string | null
}

function formatSize(bytes: number | null): string {
  if (bytes == null) return ''
  if (bytes < 1024) return `${bytes} o`
  if (bytes < 1024 * 1024) return `${nombreFr(bytes / 1024, 1)} ko`
  return `${nombreFr(bytes / (1024 * 1024), 1)} Mo`
}

export default function AdminMedia() {
  const qc = useQueryClient()
  const [q, setQ] = useState('')
  const debouncedQ = useDebounce(q, 250)
  const fileRef = useRef<HTMLInputElement>(null)
  const [uploading, setUploading] = useState(false)
  const [copiedId, setCopiedId] = useState<number | null>(null)

  const { data } = useQuery<{ items: Media[]; total: number }>({
    queryKey: ['media-library', debouncedQ],
    queryFn: () => axios.get('/api/admin/site-public/media', { params: { q: debouncedQ || undefined } }).then(r => r.data),
  })

  const updateAlt = useMutation({
    mutationFn: ({ id, alt }: { id: number; alt: string }) => axios.put(`/api/admin/site-public/media/${id}`, { alt }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['media-library'] }),
  })

  const delMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/site-public/media/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['media-library'] }),
  })

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files || [])
    if (files.length === 0) return
    setUploading(true)
    try {
      for (const f of files) {
        const fd = new FormData()
        fd.append('file', f)
        await axios.post('/api/admin/site-public/upload-image', fd)
      }
      qc.invalidateQueries({ queryKey: ['media-library'] })
    } finally {
      setUploading(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  function copyUrl(m: Media) {
    navigator.clipboard.writeText(m.url).then(() => {
      setCopiedId(m.id)
      setTimeout(() => setCopiedId(c => c === m.id ? null : c), 1500)
    })
  }

  return (
    <div className="p-8 max-w-6xl space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
            <ImageIcon size={20} className="text-primary" /> Banque d'images
          </h1>
          <p className="text-sm text-gray-400 mt-1">Banque centrale des images uploadées sur le site public. Cliquez sur l'icône <Copy size={11} className="inline" /> pour copier l'URL d'une image et la coller dans un bloc CMS.</p>
        </div>
        <button onClick={() => fileRef.current?.click()} disabled={uploading}
          className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
          <Upload size={14} /> {uploading ? 'Envoi…' : 'Uploader des images'}
        </button>
        <input ref={fileRef} type="file" accept="image/*" multiple className="hidden" onChange={handleUpload} />
      </div>

      <div className="bg-white rounded-2xl border border-gray-200 p-4">
        <div className="relative">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={q} onChange={e => setQ(e.target.value)}
            placeholder="Rechercher par nom de fichier ou texte alternatif…"
            className="w-full pl-9 pr-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
        </div>
        <p className="text-xs text-gray-400 mt-2">{data?.total ?? 0} fichier(s) au total.</p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
        {(data?.items ?? []).map(m => (
          <div key={m.id} className="bg-white rounded-xl border border-gray-200 overflow-hidden">
            <a href={m.url} target="_blank" rel="noopener noreferrer" className="block aspect-square bg-gray-50">
              <img src={m.url} alt={m.alt ?? ''} loading="lazy"
                className="w-full h-full object-cover" />
            </a>
            <div className="p-3 space-y-2">
              <p className="text-xs text-gray-700 font-medium truncate" title={m.filename}>{m.filename}</p>
              <input defaultValue={m.alt ?? ''}
                onBlur={e => { const v = e.target.value.trim(); if (v !== (m.alt ?? '')) updateAlt.mutate({ id: m.id, alt: v }) }}
                placeholder="Texte alternatif (accessibilité)"
                className="w-full border border-gray-200 rounded px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-primary/30" />
              <div className="flex items-center justify-between text-xs text-gray-400">
                <span>{formatSize(m.size_bytes)}</span>
                <span>{new Date(m.uploaded_at.replace(' ', 'T')).toLocaleDateString('fr-FR')}</span>
              </div>
              <div className="flex gap-1">
                <button onClick={() => copyUrl(m)}
                  className="flex-1 flex items-center justify-center gap-1 px-2 py-1 border border-gray-200 rounded text-xs text-gray-600 hover:bg-gray-50">
                  {copiedId === m.id ? <><Check size={11} className="text-green-600" /> Copiée</> : <><Copy size={11} /> Copier l'URL</>}
                </button>
                <button onClick={async () => { if (await demander(`Supprimer ${m.filename} ?`)) delMut.mutate(m.id) }}
                  className="px-2 py-1 border border-gray-200 rounded text-gray-400 hover:text-red-500 hover:border-red-200">
                  <Trash2 size={11} />
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>

      {data && data.items.length === 0 && (
        <div className="rounded-2xl border-2 border-dashed border-gray-200 px-6 py-10 text-center text-sm text-gray-400">
          {q ? `Aucun média ne correspond à « ${q} ».` : 'Aucun média uploadé pour le moment.'}
        </div>
      )}
    </div>
  )
}
