import { useState, useRef, useId } from 'react'
import axios from 'axios'
import { ArrowRight, RefreshCw, Download, AlertCircle, FileCheck2 } from 'lucide-react'
import { clsx } from 'clsx'
import { nombreFr } from '../lib/format'

const INPUT_FORMATS = [
  { value: 'unimarc',    label: 'UNIMARC ISO 2709',  ext: '.mrc/.iso' },
  { value: 'intermarc',  label: 'Intermarc',          ext: '.mrc/.iso' },
  { value: 'marc21',     label: 'MARC 21 ISO 2709',   ext: '.mrc/.iso' },
  { value: 'marcxml',    label: 'MarcXML',             ext: '.xml' },
  { value: 'dublincore', label: 'Dublin Core XML',    ext: '.xml' },
]

const OUTPUT_FORMATS = [
  { value: 'unimarc',     label: 'UNIMARC ISO 2709',   ext: '.mrc' },
  { value: 'marc21',      label: 'MARC 21 ISO 2709',   ext: '.mrc' },
  { value: 'marcxml_uni', label: 'MarcXML (UNIMARC)',  ext: '.xml' },
  { value: 'marcxml_m21', label: 'MarcXML (MARC21)',   ext: '.xml' },
  { value: 'dublincore',  label: 'Dublin Core XML',    ext: '.xml' },
]

type State = 'idle' | 'loading' | 'done' | 'error'

export default function Convertisseur() {
  const uid = useId()
  const fileRef = useRef<HTMLInputElement>(null)
  const [inputFmt, setInputFmt] = useState('unimarc')
  const [outputFmt, setOutputFmt] = useState('marc21')
  const [file, setFile] = useState<File | null>(null)
  const [state, setState] = useState<State>('idle')
  const [recordsCount, setRecordsCount] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null)
  const [downloadName, setDownloadName] = useState('')

  const handleFile = (f: File) => {
    setFile(f)
    setState('idle')
    setError('')
    setDownloadUrl(null)
  }

  const convert = async () => {
    if (!file) return
    setState('loading')
    setError('')
    setDownloadUrl(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      fd.append('input_format', inputFmt)
      fd.append('output_format', outputFmt)
      const r = await axios.post('/api/convert', fd, { responseType: 'blob' })
      const count = parseInt(r.headers['x-records-count'] ?? '0')
      setRecordsCount(count)
      const cd = r.headers['content-disposition'] ?? ''
      const match = cd.match(/filename="?([^"]+)"?/)
      const fname = match ? match[1] : `export_converti.mrc`
      const url = URL.createObjectURL(new Blob([r.data], { type: r.headers['content-type'] }))
      setDownloadUrl(url)
      setDownloadName(fname)
      setState('done')
    } catch (e: unknown) {
      let msg = 'Erreur de conversion'
      if (axios.isAxiosError(e) && e.response?.data) {
        try {
          const text = await (e.response.data as Blob).text()
          const json = JSON.parse(text)
          msg = json.detail ?? msg
        } catch { /* ignore */ }
      }
      setError(msg)
      setState('error')
    }
  }

  const reset = () => {
    setFile(null)
    setState('idle')
    setError('')
    setDownloadUrl(null)
    setRecordsCount(null)
    if (fileRef.current) fileRef.current.value = ''
  }

  return (
    <div className="p-8 max-w-3xl">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Convertisseur de formats</h1>
        <p className="text-sm text-gray-500 mt-1">Convertissez entre UNIMARC, MARC21, MarcXML et Dublin Core</p>
      </div>

      {/* Sélection des formats */}
      <div className="bg-white rounded-xl shadow-card p-6 mb-5">
        <div className="flex items-center gap-4">
          <div className="flex-1">
            <label htmlFor={`${uid}-1`} className="text-xs font-semibold text-gray-500 uppercase tracking-wide block mb-2">Format source</label>
            <select
              id={`${uid}-1`}
              value={inputFmt}
              onChange={e => setInputFmt(e.target.value)}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
            >
              {INPUT_FORMATS.map(f => (
                <option key={f.value} value={f.value}>{f.label} ({f.ext})</option>
              ))}
            </select>
          </div>
          <div className="pt-5">
            <ArrowRight size={20} className="text-gray-300" />
          </div>
          <div className="flex-1">
            <label htmlFor={`${uid}-2`} className="text-xs font-semibold text-gray-500 uppercase tracking-wide block mb-2">Format cible</label>
            <select
              id={`${uid}-2`}
              value={outputFmt}
              onChange={e => setOutputFmt(e.target.value)}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
            >
              {OUTPUT_FORMATS.map(f => (
                <option key={f.value} value={f.value}>{f.label} ({f.ext})</option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Zone de dépôt */}
      <div
        className={clsx(
          'border-2 border-dashed rounded-xl p-10 text-center cursor-pointer transition-colors mb-5',
          file ? 'border-primary/40 bg-primary/5' : 'border-gray-200 hover:border-gray-300'
        )}
        onClick={() => fileRef.current?.click()}
        onDragOver={e => e.preventDefault()}
        onDrop={e => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) handleFile(f) }}
      >
        {file ? (
          <div className="flex items-center justify-center gap-3">
            <FileCheck2 size={24} className="text-primary" />
            <div className="text-left">
              <p className="text-sm font-medium text-gray-900">{file.name}</p>
              <p className="text-xs text-gray-400">{nombreFr(file.size / 1024, 1)} Ko</p>
            </div>
          </div>
        ) : (
          <>
            <RefreshCw size={32} className="mx-auto mb-3 text-gray-300" />
            <p className="text-sm font-medium text-gray-600">Déposez votre fichier ici</p>
            <p className="text-xs text-gray-400 mt-1">ou cliquez pour parcourir</p>
          </>
        )}
      </div>
      <input ref={fileRef} type="file" className="hidden"
        onChange={e => { const f = e.target.files?.[0]; if (f) handleFile(f) }} />

      {/* Actions */}
      <div className="flex items-center gap-3">
        <button
          onClick={convert}
          disabled={!file || state === 'loading'}
          className={clsx(
            'flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-medium transition-colors',
            file && state !== 'loading'
              ? 'bg-primary text-white shadow-btn hover:bg-primary-700'
              : 'bg-gray-100 text-gray-400 cursor-not-allowed'
          )}
        >
          {state === 'loading' ? (
            <><RefreshCw size={14} className="animate-spin" /> Conversion…</>
          ) : (
            <><ArrowRight size={14} /> Convertir</>
          )}
        </button>

        {state === 'done' && downloadUrl && (
          <a
            href={downloadUrl}
            download={downloadName}
            className="flex items-center gap-2 bg-green-600 text-white px-5 py-2.5 rounded-lg text-sm font-medium shadow-btn hover:bg-green-700"
          >
            <Download size={14} />
            Télécharger
            {recordsCount !== null && <span className="ml-1 text-green-200">({recordsCount} notices)</span>}
          </a>
        )}

        {file && (
          <button onClick={reset} className="px-4 py-2.5 text-sm text-gray-400 hover:text-gray-600">
            Réinitialiser
          </button>
        )}
      </div>

      {/* Erreur */}
      {state === 'error' && (
        <div className="mt-4 flex items-start gap-2 text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-4 py-3">
          <AlertCircle size={15} className="shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Info sur la conversion */}
      <div className="mt-8 bg-gray-50 rounded-xl p-5 text-xs text-gray-500 space-y-1">
        <p className="font-semibold text-gray-700 mb-2">Correspondances gérées</p>
        <p>UNIMARC ↔ MARC21 : zones 010/020, 200/245, 210/264, 215/300, 700/100, 600/650, 606/650, 856/856…</p>
        <p>MarcXML : encodage XML de UNIMARC ou MARC21 (auto-détection à l'import)</p>
        <p>Dublin Core : titre, auteur, sujet, éditeur, date, ISBN, ISSN, langue, description</p>
        
      </div>
    </div>
  )
}
