import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Heart, Link2, Trash2 } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

/** Associations manuelles entre documents et coups de cœur des bibliothécaires. */
export default function MiseEnValeurPanel({ noticeId }: { noticeId: number }) {
  const qc = useQueryClient()
  const cle = ['notice-mise-en-valeur', noticeId]
  const { data } = useQuery<any>({
    queryKey: cle,
    queryFn: () => axios.get(`/api/admin/portail/notices/${noticeId}/mise-en-valeur`).then(r => r.data),
  })
  const { data: sites = [] } = useQuery<{ id: number; nom: string }[]>({
    queryKey: ['public-sites'],
    queryFn: () => axios.get('/api/public/sites').then(r => r.data),
  })
  const [recherche, setRecherche] = useState('')
  const [trouves, setTrouves] = useState<any[]>([])
  const [libelle, setLibelle] = useState('')
  const [coeur, setCoeur] = useState({ texte: '', auteur: '', site_id: '', date_debut: '', date_fin: '' })
  const recharger = () => qc.invalidateQueries({ queryKey: cle })
  const erreur = (e: any) => notifier(e?.response?.data?.detail || "L'enregistrement a échoué.", 'erreur')

  async function chercher(e: React.FormEvent) {
    e.preventDefault()
    if (recherche.trim().length < 2) return
    const r = await axios.get('/api/public/suggest', { params: { q: recherche, limit: 8 } })
    setTrouves(r.data.filter((n: any) => n.id !== noticeId))
  }
  async function associer(id: number) {
    try {
      await axios.post(`/api/admin/portail/notices/${noticeId}/associations`, { notice_liee_id: id, libelle: libelle || null })
      setTrouves([]); setRecherche(''); setLibelle('')
      recharger()
    } catch (e) { erreur(e) }
  }
  async function dissocier(id: number) {
    if (!await demander('Retirer cette association ?', 'Retirer')) return
    await axios.delete(`/api/admin/portail/associations/${id}`).catch(erreur)
    recharger()
  }
  async function ajouterCoeur(e: React.FormEvent) {
    e.preventDefault()
    try {
      await axios.post(`/api/admin/portail/notices/${noticeId}/coups-de-coeur`, {
        texte: coeur.texte || null, auteur: coeur.auteur || null, site_id: coeur.site_id ? Number(coeur.site_id) : null,
        date_debut: coeur.date_debut || null, date_fin: coeur.date_fin || null, actif: true,
      })
      setCoeur({ texte: '', auteur: '', site_id: '', date_debut: '', date_fin: '' })
      recharger()
    } catch (err) { erreur(err) }
  }
  async function retirerCoeur(id: number) {
    if (!await demander('Retirer ce coup de cœur ?', 'Retirer')) return
    await axios.delete(`/api/admin/portail/coups-de-coeur/${id}`).catch(erreur)
    recharger()
  }

  const champ = 'border border-gray-300 rounded-lg px-3 py-1.5 text-sm w-full'
  return (
    <div className="p-6 space-y-8 max-w-3xl overflow-auto">
      <section aria-labelledby="titre-associations">
        <h2 id="titre-associations" className="flex items-center gap-2 text-sm font-semibold text-gray-900 mb-1"><Link2 size={15} className="text-primary" aria-hidden /> Documents associés</h2>
        <p className="text-xs text-gray-600 mb-3">Ces documents paraissent en tête des « Documents similaires » sur la fiche publique, dans les deux sens.</p>
        <ul className="divide-y divide-gray-100 mb-3">
          {data?.associations?.map((a: any) => (
            <li key={a.id} className="flex items-center justify-between gap-3 py-2 text-sm">
              <span className="min-w-0 truncate">{a.titre ?? `Notice ${a.notice_id}`}{a.libelle ? <span className="text-gray-600"> · {a.libelle}</span> : null}</span>
              <button onClick={() => dissocier(a.id)} aria-label={`Retirer l'association avec ${a.titre ?? a.notice_id}`} className="p-1.5 text-gray-500 hover:text-red-600"><Trash2 size={13} aria-hidden /></button>
            </li>
          ))}
          {data?.associations?.length === 0 && <li className="py-2 text-sm text-gray-600">Aucune association.</li>}
        </ul>
        <form onSubmit={chercher} className="flex flex-wrap gap-2">
          <input value={recherche} onChange={e => setRecherche(e.target.value)} placeholder="Titre ou auteur du document à associer" aria-label="Document à associer" className={`${champ} flex-1 min-w-48`} />
          <input value={libelle} onChange={e => setLibelle(e.target.value)} placeholder="Motif affiché (facultatif)" aria-label="Motif affiché" className={`${champ} flex-1 min-w-48`} />
          <button className="px-3 py-1.5 rounded-lg bg-gray-100 text-sm font-medium hover:bg-gray-200">Chercher</button>
        </form>
        {trouves.length > 0 && (
          <ul className="mt-2 border border-gray-200 rounded-lg divide-y divide-gray-100">
            {trouves.map(n => (
              <li key={n.id}>
                <button type="button" onClick={() => associer(n.id)} className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50">{n.titre || 'Sans titre'}{n.auteur ? ` · ${n.auteur}` : ''}</button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="titre-coeurs">
        <h2 id="titre-coeurs" className="flex items-center gap-2 text-sm font-semibold text-gray-900 mb-1"><Heart size={15} className="text-primary" aria-hidden /> Coups de cœur</h2>
        <p className="text-xs text-gray-600 mb-3">La marque paraît sur la fiche et dans les résultats, avec un filtre dédié au catalogue. Les dates sont facultatives.</p>
        <ul className="divide-y divide-gray-100 mb-3">
          {data?.coups_de_coeur?.map((c: any) => (
            <li key={c.id} className="flex items-center justify-between gap-3 py-2 text-sm">
              <span className="min-w-0">{c.texte || 'Sans texte'}{c.auteur ? <span className="text-gray-600"> · {c.auteur}</span> : null}
                {(c.date_debut || c.date_fin) && <span className="block text-xs text-gray-600">{c.date_debut ?? '…'} au {c.date_fin ?? '…'}</span>}
              </span>
              <button onClick={() => retirerCoeur(c.id)} aria-label="Retirer ce coup de cœur" className="p-1.5 text-gray-500 hover:text-red-600"><Trash2 size={13} aria-hidden /></button>
            </li>
          ))}
          {data?.coups_de_coeur?.length === 0 && <li className="py-2 text-sm text-gray-600">Aucun coup de cœur.</li>}
        </ul>
        <form onSubmit={ajouterCoeur} className="grid sm:grid-cols-2 gap-3">
          <label className="sm:col-span-2 text-xs font-medium text-gray-700 space-y-1 block"><span>Mot du bibliothécaire</span>
            <textarea rows={3} value={coeur.texte} onChange={e => setCoeur(c => ({ ...c, texte: e.target.value }))} className={champ} /></label>
          <label className="text-xs font-medium text-gray-700 space-y-1 block"><span>Signature</span>
            <input value={coeur.auteur} onChange={e => setCoeur(c => ({ ...c, auteur: e.target.value }))} className={champ} /></label>
          <label className="text-xs font-medium text-gray-700 space-y-1 block"><span>Bibliothèque</span>
            <select value={coeur.site_id} onChange={e => setCoeur(c => ({ ...c, site_id: e.target.value }))} className={champ}>
              <option value="">Tout le réseau</option>
              {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select></label>
          <label className="text-xs font-medium text-gray-700 space-y-1 block"><span>Du</span>
            <input type="date" value={coeur.date_debut} onChange={e => setCoeur(c => ({ ...c, date_debut: e.target.value }))} className={champ} /></label>
          <label className="text-xs font-medium text-gray-700 space-y-1 block"><span>Au</span>
            <input type="date" value={coeur.date_fin} onChange={e => setCoeur(c => ({ ...c, date_fin: e.target.value }))} className={champ} /></label>
          <div className="sm:col-span-2"><button className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90">Ajouter le coup de cœur</button></div>
        </form>
      </section>
    </div>
  )
}
