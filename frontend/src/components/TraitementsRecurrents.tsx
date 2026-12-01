import { useId, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Repeat, Trash2 } from 'lucide-react'
import { dateFr } from '../lib/format'
import { demander, notifier } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'

const inputCls = 'border border-gray-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:border-primary'
const FREQUENCES: Record<string, string> = { quotidienne: 'Chaque jour', hebdomadaire: 'Chaque semaine', mensuelle: 'Chaque mois', annuelle: 'Chaque année' }
const ACTIONS = [
  ['set_statut', 'Changer le statut', 'valeur'], ['set_section', 'Changer la section', 'valeur'],
  ['set_localisation', 'Changer la localisation', 'valeur'], ['set_type_doc', 'Changer le type', 'valeur'],
]

/** Correction répétée sur le contenu du panier, à l'échéance choisie. */
export default function TraitementsRecurrents({ panierId }: { panierId: number }) {
  const uid = useId()
  const qc = useQueryClient()
  const [f, setF] = useState({ libelle: '', action: 'set_statut', valeur: '', frequence: 'mensuelle', prochaine_execution: '' })
  const { data = [] } = useQuery<any[]>({ queryKey: ['traitements-recurrents'], queryFn: () => axios.get('/api/traitements-recurrents').then(r => r.data) })
  const liste = data.filter(t => t.panier_id === panierId)
  const maj = () => qc.invalidateQueries({ queryKey: ['traitements-recurrents'] })
  const creer = useMutation({
    mutationFn: () => axios.post('/api/traitements-recurrents', {
      panier_id: panierId, libelle: f.libelle, action: f.action, params: { valeur: f.valeur },
      frequence: f.frequence, prochaine_execution: f.prochaine_execution,
    }),
    onSuccess: () => { notifier('Traitement récurrent enregistré.', 'succes'); setF({ ...f, libelle: '', valeur: '', prochaine_execution: '' }); maj() },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const retirer = useMutation({ mutationFn: (id: number) => axios.delete(`/api/traitements-recurrents/${id}`), onSuccess: maj, onError: e => notifier(messageErreur(e), 'erreur') })
  return (
    <section className="bg-white rounded-xl shadow-card p-4 mt-4">
      <h3 className="text-sm font-semibold text-gray-800 flex items-center gap-2 mb-2"><Repeat size={15} className="text-primary" /> Traitements récurrents</h3>
      <ul className="text-sm divide-y divide-gray-50 mb-2">
        {liste.map(t => (
          <li key={t.id} className="flex items-center gap-2 py-1.5">
            <span className="flex-1">{t.libelle} · {FREQUENCES[t.frequence]} · prochain passage le {dateFr(t.prochaine_execution)}</span>
            <button aria-label={`Supprimer ${t.libelle}`} onClick={async () => { if (await demander(`Supprimer le traitement « ${t.libelle} » ?`, 'Supprimer')) retirer.mutate(t.id) }} className="p-1 text-gray-400 hover:text-red-500"><Trash2 size={13} /></button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2 items-end">
        <div><label htmlFor={`${uid}-l`} className="text-xs text-gray-500 block mb-1">Nom</label><input id={`${uid}-l`} value={f.libelle} onChange={e => setF({ ...f, libelle: e.target.value })} className={inputCls} /></div>
        <div><label htmlFor={`${uid}-a`} className="text-xs text-gray-500 block mb-1">Correction</label><select id={`${uid}-a`} value={f.action} onChange={e => setF({ ...f, action: e.target.value })} className={inputCls}>{ACTIONS.map(a => <option key={a[0]} value={a[0]}>{a[1]}</option>)}</select></div>
        <div><label htmlFor={`${uid}-v`} className="text-xs text-gray-500 block mb-1">Valeur</label><input id={`${uid}-v`} value={f.valeur} onChange={e => setF({ ...f, valeur: e.target.value })} className={inputCls} /></div>
        <div><label htmlFor={`${uid}-f`} className="text-xs text-gray-500 block mb-1">Fréquence</label><select id={`${uid}-f`} value={f.frequence} onChange={e => setF({ ...f, frequence: e.target.value })} className={inputCls}>{Object.entries(FREQUENCES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
        <div><label htmlFor={`${uid}-d`} className="text-xs text-gray-500 block mb-1">Premier passage</label><input id={`${uid}-d`} type="datetime-local" value={f.prochaine_execution} onChange={e => setF({ ...f, prochaine_execution: e.target.value })} className={inputCls} /></div>
        <button disabled={!f.libelle.trim() || !f.valeur.trim() || !f.prochaine_execution} onClick={() => creer.mutate()} className="px-3 py-1.5 border border-primary text-primary rounded-lg text-sm disabled:opacity-40">Enregistrer</button>
      </div>
    </section>
  )
}
