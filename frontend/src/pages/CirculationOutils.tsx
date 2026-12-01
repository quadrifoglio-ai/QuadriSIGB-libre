import { useEffect, useId, useState } from 'react'
import { Wrench, FileText, X } from 'lucide-react'
import { api } from '../lib/api'
import { dateFr } from '../lib/format'
import { useSite } from '../contexts/SiteContext'
import { demander, messageErreur, notifier } from '../lib/dialogue'

const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm'
const etiquette = 'text-xs font-medium text-gray-600 block mb-1'

function Depots() {
  const uid = useId()
  const { sites } = useSite()
  const [l, setL] = useState<any[]>([]); const [f, setF] = useState<any>({ codes: '', site_depot_id: '', localisation: '', date_fin: '', duree_pret_jours: '' })
  const [res, setRes] = useState<any[] | null>(null)
  const charger = () => api.get('/circulation/depots').then(r => setL(r.data))
  useEffect(() => { charger() }, [])
  async function deposer() {
    try {
      const r = await api.post('/circulation/depots', { codes_barres: f.codes.split(/[\s,;]+/).filter(Boolean), site_depot_id: Number(f.site_depot_id), localisation: f.localisation || null, date_fin: f.date_fin || null, duree_pret_jours: f.duree_pret_jours ? Number(f.duree_pret_jours) : null })
      setRes(r.data); charger()
    } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  return (
    <div className="space-y-4" data-testid="depots">
      <div className="bg-white border rounded-xl p-4 space-y-3">
        <p className="text-xs text-gray-500">Le document garde sa bibliothèque d'appartenance et passe au statut « En dépôt ». Rendu au lieu de dépôt, il y reste ; rendu ailleurs, il y retourne.</p>
        <div><label className={etiquette} htmlFor={`${uid}-c`}>Codes-barres, séparés par des espaces ou des retours à la ligne</label><textarea id={`${uid}-c`} rows={3} className={champ + ' font-mono'} value={f.codes} onChange={e => setF({ ...f, codes: e.target.value })} /></div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div><label className={etiquette} htmlFor={`${uid}-s`}>Lieu de dépôt</label><select id={`${uid}-s`} className={champ} value={f.site_depot_id} onChange={e => setF({ ...f, site_depot_id: e.target.value })}><option value="">Choisir</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>
          <div><label className={etiquette} htmlFor={`${uid}-l`}>Localisation temporaire</label><input id={`${uid}-l`} className={champ} value={f.localisation} onChange={e => setF({ ...f, localisation: e.target.value })} /></div>
          <div><label className={etiquette} htmlFor={`${uid}-f`}>Fin du dépôt</label><input id={`${uid}-f`} type="date" className={champ} value={f.date_fin} onChange={e => setF({ ...f, date_fin: e.target.value })} /></div>
          <div><label className={etiquette} htmlFor={`${uid}-d`}>Durée de prêt propre (jours)</label><input id={`${uid}-d`} type="number" min={1} className={champ} value={f.duree_pret_jours} onChange={e => setF({ ...f, duree_pret_jours: e.target.value })} /></div>
        </div>
        <div className="flex justify-end"><button disabled={!f.codes.trim() || !f.site_depot_id} onClick={deposer} className="px-4 py-2 rounded-lg bg-primary text-white text-sm disabled:opacity-40">Déposer</button></div>
        {res && <ul className="text-xs space-y-0.5">{res.map((x, i) => <li key={i} className={x.ok ? 'text-green-700' : 'text-red-600'}>{x.code_barres} : {x.detail}</li>)}</ul>}
      </div>
      <div className="bg-white border rounded-xl overflow-hidden">
        <table className="w-full text-sm"><thead className="bg-gray-50 text-xs text-gray-400 uppercase"><tr><th className="px-3 py-2 text-left">Document</th><th className="px-3 py-2 text-left">Appartient à</th><th className="px-3 py-2 text-left">Déposé à</th><th className="px-3 py-2 text-left">Fin</th><th className="px-3 py-2 text-left">Prêt</th><th /></tr></thead>
          <tbody>{l.map(d => <tr key={d.id} className="border-t border-gray-50"><td className="px-3 py-2">{d.titre}<span className="block text-xs text-gray-400 font-mono">{d.code_barres}</span></td><td className="px-3 py-2 text-xs">{d.site_appartenance}</td><td className="px-3 py-2 text-xs">{d.site_depot}{d.localisation_temporaire ? `, ${d.localisation_temporaire}` : ''}</td><td className={`px-3 py-2 text-xs ${d.depot_fin && d.depot_fin < new Date().toISOString().slice(0, 10) ? 'text-red-600 font-medium' : ''}`}>{dateFr(d.depot_fin, 'sans terme')}</td><td className="px-3 py-2 text-xs">{d.depot_duree_pret_jours ? `${d.depot_duree_pret_jours} j` : 'règle du site'}</td>
            <td className="px-3 py-2 text-right"><button className="text-xs text-primary" onClick={async () => { if (await demander(`Clore le dépôt de « ${d.titre} » ? Le document repart vers ${d.site_appartenance}.`)) { await api.delete(`/exemplaires/${d.id}/depot`); charger() } }}>Clore</button></td></tr>)}
            {l.length === 0 && <tr><td colSpan={6} className="px-4 py-6 text-center text-gray-400">Aucun document en dépôt</td></tr>}</tbody></table>
      </div>
    </div>
  )
}

function ReportCollectif() {
  const uid = useId()
  const { sites, siteActif } = useSite()
  const [f, setF] = useState({ date_debut: '', date_fin: '', nouvelle_date: '', site_id: String(siteActif?.id ?? '') })
  const [simu, setSimu] = useState<any>(null)
  const corps = () => ({ date_debut: f.date_debut, date_fin: f.date_fin, nouvelle_date: f.nouvelle_date, site_id: f.site_id ? Number(f.site_id) : null })
  async function simuler() { try { setSimu((await api.post('/circulation/reporter-retours', { ...corps(), simuler: true })).data) } catch (e) { notifier(messageErreur(e), 'erreur') } }
  async function appliquer() {
    if (!await demander(`Reporter ${simu.prets_concernes} prêts au ${dateFr(f.nouvelle_date)} ?`)) return
    try { const r = await api.post('/circulation/reporter-retours', { ...corps(), simuler: false }); notifier(`${r.data.prets_reportes} prêts reportés`, 'succes'); setSimu(null) } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  const pret = f.date_debut && f.date_fin && f.nouvelle_date
  return (
    <div className="bg-white border rounded-xl p-4 space-y-3 max-w-3xl" data-testid="report-collectif">
      <p className="text-xs text-gray-500">Après une fermeture imprévue, reportez d'un geste les retours échéant dans une période. La simulation compte les prêts sans rien modifier.</p>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div><label className={etiquette} htmlFor={`${uid}-a`}>Échéances du</label><input id={`${uid}-a`} type="date" className={champ} value={f.date_debut} onChange={e => { setF({ ...f, date_debut: e.target.value }); setSimu(null) }} /></div>
        <div><label className={etiquette} htmlFor={`${uid}-b`}>au</label><input id={`${uid}-b`} type="date" className={champ} value={f.date_fin} onChange={e => { setF({ ...f, date_fin: e.target.value }); setSimu(null) }} /></div>
        <div><label className={etiquette} htmlFor={`${uid}-n`}>Nouvelle date</label><input id={`${uid}-n`} type="date" className={champ} value={f.nouvelle_date} onChange={e => { setF({ ...f, nouvelle_date: e.target.value }); setSimu(null) }} /></div>
        <div><label className={etiquette} htmlFor={`${uid}-s`}>Bibliothèque</label><select id={`${uid}-s`} className={champ} value={f.site_id} onChange={e => { setF({ ...f, site_id: e.target.value }); setSimu(null) }}><option value="">Toutes les miennes</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>
      </div>
      <div className="flex items-center gap-3">
        <button disabled={!pret} onClick={simuler} className="px-3 py-2 rounded-lg border text-sm disabled:opacity-40">Simuler</button>
        {simu && <><span className="text-sm text-gray-800">{simu.prets_concernes} prêts, {simu.lecteurs_concernes} lecteurs</span><button disabled={!simu.prets_concernes} onClick={appliquer} className="px-3 py-2 rounded-lg bg-primary text-white text-sm disabled:opacity-40">Appliquer</button></>}
      </div>
    </div>
  )
}

function RapportsSecours() {
  const [l, setL] = useState<any[]>([]); const [d, setD] = useState<any>(null)
  useEffect(() => { api.get('/circulation/secours/rapports').then(r => setL(r.data)) }, [])
  async function pdf(id: number) { const r = await api.get(`/circulation/secours/rapports/${id}/pdf`, { responseType: 'blob' }); window.open(URL.createObjectURL(r.data), '_blank') }
  return (
    <div className="space-y-3" data-testid="rapports-secours">
      <div className="bg-white border rounded-xl overflow-hidden"><table className="w-full text-sm"><thead className="bg-gray-50 text-xs text-gray-400 uppercase"><tr><th className="px-3 py-2 text-left">Date</th><th className="px-3 py-2 text-left">Bibliothèque</th><th className="px-3 py-2 text-left">Agent</th><th className="px-3 py-2 text-right">Opérations</th><th className="px-3 py-2 text-right">Restituées</th><th className="px-3 py-2 text-right">Conflits</th><th /></tr></thead>
        <tbody>{l.map(r => <tr key={r.id} className="border-t border-gray-50"><td className="px-3 py-2 text-xs">{dateFr(r.created_at)}</td><td className="px-3 py-2 text-xs">{r.site_nom}</td><td className="px-3 py-2 text-xs">{r.agent_login}</td><td className="px-3 py-2 text-right">{r.nb_operations}</td><td className="px-3 py-2 text-right">{r.nb_reussies}</td><td className={`px-3 py-2 text-right ${r.nb_conflits ? 'text-red-600 font-medium' : ''}`}>{r.nb_conflits}</td>
          <td className="px-3 py-2 text-right text-xs space-x-2"><button className="text-primary" onClick={() => api.get(`/circulation/secours/rapports/${r.id}`).then(x => setD(x.data))}>Détail</button><button className="text-primary" onClick={() => pdf(r.id)}><FileText size={12} className="inline mr-0.5" />PDF</button></td></tr>)}
          {l.length === 0 && <tr><td colSpan={7} className="px-4 py-6 text-center text-gray-400">Aucune panne restituée</td></tr>}</tbody></table></div>
      {d && <div className="bg-white border rounded-xl p-4"><div className="flex justify-between mb-2"><p className="text-sm font-semibold">Rapport n° {d.id}</p><button aria-label="Fermer le rapport" onClick={() => setD(null)}><X size={14} /></button></div>
        <ul className="text-xs space-y-0.5">{d.detail.map((o: any, i: number) => <li key={i} className={o.ok ? 'text-gray-700' : 'text-red-600'}>{o.horodatage} {o.type === 'retour' ? 'Retour' : 'Prêt'} {o.code_barres} {o.numero_usager ?? ''} : {o.detail}</li>)}</ul></div>}
    </div>
  )
}

function MessagesDocument() {
  const uid = useId()
  const [code, setCode] = useState(''); const [doc, setDoc] = useState<any>(null); const [msg, setMsg] = useState('')
  async function chercher() {
    try { const r = await api.get(`/circulation/exemplaire/${encodeURIComponent(code.trim())}`); setDoc(r.data); setMsg(r.data.message_circulation ?? '') }
    catch (e) { setDoc(null); notifier(messageErreur(e), 'erreur') }
  }
  async function enregistrer() {
    try { await api.put(`/exemplaires/${doc.id}/message-circulation`, { message: msg }); notifier('Message enregistré', 'succes') } catch (e) { notifier(messageErreur(e), 'erreur') }
  }
  return (
    <div className="bg-white border rounded-xl p-4 space-y-3 max-w-2xl" data-testid="messages-document">
      <p className="text-xs text-gray-500">Ce message s'affiche à l'agent, avec un signal, à chaque prêt et à chaque retour du document : contenu d'un jeu, disque joint, fragilité.</p>
      <div className="flex gap-2"><label className="sr-only" htmlFor={`${uid}-c`}>Code-barres</label><input id={`${uid}-c`} className={champ + ' font-mono'} placeholder="Code-barres" value={code} onChange={e => setCode(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') chercher() }} /><button disabled={!code.trim()} onClick={chercher} className="px-3 rounded-lg border text-sm disabled:opacity-40">Ouvrir</button></div>
      {doc && <><p className="text-sm text-gray-800">{doc.titre}</p><label className={etiquette} htmlFor={`${uid}-m`}>Message</label><textarea id={`${uid}-m`} rows={3} maxLength={500} className={champ} value={msg} onChange={e => setMsg(e.target.value)} /><div className="flex justify-end"><button onClick={enregistrer} className="px-4 py-2 rounded-lg bg-primary text-white text-sm">Enregistrer</button></div></>}
    </div>
  )
}

/** Gestes moins fréquents du service de prêt : dépôts, reports, rapports de panne, messages. */
export default function CirculationOutils() {
  const [o, setO] = useState<'depots' | 'report' | 'secours' | 'messages'>('depots')
  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex items-center gap-3 mb-6"><Wrench className="text-primary" size={22} /><h1 className="text-xl font-bold text-gray-800">Outils du guichet</h1></div>
      <div className="flex gap-1 mb-6 bg-gray-100 rounded-xl p-1 w-fit">
        {([['depots', 'Dépôts temporaires'], ['report', 'Report des retours'], ['secours', 'Rapports du mode de secours'], ['messages', 'Messages de document']] as const).map(([k, l]) => (
          <button key={k} onClick={() => setO(k)} className={`px-4 py-2 rounded-lg text-sm font-medium ${o === k ? 'bg-white shadow text-gray-800' : 'text-gray-500 hover:text-gray-700'}`}>{l}</button>))}
      </div>
      {o === 'depots' && <Depots />}{o === 'report' && <ReportCollectif />}{o === 'secours' && <RapportsSecours />}{o === 'messages' && <MessagesDocument />}
    </div>
  )
}
