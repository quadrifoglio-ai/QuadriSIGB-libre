import { FormEvent, useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { BookOpen, ClipboardList, Download, GraduationCap, Trash2 } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { useConfirmation } from '../components/BoiteConfirmation'
import { detail } from '../components/EnrolementTotp'
import { chapitresDocumentation, telechargerDocumentation } from './Doc'
import { dateFr } from '../lib/format'

const champ = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
const bouton = 'inline-flex items-center gap-1.5 px-3 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-50'
const boutonSec = 'inline-flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-700 hover:bg-gray-50'

/** Formation : guides par profil tirés de la documentation, parcours de lecture, évaluation des sessions. */
export default function Formation() {
  const { isAdminGeneral, isDemo } = useAuth()
  const admin = isAdminGeneral && !isDemo
  return (
    <div className="p-6 max-w-4xl">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1"><GraduationCap size={20} className="text-primary" /> Formation</h1>
      <p className="text-sm text-gray-500 mb-5">Chaque agent suit le parcours de son profil à son rythme, télécharge son guide et répond à l'évaluation de sa session.</p>
      <Guides admin={admin} />
      <Sessions admin={admin} />
    </div>
  )
}

function Guides({ admin }: { admin: boolean }) {
  const qc = useQueryClient()
  const { data } = useQuery<{ guides: Record<string, string[]>; lectures: string[] }>({ queryKey: ['formation-guides'], queryFn: () => axios.get('/api/exploitation/formation/guides').then(r => r.data) })
  const [profil, setProfil] = useState('')
  const [edition, setEdition] = useState(false)
  const [choix, setChoix] = useState<string[]>([])
  const [nouveau, setNouveau] = useState('')
  const [erreur, setErreur] = useState('')
  const [prepare, setPrepare] = useState(false)
  const guides = data?.guides ?? {}
  const noms = Object.keys(guides)
  const courant = profil && guides[profil] ? profil : noms[0] ?? ''
  const chapitres = chapitresDocumentation()
  useEffect(() => { setChoix(guides[courant] ?? []); setEdition(false) }, [courant, data?.guides])
  const retenus = (guides[courant] ?? []).map(id => chapitres.find(c => c.id === id)).filter(Boolean) as { id: string; titre: string }[]
  const lus = retenus.filter(c => data?.lectures.includes(c.id)).length

  const noter = async (chapitre: string, lu: boolean) => {
    await axios.post('/api/exploitation/formation/lectures', { chapitre, lu })
    qc.invalidateQueries({ queryKey: ['formation-guides'] })
  }
  const enregistrer = async (suite: Record<string, string[]>) => {
    setErreur('')
    try { await axios.put('/api/exploitation/formation/guides', { guides: suite }); qc.invalidateQueries({ queryKey: ['formation-guides'] }); setEdition(false) }
    catch (err) { setErreur(detail(err, 'Guide refusé.')) }
  }
  return (
    <section className="bg-white rounded-2xl shadow-card p-5 mb-5">
      <h2 className="font-semibold text-gray-900 flex items-center gap-2 mb-3"><BookOpen size={16} className="text-primary" /> Guides par profil</h2>
      <div className="flex flex-wrap items-end gap-3 mb-3">
        <div className="min-w-[14rem]"><label htmlFor="g-profil" className="block text-xs text-gray-500 mb-1">Profil</label>
          <select id="g-profil" className={champ} value={courant} onChange={e => setProfil(e.target.value)}>{noms.map(n => <option key={n}>{n}</option>)}</select></div>
        <button className={boutonSec} disabled={prepare || !retenus.length} onClick={async () => { setPrepare(true); await telechargerDocumentation(retenus.map(c => c.id), `Guide ${courant}`); setPrepare(false) }}>
          <Download size={14} /> {prepare ? 'Préparation…' : 'Télécharger le guide'}
        </button>
        {admin && <button className={boutonSec} onClick={() => setEdition(v => !v)}>{edition ? 'Fermer le réglage' : 'Régler ce guide'}</button>}
      </div>
      {erreur && <p role="alert" className="text-sm text-red-600 mb-2">{erreur}</p>}
      {edition ? (
        <div>
          <p className="text-sm text-gray-500 mb-2">Chapitres retenus pour ce profil :</p>
          <div className="grid sm:grid-cols-2 gap-1 mb-3">
            {chapitres.map(c => (
              <label key={c.id} className="flex items-center gap-2 text-sm text-gray-700">
                <input type="checkbox" checked={choix.includes(c.id)} onChange={e => setChoix(l => e.target.checked ? [...l, c.id] : l.filter(x => x !== c.id))} /> {c.titre}
              </label>
            ))}
          </div>
          <button className={bouton} onClick={() => enregistrer({ ...guides, [courant]: choix })}>Enregistrer ce guide</button>
          <div className="flex flex-wrap items-end gap-2 mt-4 border-t border-gray-50 pt-3">
            <div><label htmlFor="g-nouveau" className="block text-xs text-gray-500 mb-1">Nouveau profil</label><input id="g-nouveau" className={champ} value={nouveau} onChange={e => setNouveau(e.target.value)} /></div>
            <button className={boutonSec} disabled={!nouveau.trim()} onClick={() => { enregistrer({ ...guides, [nouveau.trim()]: [] }); setProfil(nouveau.trim()); setNouveau('') }}>Ajouter le profil</button>
          </div>
        </div>
      ) : (
        <>
          <p className="text-sm text-gray-500 mb-2">Votre parcours : {lus} sur {retenus.length} chapitres lus.</p>
          <ul className="space-y-1">
            {retenus.map(c => (
              <li key={c.id} className="flex items-center gap-2 text-sm">
                <input id={`lu-${c.id}`} type="checkbox" checked={!!data?.lectures.includes(c.id)} onChange={e => noter(c.id, e.target.checked)} />
                <label htmlFor={`lu-${c.id}`} className={clsx(data?.lectures.includes(c.id) ? 'text-gray-400 line-through' : 'text-gray-700')}>{c.titre}</label>
                <a href="/doc/fonctionnel" className="text-xs text-primary hover:underline">Lire</a>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function Sessions({ admin }: { admin: boolean }) {
  const qc = useQueryClient()
  const { data: sessions = [] } = useQuery<any[]>({ queryKey: ['formation-sessions'], queryFn: () => axios.get('/api/exploitation/formation/sessions').then(r => r.data) })
  const [form, setForm] = useState({ titre: '', profil: '', date_session: '', lieu: '' })
  const [ouverte, setOuverte] = useState<number | null>(null)
  const [erreur, setErreur] = useState('')
  const [demander, boite] = useConfirmation()
  const actualiser = () => qc.invalidateQueries({ queryKey: ['formation-sessions'] })
  const creer = async (e: FormEvent) => {
    e.preventDefault(); setErreur('')
    try { await axios.post('/api/exploitation/formation/sessions', { ...form, date_session: form.date_session || null }); setForm({ titre: '', profil: '', date_session: '', lieu: '' }); actualiser() }
    catch (err) { setErreur(detail(err, 'Session refusée.')) }
  }
  return (
    <section className="bg-white rounded-2xl shadow-card p-5">
      {boite}
      <h2 className="font-semibold text-gray-900 flex items-center gap-2 mb-3"><ClipboardList size={16} className="text-primary" /> Sessions et évaluation</h2>
      {admin && (
        <form onSubmit={creer} className="grid sm:grid-cols-5 gap-2 mb-4">
          <div className="sm:col-span-2"><label htmlFor="s-titre" className="block text-xs text-gray-500 mb-1">Titre de la session</label><input id="s-titre" required className={champ} value={form.titre} onChange={e => setForm({ ...form, titre: e.target.value })} /></div>
          <div><label htmlFor="s-profil" className="block text-xs text-gray-500 mb-1">Profil</label><input id="s-profil" className={champ} value={form.profil} onChange={e => setForm({ ...form, profil: e.target.value })} /></div>
          <div><label htmlFor="s-date" className="block text-xs text-gray-500 mb-1">Date</label><input id="s-date" type="date" className={champ} value={form.date_session} onChange={e => setForm({ ...form, date_session: e.target.value })} /></div>
          <div><label htmlFor="s-lieu" className="block text-xs text-gray-500 mb-1">Lieu</label><input id="s-lieu" className={champ} value={form.lieu} onChange={e => setForm({ ...form, lieu: e.target.value })} /></div>
          <div className="sm:col-span-5"><button className={bouton}>Créer la session</button></div>
        </form>
      )}
      {erreur && <p role="alert" className="text-sm text-red-600 mb-2">{erreur}</p>}
      <ul className="divide-y divide-gray-50">
        {sessions.map(s => (
          <li key={s.id} className="py-3">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <strong className="text-gray-900">{s.titre}</strong>
              <span className="text-xs text-gray-500">{s.profil} {s.date_session && dateFr(s.date_session)} {s.lieu}</span>
              <span className="text-xs text-gray-400">{s.repondants} {s.repondants > 1 ? 'répondants' : 'répondant'}</span>
              {s.ma_reponse > 0 && <span className="text-[11px] px-2 py-0.5 rounded-full bg-green-50 text-green-700">répondu</span>}
              <button className="ml-auto text-xs text-primary hover:underline" onClick={() => setOuverte(o => o === s.id ? null : s.id)}>{ouverte === s.id ? 'Fermer' : admin ? 'Ouvrir le questionnaire et les résultats' : "Répondre à l'évaluation"}</button>
              {admin && <button aria-label={`Retirer la session ${s.titre}`} className="text-gray-400 hover:text-red-500" onClick={async () => { if (await demander('Retirer cette session, ses questions et ses réponses ?', 'Retirer')) { await axios.delete(`/api/exploitation/formation/sessions/${s.id}`); actualiser() } }}><Trash2 size={13} /></button>}
            </div>
            {ouverte === s.id && <Questionnaire session={s} admin={admin} actualiser={actualiser} />}
          </li>
        ))}
        {sessions.length === 0 && <li className="py-2 text-sm text-gray-400">Aucune session inscrite.</li>}
      </ul>
    </section>
  )
}

function Questionnaire({ session, admin, actualiser }: { session: any; admin: boolean; actualiser: () => void }) {
  const qc = useQueryClient()
  const id = session.id
  const { data } = useQuery<any>({ queryKey: ['formation-q', id], queryFn: () => axios.get(`/api/exploitation/formation/sessions/${id}/questionnaire`).then(r => r.data) })
  const { data: resultats } = useQuery<any>({ queryKey: ['formation-r', id], enabled: admin, queryFn: () => axios.get(`/api/exploitation/formation/sessions/${id}/resultats`).then(r => r.data) })
  const [reponses, setReponses] = useState<Record<string, string>>({})
  const [message, setMessage] = useState('')
  const [erreur, setErreur] = useState('')
  const [q, setQ] = useState({ libelle: '', genre: 'note', choix: '', bonne_reponse: '' })
  useEffect(() => { if (data) setReponses(data.mes_reponses) }, [data])
  const actualiserTout = () => { ['formation-q', 'formation-r'].forEach(k => qc.invalidateQueries({ queryKey: [k, id] })); actualiser() }

  const envoyer = async (e: FormEvent) => {
    e.preventDefault(); setErreur(''); setMessage('')
    try { await axios.post(`/api/exploitation/formation/sessions/${id}/reponses`, { reponses }); setMessage('Merci : vos réponses sont enregistrées.'); actualiserTout() }
    catch (err) { setErreur(detail(err, 'Réponses refusées.')) }
  }
  const ajouter = async (e: FormEvent) => {
    e.preventDefault(); setErreur('')
    try {
      await axios.post(`/api/exploitation/formation/sessions/${id}/questions`, { libelle: q.libelle, genre: q.genre, choix: q.choix.split(',').map(c => c.trim()).filter(Boolean), bonne_reponse: q.bonne_reponse.trim() })
      setQ({ libelle: '', genre: 'note', choix: '', bonne_reponse: '' }); actualiserTout()
    } catch (err) { setErreur(detail(err, 'Question refusée.')) }
  }
  return (
    <div className="mt-3 bg-gray-50 rounded-xl p-4">
      {data?.questions?.length ? (
        <form onSubmit={envoyer} className="space-y-3">
          {data.questions.map((x: any) => (
            <fieldset key={x.id}>
              <legend className="text-sm text-gray-800 mb-1">{x.libelle}</legend>
              {x.genre === 'note' && <div className="flex gap-3">{['1', '2', '3', '4', '5'].map(n => (
                <label key={n} className="text-sm text-gray-600 flex items-center gap-1"><input type="radio" name={`q${x.id}`} checked={reponses[x.id] === n} onChange={() => setReponses(r => ({ ...r, [x.id]: n }))} /> {n}</label>))}</div>}
              {x.genre === 'choix' && <div className="flex flex-wrap gap-3">{x.choix.map((c: string) => (
                <label key={c} className="text-sm text-gray-600 flex items-center gap-1"><input type="radio" name={`q${x.id}`} checked={reponses[x.id] === c} onChange={() => setReponses(r => ({ ...r, [x.id]: c }))} /> {c}</label>))}</div>}
              {x.genre === 'texte' && <textarea aria-label={x.libelle} rows={2} className={champ} value={reponses[x.id] ?? ''} onChange={e => setReponses(r => ({ ...r, [x.id]: e.target.value }))} />}
            </fieldset>
          ))}
          {session.ouverte ? <button className={bouton}>Enregistrer mes réponses</button> : <p className="text-sm text-gray-500">L'évaluation de cette session est close.</p>}
          {message && <p role="status" className="text-sm text-green-700">{message}</p>}
        </form>
      ) : <p className="text-sm text-gray-400">Le questionnaire de cette session reste à composer.</p>}
      {erreur && <p role="alert" className="text-sm text-red-600 mt-2">{erreur}</p>}
      {admin && (
        <div className="mt-4 border-t border-gray-200 pt-3">
          <p className="text-sm font-medium text-gray-800 mb-2">Ajouter une question</p>
          <form onSubmit={ajouter} className="grid sm:grid-cols-4 gap-2">
            <div className="sm:col-span-2"><label htmlFor={`ql-${id}`} className="block text-xs text-gray-500 mb-1">Libellé</label><input id={`ql-${id}`} required className={champ} value={q.libelle} onChange={e => setQ({ ...q, libelle: e.target.value })} /></div>
            <div><label htmlFor={`qg-${id}`} className="block text-xs text-gray-500 mb-1">Genre</label>
              <select id={`qg-${id}`} className={champ} value={q.genre} onChange={e => setQ({ ...q, genre: e.target.value })}><option value="note">satisfaction, de 1 à 5</option><option value="choix">acquis, à choix</option><option value="texte">texte libre</option></select></div>
            <div className="flex items-end"><button className={boutonSec}>Ajouter</button></div>
            {q.genre === 'choix' && <>
              <div className="sm:col-span-2"><label htmlFor={`qc-${id}`} className="block text-xs text-gray-500 mb-1">Choix, séparés par des virgules</label><input id={`qc-${id}`} className={champ} value={q.choix} onChange={e => setQ({ ...q, choix: e.target.value })} /></div>
              <div className="sm:col-span-2"><label htmlFor={`qb-${id}`} className="block text-xs text-gray-500 mb-1">Bonne réponse</label><input id={`qb-${id}`} className={champ} value={q.bonne_reponse} onChange={e => setQ({ ...q, bonne_reponse: e.target.value })} /></div>
            </>}
          </form>
          {resultats && (
            <div className="mt-4">
              <p className="text-sm font-medium text-gray-800 mb-1">Répondants : {resultats.repondants}</p>
              <ul className="text-sm text-gray-600 space-y-1">
                {resultats.questions.map((x: any) => (
                  <li key={x.id}>{x.libelle} : {x.genre === 'note' ? (x.moyenne != null ? `note moyenne ${String(x.moyenne).replace('.', ',')} sur 5` : 'aucune réponse')
                    : x.genre === 'choix' ? (x.taux_reussite != null ? `${String(x.taux_reussite).replace('.', ',')} % de bonnes réponses` : Object.entries(x.repartition ?? {}).map(([c, n]) => `${c} : ${n}`).join(', '))
                    : `${x.textes?.length ?? 0} commentaires`}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
