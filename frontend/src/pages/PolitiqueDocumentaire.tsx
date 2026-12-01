import { useState, useId } from 'react'
import { demander, notifier, saisir } from '../lib/dialogue'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  Wallet, Plus, Edit, Trash2, X, Copy, AlertTriangle, ArrowLeftRight,
  Upload, History, Lock, Unlock, Archive, ArchiveRestore, Download, FileSpreadsheet,
  RotateCcw, CalendarClock,
} from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { nombreFr } from '../lib/format'
import ChoixBibliotheque from '../components/ChoixBibliotheque'
import { useSite } from '../contexts/SiteContext'

interface Execution {
  abonnements?: { nombre: number; montant: number }
  depense: number; engage: number; reste: number | null; pct_execution: number
  docs_acquis: number; pct_docs: number; fonds_existant: number; taux_renouvellement_reel: number
}
interface Enveloppe {
  id: number; nom: string; parent_id: number | null; criteres: Record<string, string>; annee: number
  site_id?: number | null
  montant_cible: number; docs_cible: number; taux_renouvellement_cible: number | null
  notes: string; execution: Execution; terme_thesaurus_id: number | null; devise: string
}
interface TotalDevise {
  devise: string; libelle: string; cible: number; depense: number; engage: number
  reste: number; pct_execution: number; nb_enveloppes: number
}
interface Exercice {
  annee: number; libelle: string; date_debut: string; date_fin: string; devise: string
  statut: 'prepare' | 'ouvert' | 'clos' | 'archive'
  ouverture_anticipee_jours: number | null; notes: string | null
  ouvert_le: string | null; ouvert_par: string | null
  clos_le: string | null; clos_par: string | null
  archive_le: string | null; archive_par: string | null
  nb_enveloppes: number; montant_total: number
  ouverture_anticipee_effective: number; ouvrable_a_partir_du: string
}
interface Synthese {
  annee: number; nb_enveloppes: number; budget_total_cible: number
  budget_depense: number; budget_engage: number; budget_reste: number
  pct_execution_global: number; docs_total_cible: number; docs_total_acquis: number
  devise_reference: string; par_devise: TotalDevise[]; exercice: Exercice | null
  enveloppes: Enveloppe[]
}
interface Mouvement {
  id: number; type: string; annee: number
  source_id: number | null; source_nom: string | null
  cible_id: number | null; cible_nom: string | null
  source_avant: number | null; source_apres: number | null
  cible_avant: number | null; cible_apres: number | null
  montant: number; devise: string; note: string
  chargement_id: number | null; origine_id: number | null
  annule_le: string | null; annule_par: string | null; annule_motif: string | null
  contrepasse_id: number | null; agent_login: string; created_at: string
}
interface Rejet { ligne: number; enveloppe: string; montant: string; motif: string }
interface OperationChargement {
  ligne: number; enveloppe_id: number; enveloppe_nom: string; devise: string
  mode: string; avant: number; apres: number; delta: number; note: string
}
interface RapportChargement {
  chargement_id: number; simulation: boolean; annee: number; fichier: string; mode: string
  nb_lignes: number; nb_appliquees: number; nb_rejets: number
  operations: OperationChargement[]; rejets: Rejet[]
  fichier_deplace?: boolean; avertissement?: string
}
interface FichierDepot { nom: string; taille: number; modifie_le: string; deja_charge: boolean }
interface Depot {
  chemin: string; configure: boolean; existe: boolean; fichiers: FichierDepot[]
  message?: string; repertoire_traites?: string
}
interface Chargement {
  id: number; annee: number; source: string; fichier: string; mode_defaut: string
  statut: string; nb_lignes: number; nb_appliquees: number; nb_rejets: number
  montant_total: number; erreur: string | null; agent_login: string; created_at: string
  rapport: { rejets?: Rejet[]; operations?: OperationChargement[] } | null
}
interface Devise { code: string; libelle: string; symbole: string }

const CRITERES_LABELS: Record<string, string> = {
  section: 'Section', type_doc: 'Type doc', cote_prefix: 'Cote', localisation: 'Localisation', site_id: 'Site', genre: 'Genre',
}

const STATUT_EXERCICE: Record<string, { label: string; cls: string }> = {
  prepare: { label: 'Préparé', cls: 'bg-gray-100 text-gray-600' },
  ouvert: { label: 'Ouvert', cls: 'bg-green-100 text-green-700' },
  clos: { label: 'Clos', cls: 'bg-amber-100 text-amber-700' },
  archive: { label: 'Archivé', cls: 'bg-gray-200 text-gray-500' },
}

// Formatage monétaire : Intl connaît le nombre de décimales de chaque devise
// (le yen n'en a pas). Un code inconnu de l'environnement ferait lever Intl,
// d'où le repli sur un simple nombre suivi du code.
function money(montant: number | null | undefined, devise = 'EUR') {
  const valeur = Number(montant || 0)
  try {
    return new Intl.NumberFormat('fr-FR', { style: 'currency', currency: devise }).format(valeur)
  } catch {
    return `${valeur.toLocaleString('fr-FR')} ${devise}`
  }
}

function jour(iso: string | null | undefined) {
  if (!iso) return ''
  const d = new Date(iso)
  return isNaN(d.getTime()) ? String(iso).slice(0, 10) : d.toLocaleDateString('fr-FR')
}

function erreurAxios(e: unknown) {
  const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return detail || 'Opération refusée.'
}

function ProgressBar({ value, max, color = 'bg-primary' }: { value: number; max: number; color?: string }) {
  const pct = max > 0 ? Math.min((value / max) * 100, 100) : 0
  const over = max > 0 && value > max
  return (
    <div className="w-full bg-gray-100 rounded-full h-2.5">
      <div className={clsx('h-2.5 rounded-full transition-all', over ? 'bg-red-500' : color)} style={{ width: `${Math.min(pct, 100)}%` }} />
    </div>
  )
}

export default function PolitiqueDocumentaire() {
  const uid = useId()
  const qc = useQueryClient()
  const [annee, setAnnee] = useState(new Date().getFullYear())
  const [onglet, setOnglet] = useState<'enveloppes' | 'mouvements' | 'chargements'>('enveloppes')
  const [voirArchives, setVoirArchives] = useState(false)
  const [modal, setModal] = useState<Enveloppe | null | 'new'>(null)
  const { sites: sitesReseau, siteActif, perimetre: perimetreAgent } = useSite()
  const [filtreSite, setFiltreSite] = useState('')
  const [siteEnveloppe, setSiteEnveloppe] = useState<number | null>(null)
  const [erreurEnveloppe, setErreurEnveloppe] = useState('')
  const [form, setForm] = useState({ nom: '', parent_id: '', criteres_section: '', criteres_type_doc: '', criteres_cote_prefix: '', criteres_genre: '', montant_cible: '', docs_cible: '', taux_renouvellement_cible: '', notes: '', terme_thesaurus_id: '', devise: '' })
  const [showReconduire, setShowReconduire] = useState(false)
  const [reconduireAjust, setReconduireAjust] = useState('0')
  const [showTransfert, setShowTransfert] = useState(false)
  const [transfert, setTransfert] = useState({ source_id: '', cible_id: '', montant: '', note: '' })
  const [showChargement, setShowChargement] = useState(false)
  const [chargement, setChargement] = useState({ nom_fichier: '', mode: 'remplacer' })
  const [fichierLocal, setFichierLocal] = useState<File | null>(null)
  const [rapport, setRapport] = useState<RapportChargement | null>(null)
  const [showExercice, setShowExercice] = useState(false)
  const [formExercice, setFormExercice] = useState({ libelle: '', date_debut: '', date_fin: '', devise: 'EUR', ouverture_anticipee_jours: '', notes: '' })
  const [messageExercice, setMessageExercice] = useState('')

  const { data: synthese } = useQuery<Synthese>({
    queryKey: ['poldoc-synthese', annee],
    queryFn: () => axios.get(`/api/poldoc/synthese/${annee}`).then(r => r.data),
  })

  // Liste plate pour le sélecteur de parent
  const { data: envData } = useQuery({
    queryKey: ['poldoc-enveloppes', annee],
    queryFn: () => axios.get(`/api/poldoc/enveloppes?annee=${annee}`).then(r => r.data),
  })
  const allEnveloppes: Enveloppe[] = envData?.flat ?? []

  const { data: exercices = [] } = useQuery<Exercice[]>({
    queryKey: ['poldoc-exercices', voirArchives],
    queryFn: () => axios.get(`/api/poldoc/exercices?inclure_archives=${voirArchives}`).then(r => r.data),
  })
  // L'exercice affiché est lu pour lui-même : celui de l'année choisie peut être
  // archivé, donc absent de la liste courante, et la fiche porte des valeurs
  // calculées que la synthèse ne rend pas, dont la date d'ouverture possible.
  const { data: exerciceCourant } = useQuery<Exercice | null>({
    queryKey: ['poldoc-exercice', annee],
    queryFn: () => axios.get(`/api/poldoc/exercices/${annee}`).then(r => r.data).catch(() => null),
  })
  const exercice = exerciceCourant ?? null
  const enEcriture = !exercice || exercice.statut === 'prepare' || exercice.statut === 'ouvert'

  const { data: devises } = useQuery<{ defaut: string; devises: Devise[] }>({
    queryKey: ['poldoc-devises'],
    queryFn: () => axios.get('/api/poldoc/devises').then(r => r.data),
  })

  const { data: mouvements = [] } = useQuery<Mouvement[]>({
    queryKey: ['poldoc-mouvements', annee],
    queryFn: () => axios.get(`/api/poldoc/mouvements?annee=${annee}`).then(r => r.data),
  })

  const { data: chargements = [] } = useQuery<Chargement[]>({
    queryKey: ['poldoc-chargements', annee],
    queryFn: () => axios.get(`/api/poldoc/chargements?annee=${annee}`).then(r => r.data),
  })

  const { data: depot } = useQuery<Depot>({
    queryKey: ['poldoc-depot'],
    queryFn: () => axios.get('/api/poldoc/credits/depot').then(r => r.data),
    enabled: showChargement,
  })

  // Tris des tableaux : listes entièrement chargées côté navigateur.
  const { sorted: deviseTriees, sort: sortDevise, toggle: trierDevise } =
    useSort<TotalDevise>(synthese?.par_devise ?? [], '', 'asc', {
      devise_libelle: (d: TotalDevise) => `${d.devise} ${d.libelle}`,
    })
  const { sorted: mouvementsTries, sort: sortMouvements, toggle: trierMouvements } =
    useSort<Mouvement>(mouvements, 'created_at', 'desc', {
      source_cible: (m: Mouvement) => `${m.source_nom || ''} ${m.cible_nom || ''}`,
    })
  const { sorted: chargementsTries, sort: sortChargements, toggle: trierChargements } =
    useSort<Chargement>(chargements, 'created_at', 'desc')
  const { sorted: operationsTriees, sort: sortOperations, toggle: trierOperations } =
    useSort<OperationChargement>(rapport?.operations ?? [], 'ligne')
  const { sorted: rejetsTries, sort: sortRejets, toggle: trierRejets } =
    useSort<Rejet>(rapport?.rejets ?? [], 'ligne')

  // Thesaurus data for linking enveloppes to thesaurus terms
  interface ThTree { id: number; libelle: string; children: ThTree[] }
  interface ThDef { id: number; nom: string; termes: ThTree[] }
  const { data: thesauri = [] } = useQuery<ThDef[]>({
    queryKey: ['public-thesaurus'],
    queryFn: () => axios.get('/api/public/thesaurus').then(r => r.data),
  })
  const flattenTh = (nodes: ThTree[], prefix = ''): { id: number; label: string }[] => {
    const res: { id: number; label: string }[] = []
    for (const n of nodes) {
      const label = prefix ? `${prefix} > ${n.libelle}` : n.libelle
      res.push({ id: n.id, label })
      if (n.children?.length) res.push(...flattenTh(n.children, label))
    }
    return res
  }

  const rafraichir = () => {
    qc.invalidateQueries({ queryKey: ['poldoc-synthese'] })
    qc.invalidateQueries({ queryKey: ['poldoc-enveloppes'] })
    qc.invalidateQueries({ queryKey: ['poldoc-exercices'] })
    qc.invalidateQueries({ queryKey: ['poldoc-exercice'] })
    qc.invalidateQueries({ queryKey: ['poldoc-mouvements'] })
    qc.invalidateQueries({ queryKey: ['poldoc-chargements'] })
  }

  const saveMut = useMutation({
    mutationFn: (body: typeof form) => {
      const criteres: Record<string, string> = {}
      if (body.criteres_section) criteres.section = body.criteres_section
      if (body.criteres_type_doc) criteres.type_doc = body.criteres_type_doc
      if (body.criteres_cote_prefix) criteres.cote_prefix = body.criteres_cote_prefix
      if (body.criteres_genre) criteres.genre = body.criteres_genre
      const payload = { site_id: siteEnveloppe, nom: body.nom, parent_id: body.parent_id ? Number(body.parent_id) : null, criteres, annee, montant_cible: Number(body.montant_cible || 0), docs_cible: Number(body.docs_cible || 0), taux_renouvellement_cible: body.taux_renouvellement_cible ? Number(body.taux_renouvellement_cible) : null, notes: body.notes, terme_thesaurus_id: body.terme_thesaurus_id ? Number(body.terme_thesaurus_id) : null, devise: body.devise || null }
      return modal && modal !== 'new' && (modal as Enveloppe).id
        ? axios.put(`/api/poldoc/enveloppes/${(modal as Enveloppe).id}`, payload)
        : axios.post('/api/poldoc/enveloppes', payload)
    },
    onSuccess: () => { rafraichir(); setModal(null); setErreurEnveloppe('') },
    onError: (e: any) => setErreurEnveloppe(e?.response?.data?.detail ?? "L'enregistrement a échoué"),
  })
  const deleteMut = useMutation({
    mutationFn: (eid: number) => axios.delete(`/api/poldoc/enveloppes/${eid}`),
    onSuccess: () => rafraichir(),
    onError: (e) => notifier(erreurAxios(e), 'erreur'),
  })
  const reconduireMut = useMutation({
    mutationFn: () => axios.post(`/api/poldoc/reconduire/${annee}/${annee + 1}?ajustement_pct=${reconduireAjust}`),
    onSuccess: () => { rafraichir(); setShowReconduire(false); setAnnee(annee + 1) },
  })
  const transfertMut = useMutation({
    mutationFn: () => axios.post('/api/poldoc/transferts', {
      source_id: Number(transfert.source_id), cible_id: Number(transfert.cible_id),
      montant: Number(transfert.montant), note: transfert.note,
    }),
    onSuccess: () => { rafraichir(); setShowTransfert(false); setTransfert({ source_id: '', cible_id: '', montant: '', note: '' }) },
  })
  const contrepasserMut = useMutation({
    mutationFn: ({ id, motif }: { id: number; motif: string }) =>
      axios.post(`/api/poldoc/mouvements/${id}/contrepasser`, { motif }),
    onSuccess: () => rafraichir(),
    onError: (e) => notifier(erreurAxios(e), 'erreur'),
  })
  const chargerMut = useMutation({
    mutationFn: async (simulation: boolean) => {
      const params = new URLSearchParams({ annee: String(annee), simulation: String(simulation), mode: chargement.mode })
      if (fichierLocal) {
        const data = new FormData()
        data.append('fichier', fichierLocal)
        return axios.post(`/api/poldoc/credits/charger?${params}`, data).then(r => r.data)
      }
      params.set('nom_fichier', chargement.nom_fichier)
      return axios.post(`/api/poldoc/credits/charger?${params}`).then(r => r.data)
    },
    onSuccess: (data: RapportChargement) => { setRapport(data); if (!data.simulation) rafraichir() },
  })
  const annulerChargementMut = useMutation({
    mutationFn: (cid: number) => axios.post(`/api/poldoc/chargements/${cid}/annuler`, { motif: 'Fichier erroné' }),
    onSuccess: () => rafraichir(),
    onError: (e) => notifier(erreurAxios(e), 'erreur'),
  })
  const exerciceMut = useMutation({
    mutationFn: ({ action, force }: { action: string; force?: boolean }) =>
      axios.post(`/api/poldoc/exercices/${annee}/${action}${force ? '?force=true' : ''}`),
    onSuccess: () => { setMessageExercice(''); rafraichir() },
    onError: (e) => setMessageExercice(erreurAxios(e)),
  })
  const sauverExerciceMut = useMutation({
    mutationFn: () => {
      const payload = {
        annee, libelle: formExercice.libelle, date_debut: formExercice.date_debut,
        date_fin: formExercice.date_fin, devise: formExercice.devise,
        ouverture_anticipee_jours: formExercice.ouverture_anticipee_jours === ''
          ? null : Number(formExercice.ouverture_anticipee_jours),
        notes: formExercice.notes,
      }
      return exercice
        ? axios.put(`/api/poldoc/exercices/${annee}`, payload)
        : axios.post('/api/poldoc/exercices', payload)
    },
    onSuccess: () => { setShowExercice(false); rafraichir() },
    onError: (e) => setMessageExercice(erreurAxios(e)),
  })

  const deviseParDefaut = exercice?.devise || devises?.defaut || 'EUR'
  const openNew = (parentId?: number) => {
    const parent = parentId ? allEnveloppes.find(e => e.id === parentId) : null
    setSiteEnveloppe(parent?.site_id ?? (perimetreAgent?.acquisitions_cloisonnees ? siteActif?.id ?? null : null))
    setErreurEnveloppe('')
    setForm({ nom: '', parent_id: parentId ? String(parentId) : '', criteres_section: '', criteres_type_doc: '', criteres_cote_prefix: '', criteres_genre: '', montant_cible: '', docs_cible: '', taux_renouvellement_cible: '', notes: '', terme_thesaurus_id: '', devise: parent?.devise || deviseParDefaut })
    setModal('new')
  }
  const openEdit = (env: Enveloppe) => {
    setSiteEnveloppe(env.site_id ?? null)
    setErreurEnveloppe('')
    setForm({ nom: env.nom, parent_id: env.parent_id ? String(env.parent_id) : '', criteres_section: env.criteres?.section || '', criteres_type_doc: env.criteres?.type_doc || '', criteres_cote_prefix: env.criteres?.cote_prefix || '', criteres_genre: env.criteres?.genre || '', montant_cible: String(env.montant_cible || ''), docs_cible: String(env.docs_cible || ''), taux_renouvellement_cible: env.taux_renouvellement_cible ? String(env.taux_renouvellement_cible) : '', notes: env.notes || '', terme_thesaurus_id: env.terme_thesaurus_id ? String(env.terme_thesaurus_id) : '', devise: env.devise || deviseParDefaut })
    setModal(env)
  }
  const openExercice = () => {
    setMessageExercice('')
    setFormExercice({
      libelle: exercice?.libelle || `Exercice ${annee}`,
      date_debut: (exercice?.date_debut || `${annee}-01-01`).slice(0, 10),
      date_fin: (exercice?.date_fin || `${annee}-12-31`).slice(0, 10),
      devise: exercice?.devise || deviseParDefaut,
      ouverture_anticipee_jours: exercice?.ouverture_anticipee_jours == null ? '' : String(exercice.ouverture_anticipee_jours),
      notes: exercice?.notes || '',
    })
    setShowExercice(true)
  }

  const inputCls = "w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"
  const parentDeSaisie = form.parent_id ? allEnveloppes.find(e => e.id === Number(form.parent_id)) : null
  const envSource = allEnveloppes.find(e => e.id === Number(transfert.source_id))
  const envCible = allEnveloppes.find(e => e.id === Number(transfert.cible_id))

  const anneesSelecteur = Array.from(new Set([
    ...exercices.map(e => e.annee),
    ...Array.from({ length: 4 }, (_, i) => new Date().getFullYear() + 1 - i),
    annee,
  ])).sort((a, b) => b - a)

  function renderTree(nodes: (Enveloppe & { children?: Enveloppe[] })[], depth: number): React.ReactNode {
    return nodes.map((env) => {
      const ex = env.execution
      if (!ex) return null
      const alert = ex.pct_execution > 90
      const children = (env as { children?: Enveloppe[] }).children ?? []
      const hasChildren = children.length > 0
      return (
        <div key={env.id}>
          <div className={clsx('bg-white rounded-xl border p-4 shadow-card', alert ? 'border-red-200' : 'border-gray-100')}
            style={{ marginLeft: depth * 24 }}>
            <div className="flex items-center justify-between mb-2">
              <div>
                <h3 className={clsx('font-semibold text-gray-900 flex items-center gap-2', depth > 0 && 'text-sm')}>
                  {depth > 0 && <span className="text-gray-300">└</span>}
                  {env.nom}
                  {alert && <AlertTriangle size={14} className="text-red-500" />}
                  {hasChildren && <span className="text-[10px] text-gray-400 font-normal">({children.length} sous-enveloppes)</span>}
                </h3>
                <div className="flex gap-2 mt-0.5 flex-wrap">
                  {Object.entries(env.criteres || {}).map(([k, v]) => (
                    <span key={k} className="text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded-full">{CRITERES_LABELS[k] || k}: {String(v)}</span>
                  ))}
                  {env.devise && env.devise !== (synthese?.devise_reference || 'EUR') && (
                    <span className="text-[10px] bg-amber-100 text-amber-700 px-2 py-0.5 rounded-full">Devise : {env.devise}</span>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-1">
                <button onClick={() => openNew(env.id)} title="Ajouter sous-enveloppe" disabled={!enEcriture}
                  className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary disabled:opacity-30"><Plus size={14} /></button>
                <button onClick={() => openEdit(env)} title="Modifier l'enveloppe" disabled={!enEcriture}
                  className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary disabled:opacity-30"><Edit size={14} /></button>
                <button onClick={async () => { if (await demander(`Supprimer « ${env.nom} » ?`, 'Supprimer')) deleteMut.mutate(env.id) }} title="Supprimer l'enveloppe" disabled={!enEcriture}
                  className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500 disabled:opacity-30"><Trash2 size={14} /></button>
              </div>
            </div>

            <div className="grid grid-cols-4 gap-3 text-xs mb-2">
              <div><span className="text-gray-400">Crédits ouverts</span><p className="font-semibold text-gray-800">{money(env.montant_cible, env.devise)}</p></div>
              <div><span className="text-gray-400">Dépensé</span><p className="font-semibold text-green-600">{money(ex.depense, env.devise)}</p></div>
              <div><span className="text-gray-400">Engagé</span><p className="font-semibold text-amber-500">{money(ex.engage, env.devise)}</p></div>
              <div><span className="text-gray-400">Reste</span><p className={clsx('font-semibold', (ex.reste ?? 0) >= 0 ? 'text-gray-800' : 'text-red-500')}>{money(ex.reste ?? 0, env.devise)}</p></div>
            </div>
            <ProgressBar value={ex.depense + ex.engage} max={Number(env.montant_cible || 0)} color={alert ? 'bg-red-500' : 'bg-primary'} />
            <div className="flex justify-between mt-1 text-[10px] text-gray-400">
              <span>{ex.pct_execution}% exécuté{ex.abonnements && ex.abonnements.nombre > 0 && ` · dont ${ex.abonnements.nombre} abonnement${ex.abonnements.nombre > 1 ? 's' : ''} : ${money(ex.abonnements.montant, env.devise)}`}</span>
              <span>{ex.docs_acquis}/{env.docs_cible || '∞'} docs</span>
            </div>
          </div>
          {hasChildren && <div className="space-y-2 mt-2">{renderTree(children as (Enveloppe & { children?: Enveloppe[] })[], depth + 1)}</div>}
        </div>
      )
    })
  }

  const statut = STATUT_EXERCICE[exercice?.statut || 'prepare']

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3"><Wallet size={24} className="text-primary" /> Politique documentaire</h1>
          <p className="text-sm text-gray-400 mt-1">Pilotage budgétaire des acquisitions</p>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <div>
            <label htmlFor={`${uid}-annee`} className="sr-only">Exercice affiché</label>
            <select id={`${uid}-annee`} value={annee} onChange={e => setAnnee(Number(e.target.value))} className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
              {anneesSelecteur.map(y => {
                const ex = exercices.find(e => e.annee === y)
                return <option key={y} value={y}>{y}{ex ? ` : ${STATUT_EXERCICE[ex.statut].label.toLowerCase()}` : ''}</option>
              })}
            </select>
          </div>
          <label htmlFor={`${uid}-archives`} className="flex items-center gap-1.5 text-xs text-gray-500">
            <input id={`${uid}-archives`} type="checkbox" checked={voirArchives} onChange={e => setVoirArchives(e.target.checked)} />
            Exercices archivés
          </label>
          <button onClick={() => setShowReconduire(true)} className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50">
            <Copy size={14} /> Reconduire → {annee + 1}
          </button>
          <button onClick={() => openNew()} disabled={!enEcriture}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90 disabled:opacity-40">
            <Plus size={15} /> Nouvelle enveloppe
          </button>
        </div>
      </div>

      {/* Bandeau de l'exercice : statut, période fiscale et opérations de crédits */}
      <div className="bg-white rounded-2xl shadow-card p-4 mb-4">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <div className="flex items-center gap-3 flex-wrap">
            <span className={clsx('text-xs px-2.5 py-1 rounded-full font-medium', statut.cls)}>{statut.label}</span>
            <span className="text-sm text-gray-600">
              {exercice?.libelle || `Exercice ${annee}`} · période du {jour(exercice?.date_debut)} au {jour(exercice?.date_fin)}
            </span>
            {exercice?.statut === 'prepare' && (
              <span className="text-xs text-gray-400">ouvrable à partir du {jour(exercice.ouvrable_a_partir_du)}</span>
            )}
            {exercice?.statut === 'clos' && exercice.clos_par && (
              <span className="text-xs text-gray-400">clos le {jour(exercice.clos_le)} par {exercice.clos_par}</span>
            )}
            {exercice?.statut === 'archive' && (
              <span className="text-xs text-gray-400">archivé le {jour(exercice.archive_le)} : reste reconductible</span>
            )}
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <button onClick={openExercice} className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg text-xs hover:bg-gray-50">
              <CalendarClock size={13} /> Période fiscale
            </button>
            {(!exercice || exercice.statut === 'prepare') && (
              <button onClick={() => exerciceMut.mutate({ action: 'ouvrir' })}
                className="flex items-center gap-1.5 bg-green-600 text-white px-3 py-1.5 rounded-lg text-xs hover:bg-green-700">
                <Unlock size={13} /> Ouvrir l'exercice
              </button>
            )}
            {exercice?.statut === 'ouvert' && (
              <button onClick={() => exerciceMut.mutate({ action: 'clore' })}
                className="flex items-center gap-1.5 border border-amber-200 text-amber-700 px-3 py-1.5 rounded-lg text-xs hover:bg-amber-50">
                <Lock size={13} /> Clore l'exercice
              </button>
            )}
            {exercice?.statut === 'clos' && (
              <>
                <button onClick={() => exerciceMut.mutate({ action: 'rouvrir' })}
                  className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg text-xs hover:bg-gray-50">
                  <Unlock size={13} /> Rouvrir
                </button>
                <button onClick={() => exerciceMut.mutate({ action: 'archiver' })}
                  className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg text-xs hover:bg-gray-50">
                  <Archive size={13} /> Archiver
                </button>
              </>
            )}
            {exercice?.statut === 'archive' && (
              <button onClick={() => exerciceMut.mutate({ action: 'desarchiver' })}
                className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg text-xs hover:bg-gray-50">
                <ArchiveRestore size={13} /> Désarchiver
              </button>
            )}
            <button onClick={() => { setShowTransfert(true); setTransfert({ source_id: '', cible_id: '', montant: '', note: '' }) }}
              disabled={!enEcriture}
              className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg text-xs hover:bg-gray-50 disabled:opacity-40">
              <ArrowLeftRight size={13} /> Transférer des crédits
            </button>
            <button onClick={() => { setShowChargement(true); setRapport(null); setFichierLocal(null); setChargement({ nom_fichier: '', mode: 'remplacer' }) }}
              disabled={!enEcriture}
              className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg text-xs hover:bg-gray-50 disabled:opacity-40">
              <Upload size={13} /> Charger des crédits
            </button>
          </div>
        </div>
        {messageExercice && (
          <p className="mt-3 text-xs text-red-600 bg-red-50 border border-red-100 rounded-lg px-3 py-2">
            {messageExercice}
            {exerciceMut.variables?.action === 'ouvrir' && !exerciceMut.variables?.force && (
              <button onClick={() => exerciceMut.mutate({ action: 'ouvrir', force: true })} className="ml-2 underline font-medium">
                Ouvrir quand même (administrateur général)
              </button>
            )}
            {exerciceMut.variables?.action === 'clore' && !exerciceMut.variables?.force && (
              <button onClick={() => exerciceMut.mutate({ action: 'clore', force: true })} className="ml-2 underline font-medium">
                Clore quand même (administrateur général)
              </button>
            )}
          </p>
        )}
      </div>

      {/* Onglets */}
      <div className="flex gap-1 mb-5 border-b border-gray-100">
        {([['enveloppes', 'Enveloppes'], ['mouvements', 'Mouvements de crédits'], ['chargements', 'Chargements']] as const).map(([cle, libelle]) => (
          <button key={cle} onClick={() => setOnglet(cle)}
            className={clsx('px-4 py-2 text-sm border-b-2 -mb-px', onglet === cle ? 'border-primary text-primary font-medium' : 'border-transparent text-gray-500 hover:text-gray-800')}>
            {libelle}
          </button>
        ))}
      </div>

      {onglet === 'enveloppes' && (
        <>
          {/* Synthèse globale */}
          {synthese && (
            <div className="bg-white rounded-2xl shadow-card p-5 mb-6">
              <div className="grid grid-cols-4 gap-6 mb-4">
                <div className="text-center">
                  <p className="text-2xl font-bold text-primary">{money(synthese.budget_total_cible, synthese.devise_reference)}</p>
                  <p className="text-xs text-gray-400">Crédits ouverts</p>
                </div>
                <div className="text-center">
                  <p className="text-2xl font-bold text-green-600">{money(synthese.budget_depense, synthese.devise_reference)}</p>
                  <p className="text-xs text-gray-400">Dépensé</p>
                </div>
                <div className="text-center">
                  <p className="text-2xl font-bold text-amber-500">{money(synthese.budget_engage, synthese.devise_reference)}</p>
                  <p className="text-xs text-gray-400">Engagé</p>
                </div>
                <div className="text-center">
                  <p className={clsx('text-2xl font-bold', synthese.budget_reste >= 0 ? 'text-gray-800' : 'text-red-500')}>{money(synthese.budget_reste, synthese.devise_reference)}</p>
                  <p className="text-xs text-gray-400">Reste</p>
                </div>
              </div>
              <ProgressBar value={synthese.budget_depense + synthese.budget_engage} max={synthese.budget_total_cible} />
              <p className="text-xs text-gray-400 mt-1 text-right">{synthese.pct_execution_global}% exécuté · {synthese.docs_total_acquis}/{synthese.docs_total_cible} documents</p>
              {(synthese.par_devise?.length ?? 0) > 1 && (
                <div className="mt-4 pt-4 border-t border-gray-100">
                  <p className="text-xs text-gray-500 mb-2">Les totaux ci-dessus sont exprimés en {synthese.devise_reference}. Les autres devises sont présentées séparément : aucune conversion n'est appliquée.</p>
                  <table className="w-full text-xs">
                    <thead><tr className="text-gray-400 text-left">
                      <SortHeader label="Devise" sortKey="devise_libelle" sort={sortDevise} onSort={trierDevise} className="py-1 font-medium" />
                      <SortHeader label="Enveloppes" sortKey="nb_enveloppes" sort={sortDevise} onSort={trierDevise} className="font-medium" />
                      <SortHeader label="Crédits" sortKey="cible" sort={sortDevise} onSort={trierDevise} className="font-medium text-right" />
                      <SortHeader label="Dépensé" sortKey="depense" sort={sortDevise} onSort={trierDevise} className="font-medium text-right" />
                      <SortHeader label="Engagé" sortKey="engage" sort={sortDevise} onSort={trierDevise} className="font-medium text-right" />
                      <SortHeader label="Reste" sortKey="reste" sort={sortDevise} onSort={trierDevise} className="font-medium text-right" />
                    </tr></thead>
                    <tbody>
                      {deviseTriees.map(d => (
                        <tr key={d.devise} className="border-t border-gray-50">
                          <td className="py-1.5 text-gray-700">{d.devise} : {d.libelle}</td>
                          <td className="text-gray-500">{d.nb_enveloppes}</td>
                          <td className="text-right text-gray-800">{money(d.cible, d.devise)}</td>
                          <td className="text-right text-green-600">{money(d.depense, d.devise)}</td>
                          <td className="text-right text-amber-500">{money(d.engage, d.devise)}</td>
                          <td className="text-right text-gray-800">{money(d.reste, d.devise)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* Enveloppes : rendu arborescent */}
          <div className="space-y-3">
            {renderTree((synthese?.enveloppes ?? []) as (Enveloppe & { children?: Enveloppe[] })[], 0)}
            {(synthese?.enveloppes ?? []).length === 0 && (
              <div className="py-16 text-center text-gray-300 text-sm"><Wallet size={40} className="mx-auto mb-3 opacity-30" />Aucune enveloppe pour {annee}</div>
            )}
          </div>
        </>
      )}

      {onglet === 'mouvements' && (
        <div className="bg-white rounded-2xl shadow-card overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-gray-400 text-xs">
              <tr>
                <SortHeader label="Date" sortKey="created_at" sort={sortMouvements} onSort={trierMouvements} className="text-left px-4 py-2 font-medium" />
                <SortHeader label="Nature" sortKey="type" sort={sortMouvements} onSort={trierMouvements} className="text-left px-4 py-2 font-medium" />
                <SortHeader label="De → vers" sortKey="source_cible" sort={sortMouvements} onSort={trierMouvements} className="text-left px-4 py-2 font-medium" />
                <SortHeader label="Montant" sortKey="montant" sort={sortMouvements} onSort={trierMouvements} className="text-right px-4 py-2 font-medium" />
                <SortHeader label="Note de transaction" sortKey="note" sort={sortMouvements} onSort={trierMouvements} className="text-left px-4 py-2 font-medium" />
                <SortHeader label="Agent" sortKey="agent_login" sort={sortMouvements} onSort={trierMouvements} className="text-left px-4 py-2 font-medium" />
                <th className="px-4 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {mouvementsTries.map(m => (
                <tr key={m.id} className={clsx('border-t border-gray-50', m.annule_le && 'text-gray-400 line-through')}>
                  <td className="px-4 py-2 whitespace-nowrap">{jour(m.created_at)}</td>
                  <td className="px-4 py-2">
                    {m.type === 'transfert' ? 'Transfert' : m.type === 'chargement' ? 'Chargement' : 'Contrepassation'}
                    {m.chargement_id && <span className="text-[10px] text-gray-400"> · lot n° {m.chargement_id}</span>}
                  </td>
                  <td className="px-4 py-2">{m.source_nom || ''} → {m.cible_nom || ''}</td>
                  <td className="px-4 py-2 text-right whitespace-nowrap">{money(m.montant, m.devise)}</td>
                  <td className="px-4 py-2 text-gray-500">{m.note}</td>
                  <td className="px-4 py-2 text-gray-500">{m.agent_login}</td>
                  <td className="px-4 py-2 text-right">
                    {!m.annule_le && m.type !== 'contrepassation' && (
                      <button onClick={async () => {
                        const motif = (await saisir('Motif de la contrepassation ?')) ?? ''
                        contrepasserMut.mutate({ id: m.id, motif })
                      }} title="Contrepasser ce mouvement"
                        className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary no-underline"><RotateCcw size={14} /></button>
                    )}
                    {m.annule_le && <span className="text-[10px]">contrepassé n° {m.contrepasse_id}</span>}
                  </td>
                </tr>
              ))}
              {mouvements.length === 0 && (
                <tr><td colSpan={7} className="py-12 text-center text-gray-300 text-sm">Aucun mouvement de crédits sur {annee}</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {onglet === 'chargements' && (
        <div className="bg-white rounded-2xl shadow-card overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-gray-400 text-xs">
              <tr>
                <SortHeader label="Date" sortKey="created_at" sort={sortChargements} onSort={trierChargements} className="text-left px-4 py-2 font-medium" />
                <SortHeader label="Fichier" sortKey="fichier" sort={sortChargements} onSort={trierChargements} className="text-left px-4 py-2 font-medium" />
                <SortHeader label="Origine" sortKey="source" sort={sortChargements} onSort={trierChargements} className="text-left px-4 py-2 font-medium" />
                <SortHeader label="État" sortKey="statut" sort={sortChargements} onSort={trierChargements} className="text-left px-4 py-2 font-medium" />
                <SortHeader label="Lignes" sortKey="nb_lignes" sort={sortChargements} onSort={trierChargements} className="text-right px-4 py-2 font-medium" />
                <SortHeader label="Appliquées" sortKey="nb_appliquees" sort={sortChargements} onSort={trierChargements} className="text-right px-4 py-2 font-medium" />
                <SortHeader label="Rejets" sortKey="nb_rejets" sort={sortChargements} onSort={trierChargements} className="text-right px-4 py-2 font-medium" />
                <th className="px-4 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {chargementsTries.map(c => (
                <tr key={c.id} className="border-t border-gray-50">
                  <td className="px-4 py-2 whitespace-nowrap">{jour(c.created_at)}</td>
                  <td className="px-4 py-2">{c.fichier}{c.erreur && <span className="block text-[11px] text-red-500">{c.erreur}</span>}</td>
                  <td className="px-4 py-2 text-gray-500">{c.source === 'depot' ? 'Dépôt serveur' : 'Téléversement'}</td>
                  <td className="px-4 py-2">
                    <span className={clsx('text-[11px] px-2 py-0.5 rounded-full',
                      c.statut === 'applique' ? 'bg-green-100 text-green-700' : c.statut === 'echec' ? 'bg-red-100 text-red-600' : 'bg-gray-100 text-gray-500')}>
                      {c.statut === 'applique' ? 'Appliqué' : c.statut === 'echec' ? 'Échec' : 'Simulation'}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-right">{c.nb_lignes}</td>
                  <td className="px-4 py-2 text-right">{c.nb_appliquees}</td>
                  <td className={clsx('px-4 py-2 text-right', c.nb_rejets > 0 && 'text-red-500 font-medium')}>{c.nb_rejets}</td>
                  <td className="px-4 py-2 text-right whitespace-nowrap">
                    {c.nb_rejets > 0 && (
                      <a href={`/api/poldoc/chargements/${c.id}/rejets.csv`} title="Rapport de rejets"
                        className="inline-block p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary"><Download size={14} /></a>
                    )}
                    {c.statut === 'applique' && (
                      <button onClick={async () => { if (await demander('Annuler ce chargement et rétablir les dotations précédentes ?')) annulerChargementMut.mutate(c.id) }}
                        title="Annuler ce chargement"
                        className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary"><RotateCcw size={14} /></button>
                    )}
                  </td>
                </tr>
              ))}
              {chargements.length === 0 && (
                <tr><td colSpan={8} className="py-12 text-center text-gray-300 text-sm">Aucun chargement de crédits sur {annee}</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Modal enveloppe */}
      {modal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setModal(null)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4 max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900">{modal === 'new' ? 'Nouvelle' : 'Modifier l\''} enveloppe</h2>
              <button onClick={() => setModal(null)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>
            <div className="space-y-3">
              {erreurEnveloppe && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{erreurEnveloppe}</p>}
              {sitesReseau.length > 1 && (
                <div><label htmlFor={`${uid}-bib`} className="text-xs text-gray-500 mb-1 block">Bibliothèque</label>
                  <ChoixBibliotheque id={`${uid}-bib`} valeur={siteEnveloppe} commun="Budget commun au réseau"
                    onChange={setSiteEnveloppe} className={inputCls} />
                  <p className="text-[11px] text-gray-400 mt-1">Le budget d'une bibliothèque ne compte que ses exemplaires et ses commandes.</p>
                </div>
              )}
              <div><label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Nom *</label><input id={`${uid}-1`} value={form.nom} onChange={e => setForm(f => ({ ...f, nom: e.target.value }))} className={inputCls} autoFocus placeholder="Ex : BD Jeunesse" /></div>
              <div><label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Enveloppe parente</label>
                <select id={`${uid}-2`} value={form.parent_id} onChange={e => {
                  const parent = allEnveloppes.find(x => x.id === Number(e.target.value))
                  setForm(f => ({ ...f, parent_id: e.target.value, devise: parent?.devise || f.devise }))
                }} className={inputCls}>
                  <option value="">Racine, aucun parent</option>
                  {allEnveloppes.filter(e => modal !== 'new' ? e.id !== (modal as Enveloppe)?.id : true).map(e => (
                    <option key={e.id} value={e.id}>{e.nom}</option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-4 gap-3">
                <div><label htmlFor={`${uid}-genre`} className="text-xs text-gray-500 mb-1 block">Genre</label><input id={`${uid}-genre`} value={form.criteres_genre} onChange={e => setForm(f => ({ ...f, criteres_genre: e.target.value }))} className={inputCls} placeholder="Policier" /></div>
                <div><label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Section</label><input id={`${uid}-3`} value={form.criteres_section} onChange={e => setForm(f => ({ ...f, criteres_section: e.target.value }))} className={inputCls} placeholder="Jeunesse" /></div>
                <div><label htmlFor={`${uid}-4`} className="text-xs text-gray-500 mb-1 block">Type doc</label><input id={`${uid}-4`} value={form.criteres_type_doc} onChange={e => setForm(f => ({ ...f, criteres_type_doc: e.target.value }))} className={inputCls} placeholder="monographie" /></div>
                <div><label htmlFor={`${uid}-5`} className="text-xs text-gray-500 mb-1 block">Préfixe cote</label><input id={`${uid}-5`} value={form.criteres_cote_prefix} onChange={e => setForm(f => ({ ...f, criteres_cote_prefix: e.target.value }))} className={inputCls} placeholder="BD" /></div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div><label htmlFor={`${uid}-6`} className="text-xs text-gray-500 mb-1 block">Crédits ouverts</label><input id={`${uid}-6`} type="number" step="0.01" value={form.montant_cible} onChange={e => setForm(f => ({ ...f, montant_cible: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-7`} className="text-xs text-gray-500 mb-1 block">Docs cible</label><input id={`${uid}-7`} type="number" value={form.docs_cible} onChange={e => setForm(f => ({ ...f, docs_cible: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-8`} className="text-xs text-gray-500 mb-1 block">Taux renouv. %</label><input id={`${uid}-8`} type="number" step="0.1" value={form.taux_renouvellement_cible} onChange={e => setForm(f => ({ ...f, taux_renouvellement_cible: e.target.value }))} className={inputCls} /></div>
              </div>
              <div>
                <label htmlFor={`${uid}-devise`} className="text-xs text-gray-500 mb-1 block">Devise du compte</label>
                <select id={`${uid}-devise`} value={form.devise} disabled={!!parentDeSaisie}
                  onChange={e => setForm(f => ({ ...f, devise: e.target.value }))} className={clsx(inputCls, parentDeSaisie && 'bg-gray-50 text-gray-400')}>
                  {(devises?.devises ?? [{ code: 'EUR', libelle: 'Euro', symbole: '€' }]).map(d => (
                    <option key={d.code} value={d.code}>{d.code} : {d.libelle}</option>
                  ))}
                  {form.devise && !(devises?.devises ?? []).some(d => d.code === form.devise) && (
                    <option value={form.devise}>{form.devise}</option>
                  )}
                </select>
                <p className="text-[10px] text-gray-400 mt-0.5">
                  {parentDeSaisie
                    ? `Reprise de l'enveloppe parente « ${parentDeSaisie.nom} » : une arborescence tient ses crédits dans une seule devise.`
                    : 'Les crédits de cette enveloppe et de ses sous-enveloppes sont tenus dans cette devise.'}
                </p>
              </div>
              <div><label htmlFor={`${uid}-9`} className="text-xs text-gray-500 mb-1 block">Notes</label><textarea id={`${uid}-9`} value={form.notes} onChange={e => setForm(f => ({ ...f, notes: e.target.value }))} rows={2} className={inputCls + ' resize-none'} /></div>
              {thesauri.length > 0 && (
                <div>
                  <label htmlFor={`${uid}-10`} className="text-xs text-gray-500 mb-1 block">Terme thesaurus cible</label>
                  <select id={`${uid}-10`} value={form.terme_thesaurus_id} onChange={e => setForm(f => ({ ...f, terme_thesaurus_id: e.target.value }))} className={inputCls}>
                    <option value="">Aucun</option>
                    {thesauri.map(th => (
                      <optgroup key={th.id} label={th.nom}>
                        {flattenTh(th.termes).map(opt => (
                          <option key={opt.id} value={opt.id}>{opt.label}</option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                  <p className="text-[10px] text-gray-400 mt-0.5">Ex. : "15% du budget sur Roman policier"</p>
                </div>
              )}
              {saveMut.isError && <p className="text-xs text-red-500">{erreurAxios(saveMut.error)}</p>}
              <div className="flex gap-3 pt-2">
                <button onClick={() => setModal(null)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Annuler</button>
                <button onClick={() => saveMut.mutate(form)} disabled={!form.nom.trim()}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Enregistrer</button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Modal reconduction */}
      {showReconduire && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowReconduire(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-sm w-full mx-4" onClick={e => e.stopPropagation()}>
            <h2 className="font-semibold text-gray-900 mb-4">Reconduire {annee} → {annee + 1}</h2>
            <p className="text-sm text-gray-500 mb-3">Copie les {allEnveloppes.length} enveloppes vers {annee + 1} avec ajustement optionnel des montants. L'exercice {annee + 1} est créé à l'état préparé : il ne reçoit aucune commande tant qu'il n'est pas ouvert.</p>
            <div className="mb-4">
              <label htmlFor={`${uid}-11`} className="text-xs text-gray-500 mb-1 block">Ajustement budgétaire (%)</label>
              <input id={`${uid}-11`} type="number" step="0.5" value={reconduireAjust} onChange={e => setReconduireAjust(e.target.value)} className={inputCls} placeholder="0 = identique, 5 = +5%" />
            </div>
            <div className="flex gap-3">
              <button onClick={() => setShowReconduire(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Annuler</button>
              <button onClick={() => reconduireMut.mutate()} disabled={reconduireMut.isPending}
                className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
                {reconduireMut.isPending ? 'En cours…' : 'Reconduire'}
              </button>
            </div>
            {reconduireMut.isError && <p className="mt-2 text-xs text-red-500">{erreurAxios(reconduireMut.error)}</p>}
          </div>
        </div>
      )}

      {/* Modal transfert de crédits */}
      {showTransfert && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowTransfert(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900 flex items-center gap-2"><ArrowLeftRight size={16} className="text-primary" /> Transférer des crédits</h2>
              <button onClick={() => setShowTransfert(false)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>
            <div className="space-y-3">
              <div>
                <label htmlFor={`${uid}-tsrc`} className="text-xs text-gray-500 mb-1 block">Enveloppe de départ *</label>
                <select id={`${uid}-tsrc`} value={transfert.source_id} onChange={e => setTransfert(t => ({ ...t, source_id: e.target.value }))} className={inputCls}>
                  <option value="">Choisir</option>
                  {allEnveloppes.map(e => <option key={e.id} value={e.id}>{e.nom} ({money(e.montant_cible, e.devise)})</option>)}
                </select>
                {envSource?.execution && (
                  <p className="text-[10px] text-gray-400 mt-0.5">Reste disponible après réalisé et engagé : {money(envSource.execution.reste ?? 0, envSource.devise)}</p>
                )}
              </div>
              <div>
                <label htmlFor={`${uid}-tdst`} className="text-xs text-gray-500 mb-1 block">Enveloppe d'arrivée *</label>
                <select id={`${uid}-tdst`} value={transfert.cible_id} onChange={e => setTransfert(t => ({ ...t, cible_id: e.target.value }))} className={inputCls}>
                  <option value="">Choisir</option>
                  {allEnveloppes.filter(e => String(e.id) !== transfert.source_id).map(e => <option key={e.id} value={e.id}>{e.nom} ({money(e.montant_cible, e.devise)})</option>)}
                </select>
                {envSource && envCible && envSource.devise !== envCible.devise && (
                  <p className="text-[10px] text-amber-600 mt-0.5">Ces deux enveloppes ne sont pas dans la même devise ({envSource.devise} et {envCible.devise}) : le transfert sera refusé.</p>
                )}
              </div>
              <div>
                <label htmlFor={`${uid}-tmnt`} className="text-xs text-gray-500 mb-1 block">Montant *</label>
                <input id={`${uid}-tmnt`} type="number" step="0.01" min="0" value={transfert.montant} onChange={e => setTransfert(t => ({ ...t, montant: e.target.value }))} className={inputCls} />
              </div>
              <div>
                <label htmlFor={`${uid}-tnote`} className="text-xs text-gray-500 mb-1 block">Note de transaction *</label>
                <textarea id={`${uid}-tnote`} rows={3} value={transfert.note} onChange={e => setTransfert(t => ({ ...t, note: e.target.value }))} className={inputCls + ' resize-none'} placeholder="Ex. : redéploiement décidé en commission des acquisitions du 12 mars" />
                <p className="text-[10px] text-gray-400 mt-0.5">Obligatoire : c'est la pièce qui explique le mouvement à la clôture. Le transfert est inscrit au journal d'audit avec son auteur, les deux enveloppes et le montant.</p>
              </div>
              {transfertMut.isError && <p className="text-xs text-red-500">{erreurAxios(transfertMut.error)}</p>}
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowTransfert(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Annuler</button>
                <button onClick={() => transfertMut.mutate()}
                  disabled={!transfert.source_id || !transfert.cible_id || !transfert.montant || !transfert.note.trim() || transfertMut.isPending}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
                  {transfertMut.isPending ? 'En cours…' : 'Transférer'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Modal chargement de crédits */}
      {showChargement && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowChargement(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-2xl w-full mx-4 max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900 flex items-center gap-2"><FileSpreadsheet size={16} className="text-primary" /> Charger les crédits de {annee}</h2>
              <button onClick={() => setShowChargement(false)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>

            <div className="space-y-4">
              <div>
                <label htmlFor={`${uid}-cdepot`} className="text-xs text-gray-500 mb-1 block">Fichier déposé sur le serveur</label>
                <select id={`${uid}-cdepot`} value={chargement.nom_fichier}
                  onChange={e => { setChargement(c => ({ ...c, nom_fichier: e.target.value })); setFichierLocal(null); setRapport(null) }}
                  className={inputCls} disabled={!depot?.existe}>
                  <option value="">Aucun</option>
                  {(depot?.fichiers ?? []).map(f => (
                    <option key={f.nom} value={f.nom}>{f.nom} · {nombreFr(f.taille / 1024, 1)} ko · {jour(f.modifie_le)}{f.deja_charge ? ' · déjà chargé' : ''}</option>
                  ))}
                </select>
                <p className="text-[10px] text-gray-400 mt-0.5">
                  {depot?.configure
                    ? `Répertoire surveillé : ${depot.chemin}${depot.existe ? '' : ' : introuvable ou illisible'}`
                    : depot?.message || 'Répertoire de dépôt non configuré (paramètre poldoc_credits_depot).'}
                </p>
              </div>

              <div>
                <label htmlFor={`${uid}-cfile`} className="text-xs text-gray-500 mb-1 block">…ou fichier pris sur votre poste</label>
                <input id={`${uid}-cfile`} type="file" accept=".csv,.tsv,.txt,.xlsx,.xlsm"
                  onChange={e => { setFichierLocal(e.target.files?.[0] ?? null); setChargement(c => ({ ...c, nom_fichier: '' })); setRapport(null) }}
                  className="w-full text-sm text-gray-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-sm file:bg-gray-100 file:text-gray-600" />
                <p className="text-[10px] text-gray-400 mt-0.5">Colonnes attendues : enveloppe, montant, et facultativement annee, devise, note, mode. Formats lus : CSV, TSV, XLSX.</p>
              </div>

              <div>
                <label htmlFor={`${uid}-cmode`} className="text-xs text-gray-500 mb-1 block">Mode</label>
                <select id={`${uid}-cmode`} value={chargement.mode} onChange={e => { setChargement(c => ({ ...c, mode: e.target.value })); setRapport(null) }} className={inputCls}>
                  <option value="remplacer">Remplacer : le fichier fixe la dotation de chaque enveloppe</option>
                  <option value="ajouter">Ajouter : les montants s'ajoutent aux dotations existantes</option>
                </select>
              </div>

              {chargerMut.isError && <p className="text-xs text-red-500">{erreurAxios(chargerMut.error)}</p>}

              {rapport && (
                <div className="border border-gray-100 rounded-xl p-3">
                  <p className="text-sm font-medium text-gray-800 mb-2">
                    {rapport.simulation ? 'Simulation' : 'Chargement appliqué'} : {rapport.nb_lignes} ligne(s) lue(s), {rapport.operations.length} retenue(s), {rapport.nb_rejets} rejet(s)
                  </p>
                  {rapport.avertissement && <p className="text-xs text-amber-600 mb-2">{rapport.avertissement}</p>}
                  {rapport.operations.length > 0 && (
                    <div className="max-h-40 overflow-y-auto mb-3">
                      <table className="w-full text-[11px]">
                        <thead><tr className="text-gray-400 text-left">
                          <SortHeader label="Ligne" sortKey="ligne" sort={sortOperations} onSort={trierOperations} className="font-medium" />
                          <SortHeader label="Enveloppe" sortKey="enveloppe_nom" sort={sortOperations} onSort={trierOperations} className="font-medium" />
                          <SortHeader label="Avant" sortKey="avant" sort={sortOperations} onSort={trierOperations} className="font-medium text-right" />
                          <SortHeader label="Après" sortKey="apres" sort={sortOperations} onSort={trierOperations} className="font-medium text-right" />
                        </tr></thead>
                        <tbody>
                          {operationsTriees.map(o => (
                            <tr key={o.ligne} className="border-t border-gray-50">
                              <td className="py-1 text-gray-500">{o.ligne}</td>
                              <td className="text-gray-700">{o.enveloppe_nom}</td>
                              <td className="text-right text-gray-500">{money(o.avant, o.devise)}</td>
                              <td className="text-right text-gray-800 font-medium">{money(o.apres, o.devise)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  {rapport.rejets.length > 0 && (
                    <>
                      <div className="max-h-40 overflow-y-auto">
                        <table className="w-full text-[11px]">
                          <thead><tr className="text-gray-400 text-left">
                            <SortHeader label="Ligne" sortKey="ligne" sort={sortRejets} onSort={trierRejets} className="font-medium" />
                            <SortHeader label="Enveloppe" sortKey="enveloppe" sort={sortRejets} onSort={trierRejets} className="font-medium" />
                            <SortHeader label="Motif du rejet" sortKey="motif" sort={sortRejets} onSort={trierRejets} className="font-medium" />
                          </tr></thead>
                          <tbody>
                            {rejetsTries.map(r => (
                              <tr key={r.ligne} className="border-t border-gray-50">
                                <td className="py-1 text-gray-500">{r.ligne}</td>
                                <td className="text-gray-700">{r.enveloppe}</td>
                                <td className="text-red-600">{r.motif}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <a href={`/api/poldoc/chargements/${rapport.chargement_id}/rejets.csv`}
                        className="inline-flex items-center gap-1.5 mt-2 text-xs text-primary underline">
                        <Download size={12} /> Rapport de rejets au format tableur
                      </a>
                    </>
                  )}
                </div>
              )}

              <div className="flex gap-3 pt-1">
                <button onClick={() => setShowChargement(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Fermer</button>
                <button onClick={() => chargerMut.mutate(true)}
                  disabled={(!chargement.nom_fichier && !fichierLocal) || chargerMut.isPending}
                  className="flex-1 px-4 py-2 border border-primary text-primary rounded-lg text-sm font-medium disabled:opacity-40">
                  {chargerMut.isPending ? 'Lecture…' : 'Simuler'}
                </button>
                <button onClick={() => chargerMut.mutate(false)}
                  disabled={!rapport || !rapport.simulation || rapport.operations.length === 0 || chargerMut.isPending}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
                  Appliquer
                </button>
              </div>
              <p className="text-[10px] text-gray-400">La simulation précède toujours l'écriture : le bouton « Appliquer » ne s'active qu'après un rapport lu à l'écran.</p>
            </div>
          </div>
        </div>
      )}

      {/* Modal exercice : période fiscale et fenêtre d'ouverture */}
      {showExercice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowExercice(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900 flex items-center gap-2"><History size={16} className="text-primary" /> Exercice {annee}</h2>
              <button onClick={() => setShowExercice(false)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>
            <div className="space-y-3">
              <div>
                <label htmlFor={`${uid}-elib`} className="text-xs text-gray-500 mb-1 block">Libellé</label>
                <input id={`${uid}-elib`} value={formExercice.libelle} onChange={e => setFormExercice(f => ({ ...f, libelle: e.target.value }))} className={inputCls} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-edeb`} className="text-xs text-gray-500 mb-1 block">Début de la période fiscale</label>
                  <input id={`${uid}-edeb`} type="date" value={formExercice.date_debut} onChange={e => setFormExercice(f => ({ ...f, date_debut: e.target.value }))} className={inputCls} />
                </div>
                <div>
                  <label htmlFor={`${uid}-efin`} className="text-xs text-gray-500 mb-1 block">Fin de la période fiscale</label>
                  <input id={`${uid}-efin`} type="date" value={formExercice.date_fin} onChange={e => setFormExercice(f => ({ ...f, date_fin: e.target.value }))} className={inputCls} />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-edev`} className="text-xs text-gray-500 mb-1 block">Devise de référence</label>
                  <select id={`${uid}-edev`} value={formExercice.devise} onChange={e => setFormExercice(f => ({ ...f, devise: e.target.value }))} className={inputCls}>
                    {(devises?.devises ?? [{ code: 'EUR', libelle: 'Euro', symbole: '€' }]).map(d => (
                      <option key={d.code} value={d.code}>{d.code} : {d.libelle}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor={`${uid}-eant`} className="text-xs text-gray-500 mb-1 block">Ouverture anticipée (jours)</label>
                  <input id={`${uid}-eant`} type="number" min="0" value={formExercice.ouverture_anticipee_jours}
                    onChange={e => setFormExercice(f => ({ ...f, ouverture_anticipee_jours: e.target.value }))}
                    className={inputCls} placeholder={String(exercice?.ouverture_anticipee_effective ?? 30)} />
                </div>
              </div>
              <p className="text-[10px] text-gray-400">
                L'exercice peut être ouvert ce nombre de jours avant le début de sa période fiscale. Vide = valeur générale de l'établissement ({exercice?.ouverture_anticipee_effective ?? 30} jours). Zéro interdit toute ouverture anticipée.
              </p>
              <div>
                <label htmlFor={`${uid}-enotes`} className="text-xs text-gray-500 mb-1 block">Notes</label>
                <textarea id={`${uid}-enotes`} rows={2} value={formExercice.notes} onChange={e => setFormExercice(f => ({ ...f, notes: e.target.value }))} className={inputCls + ' resize-none'} />
              </div>
              {messageExercice && <p className="text-xs text-red-500">{messageExercice}</p>}
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowExercice(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Annuler</button>
                <button onClick={() => sauverExerciceMut.mutate()} disabled={sauverExerciceMut.isPending}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Enregistrer</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
