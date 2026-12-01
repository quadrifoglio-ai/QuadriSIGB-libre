import { useState, useCallback, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { UserPlus, Pencil, Trash2, X, Check, ShieldCheck, User, KeyRound, Eye } from 'lucide-react'
import { clsx } from 'clsx'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import ChoixSites from '../components/ChoixSites'
import { useConfirmation } from '../components/BoiteConfirmation'

const MODULE_GROUPS = [
  {
    label: 'Modules métier',
    modules: [
      { key: 'catalogage',   label: 'Catalogage (avancé)',   desc: 'Import, paniers, grilles de saisie' },
      { key: 'circulation',  label: 'Circulation (avancé)',  desc: 'Règles de circulation, réservations' },
      { key: 'usagers',      label: 'Usagers (avancé)',      desc: 'Abonnements, amendes, gestion admin' },
      { key: 'periodiques',  label: 'Périodiques',           desc: 'Gestion des abonnements périodiques' },
    ],
  },
  {
    label: 'Modules complémentaires',
    modules: [
      { key: 'planning',          label: 'Planning RH',        desc: 'Administration du planning Bibsolver' },
      { key: 'action_culturelle', label: 'Action culturelle',  desc: 'Administration du module GAC' },
      { key: 'materiel',          label: 'Matériel',           desc: 'Administration des catégories matériel' },
      { key: 'acquisitions',      label: 'Acquisitions',       desc: 'Décision sur les suggestions, quand cette validation est réservée' },
    ],
  },
  {
    label: 'Configuration',
    modules: [
      { key: 'rfid',         label: 'RFID',          desc: 'Configuration des platines' },
      { key: 'parametres',   label: 'Paramètres',    desc: 'Accès aux paramètres généraux' },
      { key: 'site_public',  label: 'Site public',   desc: 'Horaires, pages, configuration du portail' },
      { key: 'portail_redaction', label: 'Rédaction des articles', desc: 'Écrire et soumettre des articles, sans les publier' },
      { key: 'portail_validation', label: 'Validation des articles', desc: 'Valider, refuser et publier les articles des rédacteurs' },
    ],
  },
]

const MODULES = MODULE_GROUPS.flatMap(g => g.modules)

interface UserData {
  id: number
  login: string
  email: string
  nom: string
  prenom: string
  role: 'admin_general' | 'user' | 'demo'
  permissions: Record<string, boolean>
  actif: boolean
  totp_actif?: boolean
  site_defaut_id: number | null
  sites_access: number[]
  date_expiration_acces: string | null
}

const empty = (): Partial<UserData> & { password?: string } => ({
  login: '', email: '', nom: '', prenom: '', password: '',
  role: 'user', permissions: Object.fromEntries(MODULES.map(m => [m.key, false])),
  site_defaut_id: null, date_expiration_acces: null, sites_access: [],
})

// Le serveur renvoie la cause dans `detail` ; sans cela l'agent ne lit que
// « Request failed with status code 400 », qui ne lui apprend rien.
function messageErreur(err: unknown): string {
  const reponse = (err as { response?: { data?: { detail?: unknown } } }).response
  const detail = reponse?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((d: any) => d?.msg ?? String(d)).join(' ; ')
  }
  return (err as Error).message ?? 'Erreur'
}

export default function AdminUtilisateurs() {
  const uid = useId()
  const qc = useQueryClient()
  const [demander, boite] = useConfirmation()
  const [modal, setModal] = useState<null | 'create' | UserData>(null)
  const [form, setForm] = useState<ReturnType<typeof empty>>(empty())
  const modalRef = useCallback((el: HTMLDivElement | null) => el?.focus(), [])

  const { data: sites = [] } = useQuery<{ id: number; nom: string }[]>({
    queryKey: ['sites'],
    queryFn: () => axios.get('/api/sites').then(r => r.data),
  })

  const { data: users = [] } = useQuery<UserData[]>({
    queryKey: ['admin-users'],
    queryFn: () => axios.get('/api/admin/users').then(r => r.data),
  })

  const createMut = useMutation({
    mutationFn: (body: ReturnType<typeof empty>) => axios.post('/api/admin/users', body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-users'] }); setModal(null) },
  })

  const updateMut = useMutation({
    mutationFn: ({ id, ...body }: ReturnType<typeof empty> & { id: number }) =>
      axios.put(`/api/admin/users/${id}`, body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-users'] }); setModal(null) },
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/users/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-users'] }),
  })

  const toggleActif = (u: UserData) =>
    updateMut.mutate({ id: u.id, actif: !u.actif })

  const [showPwdField, setShowPwdField] = useState(false)

  const openCreate = () => { setForm(empty()); setShowPwdField(true); setModal('create') }
  const openEdit = (u: UserData) => {
    setForm({ ...u, password: '' })
    setShowPwdField(false)
    setModal(u)
  }

  const save = () => {
    if (modal === 'create') {
      createMut.mutate(form)
    } else if (modal && typeof modal === 'object') {
      updateMut.mutate({ ...form, id: modal.id })
    }
  }

  const err = createMut.error || updateMut.error

  const { sorted, sort, toggle } = useSort<any>(users, 'utilisateur', 'asc', { utilisateur: u => `${u.prenom ?? ''} ${u.nom ?? ''} ${u.login ?? ''}`.trim() })


  return (
    <div className="p-8 max-w-4xl">
      {boite}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Utilisateurs</h1>
          <p className="text-sm text-gray-400 mt-0.5">Gestion des accès au SIGB</p>
        </div>
        <button onClick={openCreate}
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700">
          <UserPlus size={15} /> Nouvel utilisateur
        </button>
      </div>

      <div className="bg-white rounded-xl shadow-card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100">
            <tr>
              <SortHeader label="Utilisateur" sortKey="utilisateur" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
              <SortHeader label="Rôle" sortKey="role" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
              <SortHeader label="Modules" sortKey="modules" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs font-semibold text-gray-500" />
              <SortHeader label="Actif" sortKey="actif" sort={sort} onSort={toggle} className="text-center px-4 py-3 text-xs font-semibold text-gray-500" />
              <th className="px-4 py-3"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {sorted.map(u => (
              <tr key={u.id} className="hover:bg-gray-50">
                <td className="px-4 py-3">
                  <p className="font-medium text-gray-900">{u.prenom} {u.nom}</p>
                  <p className="text-xs text-gray-400">{u.login} · {u.email}</p>
                </td>
                <td className="px-4 py-3">
                  {u.role === 'admin_general' ? (
                    <span className="inline-flex items-center gap-1 text-xs bg-amber-50 text-amber-700 border border-amber-200 px-2 py-0.5 rounded-full font-medium">
                      <ShieldCheck size={11} /> Admin general
                    </span>
                  ) : u.role === 'demo' ? (
                    <span className="inline-flex items-center gap-1 text-xs bg-purple-50 text-purple-600 border border-purple-200 px-2 py-0.5 rounded-full font-medium">
                      <Eye size={11} /> Demo
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-xs bg-gray-50 text-gray-500 border border-gray-200 px-2 py-0.5 rounded-full">
                      <User size={11} /> Utilisateur
                    </span>
                  )}
                </td>
                <td className="px-4 py-3">
                  {u.role === 'admin_general' ? (
                    <span className="text-xs text-gray-400">Tous les modules</span>
                  ) : (
                    <div className="flex flex-wrap gap-1">
                      {MODULES.filter(m => u.permissions[m.key]).map(m => (
                        <span key={m.key} className="text-xs bg-blue-50 text-blue-600 px-1.5 py-0.5 rounded">{m.label}</span>
                      ))}
                      {!MODULES.some(m => u.permissions[m.key]) && (
                        <span className="text-xs text-gray-300">Aucun</span>
                      )}
                    </div>
                  )}
                </td>
                <td className="px-4 py-3 text-center">
                  <button onClick={() => toggleActif(u)}
                    role="switch" aria-checked={u.actif}
                    aria-label={`Compte de ${u.login} actif`}
                    className={clsx('w-8 h-5 rounded-full transition-colors relative',
                      u.actif ? 'bg-green-400' : 'bg-gray-200')}>
                    <span className={clsx('absolute top-0.5 w-4 h-4 bg-white rounded-full shadow transition-transform',
                      u.actif ? 'left-3.5' : 'left-0.5')} />
                  </button>
                </td>
                <td className="px-4 py-3">
                  <div className="flex items-center justify-end gap-1">
                    {u.totp_actif && (
                      <button onClick={async () => {
                        if (await demander(`Retirer l'application d'authentification de ${u.login} ? Utilisez ce geste pour un appareil perdu avec ses codes de secours.`, 'Retirer')) {
                          await axios.post(`/api/admin/users/${u.id}/second-facteur/retirer`)
                          qc.invalidateQueries({ queryKey: ['admin-users'] })
                        }
                      }} aria-label={`Retirer le second facteur de ${u.login}`} title="Retirer l'application d'authentification"
                        className="p-1.5 text-green-600 hover:text-red-500 hover:bg-red-50 rounded">
                        <ShieldCheck size={14} />
                      </button>
                    )}
                    <button onClick={() => openEdit(u)} aria-label={`Modifier le compte de ${u.login}`}
                      className="p-1.5 text-gray-400 hover:text-primary hover:bg-primary/5 rounded">
                      <Pencil size={14} />
                    </button>
                    <button onClick={() => deleteMut.mutate(u.id)} aria-label={`Supprimer le compte de ${u.login}`}
                      className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded">
                      <Trash2 size={14} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Modal */}
      {modal !== null && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onKeyDown={e => { if (e.key === 'Escape') setModal(null) }}>
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg" tabIndex={-1} ref={modalRef}>
            <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
              <h2 className="font-semibold text-gray-900">
                {modal === 'create' ? 'Nouvel utilisateur' : `Modifier ${(modal as UserData).login}`}
              </h2>
              <button onClick={() => setModal(null)} className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
            </div>

            <div className="p-6 space-y-4 max-h-[70vh] overflow-y-auto">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Prénom</label>
                  <input id={`${uid}-1`} value={form.prenom ?? ''} onChange={e => setForm(f => ({...f, prenom: e.target.value}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
                <div>
                  <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-600 block mb-1">Nom</label>
                  <input id={`${uid}-2`} value={form.nom ?? ''} onChange={e => setForm(f => ({...f, nom: e.target.value}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
              </div>

              {modal === 'create' && (
                <div>
                  <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-600 block mb-1">Login</label>
                  <input id={`${uid}-3`} value={form.login ?? ''} onChange={e => setForm(f => ({...f, login: e.target.value}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
              )}

              <div>
                <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-600 block mb-1">Email</label>
                <input id={`${uid}-4`} type="email" value={form.email ?? ''} onChange={e => setForm(f => ({...f, email: e.target.value}))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
              </div>

              {modal === 'create' ? (
                <div>
                  <label htmlFor={`${uid}-5`} className="text-xs font-medium text-gray-600 block mb-1">Mot de passe</label>
                  <input id={`${uid}-5`} type="password" value={form.password ?? ''} onChange={e => setForm(f => ({...f, password: e.target.value}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
              ) : showPwdField ? (
                <div>
                  <label htmlFor={`${uid}-6`} className="text-xs font-medium text-gray-600 block mb-1">Nouveau mot de passe</label>
                  <input id={`${uid}-6`} type="password" value={form.password ?? ''} onChange={e => setForm(f => ({...f, password: e.target.value}))}
                    autoFocus
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                </div>
              ) : (
                <button type="button" onClick={() => setShowPwdField(true)}
                  className="flex items-center gap-2 text-sm text-gray-400 hover:text-primary transition-colors">
                  <KeyRound size={13} /> Changer le mot de passe
                </button>
              )}

              <ChoixSites valeur={form.sites_access ?? []} onChange={v => setForm(f => ({ ...f, sites_access: v }))} />

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor={`${uid}-7`} className="text-xs font-medium text-gray-600 block mb-1">Site par défaut</label>
                  <select id={`${uid}-7`} value={form.site_defaut_id ?? ''} onChange={e => setForm(f => ({...f, site_defaut_id: e.target.value ? Number(e.target.value) : null}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                    <option value="">Aucun</option>
                    {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
                  </select>
                </div>
                <div>
                  <label htmlFor={`${uid}-8`} className="text-xs font-medium text-gray-600 block mb-1">Expiration de l'accès</label>
                  <input id={`${uid}-8`} type="date" value={form.date_expiration_acces ?? ''}
                    onChange={e => setForm(f => ({...f, date_expiration_acces: e.target.value}))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
                  <p className="text-[11px] text-gray-400 mt-0.5">Vide = accès sans limite. Au-delà, le compte est désactivé.</p>
                </div>
              </div>

              <div role="group" aria-labelledby={`${uid}-role`}>
                <span id={`${uid}-role`} className="text-xs font-medium text-gray-600 block mb-2">Rôle</span>
                <div className="space-y-2">
                  {[
                    { value: 'admin_general', label: 'Administrateur general', desc: 'Acces complet a toutes les fonctionnalites' },
                    { value: 'user',          label: 'Utilisateur',            desc: 'Acces standard + modules selon les permissions ci-dessous' },
                    { value: 'demo',          label: 'Demonstration',          desc: 'Voit tout, ne peut rien modifier (vitrine)' },
                  ].map(r => (
                    <label key={r.value} className={clsx('flex items-start gap-3 p-3 rounded-xl border cursor-pointer',
                      form.role === r.value ? 'border-primary bg-primary/5' : 'border-gray-200')}>
                      <input type="radio" name="role" value={r.value} checked={form.role === r.value}
                        onChange={() => setForm(f => ({...f, role: r.value as UserData['role']}))} className="mt-0.5" />
                      <div>
                        <p className="text-sm font-medium text-gray-900">{r.label}</p>
                        <p className="text-xs text-gray-400">{r.desc}</p>
                      </div>
                    </label>
                  ))}
                </div>
              </div>

              {form.role !== 'admin_general' && (
                <div className="space-y-4" role="group" aria-labelledby={`${uid}-permissions`}>
                  <span id={`${uid}-permissions`} className="text-xs font-medium text-gray-600 block">Permissions par module</span>
                  {MODULE_GROUPS.map(group => (
                    <div key={group.label}>
                      <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-2">{group.label}</p>
                      <div className="space-y-1.5">
                        {group.modules.map(m => (
                          <div key={m.key} className={clsx('flex items-center gap-3 p-2.5 rounded-lg border cursor-pointer',
                            form.permissions?.[m.key] ? 'border-primary bg-primary/5' : 'border-gray-200')}>
                            <button type="button" aria-label={m.label} aria-pressed={!!form.permissions?.[m.key]}
                              onClick={() => setForm(f => ({...f, permissions: {...f.permissions, [m.key]: !f.permissions?.[m.key]}}))}
                              className={clsx('w-8 h-5 rounded-full transition-colors relative shrink-0',
                                form.permissions?.[m.key] ? 'bg-primary' : 'bg-gray-200')}>
                              <span className={clsx('absolute top-0.5 w-4 h-4 bg-white rounded-full shadow transition-transform',
                                form.permissions?.[m.key] ? 'left-3.5' : 'left-0.5')} />
                            </button>
                            <div className="min-w-0">
                              <p className={clsx('text-sm font-medium', form.permissions?.[m.key] ? 'text-primary' : 'text-gray-700')}>{m.label}</p>
                              <p className="text-xs text-gray-400">{m.desc}</p>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {err && (
                <p className="text-sm text-red-600">
                  {messageErreur(err)}
                </p>
              )}
            </div>

            <div className="flex justify-end gap-3 px-6 py-4 border-t border-gray-100">
              <button onClick={() => setModal(null)} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
              <button onClick={save} disabled={createMut.isPending || updateMut.isPending}
                className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700 disabled:opacity-60">
                <Check size={14} />
                {createMut.isPending || updateMut.isPending ? 'Enregistrement…' : 'Enregistrer'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
