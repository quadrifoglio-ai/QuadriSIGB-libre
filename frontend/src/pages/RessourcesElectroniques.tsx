import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import axios from 'axios'
import { clsx } from 'clsx'
import SortHeader from '../components/SortHeader'
import { useSort, useSortServeur } from '../hooks/useSort'
import {
  AlertTriangle, ArrowLeftRight, Check, ChevronDown, ChevronUp, Download,
  Library, Plus, RefreshCw, Search, Trash2, X,
} from 'lucide-react'
import { dateFr, dateHeureFr } from '../lib/format'
import { demander } from '../lib/dialogue'

// Écran principal du module « Ressources électroniques ».
//
// Cinq volets, un par usage : la liste des bouquets souscrits, le catalogue
// national dans lequel on va les chercher, les fournisseurs, le journal des
// imports, et la comparaison de deux bouquets pour préparer un renouvellement.
//
// Chaque volet correspond à des adresses réelles de /api/re : rien n'est affiché
// ici qui ne soit relié à un traitement.

type Onglet = 'bouquets' | 'catalogue' | 'fournisseurs' | 'signalements' | 'imports' | 'comparaison'

const ONGLETS: { cle: Onglet; label: string }[] = [
  { cle: 'bouquets', label: 'Bouquets souscrits' },
  { cle: 'catalogue', label: 'Catalogue national' },
  { cle: 'fournisseurs', label: 'Fournisseurs' },
  { cle: 'signalements', label: 'Signalements' },
  { cle: 'imports', label: 'Journal des imports' },
  { cle: 'comparaison', label: 'Comparer deux bouquets' },
]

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

const libelle = (liste: { v: string; l: string }[], v?: string) =>
  liste.find(x => x.v === v)?.l ?? v ?? ''

function Pastille({ statut }: { statut: string }) {
  return (
    <span className={clsx('inline-block text-xs font-medium px-2 py-0.5 rounded-full',
      statut === 'actif' ? 'bg-green-50 text-green-700' :
      statut === 'en_test' ? 'bg-amber-50 text-amber-700' : 'bg-gray-100 text-gray-500')}>
      {libelle(STATUTS, statut)}
    </span>
  )
}

function Erreur({ erreur, onFermer }: { erreur: string | null; onFermer: () => void }) {
  if (!erreur) return null
  return (
    <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
      <AlertTriangle size={15} className="text-amber-600 mt-0.5 shrink-0" />
      <span className="text-sm text-amber-800 flex-1">{erreur}</span>
      <button onClick={onFermer} aria-label="Fermer" className="text-amber-600 hover:text-amber-800">
        <X size={15} />
      </button>
    </div>
  )
}

const messageErreur = (e: any) => e?.response?.data?.detail ?? 'Opération impossible.'

export default function RessourcesElectroniques() {
  const [onglet, setOnglet] = useState<Onglet>('bouquets')
  const [erreur, setErreur] = useState<string | null>(null)

  return (
    <div className="p-8">
      <div className="flex items-center gap-3 mb-1">
        <Library size={20} className="text-primary" />
        <h1 className="text-2xl font-bold text-gray-900">Ressources électroniques</h1>
      </div>
      <p className="text-sm text-gray-500 mb-6">
        Décrire les bouquets souscrits, charger leurs listes de titres depuis la base de
        connaissance nationale ou un fichier, et choisir ce qui est accessible aux lecteurs.
      </p>

      <div className="flex gap-1 mb-6 border-b border-gray-100 overflow-x-auto">
        {ONGLETS.map(o => (
          <button key={o.cle} onClick={() => { setOnglet(o.cle); setErreur(null) }}
            className={clsx('px-4 py-2 text-sm font-medium border-b-2 -mb-px whitespace-nowrap transition-colors',
              onglet === o.cle ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700')}>
            {o.label}
          </button>
        ))}
      </div>

      <Erreur erreur={erreur} onFermer={() => setErreur(null)} />

      {onglet === 'bouquets' && <VoletBouquets onErreur={setErreur} />}
      {onglet === 'catalogue' && <VoletCatalogue onErreur={setErreur} />}
      {onglet === 'fournisseurs' && <VoletFournisseurs onErreur={setErreur} />}
      {onglet === 'signalements' && <VoletSignalements onErreur={setErreur} />}
      {onglet === 'imports' && <VoletImports />}
      {onglet === 'comparaison' && <VoletComparaison onErreur={setErreur} />}
    </div>
  )
}

// ── Bouquets souscrits ────────────────────────────────────────────────────────

function VoletBouquets({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [recherche, setRecherche] = useState('')
  const [statut, setStatut] = useState('')
  const [type, setType] = useState('')
  const [acquisition, setAcquisition] = useState('')
  // Liste paginée par le serveur : le tri part dans la requête, il ne porte
  // jamais sur les seules lignes de la page affichée.
  const { sort, toggle: basculerTri } = useSortServeur('nom')
  const [page, setPage] = useState(1)
  const [creation, setCreation] = useState(false)

  const params = { recherche, statut, type_publication: type, acquisition, tri: sort.key, sens: sort.dir, page, par_page: 50 }
  const { data, isLoading } = useQuery<any>({
    queryKey: ['re-bouquets', params],
    queryFn: () => axios.get('/api/re/bouquets', { params }).then(r => r.data),
  })

  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/re/bouquets/${id}`),
    onSuccess: () => { onErreur(null); qc.invalidateQueries({ queryKey: ['re-bouquets'] }) },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  // Changer de colonne ramène à la première page : la page 3 d'un autre
  // classement ne montrerait pas les mêmes lignes.
  const trierPar = (colonne: string) => { basculerTri(colonne); setPage(1) }

  const bouquets = data?.bouquets ?? []
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / 50))

  return (
    <>
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <div className="relative">
          <Search size={14} className="absolute left-2.5 top-2.5 text-gray-400" />
          <input value={recherche} onChange={e => { setRecherche(e.target.value); setPage(1) }}
            placeholder="Nom ou identifiant"
            className="pl-8 pr-3 py-1.5 text-sm border border-gray-200 rounded-lg w-64" />
        </div>
        <select value={statut} onChange={e => { setStatut(e.target.value); setPage(1) }}
          aria-label="Filtrer par statut"
          className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
          <option value="">Tous les statuts</option>
          {STATUTS.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
        </select>
        <select value={type} onChange={e => { setType(e.target.value); setPage(1) }}
          aria-label="Filtrer par type"
          className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
          <option value="">Tous les types</option>
          {TYPES.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
        </select>
        <select value={acquisition} onChange={e => { setAcquisition(e.target.value); setPage(1) }}
          aria-label="Filtrer par mode d'acquisition"
          className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
          <option value="">Tous les modes d'acquisition</option>
          {ACQUISITIONS.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
        </select>
        <div className="flex-1" />
        <button onClick={() => setCreation(true)}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-primary rounded-lg hover:opacity-90">
          <Plus size={14} /> Bouquet local
        </button>
      </div>

      {creation && <FormulaireBouquet onFermer={() => setCreation(false)} onErreur={onErreur} />}

      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left">
            <tr className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
              {[['nom', 'Bouquet'], ['fournisseur', 'Fournisseur'], ['statut', 'Statut'],
                ['nb_titres', 'Titres'], ['date_fin', 'Fin'], ['derniere_maj', 'Mise à jour']].map(([c, l]) => (
                <SortHeader key={c} label={l} sortKey={c} sort={sort} onSort={trierPar} className="px-4 py-2.5" />
              ))}
              <th className="px-4 py-2.5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {isLoading && <tr><td colSpan={7} className="px-4 py-6 text-gray-400">Chargement…</td></tr>}
            {!isLoading && bouquets.length === 0 && (
              <tr><td colSpan={7} className="px-4 py-6 text-gray-400">
                Aucun bouquet. Allez au volet « Catalogue national » pour en charger un.
              </td></tr>
            )}
            {bouquets.map((b: any) => (
              <tr key={b.id} className="hover:bg-gray-50/60">
                <td className="px-4 py-2.5">
                  <Link to={`/ressources-electroniques/${b.id}`}
                    className="font-medium text-gray-900 hover:text-primary">
                    {b.nom_affiche || b.nom}
                  </Link>
                  <div className="text-xs text-gray-400 font-mono">{b.identifiant}</div>
                </td>
                <td className="px-4 py-2.5 text-gray-600">{b.fournisseur_nom || ''}</td>
                <td className="px-4 py-2.5"><Pastille statut={b.statut} /></td>
                <td className="px-4 py-2.5 text-gray-600 tabular-nums">
                  {b.nb_titres_selectionnes}
                  {b.nb_titres !== b.nb_titres_selectionnes && (
                    <span className="text-gray-400"> / {b.nb_titres}</span>
                  )}
                </td>
                <td className="px-4 py-2.5 text-gray-500">{dateFr(b.date_fin)}</td>
                <td className="px-4 py-2.5 text-gray-500">{dateFr(b.derniere_maj)}</td>
                <td className="px-4 py-2.5 text-right">
                  <button onClick={async () => {
                    if (await demander(`Supprimer « ${b.nom_affiche || b.nom} » et ses titres ?`))
                      supprimer.mutate(b.id)
                  }} aria-label="Supprimer" className="text-gray-400 hover:text-red-600">
                    <Trash2 size={14} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {total > 0 && (
        <div className="flex items-center justify-between mt-3 text-sm text-gray-500">
          <span>{total} bouquet{total > 1 ? 's' : ''}</span>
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
      )}
    </>
  )
}

function FormulaireBouquet({ onFermer, onErreur }:
  { onFermer: () => void; onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [f, setF] = useState<any>({
    identifiant: '', nom: '', type_publication: 'serial', statut: 'non_actif',
    acquisition: 'abonnement', date_debut: '', date_fin: '', priorite: 0, notes: '',
  })
  const { data: fournisseurs = [] } = useQuery<any[]>({
    queryKey: ['re-fournisseurs'],
    queryFn: () => axios.get('/api/re/fournisseurs').then(r => r.data),
  })
  const creer = useMutation({
    mutationFn: () => axios.post('/api/re/bouquets', {
      ...f,
      fournisseur_id: f.fournisseur_id ? Number(f.fournisseur_id) : null,
      date_debut: f.date_debut || null, date_fin: f.date_fin || null,
      priorite: Number(f.priorite) || 0,
    }),
    onSuccess: () => {
      onErreur(null); qc.invalidateQueries({ queryKey: ['re-bouquets'] }); onFermer()
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })
  const champ = (k: string) => (e: any) => setF((x: any) => ({ ...x, [k]: e.target.value }))

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-5 mb-4">
      <h2 className="text-sm font-semibold text-gray-900 mb-1">Nouveau bouquet local</h2>
      <p className="text-xs text-gray-500 mb-4">
        Pour un bouquet qui n'est pas publié dans la base de connaissance nationale. Ses titres
        se chargent ensuite par dépôt d'un fichier depuis la fiche.
      </p>
      <div className="grid grid-cols-2 gap-3">
        <label className="text-xs text-gray-500">Identifiant
          <input value={f.identifiant} onChange={champ('identifiant')}
            placeholder="EDITEUR_BOUQUET"
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg font-mono" />
        </label>
        <label className="text-xs text-gray-500">Nom
          <input value={f.nom} onChange={champ('nom')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
        </label>
        <label className="text-xs text-gray-500">Fournisseur
          <select value={f.fournisseur_id ?? ''} onChange={champ('fournisseur_id')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
            <option value="">Aucun</option>
            {fournisseurs.map(x => <option key={x.id} value={x.id}>{x.nom}</option>)}
          </select>
        </label>
        <label className="text-xs text-gray-500">Type
          <select value={f.type_publication} onChange={champ('type_publication')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
            {TYPES.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
          </select>
        </label>
        <label className="text-xs text-gray-500">Mode d'acquisition
          <select value={f.acquisition} onChange={champ('acquisition')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
            {ACQUISITIONS.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
          </select>
        </label>
        <label className="text-xs text-gray-500">Statut
          <select value={f.statut} onChange={champ('statut')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
            {STATUTS.map(s => <option key={s.v} value={s.v}>{s.l}</option>)}
          </select>
        </label>
        <label className="text-xs text-gray-500">Début
          <input type="date" value={f.date_debut} onChange={champ('date_debut')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
        </label>
        <label className="text-xs text-gray-500">Fin
          <input type="date" value={f.date_fin} onChange={champ('date_fin')}
            className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
        </label>
      </div>
      <div className="flex justify-end gap-2 mt-4">
        <button onClick={onFermer}
          className="px-4 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50 rounded-lg">
          Annuler
        </button>
        <button disabled={!f.identifiant || !f.nom || creer.isPending}
          onClick={() => creer.mutate()}
          className="px-4 py-1.5 text-sm font-medium text-white bg-primary rounded-lg hover:opacity-90 disabled:opacity-40">
          Créer
        </button>
      </div>
    </div>
  )
}

// ── Catalogue national ────────────────────────────────────────────────────────

function VoletCatalogue({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [recherche, setRecherche] = useState('')
  const [type, setType] = useState('')
  const [retirerAbsents, setRetirerAbsents] = useState(true)
  const [dernier, setDernier] = useState<any>(null)

  const params = { recherche, type_publication: type }
  const { data, isLoading, isError } = useQuery<any>({
    queryKey: ['re-bacon', params],
    queryFn: () => axios.get('/api/re/bacon/bouquets', { params }).then(r => r.data),
    retry: false,
  })

  const importer = useMutation({
    mutationFn: (identifiant: string) =>
      axios.post('/api/re/import/bacon', { identifiant, retirer_absents: retirerAbsents })
        .then(r => r.data),
    onSuccess: d => {
      onErreur(null); setDernier(d)
      qc.invalidateQueries({ queryKey: ['re-bacon'] })
      qc.invalidateQueries({ queryKey: ['re-bouquets'] })
      qc.invalidateQueries({ queryKey: ['re-imports'] })
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })

  const liste = data?.bouquets ?? []
  // Le tri porte sur la liste entière puis la troncature s'applique : l'inverse
  // ne classerait que les cent lignes déjà retenues et donnerait un ordre faux.
  const { sorted: listeTriee, sort, toggle } = useSort<any>(liste, '', 'asc', {
    etat_local: b => (b.charge ? (b.a_rafraichir ? 1 : 2) : 0),
  })
  // Le catalogue national compte plus de mille cinq cents bouquets : on affiche
  // les cent premiers et on annonce le reste, plutôt que de rendre une page
  // illisible ou de laisser croire que la recherche n'a rien trouvé.
  const AFFICHES = 100
  const visibles = listeTriee.slice(0, AFFICHES)

  return (
    <>
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <div className="relative">
          <Search size={14} className="absolute left-2.5 top-2.5 text-gray-400" />
          <input value={recherche} onChange={e => setRecherche(e.target.value)}
            placeholder="Fournisseur ou identifiant"
            className="pl-8 pr-3 py-1.5 text-sm border border-gray-200 rounded-lg w-64" />
        </div>
        <select value={type} onChange={e => setType(e.target.value)}
          aria-label="Filtrer par type"
          className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
          <option value="">Revues et livres</option>
          <option value="serial">Revues</option>
          <option value="monograph">Livres</option>
        </select>
        <label className="flex items-center gap-2 text-xs text-gray-500 ml-2">
          <input type="checkbox" checked={retirerAbsents}
            onChange={e => setRetirerAbsents(e.target.checked)} />
          Marquer retirés les titres absents de la nouvelle liste
        </label>
      </div>

      {isError && (
        <p className="text-sm text-gray-500 mb-4">
          La base de connaissance nationale est momentanément injoignable.
        </p>
      )}

      {dernier && (
        <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-green-200 bg-green-50 px-4 py-3">
          <Check size={15} className="text-green-600 mt-0.5 shrink-0" />
          <span className="text-sm text-green-800">
            {dernier.lignes_lues} ligne{dernier.lignes_lues > 1 ? 's' : ''} lue
            {dernier.lignes_lues > 1 ? 's' : ''} : {dernier.titres_crees} titre
            {dernier.titres_crees > 1 ? 's' : ''} créé{dernier.titres_crees > 1 ? 's' : ''},{' '}
            {dernier.titres_mis_a_jour} mis à jour, {dernier.titres_retires} retiré
            {dernier.titres_retires > 1 ? 's' : ''}
            {dernier.rejets?.length ? `, ${dernier.rejets.length} ligne(s) rejetée(s)` : ''}.
          </span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left">
            <tr className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
              <SortHeader label="Fournisseur" sortKey="fournisseur_nom" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Bouquet" sortKey="nom" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Type" sortKey="type_publication" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Version" sortKey="version" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="État local" sortKey="etat_local" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <th className="px-4 py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {isLoading && <tr><td colSpan={6} className="px-4 py-6 text-gray-400">Chargement du catalogue national…</td></tr>}
            {visibles.map((b: any) => (
              <tr key={b.identifiant} className="hover:bg-gray-50/60">
                <td className="px-4 py-2.5 text-gray-600">{b.fournisseur_nom}</td>
                <td className="px-4 py-2.5">
                  <div className="font-medium text-gray-900">{b.nom}</div>
                  <div className="text-xs text-gray-400 font-mono">{b.identifiant}</div>
                </td>
                <td className="px-4 py-2.5 text-gray-500">
                  {b.type_publication === 'monograph' ? 'Livres' : 'Revues'}
                </td>
                <td className="px-4 py-2.5 text-gray-500">{b.version}</td>
                <td className="px-4 py-2.5">
                  {!b.charge && <span className="text-xs text-gray-400">non chargé</span>}
                  {b.charge && b.a_rafraichir && (
                    <span className="text-xs font-medium text-amber-700">
                      version locale {b.version_locale || 'inconnue'}
                    </span>
                  )}
                  {b.charge && !b.a_rafraichir && (
                    <span className="inline-flex items-center gap-1 text-xs text-green-700">
                      <Check size={11} /> à jour
                    </span>
                  )}
                </td>
                <td className="px-4 py-2.5 text-right">
                  <button disabled={importer.isPending}
                    onClick={() => importer.mutate(b.identifiant)}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium text-primary border border-primary/30 rounded-lg hover:bg-primary/5 disabled:opacity-40">
                    {b.charge ? <><RefreshCw size={12} /> Rafraîchir</> : <><Download size={12} /> Charger</>}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {liste.length > 0 && (
        <p className="mt-3 text-sm text-gray-500">
          {liste.length} bouquet{liste.length > 1 ? 's' : ''} publié
          {liste.length > 1 ? 's' : ''} dans la base nationale
          {liste.length > AFFICHES && (
            <> : les {AFFICHES} premiers sont affichés, affinez la recherche pour voir les autres</>
          )}.
        </p>
      )}
    </>
  )
}

// ── Fournisseurs ──────────────────────────────────────────────────────────────

function VoletFournisseurs({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [edite, setEdite] = useState<any>(null)
  const { data: liste = [], isLoading } = useQuery<any[]>({
    queryKey: ['re-fournisseurs'],
    queryFn: () => axios.get('/api/re/fournisseurs').then(r => r.data),
  })
  const enregistrer = useMutation({
    mutationFn: (f: any) => f.id
      ? axios.put(`/api/re/fournisseurs/${f.id}`, f)
      : axios.post('/api/re/fournisseurs', f),
    onSuccess: () => {
      onErreur(null); qc.invalidateQueries({ queryKey: ['re-fournisseurs'] }); setEdite(null)
    },
    onError: (e: any) => onErreur(messageErreur(e)),
  })
  const champ = (k: string) => (e: any) => setEdite((x: any) => ({ ...x, [k]: e.target.value }))
  const { sorted: listeTriee, sort, toggle } = useSort<any>(liste, 'nom')

  return (
    <>
      <div className="flex justify-end mb-4">
        <button onClick={() => setEdite({ code: '', nom: '' })}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-white bg-primary rounded-lg hover:opacity-90">
          <Plus size={14} /> Fournisseur
        </button>
      </div>

      {edite && (
        <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-5 mb-4">
          <h2 className="text-sm font-semibold text-gray-900 mb-1">
            {edite.id ? 'Modifier le fournisseur' : 'Nouveau fournisseur'}
          </h2>
          <p className="text-xs text-gray-500 mb-4">
            L'adresse d'administration et l'identifiant de collecte des statistiques servent
            au suivi des usages.
          </p>
          <div className="grid grid-cols-2 gap-3">
            <label className="text-xs text-gray-500">Code
              <input value={edite.code ?? ''} onChange={champ('code')}
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg font-mono" />
            </label>
            <label className="text-xs text-gray-500">Nom
              <input value={edite.nom ?? ''} onChange={champ('nom')}
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
            </label>
            <label className="text-xs text-gray-500">Adresse d'administration
              <input value={edite.url_administration ?? ''} onChange={champ('url_administration')}
                placeholder="https://" className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
            </label>
            <label className="text-xs text-gray-500">Identifiant de collecte des statistiques
              <input value={edite.identifiant_sushi ?? ''} onChange={champ('identifiant_sushi')}
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
            </label>
            <label className="text-xs text-gray-500">Contact
              <input value={edite.contact ?? ''} onChange={champ('contact')}
                className="mt-1 w-full px-3 py-1.5 text-sm border border-gray-200 rounded-lg" />
            </label>
          </div>
          <div className="flex justify-end gap-2 mt-4">
            <button onClick={() => setEdite(null)}
              className="px-4 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50 rounded-lg">
              Annuler
            </button>
            <button disabled={!edite.code || !edite.nom || enregistrer.isPending}
              onClick={() => enregistrer.mutate(edite)}
              className="px-4 py-1.5 text-sm font-medium text-white bg-primary rounded-lg hover:opacity-90 disabled:opacity-40">
              Enregistrer
            </button>
          </div>
        </div>
      )}

      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left">
            <tr className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
              <SortHeader label="Code" sortKey="code" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Nom" sortKey="nom" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Bouquets" sortKey="nb_bouquets" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Statistiques" sortKey="identifiant_sushi" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <th className="px-4 py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {isLoading && <tr><td colSpan={5} className="px-4 py-6 text-gray-400">Chargement…</td></tr>}
            {!isLoading && liste.length === 0 && (
              <tr><td colSpan={5} className="px-4 py-6 text-gray-400">
                Aucun fournisseur. Ils se créent aussi automatiquement au chargement d'un
                bouquet depuis la base nationale.
              </td></tr>
            )}
            {listeTriee.map((f: any) => (
              <tr key={f.id} className="hover:bg-gray-50/60">
                <td className="px-4 py-2.5 font-mono text-xs text-gray-500">{f.code}</td>
                <td className="px-4 py-2.5 font-medium text-gray-900">{f.nom}</td>
                <td className="px-4 py-2.5 text-gray-600 tabular-nums">{f.nb_bouquets}</td>
                <td className="px-4 py-2.5 text-gray-500">
                  {f.identifiant_sushi ? 'identifiant renseigné' : ''}
                </td>
                <td className="px-4 py-2.5 text-right">
                  <button onClick={() => setEdite(f)}
                    className="text-xs font-medium text-primary hover:underline">Modifier</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

// ── Signalements ──────────────────────────────────────────────────────────────

const MOTIFS_LABEL: Record<string, string> = {
  lien_mort: 'Lien qui ne fonctionne pas',
  couverture_erronee: 'Période de couverture inexacte',
  titre_absent: 'Titre manquant dans le bouquet',
  titre_en_trop: 'Titre qui ne devrait pas y figurer',
  description_erronee: 'Description erronée',
  autre: 'Autre',
}
const SUITES = [
  { v: 'ouvert', l: 'Ouvert' },
  { v: 'transmis', l: 'Transmis au producteur' },
  { v: 'resolu', l: 'Résolu' },
  { v: 'sans_suite', l: 'Sans suite' },
]

function VoletSignalements({ onErreur }: { onErreur: (m: string | null) => void }) {
  const qc = useQueryClient()
  const [statut, setStatut] = useState('ouvert')
  const { data, isLoading } = useQuery<any>({
    queryKey: ['re-signalements', statut],
    queryFn: () => axios.get('/api/re/signalements', { params: { statut, par_page: 100 } })
      .then(r => r.data),
  })
  const traiter = useMutation({
    mutationFn: ({ id, ...corps }: any) => axios.put(`/api/re/signalements/${id}`, corps),
    onSuccess: () => { onErreur(null); qc.invalidateQueries({ queryKey: ['re-signalements'] }) },
    onError: (e: any) => onErreur(messageErreur(e)),
  })
  const liste = data?.signalements ?? []
  const { sorted: listeTriee, sort, toggle } = useSort<any>(liste, 'created_at', 'desc', {
    ressource: x => x.titre || x.bouquet_nom,
    origine: x => x.origine || x.auteur,
  })

  return (
    <>
      <p className="text-sm text-gray-500 mb-4">
        Erreurs remontées par les agents et par les lecteurs, depuis n'importe quel écran où
        la ressource s'affiche. Un signalement se transmet au producteur des données, se
        résout ou se classe sans suite.
      </p>
      <div className="flex items-center gap-2 mb-4">
        <select value={statut} onChange={e => setStatut(e.target.value)}
          aria-label="Filtrer par état" className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
          <option value="">Tous les états</option>
          {SUITES.map(x => <option key={x.v} value={x.v}>{x.l}</option>)}
        </select>
      </div>
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left">
            <tr className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
              <SortHeader label="Date" sortKey="created_at" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Ressource" sortKey="ressource" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Motif" sortKey="motif" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Origine" sortKey="origine" sort={sort} onSort={toggle} className="px-4 py-2.5" />
              <SortHeader label="Suite donnée" sortKey="statut" sort={sort} onSort={toggle} className="px-4 py-2.5" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {isLoading && <tr><td colSpan={5} className="px-4 py-6 text-gray-400">Chargement…</td></tr>}
            {!isLoading && liste.length === 0 && (
              <tr><td colSpan={5} className="px-4 py-6 text-gray-400">
                Aucun signalement dans cet état.
              </td></tr>
            )}
            {listeTriee.map((x: any) => (
              <tr key={x.id} className="hover:bg-gray-50/60">
                <td className="px-4 py-2.5 text-gray-500 whitespace-nowrap">
                  {dateHeureFr(x.created_at)}
                </td>
                <td className="px-4 py-2.5">
                  <div className="text-gray-900">{x.titre || x.bouquet_nom}</div>
                  {x.titre && <div className="text-xs text-gray-400">{x.bouquet_nom}</div>}
                  {x.message && <div className="text-xs text-gray-500 mt-0.5">{x.message}</div>}
                </td>
                <td className="px-4 py-2.5 text-gray-600">{MOTIFS_LABEL[x.motif] ?? x.motif}</td>
                <td className="px-4 py-2.5 text-gray-500">
                  {x.origine === 'lecteur' ? 'lecteur' : x.auteur}
                </td>
                <td className="px-4 py-2.5">
                  <select value={x.statut}
                    onChange={e => traiter.mutate({ id: x.id, statut: e.target.value })}
                    aria-label={`Suite donnée au signalement ${x.id}`}
                    className="px-2 py-1 text-xs border border-gray-200 rounded-lg">
                    {SUITES.map(o => <option key={o.v} value={o.v}>{o.l}</option>)}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

// ── Journal des imports ───────────────────────────────────────────────────────

function VoletImports() {
  const [page, setPage] = useState(1)
  // Liste paginée par le serveur : le tri part dans la requête, il ne porte
  // jamais sur les seules lignes de la page affichée.
  const { sort, toggle: basculerTri } = useSortServeur('started_at', 'desc')
  const trierPar = (colonne: string) => { basculerTri(colonne); setPage(1) }
  const { data, isLoading } = useQuery<any>({
    queryKey: ['re-imports', page, sort],
    queryFn: () => axios.get('/api/re/imports', { params: { page, par_page: 50, tri: sort.key, sens: sort.dir } })
      .then(r => r.data),
  })
  const imports = data?.imports ?? []
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / 50))

  return (
    <>
      <p className="text-sm text-gray-500 mb-4">
        Chaque chargement laisse une trace chiffrée, avec le détail des lignes rejetées.
      </p>
      <AdresseResolveur />
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-left">
            <tr className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
              <SortHeader label="Date" sortKey="started_at" sort={sort} onSort={trierPar} className="px-4 py-2.5" />
              <SortHeader label="Bouquet" sortKey="bouquet_nom" sort={sort} onSort={trierPar} className="px-4 py-2.5" />
              <SortHeader label="Origine" sortKey="origine" sort={sort} onSort={trierPar} className="px-4 py-2.5" />
              <SortHeader label="Lues" sortKey="lignes_lues" sort={sort} onSort={trierPar} className="px-4 py-2.5" />
              <SortHeader label="Créés" sortKey="titres_crees" sort={sort} onSort={trierPar} className="px-4 py-2.5" />
              <SortHeader label="Mis à jour" sortKey="titres_mis_a_jour" sort={sort} onSort={trierPar} className="px-4 py-2.5" />
              <SortHeader label="Retirés" sortKey="titres_retires" sort={sort} onSort={trierPar} className="px-4 py-2.5" />
              <SortHeader label="Rejetées" sortKey="lignes_rejetees" sort={sort} onSort={trierPar} className="px-4 py-2.5" />
              <SortHeader label="Par" sortKey="acteur" sort={sort} onSort={trierPar} className="px-4 py-2.5" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {isLoading && <tr><td colSpan={9} className="px-4 py-6 text-gray-400">Chargement…</td></tr>}
            {!isLoading && imports.length === 0 && (
              <tr><td colSpan={9} className="px-4 py-6 text-gray-400">Aucun import à ce jour.</td></tr>
            )}
            {imports.map((i: any) => (
              <tr key={i.id} className={clsx('hover:bg-gray-50/60', i.statut === 'echec' && 'bg-red-50/40')}>
                <td className="px-4 py-2.5 text-gray-500 whitespace-nowrap">
                  {dateHeureFr(i.started_at)}
                </td>
                <td className="px-4 py-2.5">
                  {i.bouquet_id ? (
                    <Link to={`/ressources-electroniques/${i.bouquet_id}`}
                      className="text-gray-900 hover:text-primary">{i.bouquet_nom}</Link>
                  ) : <span className="text-gray-400">{i.identifiant_source}</span>}
                </td>
                <td className="px-4 py-2.5 text-gray-500">
                  {i.origine === 'bacon' ? 'base nationale' : i.nom_fichier || 'fichier'}
                </td>
                <td className="px-4 py-2.5 tabular-nums text-gray-600">{i.lignes_lues}</td>
                <td className="px-4 py-2.5 tabular-nums text-gray-600">{i.titres_crees}</td>
                <td className="px-4 py-2.5 tabular-nums text-gray-600">{i.titres_mis_a_jour}</td>
                <td className="px-4 py-2.5 tabular-nums text-gray-600">{i.titres_retires}</td>
                <td className={clsx('px-4 py-2.5 tabular-nums',
                  i.lignes_rejetees > 0 ? 'text-amber-700 font-medium' : 'text-gray-400')}>
                  {i.lignes_rejetees}
                </td>
                <td className="px-4 py-2.5 text-gray-500">{i.acteur}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="flex items-center justify-end gap-2 mt-3 text-sm text-gray-500">
          <button disabled={page <= 1} onClick={() => setPage(p => p - 1)}
            className="px-2.5 py-1 border border-gray-200 rounded-lg disabled:opacity-40">Précédent</button>
          <span>page {page} sur {pages}</span>
          <button disabled={page >= pages} onClick={() => setPage(p => p + 1)}
            className="px-2.5 py-1 border border-gray-200 rounded-lg disabled:opacity-40">Suivant</button>
        </div>
      )}
    </>
  )
}

// ── Adresse du résolveur de liens ─────────────────────────────────────────────

function AdresseResolveur() {
  // Le résolveur n'a pas d'écran : son interface est une adresse à recopier dans
  // les bases de données bibliographiques de l'établissement, pour que leurs
  // références renvoient vers nos accès. On la donne donc ici, prête à copier.
  const base = `${window.location.origin}/api/public/re/resolveur`
  const exemple = `${base}?issn=2649-6100&annee=2021`
  return (
    <div className="mb-6 rounded-xl border border-gray-100 bg-white shadow-sm px-4 py-3">
      <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1.5">
        Adresse du résolveur de liens
      </p>
      <p className="text-sm text-gray-600 mb-2">
        À renseigner dans vos bases de données bibliographiques pour que leurs références
        renvoient vers vos accès. Paramètres acceptés : <code className="text-xs">issn</code>,{' '}
        <code className="text-xs">isbn</code>, <code className="text-xs">titre</code>,{' '}
        <code className="text-xs">annee</code>.
      </p>
      <code className="block text-xs bg-gray-50 border border-gray-100 rounded-lg px-3 py-2 break-all">
        {base}
      </code>
      <a href={exemple} target="_blank" rel="noreferrer"
        className="inline-block mt-2 text-xs text-primary hover:underline">
        Essayer avec un exemple
      </a>
    </div>
  )
}

// ── Comparaison ───────────────────────────────────────────────────────────────

function VoletComparaison({ onErreur }: { onErreur: (m: string | null) => void }) {
  const [a, setA] = useState<string>('')
  const [b, setB] = useState<string>('')
  const [lance, setLance] = useState<{ a: number; b: number } | null>(null)

  const { data: liste } = useQuery<any>({
    queryKey: ['re-bouquets', 'comparaison'],
    queryFn: () => axios.get('/api/re/bouquets', { params: { par_page: 500, tri: 'nom' } })
      .then(r => r.data),
  })
  const { data, isLoading } = useQuery<any>({
    queryKey: ['re-comparaison', lance],
    queryFn: () => axios.get('/api/re/comparaison', { params: { ...lance, limite: 500 } })
      .then(r => r.data),
    enabled: Boolean(lance),
    retry: false,
  })

  const bouquets = liste?.bouquets ?? []
  const nom = (id?: number) => bouquets.find((x: any) => x.id === id)?.nom ?? ''

  return (
    <>
      <p className="text-sm text-gray-500 mb-4">
        Ce qu'on perdrait en quittant un bouquet, ce qu'on gagnerait en prenant l'autre, et ce
        qui est couvert deux fois. Sert à préparer un renouvellement.
      </p>
      <div className="flex flex-wrap items-end gap-3 mb-5">
        <label className="text-xs text-gray-500">Premier bouquet
          <select value={a} onChange={e => setA(e.target.value)}
            className="mt-1 block w-72 px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
            <option value="">Choisir</option>
            {bouquets.map((x: any) => (
              <option key={x.id} value={x.id}>{x.nom_affiche || x.nom} ({x.nb_titres})</option>
            ))}
          </select>
        </label>
        <ArrowLeftRight size={16} className="text-gray-300 mb-2" />
        <label className="text-xs text-gray-500">Second bouquet
          <select value={b} onChange={e => setB(e.target.value)}
            className="mt-1 block w-72 px-3 py-1.5 text-sm border border-gray-200 rounded-lg">
            <option value="">Choisir</option>
            {bouquets.map((x: any) => (
              <option key={x.id} value={x.id}>{x.nom_affiche || x.nom} ({x.nb_titres})</option>
            ))}
          </select>
        </label>
        <button disabled={!a || !b || a === b}
          onClick={() => { onErreur(a === b ? 'Choisir deux bouquets différents.' : null); setLance({ a: Number(a), b: Number(b) }) }}
          className="px-4 py-1.5 text-sm font-medium text-white bg-primary rounded-lg hover:opacity-90 disabled:opacity-40">
          Comparer
        </button>
      </div>

      {isLoading && <p className="text-sm text-gray-400">Comparaison en cours…</p>}

      {data && (
        <>
          <div className="grid grid-cols-3 gap-3 mb-5">
            {[['Seulement dans le premier', data.effectifs.seulement_a, nom(data.bouquets.a.id)],
              ['Communs aux deux', data.effectifs.communs, ''],
              ['Seulement dans le second', data.effectifs.seulement_b, nom(data.bouquets.b.id)]]
              .map(([titre, n, sous]: any) => (
                <div key={titre} className="bg-white rounded-xl border border-gray-100 shadow-sm px-4 py-3">
                  <div className="text-2xl font-bold text-gray-900 tabular-nums">{n}</div>
                  <div className="text-xs font-medium text-gray-600">{titre}</div>
                  {sous && <div className="text-xs text-gray-400 mt-0.5 truncate">{sous}</div>}
                </div>
              ))}
          </div>
          {data.tronque && (
            <p className="text-xs text-amber-700 mb-3">
              Les effectifs ci-dessus sont complets ; les listes détaillées sont limitées à{' '}
              {data.limite} titres.
            </p>
          )}
          <div className="grid grid-cols-2 gap-4">
            {[['seulement_a', `Seulement dans « ${data.bouquets.a.nom} »`],
              ['seulement_b', `Seulement dans « ${data.bouquets.b.nom} »`]].map(([cle, titre]) => (
              <div key={cle} className="bg-white rounded-xl border border-gray-100 shadow-sm">
                <div className="px-4 py-2.5 border-b border-gray-100 text-xs font-semibold text-gray-500 uppercase tracking-wide">
                  {titre}
                </div>
                <ul className="divide-y divide-gray-50 max-h-96 overflow-y-auto">
                  {(data[cle] ?? []).map((t: any) => (
                    <li key={t.id} className="px-4 py-2 text-sm text-gray-700">
                      {t.publication_title}
                      <span className="text-xs text-gray-400 ml-2">
                        {t.date_first_issue_online || '?'} – {t.date_last_issue_online || 'en cours'}
                      </span>
                    </li>
                  ))}
                  {(data[cle] ?? []).length === 0 && (
                    <li className="px-4 py-3 text-sm text-gray-400">Aucun titre exclusif.</li>
                  )}
                </ul>
              </div>
            ))}
          </div>
        </>
      )}
    </>
  )
}
