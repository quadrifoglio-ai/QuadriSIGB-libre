import { useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Download, PackageOpen, Plus, Trash2, Undo2 } from 'lucide-react'
import { useSite } from '../contexts/SiteContext'
import { dateFr } from '../lib/format'
import { demander, notifier } from '../lib/dialogue'
import { messageErreur, telecharger } from '../lib/acquisitions'

const inputCls = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
const ETATS: Record<string, string> = { en_depot: 'Au dépôt', rendu: 'Rendu', retire: 'Retiré du catalogue' }

export default function Depots() {
  const uid = useId()
  const qc = useQueryClient()
  const { sitesAgent: sites, siteActif } = useSite()
  const [choisi, setChoisi] = useState<number | null>(null)
  const [statut, setStatut] = useState('en_cours')
  const [nouveau, setNouveau] = useState<any | null>(null)
  const [codes, setCodes] = useState('')
  const [bilan, setBilan] = useState<any | null>(null)
  const { data: depots = [] } = useQuery<any[]>({ queryKey: ['depots', statut], queryFn: () => axios.get('/api/depots', { params: { statut: statut || undefined } }).then(r => r.data) })
  const { data: depot } = useQuery<any>({ queryKey: ['depot', choisi], queryFn: () => axios.get(`/api/depots/${choisi}`).then(r => r.data), enabled: !!choisi })
  const { data: fonds = [] } = useQuery<any[]>({ queryKey: ['fonds'], queryFn: () => axios.get('/api/fonds').then(r => r.data).catch(() => []) })
  const rafraichir = () => { qc.invalidateQueries({ queryKey: ['depots'] }); qc.invalidateQueries({ queryKey: ['depot', choisi] }) }
  const liste = () => codes.split(/[\s,;]+/).filter(Boolean)
  const erreur = (e: unknown) => notifier(messageErreur(e), 'erreur')
  const creer = useMutation({
    mutationFn: () => axios.post('/api/depots', { ...nouveau, site_id: Number(nouveau.site_id), fonds_id: nouveau.fonds_id ? Number(nouveau.fonds_id) : null, date_retour_prevue: nouveau.date_retour_prevue || null }),
    onSuccess: r => { setNouveau(null); setChoisi(r.data.id); rafraichir() }, onError: erreur,
  })
  const retour = useMutation({
    mutationFn: () => axios.post(`/api/depots/${choisi}/retour`, { codes_barres: liste() }),
    onSuccess: r => { setBilan(r.data); setCodes(''); rafraichir() }, onError: erreur,
  })
  const rattacher = useMutation({
    mutationFn: () => axios.post(`/api/depots/${choisi}/exemplaires`, { codes_barres: liste() }),
    onSuccess: r => { notifier(`${r.data.ajoutes} exemplaire(s) rattaché(s)${r.data.inconnus.length ? `, ${r.data.inconnus.length} introuvable(s) dans cette bibliothèque` : ''}.`, r.data.inconnus.length ? 'erreur' : 'succes'); setCodes(''); rafraichir() }, onError: erreur,
  })
  const retirer = useMutation({
    mutationFn: (supprimer_notices: boolean) => axios.post(`/api/depots/${choisi}/retirer`, null, { params: { supprimer_notices } }),
    onSuccess: r => { notifier(`${r.data.exemplaires_retires} exemplaire(s) retiré(s), ${r.data.notices_retirees} notice(s) supprimée(s).`, 'succes'); rafraichir() }, onError: erreur,
  })
  const nbRendus = depot?.exemplaires?.filter((x: any) => x.statut === 'rendu').length ?? 0
  return (
    <div className="flex h-screen">
      <aside className="w-96 bg-white border-r border-gray-100 flex flex-col shrink-0">
        <div className="p-4 border-b border-gray-100 space-y-3">
          <div className="flex items-center justify-between">
            <h1 className="text-lg font-bold text-gray-900 flex items-center gap-2"><PackageOpen size={18} className="text-primary" /> Dépôts extérieurs</h1>
            <button onClick={() => setNouveau({ nom: '', site_id: siteActif?.id ?? '', fonds_id: '', date_retour_prevue: '' })} className="flex items-center gap-1 bg-primary text-white px-3 py-1.5 rounded-lg text-xs"><Plus size={13} /> Nouveau</button>
          </div>
          <p className="text-xs text-gray-500">Documents prêtés par la médiathèque départementale ou un autre réseau : arrivée, retour partiel, retrait. <Link className="text-primary underline" to="/import">Importer un fichier</Link></p>
          <select aria-label="État" value={statut} onChange={e => setStatut(e.target.value)} className={inputCls}>
            <option value="en_cours">En cours</option><option value="clos">Clos</option><option value="">Tous</option>
          </select>
        </div>
        <div className="flex-1 overflow-auto">
          {depots.map(d => (
            <button key={d.id} onClick={() => { setChoisi(d.id); setBilan(null) }} className={clsx('w-full text-left px-4 py-3 border-b border-gray-50 hover:bg-gray-50', choisi === d.id && 'bg-primary/5')}>
              <span className="text-sm font-semibold text-gray-800">{d.nom}</span>
              <span className="block text-xs text-gray-500">{d.site_nom}{d.fonds_nom ? ` · ${d.fonds_nom}` : ''}</span>
              <span className="block text-xs text-gray-400">{d.nb_en_depot} au dépôt · {d.nb_rendus} rendu(s) · {d.nb_retires} retiré(s){d.date_retour_prevue ? ` · retour le ${dateFr(d.date_retour_prevue)}` : ''}</span>
            </button>
          ))}
          {depots.length === 0 && <p className="py-12 text-center text-sm text-gray-400">Aucun dépôt</p>}
        </div>
      </aside>
      <main className="flex-1 overflow-auto p-6">
        {!depot && <p className="text-sm text-gray-400 text-center mt-20">Choisissez un dépôt.</p>}
        {depot && (
          <>
            <div className="flex flex-wrap items-center gap-2 mb-4">
              <div className="flex-1">
                <h2 className="text-xl font-bold text-gray-900">{depot.nom}</h2>
                <p className="text-sm text-gray-500">{depot.site_nom}{depot.date_arrivee ? ` · arrivé le ${dateFr(depot.date_arrivee)}` : ''}{depot.date_retour_prevue ? ` · retour prévu le ${dateFr(depot.date_retour_prevue)}` : ''}</p>
              </div>
              <button onClick={() => telecharger(`/api/depots/${depot.id}/bordereau`, { format: 'xlsx' }, `depot_${depot.id}.xlsx`).catch(erreur)} className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600"><Download size={14} /> Bordereau</button>
              <button disabled={!nbRendus} onClick={async () => { if (await demander(`Retirer du catalogue les ${nbRendus} exemplaire(s) rendu(s) ?`, 'Retirer')) retirer.mutate(false) }} className="flex items-center gap-1.5 px-3 py-2 border border-red-200 text-red-600 rounded-lg text-sm disabled:opacity-40"><Trash2 size={14} /> Retirer les rendus</button>
              <button disabled={!nbRendus} onClick={async () => { if (await demander(`Retirer les ${nbRendus} exemplaire(s) rendu(s) et supprimer les notices restées sans exemplaire ?`, 'Retirer et supprimer')) retirer.mutate(true) }} className="px-3 py-2 border border-red-200 text-red-600 rounded-lg text-sm disabled:opacity-40">… et les notices orphelines</button>
            </div>
            <div className="bg-white rounded-xl shadow-card p-4 mb-4">
              <label htmlFor={`${uid}-c`} className="text-sm font-medium text-gray-700 block mb-2">Codes-barres, à la douchette ou collés</label>
              <textarea id={`${uid}-c`} rows={3} value={codes} onChange={e => setCodes(e.target.value)} className={clsx(inputCls, 'font-mono')} />
              <div className="flex gap-2 mt-2">
                <button disabled={!codes.trim()} onClick={() => retour.mutate()} className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-lg text-sm disabled:opacity-40"><Undo2 size={14} /> Pointer le retour</button>
                <button disabled={!codes.trim()} onClick={() => rattacher.mutate()} className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 disabled:opacity-40">Rattacher au dépôt</button>
              </div>
              {bilan && (
                <p role="status" className="text-xs text-gray-600 mt-2">
                  {bilan.rendus.length} rendu(s).
                  {bilan.en_pret.length > 0 && <span className="text-amber-700"> En prêt, à récupérer d'abord : {bilan.en_pret.join(', ')}.</span>}
                  {bilan.hors_depot.length > 0 && <span className="text-red-600"> Hors de ce dépôt : {bilan.hors_depot.join(', ')}.</span>}
                </p>
              )}
            </div>
            <div className="bg-white rounded-xl shadow-card overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-gray-50 text-xs text-gray-500"><tr>
                  <th className="text-left px-4 py-2 font-medium">Code-barres</th><th className="text-left px-3 py-2 font-medium">Titre</th>
                  <th className="text-left px-3 py-2 font-medium">Cote</th><th className="text-left px-3 py-2 font-medium">État</th><th className="text-left px-3 py-2 font-medium">Retour</th></tr></thead>
                <tbody className="divide-y divide-gray-50">
                  {depot.exemplaires.map((x: any) => (
                    <tr key={x.id}>
                      <td className="px-4 py-2 font-mono text-xs">{x.code_barres}</td><td className="px-3 py-2">{x.titre}</td><td className="px-3 py-2 text-xs text-gray-500">{x.cote}</td>
                      <td className="px-3 py-2 text-xs">{ETATS[x.statut] ?? x.statut}{x.statut_exemplaire === 'pretee' ? ' · en prêt' : ''}</td>
                      <td className="px-3 py-2 text-xs text-gray-500">{x.date_retour ? dateFr(x.date_retour) : ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {depot.exemplaires.length === 0 && <p className="py-8 text-center text-sm text-gray-400">Dépôt vide.</p>}
            </div>
          </>
        )}
      </main>
      {nouveau && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setNouveau(null)}>
          <form role="dialog" aria-modal="true" aria-label="Nouveau dépôt" onKeyDown={e => { if (e.key === 'Escape') setNouveau(null) }} onSubmit={e => { e.preventDefault(); creer.mutate() }} onClick={e => e.stopPropagation()} className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4 space-y-3">
            <h2 className="font-semibold text-gray-900">Nouveau dépôt</h2>
            <div><label htmlFor={`${uid}-n`} className="text-xs text-gray-500 block mb-1">Nom *</label><input id={`${uid}-n`} autoFocus value={nouveau.nom} onChange={e => setNouveau({ ...nouveau, nom: e.target.value })} className={inputCls} /></div>
            <div><label htmlFor={`${uid}-s`} className="text-xs text-gray-500 block mb-1">Bibliothèque *</label><select id={`${uid}-s`} value={nouveau.site_id} onChange={e => setNouveau({ ...nouveau, site_id: e.target.value })} className={inputCls}><option value="">Choisir</option>{sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}</select></div>
            <div><label htmlFor={`${uid}-f`} className="text-xs text-gray-500 block mb-1">Fonds</label><select id={`${uid}-f`} value={nouveau.fonds_id} onChange={e => setNouveau({ ...nouveau, fonds_id: e.target.value })} className={inputCls}><option value="">Aucun</option>{fonds.map(f => <option key={f.id} value={f.id}>{f.nom}</option>)}</select></div>
            <div><label htmlFor={`${uid}-r`} className="text-xs text-gray-500 block mb-1">Retour prévu le</label><input id={`${uid}-r`} type="date" value={nouveau.date_retour_prevue} onChange={e => setNouveau({ ...nouveau, date_retour_prevue: e.target.value })} className={inputCls} /></div>
            <div className="flex gap-3 pt-2">
              <button type="button" onClick={() => setNouveau(null)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Annuler</button>
              <button type="submit" disabled={!nouveau.nom.trim() || !nouveau.site_id} className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm disabled:opacity-40">Créer</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
