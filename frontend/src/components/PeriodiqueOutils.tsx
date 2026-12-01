import { useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { CalendarOff, Trash2, X } from 'lucide-react'
import { dateFr } from '../lib/format'
import { notifier } from '../lib/dialogue'
import { messageErreur, useLignesBudgetaires } from '../lib/acquisitions'

const inputCls = 'border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'

/** Périodes sans parution et imputation budgétaire de l'abonnement. */
export function ReglagesAbonnement({ abo, onChange }: { abo: any; onChange: () => void }) {
  const uid = useId()
  const qc = useQueryClient()
  const [f, setF] = useState({ date_debut: '', date_fin: '', motif: '' })
  const [montant, setMontant] = useState(abo.montant_annuel ?? '')
  const [enveloppe, setEnveloppe] = useState(abo.enveloppe_id ?? '')
  const { data: periodes = [] } = useQuery<any[]>({ queryKey: ['non-parutions', abo.id], queryFn: () => axios.get(`/api/periodiques/${abo.id}/non-parutions`).then(r => r.data) })
  const enveloppes = useLignesBudgetaires()
  const erreur = (e: unknown) => notifier(messageErreur(e), 'erreur')
  const maj = () => { qc.invalidateQueries({ queryKey: ['non-parutions', abo.id] }); onChange() }
  const ajouter = useMutation({
    mutationFn: () => axios.post(`/api/periodiques/${abo.id}/non-parutions`, { ...f, motif: f.motif || null }),
    onSuccess: r => { notifier(`Période enregistrée, ${r.data.numeros_retires} numéro(s) sorti(s) du calendrier.`, 'succes'); setF({ date_debut: '', date_fin: '', motif: '' }); maj() },
    onError: erreur,
  })
  const retirer = useMutation({ mutationFn: (id: number) => axios.delete(`/api/periodiques/${abo.id}/non-parutions/${id}`), onSuccess: maj, onError: erreur })
  const budget = useMutation({
    mutationFn: () => axios.put(`/api/periodiques/${abo.id}`, {
      notice_id: abo.notice_id, site_id: abo.site_id, frequence_id: abo.frequence_id, pattern_id: abo.pattern_id, fournisseur: abo.fournisseur,
      date_debut: abo.date_debut, date_fin: abo.date_fin, grace_jours: abo.grace_jours, cote: abo.cote, localisation: abo.localisation,
      nb_exemplaires: abo.nb_exemplaires, note_publique: abo.note_publique, note_interne: abo.note_interne, actif: !!abo.actif,
      conservation_duree: abo.conservation_duree, conservation_unite: abo.conservation_unite,
      enveloppe_id: enveloppe ? Number(enveloppe) : null, montant_annuel: montant === '' ? null : Number(String(montant).replace(',', '.')),
    }),
    onSuccess: () => { notifier('Budget de l\'abonnement enregistré.', 'succes'); onChange() }, onError: erreur,
  })
  return (
    <div className="grid md:grid-cols-2 gap-4">
      <section className="bg-white rounded-xl shadow-card p-4">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2 mb-3"><CalendarOff size={15} /> Périodes de non-parution</h2>
        <ul className="text-sm space-y-1 mb-3">
          {periodes.map(p => (
            <li key={p.id} className="flex items-center gap-2"><span className="flex-1">Du {dateFr(p.date_debut)} au {dateFr(p.date_fin)}{p.motif ? ` · ${p.motif}` : ''}</span>
              <button aria-label="Retirer cette période" onClick={() => retirer.mutate(p.id)} className="p-1 text-gray-400 hover:text-red-500"><Trash2 size={13} /></button></li>
          ))}
          {periodes.length === 0 && <li className="text-gray-400 text-xs">Aucune période déclarée.</li>}
        </ul>
        <div className="flex flex-wrap gap-2 items-end">
          <div><label htmlFor={`${uid}-d`} className="text-xs text-gray-500 block mb-1">Du</label><input id={`${uid}-d`} type="date" value={f.date_debut} onChange={e => setF({ ...f, date_debut: e.target.value })} className={inputCls} /></div>
          <div><label htmlFor={`${uid}-f`} className="text-xs text-gray-500 block mb-1">Au</label><input id={`${uid}-f`} type="date" value={f.date_fin} onChange={e => setF({ ...f, date_fin: e.target.value })} className={inputCls} /></div>
          <div className="flex-1 min-w-32"><label htmlFor={`${uid}-m`} className="text-xs text-gray-500 block mb-1">Motif</label><input id={`${uid}-m`} value={f.motif} onChange={e => setF({ ...f, motif: e.target.value })} className={`${inputCls} w-full`} /></div>
          <button disabled={!f.date_debut || !f.date_fin} onClick={() => ajouter.mutate()} className="px-3 py-2 border border-gray-200 rounded-lg text-sm disabled:opacity-40">Ajouter</button>
        </div>
      </section>
      <section className="bg-white rounded-xl shadow-card p-4">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Budget de l'abonnement</h2>
        <div className="flex flex-wrap gap-2 items-end">
          <div><label htmlFor={`${uid}-a`} className="text-xs text-gray-500 block mb-1">Montant annuel</label><input id={`${uid}-a`} inputMode="decimal" value={montant} onChange={e => setMontant(e.target.value)} className={`${inputCls} w-32`} /></div>
          <div className="flex-1 min-w-40"><label htmlFor={`${uid}-e`} className="text-xs text-gray-500 block mb-1">Ligne budgétaire</label>
            <select id={`${uid}-e`} value={enveloppe} onChange={e => setEnveloppe(e.target.value)} className={`${inputCls} w-full`}><option value="">Aucune</option>{enveloppes.map(v => <option key={v.id} value={v.id}>{v.nom}</option>)}</select></div>
          <button onClick={() => budget.mutate()} className="px-3 py-2 border border-gray-200 rounded-lg text-sm">Enregistrer</button>
        </div>
      </section>
    </div>
  )
}

/** Dépouillement d'un numéro : ses articles deviennent des notices analytiques ; sa couverture s'y affiche. */
export function DepouillementNumero({ aboId, numero, onClose }: { aboId: number; numero: any; onClose: () => void }) {
  const uid = useId()
  const qc = useQueryClient()
  const [f, setF] = useState({ titre: '', auteur: '', pages: '', resume: '', sujets: '' })
  const [version, setVersion] = useState(Date.now())
  const url = `/api/periodiques/${aboId}/numeros/${numero.id}/articles`
  const { data: articles = [] } = useQuery<any[]>({ queryKey: ['articles', numero.id], queryFn: () => axios.get(url).then(r => r.data) })
  const maj = () => qc.invalidateQueries({ queryKey: ['articles', numero.id] })
  const erreur = (e: unknown) => notifier(messageErreur(e), 'erreur')
  const ajouter = useMutation({
    mutationFn: () => axios.post(url, { ...f, sujets: f.sujets.split(',').map(x => x.trim()).filter(Boolean) }),
    onSuccess: () => { setF({ titre: '', auteur: '', pages: '', resume: '', sujets: '' }); maj() }, onError: erreur,
  })
  const retirer = useMutation({ mutationFn: (id: number) => axios.delete(`${url}/${id}`), onSuccess: maj, onError: erreur })
  async function deposer(fichier: File) {
    const fd = new FormData()
    fd.append('fichier', fichier)
    try {
      await axios.post(`/api/periodiques/${aboId}/numeros/${numero.id}/couverture`, fd)
      setVersion(Date.now())
      qc.invalidateQueries({ queryKey: ['periodique'] })
    } catch (e) { erreur(e) }
  }
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={`Numéro ${numero.label}`} onKeyDown={e => { if (e.key === 'Escape') onClose() }} onClick={e => e.stopPropagation()}
        className="bg-white rounded-2xl shadow-2xl p-6 max-w-3xl w-full max-h-[90vh] overflow-auto space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-gray-900">{numero.label} : couverture et dépouillement</h2>
          <button onClick={onClose} aria-label="Fermer" className="p-1 text-gray-400"><X size={16} /></button>
        </div>
        <div className="flex gap-4 items-start">
          <img src={`/api/periodiques/${aboId}/numeros/${numero.id}/couverture?v=${version}`} alt={`Couverture de ${numero.label}`}
            onError={e => { (e.target as HTMLImageElement).style.visibility = 'hidden' }} className="w-24 h-32 object-cover rounded border border-gray-100 bg-gray-50" />
          <div><label htmlFor={`${uid}-c`} className="text-xs text-gray-500 block mb-1">Déposer la couverture (PNG ou JPEG)</label>
            <input id={`${uid}-c`} type="file" accept="image/png,image/jpeg" className="text-sm" onChange={e => { const x = e.target.files?.[0]; if (x) deposer(x) }} /></div>
        </div>
        <ul className="divide-y divide-gray-50 text-sm">
          {articles.map(a => (
            <li key={a.id} className="flex items-center gap-2 py-2">
              <Link to={`/notices/${a.notice_id}`} className="flex-1 text-primary hover:underline">{a.titre}</Link>
              <span className="text-xs text-gray-500">{a.auteur}{a.pages ? ` · p. ${a.pages}` : ''}</span>
              <button aria-label={`Détacher ${a.titre}`} onClick={() => retirer.mutate(a.id)} className="p-1 text-gray-400 hover:text-red-500"><Trash2 size={13} /></button>
            </li>
          ))}
          {articles.length === 0 && <li className="py-3 text-center text-gray-400 text-xs">Aucun article dépouillé.</li>}
        </ul>
        <div className="grid grid-cols-2 gap-2 border-t border-gray-100 pt-3">
          <div className="col-span-2"><label htmlFor={`${uid}-t`} className="text-xs text-gray-500 block mb-1">Titre de l'article *</label><input id={`${uid}-t`} value={f.titre} onChange={e => setF({ ...f, titre: e.target.value })} className={`${inputCls} w-full`} /></div>
          <div><label htmlFor={`${uid}-a`} className="text-xs text-gray-500 block mb-1">Auteur</label><input id={`${uid}-a`} value={f.auteur} onChange={e => setF({ ...f, auteur: e.target.value })} className={`${inputCls} w-full`} /></div>
          <div><label htmlFor={`${uid}-p`} className="text-xs text-gray-500 block mb-1">Pages</label><input id={`${uid}-p`} value={f.pages} onChange={e => setF({ ...f, pages: e.target.value })} className={`${inputCls} w-full`} /></div>
          <div className="col-span-2"><label htmlFor={`${uid}-s`} className="text-xs text-gray-500 block mb-1">Sujets, séparés par une virgule</label><input id={`${uid}-s`} value={f.sujets} onChange={e => setF({ ...f, sujets: e.target.value })} className={`${inputCls} w-full`} /></div>
          <div className="col-span-2"><label htmlFor={`${uid}-r`} className="text-xs text-gray-500 block mb-1">Résumé</label><textarea id={`${uid}-r`} rows={2} value={f.resume} onChange={e => setF({ ...f, resume: e.target.value })} className={`${inputCls} w-full`} /></div>
          <button disabled={!f.titre.trim()} onClick={() => ajouter.mutate()} className="col-span-2 px-4 py-2 bg-primary text-white rounded-lg text-sm disabled:opacity-40">Ajouter l'article</button>
        </div>
      </div>
    </div>
  )
}
