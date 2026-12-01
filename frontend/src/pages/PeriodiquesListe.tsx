import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useNavigate } from 'react-router-dom'
import { Plus, Search, X, AlertTriangle, Clock, CheckCircle2, Mail, RefreshCw } from 'lucide-react'
import { clsx } from 'clsx'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'

interface AboSummary {
  id: number; notice_id: number; site_id: number; actif: boolean
  titre: string; frequence_nom?: string; date_fin?: string; cote?: string
  site_nom?: string; fournisseur?: string; nb_numeros: number; nb_attendus: number
  nb_retards: number; dernier_recu?: string
}

export default function PeriodiquesListe() {
  const nav = useNavigate()
  const [q, setQ] = useState('')
  const [showRelances, setShowRelances] = useState(false)
  const [showReabo, setShowReabo] = useState(false)

  const { data: abos = [], isLoading } = useQuery<AboSummary[]>({
    queryKey: ['periodiques'],
    queryFn: () => axios.get('/api/periodiques').then(r => r.data),
  })

  const filtered = abos.filter(a => {
    if (!q) return true
    const s = q.toLowerCase()
    return a.titre.toLowerCase().includes(s) ||
      a.cote?.toLowerCase().includes(s) ||
      a.fournisseur?.toLowerCase().includes(s) ||
      a.site_nom?.toLowerCase().includes(s)
  })

  const retards = abos.filter(a => a.nb_retards > 0).length

  const { sorted, sort, toggle } = useSort(filtered, 'titre', 'asc')


  return (
    <div className="flex flex-col h-full bg-surface">
      <div className="px-8 pt-6 pb-4">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Périodiques</h1>
            <p className="text-sm text-gray-400 mt-0.5">{abos.length} abonnement{abos.length > 1 ? 's' : ''}{retards > 0 ? ` · ${retards} en retard` : ''}</p>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={() => setShowRelances(true)}
              className="flex items-center gap-2 bg-white border border-gray-200 text-gray-700 px-3 py-2 rounded-lg text-sm font-medium hover:bg-gray-50">
              <Mail size={15} /> Relances fournisseur
            </button>
            <button onClick={() => setShowReabo(true)}
              className="flex items-center gap-2 bg-white border border-gray-200 text-gray-700 px-3 py-2 rounded-lg text-sm font-medium hover:bg-gray-50">
              <RefreshCw size={15} /> Réabonner
            </button>
            <button onClick={() => nav('/periodiques/nouveau')}
              className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90">
              <Plus size={15} /> Nouvel abonnement
            </button>
          </div>
        </div>
        <div className="relative max-w-sm">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"/>
          <input value={q} onChange={e => setQ(e.target.value)}
            placeholder="Titre, cote, fournisseur, site…"
            className="w-full pl-8 pr-8 py-2 border border-gray-200 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-primary/30"/>
          {q && (
            <button onClick={() => setQ('')} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-300 hover:text-gray-500">
              <X size={14}/>
            </button>
          )}
        </div>
      </div>

      <div className="flex-1 overflow-auto px-8 pb-6">
        {isLoading ? (
          <div className="text-gray-300 text-sm mt-8 text-center">Chargement…</div>
        ) : filtered.length === 0 ? (
          <div className="text-gray-300 text-sm mt-8 text-center">
            {abos.length === 0 ? 'Aucun abonnement : créez le premier.' : 'Aucun résultat.'}
          </div>
        ) : (
          <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 border-b border-gray-100">
                <tr>
                  <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                  <SortHeader label="Site" sortKey="site_nom" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                  <SortHeader label="Fréquence" sortKey="frequence_nom" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                  <SortHeader label="Dernier reçu" sortKey="dernier_recu" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                  <SortHeader label="État" sortKey="nb_retards" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
                  <SortHeader label="Fin abo." sortKey="date_fin" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs font-semibold text-gray-500" />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {sorted.map(a => {
                  const expire = a.date_fin && new Date(a.date_fin) < new Date()
                  return (
                    <tr key={a.id} onClick={() => nav(`/periodiques/${a.id}`)}
                      className={clsx('hover:bg-gray-50 cursor-pointer', !a.actif && 'opacity-50')}>
                      <td className="px-4 py-3">
                        <p className="font-medium text-gray-900 truncate max-w-xs">{a.titre}</p>
                        {a.cote && <p className="text-xs text-gray-400">{a.cote}</p>}
                      </td>
                      <td className="px-4 py-3 text-xs text-gray-500">{a.site_nom ?? ''}</td>
                      <td className="px-4 py-3 text-gray-500 text-xs">{a.frequence_nom ?? ''}</td>
                      <td className="px-4 py-3 text-gray-600 text-xs">{a.dernier_recu ?? <span className="text-gray-300">-</span>}</td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          {a.nb_retards > 0 && (
                            <span className="flex items-center gap-1 text-xs text-red-600 bg-red-50 px-2 py-0.5 rounded-full">
                              <AlertTriangle size={10}/>{a.nb_retards} retard{a.nb_retards > 1 ? 's' : ''}
                            </span>
                          )}
                          {a.nb_attendus > 0 && a.nb_retards === 0 && (
                            <span className="flex items-center gap-1 text-xs text-blue-600 bg-blue-50 px-2 py-0.5 rounded-full">
                              <Clock size={10}/>{a.nb_attendus} attendu{a.nb_attendus > 1 ? 's' : ''}
                            </span>
                          )}
                          {a.nb_retards === 0 && a.nb_attendus === 0 && a.nb_numeros > 0 && (
                            <span className="flex items-center gap-1 text-xs text-green-600 bg-green-50 px-2 py-0.5 rounded-full">
                              <CheckCircle2 size={10}/>À jour
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right text-xs">
                        {a.date_fin
                          ? <span className={expire ? 'text-red-500 font-medium' : 'text-gray-400'}>
                              {new Date(a.date_fin).toLocaleDateString('fr-FR')}
                            </span>
                          : <span className="text-gray-300">-</span>
                        }
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showRelances && <RelancesModal onClose={() => setShowRelances(false)} />}
      {showReabo && <ReabonnementModal onClose={() => setShowReabo(false)} />}
    </div>
  )
}

interface RelanceNumero { numero_id: number; label: string; date_prevue?: string; nb_relances: number }
interface RelanceTitre { titre: string; numeros: RelanceNumero[] }
interface RelanceGroupe { fournisseur: string; titres: RelanceTitre[]; nb_numeros: number }

function RelancesModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const [sel, setSel] = useState<string | null>(null)
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')
  const [done, setDone] = useState<string | null>(null)

  const { data: groupes = [], isLoading } = useQuery<RelanceGroupe[]>({
    queryKey: ['periodiques-relances'],
    queryFn: () => axios.get('/api/periodiques/relances/apercu').then(r => r.data),
  })

  const mut = useMutation({
    mutationFn: () => axios.post('/api/periodiques/relances/envoyer',
      { fournisseur: sel, email: email.trim() || undefined, message }).then(r => r.data),
    onSuccess: (d) => {
      setDone(d.envoye_par_courriel ? `Relance envoyée à ${email}.` : 'Relance enregistrée (impression).')
      qc.invalidateQueries({ queryKey: ['periodiques-relances'] })
      qc.invalidateQueries({ queryKey: ['periodiques'] })
    },
  })

  const groupe = groupes.find(g => g.fournisseur === sel)

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-2xl max-h-[85vh] overflow-auto p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-gray-800 flex items-center gap-2">
            <Mail size={16} className="text-primary" /> Relances fournisseur (numéros en retard)
          </h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X size={16} /></button>
        </div>

        {isLoading ? (
          <p className="text-sm text-gray-400">Chargement…</p>
        ) : groupes.length === 0 ? (
          <p className="text-sm text-gray-500">Aucun numéro en retard rattaché à un fournisseur.</p>
        ) : !sel ? (
          <div className="space-y-2">
            <p className="text-xs text-gray-500 mb-2">Sélectionnez un fournisseur à relancer :</p>
            {groupes.map(g => (
              <button key={g.fournisseur} onClick={() => { setSel(g.fournisseur); setDone(null) }}
                className="w-full text-left border border-gray-200 rounded-lg px-4 py-3 hover:border-primary flex items-center justify-between">
                <span className="text-sm font-medium text-gray-800">{g.fournisseur}</span>
                <span className="text-xs text-gray-400">{g.nb_numeros} numéro{g.nb_numeros > 1 ? 's' : ''} · {g.titres.length} titre{g.titres.length > 1 ? 's' : ''}</span>
              </button>
            ))}
          </div>
        ) : done ? (
          <div className="text-center py-6">
            <CheckCircle2 size={32} className="mx-auto text-green-500 mb-2" />
            <p className="text-sm text-gray-700">{done}</p>
            <button onClick={onClose} className="mt-4 px-4 py-2 bg-gray-100 rounded-lg text-sm">Fermer</button>
          </div>
        ) : (
          <div>
            <button onClick={() => setSel(null)} className="text-xs text-gray-400 hover:text-gray-600 mb-3">← Choisir un autre fournisseur</button>
            <p className="text-sm font-medium text-gray-800 mb-2">{groupe?.fournisseur}</p>
            <div className="border border-gray-100 rounded-lg p-3 mb-4 max-h-48 overflow-auto bg-gray-50">
              {groupe?.titres.map(t => (
                <div key={t.titre} className="mb-2">
                  <p className="text-sm text-gray-700">{t.titre}</p>
                  <p className="text-xs text-gray-400">{t.numeros.map(n => n.label).join(', ')}</p>
                </div>
              ))}
            </div>
            <input type="email" value={email} onChange={e => setEmail(e.target.value)}
              placeholder="Courriel du fournisseur (laisser vide pour impression)"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm mb-2 focus:outline-none focus:border-primary" />
            <textarea value={message} onChange={e => setMessage(e.target.value)} rows={2}
              placeholder="Message d'introduction (facultatif)"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm mb-2 focus:outline-none focus:border-primary" />
            {mut.isError && <p className="text-xs text-red-600 mb-2">{(mut.error as any)?.response?.data?.detail || 'Échec.'}</p>}
            <button onClick={() => mut.mutate()} disabled={mut.isPending}
              className="w-full py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
              {mut.isPending ? 'Traitement…' : (email.trim() ? 'Envoyer la relance par courriel' : 'Générer la relance (impression)')}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

interface Echeance { id: number; titre: string; fournisseur?: string; date_fin?: string; actif: number; site_nom?: string }

function ReabonnementModal({ onClose }: { onClose: () => void }) {
  const uid = useId()
  const qc = useQueryClient()
  const [ids, setIds] = useState<Set<number>>(new Set())
  const [dureeMois, setDureeMois] = useState(12)
  const [done, setDone] = useState<number | null>(null)

  const { data: echeances = [], isLoading } = useQuery<Echeance[]>({
    queryKey: ['periodiques-echeances'],
    queryFn: () => axios.get('/api/periodiques/echeances', { params: { within_days: 60 } }).then(r => r.data),
  })

  const toggle = (id: number) => setIds(prev => {
    const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n
  })

  const mut = useMutation({
    mutationFn: () => axios.post('/api/periodiques/reabonnement-lot',
      { abo_ids: [...ids], duree_mois: dureeMois }).then(r => r.data),
    onSuccess: (d) => {
      setDone(d.reabonnes)
      qc.invalidateQueries({ queryKey: ['periodiques-echeances'] })
      qc.invalidateQueries({ queryKey: ['periodiques'] })
    },
  })

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-2xl max-h-[85vh] overflow-auto p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-gray-800 flex items-center gap-2">
            <RefreshCw size={16} className="text-primary" /> Réabonnement en lot
          </h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X size={16} /></button>
        </div>

        {done !== null ? (
          <div className="text-center py-6">
            <CheckCircle2 size={32} className="mx-auto text-green-500 mb-2" />
            <p className="text-sm text-gray-700">{done} abonnement{done > 1 ? 's' : ''} reconduit{done > 1 ? 's' : ''}.</p>
            <button onClick={onClose} className="mt-4 px-4 py-2 bg-gray-100 rounded-lg text-sm">Fermer</button>
          </div>
        ) : isLoading ? (
          <p className="text-sm text-gray-400">Chargement…</p>
        ) : echeances.length === 0 ? (
          <p className="text-sm text-gray-500">Aucun abonnement à échéance dans les 60 jours.</p>
        ) : (
          <div>
            <p className="text-xs text-gray-500 mb-2">Abonnements arrivant à échéance (≤ 60 j) :</p>
            <div className="border border-gray-100 rounded-lg divide-y divide-gray-50 max-h-64 overflow-auto mb-4">
              <div className="px-3 py-1.5 bg-gray-50 flex items-center gap-2 text-xs text-gray-500">
                <input type="checkbox"
                  checked={ids.size === echeances.length && echeances.length > 0}
                  onChange={e => setIds(e.target.checked ? new Set(echeances.map(x => x.id)) : new Set())} />
                Tout sélectionner
              </div>
              {echeances.map(e => (
                <label key={e.id} className="px-3 py-2 flex items-center gap-2 cursor-pointer hover:bg-gray-50">
                  <input type="checkbox" checked={ids.has(e.id)} onChange={() => toggle(e.id)} />
                  <span className="flex-1 text-sm text-gray-700">{e.titre}{e.fournisseur ? ` · ${e.fournisseur}` : ''}</span>
                  <span className="text-xs text-red-500">{e.date_fin ? new Date(e.date_fin).toLocaleDateString('fr-FR') : ''}</span>
                </label>
              ))}
            </div>
            <div className="flex items-center gap-2 mb-4">
              <label htmlFor={`${uid}-1`} className="text-sm text-gray-600">Reconduire pour</label>
              <select id={`${uid}-1`} value={dureeMois} onChange={e => setDureeMois(parseInt(e.target.value))}
                className="border border-gray-200 rounded-lg px-2 py-1.5 text-sm">
                <option value={6}>6 mois</option>
                <option value={12}>12 mois</option>
                <option value={24}>24 mois</option>
              </select>
            </div>
            {mut.isError && <p className="text-xs text-red-600 mb-2">{(mut.error as any)?.response?.data?.detail || 'Échec.'}</p>}
            <button onClick={() => mut.mutate()} disabled={ids.size === 0 || mut.isPending}
              className="w-full py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
              {mut.isPending ? 'Traitement…' : `Réabonner ${ids.size} abonnement${ids.size > 1 ? 's' : ''}`}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
