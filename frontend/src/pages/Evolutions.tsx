import { FormEvent, useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Lightbulb, ThumbsUp, Trash2 } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { useConfirmation } from '../components/BoiteConfirmation'
import { detail } from '../components/EnrolementTotp'
import { dateFr } from '../lib/format'

const STATUTS: Record<string, { libelle: string; couleur: string }> = {
  planifiee: { libelle: 'Planifiée', couleur: 'bg-blue-50 text-blue-700' },
  etudiee: { libelle: "À l'étude", couleur: 'bg-amber-50 text-amber-700' },
  proposee: { libelle: 'Proposée', couleur: 'bg-gray-100 text-gray-600' },
  livree: { libelle: 'Livrée', couleur: 'bg-green-50 text-green-700' },
  ecartee: { libelle: 'Écartée', couleur: 'bg-gray-100 text-gray-400' },
}
const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'

/** Le réseau propose et vote ; l'éditeur répond, planifie et publie ainsi sa feuille de route. */
export default function Evolutions() {
  const qc = useQueryClient()
  const { isAdminGeneral, isDemo } = useAuth()
  const { data: liste = [] } = useQuery<any[]>({ queryKey: ['evolutions'], queryFn: () => axios.get('/api/exploitation/evolutions').then(r => r.data) })
  const { data: notes } = useQuery<any>({ queryKey: ['notes-version'], queryFn: () => axios.get('/api/exploitation/versions').then(r => r.data) })
  const [form, setForm] = useState({ titre: '', description: '' })
  const [erreur, setErreur] = useState('')
  const [demander, boite] = useConfirmation()
  const actualiser = () => qc.invalidateQueries({ queryKey: ['evolutions'] })

  const proposer = async (e: FormEvent) => {
    e.preventDefault(); setErreur('')
    try { await axios.post('/api/exploitation/evolutions', form); setForm({ titre: '', description: '' }); actualiser() }
    catch (err) { setErreur(detail(err, 'Proposition refusée.')) }
  }
  const voter = async (id: number) => { await axios.post(`/api/exploitation/evolutions/${id}/vote`); actualiser() }
  const retirer = async (id: number) => {
    if (await demander('Retirer cette proposition et ses votes ?', 'Retirer')) { await axios.delete(`/api/exploitation/evolutions/${id}`); actualiser() }
  }

  return (
    <div className="p-6 max-w-4xl">
      {boite}
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1"><Lightbulb size={20} className="text-primary" /> Évolutions du produit</h1>
      <p className="text-sm text-gray-500 mb-5">Chaque agent du réseau peut proposer une évolution et voter pour celles des autres. L'éditeur répond à chaque proposition, et les évolutions planifiées forment la feuille de route. Le comité de suivi s'appuie sur cette liste.</p>

      <form onSubmit={proposer} className="bg-white rounded-2xl shadow-card p-5 mb-5 space-y-3">
        <div><label htmlFor="e-titre" className="block text-xs text-gray-500 mb-1">Votre proposition</label><input id="e-titre" required maxLength={200} className={champ} value={form.titre} onChange={e => setForm({ ...form, titre: e.target.value })} /></div>
        <div><label htmlFor="e-desc" className="block text-xs text-gray-500 mb-1">Le besoin, en quelques lignes</label><textarea id="e-desc" rows={2} className={champ} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} /></div>
        {erreur && <p role="alert" className="text-sm text-red-600">{erreur}</p>}
        <button className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90">Proposer</button>
      </form>

      <ul className="space-y-3 mb-8">
        {liste.map(e => <Fiche key={e.id} e={e} admin={isAdminGeneral && !isDemo} voter={voter} retirer={retirer} actualiser={actualiser} />)}
        {liste.length === 0 && <li className="text-sm text-gray-400">Aucune proposition pour l'instant.</li>}
      </ul>

      <h2 className="font-semibold text-gray-900 mb-1">Notes de version</h2>
      <p className="text-sm text-gray-500 mb-3">Version en service : {notes?.version_en_service ?? '…'}.</p>
      <ul className="space-y-3">
        {(notes?.versions ?? []).map((v: any) => (
          <li key={v.id} className="bg-white rounded-xl shadow-card p-4 text-sm">
            <p className="font-medium text-gray-900">{v.numero} <span className="text-xs text-gray-400 font-normal">{v.nature}{v.production_le && `, en production le ${dateFr(v.production_le)}`}</span></p>
            {v.notes && <p className="text-gray-600 whitespace-pre-line mt-1">{v.notes}</p>}
          </li>
        ))}
        {!notes?.versions?.length && <li className="text-sm text-gray-400">Aucune note de version publiée.</li>}
      </ul>
    </div>
  )
}

function Fiche({ e, admin, voter, retirer, actualiser }: { e: any; admin: boolean; voter: (id: number) => void; retirer: (id: number) => void; actualiser: () => void }) {
  const s = STATUTS[e.statut] ?? STATUTS.proposee
  const [suite, setSuite] = useState({ statut: e.statut, horizon: e.horizon ?? '', reponse: e.reponse ?? '' })
  useEffect(() => { setSuite({ statut: e.statut, horizon: e.horizon ?? '', reponse: e.reponse ?? '' }) }, [e.statut, e.horizon, e.reponse])
  return (
    <li className="bg-white rounded-xl shadow-card p-4">
      <div className="flex items-start gap-3">
        <button onClick={() => voter(e.id)} aria-pressed={!!e.mon_vote} aria-label={`Voter pour ${e.titre}`}
          className={clsx('flex flex-col items-center px-2 py-1 rounded-lg border text-xs shrink-0', e.mon_vote ? 'border-primary text-primary bg-primary/5' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
          <ThumbsUp size={14} /> {e.votes}
        </button>
        <div className="flex-1 min-w-0">
          <p className="font-medium text-gray-900 text-sm">{e.titre} <span className={clsx('ml-1 text-[11px] px-2 py-0.5 rounded-full font-normal', s.couleur)}>{s.libelle}{e.horizon && `, ${e.horizon}`}</span></p>
          {e.description && <p className="text-sm text-gray-600 mt-1 whitespace-pre-line">{e.description}</p>}
          {e.reponse && <p className="text-sm text-gray-800 mt-2 border-l-2 border-primary/40 pl-2">{e.reponse}</p>}
          <p className="text-xs text-gray-400 mt-1">{e.auteur}, {dateFr(e.created_at)}</p>
          {admin && (
            <div className="grid sm:grid-cols-4 gap-2 mt-3 border-t border-gray-50 pt-3">
              <div><label htmlFor={`st-${e.id}`} className="block text-xs text-gray-500 mb-1">Statut</label>
                <select id={`st-${e.id}`} className={champ} value={suite.statut} onChange={ev => setSuite({ ...suite, statut: ev.target.value })}>{Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v.libelle}</option>)}</select></div>
              <div><label htmlFor={`ho-${e.id}`} className="block text-xs text-gray-500 mb-1">Horizon</label><input id={`ho-${e.id}`} className={champ} value={suite.horizon} onChange={ev => setSuite({ ...suite, horizon: ev.target.value })} placeholder="2028" /></div>
              <div className="sm:col-span-2"><label htmlFor={`re-${e.id}`} className="block text-xs text-gray-500 mb-1">Réponse de l'éditeur</label><input id={`re-${e.id}`} className={champ} value={suite.reponse} onChange={ev => setSuite({ ...suite, reponse: ev.target.value })} /></div>
              <div className="sm:col-span-4 flex gap-2">
                <button onClick={async () => { await axios.put(`/api/exploitation/evolutions/${e.id}`, suite); actualiser() }} className="px-3 py-1.5 bg-primary text-white rounded-lg text-xs font-medium">Enregistrer</button>
                <button aria-label={`Retirer ${e.titre}`} onClick={() => retirer(e.id)} className="p-1.5 text-gray-400 hover:text-red-500"><Trash2 size={14} /></button>
              </div>
            </div>
          )}
        </div>
      </div>
    </li>
  )
}
