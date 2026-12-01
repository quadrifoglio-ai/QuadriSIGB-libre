import { useEffect, useId, useMemo, useState } from 'react'
import axios from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Layers, Play, RefreshCw, FlaskConical } from 'lucide-react'
import { clsx } from 'clsx'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

// ── Types ─────────────────────────────────────────────────────────────────────

type Regles = {
  actif: boolean
  titre_uniforme_prioritaire: boolean
  auteur_obligatoire: boolean
  retirer_articles_initiaux: boolean
  provenance: string
  provenances_isolees: string[]
  types_doc_exclus: string[]
}

type Reponse = {
  regles: Regles
  defauts: Regles
  modes_provenance: string[]
  provenances: { agence: string; notices: number }[]
  types_doc: string[]
  base_entites: string
}

type Tache = {
  id: number
  motif: string
  autorite_id: number | null
  libelle: string | null
  autorite_forme: string | null
  statut: string
  notices_prevues: number
  notices_traitees: number
  message: string | null
  created_at: string | null
  termine_at: string | null
}

type Exemple = {
  auteur: string
  titre_uniforme: string
  titre_propre: string
  provenance: string
  type_doc: string
}

const MOTIFS: Record<string, string> = {
  autorite: 'Autorité modifiée',
  regles_regroupement: 'Changement des règles',
  manuelle: 'Demande manuelle',
}

const STATUTS: Record<string, string> = {
  en_attente: 'En attente',
  en_cours: 'En cours',
  fait: 'Terminée',
  erreur: 'Erreur',
}

const LIBELLES_PROVENANCE: Record<string, { titre: string; explication: string }> = {
  ignoree: {
    titre: 'La provenance ne compte pas',
    explication: "Deux notices décrivant le même texte se regroupent, quelle que soit l'agence qui les a cataloguées.",
  },
  identique: {
    titre: 'Regrouper seulement à provenance identique',
    explication: "Deux notices ne se rejoignent que si elles portent la même agence de catalogage en zone 801$b. Chaque réservoir garde ses propres œuvres.",
  },
  isolees: {
    titre: 'Tenir certaines agences à l’écart',
    explication: "Les agences cochées ci-dessous ne se regroupent qu'avec elles-mêmes ; toutes les autres se regroupent entre elles.",
  },
}

const EXEMPLES_DEPART: Exemple[] = [
  { auteur: 'Saint-Exupéry, Antoine de', titre_uniforme: '', titre_propre: 'Le Petit Prince', provenance: 'BnF', type_doc: 'monographie' },
  { auteur: 'Saint-Exupéry, Antoine de', titre_uniforme: '', titre_propre: 'Petit Prince', provenance: 'Abes', type_doc: 'monographie' },
  { auteur: '', titre_uniforme: '', titre_propre: 'Revue de mathématiques', provenance: 'BnF', type_doc: 'periodique' },
]

// ── Écran ─────────────────────────────────────────────────────────────────────

export default function AdminRegroupementOeuvres() {
  const qc = useQueryClient()
  const [brouillon, setBrouillon] = useState<Regles | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  const { data, isLoading } = useQuery<Reponse>({
    queryKey: ['regroupement-regles'],
    queryFn: () => axios.get('/api/regroupement/regles').then(r => r.data),
  })

  useEffect(() => {
    if (data?.regles && !brouillon) setBrouillon({ ...data.regles })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data])

  const enregistrer = useMutation({
    mutationFn: (regles: Regles) => axios.put('/api/regroupement/regles', regles).then(r => r.data),
    onSuccess: (reponse) => {
      setMessage(reponse.message)
      setBrouillon({ ...reponse.regles })
      qc.invalidateQueries({ queryKey: ['regroupement-regles'] })
      qc.invalidateQueries({ queryKey: ['regroupement-file'] })
    },
  })

  const modifie = useMemo(() => {
    if (!data?.regles || !brouillon) return false
    return JSON.stringify(data.regles) !== JSON.stringify(brouillon)
  }, [data, brouillon])

  if (isLoading || !brouillon || !data) {
    return <div className="p-8 text-sm text-gray-400">Chargement…</div>
  }

  const set = <K extends keyof Regles>(cle: K, valeur: Regles[K]) =>
    setBrouillon(r => (r ? { ...r, [cle]: valeur } : r))

  const basculerDansListe = (cle: 'provenances_isolees' | 'types_doc_exclus', valeur: string) =>
    setBrouillon(r => {
      if (!r) return r
      const liste = r[cle].includes(valeur) ? r[cle].filter(v => v !== valeur) : [...r[cle], valeur]
      return { ...r, [cle]: liste }
    })

  return (
    <div className="p-8 max-w-3xl">
      <div className="mb-8 flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Regroupement par œuvre</h1>
          <p className="mt-1 max-w-2xl text-sm text-gray-500">
            Le catalogue public rassemble les éditions d'un même texte sous une seule entrée.
            Les règles qui décident de ce rapprochement se règlent ici. Elles s'appliquent à
            l'index de recherche et aux entités Œuvre du fichier d'autorité.
          </p>
        </div>
        <button
          onClick={() => enregistrer.mutate(brouillon)}
          disabled={!modifie || enregistrer.isPending}
          className={clsx('flex shrink-0 items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium',
            modifie ? 'bg-primary text-white hover:bg-primary/90' : 'cursor-not-allowed bg-gray-100 text-gray-400')}>
          {enregistrer.isPending ? <RefreshCw size={14} className="animate-spin" /> : <Check size={14} />}
          Enregistrer
        </button>
      </div>

      {message && (
        <div className="mb-6 rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-800">
          {message}
        </div>
      )}
      {enregistrer.isError && (
        <div className="mb-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          L'enregistrement a échoué. Vérifiez que votre compte dispose des droits d'administration générale.
        </div>
      )}

      <div className="space-y-6">

        <Bloc icone={Layers} titre="Ce qui fait une œuvre">
          <Interrupteur
            libelle="Regrouper les éditions au catalogue public"
            aide="Décoché, chaque notice s'affiche seule dans les résultats."
            actif={brouillon.actif}
            onChange={() => set('actif', !brouillon.actif)} />
          <Interrupteur
            libelle="Faire primer le titre uniforme sur le titre propre"
            aide="Le titre uniforme de la zone 500 rapproche une traduction de son original. Sans lui, c'est le titre propre de la zone 200 qui sert de point d'accès."
            actif={brouillon.titre_uniforme_prioritaire}
            onChange={() => set('titre_uniforme_prioritaire', !brouillon.titre_uniforme_prioritaire)} />
          <Interrupteur
            libelle="Exiger un auteur pour regrouper"
            aide="Règle de prudence : une notice sans point d'accès auteur reste seule plutôt que de rejoindre un groupe hasardeux."
            actif={brouillon.auteur_obligatoire}
            onChange={() => set('auteur_obligatoire', !brouillon.auteur_obligatoire)} />
          <Interrupteur
            libelle="Retirer les articles initiaux avant comparaison"
            aide="« Le Petit Prince » et « Petit Prince » deviennent alors le même titre."
            actif={brouillon.retirer_articles_initiaux}
            onChange={() => set('retirer_articles_initiaux', !brouillon.retirer_articles_initiaux)} />
        </Bloc>

        <Bloc icone={Layers} titre="Provenance des notices">
          <p className="mb-3 text-sm text-gray-500">
            La provenance est l'agence de catalogage inscrite en zone 801$b. Elle permet de décider
            si deux notices venues d'origines différentes se regroupent ou non.
          </p>
          <fieldset>
            <legend className="sr-only">Traitement de la provenance</legend>
            {data.modes_provenance.map(mode => (
              <ChoixRadio
                key={mode}
                nom="provenance"
                valeur={mode}
                choisi={brouillon.provenance === mode}
                libelle={LIBELLES_PROVENANCE[mode]?.titre ?? mode}
                aide={LIBELLES_PROVENANCE[mode]?.explication ?? ''}
                onChange={() => set('provenance', mode)} />
            ))}
          </fieldset>

          {brouillon.provenance === 'isolees' && (
            <div className="mt-4 rounded-xl border border-gray-100 bg-gray-50 p-4">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                Agences tenues à l'écart
              </p>
              {data.provenances.length === 0 ? (
                <p className="text-sm text-gray-500">
                  Aucune agence de catalogage n'a encore été rencontrée dans le catalogue.
                </p>
              ) : (
                <div className="grid gap-1.5 sm:grid-cols-2">
                  {data.provenances.map(p => (
                    <CaseACocher
                      key={p.agence}
                      libelle={`${p.agence} : ${p.notices.toLocaleString('fr-FR')} notice(s)`}
                      coche={brouillon.provenances_isolees.includes(p.agence)}
                      onChange={() => basculerDansListe('provenances_isolees', p.agence)} />
                  ))}
                </div>
              )}
            </div>
          )}
        </Bloc>

        <Bloc icone={Layers} titre="Types de document écartés du regroupement">
          <p className="mb-3 text-sm text-gray-500">
            Un état de collection ne se regroupe pas : rassembler des périodiques sous une même
            œuvre produirait une entrée unique pour des collections distinctes. Les types cochés
            restent affichés notice par notice.
          </p>
          <div className="grid gap-1.5 sm:grid-cols-3">
            {data.types_doc.map(type => (
              <CaseACocher
                key={type}
                libelle={type}
                coche={brouillon.types_doc_exclus.includes(type)}
                onChange={() => basculerDansListe('types_doc_exclus', type)} />
            ))}
          </div>
        </Bloc>

        <BancDEssai regles={brouillon} typesDoc={data.types_doc} />

        <FileDeReindexation />

        <Bloc icone={Layers} titre="Adresse des entités exposées">
          <p className="text-sm text-gray-500">
            Les entités diffusées par l'entrepôt de moissonnage portent des adresses construites
            sur cette racine :{' '}
            <code className="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-xs">{data.base_entites}</code>.
            Elle découle de l'adresse publique du portail, qui se saisit dans les paramètres
            généraux, section « Identité du réseau ».
          </p>
        </Bloc>
      </div>
    </div>
  )
}

// ── Banc d'essai ──────────────────────────────────────────────────────────────

function BancDEssai({ regles, typesDoc }: { regles: Regles; typesDoc: string[] }) {
  const uid = useId()
  const [exemples, setExemples] = useState<Exemple[]>(EXEMPLES_DEPART)
  const [resultat, setResultat] = useState<any>(null)

  const simuler = useMutation({
    mutationFn: () => axios.post('/api/regroupement/simuler', { regles, notices: exemples })
      .then(r => r.data),
    onSuccess: setResultat,
  })

  const modifier = (index: number, champ: keyof Exemple, valeur: string) =>
    setExemples(liste => liste.map((e, i) => (i === index ? { ...e, [champ]: valeur } : e)))

  const couleurs = ['bg-blue-100 text-blue-800', 'bg-violet-100 text-violet-800',
    'bg-amber-100 text-amber-800', 'bg-emerald-100 text-emerald-800']
  const clesVues: string[] = []

  return (
    <Bloc icone={FlaskConical} titre="Éprouver les règles avant de les enregistrer">
      <p className="mb-4 text-sm text-gray-500">
        Ces trois notices d'exemple sont calculées avec les règles affichées ci-dessus, sans rien
        modifier au catalogue. Les notices qui portent la même pastille se regrouperaient.
      </p>
      <div className="space-y-2">
        {exemples.map((exemple, index) => (
          <div key={index} className="grid gap-2 sm:grid-cols-5">
            <input aria-label={`Auteur de l'exemple ${index + 1}`} value={exemple.auteur}
              onChange={e => modifier(index, 'auteur', e.target.value)} placeholder="Auteur"
              className="rounded-lg border border-gray-200 px-3 py-2 text-sm" />
            <input aria-label={`Titre uniforme de l'exemple ${index + 1}`} value={exemple.titre_uniforme}
              onChange={e => modifier(index, 'titre_uniforme', e.target.value)} placeholder="Titre uniforme (500)"
              className="rounded-lg border border-gray-200 px-3 py-2 text-sm" />
            <input aria-label={`Titre propre de l'exemple ${index + 1}`} value={exemple.titre_propre}
              onChange={e => modifier(index, 'titre_propre', e.target.value)} placeholder="Titre propre (200)"
              className="rounded-lg border border-gray-200 px-3 py-2 text-sm" />
            <input aria-label={`Provenance de l'exemple ${index + 1}`} value={exemple.provenance}
              onChange={e => modifier(index, 'provenance', e.target.value)} placeholder="Agence (801$b)"
              className="rounded-lg border border-gray-200 px-3 py-2 text-sm" />
            <select aria-label={`Type de document de l'exemple ${index + 1}`} value={exemple.type_doc}
              onChange={e => modifier(index, 'type_doc', e.target.value)}
              className="rounded-lg border border-gray-200 px-3 py-2 text-sm">
              {typesDoc.map(t => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
        ))}
      </div>
      <button onClick={() => simuler.mutate()} disabled={simuler.isPending}
        className="mt-4 inline-flex items-center gap-2 rounded-lg border border-gray-200 px-4 py-2 text-sm
                   text-gray-600 hover:border-primary hover:text-primary disabled:opacity-50">
        <FlaskConical size={14} /> {simuler.isPending ? 'Calcul…' : 'Calculer les regroupements'}
      </button>

      {resultat && (
        <div className="mt-4" id={`${uid}-resultat`}>
          <ul className="space-y-1.5">
            {resultat.resultats.map((r: any, i: number) => {
              if (r.cle && !clesVues.includes(r.cle)) clesVues.push(r.cle)
              const rang = r.cle ? clesVues.indexOf(r.cle) : -1
              return (
                <li key={i} className="flex items-center gap-2 text-sm text-gray-700">
                  <span className={clsx('rounded-full px-2 py-0.5 text-xs font-medium',
                    rang >= 0 ? couleurs[rang % couleurs.length] : 'bg-gray-100 text-gray-500')}>
                    {rang >= 0 ? `Œuvre ${rang + 1}` : 'Non regroupée'}
                  </span>
                  <span>{r.titre_uniforme || r.titre_propre || '(sans titre)'}</span>
                  <span className="text-gray-400">{r.auteur ? ` : ${r.auteur}` : ' : sans auteur'}</span>
                </li>
              )
            })}
          </ul>
          <p className="mt-3 text-sm text-gray-500">
            {resultat.nb_groupes} œuvre(s) obtenue(s), {resultat.nb_isolees} notice(s) laissée(s) seule(s).
          </p>
        </div>
      )}
    </Bloc>
  )
}

// ── File de réindexation ──────────────────────────────────────────────────────

function FileDeReindexation() {
  const qc = useQueryClient()
  const { data, isFetching } = useQuery<{ taches: Tache[]; en_attente: number }>({
    queryKey: ['regroupement-file'],
    queryFn: () => axios.get('/api/regroupement/file', { params: { limite: 15 } }).then(r => r.data),
    refetchInterval: 15000,
  })

  const traiter = useMutation({
    mutationFn: () => axios.post('/api/regroupement/file/traiter').then(r => r.data),
    onSuccess: () => setTimeout(() => qc.invalidateQueries({ queryKey: ['regroupement-file'] }), 1500),
  })

  const { sorted: taches, sort, toggle } = useSort<Tache>(data?.taches ?? [], 'created_at', 'desc', {
    objet: t => t.autorite_forme || t.libelle || '',
  })

  return (
    <Bloc icone={RefreshCw} titre="Réindexations en attente">
      <p className="mb-4 text-sm text-gray-500">
        Modifier une autorité ou changer les règles ci-dessus oblige à recalculer ce que l'index de
        recherche contient. La demande est déposée ici et traitée en tâche de fond, à la minute :
        une autorité très employée porte des milliers de notices, et personne n'a à attendre devant
        son écran.
      </p>
      <div className="mb-4 flex items-center gap-3">
        <button onClick={() => traiter.mutate()} disabled={traiter.isPending}
          className="inline-flex items-center gap-2 rounded-lg border border-gray-200 px-4 py-2 text-sm
                     text-gray-600 hover:border-primary hover:text-primary disabled:opacity-50">
          <Play size={14} /> Traiter maintenant
        </button>
        <button onClick={() => qc.invalidateQueries({ queryKey: ['regroupement-file'] })}
          className="inline-flex items-center gap-2 rounded-lg border border-gray-200 px-4 py-2 text-sm
                     text-gray-600 hover:border-primary hover:text-primary">
          <RefreshCw size={14} className={isFetching ? 'animate-spin' : ''} /> Rafraîchir
        </button>
        <span className="text-sm text-gray-500">{data?.en_attente ?? 0} demande(s) en attente</span>
      </div>
      {traiter.data?.message && (
        <p className="mb-3 text-sm text-gray-600">{traiter.data.message}</p>
      )}

      {!data?.taches?.length ? (
        <p className="text-sm text-gray-500">Aucune réindexation demandée pour le moment.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Dernières demandes de réindexation</caption>
            <thead>
              <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-500">
                <SortHeader label="Motif" sortKey="motif" sort={sort} onSort={toggle} className="py-2 pr-3" />
                <SortHeader label="Objet" sortKey="objet" sort={sort} onSort={toggle} className="py-2 pr-3" />
                <SortHeader label="État" sortKey="statut" sort={sort} onSort={toggle} className="py-2 pr-3" />
                <SortHeader label="Notices" sortKey="notices_traitees" sort={sort} onSort={toggle} className="py-2 pr-3" />
                <SortHeader label="Demandée le" sortKey="created_at" sort={sort} onSort={toggle} className="py-2" />
              </tr>
            </thead>
            <tbody>
              {taches.map(t => (
                <tr key={t.id} className="border-b border-gray-50">
                  <td className="py-2 pr-3 text-gray-700">{MOTIFS[t.motif] ?? t.motif}</td>
                  <td className="py-2 pr-3 text-gray-500">{t.autorite_forme || t.libelle || ''}</td>
                  <td className="py-2 pr-3">
                    <span className={clsx('rounded-full px-2 py-0.5 text-xs font-medium',
                      t.statut === 'fait' ? 'bg-green-50 text-green-700' :
                      t.statut === 'erreur' ? 'bg-red-50 text-red-700' :
                      t.statut === 'en_cours' ? 'bg-blue-50 text-blue-700' : 'bg-gray-100 text-gray-600')}>
                      {STATUTS[t.statut] ?? t.statut}
                    </span>
                  </td>
                  <td className="py-2 pr-3 text-gray-500">
                    {t.notices_traitees}{t.notices_prevues ? ` / ${t.notices_prevues}` : ''}
                  </td>
                  <td className="py-2 text-gray-400">{t.created_at ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Bloc>
  )
}

// ── Briques d'interface ───────────────────────────────────────────────────────

function Bloc({ icone: Icone, titre, children }:
  { icone: any; titre: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl bg-white p-6 shadow-card">
      <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-gray-800">
        <Icone size={15} className="text-primary" /> {titre}
      </h2>
      {children}
    </section>
  )
}

function Interrupteur({ libelle, aide, actif, onChange }:
  { libelle: string; aide: string; actif: boolean; onChange: () => void }) {
  const uid = useId()
  return (
    <div className="flex items-start justify-between gap-4 border-b border-gray-50 py-3 last:border-0">
      <label htmlFor={uid} className="flex-1 cursor-pointer">
        <span className="block text-sm font-medium text-gray-700">{libelle}</span>
        <span className="mt-0.5 block text-xs text-gray-500">{aide}</span>
      </label>
      <button id={uid} type="button" role="switch" aria-checked={actif} onClick={onChange}
        className={clsx('mt-1 h-6 w-11 shrink-0 rounded-full transition-colors',
          actif ? 'bg-primary' : 'bg-gray-200')}>
        <span className={clsx('block h-5 w-5 rounded-full bg-white transition-transform',
          actif ? 'translate-x-5' : 'translate-x-0.5')} />
      </button>
    </div>
  )
}

function ChoixRadio({ nom, valeur, choisi, libelle, aide, onChange }:
  { nom: string; valeur: string; choisi: boolean; libelle: string; aide: string; onChange: () => void }) {
  const uid = useId()
  return (
    <div className="flex items-start gap-3 border-b border-gray-50 py-3 last:border-0">
      <input id={uid} type="radio" name={nom} value={valeur} checked={choisi} onChange={onChange}
        className="mt-1 h-4 w-4 accent-primary" />
      <label htmlFor={uid} className="cursor-pointer">
        <span className="block text-sm font-medium text-gray-700">{libelle}</span>
        <span className="mt-0.5 block text-xs text-gray-500">{aide}</span>
      </label>
    </div>
  )
}

function CaseACocher({ libelle, coche, onChange }:
  { libelle: string; coche: boolean; onChange: () => void }) {
  const uid = useId()
  return (
    <div className="flex items-center gap-2">
      <input id={uid} type="checkbox" checked={coche} onChange={onChange}
        className="h-4 w-4 accent-primary" />
      <label htmlFor={uid} className="cursor-pointer text-sm text-gray-700">{libelle}</label>
    </div>
  )
}
