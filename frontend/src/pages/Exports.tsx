import { useState, useEffect, useId } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Download, FileText, FileSpreadsheet, FileCode2, Table2, Database, ChevronDown, ChevronUp, Check, Loader2, Save, Trash2, FolderOpen, Plus } from 'lucide-react'
import axios from 'axios'
import { demander, notifier } from '../lib/dialogue'
import { clsx } from 'clsx'
import { dateFr } from '../lib/format'

interface FieldDef {
  key: string
  label: string
  default?: boolean
}

interface ModeleExport {
  id: number; nom: string; entity_type: string
  fields: string[]; notice_fields: string[]; exemplaire_fields: string[]
  format: string; filters: Record<string, unknown>
}

interface Panier {
  id: number; nom: string; type_entite: string; nb_items: number
}

interface Site {
  id: number; nom: string
}

type ExportFormat = 'csv' | 'xlsx' | 'xml' | 'pdf' | 'docx' | 'odt' | 'unimarc'

export default function Exports() {
  const fieldUid = useId()
  const uid = useId()
  const [sp] = useSearchParams()
  const noticeIdsParam = sp.get('notice_ids') || ''

  // Fields available
  const [noticeFieldDefs, setNoticeFieldDefs] = useState<FieldDef[]>([])
  const [exemplairFieldDefs, setExemplaireFieldDefs] = useState<FieldDef[]>([])

  // Selected fields
  const [selectedNotice, setSelectedNotice] = useState<Set<string>>(new Set())
  const [selectedExemplaire, setSelectedExemplaire] = useState<Set<string>>(new Set())

  // Format & filters
  const [format, setFormat] = useState<ExportFormat>('csv')
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [statut, setStatut] = useState('')
  const [siteId, setSiteId] = useState('')
  const [typeDoc, setTypeDoc] = useState('')
  const [panierId, setPanierId] = useState('')
  const [paniers, setPaniers] = useState<Panier[]>([])
  const [sites, setSites] = useState<Site[]>([])

  // Modeles
  const [modeles, setModeles] = useState<ModeleExport[]>([])
  const [saveNom, setSaveNom] = useState('')
  const [showSave, setShowSave] = useState(false)

  // Exports programmés
  const [progs, setProgs] = useState<any[]>([])
  const [progModele, setProgModele] = useState('')
  const [progEmail, setProgEmail] = useState('')
  const [progFreq, setProgFreq] = useState('hebdomadaire')
  const [progNom, setProgNom] = useState('')
  const loadProgs = () => axios.get('/api/exports-programmes').then(r => setProgs(r.data)).catch(() => {})
  useEffect(() => { loadProgs() }, [])
  const creerProg = async () => {
    await axios.post('/api/exports-programmes', {
      nom: progNom.trim() || 'Export', modele_id: Number(progModele),
      email: progEmail.trim(), frequence: progFreq,
    })
    setProgNom(''); setProgEmail(''); setProgModele('')
    loadProgs()
  }
  const execProg = async (id: number) => { try { await axios.post(`/api/exports-programmes/${id}/executer`) } catch { /* SMTP/erreur remontée */ } loadProgs() }
  const toggleProg = async (id: number) => { await axios.patch(`/api/exports-programmes/${id}/toggle`); loadProgs() }
  const supprProg = async (id: number) => { await axios.delete(`/api/exports-programmes/${id}`); loadProgs() }

  // Export
  const [loading, setLoading] = useState(false)

  // Parse notice_ids from URL
  const noticeIds = noticeIdsParam ? noticeIdsParam.split(',').map(Number).filter(n => n > 0) : []

  // Load unified fields
  useEffect(() => {
    axios.get('/api/export/unified-fields').then(r => {
      const nf: FieldDef[] = r.data.notice_fields
      const ef: FieldDef[] = r.data.exemplaire_fields
      setNoticeFieldDefs(nf)
      setExemplaireFieldDefs(ef)
      setSelectedNotice(new Set(nf.filter(f => f.default).map(f => f.key)))
    }).catch(() => {})
  }, [])

  // Load paniers, sites, modeles
  useEffect(() => {
    axios.get('/api/export/paniers').then(r => setPaniers(r.data)).catch(() => {})
    axios.get('/api/export/sites').then(r => setSites(r.data)).catch(() => {})
    axios.get('/api/export/modeles').then(r => setModeles(r.data)).catch(() => {})
  }, [])

  const noticePaniers = paniers.filter(p => p.type_entite === 'notice')

  // Toggle helpers
  const toggleNotice = (key: string) => {
    setSelectedNotice(prev => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key); else next.add(key)
      return next
    })
  }
  const toggleExemplaire = (key: string) => {
    setSelectedExemplaire(prev => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key); else next.add(key)
      return next
    })
  }

  // Load modele
  const loadModele = (m: ModeleExport) => {
    setFormat(m.format as ExportFormat)
    if (m.notice_fields?.length || m.exemplaire_fields?.length) {
      setSelectedNotice(new Set(m.notice_fields || []))
      setSelectedExemplaire(new Set(m.exemplaire_fields || []))
    } else {
      // Legacy: old format with entity_type + fields
      setSelectedNotice(new Set(m.fields || []))
      setSelectedExemplaire(new Set())
    }
    if (m.filters.search) setSearch(m.filters.search as string)
    if (m.filters.statut) setStatut(m.filters.statut as string)
    if (m.filters.site_id) setSiteId(String(m.filters.site_id))
    if (m.filters.type_doc) setTypeDoc(m.filters.type_doc as string)
  }

  const saveModele = async () => {
    if (!saveNom.trim()) return
    const filters: Record<string, unknown> = {}
    if (search.trim()) filters.search = search.trim()
    if (statut) filters.statut = statut
    if (siteId) filters.site_id = parseInt(siteId)
    if (typeDoc) filters.type_doc = typeDoc
    await axios.post('/api/export/modeles', {
      nom: saveNom.trim(),
      entity_type: 'unified',
      notice_fields: Array.from(selectedNotice),
      exemplaire_fields: Array.from(selectedExemplaire),
      format,
      filters,
    })
    const r = await axios.get('/api/export/modeles')
    setModeles(r.data)
    setSaveNom('')
    setShowSave(false)
  }

  const deleteModele = async (id: number) => {
    if (!await demander('Supprimer ce modele ?')) return
    await axios.delete(`/api/export/modeles/${id}`)
    setModeles(prev => prev.filter(m => m.id !== id))
  }

  const downloadBlob = (data: Blob, filename: string) => {
    const url = URL.createObjectURL(data)
    const a = document.createElement('a')
    a.href = url; a.download = filename; a.click()
    URL.revokeObjectURL(url)
  }

  const doExport = async () => {
    const hasFields = selectedNotice.size > 0 || selectedExemplaire.size > 0
    if (!hasFields && format !== 'unimarc') return
    setLoading(true)
    try {
      if (format === 'unimarc') {
        const body: Record<string, unknown> = {}
        if (panierId) body.panier_id = parseInt(panierId)
        if (search.trim()) body.search = search.trim()
        if (noticeIds.length) body.notice_ids = noticeIds
        const resp = await axios.post('/api/export/unimarc', body, { responseType: 'blob' })
        downloadBlob(resp.data, 'export_unimarc.mrc')
      } else {
        const filters: Record<string, unknown> = {}
        if (search.trim()) filters.search = search.trim()
        if (statut) filters.statut = statut
        if (siteId) filters.site_id = parseInt(siteId)
        if (typeDoc) filters.type_doc = typeDoc

        const body = {
          notice_fields: Array.from(selectedNotice),
          exemplaire_fields: Array.from(selectedExemplaire),
          format,
          filters,
          panier_id: panierId ? parseInt(panierId) : null,
          notice_ids: noticeIds,
        }

        const resp = await axios.post('/api/export/download', body, { responseType: 'blob' })
        // Le PDF passe par un tableau imprimable, qui s'ouvre dans un onglet ;
        // les trois formats de fichier se téléchargent avec leur extension.
        const extensions: Record<string, string> = { csv: 'csv', xlsx: 'xlsx', xml: 'xml', docx: 'docx', odt: 'odt' }
        if (extensions[format]) {
          downloadBlob(resp.data, `export_notices_exemplaires.${extensions[format]}`)
        } else {
          const url = URL.createObjectURL(resp.data)
          window.open(url, '_blank')
        }
      }
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || "Erreur lors de l'export"
      notifier(msg, 'erreur')
    } finally {
      setLoading(false)
    }
  }

  const totalNoticeFields = selectedNotice.size
  const totalExemplaireFields = selectedExemplaire.size
  const totalFields = totalNoticeFields + totalExemplaireFields

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <Download size={22} className="text-primary" />
          Exports
        </h1>
        <p className="text-sm text-gray-500 mt-1">Exportez notices et exemplaires dans un seul fichier. Une ligne par exemplaire.</p>
      </div>

      {/* Notice IDs banner */}
      {noticeIds.length > 0 && (
        <div className="bg-primary/5 border border-primary/20 rounded-xl px-4 py-3">
          <p className="text-sm text-primary font-medium">Export de {noticeIds.length} notice{noticeIds.length > 1 ? 's' : ''} selectionnee{noticeIds.length > 1 ? 's' : ''}</p>
        </div>
      )}

      {/* Modeles */}
      {modeles.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
            <FolderOpen size={15} className="text-primary" /> Modèles enregistrés
          </h2>
          <div className="flex flex-wrap gap-2">
            {modeles.map(m => (
              <div key={m.id} className="flex items-center gap-1 bg-gray-50 rounded-lg pl-3 pr-1 py-1.5 border border-gray-100">
                <button onClick={() => loadModele(m)} className="text-sm text-gray-700 hover:text-primary font-medium">
                  {m.nom}
                </button>
                <span className="text-xs text-gray-400 mx-1">{m.format}</span>
                <button onClick={() => deleteModele(m.id)} className="p-1 text-gray-300 hover:text-red-500">
                  <Trash2 size={12} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Step 1: Champs bibliographiques */}
      {format !== 'unimarc' && (
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-gray-700">Champs bibliographiques (zones UNIMARC)</h2>
            <div className="flex gap-2">
              <button onClick={() => setSelectedNotice(new Set(noticeFieldDefs.map(f => f.key)))} className="text-xs text-primary hover:underline">Tout cocher</button>
              <span className="text-gray-300">|</span>
              <button onClick={() => setSelectedNotice(new Set())} className="text-xs text-primary hover:underline">Tout décocher</button>
            </div>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {noticeFieldDefs.map(f => (
              <label
                key={f.key}
                className={clsx(
                  'flex items-center gap-2 px-3 py-2 rounded-lg cursor-pointer transition-colors text-sm',
                  selectedNotice.has(f.key)
                    ? 'bg-primary/5 text-gray-900 border border-primary/20'
                    : 'bg-gray-50 text-gray-500 border border-transparent hover:bg-gray-100'
                )}
              >
                <input type="checkbox" className="sr-only"
                  checked={selectedNotice.has(f.key)}
                  onChange={() => toggleNotice(f.key)} />
                <div aria-hidden="true" className={clsx(
                  'w-4 h-4 rounded border flex items-center justify-center shrink-0',
                  selectedNotice.has(f.key) ? 'bg-primary border-primary' : 'border-gray-300 bg-white'
                )}>
                  {selectedNotice.has(f.key) && <Check size={10} className="text-white" />}
                </div>
                {f.label}
              </label>
            ))}
          </div>
          <div className="flex items-center justify-between mt-3">
            <div className="flex items-center gap-2">
              <input type="text" placeholder="Ajouter une zone (ex: 333)"
                className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm w-40 focus:outline-none focus:border-primary font-mono"
                onKeyDown={e => {
                  if (e.key === 'Enter') {
                    const val = (e.target as HTMLInputElement).value.trim()
                    if (/^\d{1,3}$/.test(val)) {
                      const key = `zone_${val.padStart(3, '0')}`
                      if (!noticeFieldDefs.find(f => f.key === key)) {
                        setNoticeFieldDefs(prev => [...prev, { key, label: `${val.padStart(3, '0')} (ajoutee)` }])
                      }
                      setSelectedNotice(prev => new Set([...prev, key]))
                      ;(e.target as HTMLInputElement).value = ''
                    }
                  }
                }} />
              <span className="text-xs text-gray-400">Toute zone UNIMARC (001-999)</span>
            </div>
            <p className="text-xs text-gray-400">{totalNoticeFields} champ{totalNoticeFields !== 1 ? 's' : ''}</p>
          </div>
        </div>
      )}

      {/* Step 2: Champs exemplaire */}
      {format !== 'unimarc' && (
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-gray-700">Champs exemplaire</h2>
            <div className="flex gap-2">
              <button onClick={() => setSelectedExemplaire(new Set(exemplairFieldDefs.map(f => f.key)))} className="text-xs text-primary hover:underline">Tout cocher</button>
              <span className="text-gray-300">|</span>
              <button onClick={() => setSelectedExemplaire(new Set())} className="text-xs text-primary hover:underline">Tout décocher</button>
            </div>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {exemplairFieldDefs.map(f => (
              <label
                key={f.key}
                className={clsx(
                  'flex items-center gap-2 px-3 py-2 rounded-lg cursor-pointer transition-colors text-sm',
                  selectedExemplaire.has(f.key)
                    ? 'bg-primary/5 text-gray-900 border border-primary/20'
                    : 'bg-gray-50 text-gray-500 border border-transparent hover:bg-gray-100'
                )}
              >
                <input type="checkbox" className="sr-only"
                  checked={selectedExemplaire.has(f.key)}
                  onChange={() => toggleExemplaire(f.key)} />
                <div aria-hidden="true" className={clsx(
                  'w-4 h-4 rounded border flex items-center justify-center shrink-0',
                  selectedExemplaire.has(f.key) ? 'bg-primary border-primary' : 'border-gray-300 bg-white'
                )}>
                  {selectedExemplaire.has(f.key) && <Check size={10} className="text-white" />}
                </div>
                {f.label}
              </label>
            ))}
          </div>
          <p className="text-xs text-gray-400 mt-2">
            {totalExemplaireFields > 0
              ? `${totalExemplaireFields} champ${totalExemplaireFields !== 1 ? 's' : ''} : une ligne par exemplaire dans l'export`
              : "Aucun champ exemplaire selectionne : une ligne par notice"}
          </p>
        </div>
      )}

      {/* Step 3: Filtres (collapsible) */}
      <div className="bg-white rounded-xl border border-gray-200">
        <button
          onClick={() => setFiltersOpen(o => !o)}
          className="w-full flex items-center justify-between px-5 py-3 text-sm font-semibold text-gray-700 hover:bg-gray-50 rounded-xl transition-colors"
        >
          <span>Filtres (optionnel)</span>
          {filtersOpen ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </button>
        {filtersOpen && (
          <div className="px-5 pb-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor={`${uid}-1`} className="block text-xs font-medium text-gray-500 mb-1">Recherche textuelle</label>
              <input id={`${uid}-1`} type="text" value={search} onChange={e => setSearch(e.target.value)}
                placeholder="Mot-cle..."
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
            </div>
            <div>
              <label htmlFor={`${uid}-2`} className="block text-xs font-medium text-gray-500 mb-1">Type de document</label>
              <select id={`${uid}-2`} value={typeDoc} onChange={e => setTypeDoc(e.target.value)}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                <option value="">Tous</option>
                <option value="monographie">Monographie</option>
                <option value="dvd">DVD / Video</option>
                <option value="periodique">Periodique</option>
                <option value="numerique">Numerique</option>
                <option value="manuscrit">Manuscrit</option>
                <option value="carte">Carte</option>
              </select>
            </div>
            <div>
              <label htmlFor={`${uid}-3`} className="block text-xs font-medium text-gray-500 mb-1">Statut notice</label>
              <select id={`${uid}-3`} value={statut} onChange={e => setStatut(e.target.value)}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                <option value="">Tous</option>
                <option value="en_cours">En cours</option>
                <option value="valide">Valide</option>
              </select>
            </div>
            {sites.length > 0 && (
              <div>
                <label htmlFor={`${uid}-4`} className="block text-xs font-medium text-gray-500 mb-1">Site</label>
                <select id={`${uid}-4`} value={siteId} onChange={e => setSiteId(e.target.value)}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="">Tous les sites</option>
                  {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
                </select>
              </div>
            )}
            {noticePaniers.length > 0 && (
              <div>
                <label htmlFor={`${uid}-5`} className="block text-xs font-medium text-gray-500 mb-1">Panier</label>
                <select id={`${uid}-5`} value={panierId} onChange={e => setPanierId(e.target.value)}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                  <option value="">Aucun (tout exporter)</option>
                  {noticePaniers.map(p => (
                    <option key={p.id} value={p.id}>{p.nom} ({p.nb_items})</option>
                  ))}
                </select>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Step 4: Format */}
      <div className="bg-white rounded-xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Format d'export</h2>
        <div className="flex flex-wrap gap-3">
          <button onClick={() => setFormat('csv')}
            className={clsx('flex items-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-medium transition-colors',
              format === 'csv' ? 'border-primary bg-primary/5 text-primary' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
            <FileSpreadsheet size={16} /> CSV
          </button>
          <button onClick={() => setFormat('xlsx')}
            className={clsx('flex items-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-medium transition-colors',
              format === 'xlsx' ? 'border-primary bg-primary/5 text-primary' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
            <Table2 size={16} /> Tableur (.xlsx)
          </button>
          <button onClick={() => setFormat('xml')}
            className={clsx('flex items-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-medium transition-colors',
              format === 'xml' ? 'border-primary bg-primary/5 text-primary' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
            <FileCode2 size={16} /> XML
          </button>
          <button onClick={() => setFormat('pdf')}
            className={clsx('flex items-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-medium transition-colors',
              format === 'pdf' ? 'border-primary bg-primary/5 text-primary' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
            <FileText size={16} /> PDF (HTML imprimable)
          </button>
          <button onClick={() => setFormat('docx')}
            className={clsx('flex items-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-medium transition-colors',
              format === 'docx' ? 'border-primary bg-primary/5 text-primary' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
            <FileText size={16} /> Word (.docx)
          </button>
          <button onClick={() => setFormat('odt')}
            className={clsx('flex items-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-medium transition-colors',
              format === 'odt' ? 'border-primary bg-primary/5 text-primary' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
            <FileText size={16} /> OpenDocument (.odt)
          </button>
          <button onClick={() => setFormat('unimarc')}
            className={clsx('flex items-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-medium transition-colors',
              format === 'unimarc' ? 'border-primary bg-primary/5 text-primary' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
            <Database size={16} /> UNIMARC ISO 2709
          </button>
        </div>
        {format === 'csv' && (
          <p className="text-xs text-gray-400 mt-2">Séparateur point-virgule (;), encodage UTF-8 avec BOM pour la compatibilité avec Excel.</p>
        )}
        {format === 'xlsx' && (
          <p className="text-xs text-gray-400 mt-2">Classeur d'une feuille, ligne de titres en gras. Les valeurs numériques restent des nombres : sommes et tris s'appliquent sans reconversion.</p>
        )}
        {format === 'xml' && (
          <p className="text-xs text-gray-400 mt-2">Un élément par ligne, une balise par colonne. Les noms de balises suivent les clés techniques et ne changent pas quand un libellé est renommé.</p>
        )}
        {format === 'pdf' && (
          <p className="text-xs text-gray-400 mt-2">Génère un tableau HTML imprimable. Utilisez Ctrl+P pour imprimer ou enregistrer en PDF.</p>
        )}
        {(format === 'docx' || format === 'odt') && (
          <p className="text-xs text-gray-400 mt-2">Tableau à mettre en forme dans Word, LibreOffice Writer ou OnlyOffice. La police, la taille et le logo viennent du modèle « Bibliographie » des documents de gestion.</p>
        )}
        {format === 'unimarc' && (
          <p className="text-xs text-gray-400 mt-2">Export des zones UNIMARC au format ISO 2709 (.mrc), avec les exemplaires en zone 995 : les réglages du catalogue répartissent leurs données entre les sous-zones.</p>
        )}
      </div>

      {/* Step 5+6: Modeles + Export button */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {showSave ? (
            <div className="flex items-center gap-2">
              <input type="text" value={saveNom} onChange={e => setSaveNom(e.target.value)}
                placeholder="Nom du modele..." autoFocus onKeyDown={e => e.key === 'Enter' && saveModele()}
                className="border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 w-48" />
              <button onClick={saveModele} disabled={!saveNom.trim()}
                className="px-3 py-2 text-sm font-medium text-primary border border-primary/30 rounded-lg hover:bg-primary/5 disabled:opacity-40">
                Enregistrer
              </button>
              <button onClick={() => setShowSave(false)} className="text-xs text-gray-400 hover:text-gray-600">Annuler</button>
            </div>
          ) : (
            <button onClick={() => setShowSave(true)}
              className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-primary transition-colors">
              <Save size={14} /> Sauvegarder comme modele
            </button>
          )}
        </div>
        <button
          onClick={doExport}
          disabled={loading || (totalFields === 0 && format !== 'unimarc')}
          className={clsx(
            'flex items-center gap-2 px-8 py-3.5 rounded-xl text-base font-semibold transition-colors',
            loading || (totalFields === 0 && format !== 'unimarc')
              ? 'bg-gray-200 text-gray-400 cursor-not-allowed'
              : 'bg-primary text-white hover:bg-primary/90 shadow-sm'
          )}
        >
          {loading ? <Loader2 size={18} className="animate-spin" /> : <Download size={18} />}
          {loading ? 'Export en cours...' : 'Exporter'}
        </button>
      </div>

      {/* Exports automatiques programmés */}
      <div className="border-t border-gray-100 pt-6">
        <h2 className="text-sm font-semibold text-gray-700 mb-1">Exports automatiques programmés</h2>
        <p className="text-xs text-gray-400 mb-3">Un modèle d'export enregistré est rejoué automatiquement et envoyé par courriel à la fréquence choisie.</p>

        {modeles.length === 0 ? (
          <p className="text-xs text-gray-400">Enregistrez d'abord un modèle d'export ci-dessus pour pouvoir le programmer.</p>
        ) : (
          <div className="flex flex-wrap items-end gap-2 mb-4">
            <div>
              <label htmlFor={`${fieldUid}-1`} className="text-xs text-gray-500 block mb-1">Modèle</label>
              <select id={`${fieldUid}-1`} value={progModele} onChange={e => setProgModele(e.target.value)}
                className="border border-gray-200 rounded-lg px-2 py-2 text-sm bg-white">
                <option value="">Choisir…</option>
                {modeles.map(m => <option key={m.id} value={m.id}>{m.nom}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor={`${fieldUid}-2`} className="text-xs text-gray-500 block mb-1">Intitulé</label>
              <input id={`${fieldUid}-2`} value={progNom} onChange={e => setProgNom(e.target.value)} placeholder="Ex. Nouveautés du mois"
                className="border border-gray-200 rounded-lg px-3 py-2 text-sm w-44" />
            </div>
            <div>
              <label htmlFor={`${fieldUid}-3`} className="text-xs text-gray-500 block mb-1">Courriel destinataire</label>
              <input id={`${fieldUid}-3`} type="email" value={progEmail} onChange={e => setProgEmail(e.target.value)} placeholder="adresse@…"
                className="border border-gray-200 rounded-lg px-3 py-2 text-sm w-48" />
            </div>
            <div>
              <label htmlFor={`${fieldUid}-4`} className="text-xs text-gray-500 block mb-1">Fréquence</label>
              <select id={`${fieldUid}-4`} value={progFreq} onChange={e => setProgFreq(e.target.value)}
                className="border border-gray-200 rounded-lg px-2 py-2 text-sm bg-white">
                <option value="quotidien">Quotidien</option>
                <option value="hebdomadaire">Hebdomadaire (lundi)</option>
                <option value="mensuel">Mensuel (1er)</option>
              </select>
            </div>
            <button onClick={creerProg} disabled={!progModele || !progEmail.trim()}
              className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium bg-primary text-white rounded-lg disabled:opacity-40">
              <Plus size={14} /> Programmer
            </button>
          </div>
        )}

        {progs.length > 0 && (
          <div className="border border-gray-100 rounded-xl divide-y divide-gray-50">
            {progs.map(p => (
              <div key={p.id} className="px-4 py-2.5 flex items-center gap-3 text-sm">
                <span className={clsx('w-2 h-2 rounded-full shrink-0', p.actif ? 'bg-green-500' : 'bg-gray-300')} />
                <span className="font-medium text-gray-800">{p.nom}</span>
                <span className="text-xs text-gray-400">{p.modele_nom} · {p.frequence} · {p.email}</span>
                {p.derniere_erreur && <span className="text-xs text-red-500" title={p.derniere_erreur}>⚠ erreur</span>}
                {p.last_run && <span className="text-xs text-gray-400">dernier : {dateFr(p.last_run)}</span>}
                <div className="ml-auto flex items-center gap-2">
                  <button onClick={() => execProg(p.id)} className="text-xs text-primary hover:underline">Exécuter</button>
                  <button onClick={() => toggleProg(p.id)} className="text-xs text-gray-500 hover:underline">{p.actif ? 'Désactiver' : 'Activer'}</button>
                  <button onClick={() => supprProg(p.id)} className="text-gray-300 hover:text-red-500"><Trash2 size={14} /></button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
