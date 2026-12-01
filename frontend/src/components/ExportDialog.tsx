import { useState, useEffect } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { demander, notifier, saisir } from '../lib/dialogue'
import { X, Download, Save, Trash2 } from 'lucide-react'

interface FieldDef { key: string; label: string; default?: boolean }

type FormatExport = 'csv' | 'xlsx' | 'xml' | 'pdf' | 'docx' | 'odt'

/** Formats servis par le moteur tabulaire, avec le type de contenu que le
 *  navigateur doit associer au fichier téléchargé. Le tableur conserve les
 *  nombres, le XML alimente une chaîne de traitement, le PDF s'ouvre pour être
 *  imprimé plutôt qu'enregistré. */
const FORMATS: { cle: FormatExport; libelle: string; mime: string }[] = [
  { cle: 'csv',  libelle: 'CSV',              mime: 'text/csv' },
  { cle: 'xlsx', libelle: 'Tableur (.xlsx)',  mime: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' },
  { cle: 'xml',  libelle: 'XML',              mime: 'application/xml' },
  { cle: 'pdf',  libelle: 'PDF (imprimable)', mime: 'text/html' },
  { cle: 'docx', libelle: 'Word (.docx)',     mime: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' },
  { cle: 'odt',  libelle: 'OpenDocument (.odt)', mime: 'application/vnd.oasis.opendocument.text' },
]

/** Dialog d'export CSV / tableur / XML / PDF partagé (exemplaires, usagers, prêts).
 *  Périmètre : lignes cochées → panier temporaire ; sinon → filtres de la recherche.
 *  S'appuie sur le moteur de modèles existant (`/api/export/{entité}`). */
export default function ExportDialog({ entity, label, panierType, selectedIds = [], filters = {}, onClose }: {
  entity: 'exemplaires' | 'usagers' | 'prets'
  label: string
  panierType: string
  selectedIds?: number[]
  filters?: Record<string, unknown>
  onClose: () => void
}) {
  const qc = useQueryClient()
  const { data: fieldDefs = [] } = useQuery<FieldDef[]>({
    queryKey: ['export-fields', entity],
    queryFn: () => axios.get(`/api/export/fields/${entity}`).then(r => r.data),
  })
  const { data: allModeles = [] } = useQuery<any[]>({
    queryKey: ['export-modeles'],
    queryFn: () => axios.get('/api/export/modeles').then(r => r.data),
  })
  const modeles = allModeles.filter(m => m.entity_type === entity)
  const [modeleId, setModeleId] = useState<string>('')
  const [cols, setCols] = useState<string[]>([])
  const [inited, setInited] = useState(false)
  const [format, setFormat] = useState<FormatExport>('csv')
  const [scope, setScope] = useState<'selection' | 'all'>(selectedIds.length ? 'selection' : 'all')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!inited && fieldDefs.length) {
      setCols(fieldDefs.filter(f => f.default).map(f => f.key))
      setInited(true)
    }
  }, [fieldDefs, inited])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const toggle = (k: string) => setCols(c => c.includes(k) ? c.filter(x => x !== k) : [...c, k])

  const applyModele = (m: any) => {
    if (Array.isArray(m.fields) && m.fields.length) setCols(m.fields)
    if (FORMATS.some(f => f.cle === m.format)) setFormat(m.format as FormatExport)
  }
  const saveModele = async () => {
    const nom = await saisir('Nom du modèle :')
    if (!nom?.trim()) return
    const partage = await demander("Partager ce modèle avec toute l'équipe ?\n\nConfirmer = partagé · Annuler = personnel")
    await axios.post('/api/export/modeles', { nom: nom.trim(), entity_type: entity, fields: cols, format, filters: {}, portee: partage ? 'partage' : 'perso' })
    qc.invalidateQueries({ queryKey: ['export-modeles'] })
  }
  const deleteModele = async () => {
    if (!modeleId || !await demander('Supprimer ce modèle ?')) return
    await axios.delete(`/api/export/modeles/${modeleId}`)
    setModeleId('')
    qc.invalidateQueries({ queryKey: ['export-modeles'] })
  }

  const run = async () => {
    if (!cols.length) return
    setBusy(true)
    let tmpId: number | null = null
    try {
      const body: Record<string, unknown> = { fields: cols, format }
      if (scope === 'selection' && selectedIds.length) {
        const res = await axios.post('/api/paniers', { nom: `__tmp_export_${Date.now()}`, type_entite: panierType })
        tmpId = res.data.id
        await axios.post(`/api/paniers/${tmpId}/items`, { item_ids: selectedIds })
        body.panier_id = tmpId
      } else {
        body.filters = filters
      }
      const resp = await axios.post(`/api/export/${entity}`, body, { responseType: 'blob' })
      const meta = FORMATS.find(f => f.cle === format)!
      const blob = new Blob([resp.data], { type: meta.mime })
      const url = URL.createObjectURL(blob)
      if (format === 'pdf') {
        // Le PDF est un tableau imprimable : il s'ouvre, il ne se télécharge pas.
        window.open(url, '_blank')
      } else {
        const a = document.createElement('a')
        a.href = url; a.download = `export_${entity}.${meta.cle}`; a.click()
      }
      setTimeout(() => URL.revokeObjectURL(url), 10000)
      onClose()
    } catch (e: any) {
      notifier(e?.response?.data?.detail || "Échec de l'export", 'erreur')
    } finally {
      if (tmpId) { try { await axios.delete(`/api/paniers/${tmpId}`) } catch { /* ignore */ } }
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div onClick={e => e.stopPropagation()} className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl max-h-[85vh] flex flex-col">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
          <h2 className="font-semibold text-gray-900">Exporter : {label}</h2>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-gray-100 text-gray-400"><X size={18} /></button>
        </div>
        <div className="p-6 overflow-y-auto space-y-4">
          <div className="flex gap-4 text-sm flex-wrap">
            {selectedIds.length > 0 && (
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="radio" checked={scope === 'selection'} onChange={() => setScope('selection')} />
                Sélection ({selectedIds.length} coché{selectedIds.length > 1 ? 's' : ''})
              </label>
            )}
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="radio" checked={scope === 'all'} onChange={() => setScope('all')} />
              Tous les résultats de la recherche
            </label>
          </div>
          <div className="flex items-center gap-2 text-sm">
            <span className="text-gray-500 shrink-0">Modèle :</span>
            <select value={modeleId}
              onChange={e => { setModeleId(e.target.value); const m = modeles.find(x => String(x.id) === e.target.value); if (m) applyModele(m) }}
              className="border border-gray-200 rounded-lg px-2 py-1.5 text-sm">
              <option value="">Colonnes ad hoc</option>
              {modeles.map(m => <option key={m.id} value={String(m.id)}>{m.nom}{m.portee === 'partage' ? ' (partagé)' : ''}</option>)}
            </select>
            {modeleId && modeles.find(m => String(m.id) === modeleId)?.owner && (
              <button onClick={deleteModele} title="Supprimer ce modèle" className="p-1.5 text-gray-400 hover:text-red-500"><Trash2 size={14} /></button>
            )}
            <button onClick={saveModele} title="Enregistrer la sélection de colonnes comme modèle"
              className="ml-auto flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50">
              <Save size={13} /> Enregistrer comme modèle
            </button>
          </div>
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Colonnes</span>
              <div className="text-xs">
                <button onClick={() => setCols(fieldDefs.map(f => f.key))} className="text-primary hover:underline mr-3">Tout</button>
                <button onClick={() => setCols(fieldDefs.filter(f => f.default).map(f => f.key))} className="text-gray-400 hover:underline">Défaut</button>
              </div>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-1.5">
              {fieldDefs.map(f => (
                <label key={f.key} className="flex items-center gap-2 text-sm cursor-pointer">
                  <input type="checkbox" checked={cols.includes(f.key)} onChange={() => toggle(f.key)} className="rounded" />
                  <span className="truncate" title={f.label}>{f.label}</span>
                </label>
              ))}
            </div>
          </div>
          <div className="flex items-center gap-4 text-sm">
            <span className="text-gray-500">Format :</span>
            {FORMATS.map(f => (
              <label key={f.cle} className="flex items-center gap-1.5 cursor-pointer">
                <input type="radio" name="format-export" checked={format === f.cle}
                  onChange={() => setFormat(f.cle)} /> {f.libelle}
              </label>
            ))}
          </div>
        </div>
        <div className="px-6 py-4 border-t border-gray-100 flex justify-end gap-2">
          <button onClick={onClose} className="px-4 py-2 rounded-lg text-sm text-gray-600 hover:bg-gray-100">Annuler</button>
          <button onClick={run} disabled={busy || !cols.length}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700 disabled:opacity-50">
            <Download size={14} /> {busy ? 'Export…' : `Exporter (${cols.length})`}
          </button>
        </div>
      </div>
    </div>
  )
}
