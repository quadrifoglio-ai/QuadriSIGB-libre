import { FormEvent, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Clapperboard, Download, Eye, EyeOff, Trash2 } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { useConfirmation } from './BoiteConfirmation'
import { detail } from './EnrolementTotp'

const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'

/** Vidéos, bandes-annonces et extraits d'une notice : saisis à la main ou rapatriés des sources réglées. */
export default function MediasNoticePanel({ noticeId }: { noticeId: number }) {
  const qc = useQueryClient()
  const { hasModuleAdmin, isDemo } = useAuth()
  const peutModifier = hasModuleAdmin('catalogage') && !isDemo
  const [demander, boite] = useConfirmation()
  const cle = ['notice-medias', noticeId]
  const { data: medias = [] } = useQuery<any[]>({ queryKey: cle, queryFn: () => axios.get(`/api/notices/${noticeId}/medias`).then(r => r.data) })
  const { data: natures = [] } = useQuery<{ code: string; libelle: string }[]>({ queryKey: ['medias-natures'], queryFn: () => axios.get('/api/notices/medias/natures').then(r => r.data) })
  const [form, setForm] = useState({ nature: '', url: '', titre: '' })
  const [erreur, setErreur] = useState('')
  const [bilan, setBilan] = useState<string[]>([])
  const actualiser = () => qc.invalidateQueries({ queryKey: cle })

  const ajouter = async (e: FormEvent) => {
    e.preventDefault(); setErreur('')
    try { await axios.post(`/api/notices/${noticeId}/medias`, form); setForm({ nature: form.nature, url: '', titre: '' }); actualiser() }
    catch (err) { setErreur(detail(err, 'Média refusé.')) }
  }
  const rapatrier = async () => {
    setErreur(''); setBilan([])
    try {
      const r = await axios.post(`/api/notices/${noticeId}/medias/rapatrier`, {})
      setBilan(r.data.resultats.map((s: any) => s.ok ? `${s.source} : ${s.ajoutes} média(s) ajouté(s), ${s.connus} déjà présent(s).` : `${s.source} : ${s.erreur}`))
      actualiser()
    } catch (err) { setErreur(detail(err, 'Le rapatriement a échoué.')) }
  }
  const basculer = async (m: any) => {
    await axios.put(`/api/notices/${noticeId}/medias/${m.id}`, { nature: m.nature, url: m.url, titre: m.titre, ordre: m.ordre, visible: !m.visible }); actualiser()
  }
  const retirer = async (m: any) => {
    if (await demander(`Retirer ce média de la notice ?`, 'Retirer')) { await axios.delete(`/api/notices/${noticeId}/medias/${m.id}`); actualiser() }
  }

  return (
    <section className="bg-white rounded-xl border border-gray-200 p-5 mt-4" data-testid="medias-notice">
      {boite}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-1">
        <h3 className="text-sm font-semibold text-gray-900 flex items-center gap-2"><Clapperboard size={15} className="text-primary" aria-hidden /> Vidéos, bandes-annonces et extraits</h3>
        {peutModifier && <button type="button" onClick={rapatrier} className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-gray-200 rounded-lg text-xs text-gray-700 hover:bg-gray-50"><Download size={13} aria-hidden /> Rapatrier des sources</button>}
      </div>
      <p className="text-xs text-gray-500 mb-3">Le portail affiche ces médias sur la fiche de la notice, en plus des liens de recherche vers les sites tiers. Les sources se déclarent dans Réglages du portail, Raccordements.</p>
      {bilan.length > 0 && <ul role="status" className="text-xs text-gray-700 mb-3 space-y-0.5">{bilan.map((b, i) => <li key={i}>{b}</li>)}</ul>}
      {medias.length === 0 ? <p className="text-sm text-gray-400 mb-3">Aucun média sur cette notice.</p> : (
        <ul className="divide-y divide-gray-50 mb-3">
          {medias.map(m => (
            <li key={m.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-primary/10 text-primary">{m.nature_libelle}</span>
              <a href={m.url} target="_blank" rel="noopener noreferrer" className="text-gray-800 hover:underline truncate flex-1 min-w-40">{m.titre || m.url}</a>
              {m.source_libelle && <span className="text-xs text-gray-400">{m.source_libelle}</span>}
              {!m.visible && <span className="text-xs text-amber-700">Masqué au public</span>}
              {peutModifier && <>
                <button type="button" aria-label={m.visible ? 'Masquer au public' : 'Montrer au public'} onClick={() => basculer(m)} className="p-1.5 text-gray-400 hover:text-gray-700">{m.visible ? <Eye size={14} /> : <EyeOff size={14} />}</button>
                <button type="button" aria-label="Retirer ce média" onClick={() => retirer(m)} className="p-1.5 text-gray-400 hover:text-red-500"><Trash2 size={14} /></button>
              </>}
            </li>
          ))}
        </ul>
      )}
      {peutModifier && (
        <form onSubmit={ajouter} className="grid sm:grid-cols-4 gap-2 items-end border-t border-gray-50 pt-3">
          <div><label htmlFor="media-nature" className="block text-xs text-gray-500 mb-1">Nature</label>
            <select id="media-nature" required className={champ} value={form.nature} onChange={e => setForm({ ...form, nature: e.target.value })}>
              <option value="">Choisir…</option>{natures.map(n => <option key={n.code} value={n.code}>{n.libelle}</option>)}
            </select></div>
          <div className="sm:col-span-2"><label htmlFor="media-url" className="block text-xs text-gray-500 mb-1">Adresse (https)</label><input id="media-url" required type="url" className={champ} value={form.url} onChange={e => setForm({ ...form, url: e.target.value })} /></div>
          <div><label htmlFor="media-titre" className="block text-xs text-gray-500 mb-1">Titre</label><input id="media-titre" maxLength={300} className={champ} value={form.titre} onChange={e => setForm({ ...form, titre: e.target.value })} /></div>
          <button className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium sm:col-span-4 justify-self-start">Ajouter ce média</button>
        </form>
      )}
      {erreur && <p role="alert" className="text-sm text-red-600 mt-2">{erreur}</p>}
    </section>
  )
}
