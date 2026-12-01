import { useId, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ArrowLeft, CalendarPlus, Check, Clock, MapPin, Users } from 'lucide-react'
import PartageContenu from '../components/public/PartageContenu'
import { usePatronAuth } from '../contexts/PublicAuthContext'
import { usePageMeta } from '../lib/usePageMeta'
import { notifier } from '../lib/dialogue'

const SORTIES: Record<string, string> = {
  inscrit: 'Votre demande est enregistrée. La bibliothèque vous attend.',
  liste_attente: "L'événement est complet : votre demande figure sur la liste d'attente.",
}

function Inscription({ evenement }: { evenement: any }) {
  const uid = useId()
  const { patron, token } = usePatronAuth()
  const [mode, setMode] = useState<'carte' | 'courriel'>('carte')
  const [v, setV] = useState({ numero_carte: '', code: '', nom: '', prenom: '', email: '', telephone: '', tranche_age: '', nb_places: 1 })
  const [resultat, setResultat] = useState<string | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupe, setOccupe] = useState(false)
  const obligatoires: string[] = evenement.champs_obligatoires ?? []
  const libelle = (code: string, defaut: string) => evenement.champs?.find((c: any) => c.code === code)?.libelle ?? defaut
  const requis = (code: string) => !patron && obligatoires.includes(code)

  async function envoyer(e: React.FormEvent) {
    e.preventDefault()
    setOccupe(true); setErreur(null)
    try {
      const corps = patron ? { ...v, numero_carte: '', code: '' }
        : mode === 'carte' ? { ...v, email: v.email } : { ...v, numero_carte: '', code: '' }
      const r = await axios.post(`/api/public/agenda/${evenement.id}/inscription`, corps,
        token ? { headers: { Authorization: `Bearer ${token}` } } : undefined)
      setResultat(r.data.statut)
    } catch (err: any) {
      setErreur(err?.response?.data?.detail || "L'inscription a échoué.")
    } finally { setOccupe(false) }
  }

  if (resultat) {
    return <p role="status" className="flex items-start gap-2 text-sm text-green-800 bg-green-50 rounded-xl px-4 py-3"><Check size={15} className="mt-0.5 shrink-0" aria-hidden /> {SORTIES[resultat] ?? 'Votre demande est enregistrée.'}</p>
  }
  const champ = 'w-full border border-gray-300 rounded-lg px-3 py-2 text-sm'
  const etiquette = 'block text-xs font-medium text-gray-700 mb-1'
  const saisie = (cle: 'nom' | 'prenom' | 'telephone', texte: string, type = 'text', auto = '') => (
    <div>
      <label htmlFor={`${uid}-${cle}`} className={etiquette}>{libelle(cle, texte)}{requis(cle) && ' (obligatoire)'}</label>
      <input id={`${uid}-${cle}`} type={type} autoComplete={auto} required={requis(cle)} value={v[cle]}
        onChange={e => setV(x => ({ ...x, [cle]: e.target.value }))} className={champ} />
    </div>
  )
  return (
    <form onSubmit={envoyer} className="space-y-3">
      {patron ? (
        <p className="text-sm text-gray-700">Vous êtes connecté : votre inscription se rattache à votre compte.</p>
      ) : (
        <>
          <fieldset className="flex flex-wrap gap-4 text-sm text-gray-800">
            <legend className="text-xs font-medium text-gray-700 mb-1">Je m'inscris avec</legend>
            <label className="flex items-center gap-1.5"><input type="radio" name={`${uid}-mode`} checked={mode === 'carte'} onChange={() => setMode('carte')} /> mon numéro de carte</label>
            <label className="flex items-center gap-1.5"><input type="radio" name={`${uid}-mode`} checked={mode === 'courriel'} onChange={() => setMode('courriel')} /> mon adresse de courriel</label>
          </fieldset>
          {mode === 'carte' ? (
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor={`${uid}-carte`} className={etiquette}>Numéro de carte (obligatoire)</label>
                <input id={`${uid}-carte`} required value={v.numero_carte} onChange={e => setV(x => ({ ...x, numero_carte: e.target.value }))} className={champ} />
              </div>
              <div>
                <label htmlFor={`${uid}-code`} className={etiquette}>Code de la carte</label>
                <input id={`${uid}-code`} type="password" autoComplete="current-password" value={v.code} onChange={e => setV(x => ({ ...x, code: e.target.value }))} className={champ} />
                <p className="text-xs text-gray-600 mt-1">Sans code, la bibliothèque vérifiera votre numéro.</p>
              </div>
            </div>
          ) : null}
          <div>
            <label htmlFor={`${uid}-email`} className={etiquette}>{libelle('email', 'Courriel')}{mode === 'courriel' && ' (obligatoire)'}</label>
            <input id={`${uid}-email`} type="email" autoComplete="email" required={mode === 'courriel'} value={v.email} onChange={e => setV(x => ({ ...x, email: e.target.value }))} className={champ} />
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            {saisie('prenom', 'Prénom', 'text', 'given-name')}
            {saisie('nom', 'Nom', 'text', 'family-name')}
          </div>
          {saisie('telephone', 'Téléphone', 'tel', 'tel')}
        </>
      )}
      <div className="grid sm:grid-cols-2 gap-3">
        {evenement.tranches_age?.length > 0 && (
          <div>
            <label htmlFor={`${uid}-age`} className={etiquette}>{libelle('tranche_age', "Tranche d'âge")}{requis('tranche_age') && ' (obligatoire)'}</label>
            <select id={`${uid}-age`} required={requis('tranche_age')} value={v.tranche_age} onChange={e => setV(x => ({ ...x, tranche_age: e.target.value }))} className={champ}>
              <option value="">Choisir</option>
              {evenement.tranches_age.map((t: any) => <option key={t.code} value={t.code}>{t.libelle}</option>)}
            </select>
          </div>
        )}
        <div>
          <label htmlFor={`${uid}-places`} className={etiquette}>Nombre de places</label>
          <input id={`${uid}-places`} type="number" min={1} max={20} value={v.nb_places} onChange={e => setV(x => ({ ...x, nb_places: Number(e.target.value) || 1 }))} className={champ} />
        </div>
      </div>
      {erreur && <p role="alert" className="text-sm text-red-700">{erreur}</p>}
      <button disabled={occupe} className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90 disabled:opacity-50">
        {occupe ? 'Envoi…' : "M'inscrire"}
      </button>
    </form>
  )
}

function Commentaires({ evenement }: { evenement: any }) {
  const uid = useId()
  const { token } = usePatronAuth()
  const qc = useQueryClient()
  const [texte, setTexte] = useState('')
  const [envoye, setEnvoye] = useState(false)
  async function envoyer(e: React.FormEvent) {
    e.preventDefault()
    try {
      await axios.post(`/api/public/agenda/${evenement.id}/commentaires`, { texte }, { headers: { Authorization: `Bearer ${token}` } })
      setTexte(''); setEnvoye(true)
      qc.invalidateQueries({ queryKey: ['public-evenement', String(evenement.id)] })
    } catch (err: any) { notifier(err?.response?.data?.detail || "Le commentaire n'a pas pu partir.", 'erreur') }
  }
  if (!evenement.commentaires_ouverts && !evenement.commentaires?.length) return null
  return (
    <section aria-labelledby={`${uid}-titre`} className="bg-white rounded-2xl border border-gray-100 p-5">
      <h2 id={`${uid}-titre`} className="text-base font-semibold text-gray-900 mb-3">Commentaires</h2>
      {evenement.commentaires?.length === 0 && <p className="text-sm text-gray-600 mb-3">Aucun commentaire pour le moment.</p>}
      <ul className="space-y-3 mb-4">
        {evenement.commentaires?.map((c: any) => (
          <li key={c.id} className="text-sm text-gray-800">
            <p className="text-xs font-semibold text-gray-700">{c.auteur} · {new Date(c.created_at).toLocaleDateString('fr-FR')}</p>
            <p className="whitespace-pre-line">{c.texte}</p>
          </li>
        ))}
      </ul>
      {evenement.commentaires_ouverts && (token ? (
        envoye ? <p role="status" className="text-sm text-green-800">Merci : votre commentaire paraîtra après relecture par la bibliothèque.</p> : (
          <form onSubmit={envoyer} className="space-y-2">
            <label htmlFor={`${uid}-texte`} className="block text-xs font-medium text-gray-700">Votre commentaire</label>
            <textarea id={`${uid}-texte`} required maxLength={2000} rows={3} value={texte} onChange={e => setTexte(e.target.value)} className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
            <button className="px-3 py-1.5 rounded-lg bg-primary text-white text-sm font-medium hover:bg-primary/90">Envoyer</button>
          </form>
        )
      ) : <p className="text-sm text-gray-700"><Link to="/mon-compte/login" className="text-primary underline">Connectez-vous</Link> pour laisser un commentaire.</p>)}
    </section>
  )
}

/** Fiche publique d'un événement : visuel, inscription, partage, ajout à l'agenda personnel, commentaires. */
export default function PublicEvenement() {
  const { id } = useParams<{ id: string }>()
  const { data: e, isLoading, isError } = useQuery<any>({
    queryKey: ['public-evenement', id],
    queryFn: () => axios.get(`/api/public/agenda/${id}`).then(r => r.data),
    retry: false,
    networkMode: 'always',
  })
  usePageMeta({ title: e?.titre, description: e?.description?.slice(0, 160), ogImage: e?.image, ogType: 'article' })
  if (isLoading) return <div className="max-w-3xl mx-auto px-4 py-10 text-sm text-gray-600">Chargement…</div>
  if (isError || !e) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-16 text-center">
        <p className="text-sm text-gray-700">Cet événement n'est pas disponible.</p>
        <Link to="/agenda" className="text-sm text-primary underline mt-2 inline-block">Retour à l'agenda</Link>
      </div>
    )
  }
  const annule = e.statut === 'annule'
  return (
    <div className="max-w-3xl mx-auto px-4 py-10 space-y-6">
      <Link to="/agenda" className="inline-flex items-center gap-1 text-sm text-gray-700 hover:text-primary"><ArrowLeft size={14} aria-hidden /> Agenda</Link>
      <div>
        <h1 className="text-3xl font-bold text-gray-900">{e.titre}</h1>
        {annule && <p className="mt-2 text-sm font-semibold text-red-700">Cet événement est annulé.</p>}
      </div>
      {e.image && <img src={e.image} alt="" className="w-full max-h-96 object-cover rounded-2xl" />}
      <ul className="text-sm text-gray-800 space-y-1.5">
        <li className="flex items-center gap-2"><Clock size={14} className="text-primary" aria-hidden /> {e.date_affichage}{e.duree_minutes ? ` (${e.duree_minutes} min)` : ''}</li>
        {(e.lieu || e.site_nom) && <li className="flex items-center gap-2"><MapPin size={14} className="text-primary" aria-hidden /> {[e.lieu, e.site_nom].filter(Boolean).join(', ')}</li>}
        {e.intervenant && <li className="flex items-center gap-2"><Users size={14} className="text-primary" aria-hidden /> {e.intervenant}</li>}
        <li>{e.gratuit ? 'Entrée gratuite' : e.tarif != null ? `Tarif : ${String(e.tarif).replace('.', ',')} €` : ''}</li>
        {e.places_restantes != null && <li>{e.places_restantes > 0 ? `${e.places_restantes} place${e.places_restantes > 1 ? 's' : ''} restante${e.places_restantes > 1 ? 's' : ''}` : 'Complet : liste d\'attente ouverte'}</li>}
      </ul>
      {e.description && <p className="text-gray-800 whitespace-pre-line">{e.description}</p>}
      <div className="flex flex-wrap items-center gap-4">
        <a href={`/api/public/agenda/${e.id}/calendrier.ics`} className="inline-flex items-center gap-1.5 text-xs font-medium text-white bg-primary px-3 py-1.5 rounded-lg hover:bg-primary/90">
          <CalendarPlus size={13} aria-hidden /> Ajouter à mon agenda
        </a>
        <PartageContenu titre={e.titre} libelle="Partager cet événement" />
      </div>
      {e.inscription?.motif !== 'Sans inscription' && (
        <section aria-labelledby="titre-inscription" className="bg-white rounded-2xl border border-gray-100 p-5">
          <h2 id="titre-inscription" className="text-base font-semibold text-gray-900 mb-3">Inscription</h2>
          {e.inscription?.ouverte ? <Inscription evenement={e} /> : <p className="text-sm text-gray-700">{e.inscription?.motif}</p>}
        </section>
      )}
      <Commentaires evenement={e} />
    </div>
  )
}
