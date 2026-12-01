import { useRef, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import SortHeader from '../components/SortHeader'
import { useSortServeur } from '../hooks/useSort'
import { dateFr, dateHeureFr, montantFr } from '../lib/format'
import {
  AlertTriangle, ArrowLeft, Check, ChevronDown, ChevronUp, Download, FileUp, Link2, Plus,
  RefreshCw, Search, ShoppingCart, Trash2, X,
} from 'lucide-react'

// Fiche d'un bouquet : description, titres, champs locaux, imports.
//
// La séparation visible ici reproduit celle du modèle de données. Ce qui vient du
// fournisseur s'affiche en lecture seule, parce qu'une correction serait écrasée
// au prochain rafraîchissement. Ce qui appartient à la bibliothèque est
// modifiable : le statut, les dates, la sélection des titres, les champs locaux.

const STATUTS = [
  { v: 'non_actif', l: 'Non actif' },
  { v: 'en_test', l: 'En test' },
  { v: 'actif', l: 'Actif' },
]
const ACQUISITIONS = [
  { v: 'abonnement', l: 'Abonnement' },
  { v: 'achat_perenne', l: 'Achat pérenne' },
  { v: 'licence_nationale', l: 'Licence nationale' },
  { v: 'libre_acces', l: 'Libre accès' },
]
const TYPES = [
  { v: 'serial', l: 'Revues' },
  { v: 'monograph', l: 'Livres' },
  { v: 'mixte', l: 'Mixte' },
]
const MODES_ACCES = [
  { v: 'non_precise', l: 'Non précisé' },
  { v: 'ip', l: 'Reconnaissance par adresse IP' },
  { v: 'cas', l: 'Authentification centralisée' },
  { v: 'shibboleth', l: "Fédération d'identité" },
  { v: 'proxy_inverse', l: 'Serveur mandataire inverse' },
]
const MOTIFS = [
  { v: 'lien_mort', l: 'Lien qui ne fonctionne pas' },
  { v: 'couverture_erronee', l: 'Période de couverture inexacte' },
  { v: 'titre_absent', l: 'Titre manquant dans le bouquet' },
  { v: 'titre_en_trop', l: 'Titre qui ne devrait pas y figurer' },
  { v: 'description_erronee', l: 'Description erronée' },
  { v: 'autre', l: 'Autre' },
]

const messageErreur = (e: any) => e?.response?.data?.detail ?? 'Opération impossible.'

/** Période réellement accessible, embargo appliqué.
 *
 *  Le serveur la calcule et la renvoie dans « fenetre ». L'afficher plutôt que la
 *  couverture annoncée par le fournisseur est ce qui distingue les deux lignes
 *  d'un même titre : sans cela, une revue dont une part est en libre accès et le
 *  reste sur abonnement apparaît deux fois avec la même période, et ressemble à
 *  un doublon. */
function periode(f?: { debut?: number | null; fin?: number | null }) {
  if (!f || (!f.debut && !f.fin)) return 'période non précisée'
  if (f.debut && f.fin) return `${f.debut} à ${f.fin}`
  if (f.debut) return `depuis ${f.debut}`
  return `jusqu'à ${f.fin}`
}

export default function RessourceElectronique() {
  const { id } = useParams()
  const bid = Number(id)
  const qc = useQueryClient()
  const [erreur, setErreur] = useState<string | null>(null)
  const [info, setInfo] = useState<string | null>(null)

  const { data: bouquet, isLoading } = useQuery<any>({
    queryKey: ['re-bouquet', bid],
    queryFn: () => axios.get(`/api/re/bouquets/${bid}`).then(r => r.data),
  })

  const rafraichir = useMutation({
    mutationFn: () => axios.post(`/api/re/bouquets/${bid}/rafraichir`).then(r => r.data),
    onSuccess: d => {
      setErreur(null)
      setInfo(`${d.lignes_lues} lignes lues : ${d.titres_crees} créés, ` +
              `${d.titres_mis_a_jour} mis à jour, ${d.titres_retires} retirés.`)
      qc.invalidateQueries({ queryKey: ['re-bouquet', bid] })
      qc.invalidateQueries({ queryKey: ['re-titres'] })
    },
    onError: (e: any) => { setInfo(null); setErreur(messageErreur(e)) },
  })

  if (isLoading) return <div className="p-8 text-sm text-gray-400">Chargement…</div>
  if (!bouquet) return <div className="p-8 text-sm text-gray-500">Bouquet introuvable.</div>

  return (
    <div className="p-8">
      <Link to="/ressources-electroniques"
        className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 mb-3">
        <ArrowLeft size={14} /> Ressources électroniques
      </Link>

      <div className="flex items-start justify-between gap-4 mb-1">
        <h1 className="text-2xl font-bold text-gray-900">
          {bouquet.nom_affiche || bouquet.nom}
        </h1>
        <div className="flex items-center gap-2 shrink-0">
          <BoutonSignaler portee="bouquet" cibleId={bid}
            libelle={bouquet.nom_affiche || bouquet.nom} />
          <a href={`/api/re/bouquets/${bid}/export.kbart`}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-600 border border-gray-200 rounded-lg hover:bg-gray-50"
            title="Exporter la liste des titres accessibles au format d'échange KBART">
            <Download size={14} /> Export KBART
          </a>
          <Rapprochement bid={bid} onErreur={setErreur} onInfo={setInfo} />
          {bouquet.origine === 'bacon' && (
            <button disabled={rafraichir.isPending} onClick={() => rafraichir.mutate()}
              className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-primary border border-primary/30 rounded-lg hover:bg-primary/5 disabled:opacity-40">
              <RefreshCw size={14} className={clsx(rafraichir.isPending && 'animate-spin')} />
              Rafraîchir depuis la base nationale
            </button>
          )}
        </div>
      </div>
      <p className="text-sm text-gray-500 mb-6">
        <span className="font-mono">{bouquet.identifiant}</span>
        {bouquet.fournisseur_nom && <> · {bouquet.fournisseur_nom}</>}
        {bouquet.version_source && <> · version {bouquet.version_source}</>}
        {' · '}{bouquet.nb_titres_selectionnes} titre
        {bouquet.nb_titres_selectionnes > 1 ? 's' : ''} accessible
        {bouquet.nb_titres_selectionnes > 1 ? 's' : ''} sur {bouquet.nb_titres}
        {bouquet.nb_titres_retires > 0 && <> · {bouquet.nb_titres_retires} retiré(s)</>}
      </p>

      {erreur && (
        <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
          <AlertTriangle size={15} className="text-amber-600 mt-0.5 shrink-0" />
          <span className="text-sm text-amber-800 flex-1">{erreur}</span>
          <button onClick={() => setErreur(null)} aria-label="Fermer"><X size={15} className="text-amber-600" /></button>
        </div>
      )}
      {info && (
        <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-green-200 bg-green-50 px-4 py-3">
          <Check size={15} className="text-green-600 mt-0.5 shrink-0" />
          <span className="text-sm text-green-800 flex-1">{info}</span>
          <button onClick={() => setInfo(null)} aria-label="Fermer"><X size={15} className="text-green-600" /></button>
        </div>
      )}

      <div className="grid grid-cols-3 gap-6">
        <div className="col-span-1 space-y-6">
          <Description bouquet={bouquet} onErreur={setErreur} />
          <Licences bid={bid} onErreur={setErreur} onInfo={setInfo} />
          <LigneDeCommande bid={bid} onErreur={setErreur} onInfo={setInfo} />
          <ChampsLocaux portee="bouquet" cibleId={bid} onErreur={setErreur} />
          <DepotFichier bouquet={bouquet} onErreur={setErreur} onInfo={setInfo} />
          <DerniersImports imports={bouquet.derniers_imports ?? []} />
        </div>
        <div className="col-span-2">
          <Titres bid={bid} onErreur={setErreur} />
        </div>
      </div>
    </div>
  )
}

// ── Rapprochement avec le catalogue local ─────────────────────────────────────

function Rapprochement({ bid, onErreur, onInfo }:
  { bid: number; onErreur: (m: string | null) => void; onInfo: (m: string | null) => void }) {
  const qc = useQueryClient()
  const lancer = useMutation({
    mutationFn: () => axios.post('/api/re/rapprochement', null,
      { params: { bouquet_id: bid, limite: 20000 } }).then(r => r.data),
    onSuccess: d => {
      onErreur(null)
      onInfo(
        d.rattaches === 0
          ? `Aucun rattachement trouvé sur ${d.examines} titre(s) sans notice.`
          : `${d.rattaches} titre(s) rattaché(s) : ${d.par_ppn} par identifiant du ` +
            `catalogue collectif, ${d.par_issn} par ISSN, ${d.par_isbn} par ISBN.` +
            (d.complet ? '' : ` Traitement partiel : ${d.limite} titres examinés, relancez.`))
      qc.invalidateQueries({ queryKey: ['re-titres'] })
      qc.invalidateQueries({ queryKey: ['re-bouquet', bid] })
    },
    onError: (e: any) => { onInfo(null); onErreur(messageErreur(e)) },
  })
  return (
    <button disabled={lancer.isPending} onClick={() => lancer.mutate()}
      title="Rattacher les titres aux notices du catalogue, par identifiant du catalogue collectif puis par ISSN et ISBN"
      className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-600 border border-gray-200 rounded-lg hover:bg-gray-50 disabled:opacity-40">
      <Link2 size={14} /> Rapprocher du catalogue
    </button>
  )
}

// ── Signalement en un clic ────────────────────────────────────────────────────

function BoutonSignaler({ portee, cibleId, libelle }:
  { portee: 'bouquet' | 'titre'; cibleId: number; libelle: string }) {
  // Un clic ouvre le formulaire déjà rempli de la ressource concernée : la
  // personne qui constate l'erreur n'a ni à la nommer ni à chercher où le dire.
  const [ouvert, setOuvert] = useState(false)
  const [motif, setMotif] = useState('lien_mort')
  const [message, setMessage] = useState('')
  const [envoye, setEnvoye] = useState(false)
  const envoyer = useMutation({
    mutationFn: () => axios.post('/api/re/signalements',
      { portee, cible_id: cibleId, motif, message }),
    onSuccess: () => { setEnvoye(true); setTimeout(() => { setOuvert(false); setEnvoye(false) }, 1800) },
  })
  return (
    <>
      <button onClick={() => setOuvert(true)} title={`Signaler une erreur sur ${libelle}`}
        aria-label={`Signaler une erreur sur ${libelle}`}
        className="text-gray-300 hover:text-amber-600">
        <AlertTriangle size={13} />
      </button>
      {ouvert && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4"
             role="dialog" aria-modal="true">
          <div className="bg-white rounded-2xl shadow-xl max-w-md w-full p-6">
            <h2 className="text-base font-semibold text-gray-900 mb-1">Signaler une erreur</h2>
            <p className="text-sm text-gray-500 mb-4 break-words">{libelle}</p>
            {envoye ? (
              <p className="text-sm text-green-700 flex items-center gap-1.5">
                <Check size={14} /> Signalement enregistré, merci.
              </p>
            ) : (
              <>
                <label className="block text-xs text-gray-500">Ce qui ne va pas
                  <select value={motif} onChange={e => setMotif(e.target.value)}
                    className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
                    {MOTIFS.map(m => <option key={m.v} value={m.v}>{m.l}</option>)}
                  </select>
                </label>
                <label className="block text-xs text-gray-500 mt-3">Précision, facultative
                  <textarea value={message} onChange={e => setMessage(e.target.value)} rows={3}
                    className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
                </label>
                <div className="flex justify-end gap-2 mt-4">
                  <button onClick={() => setOuvert(false)}
                    className="px-4 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50 rounded-lg">
                    Annuler
                  </button>
                  <button disabled={envoyer.isPending} onClick={() => envoyer.mutate()}
                    className="px-4 py-1.5 text-sm font-medium text-white bg-primary rounded-lg hover:opacity-90 disabled:opacity-40">
                    Envoyer
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </>
  )
}

// ── Description ───────────────────────────────────────────────────────────────

function Description({ bouquet, onErreur }: { bouquet: any; onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [f, setF] = useState<any>({
    nom_affiche: bouquet.nom_affiche ?? '',
    statut: bouquet.statut,
    acquisition: bouquet.acquisition,
    type_publication: bouquet.type_publication,
    date_debut: bouquet.date_debut?.slice(0, 10) ?? '',
    date_fin: bouquet.date_fin?.slice(0, 10) ?? '',
    priorite: bouquet.priorite ?? 0,
    cout_annuel: bouquet.cout_annuel ?? '',
    maj_automatique: Boolean(bouquet.maj_automatique),
    mode_acces: bouquet.mode_acces ?? 'non_precise',
    url_proxy: bouquet.url_proxy ?? '',
    note_acces: bouquet.note_acces ?? '',
    notes: bouquet.notes ?? '',
  })
  const [enregistre, setEnregistre] = useState(false)

  const enregistrer = useMutation({
    mutationFn: () => axios.put(`/api/re/bouquets/${bouquet.id}`, {
      ...f,
      date_debut: f.date_debut || null,
      date_fin: f.date_fin || null,
      priorite: Number(f.priorite) || 0,
      // Un coût laissé vide n'est pas un coût nul : la donnée est absente, et le
      // coût par usage doit dire « non calculable » plutôt qu'afficher zéro.
      cout_annuel: f.cout_annuel === '' ? null : Number(f.cout_annuel),
    }),
    onSuccess: () => {
      onErreur(null); setEnregistre(true); setTimeout(() => setEnregistre(false), 2500)
      qc.invalidateQueries({ queryKey: ['re-bouquet', bouquet.id] })
      qc.invalidateQueries({ queryKey: ['re-bouquets'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })
  const champ = (k: string) => (e: any) =>
    setF((x: any) => ({ ...x, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm">
      <div className="px-4 py-2.5 border-b border-gray-100 text-xs font-semibold text-gray-500 uppercase tracking-wide">
        Description
      </div>
      <div className="p-4 space-y-3">
        <label className="block text-xs text-gray-500">Intitulé affiché aux lecteurs
          <input value={f.nom_affiche} onChange={champ('nom_affiche')}
            placeholder={bouquet.nom}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
          <span className="text-xs text-gray-400">
            Laisser vide pour garder l'intitulé de la base nationale.
          </span>
        </label>
        <label className="block text-xs text-gray-500">Statut
          <select value={f.statut} onChange={champ('statut')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
            {STATUTS.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
          </select>
          {f.statut === 'actif' && (
            <span className="text-xs text-amber-700">
              Actif : les titres sélectionnés sont visibles au catalogue public.
            </span>
          )}
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-xs text-gray-500">Début
            <input type="date" value={f.date_debut} onChange={champ('date_debut')}
              className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
          </label>
          <label className="block text-xs text-gray-500">Fin
            <input type="date" value={f.date_fin} onChange={champ('date_fin')}
              className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
          </label>
        </div>
        <label className="block text-xs text-gray-500">Mode d'acquisition
          <select value={f.acquisition} onChange={champ('acquisition')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
            {ACQUISITIONS.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
          </select>
        </label>
        <label className="block text-xs text-gray-500">Type
          <select value={f.type_publication} onChange={champ('type_publication')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
            {TYPES.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
          </select>
        </label>
        <label className="block text-xs text-gray-500">Priorité
          <input type="number" value={f.priorite} onChange={champ('priorite')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
          <span className="text-xs text-gray-400">
            Départage les bouquets quand un même titre est couvert par plusieurs : le plus
            élevé fournit le lien d'accès.
          </span>
        </label>
        <label className="block text-xs text-gray-500">Coût annuel
          <input type="number" min="0" step="0.01" value={f.cout_annuel}
            onChange={champ('cout_annuel')} placeholder="en euros"
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
          <span className="text-xs text-gray-400">
            Sert au calcul du coût par usage, dans les usages électroniques. Laissé vide,
            ce coût n'est pas calculé pour ce bouquet.
          </span>
        </label>
        <label className="flex items-start gap-2 text-xs text-gray-600">
          <input type="checkbox" checked={f.maj_automatique} onChange={champ('maj_automatique')}
            className="mt-0.5" />
          <span>
            Rafraîchir automatiquement depuis la base nationale, chaque nuit à 4h45.
            Décocher fige le bouquet dans son état actuel.
          </span>
        </label>
        <div className="pt-3 border-t border-gray-100">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
            Modalités d'accès
          </p>
          <label className="block text-xs text-gray-500">Comment le lecteur atteint la ressource
            <select value={f.mode_acces} onChange={champ('mode_acces')}
              className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
              {MODES_ACCES.map(m => <option key={m.v} value={m.v}>{m.l}</option>)}
            </select>
          </label>
          {f.mode_acces === 'proxy_inverse' && (
            <label className="block text-xs text-gray-500 mt-2">Adresse du serveur mandataire
              <input value={f.url_proxy} onChange={champ('url_proxy')}
                placeholder="https://proxy.etablissement.fr"
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
              <span className="text-xs text-gray-400">
                Les liens servis aux lecteurs passeront par cette adresse.
              </span>
            </label>
          )}
          <label className="block text-xs text-gray-500 mt-2">Précision affichée au lecteur
            <input value={f.note_acces} onChange={champ('note_acces')}
              placeholder="Accès depuis les postes de l'université"
              className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
          </label>
        </div>
        <label className="block text-xs text-gray-500">Notes
          <textarea value={f.notes} onChange={champ('notes')} rows={3}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
        </label>
        <div className="flex items-center gap-2">
          <button disabled={enregistrer.isPending} onClick={() => enregistrer.mutate()}
            className="px-4 py-1.5 text-sm font-medium text-white bg-primary rounded-lg hover:opacity-90 disabled:opacity-40">
            Enregistrer
          </button>
          {enregistre && (
            <span className="inline-flex items-center gap-1 text-xs text-green-700">
              <Check size={12} /> enregistré
            </span>
          )}
        </div>
      </div>
    </div>
  )
}

// ── Ouverture d'une ligne de commande ─────────────────────────────────────────

function LigneDeCommande({ bid, onErreur, onInfo }:
  { bid: number; onErreur: (m: string | null) => void; onInfo: (m: string | null) => void }) {
  // Le serveur dit ce que la ligne porterait et sur quels bons elle peut aller.
  // Les champs restent modifiables : la fiche du bouquet n'est pas toujours à
  // jour du devis reçu, et c'est le devis qui fait foi au moment d'engager.
  const qc = useQueryClient()
  const [saisie, setSaisie] = useState<any>({ commande_id: '', fournisseur_id: '', exercice: '', montant: '', enveloppe_id: '' })

  // Les lignes de crédit proposées suivent l'exercice saisi : choisir dans la
  // liste d'une autre année ne mènerait qu'à un refus au moment d'engager.
  // Une année en cours de frappe (« 20 ») n'est pas une année : on n'interroge
  // le serveur que sur quatre chiffres, sinon la liste clignoterait à chaque
  // touche et le serveur refuserait la valeur.
  const exerciceSaisi = /^\d{4}$/.test(String(saisie.exercice)) ? Number(saisie.exercice) : null
  const { data, isLoading } = useQuery<any>({
    queryKey: ['re-commande', bid, exerciceSaisi],
    queryFn: () => axios.get(`/api/re/bouquets/${bid}/commande`, {
      params: exerciceSaisi ? { exercice: exerciceSaisi } : {},
    }).then(r => r.data),
  })

  const engendrer = useMutation({
    mutationFn: () => axios.post(`/api/re/bouquets/${bid}/commande`, {
      commande_id: saisie.commande_id ? Number(saisie.commande_id) : null,
      fournisseur_id: saisie.fournisseur_id ? Number(saisie.fournisseur_id)
        : (data?.fournisseur?.id ?? null),
      exercice: Number(saisie.exercice || data?.exercice) || null,
      // Ligne de crédit facultative : sans imputation explicite, l'engagement
      // reste rattaché aux enveloppes par leurs critères, comme toute commande.
      enveloppe_id: saisie.enveloppe_id ? Number(saisie.enveloppe_id) : null,
      // Un montant laissé vide reprend le coût annuel de la fiche ; s'il n'y en
      // a pas, la ligne est créée à zéro et le compte rendu dit qu'elle reste à
      // compléter, plutôt que de bloquer sur une donnée que le devis porte.
      montant: saisie.montant === '' ? (data?.montant ?? null) : Number(saisie.montant),
    }).then(r => r.data),
    onSuccess: d => {
      onErreur(null); onInfo(d.message)
      setSaisie({ commande_id: '', fournisseur_id: '', exercice: '', montant: '', enveloppe_id: '' })
      qc.invalidateQueries({ queryKey: ['re-commande', bid] })
    },
    onError: (e: any) => { onInfo(null); onErreur(messageErreur(e)) },
  })

  if (isLoading || !data) return null
  const champ = (k: string) => (e: any) => setSaisie((x: any) => ({ ...x, [k]: e.target.value }))
  const lignes: any[] = data.lignes ?? []

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm">
      <div className="px-4 py-2.5 border-b border-gray-100 text-xs font-semibold text-gray-500 uppercase tracking-wide">
        Ligne de commande
      </div>
      <div className="p-4 space-y-3">
        {!data.possible ? (
          <p className="text-sm text-gray-600">{data.motif}</p>
        ) : (
          <>
            <p className="text-xs text-gray-500">
              Ouvre une ligne de commande reprenant le fournisseur, l'intitulé, le coût
              annuel et l'exercice de ce bouquet. La ligne porte l'abonnement{' '}
              {data.periode} et {data.titres_retenus_libelle}.
            </p>
            <label className="block text-xs text-gray-500">Bon de commande
              <select value={saisie.commande_id} onChange={champ('commande_id')}
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
                <option value="">Ouvrir un nouveau bon</option>
                {(data.bons_ouverts ?? []).map((b: any) => (
                  <option key={b.id} value={b.id}>
                    {b.numero} : {b.nb_lignes} ligne{b.nb_lignes > 1 ? 's' : ''}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-xs text-gray-500">Fournisseur
              <select value={saisie.fournisseur_id || data.fournisseur?.id || ''}
                onChange={champ('fournisseur_id')}
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
                {!data.fournisseur && <option value="">À ouvrir : {data.fournisseur_nom || 'aucun'}</option>}
                {(data.fournisseurs ?? []).map((f: any) => (
                  <option key={f.id} value={f.id}>{f.nom}</option>
                ))}
              </select>
              {!data.fournisseur && (
                <span className="text-xs text-gray-400">
                  Aucun compte d'acquisition ne correspond encore à ce fournisseur : il
                  sera ouvert à partir de sa fiche, ou choisissez-en un autre.
                </span>
              )}
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label className="block text-xs text-gray-500">Exercice
                <input type="number" value={saisie.exercice} placeholder={String(data.exercice)}
                  onChange={champ('exercice')}
                  className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
              </label>
              <label className="block text-xs text-gray-500">Montant
                <input type="number" min="0" step="0.01" value={saisie.montant}
                  placeholder={data.montant == null ? 'à compléter' : String(data.montant)}
                  onChange={champ('montant')}
                  className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
              </label>
            </div>
            <label className="block text-xs text-gray-500">Ligne de crédit
              <select value={saisie.enveloppe_id} onChange={champ('enveloppe_id')}
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
                <option value="">Laisser les critères des enveloppes décider</option>
                {(data.lignes_de_credit ?? []).map((e: any) => (
                  <option key={e.id} value={e.id}>
                    {e.nom}{e.montant_cible ? ` : ${montantFr(e.montant_cible, e.devise ?? 'EUR')}` : ''}
                  </option>
                ))}
              </select>
              {(data.lignes_de_credit ?? []).length === 0 && (
                <span className="text-xs text-gray-400">
                  Aucune ligne de crédit ouverte sur l'exercice {data.exercice} : la
                  ligne s'imputera par les critères des enveloppes.
                </span>
              )}
            </label>
            <button disabled={engendrer.isPending} onClick={() => engendrer.mutate()}
              className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-primary border border-primary/30 rounded-lg hover:bg-primary/5 disabled:opacity-40">
              <ShoppingCart size={14} /> Engendrer la ligne de commande
            </button>
          </>
        )}

        {lignes.length > 0 && (
          <div className="pt-3 border-t border-gray-100">
            <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
              Commandes qui ont financé ce bouquet
            </p>
            <ul className="divide-y divide-gray-50">
              {lignes.map(l => (
                <li key={l.ligne_id} className="py-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <Link to="/acquisitions" className="font-medium text-gray-700 hover:text-primary">
                      {l.reference}
                    </Link>
                    <span className="text-gray-400">{l.commande_statut}</span>
                  </div>
                  <div className="text-gray-500">
                    {l.fournisseur_nom} · exercice {l.exercice ?? ''} ·{' '}
                    {montantFr(l.montant_net)}
                    {l.enveloppe_nom && <> · imputée sur {l.enveloppe_nom}</>}
                    {!l.montant_net && <span className="text-amber-700"> · à compléter</span>}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  )
}

// ── Licence : termes du contrat et accès simultanés ───────────────────────────

const STATUTS_LICENCE = [
  { v: 'en_vigueur', l: 'En vigueur' },
  { v: 'projet', l: 'Projet' },
  { v: 'echue', l: 'Échue' },
]
// Un statut de terme se lit d'abord à sa couleur : c'est ce que le lecteur du
// contrat cherche en premier, avant même le libellé de la clause.
const COULEUR_TERME: Record<string, string> = {
  permis: 'text-green-700 bg-green-50 border-green-200',
  interdit: 'text-red-700 bg-red-50 border-red-200',
  sans_objet: 'text-gray-500 bg-gray-50 border-gray-200',
  silence: 'text-amber-700 bg-amber-50 border-amber-200',
  a_verifier: 'text-amber-700 bg-amber-50 border-amber-200',
}

/** Phrase qui nomme ce que vaut la saisie, posée sous le champ.
 *
 *  Un contrat muet laisse le champ vide, un accès illimité y met zéro. Sans
 *  cette phrase, le bibliothécaire lit « zéro accès autorisé » là où le contrat
 *  n'impose aucune limite. La limite vient de l'éditeur de la ressource :
 *  l'application l'affiche et la transmet, elle ne refuse aucune connexion. */
function sensAccesSimultanes(valeur: string): string {
  if (String(valeur ?? '').trim() === '')
    return "Champ vide : le contrat ne précise pas les accès simultanés."
  const nombre = Number(valeur)
  if (!Number.isInteger(nombre) || nombre < 0)
    return 'Saisissez un nombre entier ou laissez le champ vide.'
  if (nombre === 0) return "Zéro vaut illimité : le contrat n'impose aucune limite."
  if (nombre === 1) return 'Le contrat autorise un seul lecteur à la fois.'
  return `Le contrat autorise ${nombre} lecteurs à la fois.`
}

function Licences({ bid, onErreur, onInfo }:
  { bid: number; onErreur: (m: string | null) => void; onInfo: (m: string | null) => void }) {
  const qc = useQueryClient()
  const fichier = useRef<HTMLInputElement>(null)
  const [ouverte, setOuverte] = useState<number | null>(null)
  const [formulaire, setFormulaire] = useState(false)
  const [saisie, setSaisie] = useState<any>({
    nom: '', reference: '', statut: 'en_vigueur', date_debut: '', date_fin: '',
    acces_simultanes: '', notes: '',
  })

  const { data } = useQuery<any>({
    queryKey: ['re-licences', bid],
    queryFn: () => axios.get(`/api/re/bouquets/${bid}/licences`).then(r => r.data),
  })
  const licences: any[] = data?.licences ?? []

  const rafraichir = () => {
    qc.invalidateQueries({ queryKey: ['re-licences', bid] })
    if (ouverte) qc.invalidateQueries({ queryKey: ['re-licence', ouverte] })
  }

  const creer = useMutation({
    mutationFn: () => axios.post(`/api/re/bouquets/${bid}/licences`, {
      ...saisie,
      date_debut: saisie.date_debut || null,
      date_fin: saisie.date_fin || null,
      // Un champ laissé vide veut dire « le contrat ne le dit pas », ce qui n'est
      // pas la même chose qu'un accès illimité : on transmet donc l'absence.
      acces_simultanes: saisie.acces_simultanes === '' ? null : Number(saisie.acces_simultanes),
    }).then(r => r.data),
    onSuccess: () => {
      onErreur(null); onInfo('Licence enregistrée.')
      setFormulaire(false)
      setSaisie({ nom: '', reference: '', statut: 'en_vigueur', date_debut: '', date_fin: '', acces_simultanes: '', notes: '' })
      rafraichir()
    },
    onError: (e: any) => { onInfo(null); onErreur(messageErreur(e)) },
  })

  const importer = useMutation({
    mutationFn: async ({ f, licenceId }: { f: File; licenceId: number | null }) => {
      const corps = new FormData()
      corps.append('fichier', f)
      const url = `/api/re/bouquets/${bid}/licences/onixpl`
      return axios.post(url, corps, {
        params: licenceId ? { licence_id: licenceId } : {},
      }).then(r => r.data)
    },
    onSuccess: d => { onErreur(null); onInfo(d.message); setOuverte(d.licence_id); rafraichir() },
    onError: (e: any) => { onInfo(null); onErreur(messageErreur(e)) },
  })

  const supprimer = useMutation({
    mutationFn: (lid: number) => axios.delete(`/api/re/licences/${lid}`).then(r => r.data),
    onSuccess: () => { onErreur(null); onInfo('Licence supprimée.'); setOuverte(null); rafraichir() },
    onError: (e: any) => { onInfo(null); onErreur(messageErreur(e)) },
  })

  const champ = (k: string) => (e: any) => setSaisie((x: any) => ({ ...x, [k]: e.target.value }))

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm">
      <div className="px-4 py-2.5 border-b border-gray-100 flex items-center justify-between">
        <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
          Licence et accès simultanés
        </span>
        <div className="flex items-center gap-2">
          <input ref={fichier} type="file" accept=".xml,application/xml,text/xml"
            className="hidden"
            onChange={e => {
              const f = e.target.files?.[0]
              if (f) importer.mutate({ f, licenceId: ouverte })
              e.target.value = ''
            }} />
          {/* Le dépôt vise la licence ouverte quand il y en a une : c'est ce que
              dit l'infobulle, pour qu'un remplacement de termes ne surprenne pas. */}
          <button onClick={() => fichier.current?.click()} disabled={importer.isPending}
            className="flex items-center gap-1 text-xs text-primary hover:underline disabled:opacity-40"
            title={ouverte
              ? "Remplacer les termes de la licence ouverte par ceux d'un fichier ONIX-PL"
              : "Charger les termes du contrat depuis un fichier ONIX-PL du fournisseur"}>
            <FileUp size={13} /> ONIX-PL
          </button>
          <button onClick={() => setFormulaire(v => !v)}
            className="flex items-center gap-1 text-xs text-primary hover:underline">
            <Plus size={13} /> Saisir
          </button>
        </div>
      </div>

      <div className="p-4 space-y-3">
        {licences.length === 0 && !formulaire && (
          <p className="text-xs text-gray-500">
            Aucune licence décrite. Déposez le fichier ONIX-PL du fournisseur, ou
            saisissez le contrat : c'est là que se lit le nombre d'accès simultanés
            autorisés et ce que les lecteurs ont le droit de faire du texte.
          </p>
        )}

        {formulaire && (
          <div className="space-y-2 rounded-lg border border-gray-100 p-3">
            <label className="block text-xs text-gray-500">Intitulé du contrat
              <input value={saisie.nom} onChange={champ('nom')}
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="block text-xs text-gray-500">Référence
                <input value={saisie.reference} onChange={champ('reference')}
                  className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
              </label>
              <label className="block text-xs text-gray-500">Statut
                <select value={saisie.statut} onChange={champ('statut')}
                  className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
                  {STATUTS_LICENCE.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
                </select>
              </label>
              <label className="block text-xs text-gray-500">Début
                <input type="date" value={saisie.date_debut} onChange={champ('date_debut')}
                  className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
              </label>
              <label className="block text-xs text-gray-500">Fin
                <input type="date" value={saisie.date_fin} onChange={champ('date_fin')}
                  className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
              </label>
            </div>
            <label className="block text-xs text-gray-500">Accès simultanés autorisés par le contrat
              <input type="number" min="0" value={saisie.acces_simultanes}
                onChange={champ('acces_simultanes')} placeholder="vide : le contrat ne le dit pas"
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
              <span className="block text-xs text-gray-400">
                Le contrat de l'éditeur fixe ce nombre : l'application l'affiche et le
                transmet avec l'accès, elle ne refuse aucune connexion.
              </span>
              <span className="block text-xs text-gray-400">
                {sensAccesSimultanes(saisie.acces_simultanes)}
              </span>
            </label>
            <button disabled={!saisie.nom || creer.isPending} onClick={() => creer.mutate()}
              className="px-3 py-1.5 text-sm font-medium text-white bg-primary rounded-lg hover:opacity-90 disabled:opacity-40">
              Enregistrer la licence
            </button>
          </div>
        )}

        {licences.map(l => (
          <div key={l.id} className="rounded-lg border border-gray-100">
            <button onClick={() => setOuverte(ouverte === l.id ? null : l.id)}
              className="w-full flex items-start justify-between gap-2 px-3 py-2 text-left">
              <span>
                <span className="text-sm font-medium text-gray-800">{l.nom}</span>
                {l.en_vigueur && (
                  <span className="ml-2 text-xs text-green-700 border border-green-200 bg-green-50 rounded px-1">
                    en vigueur
                  </span>
                )}
                <span className="block text-xs text-gray-500">
                  {l.acces_simultanes_libelle ?? 'accès simultanés non précisés par le contrat'}
                  {' · '}{l.nb_termes} terme{l.nb_termes > 1 ? 's' : ''}
                  {l.origine === 'onixpl' && ' · ONIX-PL'}
                </span>
              </span>
              {ouverte === l.id ? <ChevronUp size={14} className="text-gray-400 mt-1" />
                : <ChevronDown size={14} className="text-gray-400 mt-1" />}
            </button>
            {ouverte === l.id && (
              <DetailLicence lid={l.id} onErreur={onErreur} onInfo={onInfo}
                onSupprimer={() => supprimer.mutate(l.id)} onEnregistre={rafraichir} />
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

function DetailLicence({ lid, onErreur, onInfo, onSupprimer, onEnregistre }:
  { lid: number; onErreur: (m: string | null) => void; onInfo: (m: string | null) => void;
    onSupprimer: () => void; onEnregistre: () => void }) {
  const [limite, setLimite] = useState<string | null>(null)

  const { data } = useQuery<any>({
    queryKey: ['re-licence', lid],
    queryFn: () => axios.get(`/api/re/licences/${lid}`).then(r => r.data),
  })

  const enregistrer = useMutation({
    mutationFn: () => axios.put(`/api/re/licences/${lid}`, {
      acces_simultanes: limite === '' ? null : Number(limite),
    }).then(r => r.data),
    onSuccess: d => {
      onErreur(null)
      onInfo(d.acces_simultanes_libelle
        ? `Licence corrigée : ${d.acces_simultanes_libelle.toLowerCase()}.`
        : 'Licence corrigée : le contrat ne précise pas les accès simultanés.')
      setLimite(null); onEnregistre()
    },
    onError: (e: any) => { onInfo(null); onErreur(messageErreur(e)) },
  })

  if (!data) return <div className="px-3 pb-3 text-xs text-gray-400">Chargement…</div>
  const termes: any[] = data.termes ?? []
  const rapport = data.rapport
  const valeur = limite ?? (data.acces_simultanes == null ? '' : String(data.acces_simultanes))

  return (
    <div className="px-3 pb-3 space-y-3 border-t border-gray-100 pt-3">
      <p className="text-xs text-gray-500">{data.resume}</p>

      <div className="flex items-end gap-2">
        <label className="block text-xs text-gray-500 flex-1">Accès simultanés autorisés par le contrat
          <input type="number" min="0" value={valeur}
            placeholder="vide : le contrat ne le dit pas"
            onChange={e => setLimite(e.target.value)}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
        </label>
        <button disabled={limite === null || enregistrer.isPending}
          onClick={() => enregistrer.mutate()}
          className="px-3 py-1.5 text-sm font-medium text-primary border border-primary/30 rounded-lg hover:bg-primary/5 disabled:opacity-40">
          Corriger
        </button>
      </div>
      {/* Le chiffre saisi et la phrase de tête disent alors la même chose : un
          champ à zéro annonce un accès illimité, un champ vide un contrat muet. */}
      <p className="text-xs text-gray-400">{sensAccesSimultanes(valeur)}</p>
      {data.acces_simultanes_origine === 'onixpl' && (
        <p className="text-xs text-gray-400">Valeur lue dans le fichier ONIX-PL.</p>
      )}

      {rapport && (
        <div className="text-xs text-gray-500 space-y-1">
          <p>
            Dernier import : {rapport.termes_retenus} terme(s) retenu(s) sur{' '}
            {rapport.termes_lus} lu(s), dont {rapport.non_reconnus} usage(s) hors
            vocabulaire.
          </p>
          {(rapport.rejets ?? []).slice(0, 5).map((r: any, i: number) => (
            <p key={i} className="text-amber-700">Clause {r.terme} : {r.motif}</p>
          ))}
          {(rapport.alertes ?? []).map((a: any, i: number) => (
            <p key={i} className="text-amber-700">{a.message} ({a.occurrences})</p>
          ))}
        </div>
      )}

      {termes.length > 0 && (
        <ul className="divide-y divide-gray-50">
          {termes.map(t => (
            <li key={t.id} className="py-1.5 flex items-start gap-2">
              <span className={clsx('shrink-0 text-xs border rounded px-1 py-0.5',
                COULEUR_TERME[t.statut] ?? COULEUR_TERME.a_verifier)}>
                {t.statut_affiche}
              </span>
              <span className="text-xs text-gray-700">
                {t.usage_libelle}
                {!t.reconnu && (
                  <span className="text-gray-400" title="Usage absent du vocabulaire traduit : le libellé du fichier est conservé tel quel">
                    {' '}· libellé d'origine
                  </span>
                )}
                {t.quantite_valeur && <span className="text-gray-500"> · {t.quantite_valeur}</span>}
                {t.utilisateur && <span className="block text-gray-400">{t.utilisateur}</span>}
                {t.condition_texte && <span className="block text-gray-400">{t.condition_texte}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}

      <button onClick={onSupprimer}
        className="flex items-center gap-1 text-xs text-red-600 hover:underline">
        <Trash2 size={12} /> Supprimer cette licence
      </button>
    </div>
  )
}

// ── Champs locaux ─────────────────────────────────────────────────────────────

function ChampsLocaux({ portee, cibleId, onErreur }:
  { portee: 'bouquet' | 'titre'; cibleId: number; onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const cle = ['re-champs', portee, cibleId]
  const [nouveau, setNouveau] = useState({ cle: '', valeur: '' })

  const { data: champs = [] } = useQuery<any[]>({
    queryKey: cle,
    queryFn: () => axios.get(`/api/re/champs-locaux/${portee}/${cibleId}`).then(r => r.data),
  })
  const enregistrer = useMutation({
    mutationFn: (c: { cle: string; valeur: string }) =>
      axios.put(`/api/re/champs-locaux/${portee}/${cibleId}`, c),
    onSuccess: () => {
      onErreur(null); setNouveau({ cle: '', valeur: '' })
      qc.invalidateQueries({ queryKey: cle })
      qc.invalidateQueries({ queryKey: ['re-bouquet', cibleId] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })
  const supprimer = useMutation({
    mutationFn: (k: string) =>
      axios.delete(`/api/re/champs-locaux/${portee}/${cibleId}/${encodeURIComponent(k)}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: cle })
      qc.invalidateQueries({ queryKey: ['re-bouquet', cibleId] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm">
      <div className="px-4 py-2.5 border-b border-gray-100 text-xs font-semibold text-gray-500 uppercase tracking-wide">
        Champs locaux
      </div>
      <div className="p-4">
        <p className="text-xs text-gray-500 mb-3">
          Vos propres informations : discipline, public visé, référent, ce que vous voulez.
          Elles sont conservées à chaque rafraîchissement du bouquet.
        </p>
        <ul className="divide-y divide-gray-50 mb-3">
          {champs.map(c => (
            <li key={c.cle} className="flex items-start gap-2 py-2">
              <span className="text-xs font-medium text-gray-700 w-28 shrink-0 truncate">{c.cle}</span>
              <span className="text-sm text-gray-600 flex-1 break-words">{c.valeur || ''}</span>
              <button onClick={() => supprimer.mutate(c.cle)} aria-label={`Supprimer ${c.cle}`}
                className="text-gray-300 hover:text-red-600 shrink-0">
                <Trash2 size={13} />
              </button>
            </li>
          ))}
          {champs.length === 0 && <li className="py-2 text-sm text-gray-400">Aucun champ local.</li>}
        </ul>
        <div className="flex gap-2">
          <input value={nouveau.cle} onChange={e => setNouveau(n => ({ ...n, cle: e.target.value }))}
            placeholder="Intitulé" aria-label="Intitulé du champ local"
            className="w-28 px-2.5 py-1.5 text-sm border border-gray-200 rounded-lg" />
          <input value={nouveau.valeur} onChange={e => setNouveau(n => ({ ...n, valeur: e.target.value }))}
            placeholder="Valeur" aria-label="Valeur du champ local"
            className="flex-1 px-2.5 py-1.5 text-sm border border-gray-200 rounded-lg" />
          <button disabled={!nouveau.cle} onClick={() => enregistrer.mutate(nouveau)}
            aria-label="Ajouter le champ local"
            className="px-2.5 py-1.5 text-white bg-primary rounded-lg hover:opacity-90 disabled:opacity-40">
            <Plus size={14} />
          </button>
        </div>
      </div>
    </div>
  )
}

// ── Dépôt d'un fichier ────────────────────────────────────────────────────────

function DepotFichier({ bouquet, onErreur, onInfo }:
  { bouquet: any; onErreur: (m: string | null) => void; onInfo: (m: string | null) => void }) {
  const qc = useQueryClient()
  const refTitres = useRef<HTMLInputElement>(null)
  const refListe = useRef<HTMLInputElement>(null)
  const [retirerAbsents, setRetirerAbsents] = useState(false)

  const deposerTitres = useMutation({
    mutationFn: (fichier: File) => {
      const fd = new FormData()
      fd.append('fichier', fichier)
      return axios.post('/api/re/import/fichier', fd, {
        params: { identifiant: bouquet.identifiant, nom: bouquet.nom,
                  retirer_absents: retirerAbsents },
      }).then(r => r.data)
    },
    onSuccess: d => {
      onErreur(null)
      onInfo(`${d.lignes_lues} lignes lues : ${d.titres_crees} créés, ` +
             `${d.titres_mis_a_jour} mis à jour, ${d.titres_retires} retirés` +
             (d.rejets?.length ? `, ${d.rejets.length} rejetées` : '') + '.')
      qc.invalidateQueries({ queryKey: ['re-bouquet', bouquet.id] })
      qc.invalidateQueries({ queryKey: ['re-titres'] })
    },
    onError: (e: any) => { onInfo(null); onErreur(messageErreur(e)) },
  })

  const deposerSelection = useMutation({
    mutationFn: (fichier: File) => {
      const fd = new FormData()
      fd.append('fichier', fichier)
      return axios.post(`/api/re/bouquets/${bouquet.id}/selection/fichier`, fd)
        .then(r => r.data)
    },
    onSuccess: d => {
      onErreur(null)
      onInfo(`${d.titres_du_fichier} titres dans le fichier : ${d.titres_selectionnes} ` +
             `sélectionnés, ${d.non_trouves} absents du bouquet.`)
      qc.invalidateQueries({ queryKey: ['re-bouquet', bouquet.id] })
      qc.invalidateQueries({ queryKey: ['re-titres'] })
    },
    onError: (e: any) => { onInfo(null); onErreur(messageErreur(e)) },
  })

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm">
      <div className="px-4 py-2.5 border-b border-gray-100 text-xs font-semibold text-gray-500 uppercase tracking-wide">
        Charger un fichier
      </div>
      <div className="p-4 space-y-4">
        <div>
          <p className="text-xs text-gray-500 mb-2">
            Liste de titres envoyée par le fournisseur, au format d'échange KBART. Tabulation,
            point-virgule ou virgule : le séparateur est reconnu automatiquement.
          </p>
          <label className="flex items-start gap-2 text-xs text-gray-600 mb-2">
            <input type="checkbox" checked={retirerAbsents} className="mt-0.5"
              onChange={e => setRetirerAbsents(e.target.checked)} />
            <span>
              Le fichier est la liste <strong>complète</strong> : marquer retirés les titres
              qui n'y figurent pas. À laisser décoché pour un simple extrait.
            </span>
          </label>
          <input ref={refTitres} type="file" accept=".txt,.tsv,.csv,text/plain" className="hidden"
            onChange={e => { const f = e.target.files?.[0]; if (f) deposerTitres.mutate(f); e.target.value = '' }} />
          <button disabled={deposerTitres.isPending} onClick={() => refTitres.current?.click()}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-primary border border-primary/30 rounded-lg hover:bg-primary/5 disabled:opacity-40">
            <FileUp size={14} /> Déposer la liste de titres
          </button>
        </div>
        <div className="pt-3 border-t border-gray-100">
          <p className="text-xs text-gray-500 mb-2">
            Pour un bouquet acheté au titre : déposer la liste des titres retenus. Ils sont
            cochés, les autres ne sont pas touchés.
          </p>
          <input ref={refListe} type="file" accept=".txt,.tsv,.csv,text/plain" className="hidden"
            onChange={e => { const f = e.target.files?.[0]; if (f) deposerSelection.mutate(f); e.target.value = '' }} />
          <button disabled={deposerSelection.isPending} onClick={() => refListe.current?.click()}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-gray-600 border border-gray-200 rounded-lg hover:bg-gray-50 disabled:opacity-40">
            <FileUp size={14} /> Déposer les titres retenus
          </button>
        </div>
      </div>
    </div>
  )
}

// ── Derniers imports ──────────────────────────────────────────────────────────

function DerniersImports({ imports }: { imports: any[] }) {
  if (imports.length === 0) return null
  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm">
      <div className="px-4 py-2.5 border-b border-gray-100 text-xs font-semibold text-gray-500 uppercase tracking-wide">
        Derniers chargements
      </div>
      <ul className="divide-y divide-gray-50">
        {imports.map(i => (
          <li key={i.id} className="px-4 py-2.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="text-gray-500">{dateHeureFr(i.started_at)}</span>
              <span className={clsx('font-medium',
                i.statut === 'echec' ? 'text-red-600' : 'text-gray-400')}>
                {i.origine === 'bacon' ? 'base nationale' : 'fichier'}
              </span>
            </div>
            <div className="text-gray-600 mt-0.5">
              {i.lignes_lues} lues · {i.titres_crees} créés · {i.titres_mis_a_jour} mis à jour
              {i.titres_retires > 0 && <> · {i.titres_retires} retirés</>}
              {i.lignes_rejetees > 0 && (
                <span className="text-amber-700 font-medium"> · {i.lignes_rejetees} rejetées</span>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

// ── Titres ────────────────────────────────────────────────────────────────────

function Titres({ bid, onErreur }: { bid: number; onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [recherche, setRecherche] = useState('')
  const [selection, setSelection] = useState('')
  const [retires, setRetires] = useState(false)
  // Liste paginée par le serveur : le tri part dans la requête, il ne porte
  // jamais sur les seules lignes de la page affichée.
  const { sort, toggle: basculerTri } = useSortServeur('publication_title')
  const [page, setPage] = useState(1)

  const params = { recherche, selection, retires, tri: sort.key, sens: sort.dir, page, par_page: 100 }
  const { data, isLoading } = useQuery<any>({
    queryKey: ['re-titres', bid, params],
    queryFn: () => axios.get(`/api/re/bouquets/${bid}/titres`, { params }).then(r => r.data),
  })

  const basculer = useMutation({
    mutationFn: (t: any) => axios.put(`/api/re/titres/${t.id}`, { selectionne: !t.selectionne }),
    onSuccess: () => {
      onErreur(null)
      qc.invalidateQueries({ queryKey: ['re-titres'] })
      qc.invalidateQueries({ queryKey: ['re-bouquet', bid] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })
  const enMasse = useMutation({
    mutationFn: (selectionne: boolean) =>
      axios.post(`/api/re/bouquets/${bid}/selection`, { selectionne, tous: true }),
    onSuccess: () => {
      onErreur(null)
      qc.invalidateQueries({ queryKey: ['re-titres'] })
      qc.invalidateQueries({ queryKey: ['re-bouquet', bid] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  // Changer de colonne ramène à la première page : la page 3 d'un autre
  // classement ne montrerait pas les mêmes lignes.
  const trierPar = (c: string) => { basculerTri(c); setPage(1) }

  const titres = data?.titres ?? []
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / 100))

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm">
      <div className="px-4 py-3 border-b border-gray-100 flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search size={14} className="absolute left-2.5 top-2.5 text-gray-400" />
          <input value={recherche} onChange={e => { setRecherche(e.target.value); setPage(1) }}
            placeholder="Titre, identifiant, éditeur"
            className="pl-8 pr-3 py-1.5 text-sm border border-gray-200 rounded-lg w-56" />
        </div>
        <select value={selection} onChange={e => { setSelection(e.target.value); setPage(1) }}
          aria-label="Filtrer par sélection"
          className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
          <option value="">Tous</option>
          <option value="oui">Accessibles</option>
          <option value="non">Hors sélection</option>
        </select>
        <label className="flex items-center gap-1.5 text-xs text-gray-500">
          <input type="checkbox" checked={retires}
            onChange={e => { setRetires(e.target.checked); setPage(1) }} />
          Titres retirés
        </label>
        <div className="flex-1" />
        <button onClick={() => enMasse.mutate(true)}
          className="px-2.5 py-1 text-xs font-medium text-gray-600 border border-gray-200 rounded-lg hover:bg-gray-50">
          Tout cocher
        </button>
        <button onClick={() => enMasse.mutate(false)}
          className="px-2.5 py-1 text-xs font-medium text-gray-600 border border-gray-200 rounded-lg hover:bg-gray-50">
          Tout décocher
        </button>
      </div>

      {/* Le tableau garde la largeur de ses colonnes et le conteneur défile : une
          dernière colonne rabotée couperait « sur abonnement » en plein mot.
          Seule la colonne du titre absorbe la place restante ; les autres, en
          « w-px », prennent exactement celle de leur contenu. */}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left">
            <tr className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
              <th className="px-4 py-2.5 w-10">Accès</th>
              {[['publication_title', 'Titre', 'min-w-[14rem]'],
                ['print_identifier', 'Identifiants', 'w-px whitespace-nowrap'],
                ['date_first_issue_online', 'Période accessible', 'w-px whitespace-nowrap'],
                ['access_type', 'Accès', 'w-px whitespace-nowrap']]
                .map(([c, l, largeur]) => (
                <SortHeader key={c} label={l} sortKey={c} sort={sort} onSort={trierPar}
                  className={clsx('px-4 py-2.5', largeur)} />
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {isLoading && <tr><td colSpan={5} className="px-4 py-6 text-gray-400">Chargement…</td></tr>}
            {!isLoading && titres.length === 0 && (
              <tr><td colSpan={5} className="px-4 py-6 text-gray-400">
                {retires ? 'Aucun titre retiré.' : 'Aucun titre. Chargez la liste du bouquet.'}
              </td></tr>
            )}
            {titres.map((t: any) => (
              <tr key={t.id} className={clsx('hover:bg-gray-50/60', t.retire && 'opacity-60')}>
                <td className="px-4 py-2">
                  <div className="flex items-center gap-1.5">
                    <input type="checkbox" checked={t.selectionne} disabled={t.retire}
                      aria-label={`Accès au titre ${t.publication_title}`}
                      onChange={() => basculer.mutate(t)} />
                    <BoutonSignaler portee="titre" cibleId={t.id}
                      libelle={t.publication_title} />
                  </div>
                </td>
                <td className="px-4 py-2">
                  {t.title_url ? (
                    <a href={t.title_url} target="_blank" rel="noreferrer"
                      className="font-medium text-gray-900 hover:text-primary">
                      {t.publication_title}
                    </a>
                  ) : (
                    <span className="font-medium text-gray-900">{t.publication_title}</span>
                  )}
                  <div className="text-xs text-gray-400">
                    {t.publisher_name}
                    {t.retire && <span className="text-amber-700"> · retiré le {dateFr(t.retire_le)}</span>}
                    {t.notice_id && <span className="text-primary"> · notice locale</span>}
                  </div>
                </td>
                <td className="px-4 py-2 text-xs text-gray-500 whitespace-nowrap w-px">
                  {t.print_identifier && <div>papier {t.print_identifier}</div>}
                  {t.online_identifier && <div>en ligne {t.online_identifier}</div>}
                  {t.best_ppn && <div className="text-gray-400">catalogue collectif {t.best_ppn}</div>}
                </td>
                <td className="px-4 py-2 text-xs whitespace-nowrap w-px">
                  <div className="font-medium text-gray-700">{periode(t.fenetre)}</div>
                  {t.fenetre?.restreinte && (
                    <>
                      <div className="text-gray-400">
                        annoncé {t.date_first_issue_online || '?'} – {t.date_last_issue_online || 'en cours'}
                      </div>
                      <div className="text-amber-700">{t.fenetre.embargo}</div>
                    </>
                  )}
                </td>
                <td className="px-4 py-2 text-xs text-gray-500 whitespace-nowrap w-px">
                  {t.access_type === 'F'
                    ? <span className="font-medium text-green-700">libre accès</span>
                    : <span className="font-medium text-gray-700">sur abonnement</span>}
                  <div>{t.coverage_depth === 'fulltext' ? 'texte intégral' : t.coverage_depth || ''}</div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="px-4 py-2.5 border-t border-gray-100 flex items-center justify-between text-sm text-gray-500">
        <span>{total} titre{total > 1 ? 's' : ''}</span>
        {pages > 1 && (
          <div className="flex items-center gap-2">
            <button disabled={page <= 1} onClick={() => setPage(p => p - 1)}
              className="px-2.5 py-1 border border-gray-200 rounded-lg disabled:opacity-40">Précédent</button>
            <span>page {page} sur {pages}</span>
            <button disabled={page >= pages} onClick={() => setPage(p => p + 1)}
              className="px-2.5 py-1 border border-gray-200 rounded-lg disabled:opacity-40">Suivant</button>
          </div>
        )}
      </div>
    </div>
  )
}
