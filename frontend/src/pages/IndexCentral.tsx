import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  AlertTriangle, Bell, Check, Database, Play, RefreshCw, RotateCcw, Search, Send, Trash2, X,
} from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { dateFr } from '../lib/format'

// Écran d'administration de l'index central de découverte.
//
// Cinq volets, un par usage : l'état de l'index et de ses chantiers, la conduite
// des ingestions, une recherche d'essai qui interroge exactement l'adresse que le
// lecteur interroge afin de vérifier ce qu'il verra sans quitter l'écran,
// l'enrichissement d'une référence par les données de l'établissement, et le
// suivi des veilles que les lecteurs ont enregistrées.
//
// L'ingestion est volontairement conduite par lots courts plutôt que lancée en
// une fois : chaque chantier garde son point de reprise, on relance autant de
// fois qu'il le faut, et une interruption ne perd rien. C'est ce qui permet de
// bâtir un index de plusieurs centaines de millions de références sans jamais
// dépendre d'un traitement qui devrait aller au bout du premier coup.

type Onglet = 'etat' | 'ingestion' | 'essai' | 'enrichissement' | 'veilles'

const ONGLETS: { cle: Onglet; label: string }[] = [
  { cle: 'etat', label: "État de l'index" },
  { cle: 'ingestion', label: 'Chantiers d’ingestion' },
  { cle: 'essai', label: 'Recherche d’essai' },
  { cle: 'enrichissement', label: 'Enrichissement local' },
  { cle: 'veilles', label: 'Veilles des lecteurs' },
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

function Message({ texte }: { texte: string | null }) {
  if (!texte) return null
  return (
    <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-green-200 bg-green-50 px-4 py-3">
      <Check size={15} className="mt-0.5 shrink-0 text-green-600" />
      <span className="text-sm text-green-800">{texte}</span>
    </div>
  )
}

export default function IndexCentral() {
  const [onglet, setOnglet] = useState<Onglet>('etat')
  const [erreur, setErreur] = useState<string | null>(null)

  return (
    <div className="p-8">
      <div className="mb-1 flex items-center gap-3">
        <Database size={20} className="text-primary" />
        <h1 className="text-2xl font-bold text-gray-900">Index central de découverte</h1>
      </div>
      <p className="mb-6 max-w-3xl text-sm text-gray-500">
        Constituer et tenir à jour l'index des références savantes que les lecteurs interrogent
        depuis le catalogue public. L'index dit ce qui existe ; ce à quoi la bibliothèque donne
        accès est calculé à partir des bouquets décrits dans les ressources électroniques.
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

      {onglet === 'etat' && <VoletEtat onErreur={setErreur} />}
      {onglet === 'ingestion' && <VoletIngestion onErreur={setErreur} />}
      {onglet === 'essai' && <VoletEssai onErreur={setErreur} />}
      {onglet === 'enrichissement' && <VoletEnrichissement onErreur={setErreur} />}
      {onglet === 'veilles' && <VoletVeilles onErreur={setErreur} />}
    </div>
  )
}

// ── État de l'index ───────────────────────────────────────────────────────────

function useEtat() {
  return useQuery<any>({
    queryKey: ['index-central-etat'],
    queryFn: () => axios.get('/api/index-central/etat').then(r => r.data),
  })
}

function ChoixDuMoteur({ actif, onErreur, onMessage }: {
  actif?: string
  onErreur: (m: string | null) => void
  onMessage: (m: string | null) => void
}) {
  const qc = useQueryClient()
  const [confirmation, setConfirmation] = useState<string | null>(null)

  const { data } = useQuery({
    queryKey: ['index-central-moteurs'],
    queryFn: () => axios.get('/api/index-central/moteurs').then(r => r.data),
  })

  const choisir = useMutation({
    mutationFn: (moteur: string) =>
      axios.put('/api/index-central/moteur', { moteur }).then(r => r.data),
    onSuccess: (r: any) => {
      setConfirmation(null)
      onMessage(r?.message ?? 'Moteur retenu.')
      qc.invalidateQueries({ queryKey: ['index-central-etat'] })
      qc.invalidateQueries({ queryKey: ['index-central-moteurs'] })
    },
    onError: (e: any) => { setConfirmation(null); onErreur(messageErreur(e)) },
  })

  const moteurs: any[] = data?.moteurs ?? []
  if (!moteurs.length) return null

  return (
    <div className="mb-6">
      <h2 className="mb-2 text-sm font-semibold text-gray-800">Moteur d'indexation</h2>
      <p className="mb-3 text-sm text-gray-600">
        Chaque moteur tient son propre index. Après un changement, créez l'index puis
        relancez les chantiers d'ingestion : les points de reprise sont conservés et
        l'ingestion reprend où elle en était.
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        {moteurs.map((m: any) => {
          const retenu = m.cle === (actif ?? data?.actif)
          return (
            <div
              key={m.cle}
              className={`rounded-xl border p-4 ${retenu ? 'border-gray-900 bg-white' : 'border-gray-100 bg-white'}`}
            >
              <div className="flex items-center justify-between">
                <p className="font-semibold text-gray-900">{m.libelle}</p>
                {retenu && (
                  <span className="rounded-full bg-gray-900 px-2 py-0.5 text-xs font-medium text-white">
                    Moteur actif
                  </span>
                )}
              </div>
              <p className="mt-2 text-sm text-gray-600">{m.resume}</p>
              <p className="mt-2 text-xs text-gray-500">{m.conseil}</p>
              {!retenu && (
                confirmation === m.cle ? (
                  <div className="mt-3 flex items-center gap-2">
                    <button
                      onClick={() => choisir.mutate(m.cle)}
                      disabled={choisir.isPending}
                      className="rounded-lg bg-gray-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
                    >
                      Confirmer le passage à {m.libelle}
                    </button>
                    <button
                      onClick={() => setConfirmation(null)}
                      className="rounded-lg border border-gray-200 px-3 py-1.5 text-sm text-gray-700"
                    >
                      Annuler
                    </button>
                  </div>
                ) : (
                  <button
                    onClick={() => setConfirmation(m.cle)}
                    className="mt-3 rounded-lg border border-gray-200 px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50"
                  >
                    Retenir ce moteur
                  </button>
                )
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function VoletEtat({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const { data, isLoading } = useEtat()
  const [message, setMessage] = useState<string | null>(null)
  const [confirmationVidage, setConfirmationVidage] = useState(false)

  const configurer = useMutation({
    mutationFn: () => axios.post('/api/index-central/configurer').then(r => r.data),
    onSuccess: () => {
      setMessage("L'index est créé et ses réglages sont appliqués sur le moteur.")
      qc.invalidateQueries({ queryKey: ['index-central-etat'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const vider = useMutation({
    mutationFn: () => axios.post('/api/index-central/vider').then(r => r.data),
    onSuccess: () => {
      setConfirmationVidage(false)
      setMessage('Index vidé. Les points de reprise sont effacés : la prochaine ingestion repart du début.')
      qc.invalidateQueries({ queryKey: ['index-central-etat'] })
    },
    onError: (e: any) => { setConfirmationVidage(false); onErreur(messageErreur(e)) },
  })

  if (isLoading) return <p className="text-sm text-gray-500">Chargement…</p>

  const documents: number = data?.documents ?? 0
  const chantiers: any[] = data?.chantiers ?? []

  return (
    <div className="max-w-4xl">
      <Message texte={message} />

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-gray-100 bg-white p-4">
          <p className="text-xs uppercase tracking-wide text-gray-500">Références indexées</p>
          <p className="mt-1 text-2xl font-bold text-gray-900">{documents.toLocaleString('fr-FR')}</p>
        </div>
        <div className="rounded-xl border border-gray-100 bg-white p-4">
          <p className="text-xs uppercase tracking-wide text-gray-500">Moteur d'indexation</p>
          <p className="mt-1 text-2xl font-bold text-gray-900">{data?.moteur ?? ''}</p>
        </div>
        <div className="rounded-xl border border-gray-100 bg-white p-4">
          <p className="text-xs uppercase tracking-wide text-gray-500">Chantiers ouverts</p>
          <p className="mt-1 text-2xl font-bold text-gray-900">{chantiers.length}</p>
        </div>
      </div>

      <ChoixDuMoteur actif={data?.moteur} onErreur={onErreur} onMessage={setMessage} />

      <h2 className="mb-2 text-sm font-semibold text-gray-800">Facettes proposées au lecteur</h2>
      <div className="mb-6 flex flex-wrap gap-1.5">
        {(data?.facettes ?? []).map((f: string) => (
          <span key={f} className="rounded-full bg-gray-100 px-2.5 py-0.5 text-xs text-gray-600">{f}</span>
        ))}
      </div>

      <h2 className="mb-2 text-sm font-semibold text-gray-800">Entretien de l'index</h2>
      <div className="flex flex-wrap gap-3">
        <button onClick={() => { onErreur(null); setMessage(null); configurer.mutate() }}
                disabled={configurer.isPending}
                className="inline-flex items-center gap-2 rounded-xl border border-gray-200 px-4 py-2 text-sm
                           font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50">
          <RefreshCw size={14} /> Créer ou vérifier l'index
        </button>
        <button onClick={() => { onErreur(null); setMessage(null); setConfirmationVidage(true) }}
                className="inline-flex items-center gap-2 rounded-xl border border-red-200 px-4 py-2 text-sm
                           font-medium text-red-700 hover:bg-red-50">
          <Trash2 size={14} /> Vider l'index
        </button>
      </div>
      <p className="mt-2 max-w-2xl text-xs text-gray-500">
        Créer ou vérifier l'index est sans effet s'il existe déjà : l'opération se contente
        d'appliquer les réglages de recherche et de facettes attendus par l'application.
      </p>

      {confirmationVidage && (
        <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4">
          <p className="text-sm text-red-800">
            Vider l'index supprime les {documents.toLocaleString('fr-FR')} références indexées
            et efface les points de reprise. Les bouquets, les abonnements et le catalogue ne
            sont pas touchés ; l'index se reconstitue par une nouvelle ingestion.
          </p>
          <div className="mt-3 flex gap-2">
            <button onClick={() => vider.mutate()} disabled={vider.isPending}
                    className="rounded-lg bg-red-600 px-4 py-1.5 text-sm font-medium text-white
                               hover:bg-red-700 disabled:opacity-50">
              {vider.isPending ? 'Suppression…' : 'Confirmer le vidage'}
            </button>
            <button onClick={() => setConfirmationVidage(false)}
                    className="rounded-lg border border-gray-200 bg-white px-4 py-1.5 text-sm text-gray-700">
              Annuler
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

// ── Chantiers d'ingestion ─────────────────────────────────────────────────────

function VoletIngestion({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const { data } = useEtat()
  const [chantier, setChantier] = useState('general')
  const [source, setSource] = useState('openalex')
  const [filtre, setFiltre] = useState('')
  const [lots, setLots] = useState(5)
  const [parLot, setParLot] = useState(200)
  const [courriel, setCourriel] = useState('')
  const [rapport, setRapport] = useState<any>(null)

  // Le vocabulaire des sources vient du serveur : les libellés, les poids et les
  // exemples de filtre y sont déjà écrits, et les recopier ici les ferait diverger
  // au premier ajout de source.
  const { data: catalogue } = useQuery({
    queryKey: ['index-central-sources'],
    queryFn: () => axios.get('/api/index-central/sources').then(r => r.data),
  })
  const sources: any[] = catalogue?.sources ?? []
  const retenue = sources.find(s => s.cle === source)
  const toutes = source === 'toutes'

  const ingerer = useMutation({
    mutationFn: () => axios.post('/api/index-central/ingerer',
      { chantier, source, filtre: toutes ? '' : filtre, lots, par_lot: parLot, courriel })
      .then(r => r.data),
    onSuccess: d => {
      setRapport(d)
      qc.invalidateQueries({ queryKey: ['index-central-etat'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const reprendre = useMutation({
    mutationFn: (c: any) => axios.post(
      `/api/index-central/chantiers/${encodeURIComponent(c.perimetre ?? c.chantier)}/reprendre-a-zero`,
      null, { params: { source: c.source ?? '' } }).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['index-central-etat'] }),
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const chantiers: any[] = data?.chantiers ?? []
  const { sorted: chantiersTries, sort, toggle } = useSort<any>(chantiers)

  return (
    <div className="max-w-4xl">
      <div className="mb-8 rounded-xl border border-gray-100 bg-white p-5">
        <h2 className="mb-1 text-sm font-semibold text-gray-800">Lancer une ingestion</h2>
        <p className="mb-4 text-xs text-gray-500">
          Chaque lancement reprend le chantier là où il s'était arrêté. Il n'y a donc pas de
          traitement à mener d'une traite : on relance autant de fois qu'il le faut, et une
          interruption ne fait rien perdre. Chaque source garde son propre point de reprise.
        </p>

        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">Chantier</span>
            <input value={chantier} onChange={e => setChantier(e.target.value)} maxLength={64}
                   className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                              focus:border-primary focus:outline-none" />
            <span className="mt-1 block text-xs text-gray-400">
              Un point de reprise par chantier : séparer par discipline permet de conduire
              plusieurs constitutions en parallèle.
            </span>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">Source moissonnée</span>
            <select value={source}
                    onChange={e => { setSource(e.target.value); setFiltre('') }}
                    className="w-full rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm
                               focus:border-primary focus:outline-none">
              {sources.map(s => (
                <option key={s.cle} value={s.cle}>{s.libelle}</option>
              ))}
              <option value="toutes">Les cinq sources, l'une après l'autre</option>
            </select>
            <span className="mt-1 block text-xs text-gray-400">
              {toutes
                ? "Les cinq sources avancent chacune à son rythme. Une publication décrite par plusieurs d'entre elles donne une seule référence, enrichie."
                : retenue?.note ?? 'Chargement du catalogue des sources…'}
            </span>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">Filtre de la source</span>
            <input value={filtre} onChange={e => setFiltre(e.target.value)} maxLength={500}
                   disabled={toutes}
                   placeholder={retenue?.filtre_exemple ?? ''}
                   className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                              focus:border-primary focus:outline-none disabled:bg-gray-50" />
            <span className="mt-1 block text-xs text-gray-400">
              {toutes
                ? "Les cinq interfaces ont chacune leur syntaxe : lancez une source à la fois pour poser un filtre."
                : "Laissé vide, le chantier ingère sans restriction. La syntaxe est celle de la source retenue."}
            </span>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">Nombre de lots</span>
            <input type="number" min={1} max={200} value={lots}
                   onChange={e => setLots(Number(e.target.value))}
                   className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                              focus:border-primary focus:outline-none" />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">Références par lot</span>
            <input type="number" min={10} max={200} value={parLot}
                   onChange={e => setParLot(Number(e.target.value))}
                   className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                              focus:border-primary focus:outline-none" />
            <span className="mt-1 block text-xs text-gray-400">
              Chaque source ramène cette valeur dans ses propres bornes
              {retenue?.par_lot_conseille ? ` : ${retenue.par_lot_conseille} pour celle-ci` : ''}.
            </span>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-gray-600">
              Adresse annoncée à la source
            </span>
            <input value={courriel} onChange={e => setCourriel(e.target.value)} maxLength={120}
                   placeholder="bibliotheque@exemple.fr"
                   className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                              focus:border-primary focus:outline-none" />
            <span className="mt-1 block text-xs text-gray-400">
              La source ouvre une file d'attente plus rapide aux clients qui s'identifient.
              L'adresse n'est transmise qu'à elle.
            </span>
          </label>
        </div>

        <button onClick={() => { onErreur(null); setRapport(null); ingerer.mutate() }}
                disabled={ingerer.isPending}
                className="mt-4 inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2 text-sm
                           font-medium text-white hover:bg-primary/90 disabled:opacity-50">
          <Play size={14} /> {ingerer.isPending ? 'Ingestion en cours…' : 'Lancer l’ingestion'}
        </button>

        {rapport && (
          <div className="mt-4 rounded-lg bg-gray-50 px-4 py-3 text-sm text-gray-700">
            <strong>{(rapport.ingerees ?? 0).toLocaleString('fr-FR')}</strong> référence(s) ajoutée(s)
            au chantier « {rapport.chantier} »
            {rapport.rapprochees
              ? `, dont ${rapport.rapprochees} rattachée(s) à une référence déjà indexée par une autre source`
              : ''}
            {rapport.ecartees ? `, ${rapport.ecartees} écartée(s) faute de titre exploitable` : ''}.
            {rapport.termine
              ? " La source est épuisée pour ce chantier : il n'y a plus rien à reprendre."
              : ' Relancer pour poursuivre à partir du point de reprise.'}
            {rapport.note && <span className="mt-2 block text-gray-600">{rapport.note}</span>}
            {rapport.erreur && (
              <span className="mt-2 block text-amber-700">
                La source a cessé de répondre : {rapport.erreur} Le point de reprise atteint
                est conservé, rien n'est perdu.
              </span>
            )}
            {Array.isArray(rapport.par_source) && (
              <ul className="mt-2 space-y-0.5 text-xs text-gray-600">
                {rapport.par_source.map((s: any) => (
                  <li key={s.source}>
                    {s.libelle_source} : {(s.ingerees ?? 0).toLocaleString('fr-FR')} référence(s)
                    {s.termine ? ', source épuisée' : ', reprise possible'}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>

      <h2 className="mb-2 text-sm font-semibold text-gray-800">Chantiers</h2>
      {!chantiers.length && (
        <p className="text-sm text-gray-500">
          Aucun chantier n'a encore été ouvert. Le premier lancement en crée un.
        </p>
      )}
      {!!chantiers.length && (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-500">
              <SortHeader label="Chantier" sortKey="perimetre" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="Source" sortKey="libelle_source" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="Références ingérées" sortKey="ingerees" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="État" sortKey="termine" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <th className="py-2" />
            </tr>
          </thead>
          <tbody>
            {chantiersTries.map(c => (
              <tr key={c.chantier} className="border-b border-gray-50">
                <td className="py-2.5 font-medium text-gray-900">{c.perimetre ?? c.chantier}</td>
                <td className="py-2.5 text-gray-600">{c.libelle_source ?? ''}</td>
                <td className="py-2.5 text-gray-600">{(c.ingerees ?? 0).toLocaleString('fr-FR')}</td>
                <td className="py-2.5">
                  <span className={clsx('rounded-full px-2 py-0.5 text-xs font-medium',
                    c.termine ? 'bg-green-50 text-green-700' : 'bg-amber-50 text-amber-700')}>
                    {c.termine ? 'Source épuisée' : 'Reprise possible'}
                  </span>
                </td>
                <td className="py-2.5 text-right">
                  <button onClick={() => { onErreur(null); reprendre.mutate(c) }}
                          className="inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-primary">
                    <RotateCcw size={12} /> Repartir du début
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="mt-2 max-w-2xl text-xs text-gray-500">
        Repartir du début efface le point de reprise sans supprimer les références déjà indexées :
        celles qui seront revues seront simplement mises à jour.
      </p>
    </div>
  )
}

// ── Recherche d'essai ─────────────────────────────────────────────────────────

function VoletEssai({ onErreur }: { onErreur: (m: string | null) => void }) {
  const [saisie, setSaisie] = useState('')
  const [requete, setRequete] = useState('')
  const [accessibleSeulement, setAccessibleSeulement] = useState(false)

  const { data, isFetching } = useQuery<any>({
    queryKey: ['index-central-essai', requete, accessibleSeulement],
    queryFn: () => axios.get('/api/public/index-central/recherche', {
      params: { q: requete, par_page: 10, accessible_seulement: accessibleSeulement || undefined },
    }).then(r => r.data),
    enabled: requete.length > 0,
    retry: false,
  })

  return (
    <div className="max-w-4xl">
      <p className="mb-4 max-w-2xl text-sm text-gray-500">
        Cette recherche interroge l'adresse publique, celle-là même qu'utilise le catalogue.
        Ce qui s'affiche ici est donc exactement ce que verra un lecteur, accès compris.
      </p>

      <form onSubmit={e => { e.preventDefault(); onErreur(null); setRequete(saisie) }} className="mb-5 flex gap-2">
        <div className="relative flex-1">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={saisie} onChange={e => setSaisie(e.target.value)}
                 aria-label="Termes de la recherche d'essai"
                 placeholder="Titre, auteur, sujet, mots du résumé…"
                 className="w-full rounded-xl border border-gray-200 py-2.5 pl-10 pr-3 text-sm
                            focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary" />
        </div>
        <button type="submit"
                className="rounded-xl bg-primary px-5 py-2.5 text-sm font-medium text-white hover:bg-primary/90">
          Rechercher
        </button>
      </form>

      <label className="mb-5 inline-flex items-center gap-2 text-sm text-gray-600">
        <input type="checkbox" checked={accessibleSeulement}
               onChange={e => setAccessibleSeulement(e.target.checked)}
               className="rounded border-gray-300 text-primary focus:ring-primary" />
        Seulement les références accessibles par nos abonnements
      </label>

      {isFetching && <p className="text-sm text-gray-500">Recherche en cours…</p>}

      {data && !isFetching && (
        <>
          <p className="mb-3 text-sm text-gray-500">
            {(data.total ?? 0).toLocaleString('fr-FR')} référence(s)
            {data.duree_ms != null && <span className="text-gray-400"> · {data.duree_ms} ms</span>}
            {data.moteur && <span className="text-gray-400"> · moteur {data.moteur}</span>}
          </p>
          <ul className="divide-y divide-gray-100">
            {(data.resultats ?? []).map((r: any) => (
              <li key={r.id} className="py-3">
                <p className="text-sm font-medium text-gray-900">{r.titre}</p>
                <p className="mt-0.5 text-xs text-gray-500">
                  {[r.auteurs?.slice(0, 3).join(', '), r.revue, r.annee].filter(Boolean).join(' · ')}
                </p>
                <p className="mt-1 text-xs">
                  {r.accessible
                    ? <span className="font-medium text-green-700">Accessible par nos abonnements</span>
                    : <span className="text-gray-500">Hors de nos abonnements</span>}
                  {!!r.acces?.length && (
                    <span className="text-gray-400"> · {r.acces.map((a: any) => a.bouquet).filter(Boolean).join(', ')}</span>
                  )}
                </p>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}

// ── Enrichissement local ──────────────────────────────────────────────────────

// Les données locales survivent aux réingestions : elles sont écrites avec la
// source « local », de poids maximal, et une nouvelle moisson de la source
// d'origine ne les écrase donc jamais. C'est ce qui rend l'enrichissement utile :
// une correction faite ici tient dans le temps.

const CHAMPS_ENRICHISSABLES: { cle: string; label: string; aide: string; multiligne?: boolean }[] = [
  { cle: 'note_locale', label: 'Note de la bibliothèque', multiligne: true,
    aide: "Affichée au lecteur sous la référence, et cherchée avec un poids fort." },
  { cle: 'titre', label: 'Titre', aide: 'Corrige un titre tronqué ou mal encodé par la source.' },
  { cle: 'resume', label: 'Résumé', multiligne: true,
    aide: "Comble un résumé absent, fréquent sur les publications sous licence." },
  { cle: 'revue', label: 'Revue', aide: "Nom de la revue tel qu'il doit apparaître." },
  { cle: 'editeur', label: 'Éditeur', aide: 'Sert de facette : une graphie unique évite les doublons.' },
  { cle: 'sujets', label: 'Sujets', aide: 'Séparés par des virgules. Sert de facette.' },
]

function VoletEnrichissement({ onErreur }: { onErreur: (m: string | null) => void }) {
  const [saisie, setSaisie] = useState('')
  const [requete, setRequete] = useState('')
  const [choisie, setChoisie] = useState<any>(null)
  const [champs, setChamps] = useState<Record<string, string>>({})
  const [message, setMessage] = useState<string | null>(null)

  const { data, isFetching } = useQuery<any>({
    queryKey: ['index-central-enrichir-recherche', requete],
    queryFn: () => axios.get('/api/public/index-central/recherche',
      { params: { q: requete, par_page: 10 } }).then(r => r.data),
    enabled: requete.length > 0,
    retry: false,
  })

  const ouvrir = (reference: any) => {
    setChoisie(reference)
    setMessage(null)
    onErreur(null)
    setChamps(Object.fromEntries(CHAMPS_ENRICHISSABLES.map(c => [
      c.cle,
      Array.isArray(reference[c.cle]) ? reference[c.cle].join(', ') : (reference[c.cle] ?? ''),
    ])))
  }

  const enregistrer = useMutation({
    mutationFn: () => {
      // Seuls les champs réellement modifiés partent : envoyer l'existant à
      // l'identique inscrirait la source « local » sur des valeurs que la
      // bibliothèque n'a pas voulues, et figerait les mises à jour ultérieures.
      const modifies: Record<string, any> = {}
      for (const c of CHAMPS_ENRICHISSABLES) {
        const avant = Array.isArray(choisie[c.cle]) ? choisie[c.cle].join(', ') : (choisie[c.cle] ?? '')
        const apres = (champs[c.cle] ?? '').trim()
        if (apres === String(avant).trim()) continue
        modifies[c.cle] = c.cle === 'sujets'
          ? apres.split(',').map(s => s.trim()).filter(Boolean)
          : apres
      }
      if (!Object.keys(modifies).length) {
        return Promise.reject({ response: { data: { detail: "Aucun champ n'a été modifié." } } })
      }
      return axios.put(`/api/index-central/reference/${encodeURIComponent(choisie.id)}`,
        { champs: modifies }).then(r => r.data)
    },
    onSuccess: d => {
      setChoisie(d)
      setMessage('Enrichissement enregistré. Il survivra aux prochaines ingestions de la source.')
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  return (
    <div className="max-w-4xl">
      <p className="mb-4 max-w-2xl text-sm text-gray-500">
        Corriger ou compléter une référence de l'index avec les données de l'établissement.
        Ces valeurs sont écrites avec la source « local », de poids maximal : une nouvelle
        moisson de la source d'origine ne les écrase pas.
      </p>

      <form onSubmit={e => { e.preventDefault(); onErreur(null); setChoisie(null); setRequete(saisie) }}
            className="mb-5 flex gap-2">
        <div className="relative flex-1">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={saisie} onChange={e => setSaisie(e.target.value)}
                 aria-label="Chercher la référence à enrichir"
                 placeholder="Titre, auteur, identifiant d'objet numérique…"
                 className="w-full rounded-xl border border-gray-200 py-2.5 pl-10 pr-3 text-sm
                            focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary" />
        </div>
        <button type="submit"
                className="rounded-xl bg-primary px-5 py-2.5 text-sm font-medium text-white hover:bg-primary/90">
          Chercher
        </button>
      </form>

      {isFetching && <p className="text-sm text-gray-500">Recherche en cours…</p>}

      {!choisie && data && !isFetching && (
        <ul className="divide-y divide-gray-100">
          {(data.resultats ?? []).map((r: any) => (
            <li key={r.id} className="flex items-start justify-between gap-4 py-3">
              <div>
                <p className="text-sm font-medium text-gray-900">{r.titre}</p>
                <p className="mt-0.5 text-xs text-gray-500">
                  {[r.auteurs?.slice(0, 3).join(', '), r.revue, r.annee].filter(Boolean).join(' · ')}
                </p>
              </div>
              <button onClick={() => ouvrir(r)}
                      className="shrink-0 rounded-lg border border-gray-200 px-3 py-1.5 text-xs
                                 font-medium text-gray-700 hover:bg-gray-50">
                Enrichir
              </button>
            </li>
          ))}
          {!(data.resultats ?? []).length && (
            <li className="py-3 text-sm text-gray-500">Aucune référence ne correspond.</li>
          )}
        </ul>
      )}

      {choisie && (
        <div className="rounded-xl border border-gray-100 bg-white p-5">
          <div className="mb-4 flex items-start justify-between gap-4">
            <div>
              <p className="text-sm font-semibold text-gray-900">{choisie.titre}</p>
              <p className="mt-0.5 text-xs text-gray-500">
                Identifiant pérenne {choisie.id}
                {choisie.doi && ` · doi ${choisie.doi}`}
                {choisie.sources?.length ? ` · sources : ${choisie.sources.join(', ')}` : ''}
              </p>
            </div>
            <button onClick={() => { setChoisie(null); setMessage(null) }}
                    className="shrink-0 text-xs text-gray-500 underline hover:text-gray-700">
              Choisir une autre référence
            </button>
          </div>

          <Message texte={message} />

          <div className="grid gap-4">
            {CHAMPS_ENRICHISSABLES.map(c => (
              <label key={c.cle} className="block">
                <span className="mb-1 block text-xs font-medium text-gray-600">{c.label}</span>
                {c.multiligne ? (
                  <textarea value={champs[c.cle] ?? ''} rows={3}
                            onChange={e => setChamps(v => ({ ...v, [c.cle]: e.target.value }))}
                            className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                                       focus:border-primary focus:outline-none" />
                ) : (
                  <input value={champs[c.cle] ?? ''}
                         onChange={e => setChamps(v => ({ ...v, [c.cle]: e.target.value }))}
                         className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm
                                    focus:border-primary focus:outline-none" />
                )}
                <span className="mt-1 block text-xs text-gray-400">{c.aide}</span>
              </label>
            ))}
          </div>

          <button onClick={() => { onErreur(null); setMessage(null); enregistrer.mutate() }}
                  disabled={enregistrer.isPending}
                  className="mt-4 inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2 text-sm
                             font-medium text-white hover:bg-primary/90 disabled:opacity-50">
            <Check size={14} /> {enregistrer.isPending ? 'Enregistrement…' : "Enregistrer l'enrichissement"}
          </button>
        </div>
      )}
    </div>
  )
}

// ── Veilles des lecteurs ──────────────────────────────────────────────────────

// Un lecteur enregistre une recherche depuis le catalogue public et reçoit un
// message quand de nouvelles références y répondent. Ce volet sert à voir ce qui
// est surveillé, à déclencher un passage sans attendre l'échéance, et à retirer
// une veille devenue sans objet.
//
// Un envoi vide n'est jamais expédié : une veille sans nouveauté reste en attente
// et sa date d'envoi n'avance pas, de sorte qu'une semaine creuse se reporte sur
// la suivante au lieu de se perdre.

function VoletVeilles({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [rapport, setRapport] = useState<any>(null)

  const { data, isLoading } = useQuery<any>({
    queryKey: ['index-central-veilles'],
    queryFn: () => axios.get('/api/index-central/veilles').then(r => r.data),
  })

  const executer = useMutation({
    mutationFn: (veilleId?: number) => axios.post('/api/index-central/veilles/executer',
      null, { params: veilleId ? { veille_id: veilleId } : {} }).then(r => r.data),
    onSuccess: d => { setRapport(d); qc.invalidateQueries({ queryKey: ['index-central-veilles'] }) },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/index-central/veilles/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['index-central-veilles'] }),
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const veilles: any[] = data?.veilles ?? []
  const { sorted: veillesTriees, sort, toggle } = useSort<any>(veilles)

  if (isLoading) return <p className="text-sm text-gray-500">Chargement…</p>

  const actives = veilles.filter(v => v.actif).length

  return (
    <div className="max-w-4xl">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-500">
          {veilles.length === 0 ? "Aucun lecteur n'a encore enregistré de veille."
            : `${veilles.length} veille${veilles.length > 1 ? 's' : ''}, dont ${actives} active${actives > 1 ? 's' : ''}.`}
        </p>
        <button onClick={() => { onErreur(null); setRapport(null); executer.mutate(undefined) }}
                disabled={executer.isPending}
                className="inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-2 text-sm
                           font-medium text-white hover:bg-primary/90 disabled:opacity-50">
          <Play size={14} /> {executer.isPending ? 'Passage en cours…' : 'Passer les veilles dues'}
        </button>
      </div>

      {rapport && (
        <div className="mb-5 rounded-xl bg-gray-50 px-4 py-3 text-sm text-gray-700">
          <p className="font-medium">
            {rapport.envoyees} message{rapport.envoyees > 1 ? 's' : ''} envoyé{rapport.envoyees > 1 ? 's' : ''}
            {' '}le {rapport.date}.
          </p>
          <ul className="mt-1 space-y-0.5 text-xs text-gray-600">
            {(rapport.veilles ?? []).map((r: any) => (
              <li key={r.veille}>
                {r.libelle} : {r.nouveautes} nouveauté{r.nouveautes > 1 ? 's' : ''}
                {r.envoye ? ', message envoyé'
                  : r.erreur ? ` : envoi impossible (${r.erreur})`
                  : ", rien à signaler, l'échéance est reportée"}
              </li>
            ))}
            {!(rapport.veilles ?? []).length && <li>Aucune veille n'était due.</li>}
          </ul>
        </div>
      )}

      {!!veilles.length && (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-500">
              <SortHeader label="Veille" sortKey="libelle" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="Destinataire" sortKey="courriel" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="Cadence" sortKey="frequence" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="Dernier envoi" sortKey="dernier_envoi" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <th className="py-2" />
            </tr>
          </thead>
          <tbody>
            {veillesTriees.map(v => (
              <tr key={v.id} className="border-b border-gray-50">
                <td className="py-2.5">
                  <span className="font-medium text-gray-900">{v.libelle}</span>
                  <span className="mt-0.5 block text-xs text-gray-500">
                    {v.requete ? `« ${v.requete} »` : 'Sans mots-clés'}
                    {v.facettes ? ` · filtres : ${v.facettes}` : ''}
                  </span>
                </td>
                <td className="py-2.5 text-gray-600">{v.courriel}</td>
                <td className="py-2.5 text-gray-600">
                  {v.frequence === 'mensuelle' ? 'Chaque mois' : 'Chaque semaine'}
                  {!v.actif && <span className="ml-2 text-xs text-gray-400">arrêtée</span>}
                </td>
                <td className="py-2.5 text-gray-600">
                  {v.dernier_envoi ? dateFr(v.dernier_envoi) : 'Jamais'}
                  {!!v.nb_envois && <span className="text-xs text-gray-400"> · {v.nb_envois} envoi(s)</span>}
                </td>
                <td className="py-2.5 text-right">
                  <button onClick={() => { onErreur(null); setRapport(null); executer.mutate(v.id) }}
                          className="mr-3 inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-primary">
                    <Send size={12} /> Envoyer maintenant
                  </button>
                  <button onClick={() => { onErreur(null); supprimer.mutate(v.id) }}
                          className="inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-red-700">
                    <Trash2 size={12} /> Supprimer
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <p className="mt-3 flex items-start gap-2 text-xs text-gray-500">
        <Bell size={13} className="mt-0.5 shrink-0" />
        <span>
          La nouveauté se compte à l'entrée de la référence dans l'index, et non à sa date de
          publication : un article ancien moissonné cette semaine est une nouveauté pour le
          lecteur qui veille, puisqu'il ne l'avait pas vu passer.
        </span>
      </p>
    </div>
  )
}
