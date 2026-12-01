import { useRef, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { Library, Upload, Trash2, AlertTriangle, Loader2 } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

interface Job {
  id: number; statut: string; source: string | null; total: number; traites: number
  crees: number; erreur: string | null; created_at: string | null; finished_at: string | null
}
interface Status { nb_en_base: number; dernier_job: Job | null }

export default function AdminRameau() {
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [uploading, setUploading] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const { data } = useQuery<Status>({
    queryKey: ['rameau-status'],
    queryFn: () => api.get('/autorites/rameau/status').then(r => r.data),
    refetchInterval: (q) => (q.state.data?.dernier_job?.statut === 'en_cours' ? 3000 : false),
  })
  const inval = () => qc.invalidateQueries({ queryKey: ['rameau-status'] })

  async function lancerImport(file: File) {
    setErr(null); setUploading(true)
    try {
      const fd = new FormData()
      fd.append('fichier', file)
      await api.post('/autorites/rameau/import', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
      inval()
    } catch (e: any) {
      setErr(e?.response?.data?.detail || "Import impossible")
    } finally { setUploading(false); if (fileRef.current) fileRef.current.value = '' }
  }

  const purge = useMutation({
    mutationFn: () => api.post('/autorites/rameau/purge'),
    onSuccess: (r) => { inval(); notifier(`${r.data.supprimes} autorités Rameau supprimées.`, 'succes') },
  })

  const job = data?.dernier_job
  const enCours = job?.statut === 'en_cours'

  return (
    <div className="max-w-3xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <Library size={20} className="text-primary" /> Référentiel Rameau (import en masse)
      </h1>
      <p className="text-sm text-gray-500 mb-5">
        Charge l'intégralité du référentiel matières Rameau dans les autorités. Fonction
        avancée, <strong>optionnelle</strong> : à n'activer que si la bibliothèque souhaite disposer
        de tout Rameau en local (autocomplétion, alignement). Au quotidien, l'import à la demande
        (recherche BnF au catalogage) suffit.
      </p>

      <div className="mb-5 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800 flex gap-2">
        <AlertTriangle size={18} className="shrink-0 mt-0.5" />
        <div>
          Le référentiel complet représente <strong>plusieurs centaines de milliers de concepts</strong> :
          le chargement est long et alourdit la base. Fournir le <strong>dump officiel des concepts Rameau</strong>
          de data.bnf.fr : le dataset <strong>« rameau »</strong> en <strong>RDF N-Triples</strong>
          (fichier <code className="bg-amber-100 px-1 rounded">databnf_rameau_nt.tar.gz</code>), <strong>pas « docrameau »</strong> (qui ne contient
          que les liens documents↔sujets, sans libellés). Désactivé par défaut, jamais exécuté automatiquement.
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 mb-6">
        <div className="bg-white border border-gray-100 rounded-xl p-3">
          <div className="text-2xl font-bold text-gray-900">{data?.nb_en_base ?? ''}</div>
          <div className="text-xs text-gray-500">Concepts Rameau en base</div>
        </div>
        <div className="bg-white border border-gray-100 rounded-xl p-3">
          <div className="text-sm font-medium text-gray-700">
            {!job ? 'Jamais importé'
              : job.statut === 'en_cours' ? <span className="text-amber-600 flex items-center gap-1"><Loader2 size={14} className="animate-spin" /> En cours… {job.traites} traités</span>
              : job.statut === 'termine' ? `Dernier import : ${job.crees} concepts`
              : <span className="text-red-600">Erreur : {job.erreur}</span>}
          </div>
          {job?.finished_at && <div className="text-xs text-gray-400">{new Date(job.finished_at).toLocaleString('fr-FR')}</div>}
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <input ref={fileRef} type="file" accept=".iso2709,.iso,.mrc,.unm,.xml" className="hidden"
          onChange={e => { const f = e.target.files?.[0]; if (f) lancerImport(f) }} />
        <button onClick={() => fileRef.current?.click()} disabled={uploading || enCours}
          className="inline-flex items-center gap-2 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:opacity-50">
          <Upload size={15} /> {uploading ? 'Envoi…' : enCours ? 'Import en cours…' : 'Charger un fichier RAMEAU (ISO 2709)'}
        </button>
        <button onClick={async () => { if (await demander('Supprimer toutes les autorités Rameau importées ?')) purge.mutate() }}
          disabled={purge.isPending || enCours || !data?.nb_en_base}
          className="inline-flex items-center gap-2 px-4 py-2 border border-gray-200 text-gray-600 text-sm font-medium rounded-lg hover:bg-red-50 hover:text-red-600 disabled:opacity-50">
          <Trash2 size={15} /> Purger
        </button>
      </div>
      {err && <p className="text-sm text-red-600 mt-3">{err}</p>}
    </div>
  )
}
