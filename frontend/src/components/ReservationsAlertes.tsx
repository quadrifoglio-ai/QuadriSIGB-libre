import { useEffect, useId, useState } from 'react'
import { AlertTriangle, Plus, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import { messageErreur, notifier } from '../lib/dialogue'
import { emettreSignal } from '../lib/signal'

/** Documents mis de côté dont la réservation est tombée : l'agent décide de la suite. */
export function AlertesAnnulation() {
  const [l, setL] = useState<any[]>([])
  const charger = () => api.get('/reservations/alertes').then(r => { setL(r.data); if (r.data.length) emettreSignal('info') }).catch(() => setL([]))
  useEffect(() => { charger() }, [])
  async function traiter(id: number, suite: string) {
    try { const r = await api.post(`/reservations/alertes/${id}/traiter`, { suite }); notifier(r.data.detail ?? (r.data.suite === 'suivant' ? 'Document attribué au réservataire suivant' : 'Document remis en rayon'), 'succes'); charger() } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  if (!l.length) return null
  return (
    <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-4" role="alert" data-testid="alertes-annulation">
      <p className="text-sm font-semibold text-amber-800 flex items-center gap-2 mb-2"><AlertTriangle size={15} />{l.length} document{l.length > 1 ? 's' : ''} à reprendre après une annulation</p>
      {l.map(a => (
        <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-1 text-sm border-t border-amber-100">
          <span>{a.titre} <span className="text-xs text-amber-700 font-mono">{a.code_barres}</span> <span className="text-xs text-amber-700">{a.site_nom}, annulée par {a.origine === 'lecteur' ? 'le lecteur' : 'un agent'}</span></span>
          <span className="space-x-2 text-xs">
            <button className="px-2.5 py-1 rounded-lg bg-white border border-amber-300" onClick={() => traiter(a.id, 'rayon')}>Remettre en rayon</button>
            <button disabled={!a.file_attente} className="px-2.5 py-1 rounded-lg bg-amber-600 text-white disabled:opacity-40" onClick={() => traiter(a.id, 'suivant')}>Attribuer au suivant ({a.file_attente})</button>
          </span>
        </div>))}
    </div>
  )
}

const CRITERES: Record<string, string> = { type_doc: 'Type de document', statut_exemplaire: "Statut de l'exemplaire", site_lecteur: 'Bibliothèque du lecteur', type_abonnement: "Type d'abonnement", meme_site: 'Retrait là où se trouve le document' }

/** Règles de priorité. Sans règle active, la file reste chronologique. */
export function PrioritesReservation() {
  const uid = useId()
  const [l, setL] = useState<any[]>([]); const [n, setN] = useState({ critere: 'type_doc', valeur: '', poids: 5, libelle: '' })
  const [sites, setSites] = useState<any[]>([]); const [abos, setAbos] = useState<any[]>([])
  const charger = () => api.get('/reservations/priorites').then(r => setL(r.data))
  useEffect(() => { charger(); api.get('/mailing/referentiels').then(r => { setSites(r.data.sites); setAbos(r.data.abonnements) }).catch(() => {}) }, [])
  const libelleValeur = (r: any) => r.critere === 'site_lecteur' ? sites.find(s => String(s.id) === r.valeur)?.nom ?? r.valeur : r.critere === 'type_abonnement' ? abos.find(s => String(s.id) === r.valeur)?.nom ?? r.valeur : r.valeur
  async function ajouter() { try { await api.post('/reservations/priorites', n); setN({ ...n, valeur: '', libelle: '' }); charger() } catch (e) { notifier(messageErreur(e), 'erreur') } }
  const champ = 'border border-gray-200 rounded-lg px-2 py-1.5 text-sm'
  return (
    <div className="space-y-2" data-testid="priorites-reservation">
      <p className="text-xs font-medium text-gray-700">Priorités des réservations</p>
      <p className="text-xs text-gray-500">Le poids le plus fort passe devant ; à poids égal, la date départage. Sans règle, l'ordre reste chronologique.</p>
      {l.map(r => <div key={r.id} className="flex items-center justify-between text-sm"><span>{CRITERES[r.critere]}{r.valeur ? ` : ${libelleValeur(r)}` : ''} <span className="text-xs text-gray-400">poids {r.poids}</span></span>
        <span className="flex items-center gap-2"><label className="text-xs flex items-center gap-1"><input type="checkbox" checked={!!r.actif} onChange={async e => { await api.put(`/reservations/priorites/${r.id}`, { ...r, actif: e.target.checked }); charger() }} />Active</label>
          <button type="button" aria-label="Retirer la règle" className="text-gray-400 hover:text-red-500" onClick={async () => { await api.delete(`/reservations/priorites/${r.id}`); charger() }}><Trash2 size={13} /></button></span></div>)}
      <div className="flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor={`${uid}-c`}>Critère</label><select id={`${uid}-c`} className={champ} value={n.critere} onChange={e => setN({ ...n, critere: e.target.value, valeur: '' })}>{Object.entries(CRITERES).map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
        {n.critere === 'site_lecteur' ? <select aria-label="Bibliothèque" className={champ} value={n.valeur} onChange={e => setN({ ...n, valeur: e.target.value })}><option value="">Choisir</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select>
          : n.critere === 'type_abonnement' ? <select aria-label="Abonnement" className={champ} value={n.valeur} onChange={e => setN({ ...n, valeur: e.target.value })}><option value="">Choisir</option>{abos.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select>
          : n.critere !== 'meme_site' ? <input aria-label="Valeur" className={champ} placeholder={n.critere === 'type_doc' ? 'monographie' : 'disponible'} value={n.valeur} onChange={e => setN({ ...n, valeur: e.target.value })} /> : null}
        <label className="text-xs text-gray-600 flex items-center gap-1">Poids<input type="number" className={champ + ' w-16'} value={n.poids} onChange={e => setN({ ...n, poids: Number(e.target.value) })} /></label>
        <button type="button" disabled={n.critere !== 'meme_site' && !n.valeur.trim()} onClick={ajouter} className="px-2.5 py-1.5 rounded-lg border text-xs flex items-center gap-1 disabled:opacity-40"><Plus size={12} />Ajouter</button>
      </div>
    </div>
  )
}
