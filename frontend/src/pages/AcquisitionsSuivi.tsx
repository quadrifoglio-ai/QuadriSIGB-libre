import { useState, useId } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { ClipboardList, Download, Mail, Printer, FileDown } from 'lucide-react'
import { useSite } from '../contexts/SiteContext'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { dateFr } from '../lib/format'
import { notifier } from '../lib/dialogue'
import { messageErreur, telecharger } from '../lib/acquisitions'

const inputCls = 'border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
type Onglet = 'attente' | 'relances' | 'historique'

export default function AcquisitionsSuivi() {
  const uid = useId()
  const qc = useQueryClient()
  const { sitesAgent: sites } = useSite()
  const [onglet, setOnglet] = useState<Onglet>('attente')
  const [f, setF] = useState({ statut_ligne: 'en_attente', etat_fournisseur: '', fournisseur_id: '', site_id: '', numero: '', engagement: '', exercice: '', titre: '', auteur: '', retard_min: '' })
  const params = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== ''))
  const [jours, setJours] = useState('')
  const [choix, setChoix] = useState<Set<number>>(new Set())
  const [message, setMessage] = useState('')
  const [lettre, setLettre] = useState<{ objet: string; corps: string; id: number } | null>(null)

  const { data, isFetching } = useQuery({
    queryKey: ['acq-suivi', params],
    queryFn: () => axios.get('/api/acquisitions/suivi', { params }).then(r => r.data),
    enabled: onglet === 'attente',
  })
  const { data: fournisseurs = [] } = useQuery<any[]>({ queryKey: ['acq-fournisseurs'], queryFn: () => axios.get('/api/acquisitions/fournisseurs').then(r => r.data) })
  const { data: etats = [] } = useQuery<any[]>({ queryKey: ['acq-valeurs', 'etat_fournisseur'], queryFn: () => axios.get('/api/acquisitions/valeurs', { params: { famille: 'etat_fournisseur' } }).then(r => r.data) })
  const { data: apercu } = useQuery({
    queryKey: ['acq-relances-apercu', jours],
    queryFn: () => axios.get('/api/acquisitions/relances/apercu', { params: { jours: jours || undefined } }).then(r => r.data),
    enabled: onglet === 'relances',
  })
  const { data: historique = [] } = useQuery<any[]>({
    queryKey: ['acq-relances'],
    queryFn: () => axios.get('/api/acquisitions/relances').then(r => r.data),
    enabled: onglet === 'historique',
  })
  const lignes: any[] = data?.lignes ?? []
  const { sorted, sort, toggle } = useSort<any>(lignes, 'date_commande')

  const relanceMut = useMutation({
    mutationFn: (v: { groupe: any; canal: string }) => {
      const ids = v.groupe.lignes.filter((l: any) => choix.has(l.ligne_id)).map((l: any) => l.ligne_id)
      return axios.post('/api/acquisitions/relances', {
        fournisseur_id: v.groupe.fournisseur_id, ligne_ids: ids.length ? ids : v.groupe.lignes.map((l: any) => l.ligne_id),
        canal: v.canal, email: v.groupe.email, message,
      })
    },
    onSuccess: r => {
      notifier(r.data.canal === 'courriel' ? 'Relance envoyée par courriel.' : 'Lettre de relance préparée.', 'succes')
      setLettre({ objet: r.data.objet, corps: r.data.corps, id: r.data.id })
      setChoix(new Set())
      qc.invalidateQueries({ queryKey: ['acq-relances-apercu'] })
      qc.invalidateQueries({ queryKey: ['acq-relances'] })
    },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const bascule = (id: number) => setChoix(s => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })
  const Champ = ({ cle, libelle, ...r }: any) => (
    <input aria-label={libelle} placeholder={libelle} value={(f as any)[cle]} onChange={e => setF(x => ({ ...x, [cle]: e.target.value }))} className={inputCls} {...r} />
  )

  return (
    <div className="p-8 max-w-7xl">
      <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3 mb-1"><ClipboardList size={24} className="text-primary" /> Suivi des commandes</h1>
      <p className="text-sm text-gray-500 mb-5">Les documents attendus, les réponses des fournisseurs et les relances.</p>
      <div className="flex gap-1 border-b border-gray-200 mb-5" role="tablist">
        {([['attente', 'Documents commandés'], ['relances', 'Relances à émettre'], ['historique', 'Relances émises']] as [Onglet, string][]).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={onglet === k} onClick={() => setOnglet(k)}
            className={clsx('px-4 py-2 text-sm font-medium border-b-2 -mb-px', onglet === k ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700')}>{l}</button>
        ))}
      </div>

      {onglet === 'attente' && (
        <>
          <div className="flex flex-wrap gap-2 mb-4 items-center">
            <select aria-label="État de la ligne" value={f.statut_ligne} onChange={e => setF(x => ({ ...x, statut_ligne: e.target.value }))} className={inputCls}>
              <option value="en_attente">En attente</option><option value="recue">Reçues</option><option value="annulee">Annulées</option><option value="">Toutes</option>
            </select>
            <select aria-label="Réponse du fournisseur" value={f.etat_fournisseur} onChange={e => setF(x => ({ ...x, etat_fournisseur: e.target.value }))} className={inputCls}>
              <option value="">Toute réponse</option>
              {etats.map(v => <option key={v.code} value={v.code}>{v.libelle}</option>)}
            </select>
            <select aria-label="Fournisseur" value={f.fournisseur_id} onChange={e => setF(x => ({ ...x, fournisseur_id: e.target.value }))} className={inputCls}>
              <option value="">Tous les fournisseurs</option>
              {fournisseurs.map(v => <option key={v.id} value={v.id}>{v.nom}</option>)}
            </select>
            {sites.length > 1 && (
              <select aria-label="Bibliothèque" value={f.site_id} onChange={e => setF(x => ({ ...x, site_id: e.target.value }))} className={inputCls}>
                <option value="">Toutes les bibliothèques</option>
                {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
              </select>
            )}
            {Champ({ cle: 'numero', libelle: 'Numéro' })}
            {Champ({ cle: 'engagement', libelle: 'Engagement' })}
            {Champ({ cle: 'exercice', libelle: 'Exercice', inputMode: 'numeric', className: clsx(inputCls, 'w-24') })}
            {Champ({ cle: 'titre', libelle: 'Titre' })}
            {Champ({ cle: 'auteur', libelle: 'Auteur' })}
            {Champ({ cle: 'retard_min', libelle: 'Jours depuis l\'envoi', inputMode: 'numeric', className: clsx(inputCls, 'w-44') })}
            <button onClick={() => telecharger('/api/acquisitions/suivi', { ...params, format: 'xlsx' }, 'suivi_commandes.xlsx').catch(e => notifier(messageErreur(e), 'erreur'))}
              className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50"><Download size={14} /> Tableur</button>
            <button onClick={() => telecharger('/api/acquisitions/suivi', { ...params, format: 'csv' }, 'suivi_commandes.csv').catch(e => notifier(messageErreur(e), 'erreur'))}
              className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50"><FileDown size={14} /> CSV</button>
          </div>
          <div className="bg-white rounded-xl shadow-card overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 border-b border-gray-100"><tr>
                <SortHeader label="Commande" sortKey="numero" sort={sort} onSort={toggle} className="text-left px-4 py-2 text-xs text-gray-500" />
                <SortHeader label="Envoyée le" sortKey="date_commande" sort={sort} onSort={toggle} className="text-left px-3 py-2 text-xs text-gray-500" />
                <SortHeader label="Fournisseur" sortKey="fournisseur_nom" sort={sort} onSort={toggle} className="text-left px-3 py-2 text-xs text-gray-500" />
                <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggle} className="text-left px-3 py-2 text-xs text-gray-500" />
                <SortHeader label="Auteur" sortKey="auteur" sort={sort} onSort={toggle} className="text-left px-3 py-2 text-xs text-gray-500" />
                <SortHeader label="Commandés" sortKey="quantite" sort={sort} onSort={toggle} className="text-center px-2 py-2 text-xs text-gray-500" />
                <SortHeader label="Reçus" sortKey="quantite_recue" sort={sort} onSort={toggle} className="text-center px-2 py-2 text-xs text-gray-500" />
                <SortHeader label="Reste" sortKey="reste" sort={sort} onSort={toggle} className="text-center px-2 py-2 text-xs text-gray-500" />
                <SortHeader label="Réponse" sortKey="etat_libelle" sort={sort} onSort={toggle} className="text-left px-3 py-2 text-xs text-gray-500" />
                <SortHeader label="Relances" sortKey="nb_relances" sort={sort} onSort={toggle} className="text-center px-2 py-2 text-xs text-gray-500" />
                <SortHeader label="Anomalies" sortKey="nb_anomalies" sort={sort} onSort={toggle} className="text-center px-2 py-2 text-xs text-gray-500" />
              </tr></thead>
              <tbody className="divide-y divide-gray-50">
                {sorted.map(l => (
                  <tr key={l.ligne_id} className="hover:bg-gray-50">
                    <td className="px-4 py-2 font-medium"><Link className="text-primary hover:underline" to="/acquisitions">{l.numero}</Link>{l.site_nom ? <div className="text-xs font-normal text-gray-400">{l.site_nom}</div> : null}</td>
                    <td className="px-3 py-2 text-xs text-gray-500">{dateFr(l.date_commande)}<div className="text-gray-400">{l.jours} j</div></td>
                    <td className="px-3 py-2 text-xs text-gray-600">{l.fournisseur_nom}</td>
                    <td className="px-3 py-2 text-gray-800">{l.titre}{l.isbn ? <div className="text-xs font-mono text-gray-400">{l.isbn}</div> : null}</td>
                    <td className="px-3 py-2 text-xs text-gray-500">{l.auteur}</td>
                    <td className="px-2 py-2 text-center text-gray-600">{l.quantite}</td>
                    <td className="px-2 py-2 text-center text-gray-600">{l.quantite_recue}</td>
                    <td className="px-2 py-2 text-center">{l.reste}</td>
                    <td className="px-3 py-2 text-xs">{l.etat_libelle ?? ''}{l.motif_annulation ? <div className="text-red-500">{l.motif_annulation}</div> : null}</td>
                    <td className="px-2 py-2 text-center text-xs">{l.nb_relances || ''}</td>
                    <td className={clsx('px-2 py-2 text-center text-xs', l.nb_anomalies && 'text-red-600 font-semibold')}>{l.nb_anomalies || ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {lignes.length === 0 && <p className="py-10 text-center text-sm text-gray-400">{isFetching ? 'Chargement…' : 'Aucune ligne ne répond à ces critères.'}</p>}
          </div>
          <p className="text-xs text-gray-400 mt-2">{lignes.length} ligne(s)</p>
        </>
      )}

      {onglet === 'relances' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div><label htmlFor={`${uid}-j`} className="text-xs text-gray-500 block mb-1">Envoyées depuis au moins (jours)</label>
              <input id={`${uid}-j`} inputMode="numeric" value={jours} placeholder={String(apercu?.delai ?? '')} onChange={e => setJours(e.target.value)} className={clsx(inputCls, 'w-40')} /></div>
            <div className="flex-1 min-w-64"><label htmlFor={`${uid}-m`} className="text-xs text-gray-500 block mb-1">Message propre à cet envoi (facultatif, remplace le texte réglé)</label>
              <input id={`${uid}-m`} value={message} onChange={e => setMessage(e.target.value)} className={clsx(inputCls, 'w-full')} /></div>
          </div>
          {(apercu?.groupes ?? []).map((g: any) => (
            <section key={g.fournisseur_id} className="bg-white rounded-xl shadow-card p-4">
              <div className="flex flex-wrap items-center gap-2 mb-3">
                <h2 className="font-semibold text-gray-900 flex-1">{g.fournisseur_nom} <span className="text-xs font-normal text-gray-400">{g.email || 'sans adresse de courriel'}</span></h2>
                <button onClick={() => relanceMut.mutate({ groupe: g, canal: 'courrier' })} className="flex items-center gap-1.5 px-3 py-1.5 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50"><Printer size={14} /> Préparer la lettre</button>
                <button disabled={!g.email} onClick={() => relanceMut.mutate({ groupe: g, canal: 'courriel' })} className="flex items-center gap-1.5 px-3 py-1.5 bg-primary text-white rounded-lg text-sm disabled:opacity-40"><Mail size={14} /> Envoyer par courriel</button>
              </div>
              <ul className="divide-y divide-gray-50 text-sm">
                {g.lignes.map((l: any) => (
                  <li key={l.ligne_id} className="py-1.5">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={choix.has(l.ligne_id)} onChange={() => bascule(l.ligne_id)} />
                      <span className="flex-1">{l.titre}{l.auteur ? `, ${l.auteur}` : ''}</span>
                      <span className="text-xs text-gray-400">{l.numero} · {l.jours} j · {l.reste} attendu(s){l.nb_relances ? ` · déjà relancée ${l.nb_relances} fois` : ''}</span>
                    </label>
                  </li>
                ))}
              </ul>
              <p className="text-xs text-gray-400 mt-2">Sans coche, la relance reprend toutes les lignes de ce fournisseur.</p>
            </section>
          ))}
          {apercu && apercu.groupes.length === 0 && <p className="py-10 text-center text-sm text-gray-400">Aucune ligne à relancer à ce délai.</p>}
        </div>
      )}

      {onglet === 'historique' && (
        <div className="bg-white rounded-xl shadow-card divide-y divide-gray-50">
          {historique.map(r => (
            <div key={r.id} className="px-4 py-3 flex flex-wrap items-center gap-3 text-sm">
              <span className="font-medium text-gray-800 flex-1">{r.fournisseur_nom}</span>
              <span className="text-xs text-gray-500">{r.nb_lignes} ligne(s) · {r.canal === 'courriel' ? `courriel à ${r.destinataire}` : 'lettre'} · {dateFr(r.created_at)} · {r.created_by}</span>
              <button onClick={() => setLettre({ objet: r.objet, corps: r.corps, id: r.id })} className="text-xs text-primary hover:underline">Lire</button>
              <button onClick={() => telecharger(`/api/acquisitions/relances/${r.id}/pdf`, {}, `relance_${r.id}.pdf`).catch(e => notifier(messageErreur(e), 'erreur'))} className="text-xs text-primary hover:underline">PDF</button>
            </div>
          ))}
          {historique.length === 0 && <p className="py-10 text-center text-sm text-gray-400">Aucune relance émise.</p>}
        </div>
      )}

      {lettre && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={() => setLettre(null)}>
          <div role="dialog" aria-modal="true" aria-label={lettre.objet} onKeyDown={e => { if (e.key === 'Escape') setLettre(null) }}
            className="bg-white rounded-2xl shadow-2xl p-6 max-w-2xl w-full max-h-[85vh] overflow-auto" onClick={e => e.stopPropagation()}>
            <h2 className="font-semibold text-gray-900 mb-3">{lettre.objet}</h2>
            <pre className="whitespace-pre-wrap text-sm text-gray-700 font-sans">{lettre.corps}</pre>
            <div className="flex justify-end gap-2 mt-4">
              <button autoFocus onClick={() => setLettre(null)} className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Fermer</button>
              <button onClick={() => telecharger(`/api/acquisitions/relances/${lettre.id}/pdf`, {}, `relance_${lettre.id}.pdf`)} className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-lg text-sm"><Printer size={14} /> Télécharger le PDF</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
