import { FormEvent, useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { Map as Carte, Trash2 } from 'lucide-react'
import { useConfirmation } from '../components/BoiteConfirmation'
import { detail } from '../components/EnrolementTotp'

interface Entree { id: number; titre: string; description?: string | null; horizon?: string | null; etat?: string | null; publiee: boolean; ordre: number }
const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
const VIDE = { titre: '', description: '', horizon: '', etat: '', publiee: false, ordre: 0 }

/** Feuille de route : l'administrateur général la rédige à l'écran, chaque agent lit ce qui est publié. */
export default function FeuilleDeRoute() {
  const qc = useQueryClient()
  const [demander, boite] = useConfirmation()
  const { data } = useQuery<{ entrees: Entree[]; etats: string[]; cadence: string; redacteur: boolean }>({
    queryKey: ['feuille-de-route'], queryFn: () => axios.get('/api/exploitation/feuille-de-route').then(r => r.data),
  })
  const [form, setForm] = useState<any>(VIDE)
  const [reglages, setReglages] = useState({ etats: '', cadence: '' })
  const [erreur, setErreur] = useState('')
  const [message, setMessage] = useState('')
  useEffect(() => { if (data) setReglages({ etats: data.etats.join('\n'), cadence: data.cadence }) }, [data?.etats.join('\n'), data?.cadence])
  const actualiser = () => qc.invalidateQueries({ queryKey: ['feuille-de-route'] })
  const redacteur = !!data?.redacteur

  const enregistrer = async (e: FormEvent) => {
    e.preventDefault(); setErreur(''); setMessage('')
    const { id, created_at, updated_at, ...corps } = form
    const propre = { ...corps, description: corps.description ?? '', horizon: corps.horizon ?? '', etat: corps.etat ?? '' }
    try {
      if (id) await axios.put(`/api/exploitation/feuille-de-route/entrees/${id}`, propre)
      else await axios.post('/api/exploitation/feuille-de-route/entrees', propre)
      setForm(VIDE); actualiser()
    } catch (err) { setErreur(detail(err, 'Entrée refusée.')) }
  }
  const retirer = async (e: Entree) => {
    if (await demander(`Retirer « ${e.titre} » de la feuille de route ?`, 'Retirer')) { await axios.delete(`/api/exploitation/feuille-de-route/entrees/${e.id}`); actualiser() }
  }
  const enregistrerReglages = async (e: FormEvent) => {
    e.preventDefault(); setErreur(''); setMessage('')
    try {
      await axios.put('/api/exploitation/feuille-de-route/reglages', { etats: reglages.etats.split('\n'), cadence: reglages.cadence })
      setMessage('Réglages enregistrés.'); actualiser()
    } catch (err) { setErreur(detail(err, 'Réglages refusés.')) }
  }

  const horizons = new Map<string, Entree[]>()
  for (const entree of data?.entrees ?? []) {
    const cle = entree.horizon || 'Sans échéance'
    horizons.set(cle, [...(horizons.get(cle) ?? []), entree])
  }

  return (
    <div className="p-6 max-w-4xl">
      {boite}
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1"><Carte size={20} className="text-primary" aria-hidden /> Feuille de route</h1>
      <p className="text-sm text-gray-500 mb-5">Ce que l'éditeur prévoit pour le produit. Le réseau propose et vote dans <Link to="/evolutions" className="text-primary underline">Évolutions du produit</Link> ; les versions livrées figurent dans <Link to="/versions" className="text-primary underline">Versions du produit</Link>.</p>

      {data?.cadence && <section className="bg-white rounded-xl shadow-card p-4 mb-5" data-testid="cadence"><h2 className="text-sm font-semibold text-gray-900 mb-1">Cadence des versions et mode de livraison</h2><p className="text-sm text-gray-700 whitespace-pre-line">{data.cadence}</p></section>}

      <div className="space-y-5 mb-8" data-testid="feuille-entrees">
        {[...horizons.entries()].map(([horizon, entrees]) => (
          <section key={horizon}>
            <h2 className="font-semibold text-gray-900 mb-2">{horizon}</h2>
            <ul className="space-y-2">
              {entrees.map(e => (
                <li key={e.id} className="bg-white rounded-xl shadow-card p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-medium text-gray-900 text-sm flex-1 min-w-40">{e.titre}</p>
                    {e.etat && <span className="text-[11px] px-2 py-0.5 rounded-full bg-primary/10 text-primary">{e.etat}</span>}
                    {redacteur && !e.publiee && <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-700">Non publiée</span>}
                    {redacteur && <>
                      <button type="button" onClick={() => { setForm(e); window.scrollTo({ top: document.body.scrollHeight }) }} className="text-xs text-primary underline">Modifier</button>
                      <button type="button" aria-label={`Retirer ${e.titre}`} onClick={() => retirer(e)} className="p-1.5 text-gray-400 hover:text-red-500"><Trash2 size={14} /></button>
                    </>}
                  </div>
                  {e.description && <p className="text-sm text-gray-600 mt-1 whitespace-pre-line">{e.description}</p>}
                </li>
              ))}
            </ul>
          </section>
        ))}
        {data && !data.entrees.length && <p className="text-sm text-gray-400">{redacteur ? 'La feuille de route est vide : rédigez sa première entrée ci-dessous.' : "L'éditeur n'a encore publié aucune entrée."}</p>}
      </div>

      {erreur && <p role="alert" className="text-sm text-red-600 mb-3">{erreur}</p>}

      {redacteur && (
        <div className="space-y-5">
          <form onSubmit={enregistrer} className="bg-white rounded-2xl shadow-card p-5 space-y-3" data-testid="feuille-formulaire">
            <h2 className="font-semibold text-gray-900">{form.id ? 'Modifier cette entrée' : 'Nouvelle entrée'}</h2>
            <div><label htmlFor="fr-titre" className="block text-xs text-gray-500 mb-1">Titre</label><input id="fr-titre" required maxLength={200} className={champ} value={form.titre} onChange={e => setForm({ ...form, titre: e.target.value })} /></div>
            <div><label htmlFor="fr-desc" className="block text-xs text-gray-500 mb-1">Description</label><textarea id="fr-desc" rows={3} className={champ} value={form.description ?? ''} onChange={e => setForm({ ...form, description: e.target.value })} /></div>
            <div className="grid sm:grid-cols-3 gap-3">
              <div><label htmlFor="fr-horizon" className="block text-xs text-gray-500 mb-1">Échéance</label><input id="fr-horizon" maxLength={60} className={champ} value={form.horizon ?? ''} onChange={e => setForm({ ...form, horizon: e.target.value })} /></div>
              <div><label htmlFor="fr-etat" className="block text-xs text-gray-500 mb-1">État</label><input id="fr-etat" list="fr-etats" maxLength={60} className={champ} value={form.etat ?? ''} onChange={e => setForm({ ...form, etat: e.target.value })} /><datalist id="fr-etats">{data?.etats.map(x => <option key={x} value={x} />)}</datalist></div>
              <div><label htmlFor="fr-ordre" className="block text-xs text-gray-500 mb-1">Ordre dans l'échéance</label><input id="fr-ordre" type="number" className={champ} value={form.ordre} onChange={e => setForm({ ...form, ordre: Number(e.target.value) })} /></div>
            </div>
            <label className="flex items-center gap-2 text-sm text-gray-700"><input type="checkbox" checked={!!form.publiee} onChange={e => setForm({ ...form, publiee: e.target.checked })} /> Publier : chaque agent du réseau voit cette entrée</label>
            <div className="flex gap-2">
              <button className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium">Enregistrer</button>
              {form.id && <button type="button" onClick={() => setForm(VIDE)} className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-700">Annuler</button>}
            </div>
          </form>
          <form onSubmit={enregistrerReglages} className="bg-white rounded-2xl shadow-card p-5 space-y-3" data-testid="feuille-reglages">
            <h2 className="font-semibold text-gray-900">Réglages</h2>
            <div><label htmlFor="fr-cadence" className="block text-xs text-gray-500 mb-1">Cadence des versions et mode de livraison, publiés en tête de page</label><textarea id="fr-cadence" rows={3} className={champ} value={reglages.cadence} onChange={e => setReglages({ ...reglages, cadence: e.target.value })} /></div>
            <div><label htmlFor="fr-liste-etats" className="block text-xs text-gray-500 mb-1">États proposés à la saisie, un par ligne</label><textarea id="fr-liste-etats" rows={3} className={champ} value={reglages.etats} onChange={e => setReglages({ ...reglages, etats: e.target.value })} /></div>
            <button className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium">Enregistrer les réglages</button>
            {message && <span role="status" className="ml-3 text-sm text-green-700">{message}</span>}
          </form>
        </div>
      )}
    </div>
  )
}
