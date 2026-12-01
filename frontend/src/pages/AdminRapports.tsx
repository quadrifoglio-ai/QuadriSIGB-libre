import { useState, useEffect, useId } from 'react'
import { api } from '../lib/api'
import { FileText, Download, RefreshCw, Info } from 'lucide-react'
import { clsx } from 'clsx'

const MOIS_LABELS = [
  'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
  'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre',
]

interface Site { id: number; nom: string }

export default function AdminRapports() {
  const uid = useId()
  const now = new Date()
  const defaultMonth = now.getMonth() === 0 ? 12 : now.getMonth()
  const defaultYear = now.getMonth() === 0 ? now.getFullYear() - 1 : now.getFullYear()

  const [annee, setAnnee] = useState(defaultYear)
  const [mois, setMois] = useState(defaultMonth)
  const [siteId, setSiteId] = useState<number | 'reseau'>('reseau')
  const [sites, setSites] = useState<Site[]>([])
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    api.get('/public/sites').then(r => {
      const arr = Array.isArray(r.data) ? r.data : Object.values(r.data)
      setSites(arr.map((s: any) => ({ id: s.id, nom: s.nom })))
    }).catch(() => setSites([]))
  }, [])

  // Années possibles : 5 dernières années
  const yearsAvailable = Array.from({ length: 6 }, (_, i) => now.getFullYear() - i)

  async function telecharger() {
    setErr(null); setLoading(true)
    try {
      const params: any = { annee, mois }
      if (siteId !== 'reseau') params.site_id = siteId
      const r = await api.get('/rapports/mensuel', {
        params,
        responseType: 'blob',
      })
      const blob = new Blob([r.data], { type: 'application/pdf' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      const scopeSuffix = siteId === 'reseau' ? 'reseau' : `site${siteId}`
      a.download = `rapport-mensuel-${annee}-${String(mois).padStart(2, '0')}-${scopeSuffix}.pdf`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    } catch (e: any) {
      // e.response.data est un Blob si l'API a répondu en erreur, on essaie de le lire
      if (e.response?.data instanceof Blob) {
        try {
          const text = await e.response.data.text()
          const parsed = JSON.parse(text)
          setErr(parsed.detail || 'Erreur lors de la génération du rapport')
        } catch {
          setErr('Erreur lors de la génération du rapport')
        }
      } else {
        setErr(e.response?.data?.detail || 'Erreur lors de la génération du rapport')
      }
    } finally { setLoading(false) }
  }

  return (
    <div className="p-8 max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <FileText size={22} className="text-primary" /> Rapports statistiques mensuels
        </h1>
        <p className="text-sm text-gray-400 mt-0.5">
          Document PDF exportable : chiffres bruts, ventilation fine par section et type de document, comparaison avec l'année précédente, évolution sur 12 mois.
        </p>
      </div>

      <section className="bg-white rounded-2xl border border-gray-200 p-6 space-y-4">
        <h2 className="text-sm font-semibold text-gray-800">Choisir la période</h2>

        <div>
          <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Périmètre</label>
          <select id={`${uid}-1`} value={siteId === 'reseau' ? 'reseau' : String(siteId)}
            onChange={e => setSiteId(e.target.value === 'reseau' ? 'reseau' : parseInt(e.target.value))}
            className="input">
            <option value="reseau">Réseau complet (consolidé)</option>
            {sites.map(s => (
              <option key={s.id} value={s.id}>{s.nom}</option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-600 block mb-1">Mois</label>
            <select id={`${uid}-2`} value={mois} onChange={e => setMois(parseInt(e.target.value))}
              className="input">
              {MOIS_LABELS.map((label, i) => (
                <option key={i} value={i + 1}>{label}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-600 block mb-1">Année</label>
            <select id={`${uid}-3`} value={annee} onChange={e => setAnnee(parseInt(e.target.value))}
              className="input">
              {yearsAvailable.map(y => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>
          </div>
        </div>

        <button onClick={telecharger} disabled={loading}
          className={clsx(
            'flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-semibold transition-all',
            loading ? 'bg-gray-300 text-gray-500 cursor-wait' : 'bg-primary text-white hover:bg-primary/90'
          )}>
          {loading ? <RefreshCw size={15} className="animate-spin" /> : <Download size={15} />}
          {loading ? 'Génération en cours…' : `Télécharger le rapport ${MOIS_LABELS[mois - 1]} ${annee}${siteId === 'reseau' ? ' (réseau)' : ` (${sites.find(s => s.id === siteId)?.nom || 'site'})`}`}
        </button>

        {err && (
          <div className="p-3 bg-red-50 text-red-700 text-sm rounded-lg border border-red-100">
            {err}
          </div>
        )}
      </section>

      <section className="bg-white rounded-2xl border border-gray-200 p-6 space-y-3">
        <h2 className="text-sm font-semibold text-gray-800 flex items-center gap-2">
          <Info size={13} className="text-primary" /> Contenu du rapport
        </h2>
        <ul className="text-sm text-gray-600 space-y-1.5 leading-relaxed">
          <li><strong>Chiffres-clés</strong> du mois (prêts, retours, inscriptions, réservations) avec variation par rapport au même mois de l'année précédente</li>
          <li><strong>Chiffre du mois</strong> détecté automatiquement (indicateur avec le plus gros écart vs N-1)</li>
          <li><strong>Ventilation par section</strong> et <strong>par type de document</strong> : les bibs aiment savoir combien ont été charriés de bouquins, c'est légitime</li>
          <li><strong>Ventilation par site</strong> si le réseau en compte plusieurs</li>
          <li><strong>Graphique d'évolution</strong> sur 12 mois glissants (prêts et retours)</li>
          <li><strong>Couleurs du client</strong> : le PDF reprend la couleur primaire définie dans la personnalisation graphique</li>
        </ul>
      </section>
    </div>
  )
}
