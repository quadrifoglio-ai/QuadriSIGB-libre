import { useState, useId, useMemo } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { ShieldCheck, Plus, Pencil, Trash2, X, Check, RefreshCw, UserPlus,
  AlertTriangle, Clock } from 'lucide-react'
import { clsx } from 'clsx'
import SortHeader from '../components/SortHeader'
import { useSort, type Accesseurs } from '../hooks/useSort'
import ChoixSites from '../components/ChoixSites'
import { demander } from '../lib/dialogue'

interface Profil {
  id: number; code: string; nom: string; description: string; role: string
  permissions: Record<string, boolean>; sites_access: number[]
  actif: boolean; nb_titulaires: number; titulaires?: string[]
}
interface Ecart {
  conforme: boolean; nb_ecarts: number
  role: { attendu: string; constate: string } | null
  sites: { attendu: number[]; constate: number[] } | null
  modules: { module: string; attendu: boolean; constate: boolean }[]
}
interface CompteSuivi {
  id: number; login: string; nom: string; prenom: string; email: string; role: string
  statut: string; profil_id: number | null; profil_nom: string | null
  ecart: Ecart | null; derniere_action: string | null
  derniere_action_nature: string | null; jours_sans_action: number | null; dormant: boolean
}
interface Suivi {
  roles: { role: string; total: number; actifs: number }[]
  profils: Profil[]
  comptes: CompteSuivi[]
  synthese: {
    total: number; actifs: number; sans_profil: number; en_ecart: number
    jamais_vus: number; dormants: number; seuil_dormance_jours: number
  }
}

const LIBELLE_ROLE: Record<string, string> = {
  admin_general: 'Administration générale',
  user: 'Agent',
  demo: 'Démonstration',
}
const LIBELLE_MODULE: Record<string, string> = {
  catalogage: 'Catalogage', circulation: 'Circulation', usagers: 'Lecteurs',
  periodiques: 'Périodiques', rfid: 'RFID', parametres: 'Paramètres',
  planning: 'Planning', action_culturelle: 'Action culturelle',
  materiel: 'Matériel', site_public: 'Site public',
  portail_redaction: 'Rédaction des articles', portail_validation: 'Validation des articles',
}
const LIBELLE_STATUT: Record<string, string> = {
  actif: 'Ouvert', inactif: 'Désactivé',
  acces_expire: 'Accès expiré', verrouille: 'Verrouillé',
}
const COULEUR_STATUT: Record<string, string> = {
  actif: 'bg-green-50 text-green-700',
  inactif: 'bg-gray-100 text-gray-500',
  acces_expire: 'bg-orange-50 text-orange-700',
  verrouille: 'bg-red-50 text-red-700',
}

const INPUT = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30'

const profilVide = (modules: string[]) => ({
  code: '', nom: '', description: '', role: 'user',
  permissions: Object.fromEntries(modules.map(m => [m, false])) as Record<string, boolean>,
  sites_access: [] as number[], actif: true,
})

export default function AdminHabilitations() {
  const uid = useId()
  const qc = useQueryClient()
  const [onglet, setOnglet] = useState<'profils' | 'suivi'>('profils')

  const { data: vocabulaire } = useQuery<{ modules: string[]; roles: string[] }>({
    queryKey: ['habilitations-vocabulaire'],
    queryFn: () => axios.get('/api/admin/habilitations/vocabulaire').then(r => r.data),
  })
  const modules = vocabulaire?.modules ?? []
  const roles = vocabulaire?.roles ?? ['admin_general', 'user', 'demo']

  const { data: profils = [] } = useQuery<Profil[]>({
    queryKey: ['habilitations-profils'],
    queryFn: () => axios.get('/api/admin/habilitations/profils').then(r => r.data),
  })
  const { data: suivi } = useQuery<Suivi>({
    queryKey: ['habilitations-suivi'],
    queryFn: () => axios.get('/api/admin/habilitations/suivi').then(r => r.data),
  })

  const rafraichir = () => {
    qc.invalidateQueries({ queryKey: ['habilitations-profils'] })
    qc.invalidateQueries({ queryKey: ['habilitations-suivi'] })
    qc.invalidateQueries({ queryKey: ['admin-users'] })
  }

  const [modal, setModal] = useState<null | 'create' | Profil>(null)
  const [form, setForm] = useState(profilVide([]))
  const [attribution, setAttribution] = useState<Profil | null>(null)

  const creer = useMutation({
    mutationFn: (b: any) => axios.post('/api/admin/habilitations/profils', b),
    onSuccess: () => { rafraichir(); setModal(null) },
  })
  const modifier = useMutation({
    mutationFn: ({ id, ...b }: any) => axios.put(`/api/admin/habilitations/profils/${id}`, b),
    onSuccess: () => { rafraichir(); setModal(null) },
  })
  const supprimer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/habilitations/profils/${id}`),
    onSuccess: rafraichir,
  })
  const reappliquer = useMutation({
    mutationFn: (id: number) => axios.post(`/api/admin/habilitations/profils/${id}/reappliquer`),
    onSuccess: rafraichir,
  })

  const ouvrirCreation = () => { setForm(profilVide(modules)); setModal('create') }
  const ouvrirEdition = (p: Profil) => {
    setForm({
      code: p.code, nom: p.nom, description: p.description, role: p.role,
      permissions: Object.fromEntries(modules.map(m => [m, !!p.permissions[m]])),
      sites_access: p.sites_access ?? [], actif: p.actif,
    })
    setModal(p)
  }
  const enregistrer = () => {
    if (modal === 'create') creer.mutate(form)
    else if (modal && typeof modal === 'object') modifier.mutate({ id: modal.id, ...form })
  }
  const erreur = (creer.error || modifier.error) as any

  return (
    <div className="p-8 max-w-5xl">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Habilitations</h1>
          <p className="text-sm text-gray-400 mt-0.5">
            Profils nommés attribués aux comptes, et état des droits du service
          </p>
        </div>
        {onglet === 'profils' && (
          <button onClick={ouvrirCreation}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90">
            <Plus size={15} /> Nouveau profil
          </button>
        )}
      </div>

      <div className="flex gap-1 border-b border-gray-200 mb-6" role="tablist">
        {([['profils', 'Profils'], ['suivi', 'Suivi des habilitations']] as const).map(([cle, label]) => (
          <button key={cle} role="tab" aria-selected={onglet === cle} onClick={() => setOnglet(cle)}
            className={clsx('px-4 py-2 text-sm border-b-2 -mb-px',
              onglet === cle ? 'border-primary text-primary font-medium'
                : 'border-transparent text-gray-500 hover:text-gray-700')}>
            {label}
          </button>
        ))}
      </div>

      {onglet === 'profils' && (
        <div className="space-y-3">
          <p className="text-sm text-gray-500">
            Un profil regroupe un rôle et un jeu de modules sous un nom. Le modifier
            descend sur tous ses titulaires en une opération.
          </p>
          {profils.map(p => (
            <div key={p.id} className={clsx('bg-white rounded-xl border border-gray-200 p-4', !p.actif && 'opacity-60')}>
              <div className="flex items-start gap-4">
                <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center shrink-0">
                  <ShieldCheck size={18} className="text-primary" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-semibold text-gray-900">{p.nom}</p>
                    <span className="text-xs text-gray-400 font-mono bg-gray-100 px-2 py-0.5 rounded">{p.code}</span>
                    <span className="text-xs text-gray-500">{LIBELLE_ROLE[p.role] ?? p.role}</span>
                    {!p.actif && <span className="text-xs text-gray-500 bg-gray-100 px-2 py-0.5 rounded">Désactivé</span>}
                  </div>
                  {p.description && <p className="text-sm text-gray-500 mt-0.5">{p.description}</p>}
                  <div className="flex flex-wrap gap-1 mt-2">
                    {modules.filter(m => p.permissions[m]).map(m => (
                      <span key={m} className="text-xs bg-primary/5 text-primary px-2 py-0.5 rounded">{LIBELLE_MODULE[m] ?? m}</span>
                    ))}
                    {modules.every(m => !p.permissions[m]) && (
                      <span className="text-xs text-gray-400">Aucun module accordé</span>
                    )}
                  </div>
                  <p className="text-xs text-gray-400 mt-2">
                    {p.nb_titulaires === 0 ? 'Aucun titulaire'
                      : p.nb_titulaires === 1 ? '1 titulaire' : `${p.nb_titulaires} titulaires`}
                  </p>
                </div>
                <div className="flex gap-1 shrink-0">
                  <button onClick={() => setAttribution(p)}
                    className="flex items-center gap-1 px-2 py-1.5 text-xs text-gray-500 hover:text-primary hover:bg-primary/5 rounded">
                    <UserPlus size={13} /> Titulaires
                  </button>
                  <button onClick={() => reappliquer.mutate(p.id)} title="Remettre tous les titulaires sur les droits du profil"
                    className="p-1.5 text-gray-400 hover:text-primary hover:bg-primary/5 rounded" aria-label={`Réappliquer ${p.nom}`}>
                    <RefreshCw size={13} />
                  </button>
                  <button onClick={() => ouvrirEdition(p)} aria-label={`Modifier ${p.nom}`}
                    className="p-1.5 text-gray-400 hover:text-primary hover:bg-primary/5 rounded"><Pencil size={13} /></button>
                  <button onClick={async () => { if (await demander(`Supprimer le profil « ${p.nom} » ? Les titulaires conservent leurs droits.`)) supprimer.mutate(p.id) }}
                    aria-label={`Supprimer ${p.nom}`}
                    className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded"><Trash2 size={13} /></button>
                </div>
              </div>
            </div>
          ))}
          {profils.length === 0 && (
            <p className="text-sm text-gray-400 bg-white rounded-xl border border-gray-200 p-6 text-center">
              Aucun profil nommé. Les comptes portent pour l'instant des droits individuels.
            </p>
          )}
        </div>
      )}

      {onglet === 'suivi' && suivi && <PageSuivi suivi={suivi} />}

      {modal !== null && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 sticky top-0 bg-white">
              <h2 className="font-semibold text-gray-900">{modal === 'create' ? 'Nouveau profil' : 'Modifier le profil'}</h2>
              <button onClick={() => setModal(null)} aria-label="Fermer" className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
            </div>
            <div className="p-6 space-y-4">
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label htmlFor={`${uid}-code`} className="text-xs font-medium text-gray-600 block mb-1">Code *</label>
                  <input id={`${uid}-code`} value={form.code} onChange={e => setForm({ ...form, code: e.target.value })}
                    placeholder="MONITEUR" className={clsx(INPUT, 'font-mono uppercase')} />
                </div>
                <div className="col-span-2">
                  <label htmlFor={`${uid}-nom`} className="text-xs font-medium text-gray-600 block mb-1">Nom *</label>
                  <input id={`${uid}-nom`} value={form.nom} onChange={e => setForm({ ...form, nom: e.target.value })}
                    placeholder="Moniteur étudiant" className={INPUT} />
                </div>
              </div>
              <div>
                <label htmlFor={`${uid}-desc`} className="text-xs font-medium text-gray-600 block mb-1">Description</label>
                <input id={`${uid}-desc`} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })}
                  placeholder="Accueil et prêt en banque" className={INPUT} />
              </div>
              <ChoixSites valeur={form.sites_access} onChange={v => setForm({ ...form, sites_access: v })}
                aide="Sans case cochée, le profil n'introduit aucune limite. Modifier cette liste descend sur les titulaires du profil." />
              <div>
                <label htmlFor={`${uid}-role`} className="text-xs font-medium text-gray-600 block mb-1">Rôle</label>
                <select id={`${uid}-role`} value={form.role} onChange={e => setForm({ ...form, role: e.target.value })} className={INPUT}>
                  {roles.map(r => <option key={r} value={r}>{LIBELLE_ROLE[r] ?? r}</option>)}
                </select>
              </div>
              <fieldset>
                <legend className="text-xs font-medium text-gray-600 mb-2">Modules accordés</legend>
                <div className="grid grid-cols-2 gap-2">
                  {modules.map(m => {
                    const id = `${uid}-mod-${m}`
                    return (
                      <div key={m} className="flex items-center gap-2">
                        <input id={id} type="checkbox" checked={!!form.permissions[m]}
                          onChange={e => setForm({ ...form, permissions: { ...form.permissions, [m]: e.target.checked } })} />
                        <label htmlFor={id} className="text-sm text-gray-600 cursor-pointer">{LIBELLE_MODULE[m] ?? m}</label>
                      </div>
                    )
                  })}
                </div>
              </fieldset>
              <div className="flex items-center gap-2">
                <input id={`${uid}-actif`} type="checkbox" checked={form.actif}
                  onChange={e => setForm({ ...form, actif: e.target.checked })} />
                <label htmlFor={`${uid}-actif`} className="text-sm text-gray-600 cursor-pointer">Profil attribuable</label>
              </div>
              {erreur?.response?.data?.detail && (
                <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">
                  {String(erreur.response.data.detail)}
                </p>
              )}
              {modal !== 'create' && (modal as Profil).nb_titulaires > 0 && (
                <p className="text-xs text-gray-500 bg-gray-50 rounded-lg p-3">
                  L'enregistrement réapplique ces droits aux {(modal as Profil).nb_titulaires} titulaires du profil.
                </p>
              )}
            </div>
            <div className="flex justify-end gap-3 px-6 py-4 border-t border-gray-100 sticky bottom-0 bg-white">
              <button onClick={() => setModal(null)} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
              <button onClick={enregistrer} disabled={form.code.trim().length < 2 || form.nom.trim().length < 2 || creer.isPending || modifier.isPending}
                className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-60">
                <Check size={14} /> Enregistrer
              </button>
            </div>
          </div>
        </div>
      )}

      {attribution && (
        <Titulaires profil={attribution}
          fermer={() => { setAttribution(null); rafraichir() }} />
      )}
    </div>
  )
}

function LibelleEcart({ ecart }: { ecart: Ecart }) {
  if (ecart.conforme) return <span className="text-xs text-green-700 bg-green-50 px-2 py-0.5 rounded">Conforme au profil</span>
  const details: string[] = []
  if (ecart.role) details.push(`rôle ${LIBELLE_ROLE[ecart.role.constate] ?? ecart.role.constate} au lieu de ${LIBELLE_ROLE[ecart.role.attendu] ?? ecart.role.attendu}`)
  ecart.modules.forEach(m => details.push(
    `${LIBELLE_MODULE[m.module] ?? m.module} ${m.constate ? 'ouvert en plus' : 'retiré'}`))
  if (ecart.sites) details.push('périmètre de sites différent')
  return (
    <span className="text-xs text-orange-700 bg-orange-50 px-2 py-0.5 rounded" title={details.join(' ; ')}>
      {ecart.nb_ecarts === 1 ? '1 écart' : `${ecart.nb_ecarts} écarts`} : {details.join(' ; ')}
    </span>
  )
}

function Titulaires({ profil, fermer }: { profil: Profil; fermer: () => void }) {
  const uid = useId()
  const qc = useQueryClient()
  const [choix, setChoix] = useState<number[]>([])
  const { data } = useQuery<{ profil: Profil; titulaires: any[] }>({
    queryKey: ['habilitations-titulaires', profil.id],
    queryFn: () => axios.get(`/api/admin/habilitations/profils/${profil.id}/titulaires`).then(r => r.data),
  })
  const { data: comptes = [] } = useQuery<any[]>({
    queryKey: ['admin-users'],
    queryFn: () => axios.get('/api/admin/users').then(r => r.data),
  })
  const invalider = () => {
    qc.invalidateQueries({ queryKey: ['habilitations-titulaires', profil.id] })
    qc.invalidateQueries({ queryKey: ['habilitations-profils'] })
    qc.invalidateQueries({ queryKey: ['habilitations-suivi'] })
  }
  const attribuer = useMutation({
    mutationFn: (ids: number[]) => axios.post(`/api/admin/habilitations/profils/${profil.id}/titulaires`,
      { utilisateur_ids: ids, appliquer: true }),
    onSuccess: () => { setChoix([]); invalider() },
  })
  const detacher = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/habilitations/profils/${profil.id}/titulaires/${id}`),
    onSuccess: invalider,
  })
  const dejaTitulaires = new Set((data?.titulaires ?? []).map(t => t.id))
  const disponibles = comptes.filter(c => !dejaTitulaires.has(c.id))

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 sticky top-0 bg-white">
          <h2 className="font-semibold text-gray-900">Titulaires de « {profil.nom} »</h2>
          <button onClick={fermer} aria-label="Fermer" className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
        </div>
        <div className="p-6 space-y-4">
          <ul className="divide-y divide-gray-100">
            {(data?.titulaires ?? []).map(t => (
              <li key={t.id} className="py-2.5 flex items-start gap-3">
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-900">{t.prenom} {t.nom}
                    <span className="ml-2 text-xs text-gray-400 font-mono">{t.login}</span>
                  </p>
                  <div className="flex gap-2 mt-1 flex-wrap">
                    <span className={clsx('text-xs px-2 py-0.5 rounded', COULEUR_STATUT[t.statut])}>
                      {LIBELLE_STATUT[t.statut] ?? t.statut}
                    </span>
                    <LibelleEcart ecart={t.ecart} />
                  </div>
                </div>
                <button onClick={() => detacher.mutate(t.id)}
                  className="px-2 py-1 text-xs text-gray-500 hover:text-red-500 rounded">Détacher</button>
              </li>
            ))}
            {(data?.titulaires ?? []).length === 0 && (
              <li className="py-3 text-sm text-gray-400">Aucun titulaire.</li>
            )}
          </ul>
          <div className="border-t border-gray-100 pt-4">
            <label htmlFor={`${uid}-ajout`} className="text-xs font-medium text-gray-600 block mb-1">
              Attribuer le profil à des comptes
            </label>
            <select id={`${uid}-ajout`} multiple size={Math.min(6, Math.max(3, disponibles.length))}
              value={choix.map(String)}
              onChange={e => setChoix(Array.from(e.target.selectedOptions).map(o => Number(o.value)))}
              className={clsx(INPUT, 'h-auto')}>
              {disponibles.map(c => (
                <option key={c.id} value={c.id}>{c.prenom} {c.nom} ({c.login})</option>
              ))}
            </select>
            <p className="text-xs text-gray-400 mt-1">
              Le rôle et les modules du profil remplacent les droits actuels des comptes retenus.
            </p>
            <button onClick={() => attribuer.mutate(choix)} disabled={choix.length === 0 || attribuer.isPending}
              className="mt-3 flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-60">
              <UserPlus size={14} /> Attribuer
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

/** La colonne Compte affiche le nom complet, ou l'identifiant quand il n'est pas renseigné. */
const ACCESSEURS_COMPTES: Accesseurs<CompteSuivi> = {
  compte: c => [c.prenom, c.nom].filter(Boolean).join(' ').trim() || c.login,
}

function PageSuivi({ suivi }: { suivi: Suivi }) {
  const uid = useId()
  const [filtre, setFiltre] = useState('tous')
  const comptes = useMemo(() => {
    if (filtre === 'ecart') return suivi.comptes.filter(c => c.ecart && !c.ecart.conforme)
    if (filtre === 'sans_profil') return suivi.comptes.filter(c => !c.profil_id)
    if (filtre === 'dormants') return suivi.comptes.filter(c => c.dormant)
    if (filtre === 'fermes') return suivi.comptes.filter(c => c.statut !== 'actif')
    return suivi.comptes
  }, [suivi.comptes, filtre])
  const { sorted: comptesSorted, sort: comptesSort, toggle: comptesSortBy } =
    useSort<CompteSuivi>(comptes, '', 'asc', ACCESSEURS_COMPTES)

  const cartes = [
    { cle: 'tous', valeur: suivi.synthese.total, label: 'comptes' },
    { cle: 'fermes', valeur: suivi.synthese.total - suivi.synthese.actifs, label: 'accès fermés' },
    { cle: 'sans_profil', valeur: suivi.synthese.sans_profil, label: 'sans profil' },
    { cle: 'ecart', valeur: suivi.synthese.en_ecart, label: 'en écart au profil' },
    { cle: 'dormants', valeur: suivi.synthese.dormants, label: `sans action depuis ${suivi.synthese.seuil_dormance_jours} jours` },
  ]

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        {cartes.map(c => (
          <button key={c.cle} onClick={() => setFiltre(c.cle)} aria-pressed={filtre === c.cle}
            className={clsx('bg-white rounded-xl border p-4 text-left',
              filtre === c.cle ? 'border-primary ring-2 ring-primary/20' : 'border-gray-200 hover:border-gray-300')}>
            <p className="text-2xl font-bold text-gray-900">{c.valeur}</p>
            <p className="text-xs text-gray-500 mt-0.5">{c.label}</p>
          </button>
        ))}
      </div>

      <div className="bg-white rounded-xl border border-gray-200 p-4">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Comptes par rôle</h2>
        <ul className="space-y-1">
          {suivi.roles.map(r => (
            <li key={r.role} className="flex items-center justify-between text-sm">
              <span className="text-gray-600">{LIBELLE_ROLE[r.role] ?? r.role}</span>
              <span className="text-gray-900">
                {r.total} <span className="text-gray-400">dont {r.actifs} ouverts</span>
              </span>
            </li>
          ))}
        </ul>
      </div>

      <div className="bg-white rounded-xl border border-gray-200 p-4">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Titulaires par profil</h2>
        <ul className="space-y-2">
          {suivi.profils.map(p => (
            <li key={p.id} className="text-sm">
              <span className="text-gray-900 font-medium">{p.nom}</span>
              <span className="text-gray-400 ml-2">{p.titulaires?.length ?? 0}</span>
              {(p.titulaires?.length ?? 0) > 0 && (
                <p className="text-xs text-gray-500 font-mono mt-0.5">{p.titulaires!.join(', ')}</p>
              )}
            </li>
          ))}
          {suivi.profils.length === 0 && <li className="text-sm text-gray-400">Aucun profil défini.</li>}
        </ul>
      </div>

      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-100 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-gray-700" id={`${uid}-titre-comptes`}>
            État des comptes ({comptes.length})
          </h2>
          {filtre !== 'tous' && (
            <button onClick={() => setFiltre('tous')} className="text-xs text-gray-500 hover:text-primary">Voir tous les comptes</button>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-labelledby={`${uid}-titre-comptes`}>
            <thead className="bg-gray-50 border-b border-gray-100">
              <tr className="text-left text-xs text-gray-500">
                <SortHeader label="Compte" sortKey="compte" sort={comptesSort} onSort={comptesSortBy} className="px-4 py-2 font-medium" />
                <SortHeader label="Rôle" sortKey="role" sort={comptesSort} onSort={comptesSortBy} className="px-4 py-2 font-medium" />
                <SortHeader label="Profil" sortKey="profil_nom" sort={comptesSort} onSort={comptesSortBy} className="px-4 py-2 font-medium" />
                <SortHeader label="État" sortKey="statut" sort={comptesSort} onSort={comptesSortBy} className="px-4 py-2 font-medium" />
                <SortHeader label="Dernière action" sortKey="derniere_action" sort={comptesSort} onSort={comptesSortBy} className="px-4 py-2 font-medium" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {comptesSorted.map(c => (
                <tr key={c.id} className="hover:bg-gray-50 align-top">
                  <td className="px-4 py-2">
                    <p className="text-gray-900">{c.prenom} {c.nom}</p>
                    <p className="text-xs text-gray-400 font-mono">{c.login}</p>
                  </td>
                  <td className="px-4 py-2 text-gray-600">{LIBELLE_ROLE[c.role] ?? c.role}</td>
                  <td className="px-4 py-2">
                    {c.profil_nom
                      ? <>
                          <p className="text-gray-600">{c.profil_nom}</p>
                          {c.ecart && <div className="mt-1"><LibelleEcart ecart={c.ecart} /></div>}
                        </>
                      : <span className="text-xs text-gray-400">Droits individuels</span>}
                  </td>
                  <td className="px-4 py-2">
                    <span className={clsx('text-xs px-2 py-0.5 rounded', COULEUR_STATUT[c.statut])}>
                      {LIBELLE_STATUT[c.statut] ?? c.statut}
                    </span>
                  </td>
                  <td className="px-4 py-2">
                    {c.derniere_action
                      ? <>
                          <p className="text-gray-600">{c.derniere_action}</p>
                          <p className="text-xs text-gray-400 flex items-center gap-1">
                            {c.dormant && <AlertTriangle size={11} className="text-orange-500" />}
                            <Clock size={11} /> il y a {c.jours_sans_action} jours
                            {c.derniere_action_nature ? ` · ${c.derniere_action_nature}` : ''}
                          </p>
                        </>
                      : <span className="text-xs text-gray-400">Aucune trace</span>}
                  </td>
                </tr>
              ))}
              {comptes.length === 0 && (
                <tr><td colSpan={5} className="px-4 py-6 text-center text-sm text-gray-400">Aucun compte dans cette sélection.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
