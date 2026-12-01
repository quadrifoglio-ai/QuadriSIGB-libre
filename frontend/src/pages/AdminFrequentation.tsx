import { useState, useEffect, useMemo, useId } from 'react'
import { api } from '../lib/api'
import { clsx } from 'clsx'
import { Users, Save, Upload, ChevronLeft, ChevronRight, Check, RefreshCw, AlertCircle } from 'lucide-react'
import { notifier } from '../lib/dialogue'

interface Site { id: number; nom: string }
interface Entree { date: string; nb: number; notes: string | null }

const MOIS_LABELS = [
  'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
  'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre',
]
const JOURS_LABELS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim']

/** Format YYYY-MM-DD en heure locale (évite le décalage UTC qui ferait que
 *  le 1er avril local = 31 mars UTC). */
function isoLocal(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export default function AdminFrequentation() {
  const uid = useId()
  const now = new Date()
  const [siteId, setSiteId] = useState<number | null>(null)
  const [sites, setSites] = useState<Site[]>([])
  const [annee, setAnnee] = useState(now.getFullYear())
  const [mois, setMois] = useState(now.getMonth() + 1)
  const [entrees, setEntrees] = useState<Record<string, number | ''>>({})
  const [dirty, setDirty] = useState<Set<string>>(new Set())
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [csvOpen, setCsvOpen] = useState(false)
  const [csvText, setCsvText] = useState('')
  const [csvReport, setCsvReport] = useState<{ inserted: number; errors: string[] } | null>(null)

  useEffect(() => {
    api.get('/public/sites')
      .then(r => {
        const data = r.data
        const arr = Array.isArray(data) ? data : (data && typeof data === 'object' ? Object.values(data) : [])
        const s: Site[] = arr
          .filter((x: any) => x && typeof x === 'object' && x.id != null)
          .map((x: any) => ({ id: Number(x.id), nom: String(x.nom || `Site #${x.id}`) }))
        setSites(s)
        if (s.length > 0) setSiteId(prev => prev ?? s[0].id)
      })
      .catch(e => setLoadError(`Impossible de charger la liste des sites : ${e?.message || 'erreur réseau'}`))
  }, [])

  useEffect(() => {
    if (!siteId) return
    api.get('/frequentation', { params: { site_id: siteId, annee, mois } })
      .then(r => {
        const data = r.data
        const map: Record<string, number | ''> = {}
        if (Array.isArray(data)) {
          data.forEach((e: Entree) => {
            if (e && e.date && typeof e.nb === 'number') map[e.date] = e.nb
          })
        }
        setEntrees(map)
        setDirty(new Set())
      })
      .catch(() => setEntrees({}))
  }, [siteId, annee, mois])

  const days = useMemo(() => {
    const dim = new Date(annee, mois, 0).getDate()
    const first = new Date(annee, mois - 1, 1)
    const weekdayFirst = (first.getDay() + 6) % 7  // 0=lundi
    const list: (Date | null)[] = Array(weekdayFirst).fill(null)
    for (let d = 1; d <= dim; d++) list.push(new Date(annee, mois - 1, d))
    while (list.length % 7 !== 0) list.push(null)
    return list
  }, [annee, mois])

  const iso = isoLocal

  function setVal(d: Date, v: string) {
    const key = iso(d)
    setEntrees(e => ({ ...e, [key]: v === '' ? '' : parseInt(v) || 0 }))
    setDirty(s => new Set(s).add(key))
  }

  async function enregistrer() {
    if (!siteId || dirty.size === 0) return
    setSaving(true)
    try {
      const payload = {
        site_id: siteId,
        entrees: Array.from(dirty).map(k => ({
          date: k,
          nb: entrees[k] === '' ? 0 : Number(entrees[k] || 0),
        })).filter(e => e.nb >= 0),
      }
      await api.put('/frequentation', payload)
      setDirty(new Set())
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } catch (e: any) {
      notifier(e.response?.data?.detail || 'Erreur lors de l\'enregistrement', 'erreur')
    } finally { setSaving(false) }
  }

  async function importerCsv() {
    if (!siteId || !csvText.trim()) return
    setSaving(true)
    try {
      const r = await api.post('/frequentation/import-csv', null, {
        params: { site_id: siteId, contenu: csvText },
      })
      setCsvReport(r.data)
      // refresh
      const r2 = await api.get('/frequentation', { params: { site_id: siteId, annee, mois } })
      const map: Record<string, number | ''> = {}
      r2.data.forEach((e: Entree) => { map[e.date] = e.nb })
      setEntrees(map)
      setDirty(new Set())
    } catch (e: any) {
      notifier(e.response?.data?.detail || 'Erreur CSV', 'erreur')
    } finally { setSaving(false) }
  }

  function moisSuivant() {
    if (mois === 12) { setAnnee(annee + 1); setMois(1) }
    else setMois(mois + 1)
  }
  function moisPrecedent() {
    if (mois === 1) { setAnnee(annee - 1); setMois(12) }
    else setMois(mois - 1)
  }

  const totalMois = Object.values(entrees).reduce((s: number, v) => s + (Number(v) || 0), 0)
  const joursSaisis = Object.values(entrees).filter(v => v !== '' && Number(v) > 0).length

  return (
    <div className="p-8 max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Users size={22} className="text-primary" /> Comptage des entrées
        </h1>
        <p className="text-sm text-gray-400 mt-0.5">
          Nombre d'entrées physiques par jour et par site. Alimente le rapport mensuel et les futures analyses de fréquentation.
        </p>
      </div>

      {loadError && (
        <div className="p-4 bg-red-50 border border-red-100 rounded-xl text-sm text-red-700 flex items-start gap-2">
          <AlertCircle size={16} className="shrink-0 mt-0.5" /> {loadError}
        </div>
      )}

      {!loadError && sites.length === 0 && (
        <div className="p-4 bg-amber-50 border border-amber-100 rounded-xl text-sm text-amber-700 flex items-start gap-2">
          <AlertCircle size={16} className="shrink-0 mt-0.5" />
          Aucun site déclaré pour cette instance. Créez au moins un site dans Administration → Sites avant de pouvoir saisir des entrées.
        </div>
      )}

      <div className="bg-white rounded-2xl border border-gray-200 p-5 space-y-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-[200px]">
            <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Site</label>
            <select id={`${uid}-1`} value={siteId ?? ''}
              onChange={e => {
                const v = parseInt(e.target.value)
                setSiteId(Number.isNaN(v) ? null : v)
              }}
              disabled={sites.length === 0}
              className="input">
              {sites.length === 0 && <option value="">Aucun site disponible</option>}
              {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select>
          </div>
          <div className="flex items-center gap-1">
            <button onClick={moisPrecedent}
              className="p-2 rounded-lg border border-gray-200 hover:bg-gray-50">
              <ChevronLeft size={16} />
            </button>
            <div className="px-3 py-2 bg-gray-50 rounded-lg text-sm font-medium min-w-[140px] text-center">
              {MOIS_LABELS[mois - 1]} {annee}
            </div>
            <button onClick={moisSuivant}
              className="p-2 rounded-lg border border-gray-200 hover:bg-gray-50">
              <ChevronRight size={16} />
            </button>
          </div>
        </div>

        <div className="flex gap-3 text-xs text-gray-500">
          <span><strong>{totalMois.toLocaleString('fr-FR')}</strong> entrées cumulées sur le mois</span>
          <span>·</span>
          <span><strong>{joursSaisis}</strong> jour(s) saisi(s)</span>
        </div>
      </div>

      {/* Calendrier */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <div className="grid grid-cols-7 gap-2 mb-2">
          {JOURS_LABELS.map(j => (
            <div key={j} className="text-xs text-gray-400 text-center font-medium">{j}</div>
          ))}
        </div>
        <div className="grid grid-cols-7 gap-2">
          {days.map((d, i) => d ? (
            <div key={i} className={clsx(
              'border rounded-lg p-2',
              dirty.has(iso(d)) ? 'border-primary bg-primary/5' : 'border-gray-100'
            )}>
              <div className="text-xs text-gray-500 mb-1">{d.getDate()}</div>
              <input type="number" min="0"
                value={entrees[iso(d)] ?? ''}
                onChange={e => setVal(d, e.target.value)}
                placeholder=""
                className="w-full text-sm text-right border-0 bg-transparent focus:bg-white focus:ring-1 focus:ring-primary/40 rounded px-1 py-0.5" />
            </div>
          ) : (
            <div key={i} />
          ))}
        </div>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-3">
        <button onClick={enregistrer}
          disabled={saving || dirty.size === 0}
          className={clsx(
            'flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-semibold',
            saved ? 'bg-green-500 text-white' :
            dirty.size > 0 ? 'bg-primary text-white hover:bg-primary/90' :
            'bg-gray-100 text-gray-400 cursor-not-allowed'
          )}>
          {saving ? <RefreshCw size={14} className="animate-spin" /> :
           saved ? <Check size={14} /> : <Save size={14} />}
          {saved ? 'Enregistré !' : dirty.size > 0 ? `Enregistrer (${dirty.size})` : 'Enregistrer'}
        </button>
        <button onClick={() => { setCsvOpen(o => !o); setCsvReport(null) }}
          className="flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium border border-gray-200 text-gray-600 hover:bg-gray-50">
          <Upload size={14} /> Import CSV
        </button>
      </div>

      {/* Bloc CSV */}
      {csvOpen && (
        <div className="bg-white rounded-2xl border border-gray-200 p-5 space-y-3">
          <h3 className="text-sm font-semibold text-gray-800">Import CSV</h3>
          <p className="text-xs text-gray-500 leading-relaxed">
            Format attendu : deux colonnes séparées par <code>;</code> ou <code>,</code>.
            Première colonne = date (<code>YYYY-MM-DD</code> ou <code>JJ/MM/AAAA</code>), deuxième = nombre d'entrées.
            Ligne d'en-tête optionnelle. Les lignes illisibles sont signalées mais n'arrêtent pas l'import.
          </p>
          <textarea value={csvText} onChange={e => setCsvText(e.target.value)}
            rows={6}
            placeholder={'date;nb_entrees\n2026-04-01;243\n2026-04-02;189\n…'}
            className="input font-mono text-xs w-full" />
          <div className="flex items-center gap-3">
            <button onClick={importerCsv}
              disabled={saving || !csvText.trim()}
              className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium bg-primary text-white hover:bg-primary/90 disabled:bg-gray-100 disabled:text-gray-400">
              {saving ? <RefreshCw size={13} className="animate-spin" /> : <Upload size={13} />}
              Importer
            </button>
            {csvReport && (
              <div className="text-xs text-gray-600">
                <strong>{csvReport.inserted}</strong> ligne(s) importée(s)
                {csvReport.errors.length > 0 && (
                  <span className="text-red-600 ml-2">· {csvReport.errors.length} erreur(s)</span>
                )}
              </div>
            )}
          </div>
          {csvReport && csvReport.errors.length > 0 && (
            <ul className="text-xs text-red-700 bg-red-50 border border-red-100 rounded-lg p-3 space-y-0.5">
              {csvReport.errors.slice(0, 10).map((e, i) => <li key={i}>• {e}</li>)}
              {csvReport.errors.length > 10 && <li>… {csvReport.errors.length - 10} autre(s)</li>}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
