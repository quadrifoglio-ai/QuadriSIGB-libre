import { FormEvent, useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Trash2 } from 'lucide-react'
import { useConfirmation } from './BoiteConfirmation'
import { detail } from './EnrolementTotp'

interface RetourImpose { id: number; type_doc: string; type_libelle: string; site_id: number; site_nom: string; hors_navette: boolean; actif: boolean }
const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
const VIDE = { type_doc: '', site_id: '', hors_navette: false }

/** Navette du réseau : arrivée sans validation manuelle et lieux de retour imposés par type de document. */
export default function ReglagesNavette({ sites, types }: { sites: { id: number; nom: string }[]; types: { code: string; label: string }[] }) {
  const qc = useQueryClient()
  const [demander, boite] = useConfirmation()
  const { data: reglages } = useQuery<{ automatique: boolean; delai_heures: number }>({ queryKey: ['navette-reglages'], queryFn: () => axios.get('/api/navette/reglages').then(r => r.data) })
  const { data: regles = [] } = useQuery<RetourImpose[]>({ queryKey: ['navette-retours'], queryFn: () => axios.get('/api/navette/retours-imposes').then(r => r.data) })
  const [arrivee, setArrivee] = useState({ automatique: false, delai_heures: 24 })
  const [form, setForm] = useState(VIDE)
  const [message, setMessage] = useState('')
  const [erreur, setErreur] = useState('')
  useEffect(() => { if (reglages) setArrivee(reglages) }, [reglages])
  const actualiser = () => qc.invalidateQueries({ queryKey: ['navette-retours'] })

  const enregistrerArrivee = async (e: FormEvent) => {
    e.preventDefault(); setErreur(''); setMessage('')
    try { await axios.put('/api/navette/reglages', arrivee); setMessage('Réglage enregistré.'); qc.invalidateQueries({ queryKey: ['navette-reglages'] }) }
    catch (err) { setErreur(detail(err, 'Réglage refusé.')) }
  }
  const ajouter = async (e: FormEvent) => {
    e.preventDefault(); setErreur(''); setMessage('')
    try { await axios.post('/api/navette/retours-imposes', { ...form, site_id: Number(form.site_id) }); setForm(VIDE); actualiser() }
    catch (err) { setErreur(detail(err, 'Règle refusée.')) }
  }
  const basculer = async (r: RetourImpose, champ_: 'hors_navette' | 'actif') => {
    setErreur('')
    try { await axios.put(`/api/navette/retours-imposes/${r.id}`, { type_doc: r.type_doc, site_id: r.site_id, hors_navette: r.hors_navette, actif: r.actif, [champ_]: !r[champ_] }); actualiser() }
    catch (err) { setErreur(detail(err, 'Modification refusée.')) }
  }
  const retirer = async (r: RetourImpose) => {
    if (await demander(`Retirer le lieu de retour imposé aux documents « ${r.type_libelle} » ?`, 'Retirer')) { await axios.delete(`/api/navette/retours-imposes/${r.id}`); actualiser() }
  }

  return (
    <section className="mb-8 space-y-4" data-testid="reglages-navette">
      {boite}
      <h2 className="text-lg font-semibold text-gray-900">Navette</h2>
      <form onSubmit={enregistrerArrivee} className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
        <h3 className="text-sm font-semibold text-gray-800">Arrivée des transits</h3>
        <label className="flex items-center gap-2 text-sm text-gray-700">
          <input type="checkbox" checked={arrivee.automatique} onChange={e => setArrivee({ ...arrivee, automatique: e.target.checked })} />
          Clore l'arrivée sans validation manuelle : le document passe disponible à la bibliothèque attendue
        </label>
        <div className="max-w-xs">
          <label htmlFor="navette-delai" className="block text-xs text-gray-500 mb-1">Durée de route de la navette, en heures (0 : à l'instant du départ)</label>
          <input id="navette-delai" type="number" min={0} max={720} className={champ} value={arrivee.delai_heures} onChange={e => setArrivee({ ...arrivee, delai_heures: Number(e.target.value) })} />
        </div>
        <button className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium">Enregistrer</button>
        {message && <span role="status" className="ml-3 text-sm text-green-700">{message}</span>}
      </form>

      <div className="bg-white rounded-xl border border-gray-200 p-4 space-y-3">
        <h3 className="text-sm font-semibold text-gray-800">Lieux de retour imposés</h3>
        <p className="text-xs text-gray-500">Le document de ce type revient à la bibliothèque désignée. S'il ne circule pas par la navette, les autres bibliothèques refusent son retour et il reste sur place, réservations comprises.</p>
        <form onSubmit={ajouter} className="grid sm:grid-cols-4 gap-3 items-end">
          <div><label htmlFor="retour-type" className="block text-xs text-gray-500 mb-1">Type de document</label>
            <select id="retour-type" required className={champ} value={form.type_doc} onChange={e => setForm({ ...form, type_doc: e.target.value })}>
              <option value="">Choisir…</option>{types.map(t => <option key={t.code} value={t.code}>{t.label}</option>)}
            </select></div>
          <div><label htmlFor="retour-site" className="block text-xs text-gray-500 mb-1">Lieu de retour</label>
            <select id="retour-site" required className={champ} value={form.site_id} onChange={e => setForm({ ...form, site_id: e.target.value })}>
              <option value="">Choisir…</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select></div>
          <label className="flex items-center gap-2 text-sm text-gray-700 pb-2"><input type="checkbox" checked={form.hors_navette} onChange={e => setForm({ ...form, hors_navette: e.target.checked })} />Ne circule pas par la navette</label>
          <button className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium">Ajouter</button>
        </form>
        {erreur && <p role="alert" className="text-sm text-red-600">{erreur}</p>}
        {regles.length === 0 ? <p className="text-sm text-gray-400">Aucun lieu de retour imposé : chaque document regagne sa bibliothèque.</p> : (
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead className="text-xs text-gray-400 text-left"><tr><th className="py-2 pr-3">Type de document</th><th className="py-2 pr-3">Lieu de retour</th><th className="py-2 pr-3">Hors navette</th><th className="py-2 pr-3">Active</th><th /></tr></thead>
            <tbody className="divide-y divide-gray-50">
              {regles.map(r => (
                <tr key={r.id}>
                  <td className="py-2 pr-3 text-gray-800">{r.type_libelle}</td>
                  <td className="py-2 pr-3 text-gray-600">{r.site_nom}</td>
                  <td className="py-2 pr-3"><input type="checkbox" aria-label={`Hors navette : ${r.type_libelle}`} checked={r.hors_navette} onChange={() => basculer(r, 'hors_navette')} /></td>
                  <td className="py-2 pr-3"><input type="checkbox" aria-label={`Règle active : ${r.type_libelle}`} checked={r.actif} onChange={() => basculer(r, 'actif')} /></td>
                  <td className="py-2 text-right"><button type="button" aria-label={`Retirer la règle ${r.type_libelle}`} onClick={() => retirer(r)} className="p-1.5 text-gray-400 hover:text-red-500"><Trash2 size={14} /></button></td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
      </div>
    </section>
  )
}
