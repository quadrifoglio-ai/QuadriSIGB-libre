import { useState, useEffect, useRef, useId } from 'react'
import { useParams, useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import {
  Save, ArrowLeft, User, Building2, MapPin, Phone, Mail,
  CreditCard, Users, Wallet, CalendarDays, Search, Plus, Minus, KeyRound, Eye, EyeOff, Monitor,
  RefreshCw, Printer, AlertTriangle, MessageSquare, X, BookOpen, Clock, History,
  ArrowUpRight, ArrowDownRight,
} from 'lucide-react'
import { clsx } from 'clsx'
import { useDebounce } from '../hooks/useDebounce'
import { useSite } from '../contexts/SiteContext'
import { registerShortcut, unregisterShortcut } from '../hooks/useKeyboardShortcuts'
import SortHeader from '../components/SortHeader'
import SituationFinanciere from '../components/SituationFinanciere'
import { useSort } from '../hooks/useSort'
import { nombreFr as euroFr } from '../lib/format'
import type { SituationUsager } from '../lib/situation'
import CartesLecteur from '../components/CartesLecteur'
import AlertesLecteur from '../components/AlertesLecteur'
import { AnimationsLecteur, ChampsPersonnalises, CommunicationsLecteur, CourrielLecteur, InscriptionsSite, OutilsEmprunts, ResponsablesLecteur } from '../components/DossierLecteur'
import { messageErreur, notifier } from '../lib/dialogue'

// Dates et montants au format français : l'agent lit « 31/10/2026 » et « 2,35 € ».
const dateFr = (v?: string | null) => {
  if (!v) return ''
  // Le navigateur ramène une date seule à minuit UTC : la mention « T00:00:00 »
  // la garde dans le fuseau local et évite d'afficher la veille.
  const d = new Date(/^\d{4}-\d{2}-\d{2}$/.test(v) ? `${v}T00:00:00` : v)
  return isNaN(d.getTime()) ? v : d.toLocaleDateString('fr-FR')
}


interface Abonnement { id: number; nom: string; duree_mois: number; quota_pret: number; quota_reservation: number; tarif: number }
interface UsagerRef { id: number; numero: string; nom: string; prenom: string | null }

// Compte proche remonté par le contrôle de rapprochement
interface Doublon {
  id: number; numero: string; nom: string; prenom: string | null
  date_naissance: string | null; email: string | null; telephone: string | null
  code_postal: string | null; ville: string | null; date_expiration: string | null
  actif: number | boolean; niveau: 'certain' | 'probable' | 'possible'; motifs: string[]
}

// Séparateur interne de la clé de rapprochement : un caractère de contrôle,
// impossible à saisir dans un formulaire, donc sans collision avec les valeurs.
const SEP_RAPPROCHEMENT = '\u0001'

const NIVEAU_DOUBLON: Record<string, { label: string; classe: string }> = {
  certain:  { label: 'Doublon très probable', classe: 'bg-red-100 text-red-700' },
  probable: { label: 'À vérifier',            classe: 'bg-amber-100 text-amber-800' },
  possible: { label: 'Homonyme possible',     classe: 'bg-gray-100 text-gray-600' },
}

const EMPTY = {
  numero: '', type_usager: 'individuel', nom: '', prenom: '', raison_sociale: '',
  date_naissance: '', email: '', telephone: '',
  adresse: '', complement: '', code_postal: '', ville: '', pays: 'France',
  site_id: '',
  type_abonnement_id: '', date_inscription: new Date().toISOString().slice(0, 10),
  date_expiration: '', compte_maitre_id: '', solde_portefeuille: 0, actif: true, note: '',
  accept_mail: true, accept_sms: true, accept_courrier: true, accept_newsletter: true, sous_tutelle: false,
  champs: {} as Record<string, string>,
  sexe: '', csp: '', etablissement: '', classe: '', code_quartier: '',
}

function BanAutocomplete({ id, value, onChange, onSelect }: {
  id?: string
  value: string
  onChange: (v: string) => void
  onSelect: (a: { label: string; postcode: string; city: string }) => void
}) {
  const [suggestions, setSuggestions] = useState<{ label: string; postcode: string; city: string }[]>([])
  const [open, setOpen] = useState(false)
  const [noResult, setNoResult] = useState(false)
  const dv = useDebounce(value, 400)

  useEffect(() => {
    if (!dv || dv.length < 3) { setSuggestions([]); setNoResult(false); return }
    // La normalisation passe par le serveur : le service extérieur ne voit ni
    // l'agent, ni le poste depuis lequel le lecteur est enregistré.
    axios.get('/api/adresses/completer', { params: { q: dv, limit: 5, type: 'housenumber' } })
      .then(r => {
        const results = (r.data || []).map((a: { label: string; code_postal: string; ville: string }) => ({
          label: a.label,
          postcode: a.code_postal,
          city: a.ville,
        }))
        setSuggestions(results)
        setNoResult(results.length === 0)
        setOpen(true)
      })
      .catch(() => { setNoResult(true) })
  }, [dv])

  return (
    <div className="relative">
      <input id={id} value={value} onChange={e => { onChange(e.target.value); setOpen(true); setNoResult(false) }}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        placeholder="N° et nom de rue"
        className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
      {open && suggestions.length > 0 && (
        <ul className="absolute z-20 left-0 right-0 top-full mt-1 bg-white border border-gray-200 rounded-xl shadow-xl overflow-hidden">
          {suggestions.map((s, i) => (
            <li key={i}>
              <button type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50 flex items-center gap-2"
                onMouseDown={() => { onSelect(s); setOpen(false); setNoResult(false) }}>
                <MapPin size={12} className="text-gray-300 shrink-0" />
                {s.label}
              </button>
            </li>
          ))}
        </ul>
      )}
      {noResult && (
        <p className="mt-1 text-xs text-amber-600">Adresse non trouvée dans la BAN : saisissez le code postal et la ville manuellement ci-dessous.</p>
      )}
    </div>
  )
}

function MaitreSearch({ id, value, onChange }: { id?: string; value: string; onChange: (id: string, label: string) => void }) {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const dq = useDebounce(q, 300)
  const { data } = useQuery({
    queryKey: ['usagers-search', dq],
    queryFn: () => dq.length > 1
      ? axios.get('/api/usagers', { params: { q: dq, limit: 8 } }).then(r => r.data.items)
      : Promise.resolve([]),
    enabled: dq.length > 1,
  })

  return (
    <div className="relative">
      <input id={id} value={q || value} onChange={e => { setQ(e.target.value); setOpen(true) }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        placeholder="Rechercher un usager…"
        className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
      {open && (data as UsagerRef[] ?? []).length > 0 && (
        <ul className="absolute z-20 left-0 right-0 top-full mt-1 bg-white border border-gray-200 rounded-xl shadow-xl overflow-hidden">
          {(data as UsagerRef[]).map(u => (
            <li key={u.id}>
              <button type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50"
                onMouseDown={() => { onChange(String(u.id), `${u.nom}${u.prenom ? ' ' + u.prenom : ''} (${u.numero})`); setQ(''); setOpen(false) }}>
                {u.nom} {u.prenom} <span className="text-gray-400 text-xs">#{u.numero}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default function UsagerEditor() {
  const uid = useId()
  const { id } = useParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const isNew = !id || id === 'nouveau'
  const { siteActif, sites } = useSite()

  const [form, setForm] = useState({ ...EMPTY, site_id: siteActif?.id ?? '' })
  const [maitreLabel, setMaitreLabel] = useState('')
  const [pin, setPin] = useState('')
  const [pinConfirm, setPinConfirm] = useState('')
  const [pinVisible, setPinVisible] = useState(false)
  const nomInputRef = useRef<HTMLInputElement>(null)

  // Contrôle de rapprochement : les comptes proches de l'identité saisie.
  // Il avertit, il ne bloque pas : l'agent voit les comptes et décide.
  const [doublons, setDoublons] = useState<Doublon[]>([])
  const [doublonsOuverts, setDoublonsOuverts] = useState(false)
  const doublonsAcceptes = useRef(false)

  // Save unifié (bouton + Ctrl+S)
  const saveIfValid = () => {
    if (isNew && !pin) { notifier('Le mot de passe est obligatoire pour créer un usager.', 'erreur'); return }
    if (pin && pin !== pinConfirm) { notifier('Les deux mots de passe ne correspondent pas.', 'erreur'); return }
    if (pin && pin.length < 8) { notifier('Le mot de passe doit comporter au moins 8 caractères.', 'erreur'); return }
    // Dernier avertissement avant création : l'agent confirme depuis la fenêtre.
    if (isNew && doublons.length > 0 && !doublonsAcceptes.current) { setDoublonsOuverts(true); return }
    saveMut.mutate({ ...form, sip2_pin: pin || undefined } as any)
  }

  // Interrogation du rapprochement pendant la saisie : l'agent est averti avant
  // d'avoir rempli toute la fiche, pas au moment d'enregistrer.
  const cleRapprochement = useDebounce(
    [form.nom, form.prenom, form.date_naissance, form.email].join(SEP_RAPPROCHEMENT), 400)
  useEffect(() => {
    if (!isNew || form.type_usager === 'collectivite') { setDoublons([]); return }
    const [nom, prenom, dateNaissance, email] = cleRapprochement.split(SEP_RAPPROCHEMENT)
    if (nom.trim().length < 2 && !email.trim()) { setDoublons([]); return }
    let annule = false
    axios.get('/api/usagers/doublons', {
      params: {
        nom, prenom,
        date_naissance: dateNaissance || undefined,
        email: email || undefined,
      },
    }).then(r => { if (!annule) setDoublons((r.data?.items ?? []) as Doublon[]) })
      .catch(() => { if (!annule) setDoublons([]) })
    return () => { annule = true }
  }, [cleRapprochement, isNew, form.type_usager])

  // Ctrl+S et Esc + exposition dans Ctrl+K
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // Palette cmdk ouverte ? elle gère ses touches, on ne fait rien
      if (document.querySelector('[cmdk-root]')) return

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault()
        saveIfValid()
      } else if (e.key === 'Escape') {
        const target = e.target as HTMLElement
        if (target?.tagName === 'INPUT' || target?.tagName === 'TEXTAREA') return
        navigate('/usagers')
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [form, pin, pinConfirm, isNew])

  useEffect(() => {
    registerShortcut('usager-save', {
      combo: 'Ctrl+S', label: 'Enregistrer l\'usager', handler: () => saveIfValid(),
    })
    registerShortcut('usager-back', {
      combo: 'Esc', label: 'Retour à la liste', handler: () => navigate('/usagers'),
    })
    return () => { unregisterShortcut('usager-save'); unregisterShortcut('usager-back') }
  }, [])
  const [activeTab, setActiveTab] = useState<'identite' | 'adresse' | 'abonnement' | 'cartes' | 'famille' | 'notes' | 'prets' | 'historique' | 'marqueurs' | 'messages' | 'animations' | 'communications'>('identite')
  const [ecrire, setEcrire] = useState(false)
  const [parametresAdresse] = useSearchParams()
  useEffect(() => { if (parametresAdresse.get('onglet') === 'prets') setActiveTab('prets') }, [parametresAdresse])

  // Auto-focus nom sur création (doit rester après la déclaration de activeTab : TDZ sinon)
  useEffect(() => {
    if (isNew && activeTab === 'identite') {
      const t = setTimeout(() => nomInputRef.current?.focus(), 100)
      return () => clearTimeout(t)
    }
  }, [isNew, activeTab])
  const [prets, setPrets] = useState<any[]>([])
  const [pretsLoading, setPretsLoading] = useState(false)
  const [pretsMsg, setPretsMsg] = useState<string | null>(null)

  useEffect(() => {
    if (activeTab !== 'prets' || isNew) return
    setPretsLoading(true)
    axios.get(`/api/circulation/prets/usager/${id}`).then(r => {
      setPrets((r.data as any[]).filter((p: any) => p.statut === 'en_cours'))
    }).catch(() => {}).finally(() => setPretsLoading(false))
  }, [activeTab, id, isNew])

  async function prolongerTout() {
    const actifs = prets.filter(p => !p.retour_reclame)
    if (!actifs.length) return
    let ok = 0; let err = 0
    await Promise.all(actifs.map(p =>
      axios.post(`/api/circulation/prolonger/${p.id}`, {}).then(() => ok++).catch(() => err++)
    ))
    const r = await axios.get(`/api/circulation/prets/usager/${id}`)
    setPrets((r.data as any[]).filter((p: any) => p.statut === 'en_cours'))
    setPretsMsg(err > 0 ? `${ok} prolongé(s), ${err} échec(s)` : `${ok} prêt(s) prolongé(s)`)
    setTimeout(() => setPretsMsg(null), 4000)
  }

  async function prolongerUn(pretId: number) {
    try {
      await axios.post(`/api/circulation/prolonger/${pretId}`, {})
      const r = await axios.get(`/api/circulation/prets/usager/${id}`)
      setPrets((r.data as any[]).filter((p: any) => p.statut === 'en_cours'))
    } catch (e: any) { setPretsMsg(e?.response?.data?.detail ?? 'Prolongation impossible') ; setTimeout(() => setPretsMsg(null), 3000) }
  }

  // Calcule la date d'expiration : inscription + durée abonnement, ou inscription + 1 an par défaut
  const calcExpiration = (inscription: string, aboId: string, abos: Abonnement[]): string => {
    if (!inscription) return ''
    const base = new Date(inscription)
    const abo = abos.find(a => String(a.id) === aboId)
    const mois = abo ? abo.duree_mois : 12
    base.setMonth(base.getMonth() + mois)
    return base.toISOString().slice(0, 10)
  }

  const { data: usager } = useQuery({
    queryKey: ['usager', id],
    queryFn: () => axios.get(`/api/usagers/${id}`).then(r => r.data),
    enabled: !isNew,
  })
  // Réglages de la fiche : quels champs sont présents, obligatoires, et ceux que l'établissement ajoute.
  const { data: champsFiche = [] } = useQuery<any[]>({
    queryKey: ['fiche-lecteur-champs'],
    queryFn: () => axios.get('/api/fiche-lecteur/champs').then(r => r.data),
  })
  const { data: categories = [] } = useQuery<{ code: string; libelle: string; actif: number }[]>({
    queryKey: ['fiche-lecteur-csp'],
    queryFn: () => axios.get('/api/fiche-lecteur/csp').then(r => r.data),
  })
  const visible = (code: string) => champsFiche.find(c => c.code === code)?.visible !== false
  const requis = (code: string) => champsFiche.find(c => c.code === code)?.obligatoire ? ' *' : ''

  const { data: abonnements = [] } = useQuery<Abonnement[]>({
    queryKey: ['abonnements'],
    queryFn: () => axios.get('/api/admin/abonnements').then(r => r.data),
  })
  // Ce que le lecteur doit, ce qui reste sur son porte-monnaie et la suspension
  // qui court : l'agent le lit en haut du dossier, avant d'ouvrir un onglet.
  const { data: situation = null, isError: situationEnEchec } = useQuery<SituationUsager>({
    queryKey: ['situation-usager', id],
    queryFn: () => axios.get(`/api/amendes/usager/${id}/situation`).then(r => r.data),
    enabled: !isNew,
  })

  useEffect(() => {
    if (usager) {
      setForm({
        numero: usager.numero ?? '',
        type_usager: usager.type_usager ?? 'individuel',
        nom: usager.nom ?? '',
        prenom: usager.prenom ?? '',
        raison_sociale: usager.raison_sociale ?? '',
        date_naissance: usager.date_naissance ?? '',
        email: usager.email ?? '',
        telephone: usager.telephone ?? '',
        adresse: usager.adresse ?? '',
        complement: usager.complement ?? '',
        code_postal: usager.code_postal ?? '',
        ville: usager.ville ?? '',
        pays: usager.pays ?? 'France',
        type_abonnement_id: usager.type_abonnement_id ? String(usager.type_abonnement_id) : '',
        date_inscription: usager.date_inscription ?? '',
        date_expiration: usager.date_expiration ?? '',
        compte_maitre_id: usager.compte_maitre_id ? String(usager.compte_maitre_id) : '',
        solde_portefeuille: usager.solde_portefeuille ?? 0,
        site_id: usager.site_id ? String(usager.site_id) : '',
        actif: usager.actif,
        note: usager.note ?? '',
        accept_mail: usager.accept_mail ?? true,
        accept_sms: usager.accept_sms ?? true,
        accept_courrier: usager.accept_courrier ?? true,
        accept_newsletter: usager.accept_newsletter ?? true,
        sous_tutelle: !!usager.sous_tutelle,
        champs: usager.champs ?? {},
        sexe: usager.sexe ?? '',
        csp: usager.csp ?? '',
        etablissement: usager.etablissement ?? '',
        classe: usager.classe ?? '',
        code_quartier: usager.code_quartier ?? '',
      })
      if (usager.maitre) setMaitreLabel(`${usager.maitre.nom}${usager.maitre.prenom ? ' ' + usager.maitre.prenom : ''} (${usager.maitre.numero})`)
    }
  }, [usager])

  const saveMut = useMutation({
    mutationFn: (body: typeof EMPTY) => {
      const payload = {
        ...body,
        type_abonnement_id: body.type_abonnement_id ? Number(body.type_abonnement_id) : null,
        compte_maitre_id: body.compte_maitre_id ? Number(body.compte_maitre_id) : null,
        date_naissance: body.date_naissance || null,
        date_inscription: body.date_inscription || null,
        date_expiration: body.date_expiration || null,
        numero: body.numero || null,
      }
      return isNew
        ? axios.post('/api/usagers', payload)
        : axios.put(`/api/usagers/${id}`, payload)
    },
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['usagers'] })
      notifier('Fiche enregistrée', 'succes')
      if (isNew) navigate(`/usagers/${r.data.id}`, { replace: true })
      else qc.invalidateQueries({ queryKey: ['usager', id] })
    },
    onError: (e) => notifier(messageErreur(e), 'erreur'),
  })

  // Webkiosk : vérifier si configuré
  const { data: webkioskStatus } = useQuery({
    queryKey: ['webkiosk-status'],
    queryFn: () => axios.get('/api/webkiosk/status').then(r => r.data),
    staleTime: 60_000,
  })

  const f = (field: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm(prev => ({ ...prev, [field]: e.target.value }))

  const inputCls = "w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
  const labelCls = "text-xs font-medium text-gray-600 block mb-1"

  const TABS = [
    { key: 'identite',    label: 'Identité' },
    { key: 'adresse',     label: 'Adresse' },
    { key: 'abonnement',  label: 'Abonnement' }, ...(isNew ? [] : [{ key: 'cartes', label: 'Cartes et droits' }]),
    { key: 'famille',     label: 'Famille' },
    { key: 'notes',       label: 'Notes' },
    ...(!isNew ? [
      { key: 'prets',       label: 'Prêts' },
      { key: 'historique',  label: 'Historique' },
      { key: 'marqueurs',   label: 'Marqueurs' },
      { key: 'messages',    label: 'Messages' },
      { key: 'animations',  label: 'Animations' },
      { key: 'communications', label: 'Envois' },
    ] : []),
  ] as const

  return (
    <div className="p-8 max-w-5xl">
      {/* Header */}
      <div className="flex items-center gap-4 mb-6">
        <button onClick={() => navigate(-1)} aria-label="Revenir à l'écran précédent" className="text-gray-400 hover:text-gray-600">
          <ArrowLeft size={18} />
        </button>
        <div className="flex-1">
          <h1 className="text-2xl font-bold text-gray-900">
            {isNew ? 'Nouvel usager' : (form.type_usager === 'collectivite' ? form.raison_sociale : `${form.nom} ${form.prenom ?? ''}`)}
          </h1>
          {!isNew && <p className="text-sm text-gray-400">N° {form.numero}</p>}
        </div>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-2 text-sm text-gray-500 cursor-pointer">
            <input type="checkbox" checked={form.actif} onChange={e => setForm(p => ({...p, actif: e.target.checked}))} />
            Actif
          </label>
          {!isNew && (
            <>
              <button onClick={() => {
                axios.post(`/api/usagers/${id}/renouveler`).then(r => {
                  setForm(p => ({ ...p, date_expiration: r.data.date_expiration }))
                  qc.invalidateQueries({ queryKey: ['usager', id] })
                }).catch(e => notifier(messageErreur(e), 'erreur'))
              }} className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50">
                <RefreshCw size={13} className="text-primary" /> Renouveler
              </button>
              <button onClick={() => setEcrire(true)} disabled={!form.email} title={form.email ? '' : "Ce lecteur n'a pas d'adresse de courriel"}
                className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50 disabled:opacity-40">
                <Mail size={13} className="text-primary" /> Écrire
              </button>
              <button onClick={() => window.open(`/api/usagers/${id}/carte-pdf`, '_blank')}
                className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50">
                <Printer size={13} className="text-primary" /> Carte
              </button>
            </>
          )}
          <button onClick={saveIfValid} disabled={saveMut.isPending}
            title="Ctrl+S"
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700 disabled:opacity-60">
            <Save size={14} />
            {saveMut.isPending ? 'Enregistrement…' : 'Enregistrer'}
          </button>
        </div>
      </div>

      {/* Situation financière : amendes en cours, porte-monnaie, suspension */}
      {!isNew && (
        <div className="sticky top-0 z-10 bg-surface pb-2 mb-2">
          <AlertesLecteur usagerId={Number(id)} siteId={siteActif?.id} />
        </div>
      )}
      {ecrire && <CourrielLecteur usagerId={Number(id)} onClose={() => { setEcrire(false); qc.invalidateQueries({ queryKey: ['usager', id] }) }} />}
      {!isNew && (
        <div className="mb-6">
          <SituationFinanciere variante="dossier"
            situation={situationEnEchec ? 'indisponible' : situation} />
        </div>
      )}

      {/* Onglets */}
      <div className="flex flex-wrap gap-1 mb-6 border-b border-gray-100">
        {TABS.map(t => (
          <button key={t.key} onClick={() => setActiveTab(t.key as typeof activeTab)}
            className={clsx('px-3 py-2 text-sm font-medium rounded-t-lg transition-colors whitespace-nowrap',
              activeTab === t.key ? 'text-primary border-b-2 border-primary' : 'text-gray-400 hover:text-gray-700')}>
            {t.label}
          </button>
        ))}
      </div>

      <div className="bg-white rounded-xl shadow-card p-6 space-y-4">

        {/* IDENTITÉ */}
        {activeTab === 'identite' && (
          <>
            {isNew && doublons.length > 0 && (
              <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-3">
                <AlertTriangle size={16} className="text-amber-500 shrink-0 mt-0.5" />
                <div className="flex-1">
                  <p className="text-sm font-medium text-amber-800">
                    {doublons.length === 1
                      ? 'Un compte proche de cette identité existe déjà.'
                      : `${doublons.length} comptes proches de cette identité existent déjà.`}
                  </p>
                  <p className="text-xs text-amber-700">
                    L'inscription reste possible : vérifiez qu'il ne s'agit pas du même lecteur.
                  </p>
                </div>
                <button type="button" onClick={() => setDoublonsOuverts(true)}
                  className="px-3 py-1.5 bg-white border border-amber-300 text-amber-800 rounded-lg text-xs hover:bg-amber-100">
                  Voir les comptes
                </button>
              </div>
            )}

            <div role="group" aria-labelledby={`${uid}-type-usager`}>
              <span id={`${uid}-type-usager`} className={labelCls}>Type d'usager</span>
              <div className="flex gap-3">
                {[
                  { v: 'individuel',   label: 'Individuel',   Icon: User },
                  { v: 'collectivite', label: 'Collectivité', Icon: Building2 },
                ].map(({ v, label, Icon }) => (
                  <label key={v} className={clsx('flex items-center gap-2 px-4 py-2.5 rounded-xl border cursor-pointer flex-1 justify-center',
                    form.type_usager === v ? 'border-primary bg-primary/5 text-primary' : 'border-gray-200 text-gray-500')}>
                    <input type="radio" name="type_usager" value={v} checked={form.type_usager === v} onChange={f('type_usager')} className="hidden" />
                    <Icon size={15} /> <span className="text-sm font-medium">{label}</span>
                  </label>
                ))}
              </div>
            </div>

            {form.type_usager === 'collectivite' ? (
              <div>
                <label htmlFor={`${uid}-1`} className={labelCls}>Raison sociale</label>
                <input id={`${uid}-1`} value={form.raison_sociale} onChange={f('raison_sociale')} className={inputCls} />
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-2`} className={labelCls}>Nom *</label>
                  <input id={`${uid}-2`} ref={nomInputRef} value={form.nom} onChange={f('nom')} required className={inputCls} aria-label="Nom de l'usager" />
                </div>
                <div>
                  <label htmlFor={`${uid}-3`} className={labelCls}>Prénom</label>
                  <input id={`${uid}-3`} value={form.prenom} onChange={f('prenom')} className={inputCls} aria-label="Prénom de l'usager" />
                </div>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor={`${uid}-4`} className={labelCls}>Numéro <span className="text-gray-400 font-normal">(vide = auto)</span></label>
                <input id={`${uid}-4`} value={form.numero} onChange={f('numero')} placeholder="auto" className={inputCls} />
              </div>
              <div className={visible('date_naissance') ? '' : 'hidden'}>
                <label htmlFor={`${uid}-5`} className={labelCls}>Date de naissance{requis('date_naissance')}{usager?.tranche_age ? <span className="text-gray-400 font-normal"> : {usager.tranche_age}</span> : null}</label>
                <input id={`${uid}-5`} type="date" value={form.date_naissance} onChange={f('date_naissance')} className={inputCls} />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className={visible('email') ? '' : 'hidden'}>
                <label htmlFor={`${uid}-6`} className={labelCls}><Mail size={11} className="inline mr-1" />Courriel{requis('email')}</label>
                <input id={`${uid}-6`} type="email" value={form.email} onChange={f('email')} className={inputCls} />
              </div>
              <div className={visible('telephone') ? '' : 'hidden'}>
                <label htmlFor={`${uid}-7`} className={labelCls}><Phone size={11} className="inline mr-1" />Téléphone{requis('telephone')}</label>
                <input id={`${uid}-7`} value={form.telephone} onChange={f('telephone')} className={inputCls} />
              </div>
            </div>

            {/* Données réseau */}
            {form.type_usager === 'collectivite' ? (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-8`} className={labelCls}>Établissement</label>
                  <input id={`${uid}-8`} value={form.etablissement} onChange={f('etablissement')} placeholder="École, organisme…" className={inputCls} />
                </div>
                <div>
                  <label htmlFor={`${uid}-9`} className={labelCls}>Classe / niveau</label>
                  <input id={`${uid}-9`} value={form.classe} onChange={f('classe')} className={inputCls} />
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-3 gap-3">
                <div className={visible('sexe') ? '' : 'hidden'}>
                  <label htmlFor={`${uid}-10`} className={labelCls}>Sexe{requis('sexe')}</label>
                  <select id={`${uid}-10`} value={form.sexe} onChange={f('sexe')} className={inputCls}>
                    <option value="">-</option>
                    <option value="F">Féminin</option>
                    <option value="M">Masculin</option>
                    <option value="autre">Autre</option>
                    <option value="non_renseigne">Non renseigné</option>
                  </select>
                </div>
                <div className={visible('csp') ? '' : 'hidden'}>
                  <label htmlFor={`${uid}-11`} className={labelCls}>Catégorie socioprofessionnelle{requis('csp')}</label>
                  <select id={`${uid}-11`} value={form.csp} onChange={f('csp')} className={inputCls}>
                    <option value="">-</option>
                    {form.csp && !categories.some(c => c.code === form.csp) && <option value={form.csp}>{form.csp} (reprise)</option>}
                    {categories.filter(c => c.actif || c.code === form.csp).map(c => <option key={c.code} value={c.code}>{c.libelle}</option>)}
                  </select>
                </div>
                <div className={visible('code_quartier') ? '' : 'hidden'}>
                  <label htmlFor={`${uid}-12`} className={labelCls}>Code quartier{requis('code_quartier')}</label>
                  <input id={`${uid}-12`} value={form.code_quartier} onChange={f('code_quartier')} className={inputCls} />
                </div>
              </div>
            )}

            {/* Bibliothèque d'inscription + consentements */}
            <div className="grid grid-cols-3 gap-4 mt-2">
              <div>
                <label htmlFor={`${uid}-13`} className={labelCls}><Building2 size={11} className="inline mr-1" />Bibliothèque d'inscription</label>
                <select id={`${uid}-13`} value={form.site_id} onChange={e => setForm(p => ({ ...p, site_id: e.target.value }))} className={inputCls}>
                  <option value="">Choisir</option>
                  {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
                </select>
              </div>
              <div className="flex items-end pb-1">
                <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
                  <input type="checkbox" checked={form.accept_mail} onChange={e => setForm(p => ({ ...p, accept_mail: e.target.checked }))}
                    className="rounded border-gray-300 text-primary focus:ring-primary" />
                  <Mail size={12} className="text-gray-400" /> Accepte les mails
                </label>
              </div>
              <div className="flex items-end pb-1">
                <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
                  <input type="checkbox" checked={form.accept_sms} onChange={e => setForm(p => ({ ...p, accept_sms: e.target.checked }))}
                    className="rounded border-gray-300 text-primary focus:ring-primary" />
                  <Phone size={12} className="text-gray-400" /> Accepte les SMS
                </label>
              </div>
            </div>

            <div className="flex flex-wrap gap-5 text-sm text-gray-600" data-testid="preferences-fiche">
              <label className="flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={form.accept_courrier} onChange={e => setForm(p => ({ ...p, accept_courrier: e.target.checked }))} className="rounded border-gray-300 text-primary focus:ring-primary" />Accepte le courrier</label>
              <label className="flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={form.accept_newsletter} onChange={e => setForm(p => ({ ...p, accept_newsletter: e.target.checked }))} className="rounded border-gray-300 text-primary focus:ring-primary" />Accepte la lettre d'information</label>
              <label className="flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={form.sous_tutelle} onChange={e => setForm(p => ({ ...p, sous_tutelle: e.target.checked }))} className="rounded border-gray-300 text-primary focus:ring-primary" />Personne protégée : les avis vont à ses responsables</label>
              {usager?.courriel_invalide_le && <span className="text-xs text-red-600">Adresse de courriel revenue non distribuée le {dateFr(usager.courriel_invalide_le)} : corrigez-la pour la rétablir.</span>}
            </div>
            <ChampsPersonnalises champs={champsFiche} onglet="identite" valeurs={form.champs} surChange={(c, v) => setForm(p => ({ ...p, champs: { ...p.champs, [c]: v } }))} />

            {/* Mot de passe espace lecteur */}
            <div className="border-t border-gray-100 pt-4" role="group" aria-labelledby={`${uid}-mot-de-passe`}>
              <span id={`${uid}-mot-de-passe`} className={labelCls}>
                <KeyRound size={11} className="inline mr-1" />
                Mot de passe espace lecteur {isNew ? <span className="text-red-500">*</span> : <span className="text-gray-400 font-normal">(laisser vide = ne pas modifier)</span>}
              </span>
              <div className="grid grid-cols-2 gap-3">
                <div className="relative">
                  <input
                    type={pinVisible ? 'text' : 'password'}
                    value={pin}
                    onChange={e => setPin(e.target.value)}
                    aria-label="Nouveau mot de passe"
                    placeholder={isNew ? 'Mot de passe obligatoire (min. 8 car.)' : 'Nouveau mot de passe (min. 8 car.)…'}
                    className={inputCls + ' pr-9'}
                    autoComplete="new-password"
                  />
                  <button type="button" onClick={() => setPinVisible(v => !v)}
                    aria-label={pinVisible ? "Masquer le code d'accès" : "Afficher le code d'accès"}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600">
                    {pinVisible ? <EyeOff size={14} /> : <Eye size={14} />}
                  </button>
                </div>
                <div>
                  <input
                    type={pinVisible ? 'text' : 'password'}
                    value={pinConfirm}
                    onChange={e => setPinConfirm(e.target.value)}
                    aria-label="Confirmer le mot de passe"
                    placeholder="Confirmer le mot de passe"
                    className={inputCls + (pin && pinConfirm && pin !== pinConfirm ? ' border-red-400 ring-1 ring-red-300' : '')}
                    autoComplete="new-password"
                  />
                </div>
              </div>
              {pin && pinConfirm && pin !== pinConfirm && (
                <p className="text-xs text-red-500 mt-1">Les mots de passe ne correspondent pas.</p>
              )}
            </div>
          </>
        )}

        {/* ADRESSE */}
        {activeTab === 'adresse' && (
          <>
            <div>
              <label htmlFor={`${uid}-adresse`} className={labelCls}><MapPin size={11} className="inline mr-1" />Adresse</label>
              <BanAutocomplete
                id={`${uid}-adresse`}
                value={form.adresse}
                onChange={v => setForm(p => ({ ...p, adresse: v }))}
                onSelect={a => setForm(p => ({ ...p, adresse: a.label.split(' ').slice(0, -2).join(' '), code_postal: a.postcode, ville: a.city }))}
              />
            </div>
            <div>
              <label htmlFor={`${uid}-14`} className={labelCls}>Complément</label>
              <input id={`${uid}-14`} value={form.complement} onChange={f('complement')} placeholder="Bât., étage, appartement…" className={inputCls} />
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label htmlFor={`${uid}-15`} className={labelCls}>Code postal</label>
                <input id={`${uid}-15`} value={form.code_postal} onChange={f('code_postal')} className={inputCls} />
              </div>
              <div className="col-span-2">
                <label htmlFor={`${uid}-16`} className={labelCls}>Ville</label>
                <input id={`${uid}-16`} value={form.ville} onChange={f('ville')} className={inputCls} />
              </div>
            </div>
            <div>
              <label htmlFor={`${uid}-17`} className={labelCls}>Pays</label>
              <input id={`${uid}-17`} value={form.pays} onChange={f('pays')} className={inputCls} />
            </div>
            <ChampsPersonnalises champs={champsFiche} onglet="adresse" valeurs={form.champs} surChange={(c, v) => setForm(p => ({ ...p, champs: { ...p.champs, [c]: v } }))} />
          </>
        )}

        {/* ABONNEMENT */}
        {activeTab === 'abonnement' && (
          <>
            <div>
              <label htmlFor={`${uid}-18`} className={labelCls}><CreditCard size={11} className="inline mr-1" />Type d'abonnement</label>
              <select id={`${uid}-18`} value={form.type_abonnement_id}
                onChange={e => {
                  const aboId = e.target.value
                  setForm(p => ({
                    ...p,
                    type_abonnement_id: aboId,
                    date_expiration: calcExpiration(p.date_inscription, aboId, abonnements),
                  }))
                }}
                className={inputCls}>
                <option value="">Aucun</option>
                {abonnements.map(a => (
                  <option key={a.id} value={a.id}>{a.nom} : {a.quota_pret} prêts, {a.duree_mois} mois{a.tarif > 0 ? `, ${a.tarif}€` : ''}</option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor={`${uid}-19`} className={labelCls}><CalendarDays size={11} className="inline mr-1" />Date d'inscription</label>
                <input id={`${uid}-19`} type="date" value={form.date_inscription}
                  onChange={e => {
                    const insc = e.target.value
                    setForm(p => ({
                      ...p,
                      date_inscription: insc,
                      date_expiration: calcExpiration(insc, p.type_abonnement_id, abonnements),
                    }))
                  }}
                  className={inputCls} />
              </div>
              <div>
                <label htmlFor={`${uid}-20`} className={labelCls}>Date d'expiration</label>
                <input id={`${uid}-20`} type="date" value={form.date_expiration} onChange={f('date_expiration')} className={inputCls} />
              </div>
            </div>

            {!isNew && <InscriptionsSite usagerId={Number(id)} abonnements={abonnements} />}
            <ChampsPersonnalises champs={champsFiche} onglet="abonnement" valeurs={form.champs} surChange={(c, v) => setForm(p => ({ ...p, champs: { ...p.champs, [c]: v } }))} />

            {/* Porte-monnaie */}
            {/* Un encaissement change aussi le solde lu par le bandeau du haut. */}
            <PorteMonnaieSection usagerId={isNew ? null : Number(id)} solde={usager?.solde_portefeuille ?? form.solde_portefeuille}
              onUpdate={() => {
                qc.invalidateQueries({ queryKey: ['usager', id] })
                qc.invalidateQueries({ queryKey: ['situation-usager', id] })
              }} />

            {/* Webkiosk : réservation de poste */}
            {!isNew && webkioskStatus?.enabled && (
              <div className="border-t border-gray-100 pt-4">
                <span className={labelCls}><Monitor size={11} className="inline mr-1" />Poste multimédia (Webkiosk)</span>
                <button onClick={() => {
                  axios.get(`/api/webkiosk/sso-link/${id}`).then(r => {
                    window.open(r.data.url, '_blank')
                  }).catch(() => notifier('Impossible de générer le lien Webkiosk.', 'erreur'))
                }} className="flex items-center gap-1 text-xs bg-indigo-50 text-indigo-700 border border-indigo-200 px-3 py-1.5 rounded-lg hover:bg-indigo-100">
                  <Monitor size={11} /> Réserver un poste
                </button>
              </div>
            )}
          </>
        )}

        {/* FAMILLE */}
        {activeTab === 'famille' && (
          <>
            <div>
              <label htmlFor={`${uid}-compte-maitre`} className={labelCls}><Users size={11} className="inline mr-1" />Compte maître <span className="text-gray-400 font-normal">(optionnel : rattache cet usager à un compte principal)</span></label>
              <MaitreSearch
                id={`${uid}-compte-maitre`}
                value={maitreLabel}
                onChange={(id, label) => { setForm(p => ({...p, compte_maitre_id: id})); setMaitreLabel(label) }}
              />
              {form.compte_maitre_id && (
                <button type="button" onClick={() => { setForm(p => ({...p, compte_maitre_id: ''})); setMaitreLabel('') }}
                  className="mt-1 text-xs text-gray-400 hover:text-red-500">Supprimer le lien</button>
              )}
            </div>

            {!isNew && usager?.fils?.length > 0 && (
              <div>
                <span className={labelCls}>Comptes fils</span>
                <div className="space-y-1">
                  {usager.fils.map((f: UsagerRef & { type_usager: string }) => (
                    <div key={f.id} className="flex items-center justify-between p-2.5 bg-gray-50 rounded-lg">
                      <span className="text-sm text-gray-700">{f.nom} {f.prenom} <span className="text-gray-400 text-xs">#{f.numero}</span></span>
                      <a href={`/usagers/${f.id}`} className="text-xs text-primary hover:underline">Ouvrir →</a>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}

        {activeTab === 'famille' && !isNew && <ResponsablesLecteur usagerId={Number(id)} />}
        {activeTab === 'famille' && <ChampsPersonnalises champs={champsFiche} onglet="famille" valeurs={form.champs} surChange={(c, v) => setForm(p => ({ ...p, champs: { ...p.champs, [c]: v } }))} />}
        {activeTab === 'notes' && <ChampsPersonnalises champs={champsFiche} onglet="notes" valeurs={form.champs} surChange={(c, v) => setForm(p => ({ ...p, champs: { ...p.champs, [c]: v } }))} />}
        {activeTab === 'animations' && !isNew && <AnimationsLecteur usagerId={Number(id)} fiche={form} />}
        {activeTab === 'communications' && !isNew && <CommunicationsLecteur usagerId={Number(id)} />}

        {/* NOTES */}
        {activeTab === 'notes' && (
          <div>
            <label htmlFor={`${uid}-21`} className={labelCls}>Note interne</label>
            <textarea id={`${uid}-21`} value={form.note} onChange={f('note')} rows={8}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 resize-none" />
          </div>
        )}

        {/* PRÊTS */}
        {activeTab === 'prets' && (
          <div className="space-y-3">
            <OutilsEmprunts usagerId={Number(id)} prets={prets} surChange={() => axios.get(`/api/circulation/prets/usager/${id}`).then(r => setPrets((r.data as any[]).filter((p: any) => p.statut === 'en_cours')))} />
            {pretsMsg && (
              <div className="px-3 py-2 rounded-lg bg-green-50 text-green-700 text-xs border border-green-200">{pretsMsg}</div>
            )}
            <div className="flex items-center justify-between">
              <p className="text-xs text-gray-400 font-medium uppercase tracking-wide">
                <BookOpen size={11} className="inline mr-1"/>{prets.length} prêt{prets.length !== 1 ? 's' : ''} en cours
              </p>
              {prets.length > 1 && (
                <button onClick={prolongerTout}
                  className="flex items-center gap-1.5 px-3 py-1.5 text-xs border border-gray-200 rounded-lg text-gray-600 hover:bg-gray-50 transition-colors">
                  <RefreshCw size={11}/>Prolonger tout
                </button>
              )}
            </div>
            {pretsLoading ? (
              <div className="flex items-center gap-2 text-xs text-gray-400 py-4">
                <RefreshCw size={13} className="animate-spin"/>Chargement…
              </div>
            ) : prets.length === 0 ? (
              <p className="text-sm text-gray-400 py-4 text-center">Aucun prêt en cours</p>
            ) : (
              <div className="space-y-1.5">
                {prets.map((p: any) => {
                  const today = new Date().toISOString().slice(0, 10)
                  const retard = p.date_retour_prevue && p.date_retour_prevue < today
                  const maxAtteint = p.nb_prolongations_max != null && p.nb_prolongations >= p.nb_prolongations_max
                  return (
                    <div key={p.id} className={clsx('rounded-lg px-3 py-2.5 text-xs flex items-start justify-between gap-3',
                      p.retour_reclame ? 'bg-purple-50 border border-purple-200'
                      : retard ? 'bg-red-50 border border-red-100'
                      : 'bg-gray-50 border border-gray-100')}>
                      <div className="min-w-0">
                        <p className="font-medium text-gray-700 truncate">{p.titre}</p>
                        <p className={clsx('mt-0.5', retard ? 'text-red-500' : 'text-gray-400')}>
                          <Clock size={10} className="inline mr-1"/>
                          {retard ? <><AlertTriangle size={10} className="inline mr-0.5"/>{p.retard_jours}j de retard</> : `Retour le ${dateFr(p.date_retour_prevue)}`}
                        </p>
                        {p.nb_prolongations > 0 && (
                          <p className="text-gray-400 mt-0.5">
                            {p.nb_prolongations_max != null
                              ? `${p.nb_prolongations}/${p.nb_prolongations_max} prolongation${p.nb_prolongations > 1 ? 's' : ''}`
                              : `${p.nb_prolongations} prolongation${p.nb_prolongations > 1 ? 's' : ''}`}
                          </p>
                        )}
                        {p.retour_reclame && <p className="text-purple-600 font-semibold mt-0.5 text-[10px] uppercase">Retour réclamé</p>}
                      </div>
                      <button onClick={() => prolongerUn(p.id)} disabled={maxAtteint || p.retour_reclame}
                        title={maxAtteint ? 'Maximum atteint' : 'Prolonger'}
                        className={clsx('shrink-0 text-xs whitespace-nowrap',
                          maxAtteint || p.retour_reclame ? 'text-gray-300 cursor-not-allowed' : 'text-primary hover:underline')}>
                        Prolonger
                      </button>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        )}

        {/* HISTORIQUE */}
        {activeTab === 'cartes' && !isNew && <CartesLecteur usagerId={Number(id)} />}
        {activeTab === 'historique' && !isNew && <HistoriqueTab usagerId={Number(id)} />}

        {/* MARQUEURS */}
        {activeTab === 'marqueurs' && !isNew && <MarqueursTab usagerId={Number(id)} />}

        {/* MESSAGES DE CIRCULATION */}
        {activeTab === 'messages' && !isNew && <MessagesCircTab usagerId={Number(id)} />}
      </div>

      {saveMut.isError && (
        <p className="mt-3 text-sm text-red-600" role="alert">{messageErreur(saveMut.error)}</p>
      )}

      {/* Contrôle de rapprochement : l'agent voit les comptes proches et décide */}
      {doublonsOuverts && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          role="dialog" aria-modal="true" aria-labelledby={`${uid}-doublons-titre`}>
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl p-6 space-y-4 max-h-[85vh] overflow-y-auto">
            <div className="flex items-start gap-3">
              <AlertTriangle size={20} className="text-amber-500 shrink-0 mt-0.5" />
              <div>
                <h2 id={`${uid}-doublons-titre`} className="text-lg font-semibold text-gray-900">
                  {doublons.length === 1 ? 'Un compte proche existe déjà' : `${doublons.length} comptes proches existent déjà`}
                </h2>
                <p className="text-sm text-gray-500">
                  Ces comptes portent le même nom, le même prénom et la même date de naissance,
                  ou la même adresse électronique. Ouvrez le compte existant s'il s'agit du même
                  lecteur, sinon poursuivez l'inscription.
                </p>
              </div>
            </div>

            <ul className="space-y-2">
              {doublons.map(d => (
                <li key={d.id} className="border border-gray-200 rounded-xl p-3">
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-gray-900 truncate">
                        {d.nom} {d.prenom ?? ''} <span className="text-gray-400 font-normal">n° {d.numero}</span>
                      </p>
                      <p className="text-xs text-gray-500 truncate">
                        {[d.date_naissance ? `né(e) le ${dateFr(d.date_naissance)}` : null, d.email, d.telephone,
                          [d.code_postal, d.ville].filter(Boolean).join(' ') || null]
                          .filter(Boolean).join(' : ')}
                      </p>
                      <p className="text-xs text-gray-400 mt-0.5">{d.motifs.join(' · ')}</p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className={clsx('px-2 py-0.5 rounded-full text-xs font-medium',
                        NIVEAU_DOUBLON[d.niveau]?.classe)}>
                        {NIVEAU_DOUBLON[d.niveau]?.label ?? d.niveau}
                      </span>
                      {!d.actif && <span className="text-xs text-gray-400">inactif</span>}
                      <button type="button" onClick={() => { setDoublonsOuverts(false); navigate(`/usagers/${d.id}`) }}
                        className="px-3 py-1.5 bg-gray-100 text-gray-600 rounded-lg text-xs hover:bg-gray-200">
                        Ouvrir
                      </button>
                    </div>
                  </div>
                </li>
              ))}
            </ul>

            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setDoublonsOuverts(false)}
                className="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200">
                Revenir à la saisie
              </button>
              <button type="button" onClick={() => {
                // L'agent tranche : ce n'est pas le même lecteur, on crée le compte.
                doublonsAcceptes.current = true
                setDoublonsOuverts(false)
                saveMut.mutate({ ...form, sip2_pin: pin || undefined } as never)
              }}
                className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700">
                Créer quand même le compte
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// ── Porte-monnaie (conditionnel sur toggle global) ──────────────────────────

const MOTIFS_PREDEFS = ['Encaissement', 'Inscription', 'Photocopie', 'Impression', 'Amende', 'Autre']

interface Mouvement {
  id: number; type: string; montant: number; motif: string; agent_login: string | null; created_at: string
}

function PorteMonnaieSection({ usagerId, solde, onUpdate }: { usagerId: number | null; solde: number; onUpdate: () => void }) {
  const uid = useId()
  const [actif, setActif] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [mouvements, setMouvements] = useState<Mouvement[]>([])
  const [showForm, setShowForm] = useState<'credit' | 'debit' | null>(null)
  const [montant, setMontant] = useState('')
  const [motif, setMotif] = useState(MOTIFS_PREDEFS[0])
  const [motifCustom, setMotifCustom] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    axios.get('/api/portefeuille/config').then(r => {
      setActif(r.data.actif)
      setLoaded(true)
    }).catch(() => setLoaded(true))
  }, [])

  useEffect(() => {
    if (!actif || !usagerId) return
    axios.get(`/api/usagers/${usagerId}/portefeuille`).then(r => {
      setMouvements(r.data.mouvements)
    }).catch(() => {})
  }, [actif, usagerId, solde])

  if (!loaded || !actif) return null

  const handleSubmit = async () => {
    const m = parseFloat(montant)
    if (!m || m <= 0 || !usagerId) return
    const finalMotif = motif === 'Autre' ? motifCustom : motif
    if (!finalMotif.trim()) return
    setSubmitting(true)
    try {
      await axios.post(`/api/usagers/${usagerId}/portefeuille/${showForm}`, { montant: m, motif: finalMotif })
      onUpdate()
      setShowForm(null)
      setMontant('')
      setMotif(MOTIFS_PREDEFS[0])
      setMotifCustom('')
    } catch {}
    setSubmitting(false)
  }

  return (
    <div className="border-t border-gray-100 pt-4">
      <span className="text-xs font-medium text-gray-600 block mb-1">
        <Wallet size={11} className="inline mr-1" />Porte-monnaie
      </span>
      <div className="flex items-center gap-4 mb-3">
        <span className={clsx('text-2xl font-bold', Number(solde) >= 0 ? 'text-green-600' : 'text-red-500')}>
          {euroFr(solde)} €
        </span>
        {usagerId && (
          <div className="flex gap-2">
            <button onClick={() => setShowForm(showForm === 'credit' ? null : 'credit')}
              className={clsx('flex items-center gap-1 text-xs border px-3 py-1.5 rounded-lg',
                showForm === 'credit' ? 'bg-green-100 text-green-800 border-green-300' : 'bg-green-50 text-green-700 border-green-200 hover:bg-green-100')}>
              <Plus size={11} /> Encaisser
            </button>
            <button onClick={() => setShowForm(showForm === 'debit' ? null : 'debit')}
              className={clsx('flex items-center gap-1 text-xs border px-3 py-1.5 rounded-lg',
                showForm === 'debit' ? 'bg-red-100 text-red-700 border-red-300' : 'bg-red-50 text-red-600 border-red-200 hover:bg-red-100')}>
              <Minus size={11} /> Débiter
            </button>
          </div>
        )}
      </div>

      {showForm && (
        <div className="mb-3 bg-gray-50 rounded-xl p-4 space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Montant (€)</label>
              <input id={`${uid}-1`} type="number" step="0.01" min="0.01" value={montant}
                onChange={e => setMontant(e.target.value)}
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-primary/30"
                placeholder="0.00" autoFocus />
            </div>
            <div>
              <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Motif</label>
              <select id={`${uid}-2`} value={motif} onChange={e => setMotif(e.target.value)}
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2">
                {MOTIFS_PREDEFS.map(m => <option key={m} value={m}>{m}</option>)}
              </select>
            </div>
          </div>
          {motif === 'Autre' && (
            <input value={motifCustom} onChange={e => setMotifCustom(e.target.value)}
              placeholder="Préciser le motif…"
              className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
          )}
          <div className="flex justify-end gap-2">
            <button onClick={() => setShowForm(null)} className="px-3 py-1.5 text-xs text-gray-500 hover:text-gray-700">Annuler</button>
            <button onClick={handleSubmit} disabled={submitting || !montant}
              className={clsx('px-4 py-1.5 text-sm font-medium rounded-lg text-white',
                showForm === 'credit' ? 'bg-green-600 hover:bg-green-700' : 'bg-red-500 hover:bg-red-600',
                'disabled:opacity-40')}>
              {submitting ? 'En cours…' : showForm === 'credit' ? 'Encaisser' : 'Débiter'}
            </button>
          </div>
        </div>
      )}

      {mouvements.length > 0 && (
        <div className="mt-2">
          <p className="text-xs text-gray-400 font-medium uppercase tracking-wide mb-2">Derniers mouvements</p>
          <div className="space-y-1 max-h-48 overflow-y-auto">
            {mouvements.map(mv => (
              <div key={mv.id} className="flex items-center gap-2 text-xs py-1.5 px-2 rounded-lg bg-gray-50">
                {mv.type === 'credit' ? (
                  <ArrowUpRight size={12} className="text-green-500 shrink-0" />
                ) : (
                  <ArrowDownRight size={12} className="text-red-400 shrink-0" />
                )}
                <span className={clsx('font-semibold tabular-nums', mv.type === 'credit' ? 'text-green-600' : 'text-red-500')}>
                  {mv.type === 'credit' ? '+' : '-'}{euroFr(mv.montant)} €
                </span>
                <span className="text-gray-600 truncate flex-1">{mv.motif}</span>
                <span className="text-gray-400 shrink-0">{dateFr(mv.created_at)}</span>
                {mv.agent_login && <span className="text-gray-300 shrink-0">{mv.agent_login}</span>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

// ── Onglet Historique (prêts + réservations) ────────────────────────────────

function HistoriqueTab({ usagerId }: { usagerId: number }) {
  const [tab, setTab] = useState<'prets' | 'reservations'>('prets')
  const { data: prets } = useQuery({
    queryKey: ['historique-prets', usagerId],
    queryFn: () => axios.get(`/api/usagers/${usagerId}/historique-prets`, { params: { limit: 200 } }).then(r => r.data),
  })
  const { data: resas } = useQuery({
    queryKey: ['historique-resas', usagerId],
    queryFn: () => axios.get(`/api/usagers/${usagerId}/historique-reservations`, { params: { limit: 200 } }).then(r => r.data),
  })

  const { sorted: pretsSorted, sort: pretsSort, toggle: pretsSortBy } = useSort<any>(prets?.items ?? [])
  const { sorted: resasSorted, sort: resasSort, toggle: resasSortBy } = useSort<any>(resas?.items ?? [])

  return (
    <div>
      <div className="flex gap-2 mb-4">
        <button onClick={() => setTab('prets')}
          className={clsx('px-3 py-1.5 text-xs font-medium rounded-lg', tab === 'prets' ? 'bg-primary text-white' : 'bg-gray-100 text-gray-500')}>
          <BookOpen size={11} className="inline mr-1" /> Prêts ({prets?.total ?? 0})
        </button>
        <button onClick={() => setTab('reservations')}
          className={clsx('px-3 py-1.5 text-xs font-medium rounded-lg', tab === 'reservations' ? 'bg-primary text-white' : 'bg-gray-100 text-gray-500')}>
          <Clock size={11} className="inline mr-1" /> Réservations ({resas?.total ?? 0})
        </button>
      </div>

      {tab === 'prets' && prets && (
        <table className="w-full text-sm">
          <thead className="text-xs text-gray-500 uppercase border-b border-gray-100">
            <tr>
              <SortHeader label="Titre" sortKey="titre" sort={pretsSort} onSort={pretsSortBy} className="text-left py-2 px-2" />
              <SortHeader label="Date prêt" sortKey="date_pret" sort={pretsSort} onSort={pretsSortBy} className="text-left py-2 px-2" />
              <SortHeader label="Retour prévu" sortKey="date_retour_prevue" sort={pretsSort} onSort={pretsSortBy} className="text-left py-2 px-2" />
              <SortHeader label="Retour effectif" sortKey="date_retour_effective" sort={pretsSort} onSort={pretsSortBy} className="text-left py-2 px-2" />
              <SortHeader label="Statut" sortKey="statut" sort={pretsSort} onSort={pretsSortBy} className="text-left py-2 px-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {pretsSorted.map((p: any) => (
              <tr key={p.id} className="hover:bg-gray-50">
                <td className="py-2 px-2 text-gray-700">{p.titre || <span className="italic text-gray-300">-</span>}</td>
                <td className="py-2 px-2 text-xs text-gray-500">{dateFr(p.date_pret)}</td>
                <td className="py-2 px-2 text-xs text-gray-500">{dateFr(p.date_retour_prevue)}</td>
                <td className="py-2 px-2 text-xs text-gray-500">{dateFr(p.date_retour_effective)}</td>
                <td className="py-2 px-2">
                  <span className={clsx('text-xs px-2 py-0.5 rounded-full',
                    p.statut === 'en_cours' ? 'bg-blue-50 text-blue-600' :
                    p.statut === 'rendu' ? 'bg-green-50 text-green-600' :
                    p.statut === 'retard' ? 'bg-red-50 text-red-600' : 'bg-gray-100 text-gray-500'
                  )}>{p.statut}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {tab === 'reservations' && resas && (
        <table className="w-full text-sm">
          <thead className="text-xs text-gray-500 uppercase border-b border-gray-100">
            <tr>
              <SortHeader label="Titre" sortKey="titre" sort={resasSort} onSort={resasSortBy} className="text-left py-2 px-2" />
              <SortHeader label="Date résa" sortKey="date_reservation" sort={resasSort} onSort={resasSortBy} className="text-left py-2 px-2" />
              <SortHeader label="Disponible" sortKey="date_disponible" sort={resasSort} onSort={resasSortBy} className="text-left py-2 px-2" />
              <SortHeader label="Statut" sortKey="statut" sort={resasSort} onSort={resasSortBy} className="text-left py-2 px-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {resasSorted.map((r: any) => (
              <tr key={r.id} className="hover:bg-gray-50">
                <td className="py-2 px-2 text-gray-700">{r.titre || <span className="italic text-gray-300">-</span>}</td>
                <td className="py-2 px-2 text-xs text-gray-500">{dateFr(r.date_reservation)}</td>
                <td className="py-2 px-2 text-xs text-gray-500">{dateFr(r.date_disponible)}</td>
                <td className="py-2 px-2">
                  <span className={clsx('text-xs px-2 py-0.5 rounded-full',
                    r.statut === 'en_attente' ? 'bg-amber-50 text-amber-600' :
                    r.statut === 'disponible' ? 'bg-green-50 text-green-600' :
                    r.statut === 'annulee' ? 'bg-gray-100 text-gray-400' : 'bg-blue-50 text-blue-600'
                  )}>{r.statut}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {((tab === 'prets' && prets?.items.length === 0) || (tab === 'reservations' && resas?.items.length === 0)) && (
        <div className="py-12 text-center text-gray-300 text-sm">
          <History size={28} className="mx-auto mb-2 opacity-30" />
          Aucun historique
        </div>
      )}
    </div>
  )
}

// ── Onglet Marqueurs ────────────────────────────────────────────────────────

const TYPES_MARQUEURS = [
  { value: 'carte_perdue',     label: 'Carte perdue' },
  { value: 'adresse_douteuse', label: 'Adresse douteuse' },
  { value: 'dette_impayee',    label: 'Dette impayée' },
  { value: 'custom',           label: 'Autre' },
]

function MarqueursTab({ usagerId }: { usagerId: number }) {
  const uid = useId()
  const qc = useQueryClient()
  const [showAdd, setShowAdd] = useState(false)
  const [newType, setNewType] = useState('carte_perdue')
  const [newMsg, setNewMsg] = useState('')
  const [newBloquant, setNewBloquant] = useState(false)

  const { data: marqueurs = [] } = useQuery({
    queryKey: ['marqueurs', usagerId],
    queryFn: () => axios.get(`/api/usagers/${usagerId}/marqueurs`).then(r => r.data),
  })

  const addMut = useMutation({
    mutationFn: () => axios.post(`/api/usagers/${usagerId}/marqueurs`, { type_marqueur: newType, message: newMsg, bloquant: newBloquant }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['marqueurs', usagerId] }); setShowAdd(false); setNewMsg('') },
  })
  const delMut = useMutation({
    mutationFn: (mid: number) => axios.delete(`/api/usagers/${usagerId}/marqueurs/${mid}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['marqueurs', usagerId] }),
  })

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-1.5">
          <AlertTriangle size={12} /> Marqueurs ({marqueurs.length})
        </h3>
        <button onClick={() => setShowAdd(!showAdd)} className="flex items-center gap-1 text-xs text-primary hover:text-primary/70">
          <Plus size={13} /> Ajouter
        </button>
      </div>

      {showAdd && (
        <div className="mb-4 bg-gray-50 rounded-xl p-4 space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Type</label>
              <select id={`${uid}-1`} value={newType} onChange={e => setNewType(e.target.value)}
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2">
                {TYPES_MARQUEURS.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Message</label>
              <input id={`${uid}-2`} value={newMsg} onChange={e => setNewMsg(e.target.value)} placeholder="Détails…"
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
            </div>
          </div>
          <div className="flex items-center justify-between">
            <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
              <input type="checkbox" checked={newBloquant} onChange={e => setNewBloquant(e.target.checked)} /> Bloquant (empêche le prêt)
            </label>
            <button onClick={() => addMut.mutate()} className="px-4 py-1.5 bg-primary text-white rounded-lg text-sm">Ajouter</button>
          </div>
        </div>
      )}

      <div className="space-y-2">
        {marqueurs.map((m: any) => (
          <div key={m.id} className={clsx('flex items-center gap-3 rounded-lg px-4 py-3', m.bloquant ? 'bg-red-50 border border-red-200' : 'bg-amber-50 border border-amber-200')}>
            <AlertTriangle size={14} className={m.bloquant ? 'text-red-500' : 'text-amber-500'} />
            <div className="flex-1">
              <span className="text-sm font-medium text-gray-800">
                {TYPES_MARQUEURS.find(t => t.value === m.type_marqueur)?.label ?? m.type_marqueur}
              </span>
              {m.message && <span className="text-sm text-gray-500 ml-2"> : {m.message}</span>}
              {!!m.bloquant && <span className="ml-2 text-xs bg-red-100 text-red-600 px-1.5 py-0.5 rounded">BLOQUANT</span>}
            </div>
            <span className="text-xs text-gray-400">{dateFr(m.created_at)}</span>
            <button onClick={() => delMut.mutate(m.id)} className="p-1 rounded hover:bg-red-100 text-gray-300 hover:text-red-400">
              <X size={13} />
            </button>
          </div>
        ))}
        {marqueurs.length === 0 && (
          <div className="py-8 text-center text-gray-300 text-sm">Aucun marqueur</div>
        )}
      </div>
    </div>
  )
}

// ── Onglet Messages de circulation ──────────────────────────────────────────

function MessagesCircTab({ usagerId }: { usagerId: number }) {
  const qc = useQueryClient()
  const [newMsg, setNewMsg] = useState('')

  const { data: messages = [] } = useQuery({
    queryKey: ['messages-circ', usagerId],
    queryFn: () => axios.get(`/api/usagers/${usagerId}/messages-circulation`).then(r => r.data),
  })

  const addMut = useMutation({
    mutationFn: () => axios.post(`/api/usagers/${usagerId}/messages-circulation`, { message: newMsg }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['messages-circ', usagerId] }); setNewMsg('') },
  })
  const delMut = useMutation({
    mutationFn: (mid: number) => axios.delete(`/api/usagers/${usagerId}/messages-circulation/${mid}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['messages-circ', usagerId] }),
  })

  return (
    <div>
      <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-1.5 mb-4">
        <MessageSquare size={12} /> Messages de circulation ({messages.length})
      </h3>
      <p className="text-xs text-gray-400 mb-3">Ces messages s'affichent en alerte rouge lors du prêt à cet usager.</p>

      <div className="flex gap-2 mb-4">
        <input value={newMsg} onChange={e => setNewMsg(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && newMsg.trim()) addMut.mutate() }}
          placeholder="Nouveau message…"
          className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary" />
        <button onClick={() => { if (newMsg.trim()) addMut.mutate() }}
          className="px-4 py-2 bg-primary text-white rounded-lg text-sm">Ajouter</button>
      </div>

      <div className="space-y-2">
        {messages.map((m: any) => (
          <div key={m.id} className="flex items-start gap-3 bg-red-50 border border-red-200 rounded-lg px-4 py-3">
            <MessageSquare size={14} className="text-red-400 mt-0.5 shrink-0" />
            <div className="flex-1">
              <p className="text-sm text-gray-800">{m.message}</p>
              <p className="text-xs text-gray-400 mt-1">Par {m.created_by || ''} le {dateFr(m.created_at)}</p>
            </div>
            <button onClick={() => delMut.mutate(m.id)} className="p-1 rounded hover:bg-red-100 text-gray-300 hover:text-red-400">
              <X size={13} />
            </button>
          </div>
        ))}
        {messages.length === 0 && (
          <div className="py-8 text-center text-gray-300 text-sm">Aucun message</div>
        )}
      </div>
    </div>
  )
}
