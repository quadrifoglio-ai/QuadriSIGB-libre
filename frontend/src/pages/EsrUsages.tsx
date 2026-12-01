import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  AlertTriangle, BarChart3, Check, Download, Play, Plus, Trash2, X,
} from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { dateFr } from '../lib/format'

// Mesure des usages des ressources électroniques : moisson SUSHI, rapports COUNTER.
//
// Trois volets, qui répondent aux trois questions d'une bibliothèque universitaire
// devant ses abonnements : qu'est-ce qui est consulté, comment cela évolue dans
// l'année, et combien nous coûte chaque consultation.
//
// Le coût par usage est la seule mesure qui aide vraiment à décider d'un
// renouvellement. Il est affiché avec le nombre de titres réellement rapprochés
// entre le bouquet et les relevés : un coût calculé sur trois titres sur deux
// cents n'est pas une mesure de l'ensemble, et l'écran le dit au lieu d'afficher
// un chiffre net et faux.

type Onglet = 'titres' | 'cout' | 'collecte'

const ONGLETS: { cle: Onglet; label: string }[] = [
  { cle: 'titres', label: 'Titres consultés' },
  { cle: 'cout', label: 'Coût par usage' },
  { cle: 'collecte', label: 'Points de collecte' },
]

const RAPPORTS = [
  { v: 'TR_J1', l: 'Revues (TR_J1)' },
  { v: 'TR_B1', l: 'Livres (TR_B1)' },
  { v: 'DR', l: 'Bases de données (DR)' },
  { v: 'PR', l: 'Plateformes (PR)' },
]

const METRIQUES = [
  { v: 'Unique_Item_Requests', l: 'Consultations uniques' },
  { v: 'Total_Item_Requests', l: 'Consultations totales' },
  { v: 'Unique_Title_Requests', l: 'Titres consultés' },
  { v: 'Searches_Regular', l: 'Recherches' },
]

const messageErreur = (e: any) => e?.response?.data?.detail ?? 'Opération impossible.'
const euros = (v: number | null) =>
  v == null ? '' : v.toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })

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

export default function EsrUsages() {
  const [onglet, setOnglet] = useState<Onglet>('titres')
  const [erreur, setErreur] = useState<string | null>(null)

  return (
    <div className="p-8">
      <div className="mb-1 flex items-center gap-3">
        <BarChart3 size={20} className="text-primary" />
        <h1 className="text-2xl font-bold text-gray-900">Usages des ressources électroniques</h1>
      </div>
      <p className="mb-6 max-w-3xl text-sm text-gray-500">
        Moissonner les relevés d'usage normalisés directement chez les éditeurs, les conserver
        titre par titre et mois par mois, et rapporter les consultations à ce que
        l'établissement paie.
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

      {onglet === 'titres' && <VoletTitres />}
      {onglet === 'cout' && <VoletCout />}
      {onglet === 'collecte' && <VoletCollecte onErreur={setErreur} />}
    </div>
  )
}

// ── Titres consultés ──────────────────────────────────────────────────────────

function useAnnees() {
  const { data } = useQuery<any>({
    queryKey: ['esr-annees'],
    queryFn: () => axios.get('/api/esr/usages/annees').then(r => r.data),
  })
  return (data?.annees ?? []) as number[]
}

function VoletTitres() {
  const annees = useAnnees()
  const [annee, setAnnee] = useState<number | ''>('')
  const [rapport, setRapport] = useState('TR_J1')
  const [metrique, setMetrique] = useState('Unique_Item_Requests')

  const anneeRetenue = annee || annees[0] || new Date().getFullYear()
  const params = { annee: anneeRetenue, rapport, metrique, limite: 200 }

  const { data, isLoading } = useQuery<any>({
    queryKey: ['esr-titres', params],
    queryFn: () => axios.get('/api/esr/usages/titres', { params }).then(r => r.data),
  })
  const { data: mois } = useQuery<any>({
    queryKey: ['esr-mois', params],
    queryFn: () => axios.get('/api/esr/usages/mois',
      { params: { annee: anneeRetenue, rapport, metrique } }).then(r => r.data),
  })

  const titres: any[] = data?.titres ?? []
  const { sorted: titresTries, sort, toggle } = useSort<any>(titres, 'total', 'desc')
  const courbe: any[] = mois?.mois ?? []
  const maximum = Math.max(1, ...courbe.map(m => m.total))
  const totalAnnuel = courbe.reduce((somme, m) => somme + m.total, 0)

  return (
    <div className="max-w-5xl">
      <div className="mb-5 flex flex-wrap items-end gap-4">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Année</span>
          <select value={anneeRetenue} onChange={e => setAnnee(Number(e.target.value))}
                  className="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none">
            {(annees.length ? annees : [anneeRetenue]).map(a => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Rapport</span>
          <select value={rapport} onChange={e => setRapport(e.target.value)}
                  className="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none">
            {RAPPORTS.map(r => <option key={r.v} value={r.v}>{r.l}</option>)}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Mesure</span>
          <select value={metrique} onChange={e => setMetrique(e.target.value)}
                  className="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none">
            {METRIQUES.map(m => <option key={m.v} value={m.v}>{m.l}</option>)}
          </select>
        </label>
        <a href={`/api/esr/usages/export.csv?annee=${anneeRetenue}&rapport=${rapport}&metrique=${metrique}`}
           className="inline-flex items-center gap-2 rounded-xl border border-gray-200 px-4 py-2 text-sm
                      font-medium text-gray-700 hover:bg-gray-50">
          <Download size={14} /> Exporter
        </a>
      </div>

      {!!courbe.length && (
        <section className="mb-8">
          <h2 className="mb-1 text-sm font-semibold text-gray-800">
            Répartition dans l'année : {totalAnnuel.toLocaleString('fr-FR')} au total
          </h2>
          <p className="mb-3 text-xs text-gray-500">
            Un creux inattendu signale souvent un accès rompu : authentification cassée, adresse de rebond expirée, abonnement suspendu à tort.
          </p>
          <div className="flex h-32 items-end gap-1.5">
            {courbe.map(m => (
              <div key={m.periode} className="flex h-full flex-1 flex-col items-center gap-1">
                {/* La colonne porte la hauteur : sans elle, la barre exprimée en
                    pourcentage se calcule sur une hauteur indéterminée et
                    disparaît. */}
                <div className="flex w-full flex-1 items-end">
                  <div className="w-full rounded-t bg-primary/70"
                       style={{ height: `${Math.max(2, (m.total / maximum) * 100)}%` }}
                       title={`${m.periode} : ${m.total.toLocaleString('fr-FR')}`} />
                </div>
                <span className="text-[10px] text-gray-400">{m.periode.slice(5)}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      <h2 className="mb-2 text-sm font-semibold text-gray-800">Titres les plus consultés</h2>
      {isLoading && <p className="text-sm text-gray-500">Chargement…</p>}
      {!isLoading && !titres.length && (
        <p className="text-sm text-gray-500">
          Aucun relevé pour cette combinaison. Vérifiez qu'une collecte a bien été faite
          sur cette année, et que le rapport demandé est fourni par vos plateformes.
        </p>
      )}
      {!!titres.length && (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-500">
              <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="Éditeur" sortKey="editeur" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="Plateforme" sortKey="plateforme" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="Consultations" sortKey="total" sort={sort} onSort={toggle} className="py-2 text-right font-medium" />
            </tr>
          </thead>
          <tbody>
            {titresTries.map((t, i) => (
              <tr key={`${t.issn}-${t.titre}-${i}`} className="border-b border-gray-50">
                <td className="py-2 font-medium text-gray-900">
                  {t.titre}
                  {t.issn && <span className="ml-2 text-xs font-normal text-gray-400">{t.issn}</span>}
                </td>
                <td className="py-2 text-gray-600">{t.editeur}</td>
                <td className="py-2 text-gray-600">{t.plateforme}</td>
                <td className="py-2 text-right tabular-nums text-gray-900">
                  {t.total.toLocaleString('fr-FR')}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

// ── Coût par usage ────────────────────────────────────────────────────────────

function VoletCout() {
  const annees = useAnnees()
  const [annee, setAnnee] = useState<number | ''>('')
  const anneeRetenue = annee || annees[0] || new Date().getFullYear()

  const { data, isLoading } = useQuery<any>({
    queryKey: ['esr-cout', anneeRetenue],
    queryFn: () => axios.get('/api/esr/usages/cout-par-usage',
      { params: { annee: anneeRetenue } }).then(r => r.data),
  })

  const bouquets: any[] = data?.bouquets ?? []
  const { sorted: bouquetsTries, sort, toggle } = useSort<any>(bouquets)
  const sansCout = bouquets.filter(b => b.cout_annuel == null).length

  return (
    <div className="max-w-5xl">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Année</span>
          <select value={anneeRetenue} onChange={e => setAnnee(Number(e.target.value))}
                  className="rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none">
            {(annees.length ? annees : [anneeRetenue]).map(a => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
      </div>

      <p className="mb-4 max-w-3xl text-sm text-gray-500">
        Le coût par usage rapporte le coût annuel du bouquet aux consultations de ses titres,
        rapprochés par identifiant de revue. La colonne « titres rapprochés » dit sur quelle
        part du bouquet le calcul repose : quand elle est faible, le chiffre n'est pas
        représentatif de l'ensemble.
      </p>

      {!!sansCout && (
        <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          {sansCout} bouquet{sansCout > 1 ? 's' : ''} sans coût annuel renseigné : le coût par
          usage ne peut pas être calculé pour {sansCout > 1 ? 'eux' : 'lui'}. Le coût se saisit
          sur la fiche du bouquet, dans les ressources électroniques.
        </p>
      )}

      {isLoading && <p className="text-sm text-gray-500">Chargement…</p>}

      {!isLoading && (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-500">
              <SortHeader label="Bouquet" sortKey="bouquet" sort={sort} onSort={toggle} className="py-2 font-medium" />
              <SortHeader label="Coût annuel" sortKey="cout_annuel" sort={sort} onSort={toggle} className="py-2 text-right font-medium" />
              <SortHeader label="Consultations" sortKey="consultations" sort={sort} onSort={toggle} className="py-2 text-right font-medium" />
              <SortHeader label="Titres rapprochés" sortKey="nb_titres_rapproches" sort={sort} onSort={toggle} className="py-2 text-right font-medium" />
              <SortHeader label="Coût par usage" sortKey="cout_par_usage" sort={sort} onSort={toggle} className="py-2 text-right font-medium" />
            </tr>
          </thead>
          <tbody>
            {bouquetsTries.map(b => {
              const part = b.nb_titres ? b.nb_titres_rapproches / b.nb_titres : 0
              return (
                <tr key={b.bouquet_id} className="border-b border-gray-50">
                  <td className="py-2 font-medium text-gray-900">{b.bouquet}</td>
                  <td className="py-2 text-right tabular-nums text-gray-600">{euros(b.cout_annuel)}</td>
                  <td className="py-2 text-right tabular-nums text-gray-600">
                    {b.consultations.toLocaleString('fr-FR')}
                  </td>
                  <td className="py-2 text-right tabular-nums">
                    <span className={clsx(part < 0.2 ? 'text-amber-700' : 'text-gray-600')}>
                      {b.nb_titres_rapproches} / {b.nb_titres}
                    </span>
                  </td>
                  <td className="py-2 text-right tabular-nums font-medium text-gray-900">
                    {b.cout_par_usage == null
                      ? <span className="font-normal text-gray-400">non calculable</span>
                      : euros(b.cout_par_usage)}
                  </td>
                </tr>
              )
            })}
            {!bouquets.length && (
              <tr><td colSpan={5} className="py-3 text-sm text-gray-500">
                Aucun bouquet actif. Le calcul porte sur les bouquets actifs ou en test.
              </td></tr>
            )}
          </tbody>
        </table>
      )}
    </div>
  )
}

// ── Points de collecte ────────────────────────────────────────────────────────

function VoletCollecte({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [creation, setCreation] = useState(false)
  const [rapport, setRapport] = useState<Record<number, any>>({})

  const { data, isLoading } = useQuery<any>({
    queryKey: ['esr-comptes'],
    queryFn: () => axios.get('/api/esr/sushi/comptes').then(r => r.data),
  })

  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/esr/sushi/comptes/${id}`).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['esr-comptes'] }),
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const comptes: any[] = data?.comptes ?? []

  return (
    <div className="max-w-4xl">
      <div className="mb-5 flex items-center justify-between gap-4">
        <p className="text-sm text-gray-500">
          Un point de collecte par plateforme. Les identifiants sont ceux que l'éditeur vous a
          remis pour son service de relevés ; ils ne ressortent jamais en clair de l'application.
        </p>
        <button onClick={() => { onErreur(null); setCreation(true) }}
                className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-primary px-4 py-2
                           text-sm font-medium text-white hover:bg-primary/90">
          <Plus size={14} /> Ajouter
        </button>
      </div>

      {creation && <FormulaireCompte onErreur={onErreur} onFini={() => setCreation(false)} />}

      {isLoading && <p className="text-sm text-gray-500">Chargement…</p>}

      {!isLoading && !comptes.length && !creation && (
        <p className="text-sm text-gray-500">
          Aucun point de collecte. Les relevés d'usage se moissonnent chez chaque éditeur,
          avec les identifiants qu'il vous a attribués.
        </p>
      )}

      <div className="space-y-4">
        {comptes.map(c => (
          <div key={c.id} className="rounded-xl border border-gray-100 bg-white p-4">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-gray-900">{c.nom}</p>
                <p className="mt-0.5 text-xs text-gray-500">
                  {c.url_base}
                  {c.fournisseur_nom && ` · fournisseur : ${c.fournisseur_nom}`}
                </p>
                <p className="mt-0.5 text-xs text-gray-500">
                  {c.customer_id && `client ${c.customer_id}`}
                  {c.api_key_presente ? ' · clé renseignée' : ' · sans clé'}
                  {c.derniere_collecte && ` · dernière collecte le ${dateFr(c.derniere_collecte)}`}
                </p>
                {c.dernier_message && (
                  <p className="mt-1 text-xs text-amber-700">{c.dernier_message}</p>
                )}
              </div>
              <button onClick={() => { onErreur(null); supprimer.mutate(c.id) }}
                      className="inline-flex shrink-0 items-center gap-1.5 text-xs text-gray-500 hover:text-red-700">
                <Trash2 size={12} /> Supprimer
              </button>
            </div>

            <Collecte compte={c} onErreur={onErreur}
                      onRapport={r => setRapport(v => ({ ...v, [c.id]: r }))} />

            {rapport[c.id] && (
              <div className="mt-3 rounded-lg bg-gray-50 px-4 py-3 text-sm text-gray-700">
                <p className="font-medium">
                  {rapport[c.id].lignes.toLocaleString('fr-FR')} relevé(s) rangé(s)
                  sur {rapport[c.id].periode}.
                </p>
                <ul className="mt-1 space-y-0.5 text-xs text-gray-600">
                  {(rapport[c.id].detail ?? []).map((d: any) => (
                    <li key={d.rapport}>
                      {d.rapport} : {d.lignes} ligne(s)
                      {d.messages?.length ? ` : ${d.messages.join(' ; ')}` : ''}
                    </li>
                  ))}
                </ul>
                {!rapport[c.id].lignes && !rapport[c.id].messages.length && (
                  <p className="mt-1 text-xs text-gray-600">
                    La plateforme n'a rien renvoyé et n'a signalé aucune erreur : la période
                    demandée est probablement sans usage.
                  </p>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

function Collecte({ compte, onErreur, onRapport }:
                  { compte: any; onErreur: (m: string | null) => void; onRapport: (r: any) => void }) {
  const qc = useQueryClient()
  const annee = new Date().getFullYear()
  const [debut, setDebut] = useState(`${annee}-01`)
  const [fin, setFin] = useState(`${annee}-12`)
  const [rapports, setRapports] = useState<string[]>(['tr_j1'])

  const collecter = useMutation({
    mutationFn: () => axios.post(`/api/esr/sushi/comptes/${compte.id}/collecter`,
      { rapports, debut, fin }).then(r => r.data),
    onSuccess: d => {
      onRapport(d)
      qc.invalidateQueries({ queryKey: ['esr-annees'] })
      qc.invalidateQueries({ queryKey: ['esr-comptes'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const basculer = (code: string) =>
    setRapports(v => v.includes(code) ? v.filter(x => x !== code) : [...v, code])

  return (
    <div className="mt-3 flex flex-wrap items-end gap-3 border-t border-gray-100 pt-3">
      <label className="block">
        <span className="mb-1 block text-xs font-medium text-gray-600">Du</span>
        <input type="month" value={debut} onChange={e => setDebut(e.target.value)}
               className="rounded-lg border border-gray-200 px-3 py-1.5 text-sm focus:border-primary focus:outline-none" />
      </label>
      <label className="block">
        <span className="mb-1 block text-xs font-medium text-gray-600">Au</span>
        <input type="month" value={fin} onChange={e => setFin(e.target.value)}
               className="rounded-lg border border-gray-200 px-3 py-1.5 text-sm focus:border-primary focus:outline-none" />
      </label>
      <div className="flex flex-wrap gap-1.5">
        {RAPPORTS.map(r => {
          const code = r.v.toLowerCase()
          return (
            <button key={code} type="button" onClick={() => basculer(code)}
                    aria-pressed={rapports.includes(code)}
                    className={clsx('rounded-lg px-2.5 py-1 text-xs font-medium',
                      rapports.includes(code) ? 'bg-primary/10 text-primary' : 'bg-gray-100 text-gray-600')}>
              {r.v}
            </button>
          )
        })}
      </div>
      <button onClick={() => { onErreur(null); collecter.mutate() }}
              disabled={collecter.isPending || !rapports.length}
              className="inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-1.5 text-sm
                         font-medium text-white hover:bg-primary/90 disabled:opacity-50">
        <Play size={13} /> {collecter.isPending ? 'Collecte en cours…' : 'Collecter'}
      </button>
    </div>
  )
}

function FormulaireCompte({ onErreur, onFini }:
                          { onErreur: (m: string | null) => void; onFini: () => void }) {
  const qc = useQueryClient()
  const [valeurs, setValeurs] = useState({
    nom: '', url_base: '', customer_id: '', requestor_id: '', api_key: '', plateforme: '',
  })

  const creer = useMutation({
    mutationFn: () => axios.post('/api/esr/sushi/comptes', valeurs).then(r => r.data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['esr-comptes'] }); onFini() },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const champ = (cle: keyof typeof valeurs, label: string, aide?: string, requis = false) => (
    <label className="block">
      <span className="mb-1 block text-xs font-medium text-gray-600">{label}</span>
      <input required={requis} value={valeurs[cle]}
             onChange={e => setValeurs(v => ({ ...v, [cle]: e.target.value }))}
             className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm focus:border-primary focus:outline-none" />
      {aide && <span className="mt-1 block text-xs text-gray-400">{aide}</span>}
    </label>
  )

  return (
    <form onSubmit={e => { e.preventDefault(); onErreur(null); creer.mutate() }}
          className="mb-6 rounded-xl border border-gray-200 bg-gray-50 p-5">
      <div className="grid gap-4 sm:grid-cols-2">
        {champ('nom', 'Nom du point de collecte', 'Par exemple : Cairn, Elsevier, EBSCO.', true)}
        {champ('url_base', 'Adresse du service de relevés',
               "Adresse SUSHI communiquée par l'éditeur, sans le nom du rapport.", true)}
        {champ('customer_id', 'Identifiant client', "Attribué par l'éditeur à l'établissement.")}
        {champ('requestor_id', 'Identifiant demandeur', 'Parfois identique au précédent.')}
        {champ('api_key', 'Clé', "Laissée vide si l'éditeur n'en fournit pas.")}
        {champ('plateforme', 'Plateforme', 'Utile quand un même service en dessert plusieurs.')}
      </div>
      <div className="mt-4 flex gap-2">
        <button type="submit" disabled={creer.isPending}
                className="inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2 text-sm
                           font-medium text-white hover:bg-primary/90 disabled:opacity-50">
          <Check size={14} /> Enregistrer
        </button>
        <button type="button" onClick={onFini}
                className="rounded-xl border border-gray-200 bg-white px-5 py-2 text-sm text-gray-700">
          Annuler
        </button>
      </div>
    </form>
  )
}
