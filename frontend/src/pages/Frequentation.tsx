import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { BarChart3, Users, Eye, Clock, MousePointer, Monitor, Smartphone, Tablet, Globe, TrendingUp } from 'lucide-react'
import { clsx } from 'clsx'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend,
} from 'recharts'
import { nombreFr } from '../lib/format'

const COLORS = ['#D2961F', '#2563eb', '#059669', '#d946ef', '#f97316', '#0891b2']

type Period = {
  label: string
  /** period used for the visits-over-time chart */
  chartPeriod: string
  /** date param for chart (day-by-day or month-by-month) */
  chartDate: string
  /** period used for KPI summary (must yield a single aggregated row) */
  summaryPeriod: string
  /** date param for summary */
  summaryDate: string
}

const currentYear = new Date().getFullYear()
const fmt = (d: Date) => d.toISOString().slice(0, 10)
const daysAgo = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return fmt(d) }
const today = fmt(new Date())

const PERIODS: Period[] = [
  { label: "Aujourd'hui",       chartPeriod: 'day',   chartDate: 'today',   summaryPeriod: 'day',   summaryDate: 'today' },
  { label: '7 derniers jours',  chartPeriod: 'day',   chartDate: 'last7',   summaryPeriod: 'range', summaryDate: `${daysAgo(6)},${today}` },
  { label: '30 derniers jours', chartPeriod: 'day',   chartDate: 'last30',  summaryPeriod: 'range', summaryDate: `${daysAgo(29)},${today}` },
  { label: 'Ce mois',           chartPeriod: 'day',   chartDate: 'today',   summaryPeriod: 'month', summaryDate: 'today' },
  { label: '12 derniers mois',  chartPeriod: 'month', chartDate: 'last12',  summaryPeriod: 'range', summaryDate: `${daysAgo(364)},${today}` },
  { label: String(currentYear),     chartPeriod: 'month', chartDate: `${currentYear}-01-01,${currentYear}-12-31`,     summaryPeriod: 'range', summaryDate: `${currentYear}-01-01,${currentYear}-12-31` },
  { label: String(currentYear - 1), chartPeriod: 'month', chartDate: `${currentYear-1}-01-01,${currentYear-1}-12-31`, summaryPeriod: 'range', summaryDate: `${currentYear-1}-01-01,${currentYear-1}-12-31` },
]

function KpiCard({ icon: Icon, label, value, sub }: { icon: any; label: string; value: string | number; sub?: string }) {
  return (
    <div className="bg-white rounded-2xl border border-gray-100 p-5">
      <div className="flex items-center gap-2 text-xs font-medium text-gray-400 uppercase tracking-wide mb-2">
        <Icon size={14} className="text-primary" /> {label}
      </div>
      <div className="text-2xl font-bold text-gray-900">{value}</div>
      {sub && <div className="text-xs text-gray-400 mt-1">{sub}</div>}
    </div>
  )
}

function fmtTime(secs: number) {
  if (secs < 60) return `${secs}s`
  const m = Math.floor(secs / 60)
  const s = secs % 60
  return `${m}min ${s}s`
}

const DEVICE_ICONS: Record<string, any> = { Desktop: Monitor, Smartphone: Smartphone, Tablet: Tablet }

export default function Frequentation() {
  const [sel, setSel] = useState(2) // 30 derniers jours

  const p = PERIODS[sel]

  const { data: configured } = useQuery({
    queryKey: ['matomo-configured'],
    queryFn: () => axios.get('/api/matomo/configured').then(r => r.data),
  })

  const { data: summary, isLoading } = useQuery({
    queryKey: ['matomo-summary', p.summaryPeriod, p.summaryDate],
    queryFn: () => axios.get('/api/matomo/summary', { params: { period: p.summaryPeriod, date: p.summaryDate } }).then(r => r.data),
    enabled: configured?.configured,
  })

  const { data: visitsRaw } = useQuery({
    queryKey: ['matomo-visits', p.chartPeriod, p.chartDate],
    queryFn: () => axios.get('/api/matomo/visits-over-time', { params: { period: p.chartPeriod, date: p.chartDate } }).then(r => r.data),
    enabled: configured?.configured,
  })

  const { data: pagesRaw } = useQuery({
    queryKey: ['matomo-pages', p.summaryPeriod, p.summaryDate],
    queryFn: () => axios.get('/api/matomo/pages', { params: { period: p.summaryPeriod, date: p.summaryDate, limit: 10 } }).then(r => r.data),
    enabled: configured?.configured,
  })

  const { data: devicesRaw } = useQuery({
    queryKey: ['matomo-devices', p.summaryPeriod, p.summaryDate],
    queryFn: () => axios.get('/api/matomo/devices', { params: { period: p.summaryPeriod, date: p.summaryDate } }).then(r => r.data),
    enabled: configured?.configured,
  })

  const { data: referrersRaw } = useQuery({
    queryKey: ['matomo-referrers', p.summaryPeriod, p.summaryDate],
    queryFn: () => axios.get('/api/matomo/referrers', { params: { period: p.summaryPeriod, date: p.summaryDate } }).then(r => r.data),
    enabled: configured?.configured,
  })

  // Formatter les données pour recharts
  const visitsSeries = visitsRaw && typeof visitsRaw === 'object' && !Array.isArray(visitsRaw)
    ? Object.entries(visitsRaw).map(([date, val]) => ({ date: date.slice(5), visites: val as number }))
    : []

  const pages = Array.isArray(pagesRaw)
    ? pagesRaw.map((p: any) => ({ url: p.label, visites: p.nb_visits ?? p.nb_hits ?? 0 }))
    : []

  const devices = Array.isArray(devicesRaw)
    ? devicesRaw.map((d: any) => ({ name: d.label, value: d.nb_visits }))
    : []

  const referrers = Array.isArray(referrersRaw)
    ? referrersRaw.map((r: any) => ({ name: r.label, value: r.nb_visits }))
    : []

  if (configured && !configured.configured) {
    return (
      <div className="p-8 max-w-4xl">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3 mb-4">
          <BarChart3 size={22} className="text-primary" /> Fréquentation du site
        </h1>
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 text-sm text-amber-700">
          Matomo n'est pas configuré. Renseignez <code>matomo_url</code>, <code>matomo_site_id</code> et <code>matomo_token</code> dans les paramètres.
        </div>
      </div>
    )
  }

  return (
    <div className="p-8 max-w-5xl space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-4">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <BarChart3 size={22} className="text-primary" /> Fréquentation du site
        </h1>
        <div className="flex gap-1">
          {PERIODS.map((pp, i) => (
            <button key={i} onClick={() => setSel(i)}
              className={clsx(
                'px-3 py-1.5 rounded-lg text-sm font-medium transition-colors',
                sel === i ? 'bg-primary text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
              )}>
              {pp.label}
            </button>
          ))}
        </div>
      </div>

      {/* KPIs */}
      {isLoading ? (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="bg-gray-100 rounded-2xl h-24 animate-pulse" />
          ))}
        </div>
      ) : summary && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <KpiCard icon={Users} label="Visiteurs uniques" value={summary.nb_uniq_visitors ?? 0} />
          <KpiCard icon={Eye} label="Visites" value={summary.nb_visits ?? 0} sub={`${summary.bounce_rate ?? ''} rebond`} />
          <KpiCard icon={MousePointer} label="Pages vues" value={summary.nb_actions ?? 0}
            sub={`${nombreFr(summary.nb_actions_per_visit ?? 0, 1)} par visite`} />
          <KpiCard icon={Clock} label="Durée moyenne" value={fmtTime(summary.avg_time_on_site ?? 0)} />
        </div>
      )}

      {/* Graphique évolution */}
      {visitsSeries.length > 1 && (
        <div className="bg-white rounded-2xl border border-gray-100 p-5">
          <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
            <TrendingUp size={15} className="text-primary" /> Évolution des visites
          </h2>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={visitsSeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="visites" fill="#D2961F" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-6">
        {/* Pages les plus vues */}
        {pages.length > 0 && (
          <div className="bg-white rounded-2xl border border-gray-100 p-5">
            <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
              <Eye size={15} className="text-primary" /> Pages les plus visitées
            </h2>
            <div className="space-y-1">
              {pages.slice(0, 10).map((p: any, i: number) => (
                <div key={i} className="flex items-center gap-3 py-1.5 border-b border-gray-50 last:border-0">
                  <span className="text-xs text-gray-300 w-5 text-right">{i + 1}</span>
                  <span className="text-sm text-gray-700 flex-1 truncate font-mono">{p.url}</span>
                  <span className="text-sm font-medium text-gray-900">{p.visites}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Appareils */}
        {devices.length > 0 && (
          <div className="bg-white rounded-2xl border border-gray-100 p-5">
            <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
              <Monitor size={15} className="text-primary" /> Appareils
            </h2>
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie data={devices} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={70} label={({ name, percent }) => `${name} ${((percent ?? 0) * 100).toFixed(0)}%`}>
                  {devices.map((_: any, i: number) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* Sources de trafic */}
        {referrers.length > 0 && (
          <div className="bg-white rounded-2xl border border-gray-100 p-5">
            <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
              <Globe size={15} className="text-primary" /> Sources de trafic
            </h2>
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie data={referrers} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={70} label={({ name, percent }) => `${name} ${((percent ?? 0) * 100).toFixed(0)}%`}>
                  {referrers.map((_: any, i: number) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  )
}
