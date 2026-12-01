import { useState, useEffect } from 'react'
import {
  Zap, Plus, Edit2, Trash2, Play, Eye, PowerOff, Power,
  AlertCircle, CheckCircle2, Clock, ArrowRight, Info, X,
} from 'lucide-react'
import { api } from '../lib/api'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { demander, notifier } from '../lib/dialogue'

type Rule = {
  id: number
  nom: string
  description?: string
  event_type: string
  condition_json: any
  action_json: any
  actif: number
  nb_exec_7j: number
  nb_erreurs_7j: number
  derniere_exec: string | null
}

type Schema = {
  events: { event_type: string; label: string; entity: string; fields: any[] }[]
  operators: { op: string; label: string; types: string[] }[]
  actions: { type: string; label: string; params: string[] }[]
}

export default function AdminRules() {
  const [rules, setRules] = useState<Rule[]>([])
  const [schema, setSchema] = useState<Schema | null>(null)
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState<Partial<Rule> | null>(null)
  const [showExec, setShowExec] = useState<Rule | null>(null)
  const [execs, setExecs] = useState<any[]>([])
  const [dryResult, setDryResult] = useState<any>(null)
  const sReg = useSort<Rule>(rules)

  useEffect(() => { loadAll() }, [])

  async function loadAll() {
    setLoading(true)
    try {
      const [rs, sc] = await Promise.all([
        api.get('/admin/rules').then(r => r.data),
        api.get('/admin/rules/schema').then(r => r.data),
      ])
      setRules(rs); setSchema(sc)
    } finally { setLoading(false) }
  }

  async function toggleActif(r: Rule) {
    await api.put(`/admin/rules/${r.id}`, { actif: r.actif ? false : true })
    loadAll()
  }

  async function remove(r: Rule) {
    if (!await demander(`Supprimer la règle « ${r.nom} » ? Cette action est irréversible.`)) return
    await api.delete(`/admin/rules/${r.id}`)
    loadAll()
  }

  async function openExec(r: Rule) {
    setShowExec(r)
    const data = await api.get(`/admin/rules/${r.id}/executions?limit=100`).then(x => x.data)
    setExecs(data)
  }

  async function doDryRun(ev: string, cond: any) {
    const data = await api.post('/admin/rules/dry-run', {
      event_type: ev, condition_json: cond, days: 7,
    }).then(r => r.data)
    setDryResult(data)
  }

  function save(r: Partial<Rule>) {
    const body = {
      nom: r.nom,
      description: r.description,
      event_type: r.event_type,
      condition_json: r.condition_json,
      action_json: r.action_json,
      actif: r.actif !== undefined ? !!r.actif : true,
    }
    const prom = r.id
      ? api.put(`/admin/rules/${r.id}`, body)
      : api.post('/admin/rules', body)
    prom.then(() => { setEditing(null); loadAll() })
      .catch(e => notifier('Erreur : ' + (e.response?.data?.detail || e.message), 'erreur'))
  }

  if (loading) return <div className="p-6 text-gray-500">Chargement…</div>

  return (
    <div className="p-6 max-w-7xl mx-auto">
      <div className="flex items-start justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
            <Zap size={24} className="text-primary" />
            Automatismes de règles
          </h1>
          <p className="text-sm text-gray-600 mt-1">
            Définissez des règles <em>quand X survient, alors faire Y</em> pour automatiser les tâches répétitives.
            Voir la documentation intégrée pour le détail.
          </p>
        </div>
        <button
          onClick={() => setEditing({ actif: 1, action_json: { type: 'email' } })}
          className="bg-primary text-white px-4 py-2 rounded-lg hover:bg-primary-dark flex items-center gap-2"
        >
          <Plus size={16} /> Nouvelle règle
        </button>
      </div>

      {rules.length === 0 ? (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-6 text-center">
          <Info size={32} className="mx-auto mb-3 text-amber-600" />
          <p className="text-gray-800 font-medium mb-1">Aucune règle configurée</p>
          <p className="text-sm text-gray-600">
            Créez votre première règle pour automatiser les tâches récurrentes : envoi d'alerte,
            suspension, création de ticket, appel webhook.
          </p>
        </div>
      ) : (
        <table className="w-full border-collapse bg-white rounded-lg shadow-sm overflow-hidden">
          <thead>
            <tr className="bg-gray-100 text-left text-xs uppercase tracking-wide text-gray-600">
              <SortHeader label="État" sortKey="actif" sort={sReg.sort} onSort={sReg.toggle} className="p-3" />
              <SortHeader label="Nom" sortKey="nom" sort={sReg.sort} onSort={sReg.toggle} className="p-3" />
              <SortHeader label="Déclencheur" sortKey="event_type" sort={sReg.sort} onSort={sReg.toggle} className="p-3" />
              <th className="p-3">Action</th>
              <SortHeader label="7 jours" sortKey="nb_exec_7j" sort={sReg.sort} onSort={sReg.toggle} className="p-3 text-right" />
              <SortHeader label="Dernière exécution" sortKey="derniere_exec" sort={sReg.sort} onSort={sReg.toggle} className="p-3" />
              <th className="p-3"></th>
            </tr>
          </thead>
          <tbody>
            {sReg.sorted.map(r => (
              <tr key={r.id} className="border-t hover:bg-gray-50">
                <td className="p-3">
                  <button onClick={() => toggleActif(r)}
                    className={r.actif ? 'text-emerald-600' : 'text-gray-400'}
                    title={r.actif ? 'Désactiver' : 'Activer'}>
                    {r.actif ? <Power size={18}/> : <PowerOff size={18}/>}
                  </button>
                </td>
                <td className="p-3 font-medium text-gray-900">
                  {r.nom}
                  {r.description && <div className="text-xs text-gray-500 mt-0.5">{r.description}</div>}
                </td>
                <td className="p-3 text-sm">
                  {schema?.events.find(e => e.event_type === r.event_type)?.label || r.event_type}
                </td>
                <td className="p-3 text-sm">
                  {schema?.actions.find(a => a.type === r.action_json?.type)?.label || r.action_json?.type}
                </td>
                <td className="p-3 text-right text-sm">
                  <span className="font-medium">{r.nb_exec_7j}</span>
                  {r.nb_erreurs_7j > 0 && (
                    <span className="text-red-600 ml-2">
                      <AlertCircle size={12} className="inline"/> {r.nb_erreurs_7j} erreur{r.nb_erreurs_7j > 1 ? 's' : ''}
                    </span>
                  )}
                </td>
                <td className="p-3 text-sm text-gray-600">
                  {r.derniere_exec ? new Date(r.derniere_exec).toLocaleString('fr-FR') : ''}
                </td>
                <td className="p-3 text-right">
                  <div className="flex gap-1 justify-end">
                    <button onClick={() => openExec(r)}
                      className="p-1.5 text-gray-600 hover:bg-gray-200 rounded" title="Historique">
                      <Eye size={16}/>
                    </button>
                    <button onClick={() => setEditing(r)}
                      className="p-1.5 text-gray-600 hover:bg-gray-200 rounded" title="Modifier">
                      <Edit2 size={16}/>
                    </button>
                    <button onClick={() => remove(r)}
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
        <RuleEditor
          rule={editing}
          schema={schema}
          onCancel={() => { setEditing(null); setDryResult(null) }}
          onSave={save}
          onDryRun={doDryRun}
          dryResult={dryResult}
        />
      )}

      {showExec && (
        <ExecPanel rule={showExec} executions={execs} onClose={() => { setShowExec(null); setExecs([]) }} />
      )}
    </div>
  )
}

// ─── Éditeur ────────────────────────────────────────────────────────────────

function RuleEditor({ rule, schema, onCancel, onSave, onDryRun, dryResult }: {
  rule: Partial<Rule>
  schema: Schema
  onCancel: () => void
  onSave: (r: Partial<Rule>) => void
  onDryRun: (ev: string, cond: any) => void
  dryResult: any
}) {
  const [r, setR] = useState<Partial<Rule>>(rule)
  const event = schema.events.find(e => e.event_type === r.event_type)
  const action = schema.actions.find(a => a.type === r.action_json?.type)

  function setCond(patch: any) {
    const cond = { ...(r.condition_json || {}), ...patch }
    setR({ ...r, condition_json: cond })
  }

  function setAction(patch: any) {
    setR({ ...r, action_json: { ...(r.action_json || {}), ...patch } })
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-2xl w-[900px] max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between p-5 border-b">
          <h2 className="text-lg font-bold">{r.id ? 'Modifier' : 'Nouvelle'} règle</h2>
          <button onClick={onCancel} className="text-gray-400 hover:text-gray-700"><X/></button>
        </div>

        <div className="p-6 space-y-6">
          {/* Identité */}
          <section>
            <h3 className="font-bold text-sm text-gray-600 uppercase tracking-wide mb-3">1. Identité</h3>
            <label className="block mb-3">
              <span className="text-sm font-medium text-gray-700">Nom de la règle</span>
              <input value={r.nom || ''} onChange={e => setR({ ...r, nom: e.target.value })}
                className="mt-1 w-full border rounded-lg px-3 py-2"
                placeholder="ex : Alerte fonds jeunesse sur nouvelle suggestion"/>
            </label>
            <label className="block">
              <span className="text-sm font-medium text-gray-700">Description (facultative)</span>
              <textarea value={r.description || ''} onChange={e => setR({ ...r, description: e.target.value })}
                rows={2} className="mt-1 w-full border rounded-lg px-3 py-2"
                placeholder="À quoi sert cette règle ?"/>
            </label>
          </section>

          {/* Déclencheur */}
          <section>
            <h3 className="font-bold text-sm text-gray-600 uppercase tracking-wide mb-3">2. Déclencheur</h3>
            <select value={r.event_type || ''} onChange={e => setR({ ...r, event_type: e.target.value, condition_json: {} })}
              className="w-full border rounded-lg px-3 py-2">
              <option value="">Choisir un événement</option>
              {schema.events.map(ev => (
                <option key={ev.event_type} value={ev.event_type}>{ev.label}</option>
              ))}
            </select>
          </section>

          {/* Condition */}
          {event && event.fields.length > 0 && (
            <section>
              <h3 className="font-bold text-sm text-gray-600 uppercase tracking-wide mb-3">3. Condition (facultative)</h3>
              <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
                <p className="text-xs text-gray-500 mb-3">
                  Laissez vide pour exécuter la règle <strong>à chaque événement</strong>. Ajoutez une condition
                  pour ne déclencher que dans certains cas précis.
                </p>
                <div className="grid grid-cols-3 gap-2">
                  <select value={r.condition_json?.field || ''} onChange={e => setCond({ field: e.target.value })}
                    className="border rounded px-2 py-1.5 text-sm">
                    <option value="">Champ</option>
                    {event.fields.map(f => (
                      <option key={f.field} value={f.field}>{f.label}</option>
                    ))}
                  </select>
                  <select value={r.condition_json?.op || ''} onChange={e => setCond({ op: e.target.value })}
                    className="border rounded px-2 py-1.5 text-sm">
                    <option value="">Opérateur</option>
                    {schema.operators.map(o => (
                      <option key={o.op} value={o.op}>{o.label}</option>
                    ))}
                  </select>
                  <input value={r.condition_json?.valeur ?? ''} onChange={e => setCond({ valeur: e.target.value })}
                    placeholder="Valeur"
                    className="border rounded px-2 py-1.5 text-sm"/>
                </div>
              </div>
              {r.event_type && (
                <div className="mt-3 flex items-center justify-between">
                  <button onClick={() => onDryRun(r.event_type!, r.condition_json)}
                    className="text-primary text-sm flex items-center gap-1 hover:underline">
                    <Play size={14}/> Tester sur les 7 derniers jours
                  </button>
                  {dryResult && (
                    <span className="text-sm text-gray-700">
                      {dryResult.would_match} correspondance{dryResult.would_match > 1 ? 's' : ''} sur {dryResult.total_events_observed} événement{dryResult.total_events_observed > 1 ? 's' : ''}
                    </span>
                  )}
                </div>
              )}
            </section>
          )}

          {/* Action */}
          <section>
            <h3 className="font-bold text-sm text-gray-600 uppercase tracking-wide mb-3">4. Action</h3>
            <select value={r.action_json?.type || ''} onChange={e => setR({ ...r, action_json: { type: e.target.value } })}
              className="w-full border rounded-lg px-3 py-2 mb-3">
              <option value="">Choisir une action</option>
              {schema.actions.map(a => (
                <option key={a.type} value={a.type}>{a.label}</option>
              ))}
            </select>

            {action && (
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 space-y-3">
                {action.params.map(p => (
                  <label key={p} className="block">
                    <span className="text-sm font-medium text-gray-700 capitalize">{p.replace('_', ' ')}</span>
                    {p === 'corps' || p === 'motif' ? (
                      <textarea rows={3}
                        value={r.action_json?.[p] || ''}
                        onChange={e => setAction({ [p]: e.target.value })}
                        className="mt-1 w-full border rounded-lg px-3 py-2 text-sm font-mono"
                        placeholder="Utilisable : {{ usager.nom }}, {{ exemplaire.titre }}, etc."/>
                    ) : (
                      <input value={r.action_json?.[p] || ''}
                        onChange={e => setAction({ [p]: e.target.value })}
                        className="mt-1 w-full border rounded-lg px-3 py-2 text-sm"
                        placeholder={p === 'destinataire' ? 'email@exemple.fr (ou {{ usager.email }})' : ''}/>
                    )}
                  </label>
                ))}
                <p className="text-xs text-blue-800 bg-blue-100 rounded px-2 py-1">
                  Les placeholders <code>{'{{ champ }}'}</code> sont remplacés dynamiquement avec les données de l'événement.
                </p>
              </div>
            )}
          </section>

          {/* Actif */}
          <section>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={!!r.actif}
                onChange={e => setR({ ...r, actif: e.target.checked ? 1 : 0 })}/>
              Règle active
            </label>
          </section>
        </div>

        <div className="flex justify-end gap-3 p-5 border-t bg-gray-50">
          <button onClick={onCancel} className="px-4 py-2 text-gray-600 hover:bg-gray-200 rounded-lg">
            Annuler
          </button>
          <button onClick={() => onSave(r)}
            disabled={!r.nom || !r.event_type || !r.action_json?.type}
            className="bg-primary text-white px-5 py-2 rounded-lg hover:bg-primary-dark disabled:opacity-40">
            {r.id ? 'Enregistrer' : 'Créer la règle'}
          </button>
        </div>
      </div>
    </div>
  )
}

// ─── Panneau historique ─────────────────────────────────────────────────────

function ExecPanel({ rule, executions, onClose }: {
  rule: Rule; executions: any[]; onClose: () => void
}) {
  const sExec = useSort<any>(executions)
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-2xl w-[900px] max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between p-5 border-b">
          <h2 className="text-lg font-bold">Historique : {rule.nom}</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X/></button>
        </div>
        <div className="p-5">
          {executions.length === 0 ? (
            <p className="text-center text-gray-500 py-10">Aucune exécution récente.</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase text-gray-500 border-b">
                  <SortHeader label="Date" sortKey="executed_at" sort={sExec.sort} onSort={sExec.toggle} className="py-2" />
                  <SortHeader label="Entité" sortKey="entity_id" sort={sExec.sort} onSort={sExec.toggle} className="py-2" />
                  <SortHeader label="Matché" sortKey="matched" sort={sExec.sort} onSort={sExec.toggle} className="py-2" />
                  <SortHeader label="Exécuté" sortKey="executed" sort={sExec.sort} onSort={sExec.toggle} className="py-2" />
                  <SortHeader label="Erreur" sortKey="error" sort={sExec.sort} onSort={sExec.toggle} className="py-2" />
                </tr>
              </thead>
              <tbody>
                {sExec.sorted.map(e => (
                  <tr key={e.id} className="border-b">
                    <td className="py-2">{new Date(e.executed_at).toLocaleString('fr-FR')}</td>
                    <td className="py-2 text-gray-600">{e.entity_id || ''}</td>
                    <td className="py-2">{e.matched ? <CheckCircle2 size={14} className="text-emerald-600"/> : ''}</td>
                    <td className="py-2">{e.executed ? <CheckCircle2 size={14} className="text-emerald-600"/> : ''}</td>
                    <td className="py-2 text-xs text-red-600">{e.error || ''}</td>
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
