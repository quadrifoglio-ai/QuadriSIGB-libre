import { useState, useEffect } from 'react'
import {
  Webhook, Plus, Edit2, Trash2, Eye, Power, PowerOff,
  AlertCircle, CheckCircle2, Send, X, Copy, Clock,
} from 'lucide-react'
import { api } from '../lib/api'
import SortHeader from '../components/SortHeader'
import { useSort, type Accesseurs } from '../hooks/useSort'
import { demander, notifier } from '../lib/dialogue'

type Hook = {
  id: number
  nom: string
  description?: string
  url: string
  events: string[]
  actif: number
  timeout_ms: number
  secret_defined: boolean
  nb_livr_7j: number
  nb_echecs_7j: number
  derniere_livr: string | null
}

export default function AdminWebhooks() {
  const [hooks, setHooks] = useState<Hook[]>([])
  const [schema, setSchema] = useState<{ events: any[] } | null>(null)
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState<any | null>(null)
  const [showDel, setShowDel] = useState<Hook | null>(null)
  const [deliveries, setDeliveries] = useState<any[]>([])
  const [showSecret, setShowSecret] = useState<{ id: number; secret: string } | null>(null)
  const [pingResult, setPingResult] = useState<any>(null)
  const { sorted, sort, toggle: sortBy } = useSort<Hook>(hooks)

  useEffect(() => { loadAll() }, [])

  async function loadAll() {
    setLoading(true)
    try {
      const [hs, sc] = await Promise.all([
        api.get('/admin/webhooks').then(r => r.data),
        api.get('/admin/webhooks/schema').then(r => r.data),
      ])
      setHooks(hs); setSchema(sc)
    } finally { setLoading(false) }
  }

  async function toggle(h: Hook) {
    await api.put(`/admin/webhooks/${h.id}`, { actif: !h.actif })
    loadAll()
  }

  async function remove(h: Hook) {
    if (!await demander(`Supprimer le webhook « ${h.nom} » ?`)) return
    await api.delete(`/admin/webhooks/${h.id}`)
    loadAll()
  }

  async function openDeliveries(h: Hook) {
    setShowDel(h)
    const data = await api.get(`/admin/webhooks/${h.id}/deliveries`).then(r => r.data)
    setDeliveries(data)
  }

  async function pingHook(h: Hook) {
    setPingResult({ loading: true, webhook: h })
    try {
      const r = await api.post(`/admin/webhooks/${h.id}/test`).then(x => x.data)
      setPingResult({ result: r, webhook: h })
    } catch (e: any) {
      setPingResult({ error: e.message, webhook: h })
    }
  }

  async function save(h: any) {
    const body: any = {
      nom: h.nom, description: h.description || null,
      url: h.url, events: h.events || [],
      actif: h.actif !== undefined ? !!h.actif : true,
      timeout_ms: h.timeout_ms || 10000,
    }
    if (h.secret) body.secret = h.secret
    try {
      if (h.id) {
        await api.put(`/admin/webhooks/${h.id}`, body)
      } else {
        const r = await api.post('/admin/webhooks', body).then(x => x.data)
        // Afficher le secret généré
        if (r.secret) {
          setShowSecret({ id: r.id, secret: r.secret })
        }
      }
      setEditing(null)
      loadAll()
    } catch (e: any) {
      notifier('Erreur : ' + (e.response?.data?.detail || e.message), 'erreur')
    }
  }

  if (loading) return <div className="p-6 text-gray-500">Chargement…</div>

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="flex items-start justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
            <Webhook size={24} className="text-primary" />
            Webhooks
          </h1>
          <p className="text-sm text-gray-600 mt-1">
            Recevez une notification HTTP POST à chaque événement métier auquel vous êtes abonné.
            Voir la documentation pour le format des payloads et la vérification de signature HMAC.
          </p>
        </div>
        <button
          onClick={() => setEditing({ actif: 1, events: [], timeout_ms: 10000 })}
          className="bg-primary text-white px-4 py-2 rounded-lg hover:bg-primary-dark flex items-center gap-2"
        >
          <Plus size={16} /> Nouveau webhook
        </button>
      </div>

      {hooks.length === 0 ? (
        <div className="bg-gray-50 border border-gray-200 rounded-lg p-6 text-center">
          <Webhook size={32} className="mx-auto mb-3 text-gray-400" />
          <p className="text-gray-800 font-medium mb-1">Aucun webhook configuré</p>
          <p className="text-sm text-gray-500">
            Créez un webhook pour relayer les événements métier vers un système tiers.
          </p>
        </div>
      ) : (
        <table className="w-full border-collapse bg-white rounded-lg shadow-sm overflow-hidden">
          <thead>
            <tr className="bg-gray-100 text-left text-xs uppercase tracking-wide text-gray-600">
              <SortHeader label="État" sortKey="actif" sort={sort} onSort={sortBy} className="p-3" />
              <SortHeader label="Nom" sortKey="nom" sort={sort} onSort={sortBy} className="p-3" />
              <SortHeader label="URL" sortKey="url" sort={sort} onSort={sortBy} className="p-3" />
              <th className="p-3">Événements</th>
              <SortHeader label="7 jours" sortKey="nb_livr_7j" sort={sort} onSort={sortBy} className="p-3 text-right" />
              <SortHeader label="Dernière" sortKey="derniere_livr" sort={sort} onSort={sortBy} className="p-3" />
              <th className="p-3"></th>
            </tr>
          </thead>
          <tbody>
            {sorted.map(h => (
              <tr key={h.id} className="border-t hover:bg-gray-50">
                <td className="p-3">
                  <button onClick={() => toggle(h)}
                    className={h.actif ? 'text-emerald-600' : 'text-gray-400'}
                    title={h.actif ? 'Désactiver' : 'Activer'}>
                    {h.actif ? <Power size={18}/> : <PowerOff size={18}/>}
                  </button>
                </td>
                <td className="p-3 font-medium text-gray-900">
                  {h.nom}
                  {h.description && <div className="text-xs text-gray-500 mt-0.5">{h.description}</div>}
                </td>
                <td className="p-3 text-xs font-mono text-gray-700 max-w-xs truncate" title={h.url}>
                  {h.url}
                </td>
                <td className="p-3 text-xs">
                  {h.events.length === 0
                    ? <span className="text-gray-400 italic">aucun</span>
                    : h.events.slice(0, 3).map(e => (
                      <span key={e} className="inline-block bg-gray-100 text-gray-700 px-2 py-0.5 rounded mr-1 mb-1">
                        {schema?.events.find(x => x.event_type === e)?.label || e}
                      </span>
                    ))}
                  {h.events.length > 3 && <span className="text-gray-500">+{h.events.length - 3}</span>}
                </td>
                <td className="p-3 text-right text-sm">
                  <span className="font-medium">{h.nb_livr_7j}</span>
                  {h.nb_echecs_7j > 0 && (
                    <span className="text-red-600 ml-2">
                      <AlertCircle size={12} className="inline"/> {h.nb_echecs_7j} échec{h.nb_echecs_7j > 1 ? 's' : ''}
                    </span>
                  )}
                </td>
                <td className="p-3 text-sm text-gray-600">
                  {h.derniere_livr ? new Date(h.derniere_livr).toLocaleString('fr-FR') : ''}
                </td>
                <td className="p-3 text-right">
                  <div className="flex gap-1 justify-end">
                    <button onClick={() => pingHook(h)}
                      className="p-1.5 text-blue-600 hover:bg-blue-50 rounded" title="Envoyer un ping de test">
                      <Send size={16}/>
                    </button>
                    <button onClick={() => openDeliveries(h)}
                      className="p-1.5 text-gray-600 hover:bg-gray-200 rounded" title="Historique livraisons">
                      <Eye size={16}/>
                    </button>
                    <button onClick={() => setEditing(h)}
                      className="p-1.5 text-gray-600 hover:bg-gray-200 rounded" title="Modifier">
                      <Edit2 size={16}/>
                    </button>
                    <button onClick={() => remove(h)}
                      className="p-1.5 text-red-600 hover:bg-red-50 rounded" title="Supprimer">
                      <Trash2 size={16}/>
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {editing && schema && (
        <WebhookEditor
          hook={editing}
          schema={schema}
          onCancel={() => setEditing(null)}
          onSave={save}
        />
      )}

      {showDel && (
        <DeliveryPanel
          hook={showDel}
          deliveries={deliveries}
          onClose={() => { setShowDel(null); setDeliveries([]) }}
        />
      )}

      {showSecret && (
        <SecretPanel secret={showSecret.secret} onClose={() => setShowSecret(null)} />
      )}

      {pingResult && (
        <PingResultPanel result={pingResult} onClose={() => setPingResult(null)} />
      )}
    </div>
  )
}

// ─── Éditeur ────────────────────────────────────────────────────────────────

function WebhookEditor({ hook, schema, onCancel, onSave }: any) {
  const [h, setH] = useState<any>(hook)

  function toggleEvent(ev: string) {
    const events = h.events || []
    setH({ ...h, events: events.includes(ev) ? events.filter((e: string) => e !== ev) : [...events, ev] })
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-2xl w-[800px] max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between p-5 border-b">
          <h2 className="text-lg font-bold">{h.id ? 'Modifier' : 'Nouveau'} webhook</h2>
          <button onClick={onCancel} className="text-gray-400 hover:text-gray-700"><X/></button>
        </div>

        <div className="p-6 space-y-5">
          <label className="block">
            <span className="text-sm font-medium text-gray-700">Nom</span>
            <input value={h.nom || ''} onChange={e => setH({ ...h, nom: e.target.value })}
              className="mt-1 w-full border rounded-lg px-3 py-2"/>
          </label>

          <label className="block">
            <span className="text-sm font-medium text-gray-700">Description (facultative)</span>
            <textarea value={h.description || ''} rows={2}
              onChange={e => setH({ ...h, description: e.target.value })}
              className="mt-1 w-full border rounded-lg px-3 py-2"/>
          </label>

          <label className="block">
            <span className="text-sm font-medium text-gray-700">URL</span>
            <input value={h.url || ''} onChange={e => setH({ ...h, url: e.target.value })}
              placeholder="https://exemple.unilim.fr/webhook/quadrisigb"
              className="mt-1 w-full border rounded-lg px-3 py-2 font-mono text-sm"/>
          </label>

          <label className="block">
            <span className="text-sm font-medium text-gray-700">Secret de signature (facultatif)</span>
            <input value={h.secret || ''} onChange={e => setH({ ...h, secret: e.target.value })}
              placeholder={h.secret_defined ? '(défini : laissez vide pour conserver)' : '(auto-généré si vide)'}
              className="mt-1 w-full border rounded-lg px-3 py-2 font-mono text-sm"/>
            <p className="text-xs text-gray-500 mt-1">
              Utilisé pour signer chaque payload en HMAC-SHA256 dans l'en-tête <code>X-QuadriSIGB-Signature</code>.
            </p>
          </label>

          <div>
            <span className="text-sm font-medium text-gray-700 block mb-2">Événements auxquels s'abonner</span>
            <div className="grid grid-cols-2 gap-2 bg-gray-50 border rounded-lg p-3 max-h-64 overflow-y-auto">
              {schema.events.map((ev: any) => (
                <label key={ev.event_type} className="flex items-center gap-2 text-sm">
                  <input type="checkbox"
                    checked={(h.events || []).includes(ev.event_type)}
                    onChange={() => toggleEvent(ev.event_type)}/>
                  <span>{ev.label}</span>
                </label>
              ))}
            </div>
            <p className="text-xs text-gray-500 mt-1">
              Cochez les événements pour lesquels ce webhook doit être appelé.
            </p>
          </div>

          <label className="block">
            <span className="text-sm font-medium text-gray-700">Timeout de livraison (ms)</span>
            <input type="number" value={h.timeout_ms || 10000}
              onChange={e => setH({ ...h, timeout_ms: parseInt(e.target.value) || 10000 })}
              className="mt-1 w-full border rounded-lg px-3 py-2" min={1000} max={60000}/>
          </label>

          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={!!h.actif}
              onChange={e => setH({ ...h, actif: e.target.checked ? 1 : 0 })}/>
            Webhook actif
          </label>
        </div>

        <div className="flex justify-end gap-3 p-5 border-t bg-gray-50">
          <button onClick={onCancel} className="px-4 py-2 text-gray-600 hover:bg-gray-200 rounded-lg">
            Annuler
          </button>
          <button onClick={() => onSave(h)}
            disabled={!h.nom || !h.url}
            className="bg-primary text-white px-5 py-2 rounded-lg hover:bg-primary-dark disabled:opacity-40">
            {h.id ? 'Enregistrer' : 'Créer le webhook'}
          </button>
        </div>
      </div>
    </div>
  )
}

// ─── Panneau livraisons ─────────────────────────────────────────────────────

/** La dernière colonne affiche l'erreur quand il y en a une, sinon l'extrait de réponse. */
const ACCESSEURS_LIVRAISONS: Accesseurs<any> = {
  reponse: (d: any) => d.error || d.response_excerpt,
}

function DeliveryPanel({ hook, deliveries, onClose }: any) {
  const { sorted: livraisonsSorted, sort: livraisonsSort, toggle: livraisonsSortBy } =
    useSort<any>(deliveries, 'delivered_at', 'desc', ACCESSEURS_LIVRAISONS)
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-2xl w-[1000px] max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between p-5 border-b">
          <h2 className="text-lg font-bold">Livraisons : {hook.nom}</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X/></button>
        </div>
        <div className="p-5">
          {deliveries.length === 0 ? (
            <p className="text-center text-gray-500 py-10">Aucune livraison récente.</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase text-gray-500 border-b">
                  <SortHeader label="Date" sortKey="delivered_at" sort={livraisonsSort} onSort={livraisonsSortBy} className="py-2" />
                  <SortHeader label="Événement" sortKey="event_type" sort={livraisonsSort} onSort={livraisonsSortBy} className="py-2" />
                  <SortHeader label="Statut" sortKey="status_code" sort={livraisonsSort} onSort={livraisonsSortBy} className="py-2" />
                  <SortHeader label="Durée" sortKey="duration_ms" sort={livraisonsSort} onSort={livraisonsSortBy} className="py-2" />
                  <SortHeader label="Réponse / Erreur" sortKey="reponse" sort={livraisonsSort} onSort={livraisonsSortBy} className="py-2" />
                </tr>
              </thead>
              <tbody>
                {livraisonsSorted.map((d: any) => (
                  <tr key={d.id} className="border-b">
                    <td className="py-2">{new Date(d.delivered_at).toLocaleString('fr-FR')}</td>
                    <td className="py-2 text-gray-600 font-mono text-xs">{d.event_type}</td>
                    <td className="py-2">
                      {d.succeeded ? (
                        <span className="inline-flex items-center gap-1 text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded text-xs">
                          <CheckCircle2 size={12}/> {d.status_code}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-red-700 bg-red-50 px-2 py-0.5 rounded text-xs">
                          <AlertCircle size={12}/> {d.status_code || 'err'}
                        </span>
                      )}
                    </td>
                    <td className="py-2 text-gray-600 text-xs"><Clock size={10} className="inline"/> {d.duration_ms} ms</td>
                    <td className="py-2 text-xs text-gray-700 max-w-md truncate" title={d.response_excerpt || d.error}>
                      {d.error ? <span className="text-red-600">{d.error}</span> : d.response_excerpt || ''}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  )
}

// ─── Affichage secret après création ─────────────────────────────────────────

function SecretPanel({ secret, onClose }: { secret: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false)
  function copy() {
    navigator.clipboard.writeText(secret)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-2xl w-[600px]">
        <div className="flex items-center justify-between p-5 border-b">
          <h2 className="text-lg font-bold">Secret de signature</h2>
        </div>
        <div className="p-6 space-y-4">
          <p className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg p-3">
            <strong>Important :</strong> ce secret ne sera plus affiché.
            Copiez-le dès maintenant dans le système qui reçoit les webhooks.
          </p>
          <div className="bg-gray-900 text-green-300 font-mono text-xs p-4 rounded-lg break-all">
            {secret}
          </div>
          <button onClick={copy}
            className="w-full bg-primary text-white py-2 rounded-lg flex items-center justify-center gap-2">
            <Copy size={16}/> {copied ? 'Copié !' : 'Copier le secret'}
          </button>
        </div>
        <div className="flex justify-end p-5 border-t bg-gray-50">
          <button onClick={onClose} className="bg-gray-700 text-white px-5 py-2 rounded-lg">
            J'ai copié le secret
          </button>
        </div>
      </div>
    </div>
  )
}

// ─── Résultat de ping ───────────────────────────────────────────────────────

function PingResultPanel({ result, onClose }: { result: any; onClose: () => void }) {
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-2xl w-[600px]">
        <div className="flex items-center justify-between p-5 border-b">
          <h2 className="text-lg font-bold">Test : {result.webhook.nom}</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X/></button>
        </div>
        <div className="p-6">
          {result.loading ? (
            <p className="text-center text-gray-500 py-8">Envoi du ping…</p>
          ) : result.error ? (
            <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700">
              <strong>Erreur : </strong>{result.error}
            </div>
          ) : result.result?.succeeded ? (
            <div className="space-y-3">
              <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-4">
                <CheckCircle2 className="text-emerald-600 inline mr-2"/>
                <strong className="text-emerald-800">Succès : HTTP {result.result.status_code}</strong>
                <p className="text-xs text-emerald-700 mt-1">Durée : {result.result.duration_ms} ms</p>
              </div>
              {result.result.response_excerpt && (
                <div>
                  <p className="text-sm font-medium text-gray-700 mb-1">Réponse du serveur</p>
                  <pre className="bg-gray-900 text-green-300 text-xs p-3 rounded-lg overflow-x-auto max-h-48">
                    {result.result.response_excerpt}
                  </pre>
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <div className="bg-red-50 border border-red-200 rounded-lg p-4">
                <AlertCircle className="text-red-600 inline mr-2"/>
                <strong className="text-red-800">Échec</strong>
                {result.result?.status_code && <p className="text-xs text-red-700 mt-1">HTTP {result.result.status_code}</p>}
                {result.result?.error && <p className="text-xs text-red-700 mt-1">{result.result.error}</p>}
              </div>
              {result.result?.response_excerpt && (
                <pre className="bg-gray-900 text-red-300 text-xs p-3 rounded-lg overflow-x-auto max-h-48">
                  {result.result.response_excerpt}
                </pre>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
