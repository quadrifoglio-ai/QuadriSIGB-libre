import { useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useSite } from '../contexts/SiteContext'
import { useStatutsExemplaire } from '../hooks/useStatutsExemplaire'
import { demander, notifier } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'

const inputCls = 'border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'

/** Campagnes : le statut d'absence des documents non retrouvés et le récolement des documents numériques. */
export default function CampagneRecolement({ manquants, siteId }: { manquants?: { id: number }[]; siteId?: number | null }) {
  const uid = useId()
  const qc = useQueryClient()
  const { sitesAgent: sites, siteActif } = useSite()
  const { actifs: statuts } = useStatutsExemplaire()
  const { data: campagnes = [] } = useQuery<any[]>({ queryKey: ['recolement-campagnes'], queryFn: () => axios.get('/api/recolement/campagnes').then(r => r.data) })
  const [choisie, setChoisie] = useState('')
  const [form, setForm] = useState({ libelle: '', statut_absent: 'absent_recolement', genre: 'physique', site_id: '' })
  const [bilan, setBilan] = useState<any | null>(null)
  const [num, setNum] = useState({ type_doc: '', section: '', marquer_absents: false })
  const [detail, setDetail] = useState<any | null>(null)
  const erreur = (e: unknown) => notifier(messageErreur(e), 'erreur')
  const maj = () => qc.invalidateQueries({ queryKey: ['recolement-campagnes'] })
  const campagne = campagnes.find(c => String(c.id) === choisie)
  const creer = useMutation({
    mutationFn: () => axios.post('/api/recolement/campagnes', { ...form, site_id: (form.site_id ? Number(form.site_id) : siteId ?? siteActif?.id) ?? null }),
    onSuccess: r => { setChoisie(String(r.data.id)); setForm(f => ({ ...f, libelle: '' })); maj() }, onError: erreur,
  })
  const absents = useMutation({
    mutationFn: () => axios.post(`/api/recolement/campagnes/${choisie}/absents`, { exemplaire_ids: (manquants ?? []).map(m => m.id) }),
    onSuccess: r => { notifier(`${r.data.absents} document(s) déclaré(s) absent(s). Ils regagneront leur statut dès qu'ils réapparaîtront.`, 'succes'); maj() }, onError: erreur,
  })
  const numerique = useMutation({
    mutationFn: () => axios.post(`/api/recolement/campagnes/${choisie}/numerique`, { ...num, type_doc: num.type_doc || null, section: num.section || null }),
    onSuccess: r => { setBilan(r.data); maj() }, onError: erreur,
  })
  const voir = async () => { try { setDetail(await axios.get(`/api/recolement/campagnes/${choisie}`).then(r => r.data)) } catch (e) { erreur(e) } }
  return (
    <section className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5 space-y-3">
      <h3 className="text-sm font-semibold text-gray-800">Campagne de récolement</h3>
      <div className="flex flex-wrap items-end gap-2">
        <div><label htmlFor={`${uid}-c`} className="text-xs text-gray-500 block mb-1">Campagne</label>
          <select id={`${uid}-c`} value={choisie} onChange={e => { setChoisie(e.target.value); setBilan(null); setDetail(null) }} className={inputCls}>
            <option value="">Choisir</option>
            {campagnes.map(c => <option key={c.id} value={c.id}>{c.libelle}{c.site_nom ? ` · ${c.site_nom}` : ''} ({c.nb_absents - c.nb_retrouves} absent(s))</option>)}
          </select></div>
        {choisie && <button onClick={voir} className="px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Voir les absents</button>}
        {choisie && campagne?.genre === 'physique' && !!manquants?.length && (
          <button onClick={async () => { if (await demander(`Déclarer absents les ${manquants.length} document(s) manquant(s) de ce rapport ?`, 'Déclarer absents')) absents.mutate() }}
            className="px-3 py-2 bg-primary text-white rounded-lg text-sm">Déclarer absents les {manquants.length} manquants</button>
        )}
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer text-primary text-xs">Nouvelle campagne</summary>
        <div className="flex flex-wrap items-end gap-2 mt-2">
          <div className="flex-1 min-w-60"><label htmlFor={`${uid}-l`} className="text-xs text-gray-500 block mb-1">Libellé</label>
            <input id={`${uid}-l`} value={form.libelle} onChange={e => setForm({ ...form, libelle: e.target.value })} placeholder="Absent du récolement 2026, bibliothèque de X" className={`${inputCls} w-full`} /></div>
          {sites.length > 1 && <div><label htmlFor={`${uid}-b`} className="text-xs text-gray-500 block mb-1">Bibliothèque</label>
            <select id={`${uid}-b`} value={form.site_id} onChange={e => setForm({ ...form, site_id: e.target.value })} className={inputCls}><option value="">Celle du récolement</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>}
          <div><label htmlFor={`${uid}-s`} className="text-xs text-gray-500 block mb-1">Statut posé</label>
            <select id={`${uid}-s`} value={form.statut_absent} onChange={e => setForm({ ...form, statut_absent: e.target.value })} className={inputCls}>{statuts.map(s => <option key={s.code} value={s.code}>{s.libelle}</option>)}</select></div>
          <div><label htmlFor={`${uid}-g`} className="text-xs text-gray-500 block mb-1">Documents</label>
            <select id={`${uid}-g`} value={form.genre} onChange={e => setForm({ ...form, genre: e.target.value })} className={inputCls}><option value="physique">Physiques</option><option value="numerique">Numériques</option></select></div>
          <button disabled={!form.libelle.trim()} onClick={() => creer.mutate()} className="px-3 py-2 border border-gray-200 rounded-lg text-sm disabled:opacity-40">Ouvrir</button>
        </div>
      </details>
      {campagne?.genre === 'numerique' && (
        <div className="border-t border-gray-100 pt-3 space-y-2">
          <p className="text-xs text-gray-500">Le produit vérifie le lien de chaque exemplaire numérique du périmètre, puis rend le rapport.</p>
          <div className="flex flex-wrap items-end gap-2">
            <div><label htmlFor={`${uid}-nt`} className="text-xs text-gray-500 block mb-1">Type</label><input id={`${uid}-nt`} value={num.type_doc} onChange={e => setNum({ ...num, type_doc: e.target.value })} className={inputCls} /></div>
            <div><label htmlFor={`${uid}-ns`} className="text-xs text-gray-500 block mb-1">Section</label><input id={`${uid}-ns`} value={num.section} onChange={e => setNum({ ...num, section: e.target.value })} className={inputCls} /></div>
            <label className="text-sm flex items-center gap-1.5 pb-2"><input type="checkbox" checked={num.marquer_absents} onChange={e => setNum({ ...num, marquer_absents: e.target.checked })} /> Déclarer absents les documents injoignables</label>
            <button onClick={() => numerique.mutate()} disabled={numerique.isPending} className="px-3 py-2 bg-primary text-white rounded-lg text-sm disabled:opacity-40">Lancer la vérification</button>
          </div>
          {bilan && (
            <div role="status" className="text-sm">
              <p>{bilan.verifies} vérifié(s) : {bilan.accessibles} accessible(s), {bilan.injoignables.length} injoignable(s), {bilan.sans_lien.length} sans lien, {bilan.absents_poses} déclaré(s) absent(s).</p>
              <ul className="text-xs text-red-600 mt-1 space-y-0.5">{[...bilan.injoignables, ...bilan.sans_lien].slice(0, 30).map((x: any) => <li key={x.exemplaire_id}>{x.titre} {x.url ? `· ${x.url}` : '· aucun lien'}</li>)}</ul>
            </div>
          )}
        </div>
      )}
      {detail && (
        <div className="border-t border-gray-100 pt-3 max-h-64 overflow-auto">
          <table className="w-full text-xs">
            <thead className="text-gray-500"><tr><th className="text-left py-1">Code-barres</th><th className="text-left py-1">Titre</th><th className="text-left py-1">Absent depuis</th><th className="text-left py-1">Retrouvé</th></tr></thead>
            <tbody>{detail.absences.map((a: any) => <tr key={a.exemplaire_id} className="border-t border-gray-50"><td className="py-1 font-mono">{a.code_barres}</td><td className="py-1">{a.titre}</td><td className="py-1">{a.date_absence}</td><td className="py-1">{a.date_levee ? `${a.date_levee} (${a.levee_par})` : ''}</td></tr>)}</tbody>
          </table>
          {detail.absences.length === 0 && <p className="text-center text-gray-400 text-xs py-3">Aucun document absent.</p>}
        </div>
      )}
    </section>
  )
}
