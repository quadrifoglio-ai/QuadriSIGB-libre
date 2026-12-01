import { useState, useRef, useEffect, useId } from 'react'
import { useSite } from '../contexts/SiteContext'
import CampagneRecolement from '../components/CampagneRecolement'
import { ClipboardList, ScanLine, FileUp, BarChart3, Download, CheckCircle2, AlertTriangle, XCircle, HelpCircle, ChevronRight, Loader2, X } from 'lucide-react'
import { api } from '../lib/api'
import { clsx } from 'clsx'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { useStatutsExemplaire } from '../hooks/useStatutsExemplaire'

type Etape = 'filtres' | 'scan' | 'rapport'

interface Filtres {
  section: string
  localisation: string
  cote_debut: string
  cote_fin: string
  statuts: string[]
  ignorer_prets: boolean
  ignorer_vu_apres: string
  date_recolement: string
  site_id: string
}

interface ExemplaireRec {
  id: number
  code_barres?: string
  cote?: string
  section?: string
  localisation?: string
  statut?: string
  titre?: string
  date_dernier_vu?: string
}

interface Rapport {
  trouves: ExemplaireRec[]
  manquants: ExemplaireRec[]
  inattendus: ExemplaireRec[]
  inconnus: { code_barres: string }[]
  stats: {
    attendus: number
    scannes: number
    trouves: number
    manquants: number
    inattendus: number
    inconnus: number
  }
}


const today = () => new Date().toISOString().slice(0, 10)

export default function Recolement() {
  const { statuts: statutsExemplaire } = useStatutsExemplaire()
  const { sitesAgent: sitesRecolement } = useSite()
  const uid = useId()
  const [etape, setEtape] = useState<Etape>('filtres')
  const [filtres, setFiltres] = useState<Filtres>({
    section: '',
    localisation: '',
    cote_debut: '',
    cote_fin: '',
    statuts: ['disponible'],
    ignorer_prets: true,
    ignorer_vu_apres: '',
    date_recolement: today(),
    site_id: '',
  })

  // Étape scan
  const [liste, setListe] = useState<ExemplaireRec[]>([])
  const [listeTotal, setListeTotal] = useState(0)
  const [listeLoading, setListeLoading] = useState(false)
  const [codesManuel, setCodesManuel] = useState('')
  const [codesScannes, setCodesScannes] = useState<Set<string>>(new Set())
  const [saisieRapide, setSaisieRapide] = useState('')
  const saisieRef = useRef<HTMLInputElement>(null)

  // Étape rapport
  const [rapport, setRapport] = useState<Rapport | null>(null)
  const [rapportLoading, setRapportLoading] = useState(false)
  const [tabRapport, setTabRapport] = useState<'manquants' | 'trouves' | 'inattendus' | 'inconnus'>('manquants')

  // Sections/localisations disponibles
  const [sections, setSections] = useState<string[]>([])
  const [localisations, setLocalisations] = useState<string[]>([])

  useEffect(() => {
    api.get('/refs/sections-localisations').then(r => {
      setSections(r.data.sections || [])
      setLocalisations(r.data.localisations || [])
    }).catch(() => {})
  }, [])

  function toggleStatut(v: string) {
    setFiltres(f => ({
      ...f,
      statuts: f.statuts.includes(v) ? f.statuts.filter(s => s !== v) : [...f.statuts, v]
    }))
  }

  async function chargerListe() {
    setListeLoading(true)
    try {
      const params: Record<string, string> = {
        statuts: filtres.statuts.join(','),
        ignorer_prets: String(filtres.ignorer_prets),
        limit: '500',
      }
      if (filtres.site_id) params.site_id = filtres.site_id
      if (filtres.section) params.section = filtres.section
      if (filtres.localisation) params.localisation = filtres.localisation
      if (filtres.cote_debut) params.cote_debut = filtres.cote_debut
      if (filtres.cote_fin) params.cote_fin = filtres.cote_fin
      if (filtres.ignorer_vu_apres) params.ignorer_vu_apres = filtres.ignorer_vu_apres

      const r = await api.get('/recolement/liste', { params })
      setListe(r.data.items)
      setListeTotal(r.data.total)
      setCodesScannes(new Set())
      setEtape('scan')
    } finally {
      setListeLoading(false)
    }
  }

  function marquerCode(cb: string) {
    const trimmed = cb.trim()
    if (!trimmed) return
    setCodesScannes(prev => new Set([...prev, trimmed]))
  }

  function handleSaisieRapide(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter') {
      marquerCode(saisieRapide)
      setSaisieRapide('')
    }
  }

  async function importerFichier(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    const r = await api.post('/recolement/import-fichier', form)
    const nouveaux = r.data.codes as string[]
    setCodesScannes(prev => new Set([...prev, ...nouveaux]))
    e.target.value = ''
  }

  function ajouterCodesManuel() {
    const codes = codesManuel.split(/[\n,;]/).map(c => c.trim()).filter(Boolean)
    setCodesScannes(prev => new Set([...prev, ...codes]))
    setCodesManuel('')
  }

  async function lancerRapport() {
    setRapportLoading(true)
    try {
      const r = await api.post('/recolement/rapport', {
        codes_scannes: Array.from(codesScannes),
        filtres: {
          section: filtres.section || null,
          localisation: filtres.localisation || null,
          cote_debut: filtres.cote_debut || null,
          cote_fin: filtres.cote_fin || null,
          statuts: filtres.statuts,
          ignorer_prets: filtres.ignorer_prets,
          ignorer_vu_apres: filtres.ignorer_vu_apres || null,
          date_recolement: filtres.date_recolement || null,
          site_id: filtres.site_id ? Number(filtres.site_id) : null,
        },
        marquer_vus: true,
      })
      setRapport(r.data)
      setTabRapport('manquants')
      setEtape('rapport')
    } finally {
      setRapportLoading(false)
    }
  }

  async function exporterCSV() {
    if (!rapport) return
    const r = await api.post('/recolement/export-csv', rapport, { responseType: 'blob' })
    const url = URL.createObjectURL(r.data)
    const a = document.createElement('a')
    a.href = url
    a.download = `recolement_${today()}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  // Liste affichée du rapport selon l'onglet (hors « inconnus » qui a un autre rendu)
  const rapportListe: ExemplaireRec[] = !rapport ? []
    : tabRapport === 'manquants' ? rapport.manquants
    : tabRapport === 'trouves' ? rapport.trouves
    : tabRapport === 'inattendus' ? rapport.inattendus
    : []
  const { sorted: rapportSorted, sort: rapportSort, toggle: rapportSortBy } = useSort<ExemplaireRec>(rapportListe)

  // --- Render ---

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div className="flex items-center gap-3">
        <ClipboardList size={22} className="text-primary" />
        <h1 className="text-xl font-bold text-gray-800">Récolement</h1>
      </div>

      {/* Stepper */}
      <div className="flex items-center gap-2 text-sm">
        {(['filtres', 'scan', 'rapport'] as Etape[]).map((e, i) => (
          <div key={e} className="flex items-center gap-2">
            {i > 0 && <ChevronRight size={14} className="text-gray-300" />}
            <button
              onClick={() => { if (e === 'filtres' || (e === 'scan' && liste.length > 0) || (e === 'rapport' && rapport)) setEtape(e) }}
              className={clsx(
                'px-3 py-1 rounded-full font-medium transition-colors',
                etape === e ? 'bg-primary text-white' : 'text-gray-400 hover:text-gray-600'
              )}
            >
              {i + 1}. {e === 'filtres' ? 'Filtres' : e === 'scan' ? 'Scan' : 'Rapport'}
            </button>
          </div>
        ))}
      </div>

      {/* ======================================================= ÉTAPE 1 : FILTRES */}
      {etape === 'filtres' && (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 space-y-6">
          <p className="text-sm text-gray-500">Définissez le périmètre du récolement. Seuls les exemplaires correspondant à ces critères seront inclus dans la liste de rayon.</p>

          <div className="grid grid-cols-2 gap-4">
            {sitesRecolement.length > 1 && (
              <div className="col-span-2">
                <label htmlFor={`${uid}-site`} className="block text-xs font-medium text-gray-600 mb-1">Bibliothèque</label>
                <select id={`${uid}-site`} value={filtres.site_id} onChange={e => setFiltres(f => ({ ...f, site_id: e.target.value }))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="">Tout le réseau</option>
                  {sitesRecolement.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
                </select>
              </div>
            )}
            <div>
              <label htmlFor={`${uid}-section`} className="block text-xs font-medium text-gray-600 mb-1">Section</label>
              {sections.length > 0
                ? <select id={`${uid}-section`} value={filtres.section} onChange={e => setFiltres(f => ({ ...f, section: e.target.value }))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                    <option value="">Toutes</option>
                    {sections.map(s => <option key={s} value={s}>{s}</option>)}
                  </select>
                : <input id={`${uid}-section`} value={filtres.section} onChange={e => setFiltres(f => ({ ...f, section: e.target.value }))}
                    placeholder="ex. Jeunesse"
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
              }
            </div>
            <div>
              <label htmlFor={`${uid}-localisation`} className="block text-xs font-medium text-gray-600 mb-1">Localisation</label>
              {localisations.length > 0
                ? <select id={`${uid}-localisation`} value={filtres.localisation} onChange={e => setFiltres(f => ({ ...f, localisation: e.target.value }))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                    <option value="">Toutes</option>
                    {localisations.map(l => <option key={l} value={l}>{l}</option>)}
                  </select>
                : <input id={`${uid}-localisation`} value={filtres.localisation} onChange={e => setFiltres(f => ({ ...f, localisation: e.target.value }))}
                    placeholder="ex. Rayon B"
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
              }
            </div>
            <div>
              <label htmlFor={`${uid}-1`} className="block text-xs font-medium text-gray-600 mb-1">Cote : de</label>
              <input id={`${uid}-1`} value={filtres.cote_debut} onChange={e => setFiltres(f => ({ ...f, cote_debut: e.target.value }))}
                placeholder="ex. A"
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
            </div>
            <div>
              <label htmlFor={`${uid}-2`} className="block text-xs font-medium text-gray-600 mb-1">Cote : à</label>
              <input id={`${uid}-2`} value={filtres.cote_fin} onChange={e => setFiltres(f => ({ ...f, cote_fin: e.target.value }))}
                placeholder="ex. Z"
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
            </div>
          </div>

          <div role="group" aria-labelledby={`${uid}-statuts`}>
            <span id={`${uid}-statuts`} className="block text-xs font-medium text-gray-600 mb-2">Statuts à inclure</span>
            <div className="flex flex-wrap gap-2">
              {statutsExemplaire.map(({ code: value, libelle: label }) => (
                <button key={value} onClick={() => toggleStatut(value)}
                  className={clsx(
                    'px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors',
                    filtres.statuts.includes(value)
                      ? 'bg-primary/10 border-primary/30 text-primary'
                      : 'bg-white border-gray-200 text-gray-500 hover:border-gray-300'
                  )}>
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label htmlFor={`${uid}-3`} className="block text-xs font-medium text-gray-600 mb-1">Ignorer les exemplaires vus après le</label>
              <input id={`${uid}-3`} type="date" value={filtres.ignorer_vu_apres}
                onChange={e => setFiltres(f => ({ ...f, ignorer_vu_apres: e.target.value }))}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
              <p className="text-xs text-gray-400 mt-1">Laissez vide pour tout inclure</p>
            </div>
            <div>
              <label htmlFor={`${uid}-4`} className="block text-xs font-medium text-gray-600 mb-1">Date du récolement</label>
              <input id={`${uid}-4`} type="date" value={filtres.date_recolement}
                onChange={e => setFiltres(f => ({ ...f, date_recolement: e.target.value }))}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
              <p className="text-xs text-gray-400 mt-1">Inscrite sur les exemplaires vus</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <input type="checkbox" id="ignorer_prets" checked={filtres.ignorer_prets}
              onChange={e => setFiltres(f => ({ ...f, ignorer_prets: e.target.checked }))}
              className="rounded" />
            <label htmlFor="ignorer_prets" className="text-sm text-gray-600">Ne pas inclure les exemplaires actuellement en prêt</label>
          </div>

          <button onClick={chargerListe} disabled={listeLoading || filtres.statuts.length === 0}
            className="flex items-center gap-2 bg-primary text-white px-5 py-2.5 rounded-xl text-sm font-medium hover:bg-primary/90 disabled:opacity-50 transition-colors">
            {listeLoading ? <Loader2 size={15} className="animate-spin" /> : <ScanLine size={15} />}
            Générer la liste de rayon
          </button>
        </div>
      )}

      {/* ======================================================= ÉTAPE 2 : SCAN */}
      {etape === 'scan' && (
        <div className="space-y-4">
          {/* Résumé liste */}
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-4 flex items-center justify-between">
            <div>
              <p className="text-sm font-semibold text-gray-700">{listeTotal} exemplaire{listeTotal > 1 ? 's' : ''} dans le périmètre</p>
              <p className="text-xs text-gray-400 mt-0.5">
                {filtres.section && `Section : ${filtres.section} · `}
                {filtres.localisation && `Localisation : ${filtres.localisation} · `}
                Statuts : {filtres.statuts.join(', ')}
              </p>
            </div>
            <span className={clsx(
              'text-sm font-bold px-3 py-1 rounded-full',
              codesScannes.size === 0 ? 'bg-gray-100 text-gray-500' : 'bg-primary/10 text-primary'
            )}>
              {codesScannes.size} scanné{codesScannes.size > 1 ? 's' : ''}
            </span>
          </div>

          {/* Saisie rapide */}
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5 space-y-3">
            <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
              <ScanLine size={15} className="text-primary" />
              Saisie par douchette
            </h3>
            <div className="flex gap-2">
              <input
                ref={saisieRef}
                value={saisieRapide}
                onChange={e => setSaisieRapide(e.target.value)}
                onKeyDown={handleSaisieRapide}
                placeholder="Scanner ou taper un code-barres, puis Entrée"
                autoFocus
                className="flex-1 border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
              />
              <button onClick={() => { marquerCode(saisieRapide); setSaisieRapide('') }}
                className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90">
                Ajouter
              </button>
            </div>
          </div>

          {/* Import fichier */}
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5 space-y-3">
            <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
              <FileUp size={15} className="text-primary" />
              Import fichier (douchette portable)
            </h3>
            <p className="text-xs text-gray-400">Fichier texte .txt, un code-barres par ligne</p>
            <label className="inline-flex items-center gap-2 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50 cursor-pointer transition-colors">
              <FileUp size={14} />
              Choisir un fichier
              <input type="file" accept=".txt" className="hidden" onChange={importerFichier} />
            </label>
          </div>

          {/* Saisie manuelle multiple */}
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5 space-y-3">
            <h3 className="text-sm font-semibold text-gray-700">Saisie manuelle multiple</h3>
            <textarea
              value={codesManuel}
              onChange={e => setCodesManuel(e.target.value)}
              placeholder="Un code-barres par ligne (ou séparés par virgules)"
              rows={4}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary/30"
            />
            <button onClick={ajouterCodesManuel}
              className="px-4 py-2 border border-primary text-primary rounded-lg text-sm font-medium hover:bg-primary/5 transition-colors">
              Ajouter ces codes
            </button>
          </div>

          {/* Codes scannés */}
          {codesScannes.size > 0 && (
            <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5 space-y-3">
              <h3 className="text-sm font-semibold text-gray-700">{codesScannes.size} code{codesScannes.size > 1 ? 's' : ''} collecté{codesScannes.size > 1 ? 's' : ''}</h3>
              <div className="flex flex-wrap gap-1.5 max-h-40 overflow-y-auto">
                {Array.from(codesScannes).map(cb => (
                  <span key={cb} className="inline-flex items-center gap-1 px-2 py-1 bg-gray-50 border border-gray-200 rounded text-xs font-mono">
                    {cb}
                    <button onClick={() => setCodesScannes(prev => { const n = new Set(prev); n.delete(cb); return n })}
                      className="text-gray-400 hover:text-red-500">
                      <X size={10} />
                    </button>
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* CTA */}
          <div className="flex gap-3">
            <button onClick={() => setEtape('filtres')}
              className="px-4 py-2.5 border border-gray-200 rounded-xl text-sm text-gray-500 hover:bg-gray-50 transition-colors">
              Modifier les filtres
            </button>
            <button onClick={lancerRapport} disabled={rapportLoading}
              className="flex items-center gap-2 bg-primary text-white px-5 py-2.5 rounded-xl text-sm font-medium hover:bg-primary/90 disabled:opacity-50 transition-colors">
              {rapportLoading ? <Loader2 size={15} className="animate-spin" /> : <BarChart3 size={15} />}
              Produire le rapport
            </button>
          </div>
        </div>
      )}

      {/* ======================================================= ÉTAPE 3 : RAPPORT */}
      {etape === 'rapport' && rapport && (
        <div className="space-y-4">
          {/* Stats */}
          <div className="grid grid-cols-4 gap-3">
            {[
              { label: 'Attendus', value: rapport.stats.attendus, color: 'text-gray-700', bg: 'bg-gray-50' },
              { label: 'Trouvés', value: rapport.stats.trouves, color: 'text-green-700', bg: 'bg-green-50', icon: CheckCircle2 },
              { label: 'Manquants', value: rapport.stats.manquants, color: 'text-red-700', bg: 'bg-red-50', icon: XCircle },
              { label: 'Inattendus', value: rapport.stats.inattendus + rapport.stats.inconnus, color: 'text-amber-700', bg: 'bg-amber-50', icon: AlertTriangle },
            ].map(({ label, value, color, bg, icon: Icon }) => (
              <div key={label} className={clsx('rounded-2xl p-4 flex flex-col gap-1', bg)}>
                <div className={clsx('text-2xl font-bold', color)}>{value}</div>
                <div className={clsx('text-xs font-medium flex items-center gap-1', color)}>
                  {Icon && <Icon size={12} />} {label}
                </div>
              </div>
            ))}
          </div>

          {/* Tabs */}
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm overflow-hidden">
            <div className="flex border-b border-gray-100">
              {([
                { key: 'manquants', label: 'Manquants', count: rapport.stats.manquants, color: 'text-red-600' },
                { key: 'trouves', label: 'Trouvés', count: rapport.stats.trouves, color: 'text-green-600' },
                { key: 'inattendus', label: 'Inattendus', count: rapport.stats.inattendus, color: 'text-amber-600' },
                { key: 'inconnus', label: 'Inconnus', count: rapport.stats.inconnus, color: 'text-gray-500' },
              ] as const).map(({ key, label, count, color }) => (
                <button key={key} onClick={() => setTabRapport(key)}
                  className={clsx(
                    'flex-1 px-4 py-3 text-sm font-medium border-b-2 transition-colors',
                    tabRapport === key ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700'
                  )}>
                  {label} <span className={clsx('ml-1 text-xs font-bold', color)}>{count}</span>
                </button>
              ))}
            </div>

            <div className="overflow-x-auto">
              {tabRapport === 'inconnus' ? (
                <div className="p-4 space-y-1">
                  {rapport.inconnus.length === 0
                    ? <p className="text-sm text-gray-400 text-center py-6">Aucun code inconnu</p>
                    : rapport.inconnus.map(ex => (
                        <div key={ex.code_barres} className="flex items-center gap-2 py-1.5 text-sm">
                          <HelpCircle size={13} className="text-gray-400 shrink-0" />
                          <span className="font-mono text-gray-600">{ex.code_barres}</span>
                          <span className="text-xs text-gray-400"> : code-barres non trouvé dans la base</span>
                        </div>
                      ))
                  }
                </div>
              ) : (
                <table className="w-full text-sm">
                  <thead className="bg-gray-50 text-xs text-gray-500 uppercase tracking-wide">
                    <tr>
                      <SortHeader label="Code-barres" sortKey="code_barres" sort={rapportSort} onSort={rapportSortBy} className="px-4 py-3 text-left" />
                      <SortHeader label="Titre" sortKey="titre" sort={rapportSort} onSort={rapportSortBy} className="px-4 py-3 text-left" />
                      <SortHeader label="Cote" sortKey="cote" sort={rapportSort} onSort={rapportSortBy} className="px-4 py-3 text-left" />
                      <SortHeader label="Section" sortKey="section" sort={rapportSort} onSort={rapportSortBy} className="px-4 py-3 text-left" />
                      <SortHeader label="Localisation" sortKey="localisation" sort={rapportSort} onSort={rapportSortBy} className="px-4 py-3 text-left" />
                      <SortHeader label="Statut" sortKey="statut" sort={rapportSort} onSort={rapportSortBy} className="px-4 py-3 text-left" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-50">
                    {rapportSorted.map(ex => (
                      <tr key={ex.id ?? ex.code_barres} className="hover:bg-gray-50">
                        <td className="px-4 py-2.5 font-mono text-xs text-gray-600">{ex.code_barres || ''}</td>
                        <td className="px-4 py-2.5 text-gray-800 max-w-xs truncate">{ex.titre || ''}</td>
                        <td className="px-4 py-2.5 text-gray-500 font-mono text-xs">{ex.cote || ''}</td>
                        <td className="px-4 py-2.5 text-gray-500">{ex.section || ''}</td>
                        <td className="px-4 py-2.5 text-gray-500">{ex.localisation || ''}</td>
                        <td className="px-4 py-2.5">
                          <span className={clsx('px-2 py-0.5 rounded-full text-xs font-medium', {
                            'bg-green-100 text-green-700': ex.statut === 'disponible',
                            'bg-blue-100 text-blue-700': ex.statut === 'pretee',
                            'bg-amber-100 text-amber-700': ex.statut === 'reservee',
                            'bg-red-100 text-red-700': ex.statut === 'perdue',
                            'bg-gray-100 text-gray-600': ex.statut === 'desherbee' || ex.statut === 'en_traitement',
                          })}>
                            {ex.statut}
                          </span>
                        </td>
                      </tr>
                    ))}
                    {rapportSorted.length === 0 && (
                      <tr><td colSpan={6} className="px-4 py-8 text-center text-sm text-gray-400">Aucun exemplaire dans cette catégorie</td></tr>
                    )}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          <CampagneRecolement manquants={rapport.manquants as any} siteId={filtres.site_id ? Number(filtres.site_id) : null} />

          {/* Actions */}
          <div className="flex gap-3">
            <button onClick={() => { setEtape('scan'); setRapport(null) }}
              className="px-4 py-2.5 border border-gray-200 rounded-xl text-sm text-gray-500 hover:bg-gray-50 transition-colors">
              Retour au scan
            </button>
            <button onClick={exporterCSV}
              className="flex items-center gap-2 px-5 py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary/90 transition-colors">
              <Download size={15} />
              Exporter CSV
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
