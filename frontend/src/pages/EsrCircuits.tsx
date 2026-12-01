import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  AlertTriangle, Check, GraduationCap, Play, Send, Share2, Users, X,
} from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

// Les circuits propres à l'enseignement supérieur, hors usages et catalogue collectif.
//
// Quatre volets, qui correspondent à quatre chaînes distinctes : les comptes de
// lecteurs venus de l'annuaire de l'établissement, les échanges de commande avec
// les fournisseurs et le service financier, la projection du catalogue au modèle
// entités-relations, et les corpus acquis par licence nationale.
//
// Chacun de ces volets écrit ou mesure quelque chose de réel : aucun n'est un
// tableau de bord décoratif.

type Onglet = 'identites' | 'commandes' | 'entites' | 'licences'

const ONGLETS: { cle: Onglet; label: string }[] = [
  { cle: 'identites', label: 'Comptes venus de l’annuaire' },
  { cle: 'commandes', label: 'Commandes et finances' },
  { cle: 'entites', label: 'Entités-relations' },
  { cle: 'licences', label: 'Licences nationales' },
]

const messageErreur = (e: any) => e?.response?.data?.detail ?? 'Opération impossible.'

function Erreur({ erreur, onFermer }: { erreur: string | null; onFermer: () => void }) {
  if (!erreur) return null
  return (
    <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
      <AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-600" />
      <span className="flex-1 text-sm text-amber-800">{erreur}</span>
      <button onClick={onFermer} aria-label="Fermer" className="text-amber-600 hover:text-amber-800">
        <X size={15} />
      </button>
    </div>
  )
}

export default function EsrCircuits() {
  const [onglet, setOnglet] = useState<Onglet>('identites')
  const [erreur, setErreur] = useState<string | null>(null)

  return (
    <div className="p-8">
      <div className="mb-1 flex items-center gap-3">
        <GraduationCap size={20} className="text-primary" />
        <h1 className="text-2xl font-bold text-gray-900">Circuits universitaires</h1>
      </div>
      <p className="mb-6 max-w-3xl text-sm text-gray-500">
        Les chaînes propres à une bibliothèque d'université : les comptes reçus de l'annuaire
        de l'établissement, les commandes échangées avec les fournisseurs et le service
        financier, la projection du catalogue au modèle entités-relations, et les corpus
        acquis pour tous.
      </p>

      <div className="mb-6 flex gap-1 overflow-x-auto border-b border-gray-100">
        {ONGLETS.map(o => (
          <button key={o.cle} onClick={() => { setOnglet(o.cle); setErreur(null) }}
            className={clsx('-mb-px whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium transition-colors',
              onglet === o.cle ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700')}>
            {o.label}
          </button>
        ))}
      </div>

      <Erreur erreur={erreur} onFermer={() => setErreur(null)} />

      {onglet === 'identites' && <VoletIdentites onErreur={setErreur} />}
      {onglet === 'commandes' && <VoletCommandes onErreur={setErreur} />}
      {onglet === 'entites' && <VoletEntites />}
      {onglet === 'licences' && <VoletLicences onErreur={setErreur} />}
    </div>
  )
}

// ── Comptes venus de l'annuaire ───────────────────────────────────────────────

const ESSAI_PAR_DEFAUT = `{
  "supannAliasLogin": ["ddupont"],
  "sn": ["Dupont"],
  "givenName": ["Delphine"],
  "mail": ["delphine.dupont@univ-villebourg.fr"],
  "eduPersonPrimaryAffiliation": ["student"],
  "supannEtuCursusAnnee": ["{SUPANN}03"],
  "supannEntiteAffectationPrincipale": ["UFR de Lettres"],
  "supannEtuDiplome": ["Master Information-documentation"]
}`

function VoletIdentites({ onErreur }: { onErreur: (m: string | null) => void }) {
  const [essai, setEssai] = useState(ESSAI_PAR_DEFAUT)
  const [resultat, setResultat] = useState<any>(null)
  const [cle, setCle] = useState('categorie_population')

  const { data: reglage } = useQuery<any>({
    queryKey: ['esr-identites-reglage'],
    queryFn: () => axios.get('/api/esr/identites/reglage').then(r => r.data),
  })
  const { data: stats } = useQuery<any>({
    queryKey: ['esr-identites-stats', cle],
    queryFn: () => axios.get('/api/esr/identites/statistiques', { params: { cle } })
      .then(r => r.data),
  })

  const effectifs: any[] = stats?.effectifs ?? []
  const { sorted: effectifsTries, sort, toggle } = useSort<any>(effectifs, '', 'asc', {
    valeur: (e: any) => e.libelle || e.code || '',
  })

  const simuler = useMutation({
    mutationFn: () => axios.post('/api/esr/identites/simuler',
      { attributs: JSON.parse(essai) }).then(r => r.data),
    onSuccess: d => setResultat(d),
    onError: (e: any) => onErreur(e instanceof SyntaxError
      ? "Le jeu d'essai n'est pas un objet lisible." : messageErreur(e)),
  })

  return (
    <div className="max-w-4xl">
      <p className="mb-5 max-w-3xl text-sm text-gray-500">
        Une bibliothèque universitaire ne saisit pas ses lecteurs, elle les reçoit. Cet écran
        montre ce que les attributs de votre annuaire donneraient comme compte, avant de
        brancher quoi que ce soit : et la liste des attributs attendus mais absents dit
        exactement ce qu'il faut demander à la direction des systèmes d'information.
      </p>

      <section className="mb-8">
        <h2 className="mb-2 text-sm font-semibold text-gray-800">Essayer un compte</h2>
        <textarea value={essai} onChange={e => setEssai(e.target.value)} rows={9}
                  aria-label="Attributs d'un compte d'essai"
                  className="w-full rounded-xl border border-gray-200 px-3 py-2 font-mono text-xs
                             focus:border-primary focus:outline-none" />
        <button onClick={() => { onErreur(null); setResultat(null); simuler.mutate() }}
                className="mt-3 inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2
                           text-sm font-medium text-white hover:bg-primary/90">
          <Play size={14} /> Voir le compte obtenu
        </button>

        {resultat && (
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-gray-100 bg-white p-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                Champs du compte
              </h3>
              <dl className="space-y-1 text-sm">
                {Object.entries(resultat.compte).map(([k, v]) => (
                  <div key={k} className="flex gap-2">
                    <dt className="text-gray-500">{k}</dt>
                    <dd className="font-medium text-gray-900">{String(v)}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div className="rounded-xl border border-gray-100 bg-white p-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                Champs de statistique
              </h3>
              <dl className="space-y-1 text-sm">
                {Object.entries(resultat.locaux).map(([k, v]: any) => (
                  <div key={k} className="flex gap-2">
                    <dt className="text-gray-500">{k}</dt>
                    <dd className="font-medium text-gray-900">{v.libelle}</dd>
                  </div>
                ))}
              </dl>
              {!!resultat.absents?.length && (
                <p className="mt-3 text-xs text-amber-700">
                  Attributs attendus mais absents : {resultat.absents.join(', ')}.
                </p>
              )}
            </div>
          </div>
        )}
      </section>

      <section className="mb-8">
        <h2 className="mb-2 text-sm font-semibold text-gray-800">Effectifs par champ</h2>
        <div className="mb-3 flex items-end gap-3">
          <select value={cle} onChange={e => setCle(e.target.value)}
                  className="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none">
            {(stats?.cles?.length ? stats.cles
              : [{ cle: 'categorie_population', libelle: 'Catégorie de population' }])
              .map((c: any) => <option key={c.cle} value={c.cle}>{c.libelle}</option>)}
          </select>
        </div>
        {!(stats?.effectifs ?? []).length && (
          <p className="text-sm text-gray-500">
            Aucun compte ne porte encore ce champ. Les effectifs se remplissent au premier
            versement depuis l'annuaire.
          </p>
        )}
        {!!(stats?.effectifs ?? []).length && (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-500">
                <SortHeader label="Valeur" sortKey="valeur" sort={sort} onSort={toggle} className="py-2 font-medium" />
                <SortHeader label="Comptes actifs" sortKey="effectif" sort={sort} onSort={toggle} className="py-2 text-right font-medium" />
              </tr>
            </thead>
            <tbody>
              {effectifsTries.map((e: any) => (
                <tr key={e.code} className="border-b border-gray-50">
                  <td className="py-2 text-gray-900">{e.libelle || e.code}</td>
                  <td className="py-2 text-right tabular-nums text-gray-600">
                    {e.effectif.toLocaleString('fr-FR')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {reglage && (
        <section>
          <h2 className="mb-2 text-sm font-semibold text-gray-800">
            Attributs demandés à l'annuaire
          </h2>
          <p className="mb-2 text-sm text-gray-500">
            Cette liste est celle à transmettre à la direction des systèmes d'information.
            {reglage.par_defaut && ' Elle reprend les valeurs par défaut, que vous pouvez adapter.'}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {(reglage.attributs_attendus ?? []).map((a: string) => (
              <code key={a} className="rounded bg-gray-100 px-2 py-0.5 text-xs text-gray-700">{a}</code>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}

// ── Commandes et finances ─────────────────────────────────────────────────────

const COMMANDE_EXEMPLE = `{
  "numero": "CMD2026-0042",
  "date": "2026-07-31",
  "devise": "EUR",
  "taux_tva": 5.5,
  "fournisseur_nom": "Librairie de l'Université",
  "imputation": "9812-DOC",
  "lignes": [
    {"isbn": "9782070408504", "titre": "Le Petit Prince", "quantite": 3, "prix_unitaire": 7.90}
  ]
}`

function VoletCommandes({ onErreur }: { onErreur: (m: string | null) => void }) {
  const [commande, setCommande] = useState(COMMANDE_EXEMPLE)
  const [emetteur, setEmetteur] = useState('')
  const [destinataire, setDestinataire] = useState('')
  const [message, setMessage] = useState('')
  const [bon, setBon] = useState<any>(null)
  const [reponse, setReponse] = useState('')
  const [lecture, setLecture] = useState<any>(null)

  const corps = () => ({ commande: JSON.parse(commande), emetteur, destinataire })

  const composer = useMutation({
    mutationFn: () => axios.post('/api/esr/commandes/message', corps()).then(r => r.data),
    onSuccess: d => setMessage(d.message),
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const financier = useMutation({
    mutationFn: () => axios.post('/api/esr/commandes/bon-financier', corps()).then(r => r.data),
    onSuccess: d => setBon(d),
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const lire = useMutation({
    mutationFn: () => axios.post('/api/esr/commandes/reponse', { message: reponse })
      .then(r => r.data),
    onSuccess: d => setLecture(d),
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  return (
    <div className="max-w-4xl">
      <p className="mb-5 max-w-3xl text-sm text-gray-500">
        Le fournisseur attend un message de commande normalisé ; le service financier attend
        un engagement. Les deux partent du même enregistrement et ne portent pas les mêmes
        informations. La création de la pièce financière reste semi-automatique : le système
        la produit, un agent la valide dans son outil.
      </p>

      <div className="mb-4 grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">
            Identifiant de l'établissement
          </span>
          <input value={emetteur} onChange={e => setEmetteur(e.target.value)}
                 placeholder="attribué par le fournisseur"
                 className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none" />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">
            Identifiant du fournisseur
          </span>
          <input value={destinataire} onChange={e => setDestinataire(e.target.value)}
                 className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none" />
        </label>
      </div>

      <textarea value={commande} onChange={e => setCommande(e.target.value)} rows={10}
                aria-label="Commande"
                className="w-full rounded-xl border border-gray-200 px-3 py-2 font-mono text-xs
                           focus:border-primary focus:outline-none" />

      <div className="mt-3 flex flex-wrap gap-3">
        <button onClick={() => { onErreur(null); composer.mutate() }}
                className="inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2 text-sm
                           font-medium text-white hover:bg-primary/90">
          <Send size={14} /> Composer le message fournisseur
        </button>
        <button onClick={() => { onErreur(null); financier.mutate() }}
                className="inline-flex items-center gap-2 rounded-xl border border-gray-200 px-5 py-2
                           text-sm font-medium text-gray-700 hover:bg-gray-50">
          Produire le bon financier
        </button>
      </div>

      {message && (
        <pre className="mt-4 overflow-x-auto rounded-xl bg-gray-900 p-4 font-mono text-xs
                        leading-relaxed text-green-300">{message}</pre>
      )}

      {bon && (
        <div className="mt-4 rounded-xl border border-gray-100 bg-white p-4 text-sm">
          <p className="font-medium text-gray-900">
            Exercice {bon.exercice} · commande {bon.numero_commande}
          </p>
          <p className="mt-1 text-gray-600">
            {bon.montant_ht.toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })} HT ·{' '}
            {bon.montant_ttc.toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })} TTC ·{' '}
            imputation {bon.imputation || ''} · {bon.lignes.length} ligne(s)
          </p>
        </div>
      )}

      <section className="mt-10">
        <h2 className="mb-2 text-sm font-semibold text-gray-800">Lire une réponse de fournisseur</h2>
        <p className="mb-2 text-sm text-gray-500">
          Un code de réponse inconnu n'est pas rangé de force dans une case connue : il ressort
          tel quel, avec le statut « à examiner ». Prendre un refus pour un accord coûterait
          une commande.
        </p>
        <textarea value={reponse} onChange={e => setReponse(e.target.value)} rows={4}
                  aria-label="Réponse du fournisseur"
                  placeholder="Coller ici le message reçu"
                  className="w-full rounded-xl border border-gray-200 px-3 py-2 font-mono text-xs
                             focus:border-primary focus:outline-none" />
        <button onClick={() => { onErreur(null); lire.mutate() }}
                className="mt-3 inline-flex items-center gap-2 rounded-xl border border-gray-200
                           px-5 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50">
          <Check size={14} /> Lire la réponse
        </button>

        {lecture && (
          <div className="mt-4 rounded-xl border border-gray-100 bg-white p-4 text-sm">
            <p>
              <span className={clsx('rounded-full px-2 py-0.5 text-xs font-medium',
                lecture.statut === 'acceptee' ? 'bg-green-50 text-green-700'
                  : lecture.statut === 'rejetee' ? 'bg-red-50 text-red-700'
                  : 'bg-amber-50 text-amber-700')}>
                {lecture.libelle || lecture.statut}
              </span>
              <span className="ml-2 text-gray-600">commande {lecture.commande || ''}</span>
            </p>
            {!!lecture.motifs?.length && (
              <p className="mt-2 text-gray-600">{lecture.motifs.join(' · ')}</p>
            )}
            {!!lecture.lignes?.length && (
              <ul className="mt-2 space-y-1 text-xs text-gray-600">
                {lecture.lignes.map((l: any, i: number) => (
                  <li key={i}>
                    Ligne {l.rang} · {l.identifiant} · quantité{' '}
                    {l.quantite === null ? 'non précisée' : l.quantite}
                    {l.motifs?.length ? ` : ${l.motifs.join(' ; ')}` : ''}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>
    </div>
  )
}

// ── Entités-relations ─────────────────────────────────────────────────────────

function VoletEntites() {
  const { data, isFetching, refetch } = useQuery<any>({
    queryKey: ['esr-entites-apercu'],
    queryFn: () => axios.get('/api/esr/entites-relations/apercu', { params: { limite: 500 } })
      .then(r => r.data),
    enabled: false,
  })

  return (
    <div className="max-w-4xl">
      <p className="mb-4 max-w-3xl text-sm text-gray-500">
        Le catalogage passe d'une notice unique décrivant un livre à un ensemble d'entités
        reliées : l'œuvre, ses réalisations, ses éditions matérielles et les exemplaires
        détenus. La projection se fait à la lecture, sans rien changer à la base ni à la
        saisie : elle permet de produire dès aujourd'hui des données au nouveau modèle.
      </p>
      <p className="mb-5 max-w-3xl text-sm text-gray-500">
        La mesure ci-dessous est le jalon qui manque le plus souvent à une feuille de route :
        savoir, sur votre propre catalogue, combien d'éditions se regrouperaient effectivement
        sous une même œuvre.
      </p>

      <button onClick={() => refetch()} disabled={isFetching}
              className="mb-6 inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2
                         text-sm font-medium text-white hover:bg-primary/90 disabled:opacity-50">
        <Share2 size={14} /> {isFetching ? 'Projection en cours…' : 'Mesurer sur le catalogue'}
      </button>

      {data && (
        <>
          <div className="mb-4 grid gap-4 sm:grid-cols-4">
            {[['Notices examinées', data.notices_examinees], ['Œuvres', data.nb_oeuvres],
              ['Éditions', data.nb_editions], ['Œuvres à plusieurs éditions', data.regroupees]]
              .map(([libelle, valeur]) => (
              <div key={String(libelle)} className="rounded-xl border border-gray-100 bg-white p-4">
                <p className="text-xs uppercase tracking-wide text-gray-500">{libelle}</p>
                <p className="mt-1 text-2xl font-bold text-gray-900">
                  {Number(valeur ?? 0).toLocaleString('fr-FR')}
                </p>
              </div>
            ))}
          </div>
          <p className="text-sm text-gray-500">
            Mesure faite sur les {data.borne.toLocaleString('fr-FR')} premières notices valides :
            elle donne un ordre de grandeur, pas un inventaire.
          </p>
          <p className="mt-4 text-sm text-gray-500">
            L'export d'une notice en données liées est disponible à l'adresse
            <code className="mx-1 rounded bg-gray-100 px-1.5 py-0.5 text-xs">
              /api/esr/entites-relations/notice/&lt;identifiant&gt;?forme=rdf
            </code>
            pour la forme d'échange, et sans paramètre pour la forme objet.
          </p>
        </>
      )}
    </div>
  )
}

// ── Licences nationales ───────────────────────────────────────────────────────

function VoletLicences({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [rapport, setRapport] = useState<Record<number, any>>({})

  const { data, isLoading } = useQuery<any>({
    queryKey: ['esr-licences'],
    queryFn: () => axios.get('/api/esr/licences-nationales').then(r => r.data),
  })

  const signaler = useMutation({
    mutationFn: (id: number) => axios.post(`/api/esr/licences-nationales/${id}/signaler`)
      .then(r => r.data),
    onSuccess: (d, id) => {
      setRapport(v => ({ ...v, [id]: d }))
      qc.invalidateQueries({ queryKey: ['esr-licences'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const retirer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/esr/licences-nationales/${id}/signalement`)
      .then(r => r.data),
    onSuccess: (d, id) => {
      setRapport(v => ({ ...v, [id]: d }))
      qc.invalidateQueries({ queryKey: ['esr-licences'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const corpus: any[] = data?.corpus ?? []

  return (
    <div className="max-w-4xl">
      <p className="mb-5 max-w-3xl text-sm text-gray-500">
        Certains corpus sont acquis une fois pour l'ensemble de l'enseignement supérieur, et
        l'établissement y a droit sans avoir rien commandé. Le signalement crée les notices
        qui rendent ces titres trouvables, sans passer par une commande ni fabriquer de pièce
        comptable pour une dépense qui n'existe pas.
      </p>

      {isLoading && <p className="text-sm text-gray-500">Chargement…</p>}

      {!isLoading && !corpus.length && (
        <p className="text-sm text-gray-500">
          Aucun corpus n'est déclaré en licence nationale. Le mode d'acquisition se choisit
          sur la fiche du bouquet, dans les ressources électroniques.
        </p>
      )}

      <div className="space-y-4">
        {corpus.map(c => (
          <div key={c.id} className="rounded-xl border border-gray-100 bg-white p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-gray-900">{c.nom_affiche || c.nom}</p>
                <p className="mt-0.5 text-xs text-gray-500">
                  {c.nb_titres.toLocaleString('fr-FR')} titre(s) ·{' '}
                  {c.nb_signales.toLocaleString('fr-FR')} déjà au catalogue ·{' '}
                  {c.reste_a_signaler.toLocaleString('fr-FR')} à signaler
                  {c.fournisseur_nom && ` · ${c.fournisseur_nom}`}
                </p>
              </div>
              <div className="flex shrink-0 gap-3">
                <button onClick={() => { onErreur(null); signaler.mutate(c.id) }}
                        disabled={signaler.isPending || !c.reste_a_signaler}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5
                                   text-xs font-medium text-white hover:bg-primary/90 disabled:opacity-40">
                  <Users size={12} /> Signaler au catalogue
                </button>
                {!!c.nb_signales_ici && (
                  <button onClick={() => { onErreur(null); retirer.mutate(c.id) }}
                          className="inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-red-700">
                    Retirer le signalement
                  </button>
                )}
              </div>
            </div>
            {rapport[c.id] && (
              <p className="mt-3 rounded-lg bg-gray-50 px-3 py-2 text-xs text-gray-700">
                {rapport[c.id].crees !== undefined
                  ? `${rapport[c.id].crees} notice(s) créée(s). ${rapport[c.id].reste} titre(s) restant, `
                    + `par lots de ${rapport[c.id].borne} : relancer pour poursuivre.`
                  : `${rapport[c.id].supprimees} notice(s) retirée(s). `
                    + `${rapport[c.id].conservees} conservée(s), reprises par la bibliothèque `
                    + ` : enrichies ou porteuses d'un exemplaire.`}
              </p>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
