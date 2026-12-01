import { useState, useRef, useId } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Upload, CheckCircle2, AlertCircle, FileText, ArrowRight, RotateCcw, Settings2, History } from 'lucide-react'
import { useSite } from '../contexts/SiteContext'
import { messageErreur, telecharger } from '../lib/acquisitions'
import { clsx } from 'clsx'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

const FORMATS = [
  { value: 'unimarc',    label: 'UNIMARC ISO 2709',  ext: '.mrc .iso', desc: 'Format standard français (PMB, Koha-FR…)' },
  { value: 'intermarc',  label: 'Intermarc',          ext: '.mrc .iso', desc: 'Format BnF (identique au parseur UNIMARC)' },
  { value: 'marc21',     label: 'MARC 21 ISO 2709',   ext: '.mrc .iso', desc: 'Format anglo-saxon (WorldCat, OCLC…)' },
  { value: 'marcxml',    label: 'MarcXML',             ext: '.xml',      desc: 'UNIMARC ou MARC21 encodé en XML' },
  { value: 'dublincore', label: 'Dublin Core XML',    ext: '.xml',      desc: 'Format simplifié 15 éléments' },
]

type Step = 'upload' | 'preview' | 'done'

export default function Import() {
  const uid = useId()
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [format, setFormat] = useState('unimarc')
  const [step, setStep] = useState<Step>('upload')
  const [preview, setPreview] = useState<{ session_id: string; total: number; previews: Record<string, unknown>[] } | null>(null)
  const [result, setResult] = useState<{ imported: number; errors: number; refus?: { ligne: number; titre: string; motif: string }[] } | null>(null)
  const [dragOver, setDragOver] = useState(false)
  const [matching, setMatching] = useState('none')
  const [dupInfo, setDupInfo] = useState<{ doublons: number; total: number } | null>(null)
  const { sorted: apercus, sort, toggle } = useSort<Record<string, unknown>>(preview?.previews ?? [])
  const { sitesAgent: sites, siteActif } = useSite()
  const [profilId, setProfilId] = useState('')
  const [siteId, setSiteId] = useState('')
  const [fondsId, setFondsId] = useState('')
  const [depotNom, setDepotNom] = useState('')
  const [dateRetour, setDateRetour] = useState('')
  const [lierAutorites, setLierAutorites] = useState(false)
  const [rapportOuvert, setRapportOuvert] = useState<number | null>(null)
  const [voirHistorique, setVoirHistorique] = useState(false)
  const { data: profils = [] } = useQuery<any[]>({ queryKey: ['import-profils'], queryFn: () => axios.get('/api/import/profils', { params: { actifs: true } }).then(r => r.data) })
  const { data: fonds = [] } = useQuery<any[]>({ queryKey: ['fonds'], queryFn: () => axios.get('/api/fonds').then(r => r.data).catch(() => []) })
  const { data: rapports = [] } = useQuery<any[]>({ queryKey: ['import-rapports'], queryFn: () => axios.get('/api/import/rapports').then(r => r.data), enabled: voirHistorique })
  const { data: rapport } = useQuery<any>({ queryKey: ['import-rapport', rapportOuvert], queryFn: () => axios.get(`/api/import/rapports/${rapportOuvert}`).then(r => r.data), enabled: !!rapportOuvert })
  const profil = profils.find(p => String(p.id) === profilId)

  const [isbnFournisseur, setIsbnFournisseur] = useState('')
  const recupererMut = useMutation({
    mutationFn: () => axios.post(`/api/import/profils/${profilId}/recuperer`, null, { params: { isbn: isbnFournisseur.trim() } }).then(r => r.data),
    onSuccess: (data) => {
      setPreview(data); setStep('preview')
      if (data.profil) {
        setMatching(data.profil.doublon || 'none')
        setSiteId(String(data.profil.site_id ?? siteActif?.id ?? ''))
        setFondsId(String(data.profil.fonds_id ?? ''))
        setLierAutorites(!!data.profil.lier_autorites)
      }
    },
  })

  const uploadMut = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData()
      fd.append('file', file)
      fd.append('format', format)
      if (profilId) fd.append('profil_id', profilId)
      const r = await axios.post('/api/import/upload', fd)
      return r.data
    },
    onSuccess: async (data) => {
      setPreview(data); setStep('preview')
      if (data.profil) {
        setMatching(data.profil.doublon || 'none')
        setSiteId(String(data.profil.site_id ?? siteActif?.id ?? ''))
        setFondsId(String(data.profil.fonds_id ?? ''))
        setLierAutorites(!!data.profil.lier_autorites)
      }
      try {
        const r = await axios.get(`/api/import/preview-match/${data.session_id}`)
        setDupInfo({ doublons: r.data.doublons, total: r.data.total })
      } catch { setDupInfo(null) }
    },
  })

  const confirmMut = useMutation({
    mutationFn: async (session_id: string) => {
      const r = await axios.post(`/api/import/confirm/${session_id}?matching=${matching}`, {
        site_id: siteId ? Number(siteId) : null, fonds_id: fondsId ? Number(fondsId) : null,
        lier_autorites: lierAutorites, depot_nom: depotNom || null, date_retour_prevue: dateRetour || null,
      })
      return r.data
    },
    onSuccess: (data) => {
      setResult(data); setStep('done'); setRapportOuvert(data.rapport_id)
      qc.invalidateQueries({ queryKey: ['notices'] })
    },
  })

  const handleFile = (file: File) => uploadMut.mutate(file)

  const reset = () => { setStep('upload'); setPreview(null); setResult(null); setDupInfo(null); uploadMut.reset(); confirmMut.reset() }

  return (
    <div className="p-8 max-w-3xl">
      <div className="mb-6 flex items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Import de notices</h1>
          <p className="text-sm text-gray-500 mt-1">UNIMARC, Intermarc, MARC21, MarcXML, Dublin Core, fichier tabulé</p>
        </div>
        <div className="flex gap-2 shrink-0">
          <button onClick={() => setVoirHistorique(v => !v)} className="flex items-center gap-1.5 px-3 py-1.5 border border-gray-200 rounded-lg text-xs text-gray-600 hover:bg-gray-50"><History size={13} /> Comptes rendus</button>
          <Link to="/admin/import-profils" className="flex items-center gap-1.5 px-3 py-1.5 border border-gray-200 rounded-lg text-xs text-gray-600 hover:bg-gray-50"><Settings2 size={13} /> Profils</Link>
        </div>
      </div>

      {voirHistorique && (
        <div className="bg-white rounded-xl shadow-card mb-6 divide-y divide-gray-50 text-sm max-h-72 overflow-auto">
          {rapports.map(r => (
            <button key={r.id} onClick={() => setRapportOuvert(r.id)} className="w-full text-left px-4 py-2 hover:bg-gray-50 flex flex-wrap gap-x-3">
              <span className="font-medium text-gray-800">{r.profil_nom || 'Sans profil'}</span>
              <span className="text-gray-500 truncate">{r.fichier}</span>
              <span className="text-xs text-gray-400 ml-auto">{r.created_at} · {r.importees} importée(s), {r.remplacees} remplacée(s), {r.ignorees} ignorée(s), {r.erreurs} erreur(s), {r.exemplaires} exemplaire(s)</span>
            </button>
          ))}
          {rapports.length === 0 && <p className="px-4 py-6 text-center text-gray-400">Aucun compte rendu.</p>}
        </div>
      )}

      {/* Étapes */}
      <div className="flex items-center gap-3 mb-8 text-xs font-medium">
        {(['upload', 'preview', 'done'] as Step[]).map((s, i) => (
          <div key={s} className="flex items-center gap-3">
            <div className={clsx('flex items-center gap-1.5',
              step === s ? 'text-primary' : step === 'done' || (step === 'preview' && i === 0) ? 'text-green-500' : 'text-gray-300')}>
              <span className={clsx('w-5 h-5 rounded-full flex items-center justify-center text-xs font-bold',
                step === s ? 'bg-primary text-white' : 'bg-gray-100 text-gray-400')}>{i+1}</span>
              {['Fichier', 'Aperçu', 'Résultat'][i]}
            </div>
            {i < 2 && <ArrowRight size={12} className="text-gray-200" />}
          </div>
        ))}
      </div>

      {/* Étape 1 : upload */}
      {step === 'upload' && (
        <div className="space-y-5">
          <div>
            <label htmlFor={`${uid}-profil`} className="text-sm font-medium text-gray-700 block mb-2">Profil de la source</label>
            <select id={`${uid}-profil`} value={profilId} onChange={e => setProfilId(e.target.value)} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
              <option value="">Aucun : je choisis le format ci-dessous</option>
              {profils.map(p => <option key={p.id} value={p.id}>{p.nom}</option>)}
            </select>
            {profil?.description && <p className="text-xs text-gray-500 mt-1.5">{profil.description}</p>}
          </div>
          {profil?.url_notice && (
            <form className="bg-gray-50 rounded-xl p-4 space-y-2" data-testid="recuperation-fournisseur"
              onSubmit={e => { e.preventDefault(); if (isbnFournisseur.trim()) recupererMut.mutate() }}>
              <label htmlFor={`${uid}-isbn`} className="text-sm font-medium text-gray-700 block">Récupérer une notice chez le fournisseur</label>
              <div className="flex gap-2">
                <input id={`${uid}-isbn`} value={isbnFournisseur} onChange={e => setIsbnFournisseur(e.target.value)} placeholder="ISBN ou EAN"
                  className="flex-1 border border-gray-200 rounded-lg px-3 py-2 text-sm" />
                <button type="submit" disabled={!isbnFournisseur.trim() || recupererMut.isPending} className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium disabled:opacity-40">
                  {recupererMut.isPending ? 'Récupération…' : 'Récupérer'}
                </button>
              </div>
              {recupererMut.isError && <p className="text-sm text-red-600" role="alert">{messageErreur(recupererMut.error)}</p>}
              <p className="text-xs text-gray-500">La notice passe ensuite par l'aperçu habituel, avant tout enregistrement.</p>
            </form>
          )}
          {!profil && <div role="group" aria-labelledby={`${uid}-format`}>
            <span id={`${uid}-format`} className="text-sm font-medium text-gray-700 block mb-2">Format du fichier source</span>
            <div className="grid grid-cols-1 gap-2">
              {FORMATS.map(f => (
                <label key={f.value}
                  className={clsx('flex items-center gap-3 p-3 rounded-xl border cursor-pointer transition-colors',
                    format === f.value ? 'border-primary bg-primary/5' : 'border-gray-200 hover:border-gray-300')}>
                  <input type="radio" name="format" value={f.value} checked={format === f.value}
                    onChange={() => setFormat(f.value)} className="text-primary" />
                  <div>
                    <span className="text-sm font-medium text-gray-900">{f.label}</span>
                    <span className="text-xs text-gray-400 ml-2">{f.ext}</span>
                    <p className="text-xs text-gray-400">{f.desc}</p>
                  </div>
                </label>
              ))}
            </div>
          </div>}

          <div
            onDragOver={e => { e.preventDefault(); setDragOver(true) }}
            onDragLeave={() => setDragOver(false)}
            onDrop={e => { e.preventDefault(); setDragOver(false); const f = e.dataTransfer.files[0]; if (f) handleFile(f) }}
            onClick={() => fileRef.current?.click()}
            className={clsx('border-2 border-dashed rounded-xl p-10 text-center cursor-pointer transition-colors',
              dragOver ? 'border-primary bg-primary/5' : 'border-gray-200 hover:border-gray-300')}
          >
            {uploadMut.isPending ? (
              <div className="text-primary text-sm">Analyse du fichier…</div>
            ) : uploadMut.isError ? (
              <div className="text-red-500 text-sm flex items-center justify-center gap-2">
                <AlertCircle size={16} />
                {messageErreur(uploadMut.error)}
              </div>
            ) : (
              <>
                <Upload size={32} className="mx-auto mb-3 text-gray-300" />
                <p className="text-sm font-medium text-gray-600">Déposez votre fichier ici</p>
                <p className="text-xs text-gray-400 mt-1">ou cliquez pour parcourir</p>
              </>
            )}
          </div>
          <input ref={fileRef} type="file" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) handleFile(f) }} />
        </div>
      )}

      {/* Étape 2 : preview */}
      {step === 'preview' && preview && (
        <div className="space-y-5">
          <div className="bg-blue-50 border border-blue-200 rounded-xl px-5 py-4 flex items-center gap-3">
            <FileText size={20} className="text-blue-500 shrink-0" />
            <div>
              <p className="text-sm font-semibold text-blue-800">{preview.total} notice{preview.total > 1 ? 's' : ''} détectée{preview.total > 1 ? 's' : ''}</p>
              <p className="text-xs text-blue-600">Aperçu des {Math.min(10, preview.total)} premières{(preview as any).nb_exemplaires > 0 ? ` · ${(preview as any).nb_exemplaires} exemplaire(s) lus en 995` : ''}</p>
            </div>
          </div>

          <div className="bg-white rounded-xl shadow-card overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 border-b border-gray-100">
                <tr>
                  <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggle} className="text-left px-4 py-2 text-xs font-semibold text-gray-500" />
                  <SortHeader label="Auteur" sortKey="auteur" sort={sort} onSort={toggle} className="text-left px-4 py-2 text-xs font-semibold text-gray-500" />
                  <SortHeader label="ISBN" sortKey="isbn" sort={sort} onSort={toggle} className="text-left px-4 py-2 text-xs font-semibold text-gray-500" />
                  <SortHeader label="Type" sortKey="type_doc" sort={sort} onSort={toggle} className="text-left px-4 py-2 text-xs font-semibold text-gray-500" />
                  <SortHeader label="Zones" sortKey="nb_zones" sort={sort} onSort={toggle} className="text-right px-4 py-2 text-xs font-semibold text-gray-500" />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {apercus.map((p, i) => (
                  <tr key={i} className="hover:bg-gray-50">
                    <td className="px-4 py-2 font-medium text-gray-900 truncate max-w-[180px]">{String(p.titre)}</td>
                    <td className="px-4 py-2 text-gray-500 truncate max-w-[140px]">{String(p.auteur)}</td>
                    <td className="px-4 py-2 text-gray-400 font-mono text-xs">{String(p.isbn ?? '')}</td>
                    <td className="px-4 py-2"><span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full">{String(p.type_doc)}</span></td>
                    <td className="px-4 py-2 text-right text-gray-400 text-xs">{String(p.nb_zones)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="bg-gray-50 border border-gray-200 rounded-xl p-4 space-y-2">
            <p className="text-xs font-semibold text-gray-600">Stratégie en cas de doublon (détecté par ISBN, puis titre + auteur)</p>
            {dupInfo && (
              <p className={clsx('text-xs rounded-lg px-2.5 py-1.5', dupInfo.doublons > 0 ? 'bg-amber-50 text-amber-700' : 'bg-green-50 text-green-700')}>
                {dupInfo.doublons > 0
                  ? `${dupInfo.doublons} doublon(s) détecté(s) sur ${dupInfo.total} notice(s) (par ISBN ou titre + auteur).`
                  : `Aucun doublon détecté sur ${dupInfo.total} notice(s).`}
              </p>
            )}
            {[
              { value: 'none',    label: 'Toujours ajouter',          desc: 'Chaque notice est importée, même si un doublon existe' },
              { value: 'isbn',    label: 'Ignorer les doublons',       desc: 'Les notices en doublon (ISBN, ou titre + auteur) sont ignorées' },
              { value: 'replace', label: 'Remplacer les doublons',     desc: "Les zones bibliographiques sont remplacées par celles du fichier ; les zones locales (9XX) sont préservées" },
            ].map(opt => (
              <label key={opt.value} className={clsx('flex items-start gap-2.5 p-2.5 rounded-lg border cursor-pointer transition-colors text-sm',
                matching === opt.value ? 'border-primary bg-primary/5' : 'border-transparent hover:bg-white hover:border-gray-200')}>
                <input type="radio" name="matching" value={opt.value} checked={matching === opt.value}
                  onChange={() => setMatching(opt.value)} className="mt-0.5 text-primary shrink-0"/>
                <div>
                  <span className="font-medium text-gray-800">{opt.label}</span>
                  <p className="text-xs text-gray-400 mt-0.5">{opt.desc}</p>
                </div>
              </label>
            ))}
          </div>

          {(preview as any).profil && (
            <div className="bg-gray-50 border border-gray-200 rounded-xl p-4 grid grid-cols-2 gap-3 text-sm">
              <p className="col-span-2 text-xs font-semibold text-gray-600">Profil « {(preview as any).profil.nom} »</p>
              {((preview as any).profil.creer_exemplaires || (preview as any).profil.est_depot) && <>
                <div><label htmlFor={`${uid}-s`} className="text-xs text-gray-500 block mb-1">Bibliothèque de rattachement</label>
                  <select id={`${uid}-s`} value={siteId} onChange={e => setSiteId(e.target.value)} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                    <option value="">Choisir</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>
                <div><label htmlFor={`${uid}-f`} className="text-xs text-gray-500 block mb-1">Fonds</label>
                  <select id={`${uid}-f`} value={fondsId} onChange={e => setFondsId(e.target.value)} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                    <option value="">Aucun</option>{fonds.map(f => <option key={f.id} value={f.id}>{f.nom}</option>)}</select></div>
              </>}
              {(preview as any).profil.est_depot && <>
                <div><label htmlFor={`${uid}-d`} className="text-xs text-gray-500 block mb-1">Nom du dépôt</label>
                  <input id={`${uid}-d`} value={depotNom} onChange={e => setDepotNom(e.target.value)} placeholder="Navette de novembre" className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm" /></div>
                <div><label htmlFor={`${uid}-r`} className="text-xs text-gray-500 block mb-1">Retour prévu le</label>
                  <input id={`${uid}-r`} type="date" value={dateRetour} onChange={e => setDateRetour(e.target.value)} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm" /></div>
              </>}
            </div>
          )}
          <label className="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
            <input type="checkbox" checked={lierAutorites} onChange={e => setLierAutorites(e.target.checked)} />
            Contrôler les autorités au passage : lier les zones 6XX et 7XX aux autorités du catalogue, en créant celles qui manquent
          </label>

          {confirmMut.isError && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{messageErreur(confirmMut.error)}</p>}
          <div className="flex gap-3">
            <button onClick={() => confirmMut.mutate(preview.session_id)} disabled={confirmMut.isPending}
              className="flex items-center gap-2 bg-primary text-white px-5 py-2.5 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700">
              <CheckCircle2 size={15} />
              {confirmMut.isPending ? 'Import en cours…' : `Importer ${preview.total} notice${preview.total > 1 ? 's' : ''}`}
            </button>
            <button onClick={reset} className="px-4 py-2.5 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
          </div>
        </div>
      )}

      {/* Étape 3 : résultat */}
      {step === 'done' && result && (
        <div className="space-y-5">
          <div className={clsx('rounded-xl px-6 py-5 border flex items-center gap-4',
            result.errors === 0 ? 'bg-green-50 border-green-200' : 'bg-amber-50 border-amber-200')}>
            <CheckCircle2 size={28} className={result.errors === 0 ? 'text-green-500' : 'text-amber-500'} />
            <div>
              <p className="font-semibold text-gray-900">{result.imported} notice{result.imported > 1 ? 's' : ''} importée{result.imported > 1 ? 's' : ''}</p>
              {(result as unknown as Record<string, number>).replaced > 0 && <p className="text-sm text-blue-700 mt-0.5">{(result as unknown as Record<string, number>).replaced} notice{(result as unknown as Record<string, number>).replaced > 1 ? 's remplacées' : ' remplacée'}</p>}
              {(result as unknown as Record<string, number>).skipped > 0 && <p className="text-sm text-gray-500 mt-0.5">{(result as unknown as Record<string, number>).skipped} ignorée{(result as unknown as Record<string, number>).skipped > 1 ? 's' : ''} (doublon)</p>}
              {(result as unknown as Record<string, number>).exemplaires > 0 && <p className="text-sm text-gray-700 mt-0.5">{(result as unknown as Record<string, number>).exemplaires} exemplaire(s) créé(s)</p>}
              {(result as unknown as Record<string, number>).autorites_liees > 0 && <p className="text-sm text-gray-700 mt-0.5">{(result as unknown as Record<string, number>).autorites_liees} lien(s) d'autorité</p>}
              {(result as unknown as Record<string, number>).depot_id > 0 && <p className="text-sm mt-0.5"><Link className="text-primary underline" to="/depots">Suivre ce dépôt</Link></p>}
              {result.errors > 0 && <p className="text-sm text-amber-700 mt-0.5">{result.errors} erreur{result.errors > 1 ? 's' : ''} ignorée{result.errors > 1 ? 's' : ''}</p>}
              {!!result.refus?.length && <ul className="text-xs text-amber-800 mt-1 space-y-0.5" data-testid="import-refus">{result.refus.map((r, i) => <li key={i}>Notice {r.ligne}, {r.titre} : {r.motif}</li>)}</ul>}
            </div>
          </div>
          <div className="flex gap-3">
            <button onClick={reset} className="flex items-center gap-2 border border-gray-200 text-gray-600 px-4 py-2 rounded-lg text-sm hover:border-primary hover:text-primary">
              <RotateCcw size={14} /> Nouvel import
            </button>
            <a href="/notices" className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700">
              Voir les notices →
            </a>
          </div>
        </div>
      )}

      {rapport && (
        <section className="mt-6 bg-white rounded-xl shadow-card overflow-hidden">
          <div className="flex items-center justify-between px-4 py-3 border-b border-gray-100">
            <h2 className="text-sm font-semibold text-gray-800">Compte rendu : sort de chaque notice</h2>
            <button onClick={() => telecharger(`/api/import/rapports/${rapport.id}`, { format: 'csv' }, `import_${rapport.id}.csv`)} className="text-xs text-primary hover:underline">Télécharger en CSV</button>
          </div>
          <div className="max-h-80 overflow-auto">
            <table className="w-full text-xs">
              <thead className="bg-gray-50 sticky top-0"><tr>
                <th className="text-left px-3 py-2 font-medium text-gray-500">Rang</th><th className="text-left px-3 py-2 font-medium text-gray-500">Titre</th>
                <th className="text-left px-3 py-2 font-medium text-gray-500">Résultat</th><th className="text-left px-3 py-2 font-medium text-gray-500">Motif</th></tr></thead>
              <tbody className="divide-y divide-gray-50">
                {rapport.lignes.map((l: any) => (
                  <tr key={l.rang}>
                    <td className="px-3 py-1.5 text-gray-400">{l.rang}</td>
                    <td className="px-3 py-1.5">{l.notice_id ? <Link className="text-primary hover:underline" to={`/notices/${l.notice_id}`}>{l.titre}</Link> : l.titre}</td>
                    <td className="px-3 py-1.5">{({ importee: 'Importée', remplacee: 'Remplacée', ignoree: 'Ignorée', erreur: 'Erreur' } as Record<string, string>)[l.resultat] ?? l.resultat}</td>
                    <td className="px-3 py-1.5 text-gray-500">{l.motif}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}
