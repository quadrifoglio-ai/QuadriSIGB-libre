import { useState, useRef } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { Archive, Upload, Trash2, FileText } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

/**
 * Import EAD : instruments de recherche archivistiques.
 * Importe l'EAD produit par un outil tiers (Tapir, BnF) pour l'indexer et le
 * rendre cherchable/affichable dans le portail patrimonial.
 */
interface Fonds {
  id: number
  eadid: string | null
  titre: string
  repository: string | null
  source: string | null
  nb_composants: number
  created_at: string
}
interface Status { public_actif: boolean; nb_fonds: number }

export default function AdminEad() {
  const qc = useQueryClient()
  const [url, setUrl] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  const { data: status } = useQuery<Status>({
    queryKey: ['ead-status'],
    queryFn: () => api.get('/ead/status').then(r => r.data),
  })
  const { data: fonds = [] } = useQuery<Fonds[]>({
    queryKey: ['ead-fonds'],
    queryFn: () => api.get('/ead/fonds').then(r => r.data),
  })
  const inval = () => {
    qc.invalidateQueries({ queryKey: ['ead-fonds'] })
    qc.invalidateQueries({ queryKey: ['ead-status'] })
  }

  const toggle = useMutation({
    mutationFn: (actif: boolean) => api.post(`/ead/config?actif=${actif}`),
    onSuccess: inval,
  })
  const importFile = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData()
      fd.append('fichier', file)
      return api.post('/ead/import', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
    },
    onSuccess: (r) => { inval(); notifier(`Import réussi : « ${r.data.titre} » (${r.data.nb_composants} composants).`, 'succes') },
    onError: (e: any) => notifier(e?.response?.data?.detail || 'Import impossible', 'erreur'),
  })
  const importUrl = useMutation({
    mutationFn: () => api.post(`/ead/import?url=${encodeURIComponent(url)}`),
    onSuccess: (r) => { inval(); setUrl(''); notifier(`Import réussi : « ${r.data.titre} » (${r.data.nb_composants} composants).`, 'succes') },
    onError: (e: any) => notifier(e?.response?.data?.detail || 'Import impossible', 'erreur'),
  })
  const del = useMutation({
    mutationFn: (id: number) => api.delete(`/ead/fonds/${id}`),
    onSuccess: inval,
  })

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <Archive size={20} className="text-primary" /> Fonds patrimoniaux : Import EAD
      </h1>
      <p className="text-sm text-gray-500 mb-5">
        Importez les instruments de recherche EAD produits par un outil tiers (Tapir, BnF) pour les
        indexer et les rendre cherchables/affichables dans le portail. Formats EAD3 et EAD 2002 pris en charge.
      </p>

      <div className="flex items-center justify-between gap-3 border border-gray-200 rounded-xl px-4 py-3 bg-white mb-6">
        <div>
          <div className="text-sm font-medium text-gray-800">Module patrimonial public</div>
          <div className="text-xs text-gray-500">
            {status?.public_actif ? `Visible sur le portail : ${status.nb_fonds} fonds` : 'Masqué du portail'}
          </div>
        </div>
        <button onClick={() => toggle.mutate(!status?.public_actif)}
          className={`px-4 py-2 rounded-lg text-sm font-medium ${status?.public_actif ? 'bg-red-50 text-red-700 hover:bg-red-100' : 'bg-primary text-white hover:bg-primary/90'}`}>
          {status?.public_actif ? 'Désactiver' : 'Activer'}
        </button>
      </div>

      <div className="border border-gray-200 rounded-xl p-4 bg-white mb-6 space-y-4">
        <div>
          <div className="text-sm font-semibold text-gray-700 mb-2">Importer un fichier EAD</div>
          <input ref={fileRef} type="file" accept=".xml,application/xml,text/xml"
            onChange={e => { const f = e.target.files?.[0]; if (f) importFile.mutate(f); if (fileRef.current) fileRef.current.value = '' }}
            className="hidden" />
          <button onClick={() => fileRef.current?.click()} disabled={importFile.isPending}
            className="inline-flex items-center gap-1.5 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:opacity-50">
            <Upload size={14} /> {importFile.isPending ? 'Import…' : 'Choisir un fichier .xml'}
          </button>
        </div>
        <div className="border-t border-gray-100 pt-4">
          <div className="text-sm font-semibold text-gray-700 mb-2">…ou depuis une URL</div>
          <div className="flex gap-2">
            <input value={url} onChange={e => setUrl(e.target.value)}
              placeholder="https://…/instrument.xml"
              className="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:ring-2 focus:ring-primary/30 focus:border-primary outline-none" />
            <button onClick={() => importUrl.mutate()} disabled={!url || importUrl.isPending}
              className="inline-flex items-center gap-1.5 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:opacity-50">
              <Upload size={14} /> Importer
            </button>
          </div>
        </div>
      </div>

      {fonds.length === 0 ? (
        <p className="text-sm text-gray-400">Aucun instrument de recherche importé.</p>
      ) : (
        <div className="space-y-2">
          {fonds.map(f => (
            <div key={f.id} className="flex items-center justify-between gap-3 border border-gray-200 rounded-xl px-4 py-2.5 bg-white">
              <div className="min-w-0">
                <div className="text-sm font-medium text-gray-800 truncate flex items-center gap-1.5">
                  <FileText size={14} className="text-gray-400 shrink-0" /> {f.titre}
                </div>
                <div className="text-xs text-gray-400 truncate">
                  {f.eadid && <>EAD ID {f.eadid} · </>}{f.nb_composants} composants{f.repository && <> · {f.repository}</>}
                </div>
              </div>
              <button onClick={async () => { if (await demander(`Supprimer « ${f.titre} » et ses composants ?`)) del.mutate(f.id) }}
                className="text-gray-300 hover:text-red-500 shrink-0"><Trash2 size={15} /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
