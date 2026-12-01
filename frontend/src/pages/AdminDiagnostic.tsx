import { useState, useEffect, useRef, useCallback } from 'react'
import { Activity, RefreshCw, Copy, Check, Server, HardDrive, MemoryStick, Database, Search, Wifi, Mail, Clock, CheckCircle2, XCircle, AlertTriangle, Loader2, Wrench, Shield, Sparkles } from 'lucide-react'
import axios from 'axios'
import { api } from '../lib/api'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { dateHeureFr } from '../lib/format'
import { demander } from '../lib/dialogue'

interface TableInfo { name: string; rows: number; size_mb: number }
interface IndexInfo { name: string; documents: number; size_mb: number }

interface DiagData {
  timestamp: string
  system: { hostname?: string; uptime?: string; os?: string; python_version?: string; error?: string }
  disk: { total_gb?: number; used_gb?: number; free_gb?: number; percent_used?: number; uploads_size_mb?: number; error?: string }
  memory: { total_gb?: number; used_gb?: number; available_gb?: number; percent_used?: number; error?: string }
  database: { status?: string; version?: string; size_mb?: number; tables_count?: number; biggest_tables?: TableInfo[]; response_time_ms?: number; error?: string }
  meilisearch: { status?: string; version?: string; indexes?: IndexInfo[]; response_time_ms?: number; error?: string }
  api: { version?: string; uptime?: string; response_time_ms?: number; error?: string }
  sip2: { status?: string; response_time_ms?: number; error?: string }
  smtp: { status?: string; host?: string; response_time_ms?: number; error?: string }
  // Exposé par diagnostic_router : _docker_available() → les actions de maintenance
  // (redémarrage API, réindexation…) ne sont proposées que si Docker est disponible.
}

function StatusBadge({ status }: { status?: string }) {
  if (!status) return null
  if (status === 'ok') return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-700">
      <CheckCircle2 size={12} /> OK
    </span>
  )
  if (status === 'non configure') return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-gray-100 text-gray-500">
      Non configure
    </span>
  )
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-red-100 text-red-700">
      <XCircle size={12} /> Erreur
    </span>
  )
}

function ProgressBar({ percent, thresholds }: { percent: number; thresholds?: [number, number] }) {
  const [warn, crit] = thresholds || [70, 85]
  const color = percent >= crit ? 'bg-red-500' : percent >= warn ? 'bg-amber-500' : 'bg-emerald-500'
  const bgColor = percent >= crit ? 'bg-red-100' : percent >= warn ? 'bg-amber-100' : 'bg-emerald-100'
  return (
    <div className={`w-full h-2.5 rounded-full ${bgColor}`}>
      <div className={`h-2.5 rounded-full transition-all ${color}`} style={{ width: `${Math.min(percent, 100)}%` }} />
    </div>
  )
}

function StatLine({ label, value, unit }: { label: string; value?: string | number; unit?: string }) {
  return (
    <div className="flex justify-between text-sm py-1">
      <span className="text-gray-500">{label}</span>
      <span className="font-medium text-gray-800">{value ?? ''}{unit ? ` ${unit}` : ''}</span>
    </div>
  )
}

function Card({ title, icon: Icon, children, className }: { title: string; icon: any; children: React.ReactNode; className?: string }) {
  return (
    <div className={`bg-white rounded-2xl border border-gray-200 p-5 ${className || ''}`}>
      <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
        <Icon size={15} className="text-primary" /> {title}
      </h2>
      {children}
    </div>
  )
}

function formatDiagText(d: DiagData): string {
  const ts = new Date(d.timestamp).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
  const lines: string[] = []
  lines.push(`=== Diagnostic QuadriSIGB : ${ts} ===`)
  lines.push('')

  if (d.system && !d.system.error) {
    lines.push(`Systeme: ${d.system.os}, uptime ${d.system.uptime}`)
    lines.push(`  Hostname: ${d.system.hostname}`)
    lines.push(`  Python: ${d.system.python_version}`)
  }

  if (d.disk && !d.disk.error) {
    lines.push(`Disque: ${d.disk.used_gb}/${d.disk.total_gb} Go (${d.disk.percent_used}%)`)
    lines.push(`  Uploads: ${d.disk.uploads_size_mb} Mo`)
  }

  if (d.memory && !d.memory.error) {
    lines.push(`Memoire: ${d.memory.used_gb}/${d.memory.total_gb} Go (${d.memory.percent_used}%)`)
  }

  if (d.database) {
    if (d.database.status === 'ok') {
      lines.push(`Base de donnees: OK : ${d.database.version}, ${d.database.size_mb} Mo, ${d.database.response_time_ms}ms`)
      if (d.database.biggest_tables) {
        for (const t of d.database.biggest_tables) {
          lines.push(`  - ${t.name}: ${t.rows} lignes, ${t.size_mb} Mo`)
        }
      }
    } else {
      lines.push(`Base de donnees: ERREUR : ${d.database.error || 'inconnu'}`)
    }
  }

  if (d.meilisearch) {
    if (d.meilisearch.status === 'ok') {
      const nb = d.meilisearch.indexes?.length || 0
      lines.push(`Meilisearch: OK : v${d.meilisearch.version}, ${nb} index, ${d.meilisearch.response_time_ms}ms`)
      if (d.meilisearch.indexes) {
        for (const idx of d.meilisearch.indexes) {
          lines.push(`  - ${idx.name}: ${idx.documents} docs, ${idx.size_mb} Mo`)
        }
      }
    } else {
      lines.push(`Meilisearch: ERREUR : ${d.meilisearch.error || 'inconnu'}`)
    }
  }

  if (d.sip2) {
    lines.push(`SIP2: ${d.sip2.status === 'ok' ? 'OK' : 'ERREUR'}${d.sip2.response_time_ms != null ? ` : ${d.sip2.response_time_ms}ms` : ''}${d.sip2.error ? ` (${d.sip2.error})` : ''}`)
  }

  if (d.smtp) {
    if (d.smtp.status === 'non configure') {
      lines.push('SMTP: non configure')
    } else {
      lines.push(`SMTP: ${d.smtp.status === 'ok' ? 'OK' : 'ERREUR'}${d.smtp.host ? ` : ${d.smtp.host}` : ''}${d.smtp.response_time_ms != null ? `, ${d.smtp.response_time_ms}ms` : ''}${d.smtp.error ? ` (${d.smtp.error})` : ''}`)
    }
  }

  if (d.api) {
    lines.push(`API: v${d.api.version}, uptime ${d.api.uptime}${d.api.response_time_ms != null && d.api.response_time_ms >= 0 ? `, self-ping ${d.api.response_time_ms}ms` : ''}`)
  }

  return lines.join('\n')
}

function DiagnosticIndexation() {
  const [noticeId, setNoticeId] = useState('')
  const [result, setResult] = useState<any>(null)
  const [loading, setLoading] = useState(false)

  async function lookup() {
    if (!noticeId.trim()) return
    setLoading(true)
    setResult(null)
    try {
      const r = await api.get(`/search/index-status/${noticeId.trim()}`)
      setResult(r.data)
    } catch (e: any) {
      setResult({ error: e.response?.data?.detail || 'Erreur' })
    } finally { setLoading(false) }
  }

  return (
    <div className="bg-white rounded-2xl border border-gray-200 p-5">
      <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2 mb-3">
        <Search size={15} className="text-primary" /> Diagnostic d'indexation
      </h2>
      <div className="flex items-center gap-2 mb-3">
        <input
          value={noticeId} onChange={e => setNoticeId(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && lookup()}
          placeholder="ID notice…"
          className="border rounded-lg px-3 py-1.5 text-sm w-32"
        />
        <button onClick={lookup} disabled={loading}
          className="px-3 py-1.5 bg-primary text-white text-sm rounded-lg font-medium disabled:opacity-50">
          {loading ? 'Recherche…' : 'Vérifier'}
        </button>
      </div>
      {result?.error && (
        <p className="text-xs text-red-600 flex items-center gap-1"><XCircle size={12} /> {result.error}</p>
      )}
      {result && !result.error && (
        <div className="space-y-3 text-xs">
          {/* Meilisearch */}
          <div>
            <div className="flex items-center gap-1.5 mb-1">
              <Search size={12} className={result.meilisearch?.indexed ? 'text-emerald-500' : 'text-red-400'} />
              <span className="font-semibold text-gray-600">Meilisearch</span>
              <span className={result.meilisearch?.indexed ? 'text-emerald-600' : 'text-red-500'}>
                {result.meilisearch?.indexed ? 'Indexé' : 'Non indexé'}
              </span>
            </div>
            {result.meilisearch?.indexed && result.meilisearch.document && (
              <div className="bg-gray-50 rounded-lg p-3 space-y-1 font-mono text-[11px] max-h-48 overflow-auto">
                {Object.entries(result.meilisearch.document).filter(([k]) => k !== '_fulltext').map(([k, v]) => (
                  <div key={k}><span className="text-gray-400">{k}:</span> <span className="text-gray-700">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</span></div>
                ))}
                {result.meilisearch.document._fulltext && (
                  <details className="mt-1">
                    <summary className="text-gray-400 cursor-pointer">_fulltext ({String(result.meilisearch.document._fulltext).length} car.)</summary>
                    <div className="text-gray-500 mt-1 whitespace-pre-wrap break-all">{result.meilisearch.document._fulltext}</div>
                  </details>
                )}
              </div>
            )}
          </div>
          {/* Sémantique */}
          <div>
            <div className="flex items-center gap-1.5 mb-1">
              <Sparkles size={12} className={result.semantic?.indexed ? 'text-emerald-500' : 'text-red-400'} />
              <span className="font-semibold text-gray-600">Sémantique</span>
              <span className={result.semantic?.indexed ? 'text-emerald-600' : 'text-red-500'}>
                {result.semantic?.indexed ? 'Indexé' : 'Non indexé'}
              </span>
            </div>
            {result.semantic?.indexed && (
              <div className="bg-gray-50 rounded-lg p-3 font-mono text-[11px] space-y-1">
                <div><span className="text-gray-400">texte vectorisé:</span> <span className="text-gray-700">{result.semantic.source_text || '(vide)'}</span></div>
                <div><span className="text-gray-400">hash:</span> <span className="text-gray-500">{result.semantic.text_hash?.slice(0, 16)}…</span></div>
                <div><span className="text-gray-400">mis à jour:</span> <span className="text-gray-500">{dateHeureFr(result.semantic.updated_at)}</span></div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}


export default function AdminDiagnostic() {
  const [data, setData] = useState<DiagData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [autoRefresh, setAutoRefresh] = useState(false)
  const [copied, setCopied] = useState(false)
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const load = useCallback(async () => {
    try {
      setLoading(true)
      setError(null)
      const r = await axios.get('/api/admin/diagnostic')
      setData(r.data)
    } catch (e: any) {
      setError(e?.response?.data?.detail || e.message || 'Erreur de chargement')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  useEffect(() => {
    if (autoRefresh) {
      intervalRef.current = setInterval(load, 30000)
    } else if (intervalRef.current) {
      clearInterval(intervalRef.current)
      intervalRef.current = null
    }
    return () => { if (intervalRef.current) clearInterval(intervalRef.current) }
  }, [autoRefresh, load])

  async function copyDiag() {
    if (!data) return
    const text = formatDiagText(data)
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 2500)
  }

  const [actionLoading, setActionLoading] = useState<string | null>(null)
  const [actionResult, setActionResult] = useState<{ service: string; status: string; message: string } | null>(null)
  const [anonLoading, setAnonLoading] = useState(false)
  const [anonResult, setAnonResult] = useState<{ anonymized: number; retention_mois?: number } | null>(null)
  const [anonError, setAnonError] = useState<string | null>(null)

  async function doAction(endpoint: string, label: string, confirmMsg?: string) {
    if (confirmMsg && !await demander(confirmMsg)) return
    setActionLoading(label)
    setActionResult(null)
    try {
      const r = await axios.post(`/api/admin/diagnostic/${endpoint}`)
      setActionResult({ service: label, ...r.data })
      // Relecture du relevé après un délai, le temps que l'action produise effet
      if (r.data.status === 'ok') {
        setTimeout(load, 5000)
      }
    } catch (e: any) {
      setActionResult({ service: label, status: 'error', message: e?.response?.data?.detail || e.message })
    } finally {
      setActionLoading(null)
    }
  }

  const lastUpdated = data ? new Date(data.timestamp).toLocaleString('fr-FR', { dateStyle: 'long', timeStyle: 'medium' }) : null

  const { sorted: tablesSorted, sort: tablesSort, toggle: tablesSortBy } =
    useSort<TableInfo>(data?.database?.biggest_tables ?? [])

  return (
    <div className="p-8 max-w-5xl space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
            <Activity size={22} className="text-primary" />
            Diagnostic systeme
          </h1>
          <p className="text-sm text-gray-400 mt-1">
            Etat de sante du serveur et des services
          </p>
        </div>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-2 text-sm text-gray-500 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={e => setAutoRefresh(e.target.checked)}
              className="rounded border-gray-300 text-primary focus:ring-primary"
            />
            Auto (30s)
          </label>
          <button
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-primary text-white text-sm font-medium hover:bg-primary/90 transition disabled:opacity-50"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            Actualiser
          </button>
        </div>
      </div>

      {/* Timestamp */}
      {lastUpdated && (
        <p className="text-xs text-gray-400 flex items-center gap-1.5">
          <Clock size={12} /> Derniere mise a jour : {lastUpdated}
        </p>
      )}

      {/* Error */}
      {error && (
        <div className="p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700 flex items-center gap-2">
          <XCircle size={16} /> {error}
        </div>
      )}

      {/* Loading skeleton */}
      {loading && !data && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[...Array(6)].map((_, i) => (
            <div key={i} className="bg-white rounded-2xl border border-gray-200 p-5 h-44 animate-pulse">
              <div className="h-4 bg-gray-100 rounded w-32 mb-4" />
              <div className="space-y-2">
                <div className="h-3 bg-gray-100 rounded w-full" />
                <div className="h-3 bg-gray-100 rounded w-3/4" />
                <div className="h-3 bg-gray-100 rounded w-1/2" />
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Data */}
      {data && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Systeme */}
            <Card title="Systeme" icon={Server}>
              {data.system.error ? (
                <p className="text-sm text-red-600">{data.system.error}</p>
              ) : (
                <div className="space-y-0.5">
                  <StatLine label="Hostname" value={data.system.hostname} />
                  <StatLine label="OS" value={data.system.os} />
                  <StatLine label="Uptime" value={data.system.uptime} />
                  <StatLine label="Python" value={data.system.python_version} />
                </div>
              )}
            </Card>

            {/* Disque */}
            <Card title="Espace disque" icon={HardDrive}>
              {data.disk.error ? (
                <p className="text-sm text-red-600">{data.disk.error}</p>
              ) : (
                <div className="space-y-3">
                  <div>
                    <div className="flex justify-between text-xs text-gray-500 mb-1">
                      <span>{data.disk.used_gb} Go utilises</span>
                      <span>{data.disk.free_gb} Go libres</span>
                    </div>
                    <ProgressBar percent={data.disk.percent_used || 0} />
                    <p className="text-right text-xs text-gray-400 mt-1">
                      {data.disk.percent_used}% de {data.disk.total_gb} Go
                    </p>
                  </div>
                  <StatLine label="Dossier uploads" value={data.disk.uploads_size_mb} unit="Mo" />
                </div>
              )}
            </Card>

            {/* Memoire */}
            <Card title="Memoire" icon={MemoryStick}>
              {data.memory.error ? (
                <p className="text-sm text-red-600">{data.memory.error}</p>
              ) : (
                <div className="space-y-3">
                  <div>
                    <div className="flex justify-between text-xs text-gray-500 mb-1">
                      <span>{data.memory.used_gb} Go utilises</span>
                      <span>{data.memory.available_gb} Go disponibles</span>
                    </div>
                    <ProgressBar percent={data.memory.percent_used || 0} />
                    <p className="text-right text-xs text-gray-400 mt-1">
                      {data.memory.percent_used}% de {data.memory.total_gb} Go
                    </p>
                  </div>
                </div>
              )}
            </Card>

            {/* Base de donnees */}
            <Card title="Base de donnees" icon={Database}>
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <StatusBadge status={data.database.status} />
                  {data.database.response_time_ms != null && (
                    <span className="text-xs text-gray-400">{data.database.response_time_ms} ms</span>
                  )}
                </div>
                {data.database.error && (
                  <p className="text-xs text-red-600 bg-red-50 p-2 rounded-lg">{data.database.error}</p>
                )}
                {data.database.status === 'ok' && (
                  <>
                    <div className="space-y-0.5">
                      <StatLine label="Version" value={data.database.version} />
                      <StatLine label="Taille totale" value={data.database.size_mb} unit="Mo" />
                      <StatLine label="Nombre de tables" value={data.database.tables_count} />
                    </div>
                    {data.database.biggest_tables && data.database.biggest_tables.length > 0 && (
                      <div>
                        <p className="text-xs font-medium text-gray-500 mb-2">Top 5 tables</p>
                        <div className="border border-gray-100 rounded-xl overflow-hidden">
                          <table className="w-full text-xs">
                            <thead>
                              <tr className="bg-gray-50 text-gray-500">
                                <SortHeader label="Table" sortKey="name" sort={tablesSort} onSort={tablesSortBy} className="text-left px-3 py-1.5 font-medium" />
                                <SortHeader label="Lignes" sortKey="rows" sort={tablesSort} onSort={tablesSortBy} className="text-right px-3 py-1.5 font-medium" />
                                <SortHeader label="Taille" sortKey="size_mb" sort={tablesSort} onSort={tablesSortBy} className="text-right px-3 py-1.5 font-medium" />
                              </tr>
                            </thead>
                            <tbody>
                              {tablesSorted.map(t => (
                                <tr key={t.name} className="border-t border-gray-50">
                                  <td className="px-3 py-1.5 font-mono text-gray-700">{t.name}</td>
                                  <td className="px-3 py-1.5 text-right text-gray-600">{t.rows.toLocaleString('fr-FR')}</td>
                                  <td className="px-3 py-1.5 text-right text-gray-600">{t.size_mb} Mo</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
            </Card>

            {/* Meilisearch */}
            <Card title="Meilisearch" icon={Search}>
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <StatusBadge status={data.meilisearch.status} />
                  {data.meilisearch.response_time_ms != null && (
                    <span className="text-xs text-gray-400">{data.meilisearch.response_time_ms} ms</span>
                  )}
                </div>
                {data.meilisearch.error && (
                  <p className="text-xs text-red-600 bg-red-50 p-2 rounded-lg">{data.meilisearch.error}</p>
                )}
                {data.meilisearch.status === 'ok' && (
                  <>
                    <StatLine label="Version" value={data.meilisearch.version} />
                    {data.meilisearch.indexes && data.meilisearch.indexes.length > 0 && (
                      <div>
                        <p className="text-xs font-medium text-gray-500 mb-2">Index</p>
                        <div className="space-y-1.5">
                          {data.meilisearch.indexes.map(idx => (
                            <div key={idx.name} className="flex items-center justify-between bg-gray-50 rounded-lg px-3 py-2 text-xs">
                              <span className="font-mono text-gray-700">{idx.name}</span>
                              <span className="text-gray-500">{idx.documents.toLocaleString('fr-FR')} docs : {idx.size_mb} Mo</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
            </Card>

            {/* Services */}
            <Card title="Services" icon={Wifi}>
              <div className="space-y-3">
                {/* API */}
                <div className="flex items-center justify-between py-1.5 border-b border-gray-50">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-gray-700">API</span>
                    {data.api.version && <span className="text-xs text-gray-400">v{data.api.version}</span>}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-gray-400">uptime {data.api.uptime}</span>
                    {data.api.response_time_ms != null && data.api.response_time_ms >= 0 && (
                      <span className="text-xs text-gray-400">{data.api.response_time_ms} ms</span>
                    )}
                  </div>
                </div>

                {/* SIP2 */}
                <div className="flex items-center justify-between py-1.5 border-b border-gray-50">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-gray-700">SIP2</span>
                    <StatusBadge status={data.sip2.status} />
                  </div>
                  <div className="flex items-center gap-2">
                    {data.sip2.response_time_ms != null && (
                      <span className="text-xs text-gray-400">{data.sip2.response_time_ms} ms</span>
                    )}
                  </div>
                </div>
                {data.sip2.error && (
                  <p className="text-xs text-red-600 bg-red-50 p-2 rounded-lg">{data.sip2.error}</p>
                )}

                {/* SMTP */}
                <div className="flex items-center justify-between py-1.5">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-gray-700">SMTP</span>
                    <StatusBadge status={data.smtp.status} />
                  </div>
                  <div className="flex items-center gap-2">
                    {data.smtp.host && <span className="text-xs text-gray-400">{data.smtp.host}</span>}
                    {data.smtp.response_time_ms != null && (
                      <span className="text-xs text-gray-400">{data.smtp.response_time_ms} ms</span>
                    )}
                  </div>
                </div>
                {data.smtp.error && (
                  <p className="text-xs text-red-600 bg-red-50 p-2 rounded-lg">{data.smtp.error}</p>
                )}
              </div>
            </Card>
          </div>

          {/* Actions de premier niveau */}
          <div className="bg-white rounded-2xl border border-gray-200 p-5">
              <h2 className="text-sm font-semibold text-gray-700 mb-4 flex items-center gap-2">
                <Wrench size={15} className="text-primary" /> Actions de maintenance
              </h2>

              {actionResult && (
                <div className={`mb-4 p-3 rounded-xl text-sm flex items-center gap-2 ${
                  actionResult.status === 'ok'
                    ? 'bg-emerald-50 border border-emerald-200 text-emerald-700'
                    : 'bg-red-50 border border-red-200 text-red-700'
                }`}>
                  {actionResult.status === 'ok' ? <CheckCircle2 size={14} /> : <XCircle size={14} />}
                  <strong>{actionResult.service}</strong> : {actionResult.message}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {/* Réindexer */}
                <button
                  onClick={() => doAction('reindex', 'Réindexation', 'Lancer une réindexation complète ? Cela peut prendre quelques minutes.')}
                  disabled={!!actionLoading}
                  className="flex items-center gap-3 p-3 rounded-xl border border-gray-200 hover:border-blue-300 hover:bg-blue-50 transition text-left disabled:opacity-50"
                >
                  <div className="p-2 rounded-lg bg-blue-100 text-blue-600">
                    {actionLoading === 'Réindexation' ? <Loader2 size={16} className="animate-spin" /> : <Search size={16} />}
                  </div>
                  <div>
                    <div className="text-sm font-medium text-gray-700">Réindexer les notices</div>
                    <div className="text-xs text-gray-400">Reconstruction complète</div>
                  </div>
                </button>
              </div>
            </div>

          {/* Diagnostic d'indexation */}
          <DiagnosticIndexation />

          {/* RGPD : Anonymisation circulation */}
          <div className="bg-white rounded-2xl border border-gray-200 p-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
                  <Shield size={15} className="text-primary" /> Anonymisation RGPD
                </h2>
                <p className="text-xs text-gray-400 mt-0.5">
                  Retire le nom de l'emprunteur des entrées du journal de circulation plus anciennes
                  que la durée réglée dans Administration puis Paramètres. Action irréversible.
                </p>
                {anonResult && (
                  <p className="text-xs text-emerald-600 mt-1.5 flex items-center gap-1">
                    <CheckCircle2 size={12} /> {anonResult.anonymized} entrée(s) anonymisée(s)
                    {anonResult.retention_mois ? ` (rétention ${anonResult.retention_mois} mois)` : ''}
                  </p>
                )}
                {anonError && (
                  <p className="text-xs text-red-600 mt-1.5 flex items-center gap-1">
                    <XCircle size={12} /> {anonError}
                  </p>
                )}
              </div>
              <button
                onClick={async () => {
                  if (!await demander("Retirer le nom de l'emprunteur des entrées du journal plus anciennes que la durée de rétention réglée ?\n\nCette action est IRRÉVERSIBLE : le lien vers le compte est définitivement effacé.")) return
                  setAnonLoading(true)
                  setAnonResult(null)
                  setAnonError(null)
                  try {
                    const r = await axios.post('/api/admin/anonymiser-circulation')
                    setAnonResult(r.data)
                  } catch (e: any) {
                    setAnonError(e?.response?.data?.detail || e.message || 'Erreur')
                  } finally {
                    setAnonLoading(false)
                  }
                }}
                disabled={anonLoading}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-medium transition bg-amber-50 text-amber-700 border border-amber-200 hover:bg-amber-100 disabled:opacity-50"
              >
                {anonLoading ? <Loader2 size={15} className="animate-spin" /> : <Shield size={15} />}
                Anonymiser le journal
              </button>
            </div>
          </div>

          {/* Copy button */}
          <div className="bg-white rounded-2xl border border-gray-200 p-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-gray-700">Copier le diagnostic</h2>
                <p className="text-xs text-gray-400 mt-0.5">Copiez le rapport complet pour le coller dans un ticket de support</p>
              </div>
              <button
                onClick={copyDiag}
                className={`inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-medium transition ${
                  copied
                    ? 'bg-emerald-100 text-emerald-700 border border-emerald-200'
                    : 'bg-gray-900 text-white hover:bg-gray-800'
                }`}
              >
                {copied ? <><Check size={15} /> Copie !</> : <><Copy size={15} /> Copier le diagnostic</>}
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
