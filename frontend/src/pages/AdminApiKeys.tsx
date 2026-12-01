import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { KeyRound, Plus, Trash2, Power, Copy, Check, AlertTriangle, Shield } from 'lucide-react'
import { clsx } from 'clsx'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import ChoixSites from '../components/ChoixSites'
import { useSite } from '../contexts/SiteContext'

const MODULES = [
  { key: 'catalogage',  label: 'Catalogage' },
  { key: 'circulation', label: 'Circulation' },
  { key: 'usagers',     label: 'Usagers' },
  { key: 'periodiques', label: 'Périodiques' },
  { key: 'rfid',        label: 'RFID' },
  { key: 'parametres',  label: 'Paramètres' },
]

interface ApiKey {
  id: number
  nom: string
  key_prefix: string
  permissions: Record<string, boolean>
  reseau_entier: boolean
  sites_access: number[]
  created_at: string | null
  last_used_at: string | null
  actif: boolean
}

function fmtDate(s: string | null) {
  if (!s) return ''
  return new Date(s).toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

export default function AdminApiKeys() {
  const uid = useId()
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [nom, setNom] = useState('')
  const [perms, setPerms] = useState<Record<string, boolean>>(
    Object.fromEntries(MODULES.map(m => [m.key, false]))
  )
  const [newKey, setNewKey] = useState<string | null>(null)
  const [reseauEntier, setReseauEntier] = useState(false)
  const [sitesCle, setSitesCle] = useState<number[]>([])
  const [erreur, setErreur] = useState('')
  const [aSupprimer, setASupprimer] = useState<number | null>(null)
  const [edition, setEdition] = useState<{ id: number; reseau_entier: boolean; sites_access: number[] } | null>(null)
  const { sites } = useSite()
  const [copied, setCopied] = useState(false)

  const { data: keys = [], isLoading } = useQuery<ApiKey[]>({
    queryKey: ['api-keys'],
    queryFn: () => axios.get('/api/admin/api-keys').then(r => r.data),
  })
  const { sorted, sort, toggle: sortBy } = useSort<ApiKey>(keys)

  const perimetreMut = useMutation({
    mutationFn: () => axios.put(`/api/admin/api-keys/${edition!.id}/perimetre`, { reseau_entier: edition!.reseau_entier, sites_access: edition!.sites_access }),
    onSuccess: () => { setEdition(null); setErreur(''); qc.invalidateQueries({ queryKey: ['api-keys'] }) },
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? "L'enregistrement a échoué"),
  })
  const createMut = useMutation({
    mutationFn: () => axios.post('/api/admin/api-keys', { nom, permissions: perms, reseau_entier: reseauEntier, sites_access: sitesCle }),
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? 'La création a échoué'),
    onSuccess: (res) => {
      setNewKey(res.data.key)
      setNom('')
      setReseauEntier(false)
      setSitesCle([])
      setErreur('')
      setPerms(Object.fromEntries(MODULES.map(m => [m.key, false])))
      setShowCreate(false)
      qc.invalidateQueries({ queryKey: ['api-keys'] })
    },
  })

  const toggleMut = useMutation({
    mutationFn: (id: number) => axios.patch(`/api/admin/api-keys/${id}/toggle`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['api-keys'] }),
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/api-keys/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['api-keys'] }),
  })

  function copyKey() {
    if (!newKey) return
    navigator.clipboard.writeText(newKey)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-bold text-gray-900 flex items-center gap-2">
            <KeyRound size={18} className="text-primary"/>Clés API
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">Accès interopérabilité pour systèmes tiers (portails, scripts, connecteurs)</p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 transition-colors">
          <Plus size={14}/>Nouvelle clé
        </button>
      </div>

      {/* Bannière clé fraîchement créée */}
      {newKey && (
        <div className="bg-green-50 border border-green-200 rounded-xl p-4 space-y-3">
          <div className="flex items-center gap-2 text-green-800 font-semibold text-sm">
            <AlertTriangle size={15}/>Copiez cette clé maintenant : elle ne sera plus affichée
          </div>
          <div className="flex items-center gap-2">
            <code className="flex-1 bg-white border border-green-200 rounded-lg px-3 py-2 text-sm font-mono text-green-900 select-all break-all">
              {newKey}
            </code>
            <button onClick={copyKey}
              className="shrink-0 flex items-center gap-1.5 px-3 py-2 bg-green-600 text-white rounded-lg text-sm hover:bg-green-700 transition-colors">
              {copied ? <Check size={14}/> : <Copy size={14}/>}
              {copied ? 'Copié !' : 'Copier'}
            </button>
          </div>
          <button onClick={() => setNewKey(null)} className="text-xs text-green-700 hover:text-green-900 underline">
            J'ai copié la clé : fermer
          </button>
        </div>
      )}

      {/* Formulaire création */}
      {showCreate && (
        <div className="bg-white border border-gray-200 rounded-xl p-5 space-y-4">
          <h2 className="text-sm font-semibold text-gray-800">Nouvelle clé API</h2>
          <div>
            <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Nom / description</label>
            <input
              id={`${uid}-1`}
              value={nom} onChange={e => setNom(e.target.value)}
              placeholder="ex : Portail usager, Script stats, Connecteur RH…"
              className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"/>
          </div>
          <div role="group" aria-labelledby={`${uid}-modules`}>
            <span id={`${uid}-modules`} className="text-xs text-gray-500 mb-2 block">Accès aux modules</span>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {MODULES.map(m => (
                <label key={m.key} className="flex items-center gap-2 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={perms[m.key] ?? false}
                    onChange={e => setPerms(p => ({ ...p, [m.key]: e.target.checked }))}
                    className="rounded border-gray-300 text-primary focus:ring-primary/30"/>
                  <span className="text-sm text-gray-700">{m.label}</span>
                </label>
              ))}
            </div>
          </div>
          <div className="space-y-2">
            <label className="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
              <input type="checkbox" checked={reseauEntier} onChange={e => setReseauEntier(e.target.checked)} className="rounded" />
              Cette clé couvre tout le réseau
            </label>
            {!reseauEntier && (
              <ChoixSites valeur={sitesCle} onChange={setSitesCle} aide="Cochez au moins une bibliothèque : la clé n'ouvre que celles-ci." />
            )}
          </div>
          {erreur && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{erreur}</p>}
          <div className="flex gap-2 pt-1">
            <button
              onClick={() => createMut.mutate()}
              disabled={!nom.trim() || createMut.isPending || (!reseauEntier && sitesCle.length === 0)}
              className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40 transition-colors">
              Générer la clé
            </button>
            <button onClick={() => setShowCreate(false)}
              className="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200 transition-colors">
              Annuler
            </button>
          </div>
        </div>
      )}

      {/* Utilisation */}
      <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 text-sm text-blue-800 space-y-2">
        <p className="font-semibold flex items-center gap-2"><Shield size={14}/>Utilisation</p>
        <p>Ajouter l'en-tête suivant à chaque requête :</p>
        <code className="block bg-white border border-blue-200 rounded px-3 py-2 text-xs font-mono">
          X-API-Key: qsigb_xxxxxxxxxxxxxxxxxxxx
        </code>
        <p className="text-xs text-blue-700">
          Documentation interactive : <a href="/api/docs" target="_blank" rel="noreferrer" className="underline font-medium">/api/docs</a>
          {' '}· Schéma OpenAPI : <a href="/api/openapi.json" target="_blank" rel="noreferrer" className="underline font-medium">/api/openapi.json</a>
        </p>
      </div>

      {/* Liste des clés */}
      {isLoading ? (
        <p className="text-sm text-gray-400">Chargement…</p>
      ) : keys.length === 0 ? (
        <div className="text-center py-12 text-gray-400">
          <KeyRound size={32} className="mx-auto mb-3 opacity-30"/>
          <p className="text-sm">Aucune clé API créée</p>
        </div>
      ) : (
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-gray-50 text-xs text-gray-500 font-semibold uppercase tracking-wide">
                <SortHeader label="Nom" sortKey="nom" sort={sort} onSort={sortBy} className="px-4 py-3 text-left" />
                <SortHeader label="Préfixe" sortKey="key_prefix" sort={sort} onSort={sortBy} className="px-4 py-3 text-left" />
                <th className="px-4 py-3 text-left">Modules</th>
                <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500">Périmètre</th>
                <SortHeader label="Créée le" sortKey="created_at" sort={sort} onSort={sortBy} className="px-4 py-3 text-left" />
                <SortHeader label="Dernière utilisation" sortKey="last_used_at" sort={sort} onSort={sortBy} className="px-4 py-3 text-left" />
                <SortHeader label="Statut" sortKey="actif" sort={sort} onSort={sortBy} className="px-4 py-3 text-left" />
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {sorted.map(k => (
                <tr key={k.id} className={clsx(!k.actif && 'opacity-50')}>
                  <td className="px-4 py-3 font-medium text-gray-800">{k.nom}</td>
                  <td className="px-4 py-3 font-mono text-xs text-gray-500">{k.key_prefix}…</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {MODULES.filter(m => k.permissions[m.key]).map(m => (
                        <span key={m.key} className="text-[10px] bg-primary/10 text-primary px-1.5 py-0.5 rounded-full font-medium">
                          {m.label}
                        </span>
                      ))}
                      {MODULES.every(m => !k.permissions[m.key]) && (
                        <span className="text-[10px] text-gray-400">Lecture seule</span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-gray-500">
                    {edition?.id === k.id ? (
                      <div className="space-y-2 min-w-56">
                        <label className="flex items-center gap-2 cursor-pointer">
                          <input type="checkbox" checked={edition.reseau_entier}
                            onChange={e => setEdition({ ...edition, reseau_entier: e.target.checked })} /> Tout le réseau
                        </label>
                        {!edition.reseau_entier && (
                          <ChoixSites valeur={edition.sites_access} aide="Cochez au moins une bibliothèque."
                            onChange={v => setEdition({ ...edition, sites_access: v })} />
                        )}
                        <div className="flex gap-2">
                          <button onClick={() => perimetreMut.mutate()} disabled={!edition.reseau_entier && edition.sites_access.length === 0}
                            className="px-2 py-1 bg-primary text-white rounded disabled:opacity-50">Enregistrer</button>
                          <button onClick={() => setEdition(null)} className="px-2 py-1 text-gray-500">Annuler</button>
                        </div>
                      </div>
                    ) : (
                      <button onClick={() => setEdition({ id: k.id, reseau_entier: k.reseau_entier, sites_access: k.sites_access ?? [] })}
                        className="text-left underline decoration-dotted hover:text-primary">
                        {k.reseau_entier ? 'Tout le réseau'
                          : (k.sites_access ?? []).map(i => sites.find(s => s.id === i)?.nom ?? `n° ${i}`).join(', ') || 'Aucune bibliothèque'}
                      </button>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-gray-500 whitespace-nowrap">{fmtDate(k.created_at)}</td>
                  <td className="px-4 py-3 text-xs text-gray-500 whitespace-nowrap">{fmtDate(k.last_used_at)}</td>
                  <td className="px-4 py-3">
                    <span className={clsx('text-[10px] font-semibold px-2 py-0.5 rounded-full',
                      k.actif ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500')}>
                      {k.actif ? 'Active' : 'Désactivée'}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1 justify-end">
                      <button
                        onClick={() => toggleMut.mutate(k.id)}
                        title={k.actif ? 'Désactiver' : 'Activer'}
                        className={clsx('p-1.5 rounded-lg transition-colors',
                          k.actif ? 'text-amber-600 hover:bg-amber-50' : 'text-green-600 hover:bg-green-50')}>
                        <Power size={14}/>
                      </button>
                      {aSupprimer === k.id ? (
                        <>
                          <button onClick={() => { setASupprimer(null); deleteMut.mutate(k.id) }}
                            className="text-xs text-red-600 font-medium px-2 py-1 rounded hover:bg-red-50">
                            Supprimer définitivement
                          </button>
                          <button onClick={() => setASupprimer(null)} className="text-xs text-gray-500 px-2 py-1">Renoncer</button>
                        </>
                      ) : (
                        <button onClick={() => setASupprimer(k.id)} aria-label={`Supprimer la clé ${k.nom}`}
                          className="p-1.5 text-red-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors">
                          <Trash2 size={14}/>
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
