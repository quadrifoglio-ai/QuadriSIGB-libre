import { useState, useId, useRef, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  ShoppingCart, Plus, FileDown, Send, PackageCheck, X, Printer, Trash2, Archive, ArchiveRestore,
  AlertTriangle, Mail, ScanLine, Ban, CheckCheck, SlidersHorizontal,
} from 'lucide-react'
import { useSite } from '../contexts/SiteContext'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { dateFr, montantFr, nombreFr } from '../lib/format'
import ChoixBibliotheque from '../components/ChoixBibliotheque'
import { useStatutsExemplaire } from '../hooks/useStatutsExemplaire'
import { demander, notifier, saisir } from '../lib/dialogue'
import { messageErreur, telecharger, useLignesBudgetaires } from '../lib/acquisitions'
import ControleTitre from '../components/ControleTitre'

interface Commande {
  id: number; fournisseur_id: number; numero: string; date_commande: string
  site_id: number | null; site_nom: string | null; statut: string; notes: string; fournisseur_nom: string
  nb_lignes: number; montant_total: number
}
interface Fournisseur { id: number; nom: string; remise_defaut: number }
interface AcqNotice { id: number; titre: string; auteur: string; isbn: string; prix_public: number | null }
interface Valeur { famille: string; code: string; libelle: string; actif: boolean }

const STATUTS = [
  { value: 'brouillon', label: 'Brouillon', color: 'bg-gray-100 text-gray-500' },
  { value: 'envoyee', label: 'Envoyée', color: 'bg-blue-50 text-blue-600' },
  { value: 'partielle', label: 'Partielle', color: 'bg-amber-50 text-amber-600' },
  { value: 'recue', label: 'Reçue', color: 'bg-green-50 text-green-600' },
  { value: 'cloturee', label: 'Clôturée', color: 'bg-gray-50 text-gray-400' },
]
const LIBELLE_LIGNE: Record<string, string> = { en_attente: 'En attente', recue: 'Reçue', annulee: 'Annulée' }
const ORDRES = [
  { value: '', label: 'Tri du modèle' }, { value: 'titre', label: 'Par titre' }, { value: 'auteur', label: 'Par auteur' },
  { value: 'editeur', label: 'Par éditeur' }, { value: 'section', label: 'Par section' }, { value: 'prix_unitaire', label: 'Par prix' },
]
const inputCls = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'
const FILTRES_VIDES = { numero: '', engagement: '', exercice: '', enveloppe_id: '', auteur: '', titre: '', fournisseur_id: '' }

export default function AcquisitionsCommandes() {
  const uid = useId()
  const qc = useQueryClient()
  const { sitesAgent: sites, siteActif, perimetre } = useSite()
  const { actifs: statutsEx } = useStatutsExemplaire()
  const cloisonne = !!perimetre?.acquisitions_cloisonnees
  const [filtreSite, setFiltreSite] = useState('')
  const [newSiteId, setNewSiteId] = useState<number | null | undefined>(undefined)
  const [filtreStatut, setFiltreStatut] = useState('')
  const [filtres, setFiltres] = useState(FILTRES_VIDES)
  const [voirFiltres, setVoirFiltres] = useState(false)
  const [archivees, setArchivees] = useState(false)
  const [selectedCmd, setSelectedCmd] = useState<number | null>(null)
  const [showNewCmd, setShowNewCmd] = useState(false)
  const [newCmd, setNewCmd] = useState({ fournisseur_id: '', engagement: '', exercice: '', enveloppe_id: '' })
  const [ordre, setOrdre] = useState('')
  const [showAddLigne, setShowAddLigne] = useState(false)
  const [ligneNoticeId, setLigneNoticeId] = useState('')
  const [ligneQte, setLigneQte] = useState(1)
  const [lignePrix, setLignePrix] = useState('')
  const [ligneRemise, setLigneRemise] = useState('')
  const [ligneSection, setLigneSection] = useState('')
  const [showNewNotice, setShowNewNotice] = useState(false)
  const noticeVide = { titre: '', auteur: '', isbn: '', editeur: '', prix_public: '', type_doc: 'monographie', section: '', genre: '' }
  const [noticeForm, setNoticeForm] = useState(noticeVide)
  // Réception
  const [recept, setRecept] = useState<any | null>(null)
  const [recForm, setRecForm] = useState({ quantite: 1, en_sus: 0, codes: '', isbn_lu: '', statut: '', section: '', localisation: '', cote: '' })
  const [lecture, setLecture] = useState('')
  const [lectureMsg, setLectureMsg] = useState<{ genre: 'ok' | 'erreur'; texte: string } | null>(null)
  const [surlignee, setSurlignee] = useState<number | null>(null)
  const refLecture = useRef<HTMLInputElement>(null)
  const [anomalie, setAnomalie] = useState<any | null>(null)
  const [anoForm, setAnoForm] = useState({ nature: 'manquant', quantite: 1, commentaire: '' })

  const paramsFiltres = Object.fromEntries(Object.entries(filtres).filter(([, v]) => v))
  const { data: commandes = [] } = useQuery<Commande[]>({
    queryKey: ['acq-commandes', filtreStatut, archivees, filtreSite, paramsFiltres],
    queryFn: () => axios.get('/api/acquisitions/commandes', { params: { statut: filtreStatut || undefined, archivees: archivees || undefined, site_id: filtreSite || undefined, ...paramsFiltres } }).then(r => r.data),
  })
  const { data: fournisseurs = [] } = useQuery<Fournisseur[]>({
    queryKey: ['acq-fournisseurs'],
    queryFn: () => axios.get('/api/acquisitions/fournisseurs').then(r => r.data),
  })
  const { data: notices = [] } = useQuery<AcqNotice[]>({
    queryKey: ['acq-notices'],
    queryFn: () => axios.get('/api/acquisitions/notices').then(r => r.data),
  })
  const { data: valeurs = [] } = useQuery<Valeur[]>({
    queryKey: ['acq-valeurs'],
    queryFn: () => axios.get('/api/acquisitions/valeurs').then(r => r.data),
  })
  const anneeCourante = new Date().getFullYear()
  const enveloppes = useLignesBudgetaires()
  const { data: cmdDetail } = useQuery({
    queryKey: ['acq-commande', selectedCmd],
    queryFn: () => axios.get(`/api/acquisitions/commandes/${selectedCmd}`).then(r => r.data),
    enabled: !!selectedCmd,
  })
  const { data: anomalies = [] } = useQuery<any[]>({
    queryKey: ['acq-anomalies', selectedCmd],
    queryFn: () => axios.get(`/api/acquisitions/commandes/${selectedCmd}/anomalies`).then(r => r.data),
    enabled: !!selectedCmd,
  })
  const valeursDe = (famille: string) => valeurs.filter(v => v.famille === famille && v.actif)
  const rafraichir = () => {
    qc.invalidateQueries({ queryKey: ['acq-commandes'] })
    qc.invalidateQueries({ queryKey: ['acq-commande', selectedCmd] })
    qc.invalidateQueries({ queryKey: ['acq-anomalies', selectedCmd] })
  }
  const surErreur = (e: unknown) => notifier(messageErreur(e), 'erreur')

  const createCmdMut = useMutation({
    mutationFn: () => axios.post('/api/acquisitions/commandes', {
      fournisseur_id: Number(newCmd.fournisseur_id), site_id: newSiteId === undefined ? siteActif?.id ?? null : newSiteId,
      engagement: newCmd.engagement || null, exercice: newCmd.exercice ? Number(newCmd.exercice) : null,
      enveloppe_id: newCmd.enveloppe_id ? Number(newCmd.enveloppe_id) : null,
    }),
    onSuccess: r => { rafraichir(); setSelectedCmd(r.data.id); setShowNewCmd(false); setNewCmd({ fournisseur_id: '', engagement: '', exercice: '', enveloppe_id: '' }) },
    onError: surErreur,
  })
  const envoyerMut = useMutation({
    mutationFn: (cid: number) => axios.post(`/api/acquisitions/commandes/${cid}/envoyer`),
    onSuccess: rafraichir, onError: surErreur,
  })
  const archiveMut = useMutation({
    mutationFn: ({ cid, on }: { cid: number; on: boolean }) =>
      axios.post(`/api/acquisitions/commandes/${cid}/${on ? 'archiver' : 'desarchiver'}`),
    onSuccess: rafraichir, onError: surErreur,
  })
  const addLigneMut = useMutation({
    mutationFn: () => axios.post(`/api/acquisitions/commandes/${selectedCmd}/lignes`, {
      acq_notice_id: Number(ligneNoticeId), quantite: ligneQte,
      prix_unitaire: Number(lignePrix.replace(',', '.')),
      remise_pct: ligneRemise === '' ? null : Number(ligneRemise.replace(',', '.')),
      section: ligneSection || null,
    }),
    onSuccess: () => { rafraichir(); setShowAddLigne(false); setLigneNoticeId(''); setLignePrix(''); setLigneRemise(''); setLigneSection(''); setLigneQte(1) },
    onError: surErreur,
  })
  const delLigneMut = useMutation({
    mutationFn: (lid: number) => axios.delete(`/api/acquisitions/lignes/${lid}`),
    onSuccess: rafraichir, onError: surErreur,
  })
  const recevoirMut = useMutation({
    mutationFn: () => {
      const codes = recForm.codes.split(/[\s,;]+/).filter(Boolean)
      return axios.post(`/api/acquisitions/lignes/${recept.id}/recevoir`, {
        quantite: recForm.quantite, quantite_en_sus: recForm.en_sus, codes_barres: codes,
        isbn_lu: recForm.isbn_lu || null, statut: recForm.statut || null, section: recForm.section || null,
        localisation: recForm.localisation || null, cote: recForm.cote || null,
      })
    },
    onSuccess: r => {
      notifier(`${r.data.exemplaires.length} exemplaire(s) créé(s)${r.data.reste ? `, ${r.data.reste} encore attendu(s)` : ''}.`, 'succes')
      setRecept(null); rafraichir(); refLecture.current?.focus()
    },
    onError: e => { surErreur(e); rafraichir() },
  })
  const recevoirToutMut = useMutation({
    mutationFn: (cid: number) => axios.post(`/api/acquisitions/commandes/${cid}/recevoir-tout`, {}),
    onSuccess: r => {
      const { lignes_recues, exemplaires, erreurs } = r.data
      notifier(`${lignes_recues} ligne(s) reçue(s), ${exemplaires} exemplaire(s) créé(s)${erreurs.length ? `, ${erreurs.length} refus : ${erreurs[0].motif}` : ''}.`, erreurs.length ? 'erreur' : 'succes')
      rafraichir()
    },
    onError: surErreur,
  })
  const anomalieMut = useMutation({
    mutationFn: () => axios.post(`/api/acquisitions/lignes/${anomalie.id}/anomalies`, anoForm),
    onSuccess: () => { setAnomalie(null); rafraichir(); notifier('Anomalie consignée.', 'succes') },
    onError: surErreur,
  })
  const resoudreMut = useMutation({
    mutationFn: (aid: number) => axios.post(`/api/acquisitions/commandes/${selectedCmd}/anomalies/${aid}/resoudre`),
    onSuccess: rafraichir, onError: surErreur,
  })
  const etatMut = useMutation({
    mutationFn: ({ lid, etat }: { lid: number; etat: string }) => axios.put(`/api/acquisitions/lignes/${lid}/etat`, { etat_fournisseur: etat || null }),
    onSuccess: rafraichir, onError: surErreur,
  })
  const createNoticeMut = useMutation({
    mutationFn: () => axios.post('/api/acquisitions/notices', {
      ...noticeForm, prix_public: noticeForm.prix_public ? Number(noticeForm.prix_public.replace(',', '.')) : null,
      site_id: cmdDetail?.site_id ?? null,
    }),
    onSuccess: r => {
      qc.invalidateQueries({ queryKey: ['acq-notices'] })
      setShowNewNotice(false); setNoticeForm(noticeVide)
      setLigneNoticeId(String(r.data.id)); setShowAddLigne(true)
      if (noticeForm.prix_public) setLignePrix(noticeForm.prix_public)
      if (noticeForm.section) setLigneSection(noticeForm.section)
      if (r.data.notice_id) notifier('Ce titre figure déjà au catalogue : la commande s\'y rattache.', 'info')
    },
    onError: surErreur,
  })

  useEffect(() => { setLectureMsg(null); setSurlignee(null) }, [selectedCmd])

  async function annulerCommande() {
    const motif = await saisir("Motif de l'annulation (facultatif)")
    if (motif === null) return
    try {
      await axios.post(`/api/acquisitions/commandes/${cmdDetail.id}/annuler`, { motif })
      rafraichir()
    } catch (e) { surErreur(e) }
  }

  async function annulerLigne(l: any) {
    const modeles = valeursDe('motif_annulation').map(v => v.libelle).join(', ')
    const motif = await saisir(`Pourquoi annuler « ${l.titre} » ?\nExemples : ${modeles}`)
    if (motif === null) return
    try {
      await axios.post(`/api/acquisitions/lignes/${l.id}/annuler`, { motif })
      rafraichir()
    } catch (e) { surErreur(e) }
  }

  async function envoyerCourriel() {
    const adresse = await saisir('Adresse du fournisseur', cmdDetail.fournisseur_email || '')
    if (adresse === null) return
    try {
      await axios.post(`/api/acquisitions/commandes/${cmdDetail.id}/courriel`, { email: adresse, ordre })
      notifier(`Bon envoyé à ${adresse}.`, 'succes')
    } catch (e) { surErreur(e) }
  }

  function ouvrirReception(l: any, code = '') {
    const reste = Math.max((l.quantite ?? 1) - (l.quantite_recue ?? 0), 0)
    setRecForm({ quantite: reste, en_sus: 0, codes: '', isbn_lu: code, statut: '', section: l.section || '', localisation: '', cote: '' })
    setRecept(l)
  }

  async function lireCode(e: React.FormEvent) {
    e.preventDefault()
    const code = lecture.trim()
    if (!code || !cmdDetail) return
    setLecture('')
    try {
      const r = await axios.get(`/api/acquisitions/commandes/${cmdDetail.id}/reperer`, { params: { code } }).then(x => x.data)
      if (r.trouvee && !r.deja_soldee) {
        setSurlignee(r.ligne_id)
        setLectureMsg({ genre: 'ok', texte: `${r.titre} : ${r.reste} exemplaire(s) attendu(s).` })
        const ligne = cmdDetail.lignes.find((x: any) => x.id === r.ligne_id)
        if (ligne) ouvrirReception(ligne, code)
      } else if (r.trouvee) {
        setSurlignee(r.ligne_id)
        setLectureMsg({ genre: 'erreur', texte: `${r.titre} : cette ligne est déjà soldée. Enregistrez l'exemplaire comme livré en sus.` })
      } else {
        const ailleurs = r.autres_commandes?.[0]
        setLectureMsg({ genre: 'erreur', texte: ailleurs ? `Ce code n'est pas sur ce bon. Il figure sur la commande ${ailleurs.numero}.` : "Ce code ne figure sur aucune commande en cours : document hors commande." })
      }
    } catch (err) { setLectureMsg({ genre: 'erreur', texte: messageErreur(err) }) }
  }

  const { sorted: sortedCmd } = useSort(commandes, 'date_commande', 'desc')
  const { sorted: lignesTriees, sort: triLigne, toggle: trierLigne } = useSort<any>(cmdDetail?.lignes ?? [])
  const nomBon = cmdDetail ? `bon_${cmdDetail.numero}` : 'bon'
  const remiseFournisseur = fournisseurs.find(f => f.id === cmdDetail?.fournisseur_id)?.remise_defaut ?? 0
  const peutRecevoir = cmdDetail && ['envoyee', 'partielle'].includes(cmdDetail.statut)
  const anomaliesOuvertes = anomalies.filter(a => a.statut === 'ouverte')

  return (
    <div className="flex h-screen">
      {/* Liste commandes */}
      <div className="w-96 bg-white border-r border-gray-100 flex flex-col shrink-0">
        <div className="p-4 border-b border-gray-100 space-y-3">
          <div className="flex items-center justify-between">
            <h1 className="text-lg font-bold text-gray-900 flex items-center gap-2"><ShoppingCart size={18} className="text-primary" /> Commandes</h1>
            <button onClick={() => setShowNewCmd(true)} className="flex items-center gap-1 bg-primary text-white px-3 py-1.5 rounded-lg text-xs font-medium"><Plus size={13} /> Nouvelle</button>
          </div>
          <div className="flex gap-2">
            <select value={filtreStatut} onChange={e => setFiltreStatut(e.target.value)} aria-label="Statut" className="flex-1 border border-gray-200 rounded-lg px-3 py-2 text-sm">
              <option value="">Tous les statuts</option>
              {STATUTS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select>
            <button onClick={() => setVoirFiltres(v => !v)} aria-expanded={voirFiltres}
              className={clsx('flex items-center gap-1 px-3 py-2 border rounded-lg text-xs', voirFiltres ? 'border-primary text-primary' : 'border-gray-200 text-gray-500')}>
              <SlidersHorizontal size={13} /> Filtres
            </button>
          </div>
          {voirFiltres && (
            <div className="grid grid-cols-2 gap-2">
              <select aria-label="Fournisseur" value={filtres.fournisseur_id} onChange={e => setFiltres(f => ({ ...f, fournisseur_id: e.target.value }))} className={clsx(inputCls, 'col-span-2')}>
                <option value="">Tous les fournisseurs</option>
                {fournisseurs.map(f => <option key={f.id} value={f.id}>{f.nom}</option>)}
              </select>
              <input aria-label="Numéro" placeholder="Numéro" value={filtres.numero} onChange={e => setFiltres(f => ({ ...f, numero: e.target.value }))} className={inputCls} />
              <input aria-label="Engagement" placeholder="Engagement" value={filtres.engagement} onChange={e => setFiltres(f => ({ ...f, engagement: e.target.value }))} className={inputCls} />
              <input aria-label="Exercice" placeholder="Exercice" inputMode="numeric" value={filtres.exercice} onChange={e => setFiltres(f => ({ ...f, exercice: e.target.value }))} className={inputCls} />
              <select aria-label="Ligne budgétaire" value={filtres.enveloppe_id} onChange={e => setFiltres(f => ({ ...f, enveloppe_id: e.target.value }))} className={inputCls}>
                <option value="">Toute ligne budgétaire</option>
                {enveloppes.map(v => <option key={v.id} value={v.id}>{v.nom}</option>)}
              </select>
              <input aria-label="Auteur" placeholder="Auteur" value={filtres.auteur} onChange={e => setFiltres(f => ({ ...f, auteur: e.target.value }))} className={inputCls} />
              <input aria-label="Titre" placeholder="Titre" value={filtres.titre} onChange={e => setFiltres(f => ({ ...f, titre: e.target.value }))} className={inputCls} />
              {Object.values(filtres).some(Boolean) && (
                <button onClick={() => setFiltres(FILTRES_VIDES)} className="col-span-2 text-xs text-gray-500 hover:text-primary text-left">Effacer les filtres</button>
              )}
            </div>
          )}
          {sites.length > 1 && (
            <select value={filtreSite} onChange={e => setFiltreSite(e.target.value)} aria-label="Bibliothèque émettrice"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
              <option value="">{cloisonne ? 'Toutes mes bibliothèques' : 'Toutes les bibliothèques'}</option>
              {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select>
          )}
          <label className="flex items-center gap-2 mt-2 text-xs text-gray-500 cursor-pointer">
            <input type="checkbox" checked={archivees} onChange={e => setArchivees(e.target.checked)} className="rounded" />
            Afficher les commandes archivées
          </label>
        </div>
        <div className="flex-1 overflow-auto">
          {sortedCmd.map(cmd => (
            <button key={cmd.id} onClick={() => setSelectedCmd(cmd.id)}
              className={clsx('w-full text-left px-4 py-3 border-b border-gray-50 hover:bg-gray-50',
                selectedCmd === cmd.id && 'bg-primary/5 border-l-2 border-l-primary')}>
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-gray-800">{cmd.numero}</span>
                <span className={clsx('text-[10px] px-2 py-0.5 rounded-full font-medium',
                  STATUTS.find(s => s.value === cmd.statut)?.color)}>{STATUTS.find(s => s.value === cmd.statut)?.label ?? cmd.statut}</span>
              </div>
              <p className="text-xs text-gray-500 mt-0.5">{cmd.fournisseur_nom}{cmd.site_nom ? ` · ${cmd.site_nom}` : ''}</p>
              <p className="text-xs text-gray-400">{cmd.nb_lignes} ligne{cmd.nb_lignes > 1 ? 's' : ''} · {montantFr(cmd.montant_total)}</p>
            </button>
          ))}
          {commandes.length === 0 && <div className="py-12 text-center text-gray-300 text-sm">Aucune commande</div>}
        </div>
      </div>

      {/* Détail commande */}
      <div className="flex-1 overflow-auto p-6">
        {!selectedCmd && (
          <div className="flex items-center justify-center h-full text-gray-300 text-sm">Sélectionnez une commande</div>
        )}
        {cmdDetail && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <h2 className="text-xl font-bold text-gray-900">{cmdDetail.numero}</h2>
                <p className="text-sm text-gray-500">
                  {cmdDetail.fournisseur_nom}{cmdDetail.site_nom ? ` · ${cmdDetail.site_nom}` : ''} · {dateFr(cmdDetail.date_commande)}
                  {cmdDetail.engagement ? ` · engagement ${cmdDetail.engagement}` : ''}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {cmdDetail.statut === 'brouillon' && (
                  <button onClick={() => envoyerMut.mutate(cmdDetail.id)}
                    className="flex items-center gap-1.5 bg-blue-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-blue-700">
                    <Send size={14} /> Marquer envoyée
                  </button>
                )}
                {peutRecevoir && (
                  <button onClick={async () => { if (await demander('Réceptionner tout ce qui reste attendu sur ce bon ?', 'Tout réceptionner')) recevoirToutMut.mutate(cmdDetail.id) }}
                    className="flex items-center gap-1.5 bg-green-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-green-700">
                    <CheckCheck size={14} /> Tout réceptionner
                  </button>
                )}
                <select aria-label="Tri du bon" value={ordre} onChange={e => setOrdre(e.target.value)} className="border border-gray-200 rounded-lg px-2 py-2 text-sm text-gray-600">
                  {ORDRES.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
                <button onClick={() => telecharger(`/api/acquisitions/commandes/${cmdDetail.id}/document`, { format: 'pdf', ordre }, `${nomBon}.pdf`).catch(surErreur)}
                  className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50"><Printer size={14} /> PDF</button>
                <button onClick={() => telecharger(`/api/acquisitions/commandes/${cmdDetail.id}/document`, { format: 'docx', ordre }, `${nomBon}.docx`).catch(surErreur)}
                  className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50"><FileDown size={14} /> Word</button>
                <button onClick={() => telecharger(`/api/acquisitions/commandes/${cmdDetail.id}/document`, { format: 'xlsx', ordre }, `${nomBon}.xlsx`).catch(surErreur)}
                  className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50"><FileDown size={14} /> Tableur</button>
                <button onClick={envoyerCourriel}
                  className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50"><Mail size={14} /> Courriel</button>
                {(cmdDetail.statut === 'recue' || cmdDetail.statut === 'cloturee') && (
                  cmdDetail.archivee
                    ? <button onClick={() => archiveMut.mutate({ cid: cmdDetail.id, on: false })}
                        className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50">
                        <ArchiveRestore size={14} /> Désarchiver
                      </button>
                    : <button onClick={() => archiveMut.mutate({ cid: cmdDetail.id, on: true })}
                        className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50">
                        <Archive size={14} /> Archiver
                      </button>
                )}
                {cmdDetail.statut !== 'cloturee' && (
                  <button onClick={annulerCommande} className="flex items-center gap-1.5 border border-red-200 text-red-500 px-3 py-2 rounded-lg text-sm hover:bg-red-50">
                    <X size={14} /> Annuler
                  </button>
                )}
              </div>
            </div>

            {peutRecevoir && (
              <form onSubmit={lireCode} className="flex flex-wrap items-center gap-3 bg-white rounded-xl shadow-card px-4 py-3 mb-4">
                <ScanLine size={16} className="text-primary shrink-0" />
                <label htmlFor={`${uid}-lecture`} className="text-sm text-gray-600">Lire l'ISBN ou l'EAN du document</label>
                <input id={`${uid}-lecture`} ref={refLecture} value={lecture} onChange={e => setLecture(e.target.value)} autoFocus
                  className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm font-mono w-56 focus:outline-none focus:border-primary" />
                <button type="submit" className="px-3 py-1.5 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Chercher sur ce bon</button>
                {lectureMsg && <p role="status" className={clsx('text-xs w-full', lectureMsg.genre === 'ok' ? 'text-green-700' : 'text-amber-700')}>{lectureMsg.texte}</p>}
              </form>
            )}

            {/* Lignes */}
            <div className="bg-white rounded-xl shadow-card overflow-x-auto mb-4">
              <table className="w-full text-sm">
                <thead className="bg-gray-50 border-b border-gray-100">
                  <tr>
                    <SortHeader label="Titre" sortKey="titre" sort={triLigne} onSort={trierLigne} className="text-left px-4 py-2 text-xs text-gray-500 font-medium" />
                    <SortHeader label="Auteur" sortKey="auteur" sort={triLigne} onSort={trierLigne} className="text-left px-3 py-2 text-xs text-gray-500 font-medium" />
                    <SortHeader label="Reçus / Qté" sortKey="quantite" sort={triLigne} onSort={trierLigne} className="text-center px-2 py-2 text-xs text-gray-500 font-medium" />
                    <SortHeader label="P.U." sortKey="prix_unitaire" sort={triLigne} onSort={trierLigne} className="text-right px-3 py-2 text-xs text-gray-500 font-medium" />
                    <SortHeader label="Remise" sortKey="remise_pct" sort={triLigne} onSort={trierLigne} className="text-center px-2 py-2 text-xs text-gray-500 font-medium" />
                    <SortHeader label="Net" sortKey="montant_net" sort={triLigne} onSort={trierLigne} className="text-right px-3 py-2 text-xs text-gray-500 font-medium" />
                    <SortHeader label="Statut" sortKey="statut" sort={triLigne} onSort={trierLigne} className="text-center px-2 py-2 text-xs text-gray-500 font-medium" />
                    <th className="px-2 py-2"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {lignesTriees.map((l: any) => (
                    <tr key={l.id} className={clsx('hover:bg-gray-50', surlignee === l.id && 'bg-primary/5')}>
                      <td className="px-4 py-2.5 font-medium text-gray-800">
                        {l.titre}
                        {l.isbn && <div className="text-xs font-mono font-normal text-gray-400">{l.isbn}</div>}
                        {l.notice_id && <div className="text-xs font-normal"><Link to={`/notices/${l.notice_id}`} className="text-primary hover:underline">Notice au catalogue</Link></div>}
                        {/* Une ligne née d'un bouquet nomme la ressource qu'elle
                            finance et y conduit : le rattachement se lit depuis
                            la commande comme depuis la fiche du bouquet. */}
                        {l.re_bouquet_id && (
                          <div className="text-xs font-normal text-gray-400">
                            <Link to={`/ressources-electroniques/${l.re_bouquet_id}`}
                              className="hover:text-primary">
                              Bouquet de ressources électroniques
                            </Link>
                            {l.exercice ? ` · exercice ${l.exercice}` : ''}
                          </div>
                        )}
                        {l.motif_annulation && <div className="text-xs font-normal text-red-500">{l.motif_annulation}</div>}
                        {l.nb_relances > 0 && <div className="text-xs font-normal text-amber-600">Relancée {l.nb_relances} fois, dernière le {dateFr(l.date_relance)}</div>}
                      </td>
                      <td className="px-3 py-2.5 text-gray-500 text-xs">
                        {l.auteur || ''}
                        {(l.editeur || l.section) && <div className="text-gray-400">{[l.editeur, l.section].filter(Boolean).join(' · ')}</div>}
                      </td>
                      <td className="px-2 py-2.5 text-center whitespace-nowrap">
                        {l.quantite_recue}/{l.quantite}
                        {l.quantite_en_sus > 0 && <div className="text-[10px] text-blue-600">+{l.quantite_en_sus} en sus</div>}
                      </td>
                      <td className="px-3 py-2.5 text-right">{nombreFr(l.prix_unitaire)}</td>
                      <td className="px-2 py-2.5 text-center text-gray-400">{l.remise_pct > 0 ? `${nombreFr(l.remise_pct)} %` : ''}</td>
                      <td className="px-3 py-2.5 text-right font-semibold">{nombreFr(l.montant_net)}</td>
                      <td className="px-2 py-2.5 text-center">
                        <span className={clsx('text-[10px] px-2 py-0.5 rounded-full font-medium',
                          l.statut === 'recue' ? 'bg-green-50 text-green-600' : l.statut === 'annulee' ? 'bg-gray-100 text-gray-400' : 'bg-amber-50 text-amber-600')}>
                          {LIBELLE_LIGNE[l.statut] ?? l.statut}
                        </span>
                        {l.nb_anomalies > 0 && <div className="text-[10px] text-red-600 mt-0.5 flex items-center justify-center gap-0.5"><AlertTriangle size={10} /> {l.nb_anomalies} anomalie{l.nb_anomalies > 1 ? 's' : ''}</div>}
                        {l.statut === 'en_attente' && cmdDetail.statut !== 'brouillon' && (
                          <select aria-label={`Réponse du fournisseur pour ${l.titre}`} value={l.etat_fournisseur ?? ''} onChange={e => etatMut.mutate({ lid: l.id, etat: e.target.value })}
                            className="mt-1 text-[10px] border border-gray-200 rounded px-1 py-0.5 text-gray-500 max-w-[7.5rem]">
                            <option value="">Réponse du fournisseur</option>
                            {valeursDe('etat_fournisseur').map(v => <option key={v.code} value={v.code}>{v.libelle}</option>)}
                          </select>
                        )}
                      </td>
                      <td className="px-2 py-2.5">
                        <div className="flex items-center gap-1">
                          {(l.statut === 'en_attente' && cmdDetail.statut !== 'brouillon') && (
                            <button onClick={() => ouvrirReception(l)} title="Réceptionner" aria-label={`Réceptionner ${l.titre}`}
                              className="p-1 rounded hover:bg-green-50 text-gray-400 hover:text-green-600"><PackageCheck size={14} /></button>
                          )}
                          {l.statut === 'recue' && (
                            <button onClick={() => { ouvrirReception(l); setRecForm(f => ({ ...f, quantite: 0, en_sus: 1 })) }} title="Exemplaire livré en sus" aria-label={`Exemplaire en sus pour ${l.titre}`}
                              className="p-1 rounded hover:bg-blue-50 text-gray-400 hover:text-blue-600"><Plus size={14} /></button>
                          )}
                          {cmdDetail.statut !== 'brouillon' && (
                            <button onClick={() => { setAnoForm({ nature: valeursDe('anomalie')[0]?.code ?? 'manquant', quantite: 1, commentaire: '' }); setAnomalie(l) }} title="Signaler une anomalie" aria-label={`Signaler une anomalie sur ${l.titre}`}
                              className="p-1 rounded hover:bg-amber-50 text-gray-400 hover:text-amber-600"><AlertTriangle size={13} /></button>
                          )}
                          {l.statut === 'en_attente' && cmdDetail.statut !== 'brouillon' && (
                            <button onClick={() => annulerLigne(l)} title="Annuler cette ligne" aria-label={`Annuler la ligne ${l.titre}`}
                              className="p-1 rounded hover:bg-red-50 text-gray-400 hover:text-red-500"><Ban size={13} /></button>
                          )}
                          {cmdDetail.statut === 'brouillon' && (
                            <button onClick={() => delLigneMut.mutate(l.id)} title="Supprimer" aria-label={`Supprimer ${l.titre}`}
                              className="p-1 rounded hover:bg-red-50 text-gray-400 hover:text-red-500"><Trash2 size={13} /></button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot className="bg-gray-50 border-t border-gray-200">
                  <tr>
                    <td colSpan={5} className="px-4 py-2 text-right text-sm font-semibold text-gray-600">Total</td>
                    <td className="px-3 py-2 text-right text-sm font-bold text-primary">{montantFr(cmdDetail.montant_total)}</td>
                    <td colSpan={2}></td>
                  </tr>
                </tfoot>
              </table>
            </div>

            {anomaliesOuvertes.length > 0 && (
              <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 mb-4">
                <p className="text-sm font-semibold text-amber-800 mb-2 flex items-center gap-1.5"><AlertTriangle size={14} /> Anomalies à traiter</p>
                <ul className="space-y-1.5">
                  {anomaliesOuvertes.map(a => (
                    <li key={a.id} className="flex items-center gap-3 text-sm text-amber-900">
                      <span className="flex-1"><strong>{a.nature_libelle}</strong> · {a.titre} · {a.quantite} ex.{a.commentaire ? ` · ${a.commentaire}` : ''}</span>
                      <button onClick={() => resoudreMut.mutate(a.id)} className="text-xs underline hover:text-amber-700">Clore</button>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Ajouter ligne (brouillon seulement) */}
            {cmdDetail.statut === 'brouillon' && (
              <div className="space-y-2">
                {!showAddLigne ? (
                  <div className="flex gap-2">
                    <button onClick={() => setShowAddLigne(true)}
                      className="flex items-center gap-1.5 border border-dashed border-gray-300 text-gray-500 px-4 py-2 rounded-lg text-sm hover:bg-gray-50">
                      <Plus size={14} /> Ajouter une ligne
                    </button>
                    <button onClick={() => setShowNewNotice(true)}
                      className="flex items-center gap-1.5 border border-dashed border-primary/30 text-primary px-4 py-2 rounded-lg text-sm hover:bg-primary/5">
                      <Plus size={14} /> Nouvelle notice d'acquisition
                    </button>
                  </div>
                ) : (
                  <div className="bg-gray-50 rounded-xl p-4 space-y-3">
                    <div className="grid grid-cols-4 gap-3">
                      <div className="col-span-2">
                        <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Notice</label>
                        <select id={`${uid}-1`} value={ligneNoticeId} onChange={e => {
                          setLigneNoticeId(e.target.value)
                          const n = notices.find(x => x.id === Number(e.target.value))
                          if (n?.prix_public) setLignePrix(String(n.prix_public))
                        }} className={inputCls}>
                          <option value="">Choisir</option>
                          {notices.map(n => <option key={n.id} value={n.id}>{n.titre} : {n.auteur} {n.isbn ? `(${n.isbn})` : ''}</option>)}
                        </select>
                      </div>
                      <div><label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Quantité</label><input id={`${uid}-2`} type="number" min={1} value={ligneQte} onChange={e => setLigneQte(Number(e.target.value))} className={inputCls} /></div>
                      <div><label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Prix unitaire</label><input id={`${uid}-3`} inputMode="decimal" value={lignePrix} onChange={e => setLignePrix(e.target.value)} className={inputCls} /></div>
                    </div>
                    <div className="flex items-end gap-3">
                      <div className="w-28"><label htmlFor={`${uid}-4`} className="text-xs text-gray-500 mb-1 block">Remise %</label><input id={`${uid}-4`} inputMode="decimal" value={ligneRemise} placeholder={String(remiseFournisseur)} onChange={e => setLigneRemise(e.target.value)} className={inputCls} /></div>
                      <div className="w-44"><label htmlFor={`${uid}-sec`} className="text-xs text-gray-500 mb-1 block">Section</label><input id={`${uid}-sec`} value={ligneSection} onChange={e => setLigneSection(e.target.value)} className={inputCls} /></div>
                      <button onClick={() => addLigneMut.mutate()} disabled={!ligneNoticeId || !lignePrix}
                        className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Ajouter</button>
                      <button onClick={() => setShowAddLigne(false)} className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                    </div>
                    <p className="text-xs text-gray-400">Sans remise saisie, la ligne reprend la remise du fournisseur ({nombreFr(remiseFournisseur)} %).</p>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </div>

      {/* Modal nouvelle commande */}
      {showNewCmd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowNewCmd(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-sm w-full mx-4" onClick={e => e.stopPropagation()}>
            <h2 className="font-semibold text-gray-900 mb-4">Nouvelle commande</h2>
            <div className="space-y-3">
              {sites.length > 1 && (
                <div><label htmlFor={`${uid}-site`} className="text-xs text-gray-500 mb-1 block">Bibliothèque émettrice</label>
                  <ChoixBibliotheque id={`${uid}-site`} valeur={newSiteId === undefined ? siteActif?.id ?? null : newSiteId} commun="Commune au réseau"
                    onChange={setNewSiteId} className={inputCls} />
                </div>
              )}
              <div><label htmlFor={`${uid}-5`} className="text-xs text-gray-500 mb-1 block">Fournisseur *</label>
                <select id={`${uid}-5`} value={newCmd.fournisseur_id} onChange={e => setNewCmd(c => ({ ...c, fournisseur_id: e.target.value }))} className={inputCls}>
                  <option value="">Choisir</option>
                  {fournisseurs.map(f => <option key={f.id} value={f.id}>{f.nom}</option>)}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div><label htmlFor={`${uid}-eng`} className="text-xs text-gray-500 mb-1 block">N° d'engagement</label><input id={`${uid}-eng`} value={newCmd.engagement} onChange={e => setNewCmd(c => ({ ...c, engagement: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-exo`} className="text-xs text-gray-500 mb-1 block">Exercice</label><input id={`${uid}-exo`} inputMode="numeric" placeholder={String(anneeCourante)} value={newCmd.exercice} onChange={e => setNewCmd(c => ({ ...c, exercice: e.target.value }))} className={inputCls} /></div>
              </div>
              <div><label htmlFor={`${uid}-env`} className="text-xs text-gray-500 mb-1 block">Ligne budgétaire</label>
                <select id={`${uid}-env`} value={newCmd.enveloppe_id} onChange={e => setNewCmd(c => ({ ...c, enveloppe_id: e.target.value }))} className={inputCls}>
                  <option value="">Aucune</option>
                  {enveloppes.map(v => <option key={v.id} value={v.id}>{v.nom}</option>)}
                </select>
              </div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowNewCmd(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={() => createCmdMut.mutate()} disabled={!newCmd.fournisseur_id} className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Créer</button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Modal nouvelle notice d'acquisition */}
      {showNewNotice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowNewNotice(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4 max-h-[90vh] overflow-auto" onClick={e => e.stopPropagation()}>
            <h2 className="font-semibold text-gray-900 mb-4">Nouvelle notice d'acquisition</h2>
            <div className="space-y-3">
              <div><label htmlFor={`${uid}-6`} className="text-xs text-gray-500 mb-1 block">Titre *</label><input id={`${uid}-6`} value={noticeForm.titre} onChange={e => setNoticeForm(f => ({ ...f, titre: e.target.value }))} className={inputCls} autoFocus /></div>
              <div className="grid grid-cols-2 gap-3">
                <div><label htmlFor={`${uid}-7`} className="text-xs text-gray-500 mb-1 block">Auteur</label><input id={`${uid}-7`} value={noticeForm.auteur} onChange={e => setNoticeForm(f => ({ ...f, auteur: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-8`} className="text-xs text-gray-500 mb-1 block">ISBN</label><input id={`${uid}-8`} value={noticeForm.isbn} onChange={e => setNoticeForm(f => ({ ...f, isbn: e.target.value }))} className={inputCls} /></div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div><label htmlFor={`${uid}-9`} className="text-xs text-gray-500 mb-1 block">Éditeur</label><input id={`${uid}-9`} value={noticeForm.editeur} onChange={e => setNoticeForm(f => ({ ...f, editeur: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-10`} className="text-xs text-gray-500 mb-1 block">Prix public</label><input id={`${uid}-10`} inputMode="decimal" value={noticeForm.prix_public} onChange={e => setNoticeForm(f => ({ ...f, prix_public: e.target.value }))} className={inputCls} /></div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div><label htmlFor={`${uid}-11`} className="text-xs text-gray-500 mb-1 block">Section</label><input id={`${uid}-11`} value={noticeForm.section} onChange={e => setNoticeForm(f => ({ ...f, section: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-12`} className="text-xs text-gray-500 mb-1 block">Genre</label><input id={`${uid}-12`} value={noticeForm.genre} onChange={e => setNoticeForm(f => ({ ...f, genre: e.target.value }))} className={inputCls} /></div>
              </div>
              <ControleTitre titre={noticeForm.titre} auteur={noticeForm.auteur} isbn={noticeForm.isbn} />
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowNewNotice(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={() => createNoticeMut.mutate()} disabled={!noticeForm.titre.trim()} className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Créer</button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Réception d'une ligne */}
      {recept && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setRecept(null)}>
          <form role="dialog" aria-modal="true" aria-label="Réception" onKeyDown={e => { if (e.key === 'Escape') setRecept(null) }}
            onSubmit={e => { e.preventDefault(); recevoirMut.mutate() }}
            className="bg-white rounded-2xl shadow-2xl p-6 max-w-lg w-full mx-4 max-h-[90vh] overflow-auto" onClick={e => e.stopPropagation()}>
            <h2 className="font-semibold text-gray-900">Réception</h2>
            <p className="text-sm text-gray-500 mb-4">{recept.titre} · {recept.quantite_recue}/{recept.quantite} reçus{recept.isbn ? ` · ISBN ${recept.isbn}` : ''}</p>
            <div className="grid grid-cols-2 gap-3">
              <div><label htmlFor={`${uid}-rq`} className="text-xs text-gray-500 mb-1 block">Quantité reçue</label>
                <input id={`${uid}-rq`} type="number" min={0} max={Math.max(recept.quantite - recept.quantite_recue, 0)} value={recForm.quantite} onChange={e => setRecForm(f => ({ ...f, quantite: Number(e.target.value) }))} className={inputCls} /></div>
              <div><label htmlFor={`${uid}-rs`} className="text-xs text-gray-500 mb-1 block">Livrés en sus</label>
                <input id={`${uid}-rs`} type="number" min={0} value={recForm.en_sus} onChange={e => setRecForm(f => ({ ...f, en_sus: Number(e.target.value) }))} className={inputCls} /></div>
              <div className="col-span-2"><label htmlFor={`${uid}-ri`} className="text-xs text-gray-500 mb-1 block">ISBN lu sur le document (contrôle de conformité)</label>
                <input id={`${uid}-ri`} value={recForm.isbn_lu} onChange={e => setRecForm(f => ({ ...f, isbn_lu: e.target.value }))} className={clsx(inputCls, 'font-mono')} /></div>
              <div className="col-span-2"><label htmlFor={`${uid}-rc`} className="text-xs text-gray-500 mb-1 block">Codes-barres, un par exemplaire</label>
                <textarea id={`${uid}-rc`} rows={3} value={recForm.codes} onChange={e => setRecForm(f => ({ ...f, codes: e.target.value }))} className={clsx(inputCls, 'font-mono')}
                  placeholder="Laissez vide : une bibliothèque à préfixe numérote elle-même" /></div>
              <div><label htmlFor={`${uid}-rt`} className="text-xs text-gray-500 mb-1 block">Statut donné</label>
                <select id={`${uid}-rt`} value={recForm.statut} onChange={e => setRecForm(f => ({ ...f, statut: e.target.value }))} className={inputCls}>
                  <option value="">Statut réglé pour le réseau</option>
                  {statutsEx.map(s => <option key={s.code} value={s.code}>{s.libelle}</option>)}
                </select></div>
              <div><label htmlFor={`${uid}-rco`} className="text-xs text-gray-500 mb-1 block">Cote</label>
                <input id={`${uid}-rco`} value={recForm.cote} onChange={e => setRecForm(f => ({ ...f, cote: e.target.value }))} className={inputCls} /></div>
              <div><label htmlFor={`${uid}-rse`} className="text-xs text-gray-500 mb-1 block">Section</label>
                <input id={`${uid}-rse`} value={recForm.section} onChange={e => setRecForm(f => ({ ...f, section: e.target.value }))} className={inputCls} /></div>
              <div><label htmlFor={`${uid}-rl`} className="text-xs text-gray-500 mb-1 block">Localisation</label>
                <input id={`${uid}-rl`} value={recForm.localisation} onChange={e => setRecForm(f => ({ ...f, localisation: e.target.value }))} className={inputCls} /></div>
            </div>
            <div className="flex gap-3 pt-4">
              <button type="button" onClick={() => setRecept(null)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
              <button type="submit" disabled={recevoirMut.isPending || (recForm.quantite < 1 && recForm.en_sus < 1)} className="flex-1 px-4 py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-40">Réceptionner</button>
            </div>
          </form>
        </div>
      )}

      {/* Anomalie */}
      {anomalie && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setAnomalie(null)}>
          <form role="dialog" aria-modal="true" aria-label="Anomalie" onKeyDown={e => { if (e.key === 'Escape') setAnomalie(null) }}
            onSubmit={e => { e.preventDefault(); anomalieMut.mutate() }}
            className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <h2 className="font-semibold text-gray-900">Signaler une anomalie</h2>
            <p className="text-sm text-gray-500 mb-4">{anomalie.titre}</p>
            <div className="grid grid-cols-3 gap-3">
              <div className="col-span-2"><label htmlFor={`${uid}-an`} className="text-xs text-gray-500 mb-1 block">Nature</label>
                <select id={`${uid}-an`} value={anoForm.nature} onChange={e => setAnoForm(f => ({ ...f, nature: e.target.value }))} className={inputCls}>
                  {valeursDe('anomalie').map(v => <option key={v.code} value={v.code}>{v.libelle}</option>)}
                </select></div>
              <div><label htmlFor={`${uid}-aq`} className="text-xs text-gray-500 mb-1 block">Quantité</label>
                <input id={`${uid}-aq`} type="number" min={1} value={anoForm.quantite} onChange={e => setAnoForm(f => ({ ...f, quantite: Number(e.target.value) }))} className={inputCls} /></div>
              <div className="col-span-3"><label htmlFor={`${uid}-ac`} className="text-xs text-gray-500 mb-1 block">Commentaire</label>
                <textarea id={`${uid}-ac`} rows={2} value={anoForm.commentaire} onChange={e => setAnoForm(f => ({ ...f, commentaire: e.target.value }))} className={inputCls} /></div>
            </div>
            <div className="flex gap-3 pt-4">
              <button type="button" onClick={() => setAnomalie(null)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
              <button type="submit" className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90">Consigner</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
