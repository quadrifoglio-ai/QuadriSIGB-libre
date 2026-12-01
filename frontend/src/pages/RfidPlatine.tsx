import { useState, useEffect, useRef, useCallback, useId } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import {
  Wifi, WifiOff, RefreshCw, Lock, Unlock, Tag, BookOpen,
  Loader2, AlertTriangle, CheckCircle2, Play, Square, Cpu, Info
} from 'lucide-react'
import { clsx } from 'clsx'
import { api } from '../lib/api'

// ── TagService client ─────────────────────────────────────────────────────────

const DEFAULT_URL = 'http://localhost:21645/TagService/Web/'
const FORMAT_ISO_OBJECT = 768
const DATATYPE_LONG = 1
const DATATYPE_STRING = 2

function useTagService() {
  const url = localStorage.getItem('rfid_url') || DEFAULT_URL

  const call = useCallback(async (method: string, body?: object | null) => {
    const isGet = body === undefined
    const resp = await fetch(url + method, {
      method: isGet ? 'GET' : 'POST',
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
      body: body !== undefined && body !== null ? JSON.stringify(body) : undefined,
    })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}))
      throw new Error(err.ErrorMessage || `Erreur HTTP ${resp.status}`)
    }
    if (isGet) {
      const data = await resp.json()
      return data[method + 'Result']
    }
  }, [url])

  return {
    url,
    connect:        () => call('ConnectReader', null),
    disconnect:     () => call('DisconnectReader', null),
    isConnected:    () => call('IsConnected'),
    isOnline:       () => call('IsOnline'),
    getItems:       () => call('GetItems'),
    setTagSecurity: (tagId: string, isSecured: boolean) => call('SetTagSecurity', { TagId: tagId, IsSecured: isSecured }),
    writeTag:       (tag: object) => call('WriteTag', { tag }),
  }
}

// ── Types ─────────────────────────────────────────────────────────────────────

interface RfidTag  { Id: string; IsSecured: boolean; [k: string]: any }
interface RfidItem { Id: string; Tags: RfidTag[] }

// ── Helpers ───────────────────────────────────────────────────────────────────

/** Sécurise ou désécurise TOUS les tags d'un item (multi-support) */
async function setItemSecurity(
  ts: ReturnType<typeof useTagService>,
  item: RfidItem,
  isSecured: boolean,
  onProgress?: (done: number, total: number) => void,
) {
  const tags = item.Tags
  for (let i = 0; i < tags.length; i++) {
    await ts.setTagSecurity(tags[i].Id, isSecured)
    onProgress?.(i + 1, tags.length)
  }
}

function itemSecurityState(item: RfidItem): 'all-secured' | 'all-unsecured' | 'mixed' {
  if (item.Tags.length === 0) return 'all-unsecured'
  const secured = item.Tags.filter(t => t.IsSecured).length
  if (secured === item.Tags.length) return 'all-secured'
  if (secured === 0) return 'all-unsecured'
  return 'mixed'
}

// ── Composants ────────────────────────────────────────────────────────────────

function ConnectionBanner({ connected, connecting, onConnect, onDisconnect, url }: {
  connected: boolean; connecting: boolean
  onConnect: () => void; onDisconnect: () => void; url: string
}) {
  return (
    <div className={clsx(
      'flex items-center gap-3 px-5 py-3 border-b text-sm shrink-0',
      connected ? 'bg-green-50 border-green-200' : 'bg-amber-50 border-amber-200'
    )}>
      {connected ? <Wifi size={16} className="text-green-600 shrink-0" /> : <WifiOff size={16} className="text-amber-500 shrink-0" />}
      <span className={clsx('font-medium', connected ? 'text-green-700' : 'text-amber-700')}>
        {connected ? 'Platine connectée' : 'Platine non connectée'}
      </span>
      <span className="text-xs text-gray-400 font-mono">{url}</span>
      <div className="ml-auto flex items-center gap-2">
        {!connected ? (
          <button onClick={onConnect} disabled={connecting}
            className="flex items-center gap-1.5 bg-primary text-white px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-primary/90 disabled:opacity-60">
            {connecting ? <Loader2 size={12} className="animate-spin" /> : <Wifi size={12} />}
            {connecting ? 'Connexion…' : 'Connecter'}
          </button>
        ) : (
          <button onClick={onDisconnect}
            className="flex items-center gap-1.5 border border-green-300 text-green-700 px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-green-100">
            <WifiOff size={12} /> Déconnecter
          </button>
        )}
        <Link to="/admin/rfid" className="text-xs text-gray-400 hover:text-gray-600 underline">Config</Link>
      </div>
    </div>
  )
}

function ItemCard({
  item, lookup, onSecurityChange,
}: {
  item: RfidItem
  lookup: any
  onSecurityChange: (item: RfidItem, secured: boolean) => Promise<void>
}) {
  const [loading, setLoading] = useState(false)
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null)
  const [flash, setFlash] = useState<string | null>(null)
  const state = itemSecurityState(item)

  const handle = async (secured: boolean) => {
    setLoading(true)
    setProgress({ done: 0, total: item.Tags.length })
    try {
      await onSecurityChange(item, secured)
      const msg = secured ? '🔒 Tous les tags sécurisés' : '🔓 Tous les tags désécurisés'
      setFlash(msg)
      setTimeout(() => setFlash(null), 2500)
    } catch (e: any) {
      setFlash('⚠ ' + e.message)
      setTimeout(() => setFlash(null), 3000)
    } finally {
      setLoading(false)
      setProgress(null)
    }
  }

  const tagCount = item.Tags.length

  return (
    <div className="bg-white rounded-2xl border border-gray-100 shadow-card overflow-hidden">
      {/* En-tête item */}
      <div className="flex items-center gap-3 px-5 py-3 border-b border-gray-50">
        <BookOpen size={16} className="text-primary shrink-0" />
        <div className="flex-1 min-w-0">
          {item.Id ? (
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-mono text-sm font-medium text-gray-800">{item.Id}</span>
              {tagCount > 1 && (
                <span className="text-xs bg-primary/10 text-primary px-2 py-0.5 rounded-full font-medium">
                  {tagCount} tags : multi-support
                </span>
              )}
              {lookup === null && (
                <span className="text-xs text-amber-500">Non trouvé dans le catalogue</span>
              )}
              {lookup && (
                <Link to={`/notices/${lookup.notice_id}`} className="text-xs text-primary hover:underline">
                  → {lookup.titre ?? `Notice #${lookup.notice_id}`}
                </Link>
              )}
            </div>
          ) : (
            <span className="text-sm text-gray-400 italic">Tag vierge (non programmé)</span>
          )}
        </div>

        {/* Badge état global */}
        {state === 'all-secured' && (
          <span className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-full font-medium bg-red-50 text-red-600 shrink-0">
            <Lock size={11} /> Sécurisé{tagCount > 1 ? 's' : ''}
          </span>
        )}
        {state === 'all-unsecured' && (
          <span className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-full font-medium bg-green-50 text-green-600 shrink-0">
            <Unlock size={11} /> Désécurisé{tagCount > 1 ? 's' : ''}
          </span>
        )}
        {state === 'mixed' && (
          <span className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-full font-medium bg-amber-50 text-amber-600 shrink-0">
            <AlertTriangle size={11} />
            État mixte ({item.Tags.filter(t => t.IsSecured).length}/{tagCount} sécurisés)
          </span>
        )}
      </div>

      {/* Détail des tags (mini, informatif) */}
      {tagCount > 1 && (
        <div className="px-5 py-2 bg-gray-50 border-b border-gray-100 flex gap-3 flex-wrap">
          {item.Tags.map((tag, i) => (
            <span key={tag.Id} className="flex items-center gap-1 text-xs text-gray-400">
              <Tag size={10} />
              Tag {i + 1} : UID {tag.Id.slice(0, 8)}…
              {tag.IsSecured
                ? <Lock size={10} className="text-red-400" />
                : <Unlock size={10} className="text-green-400" />}
            </span>
          ))}
        </div>
      )}

      {/* Actions : niveau item (tous les tags d'un coup) */}
      <div className="flex items-center gap-3 px-5 py-3">
        {flash ? (
          <span className="text-xs text-gray-600 flex-1">{flash}</span>
        ) : progress ? (
          <span className="text-xs text-gray-400 flex-1">
            <Loader2 size={11} className="inline animate-spin mr-1" />
            {progress.done}/{progress.total} tag{progress.total > 1 ? 's' : ''}…
          </span>
        ) : (
          <span className="text-xs text-gray-400 flex-1">
            {tagCount > 1 ? `Action appliquée sur les ${tagCount} tags simultanément` : ''}
          </span>
        )}

        {state !== 'all-unsecured' && (
          <button onClick={() => handle(false)} disabled={loading}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-green-200 text-green-600 hover:bg-green-50 disabled:opacity-50">
            {loading ? <Loader2 size={11} className="animate-spin" /> : <Unlock size={11} />}
            Désécuriser (prêt){tagCount > 1 ? ` ×${tagCount}` : ''}
          </button>
        )}
        {state !== 'all-secured' && (
          <button onClick={() => handle(true)} disabled={loading}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-red-200 text-red-600 hover:bg-red-50 disabled:opacity-50">
            {loading ? <Loader2 size={11} className="animate-spin" /> : <Lock size={11} />}
            Sécuriser (retour){tagCount > 1 ? ` ×${tagCount}` : ''}
          </button>
        )}
      </div>
    </div>
  )
}

// ── Page principale ───────────────────────────────────────────────────────────

export default function RfidPlatine() {
  const uid = useId()
  const ts = useTagService()
  const [connected, setConnected] = useState(false)
  const [connecting, setConnecting] = useState(false)
  const [connError, setConnError] = useState('')
  const [items, setItems] = useState<RfidItem[]>([])
  const [scanning, setScanning] = useState(false)
  const [autoScan, setAutoScan] = useState(false)
  const [scanError, setScanError] = useState('')
  const autoScanRef = useRef(autoScan)
  autoScanRef.current = autoScan

  const [lookups, setLookups] = useState<Record<string, any>>({})

  const lookupBarcode = useCallback(async (barcode: string) => {
    if (!barcode || lookups[barcode] !== undefined) return
    setLookups(l => ({ ...l, [barcode]: null }))
    try {
      const res = await api.get('/exemplaires/search', { params: { q: barcode, limit: 1 } })
      const found = res.data.items?.find((i: any) => i.code_barres === barcode) ?? null
      setLookups(l => ({ ...l, [barcode]: found }))
    } catch {
      setLookups(l => ({ ...l, [barcode]: null }))
    }
  }, []) // pas de dépendance à lookups : on vérifie barcode existant avant l'appel

  const doScan = useCallback(async () => {
    if (scanning) return
    setScanning(true)
    setScanError('')
    try {
      const result: RfidItem[] = await ts.getItems() ?? []
      setItems(result)
      for (const item of result) {
        if (item.Id) lookupBarcode(item.Id)
      }
    } catch (e: any) {
      setScanError(e.message)
    } finally {
      setScanning(false)
    }
  }, [scanning, ts, lookupBarcode])

  useEffect(() => {
    if (!autoScan || !connected) return
    const timer = setInterval(() => { if (autoScanRef.current) doScan() }, 2500)
    return () => clearInterval(timer)
  }, [autoScan, connected, doScan])

  const handleConnect = async () => {
    setConnecting(true); setConnError('')
    try { await ts.connect(); setConnected(true) }
    catch (e: any) { setConnError(e.message) }
    finally { setConnecting(false) }
  }

  const handleDisconnect = async () => {
    try { await ts.disconnect() } catch {}
    setConnected(false); setAutoScan(false); setItems([])
  }

  /** Sécurise/désécurise tous les tags d'un item, met à jour l'état local */
  const handleSecurityChange = async (item: RfidItem, secured: boolean) => {
    await setItemSecurity(ts, item, secured)
    setItems(prev => prev.map(it =>
      it.Id === item.Id
        ? { ...it, Tags: it.Tags.map(t => ({ ...t, IsSecured: secured })) }
        : it
    ))
  }

  // ── Programmation ─────────────────────────────────────────────────────

  const [progTab, setProgTab] = useState(false)
  const [progBarcode, setProgBarcode] = useState('')
  const [progTagId, setProgTagId] = useState('')
  const [progSetNum, setProgSetNum] = useState(1)
  const [progSetSize, setProgSetSize] = useState(1)
  const [progLoading, setProgLoading] = useState(false)
  const [progResult, setProgResult] = useState<{ ok: boolean; msg: string } | null>(null)

  const handleWrite = async () => {
    if (!progTagId || !progBarcode) return
    setProgLoading(true); setProgResult(null)
    try {
      const tag = {
        Id: progTagId, TagFormat: FORMAT_ISO_OBJECT, Type: 1,
        Fields: [
          { Name: 'ItemID',    Type: DATATYPE_STRING, Value: progBarcode },
          { Name: 'SetNumber', Type: DATATYPE_LONG,   Value: progSetNum },
          { Name: 'SetSize',   Type: DATATYPE_LONG,   Value: progSetSize },
        ],
      }
      await ts.writeTag(tag)
      setProgResult({ ok: true, msg: `Tag programmé : ${progBarcode} (${progSetNum}/${progSetSize})` })
      // Si plusieurs tags à programmer, incrémenter SetNumber
      if (progSetNum < progSetSize) setProgSetNum(n => n + 1)
      else { setProgBarcode(''); setProgSetNum(1) }
      doScan()
    } catch (e: any) {
      setProgResult({ ok: false, msg: e.message })
    } finally { setProgLoading(false) }
  }

  return (
    <div className="flex flex-col h-full">
      <ConnectionBanner connected={connected} connecting={connecting}
        onConnect={handleConnect} onDisconnect={handleDisconnect} url={ts.url} />

      {connError && (
        <div className="mx-6 mt-3 flex items-center gap-2 bg-red-50 border border-red-200 text-red-600 px-4 py-3 rounded-xl text-sm shrink-0">
          <AlertTriangle size={14} /> {connError}
        </div>
      )}

      {!connected ? (
        <div className="flex-1 flex flex-col items-center justify-center text-gray-300 gap-3">
          <Cpu size={48} className="opacity-30" />
          <p className="text-sm">Connectez la platine pour commencer</p>
        </div>
      ) : (
        <div className="flex-1 overflow-auto p-6">
          <div className="flex gap-1 mb-5">
            <button onClick={() => setProgTab(false)}
              className={clsx('px-4 py-2 rounded-lg text-sm font-medium transition-colors',
                !progTab ? 'bg-primary text-white' : 'text-gray-500 hover:bg-gray-100')}>
              Lecture / Sécurisation
            </button>
            <button onClick={() => setProgTab(true)}
              className={clsx('px-4 py-2 rounded-lg text-sm font-medium transition-colors',
                progTab ? 'bg-primary text-white' : 'text-gray-500 hover:bg-gray-100')}>
              Programmation tags
            </button>
          </div>

          {!progTab ? (
            <div>
              <div className="flex items-center gap-3 mb-4">
                <button onClick={doScan} disabled={scanning || autoScan}
                  className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-60 shadow-btn">
                  {scanning ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
                  Scanner la platine
                </button>
                <button onClick={() => { setAutoScan(a => !a); if (!autoScan) doScan() }}
                  className={clsx('flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border',
                    autoScan ? 'border-primary/50 bg-primary/5 text-primary' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
                  {autoScan ? <Square size={14} /> : <Play size={14} />}
                  {autoScan ? 'Arrêter auto' : 'Auto (2,5s)'}
                </button>
                {autoScan && <span className="text-xs text-primary flex items-center gap-1"><Loader2 size={11} className="animate-spin" /> Écoute active</span>}
                {scanError && <span className="text-xs text-red-400 flex items-center gap-1"><AlertTriangle size={11} />{scanError}</span>}
              </div>

              {items.length === 0 ? (
                <div className="py-16 text-center border-2 border-dashed border-gray-100 rounded-2xl text-gray-300 text-sm">
                  <Tag size={36} className="mx-auto mb-2 opacity-30" />
                  Aucun tag détecté : posez un document sur la platine
                </div>
              ) : (
                <div className="space-y-3 max-w-2xl">
                  {items.map((item, idx) => (
                    <ItemCard key={item.Id || idx}
                      item={item}
                      lookup={item.Id ? lookups[item.Id] : null}
                      onSecurityChange={handleSecurityChange}
                    />
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="max-w-xl">
              <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 mb-5 flex gap-2 text-sm text-amber-700">
                <Info size={15} className="shrink-0 mt-0.5" />
                <div>
                  <p>Posez les tags à programmer sur la platine et scannez. Pour un document <strong>multi-support</strong> (ex: DVD 2 disques), programmez chaque tag l'un après l'autre : le numéro de tag s'incrémente automatiquement.</p>
                </div>
              </div>

              <div className="bg-white rounded-2xl border border-gray-200 p-5 space-y-4">
                <div>
                  <label htmlFor={`${uid}-1`} className="block text-xs font-medium text-gray-500 mb-1">UID du tag à programmer</label>
                  <select id={`${uid}-1`} value={progTagId} onChange={e => setProgTagId(e.target.value)}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm font-mono focus:outline-none focus:border-primary">
                    <option value="">Scanner la platine d'abord</option>
                    {items.flatMap(it => it.Tags).map(tag => (
                      <option key={tag.Id} value={tag.Id}>{tag.Id}</option>
                    ))}
                  </select>
                  <button onClick={doScan} disabled={scanning}
                    className="mt-1 text-xs text-primary hover:underline flex items-center gap-1">
                    <RefreshCw size={11} className={scanning ? 'animate-spin' : ''} /> Actualiser
                  </button>
                </div>

                <div>
                  <label htmlFor={`${uid}-2`} className="block text-xs font-medium text-gray-500 mb-1">Code-barres de l'exemplaire <span className="text-red-400">*</span></label>
                  <input id={`${uid}-2`} value={progBarcode} onChange={e => setProgBarcode(e.target.value)}
                    placeholder="Scannez ou saisissez le code-barres"
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm font-mono focus:outline-none focus:border-primary" />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label htmlFor={`${uid}-3`} className="block text-xs font-medium text-gray-500 mb-1">N° de ce tag (SetNumber)</label>
                    <input id={`${uid}-3`} type="number" min={1} max={progSetSize} value={progSetNum}
                      onChange={e => setProgSetNum(Number(e.target.value))}
                      className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
                  </div>
                  <div>
                    <label htmlFor={`${uid}-4`} className="block text-xs font-medium text-gray-500 mb-1">Nombre total de tags (SetSize)</label>
                    <input id={`${uid}-4`} type="number" min={1} value={progSetSize}
                      onChange={e => setProgSetSize(Number(e.target.value))}
                      className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
                  </div>
                </div>

                {progSetSize > 1 && (
                  <div className="bg-blue-50 border border-blue-200 rounded-lg px-3 py-2 text-xs text-blue-700">
                    Document multi-support : tag {progSetNum}/{progSetSize} : après chaque écriture, le numéro s'incrémente automatiquement.
                  </div>
                )}

                <div className="text-xs text-gray-400">Format : <span className="font-mono">ISO_OBJECT (768)</span></div>

                {progResult && (
                  <div className={clsx('flex items-center gap-2 px-4 py-3 rounded-xl text-sm',
                    progResult.ok ? 'bg-green-50 border border-green-200 text-green-700' : 'bg-red-50 border border-red-200 text-red-600')}>
                    {progResult.ok ? <CheckCircle2 size={14} /> : <AlertTriangle size={14} />}
                    {progResult.msg}
                  </div>
                )}

                <button onClick={handleWrite} disabled={!progTagId || !progBarcode || progLoading}
                  className="w-full flex items-center justify-center gap-2 bg-primary text-white py-2.5 rounded-xl text-sm font-medium hover:bg-primary/90 disabled:opacity-60">
                  {progLoading ? <Loader2 size={14} className="animate-spin" /> : <Tag size={14} />}
                  {progLoading ? 'Écriture…' : `Programmer ce tag (${progSetNum}/${progSetSize})`}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
