import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { clsx } from 'clsx'
import { Calculator, TrendingUp, TrendingDown, Minus, BarChart3, RefreshCw, Info, Sparkles } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort, type Accesseurs } from '../hooks/useSort'
import { nombreFr } from '../lib/format'
import { notifier } from '../lib/dialogue'

interface ErlangResult {
  c: number
  rho: number | null
  p_wait_gt_0: number
  p_wait_gt_seuil: number
  attente_moyenne_j: number | null
  stable: boolean
}

interface Reco {
  c_recommande: number
  c_actuel: number | null
  seuil_pct: number
  seuil_jours: number
  lambda_per_day: number
  lambda_per_month: number
  mu_per_day: number
  duree_moyenne_jours: number
  verdict: 'sous_dote' | 'correct' | 'sur_dote' | 'instable'
  results: ErlangResult[]
}

interface AuditItem {
  notice_id: number
  titre: string
  type_doc: string
  nb_prets_window: number
  c_actuel: number
  c_recommande: number
  verdict: string
  lambda_per_month: number
  p_wait_gt_seuil_actuel: number
}

interface AuditResponse {
  seuil_pct: number
  seuil_jours: number
  window_months: number
  counts: Record<string, number>
  items: AuditItem[]
}

const VERDICT_META: Record<string, { label: string; bg: string; text: string; icon: any }> = {
  sous_dote: { label: 'Sous-doté',  bg: 'bg-red-50',     text: 'text-red-700',    icon: TrendingUp },
  sur_dote:  { label: 'Sur-doté',   bg: 'bg-blue-50',    text: 'text-blue-700',   icon: TrendingDown },
  correct:   { label: 'Correct',    bg: 'bg-green-50',   text: 'text-green-700',  icon: Minus },
  instable:  { label: 'Saturé',     bg: 'bg-orange-50',  text: 'text-orange-700', icon: TrendingUp },
}

function VerdictBadge({ verdict }: { verdict: string }) {
  const m = VERDICT_META[verdict] || VERDICT_META.correct
  const Icon = m.icon
  return (
    <span className={clsx('inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium', m.bg, m.text)}>
      <Icon size={11} /> {m.label}
    </span>
  )
}

export default function AdminPilotageFonds() {
  return (
    <div className="p-8 max-w-5xl space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <BarChart3 size={22} className="text-primary" /> Pilotage du fonds
        </h1>
        <p className="text-sm text-gray-400 mt-0.5">
          Dimensionnement des exemplaires par théorie des files d'attente (Erlang-C)
        </p>
      </div>

      <Simulator />
      <Audit />
      <PressionReservations />
    </div>
  )
}

// ── Simulateur libre ────────────────────────────────────────────────────────

function Simulator() {
  const [lambdaPerMonth, setLambdaPerMonth] = useState('3')
  const [typeDoc, setTypeDoc] = useState('')
  const [dureeMoyenne, setDureeMoyenne] = useState('')
  const [seuilPct, setSeuilPct] = useState('10')
  const [seuilJours, setSeuilJours] = useState('7')
  const [cActuel, setCActuel] = useState('')
  const [reco, setReco] = useState<Reco | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  async function simuler() {
    setErr(null); setLoading(true)
    try {
      const body: any = {
        lambda_per_month: parseFloat(lambdaPerMonth),
        seuil_pct: parseFloat(seuilPct) / 100,
        seuil_jours: parseFloat(seuilJours),
      }
      if (typeDoc) body.type_doc = typeDoc
      if (dureeMoyenne) body.duree_moyenne_jours = parseFloat(dureeMoyenne)
      if (cActuel) body.c_actuel = parseInt(cActuel)
      const r = await api.post('/pilotage-fonds/simuler', body)
      setReco(r.data)
    } catch (e: any) {
      setErr(e.response?.data?.detail || 'Erreur de simulation')
    } finally { setLoading(false) }
  }

  return (
    <section className="bg-white rounded-2xl border border-gray-200 p-6">
      <h2 className="text-base font-semibold text-gray-800 flex items-center gap-2 mb-1">
        <Calculator size={15} className="text-primary" /> Simulateur de dimensionnement
      </h2>
      <p className="text-xs text-gray-500 mb-5">
        Estimez le nombre d'exemplaires à acquérir pour un titre, en fonction de la demande anticipée et du seuil d'attente acceptable.
      </p>

      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-4">
        <Field label="Emprunts par mois (anticipés)" hint="λ mensuel">
          <input type="number" min="0.1" step="0.1" value={lambdaPerMonth}
            onChange={e => setLambdaPerMonth(e.target.value)} className="input" />
        </Field>
        <Field label="Type de document" hint="Pour déduire la durée de prêt (sinon moyenne globale)">
          <input type="text" value={typeDoc} placeholder="ex : BD, roman, DVD"
            onChange={e => setTypeDoc(e.target.value)} className="input" />
        </Field>
        <Field label="Durée moyenne de prêt" hint="Jours (optionnel, override manuel)">
          <input type="number" min="1" step="1" value={dureeMoyenne} placeholder="ex : 21"
            onChange={e => setDureeMoyenne(e.target.value)} className="input" />
        </Field>
        <Field label="% demandes qui peuvent attendre" hint="Seuil d'acceptation">
          <input type="number" min="1" max="50" step="1" value={seuilPct}
            onChange={e => setSeuilPct(e.target.value)} className="input" />
        </Field>
        <Field label="Au-delà de combien de jours" hint="Seuil de temps acceptable">
          <input type="number" min="1" step="1" value={seuilJours}
            onChange={e => setSeuilJours(e.target.value)} className="input" />
        </Field>
        <Field label="Nombre d'exemplaires actuels" hint="Optionnel, pour comparaison">
          <input type="number" min="0" step="1" value={cActuel}
            onChange={e => setCActuel(e.target.value)} className="input" />
        </Field>
      </div>

      <button onClick={simuler} disabled={loading}
        className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium">
        {loading ? <RefreshCw size={14} className="animate-spin" /> : <Sparkles size={14} />}
        Calculer
      </button>

      {err && <div className="mt-4 p-3 bg-red-50 text-red-700 text-sm rounded-lg">{err}</div>}

      {reco && <RecoCard reco={reco} />}
    </section>
  )
}

function RecoCard({ reco }: { reco: Reco }) {
  return (
    <div className="mt-6 space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
        <KPI label="Recommandation" value={`${reco.c_recommande} ex.`} highlight />
        <KPI label="Taux d'emprunts" value={`${nombreFr(reco.lambda_per_month, 1)}/mois`} />
        <KPI label="Durée moyenne prêt" value={`${reco.duree_moyenne_jours.toFixed(0)} j`} />
        <KPI label="Seuil visé" value={`< ${(reco.seuil_pct * 100).toFixed(0)}% attente > ${reco.seuil_jours} j`} />
      </div>

      {reco.c_actuel !== null && reco.c_actuel !== undefined && (
        <div className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg text-sm">
          <span className="text-gray-600">Actuellement {reco.c_actuel} exemplaire(s) →</span>
          <VerdictBadge verdict={reco.verdict} />
          {reco.verdict === 'sous_dote' && (
            <span className="text-xs text-gray-500 ml-auto">
              Ajouter {reco.c_recommande - reco.c_actuel} exemplaire(s) pour atteindre la cible
            </span>
          )}
        </div>
      )}

      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-gray-50 border-b">
              <th className="px-3 py-2 text-left text-xs font-semibold text-gray-500 uppercase">Exemplaires</th>
              <th className="px-3 py-2 text-left text-xs font-semibold text-gray-500 uppercase">Utilisation ρ</th>
              <th className="px-3 py-2 text-left text-xs font-semibold text-gray-500 uppercase">% avec attente</th>
              <th className="px-3 py-2 text-left text-xs font-semibold text-gray-500 uppercase">% attendent &gt; seuil</th>
              <th className="px-3 py-2 text-left text-xs font-semibold text-gray-500 uppercase">Attente moyenne</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {reco.results.map(r => (
              <tr key={r.c} className={clsx(r.c === reco.c_recommande && 'bg-primary/5 font-semibold')}>
                <td className="px-3 py-2">{r.c} {r.c === reco.c_recommande && <span className="ml-1 text-xs text-primary">← recommandé</span>}</td>
                <td className="px-3 py-2">
                  {r.stable ? (
                    <span className={clsx('px-1.5 py-0.5 rounded text-xs',
                      (r.rho || 0) > 0.85 ? 'bg-orange-100 text-orange-700' :
                      (r.rho || 0) > 0.7  ? 'bg-amber-100 text-amber-700' :
                                            'bg-green-100 text-green-700')}>
                      {((r.rho || 0) * 100).toFixed(0)}%
                    </span>
                  ) : (
                    <span className="text-xs text-red-600">instable</span>
                  )}
                </td>
                <td className="px-3 py-2">{r.stable ? `${nombreFr(r.p_wait_gt_0 * 100, 1)}%` : ''}</td>
                <td className="px-3 py-2">{r.stable ? `${nombreFr(r.p_wait_gt_seuil * 100, 1)}%` : ''}</td>
                <td className="px-3 py-2">{r.stable && r.attente_moyenne_j !== null ? `${nombreFr(r.attente_moyenne_j, 1)} j` : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex items-start gap-2 text-xs text-gray-500">
        <Info size={12} className="mt-0.5 shrink-0" />
        <p>
          Calcul Erlang-C (file M/M/c). Hypothèses : arrivées poissoniennes au taux λ indépendantes,
          durées de prêt exponentielles. Approximation réaliste pour un comportement agrégé sur plusieurs semaines.
          Les pics saisonniers sur un titre précis peuvent produire des situations plus tendues que la moyenne.
        </p>
      </div>
    </div>
  )
}

// ── Audit global ────────────────────────────────────────────────────────────

function Audit() {
  const [data, setData] = useState<AuditResponse | null>(null)
  const [verdict, setVerdict] = useState('sous_dote')
  const [loading, setLoading] = useState(false)
  const [seuilPct, setSeuilPct] = useState(10)
  const [seuilJours, setSeuilJours] = useState(7)
  const [minPrets, setMinPrets] = useState(3)

  async function load() {
    setLoading(true)
    try {
      const r = await api.get('/pilotage-fonds/audit', { params: {
        seuil_pct: seuilPct / 100,
        seuil_jours: seuilJours,
        min_prets: minPrets,
        verdict: verdict || undefined,
        limit: 100,
      }})
      setData(r.data)
    } catch (e: any) {
      notifier(e.response?.data?.detail || 'Erreur de chargement', 'erreur')
    } finally { setLoading(false) }
  }

  useEffect(() => { load() }, [verdict])

  const { sorted: auditSorted, sort: auditSort, toggle: auditSortBy } = useSort<AuditItem>(data?.items ?? [])

  return (
    <section className="bg-white rounded-2xl border border-gray-200 p-6">
      <h2 className="text-base font-semibold text-gray-800 flex items-center gap-2 mb-1">
        <BarChart3 size={15} className="text-primary" /> Audit du fonds
      </h2>
      <p className="text-xs text-gray-500 mb-5">
        Titres dont la dotation en exemplaires s'écarte significativement de la recommandation Erlang-C, sur la base de la demande observée ces 6 derniers mois.
      </p>

      <div className="flex flex-wrap gap-3 mb-4">
        <Field label="Filtrer">
          <select value={verdict} onChange={e => setVerdict(e.target.value)} className="input">
            <option value="sous_dote">Sous-dotés (à compléter)</option>
            <option value="sur_dote">Sur-dotés (dormants)</option>
            <option value="correct">Correctement dotés</option>
            <option value="">Tous</option>
          </select>
        </Field>
        <Field label="Seuil % attente">
          <input type="number" min="1" max="50" value={seuilPct}
            onChange={e => setSeuilPct(parseInt(e.target.value) || 10)}
            className="input w-20" />
        </Field>
        <Field label="Seuil jours">
          <input type="number" min="1" value={seuilJours}
            onChange={e => setSeuilJours(parseInt(e.target.value) || 7)}
            className="input w-20" />
        </Field>
        <Field label="Min emprunts (6m)">
          <input type="number" min="1" value={minPrets}
            onChange={e => setMinPrets(parseInt(e.target.value) || 3)}
            className="input w-20" />
        </Field>
        <div className="self-end">
          <button onClick={load} disabled={loading}
            className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium">
            {loading ? <RefreshCw size={14} className="animate-spin" /> : <RefreshCw size={14} />}
            Recalculer
          </button>
        </div>
      </div>

      {data && (
        <>
          <div className="flex gap-4 mb-4 text-sm">
            <span className="text-gray-500">Répartition :</span>
            {Object.entries(data.counts).map(([v, n]) => (
              <span key={v} className="flex items-center gap-1">
                <VerdictBadge verdict={v} />
                <span className="text-gray-600">{n}</span>
              </span>
            ))}
          </div>

          {data.items.length === 0 ? (
            <div className="text-center text-gray-400 py-8 text-sm">
              Aucun titre correspondant aux critères.
            </div>
          ) : (
            <div className="border border-gray-200 rounded-xl overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 border-b">
                    <SortHeader label="Titre" sortKey="titre" sort={auditSort} onSort={auditSortBy} className="px-3 py-2 text-left text-xs font-semibold text-gray-500 uppercase" />
                    <SortHeader label="Type" sortKey="type_doc" sort={auditSort} onSort={auditSortBy} className="px-3 py-2 text-left text-xs font-semibold text-gray-500 uppercase" />
                    <SortHeader label="Emprunts/mois" sortKey="lambda_per_month" sort={auditSort} onSort={auditSortBy} className="px-3 py-2 text-center text-xs font-semibold text-gray-500 uppercase" />
                    <SortHeader label="Actuel" sortKey="c_actuel" sort={auditSort} onSort={auditSortBy} className="px-3 py-2 text-center text-xs font-semibold text-gray-500 uppercase" />
                    <SortHeader label="Reco" sortKey="c_recommande" sort={auditSort} onSort={auditSortBy} className="px-3 py-2 text-center text-xs font-semibold text-gray-500 uppercase" />
                    <SortHeader label="% wait > seuil" sortKey="p_wait_gt_seuil_actuel" sort={auditSort} onSort={auditSortBy} className="px-3 py-2 text-center text-xs font-semibold text-gray-500 uppercase" />
                    <SortHeader label="Verdict" sortKey="verdict" sort={auditSort} onSort={auditSortBy} className="px-3 py-2 text-left text-xs font-semibold text-gray-500 uppercase" />
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {auditSorted.map(it => (
                    <tr key={it.notice_id} className="hover:bg-gray-50">
                      <td className="px-3 py-2">
                        <Link to={`/catalogue/${it.notice_id}`} className="hover:text-primary">
                          {it.titre}
                        </Link>
                      </td>
                      <td className="px-3 py-2 text-xs text-gray-500">{it.type_doc || ''}</td>
                      <td className="px-3 py-2 text-center">{nombreFr(it.lambda_per_month, 1)}</td>
                      <td className="px-3 py-2 text-center">{it.c_actuel}</td>
                      <td className="px-3 py-2 text-center font-semibold">{it.c_recommande}</td>
                      <td className="px-3 py-2 text-center">{(it.p_wait_gt_seuil_actuel * 100).toFixed(0)}%</td>
                      <td className="px-3 py-2"><VerdictBadge verdict={it.verdict} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  )
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block">
        <span className="text-xs font-medium text-gray-600 block mb-1">
          {label}{hint && <span className="text-gray-400 font-normal ml-1"> : {hint}</span>}
        </span>
        {children}
      </label>
    </div>
  )
}

function KPI({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className={clsx('rounded-xl border p-4',
      highlight ? 'bg-primary/5 border-primary/30' : 'bg-white border-gray-200'
    )}>
      <div className="text-xs text-gray-500 mb-1">{label}</div>
      <div className={clsx('text-xl font-bold', highlight ? 'text-primary' : 'text-gray-800')}>{value}</div>
    </div>
  )
}


// ── Documents sous forte pression de réservations ────────────────────────────
/** La colonne Titre affiche le titre suivi de l'auteur. */
const ACCESSEURS_PRESSION: Accesseurs<any> = {
  titre_auteur: (it: any) => [it.titre, it.auteur].filter(Boolean).join(' '),
  // Une pression absente signale une demande sans aucune offre : c'est le cas le
  // plus tendu, pas une donnée manquante. On la classe donc au-dessus de toutes
  // les pressions chiffrées au lieu de la laisser tomber en fin de liste.
  pression: (it: any) => (it.pression == null ? Number.MAX_SAFE_INTEGER : it.pression),
}

function PressionReservations() {
  const [items, setItems] = useState<any[]>([])
  const [minRes, setMinRes] = useState(2)
  const [loading, setLoading] = useState(false)
  const { sorted, sort, toggle: sortBy } = useSort<any>(items, 'pression', 'desc', ACCESSEURS_PRESSION)
  async function load() {
    setLoading(true)
    try {
      const r = await api.get('/pilotage-fonds/pression-reservations', { params: { min_reservations: minRes, limit: 200 } })
      setItems(r.data.items || [])
    } finally { setLoading(false) }
  }
  useEffect(() => { load() }, [])
  return (
    <section className="bg-white rounded-2xl border border-gray-100 p-6">
      <h2 className="text-base font-semibold text-gray-800 flex items-center gap-2 mb-1">
        <TrendingUp size={16} className="text-primary" /> Documents sous forte pression de réservations
      </h2>
      <p className="text-sm text-gray-400 mb-4">Liste de travail des titres dont la file de réservations est la plus tendue (réservations actives rapportées aux exemplaires réservables). À examiner pour un éventuel achat ; le dimensionnement Erlang-C ci-dessus chiffre le nombre d'exemplaires.</p>
      <div className="flex items-end gap-3 mb-4">
        <label className="text-sm text-gray-600">Au moins
          <input type="number" min={1} value={minRes} onChange={e => setMinRes(parseInt(e.target.value) || 1)}
            className="ml-2 w-16 border border-gray-200 rounded-lg px-2 py-1 text-sm" /> réservation(s)
        </label>
        <button onClick={load} className="px-3 py-1.5 rounded-lg bg-primary text-white text-sm font-medium flex items-center gap-1.5">
          <RefreshCw size={13} /> Actualiser
        </button>
      </div>
      {loading ? (
        <p className="text-sm text-gray-400">Chargement…</p>
      ) : items.length === 0 ? (
        <p className="text-sm text-gray-400">Aucun document au-dessus de ce seuil.</p>
      ) : (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-gray-400 border-b border-gray-100 select-none">
              <SortHeader label="Titre" sortKey="titre_auteur" sort={sort} onSort={sortBy} className="px-3 py-2" />
              <SortHeader label="Type" sortKey="type_doc" sort={sort} onSort={sortBy} className="px-3 py-2" />
              <SortHeader label="Réservations" sortKey="nb_reservations" sort={sort} onSort={sortBy} className="px-3 py-2 text-right" />
              <SortHeader label="Exemplaires" sortKey="nb_exemplaires" sort={sort} onSort={sortBy} className="px-3 py-2 text-right" />
              <SortHeader label="Réservables" sortKey="nb_reservables" sort={sort} onSort={sortBy} className="px-3 py-2 text-right" />
              <SortHeader label="Pression" sortKey="pression" sort={sort} onSort={sortBy} className="px-3 py-2 text-right" />
              <th></th>
            </tr>
          </thead>
          <tbody>
            {sorted.map(it => (
              <tr key={it.notice_id} className="border-b border-gray-50">
                <td className="px-3 py-2"><span className="font-medium text-gray-800">{it.titre}</span>{it.auteur ? <span className="text-gray-400"> : {it.auteur}</span> : null}</td>
                <td className="px-3 py-2 text-gray-500">{it.type_doc || ''}</td>
                <td className="px-3 py-2 text-right font-medium">{it.nb_reservations}</td>
                <td className="px-3 py-2 text-right">{it.nb_exemplaires}</td>
                <td className="px-3 py-2 text-right">{it.nb_reservables}</td>
                <td className="px-3 py-2 text-right">
                  {it.pression === null
                    ? <span className="text-red-600 font-semibold" title="Aucun exemplaire réservable">demande sans offre</span>
                    : <span className={clsx('font-semibold', it.pression >= 3 ? 'text-red-600' : it.pression >= 1.5 ? 'text-orange-600' : 'text-gray-700')}>{it.pression}</span>}
                </td>
                <td className="px-3 py-2 text-right"><Link to={`/notices/${it.notice_id}`} className="text-primary text-xs hover:underline">Voir la notice</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
