import { useState } from 'react'
import { Wifi, WifiOff, CheckCircle2, XCircle, Loader2, ChevronRight, Info, Cpu, MonitorSmartphone, Lock, Unlock, RefreshCw } from 'lucide-react'
import { clsx } from 'clsx'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

const DEFAULT_URL = 'http://localhost:21645/TagService/Web/'

interface RfidTag  { Id: string; IsSecured: boolean }
interface RfidItem { Id: string; Tags: RfidTag[] }

type TestState = 'idle' | 'loading' | 'ok' | 'error'

function StatusDot({ state }: { state: TestState }) {
  if (state === 'loading') return <Loader2 size={15} className="text-gray-400 animate-spin" />
  if (state === 'ok')      return <CheckCircle2 size={15} className="text-green-500" />
  if (state === 'error')   return <XCircle size={15} className="text-red-400" />
  return <span className="w-3.5 h-3.5 rounded-full bg-gray-200 inline-block" />
}

export default function AdminRfid() {
  const [url, setUrl] = useState(() => localStorage.getItem('rfid_url') || DEFAULT_URL)
  const [saved, setSaved] = useState(false)
  const [tests, setTests] = useState<Record<string, { state: TestState; msg?: string }>>({})
  const [formats, setFormats] = useState<any[]>([])
  const [items, setItems] = useState<RfidItem[]>([])
  const [reading, setReading] = useState(false)
  const [securing, setSecuring] = useState<string | null>(null)
  const { sorted: formatsSorted, sort: formatsSort, toggle: formatsSortBy } = useSort<any>(formats)

  const saveUrl = () => {
    localStorage.setItem('rfid_url', url)
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }

  const setTest = (key: string, state: TestState, msg?: string) =>
    setTests(t => ({ ...t, [key]: { state, msg } }))

  const call = async (method: string, body?: object | null) => {
    const resp = await fetch(url + method, {
      method: body !== undefined ? 'POST' : 'GET',
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}))
      throw new Error(err.ErrorMessage || `HTTP ${resp.status}`)
    }
    if (body === undefined) {
      const data = await resp.json()
      return data[method + 'Result']
    }
  }

  const runTest = async (key: string, fn: () => Promise<any>) => {
    setTest(key, 'loading')
    try {
      const res = await fn()
      setTest(key, 'ok', res !== undefined ? String(res) : 'OK')
    } catch (e: any) {
      setTest(key, 'error', e.message)
    }
  }

  const testConnect = () => runTest('connect', () => call('ConnectReader', null))
  const testIsConnected = () => runTest('isConnected', () => call('IsConnected'))
  const testIsOnline = () => runTest('isOnline', () => call('IsOnline'))

  const testFormats = async () => {
    setTest('formats', 'loading')
    try {
      const fmts = await call('GetTagFormats')
      setFormats(fmts ?? [])
      setTest('formats', 'ok', `${(fmts ?? []).length} format(s) détecté(s)`)
    } catch (e: any) {
      setTest('formats', 'error', e.message)
      setFormats([])
    }
  }

  const t = (key: string) => tests[key] ?? { state: 'idle' as TestState }

  const readItems = async () => {
    setReading(true)
    try {
      const result: RfidItem[] = (await call('GetItems')) ?? []
      setItems(result)
    } catch {
      setItems([])
    } finally {
      setReading(false)
    }
  }

  const [secError, setSecError] = useState<string | null>(null)

  const toggleSecurity = async (item: RfidItem) => {
    const allSecured = item.Tags.every(tag => tag.IsSecured)
    const target = !allSecured
    setSecuring(item.Id)
    setSecError(null)
    try {
      for (const tag of item.Tags) {
        await call('SetTagSecurity', { TagId: tag.Id, IsSecured: target })
      }
      await readItems()
    } catch (e: any) {
      setSecError(e.message)
    } finally {
      setSecuring(null)
    }
  }

  const secState = (item: RfidItem): 'secured' | 'unsecured' | 'mixed' => {
    if (!item.Tags.length) return 'unsecured'
    const n = item.Tags.filter(tag => tag.IsSecured).length
    if (n === item.Tags.length) return 'secured'
    if (n === 0) return 'unsecured'
    return 'mixed'
  }

  return (
    <div className="p-8 max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Cpu size={22} className="text-primary" />
          RFID : Configuration
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          Platines de lecture Bibliotheca staffConnect Link
        </p>
      </div>

      {/* URL du service */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-1">URL du TagService</h2>
        <p className="text-xs text-gray-400 mb-3">
          Configurée <strong>par poste</strong> (stockage local navigateur). Chaque bibliothécaire peut avoir une platine différente.
        </p>
        <div className="flex gap-2">
          <input
            value={url}
            onChange={e => setUrl(e.target.value)}
            className="flex-1 border border-gray-200 rounded-lg px-3 py-2 text-sm font-mono focus:outline-none focus:border-primary"
            placeholder="http://localhost:21645/TagService/Web/"
          />
          <button onClick={saveUrl}
            className={clsx('px-4 py-2 rounded-lg text-sm font-medium transition-colors',
              saved ? 'bg-green-500 text-white' : 'bg-primary text-white hover:bg-primary/90')}>
            {saved ? '✓ Enregistré' : 'Enregistrer'}
          </button>
          <button onClick={() => { setUrl(DEFAULT_URL) }}
            className="px-3 py-2 rounded-lg text-sm border border-gray-200 text-gray-500 hover:bg-gray-50">
            Défaut
          </button>
        </div>
      </div>

      {/* Lecture & sécurité */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-gray-700">Lecture &amp; sécurité</h2>
          <button
            onClick={readItems}
            disabled={reading}
            className="flex items-center gap-1.5 bg-primary text-white px-4 py-1.5 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-60"
          >
            {reading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
            {reading ? 'Lecture…' : 'Lire la platine'}
          </button>
        </div>

        {secError && (
          <div className="flex items-center gap-2 bg-red-50 border border-red-200 text-red-600 px-3 py-2 rounded-lg text-xs mb-2">
            <XCircle size={13} /> {secError}
          </div>
        )}
        {items.length === 0 && !reading && (
          <p className="text-sm text-gray-400 text-center py-4">
            Posez un document sur la platine puis cliquez sur "Lire".
          </p>
        )}

        {items.length > 0 && (
          <div className="space-y-2">
            {items.map(item => {
              const state = secState(item)
              const isWorking = securing === item.Id
              return (
                <div key={item.Id} className="flex items-center gap-3 p-3 rounded-xl border border-gray-100 bg-gray-50">
                  <div className="flex-1 min-w-0">
                    <p className="text-xs font-mono text-gray-700 truncate">{item.Id || ''}</p>
                    <p className="text-xs text-gray-400 mt-0.5">
                      {item.Tags.length} tag{item.Tags.length > 1 ? 's' : ''}
                      {item.Tags.length > 1 && <span className="ml-1 text-amber-500 font-medium">multi-support</span>}
                    </p>
                  </div>

                  <span className={clsx(
                    'text-xs font-medium px-2 py-0.5 rounded-full shrink-0',
                    state === 'secured'   ? 'bg-green-100 text-green-700' :
                    state === 'mixed'     ? 'bg-amber-100 text-amber-700' :
                                           'bg-red-100 text-red-600'
                  )}>
                    {state === 'secured' ? 'Sécurisé' : state === 'mixed' ? 'Mixte' : 'Non sécurisé'}
                  </span>

                  <button
                    onClick={() => toggleSecurity(item)}
                    disabled={isWorking}
                    className={clsx(
                      'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium shrink-0 transition-colors disabled:opacity-50',
                      state === 'secured'
                        ? 'bg-red-50 text-red-600 hover:bg-red-100 border border-red-200'
                        : 'bg-green-50 text-green-700 hover:bg-green-100 border border-green-200'
                    )}
                  >
                    {isWorking
                      ? <Loader2 size={12} className="animate-spin" />
                      : state === 'secured' ? <Unlock size={12} /> : <Lock size={12} />}
                    {state === 'secured' ? 'Désécuriser' : 'Sécuriser'}
                  </button>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Tests de connexion */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-4">Tests de connexion</h2>
        <div className="space-y-3">
          {[
            { key: 'connect',     label: 'ConnectReader',  fn: testConnect,     desc: 'Connecte le service à la platine' },
            { key: 'isConnected', label: 'IsConnected',    fn: testIsConnected, desc: 'Vérifie que la platine est connectée' },
            { key: 'isOnline',    label: 'IsOnline',       fn: testIsOnline,    desc: 'Vérifie que le service est en ligne' },
            { key: 'formats',     label: 'GetTagFormats',  fn: testFormats,     desc: 'Liste les formats de tags supportés' },
          ].map(({ key, label, fn, desc }) => (
            <div key={key} className="flex items-center gap-3">
              <button onClick={fn} disabled={tests[key]?.state === 'loading'}
                className="w-44 text-left px-3 py-1.5 border border-gray-200 rounded-lg text-sm font-mono hover:bg-gray-50 disabled:opacity-50 shrink-0">
                {label}
              </button>
              <StatusDot state={t(key).state} />
              <span className={clsx('text-xs', t(key).state === 'error' ? 'text-red-400' : 'text-gray-400')}>
                {t(key).msg ?? desc}
              </span>
            </div>
          ))}
        </div>

        {formats.length > 0 && (
          <div className="mt-4 border border-gray-100 rounded-xl overflow-hidden">
            <table className="w-full text-xs">
              <thead>
                <tr className="bg-gray-50 border-b border-gray-100">
                  <SortHeader label="ID" sortKey="Id" sort={formatsSort} onSort={formatsSortBy} className="px-3 py-2 text-left text-gray-500 font-medium" />
                  <SortHeader label="Nom" sortKey="Name" sort={formatsSort} onSort={formatsSortBy} className="px-3 py-2 text-left text-gray-500 font-medium" />
                  <SortHeader label="Type" sortKey="Type" sort={formatsSort} onSort={formatsSortBy} className="px-3 py-2 text-left text-gray-500 font-medium" />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {formatsSorted.map((f: any, i) => (
                  <tr key={i} className={f.Id === 768 ? 'bg-primary/5' : ''}>
                    <td className="px-3 py-1.5 font-mono">{f.Id}</td>
                    <td className="px-3 py-1.5 text-gray-700">{f.Name ?? ''}{f.Id === 768 && <span className="ml-2 text-primary font-semibold">(ISO recommandé)</span>}</td>
                    <td className="px-3 py-1.5 text-gray-400">{f.Type ?? ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Guide installation */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
          <Info size={15} className="text-primary" /> Prérequis par poste de travail
        </h2>
        <ol className="space-y-2 text-sm text-gray-600">
          {[
            'Installer staffConnect Link v1.31.005 (fichier setup.exe fourni par Bibliotheca)',
            'Connecter la platine RFID USB au poste',
            'Lancer le service staffConnect Link (icône dans la barre des tâches)',
            "Vérifier que le service répond sur http://localhost:21645 (bouton IsOnline ci-dessus)",
            "Ouvrir la page Platine RFID dans QuadriSIGB : cliquer Connecter",
          ].map((step, i) => (
            <li key={i} className="flex items-start gap-3">
              <span className="w-5 h-5 rounded-full bg-primary/10 text-primary text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">{i + 1}</span>
              <span>{step}</span>
            </li>
          ))}
        </ol>
        <div className="mt-4 p-3 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-700 flex gap-2">
          <Info size={13} className="shrink-0 mt-0.5" />
          <span>
            <strong>HTTPS et localhost :</strong> les navigateurs modernes (Chrome 94+, Firefox, Edge) autorisent les requêtes HTTP vers localhost depuis une page HTTPS. Si le service ne répond pas, vérifier que le firewall Windows n'est pas bloquant sur le port 21645.
          </span>
        </div>
      </div>

      {/* Automate SIP2 */}
      <div className="bg-white rounded-2xl border border-gray-100 p-5 opacity-75">
        <h2 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
          <MonitorSmartphone size={15} className="text-gray-400" />
          Automate de prêt (SIP2)
          <span className="text-xs bg-gray-100 text-gray-500 px-2 py-0.5 rounded-full font-normal">Roadmap v2</span>
        </h2>
        <p className="text-sm text-gray-400">
          L'intégration des automates de prêt (Bibliotheca, Bibliothèques+, etc.) passe par le protocole SIP2 (ANSI/NISO Z39.70).
          QuadriSIGB intégrera un serveur SIP2 en v2 : la configuration stunnel (port 1995 → TLS) sera gérée depuis cet écran.
        </p>
      </div>
    </div>
  )
}
