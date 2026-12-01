import { useState, useEffect } from 'react'
import RecherchesEnregistrees from '../components/RecherchesEnregistrees'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import axios from 'axios'
import { UserPlus, Search, Building2, User, ChevronRight, X, Download } from 'lucide-react'
import ExportDialog from '../components/ExportDialog'
import { useSelection } from '../contexts/SelectionContext'
import PanierBar from '../components/PanierBar'
import { RowMenu } from '../components/ContextMenu'
import { clsx } from 'clsx'
import { useDebounce } from '../hooks/useDebounce'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { useSite } from '../contexts/SiteContext'

interface Usager {
  id: number
  numero: string
  type_usager: 'individuel' | 'collectivite'
  nom: string
  prenom: string | null
  raison_sociale: string | null
  email: string | null
  telephone: string | null
  ville: string | null
  date_expiration: string | null
  actif: boolean
  abonnement?: { nom: string } | null
  site_nom?: string | null
}

export default function UsagerList() {
  const { toggle, toggleAll, isSelected, count, clear, selection, setType } = useSelection()
  const [showExport, setShowExport] = useState(false)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useState(() => setType('usager'))
  const navigate = useNavigate()

  /* ---- search state: persisted in sessionStorage for back-navigation ---- */
  const SS_KEY = 'usagers_search_state'
  const loadSaved = () => {
    try { return JSON.parse(sessionStorage.getItem(SS_KEY) || '{}') } catch { return {} }
  }
  const saved = loadSaved()

  const [q, setQ] = useState(saved.q || '')
  const [typeFilter, setTypeFilter] = useState(saved.typeFilter || '')
  const VIDES = { prenom: '', email: '', ville: '', code_postal: '', age_min: '', age_max: '', csp: '', code_quartier: '', abonnement: '' }
  const [criteres, setCriteres] = useState<typeof VIDES>({ ...VIDES, ...(saved.criteres ?? {}) })
  const [voirCriteres, setVoirCriteres] = useState(Object.values(saved.criteres ?? {}).some(Boolean))
  const dCriteres = useDebounce(criteres, 300)
  const paramsCriteres = Object.fromEntries(Object.entries(dCriteres).filter(([, v]) => v !== ''))
  // Tout le réseau, ou la seule bibliothèque connectée.
  const [portee, setPortee] = useState<'reseau' | 'site'>(saved.portee || 'reseau')
  const { siteActif, perimetre, sites } = useSite()
  const cloisonne = !!perimetre?.usagers_cloisonnes
  const plusieursSites = sites.length > 1
  const siteFiltre = portee === 'site' && siteActif ? siteActif.id : undefined
  const dq = useDebounce(q, 300)

  // Persist state to sessionStorage
  useEffect(() => {
    sessionStorage.setItem(SS_KEY, JSON.stringify({ q: dq, typeFilter, portee, criteres: dCriteres }))
  }, [dq, typeFilter, portee, dCriteres])

  const { data } = useQuery({
    queryKey: ['usagers', dq, typeFilter, siteFiltre, paramsCriteres],
    queryFn: () => axios.get('/api/usagers', { params: { q: dq, type_usager: typeFilter, limit: 50, site_id: siteFiltre, ...paramsCriteres } }).then(r => r.data),
  })

  const users: Usager[] = data?.items ?? []
  const total: number = data?.total ?? 0
  const { sorted: sortedUsers, sort, toggle: toggleSort } = useSort(users, 'nom')

  const isExpired = (d: string | null) => d && new Date(d) < new Date()
  const expiresSOon = (d: string | null) => {
    if (!d) return false
    const diff = (new Date(d).getTime() - Date.now()) / 86400000
    return diff >= 0 && diff <= 30
  }

  return (
    <>
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Usagers</h1>
          <p className="text-sm text-gray-400 mt-0.5">{total} usager{total > 1 ? 's' : ''}</p>
        </div>
        <Link to="/usagers/nouveau"
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700">
          <UserPlus size={15} /> Nouvel usager
        </Link>
      </div>

      {voirCriteres && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-2 mb-3 bg-white rounded-xl shadow-card p-3">
          {([['prenom', 'Prénom'], ['email', 'Courriel'], ['ville', 'Commune'], ['code_postal', 'Code postal'], ['csp', 'Catégorie socioprofessionnelle'], ['code_quartier', 'Quartier'], ['age_min', 'Âge minimal'], ['age_max', 'Âge maximal']] as [keyof typeof VIDES, string][]).map(([k, l]) => (
            <input key={k} aria-label={l} placeholder={l} inputMode={k.startsWith('age') ? 'numeric' : undefined} value={criteres[k]} onChange={e => setCriteres(c => ({ ...c, [k]: e.target.value }))}
              className="border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30" />
          ))}
          <select aria-label="Abonnement" value={criteres.abonnement} onChange={e => setCriteres(c => ({ ...c, abonnement: e.target.value }))} className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
            <option value="">Tout abonnement</option><option value="valide">En cours</option><option value="expire">Expiré</option>
          </select>
          <div className="col-span-2 md:col-span-5 flex items-center gap-3">
            <RecherchesEnregistrees module="usagers" filtres={{ q, typeFilter, criteres }} onAppliquer={(f: any) => { setQ(f.q ?? ''); setTypeFilter(f.typeFilter ?? ''); setCriteres({ ...VIDES, ...(f.criteres ?? {}) }) }} />
            <button onClick={() => setCriteres(VIDES)} className="text-xs text-gray-500 hover:text-primary">Effacer les critères</button>
          </div>
        </div>
      )}
      {/* Filtres */}
      <div className="flex gap-3 mb-5">
        <div className="relative flex-1 max-w-sm">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-300" />
          <input
            value={q}
            onChange={e => setQ(e.target.value)}
            placeholder="Nom, prénom, numéro, email…"
            className="w-full pl-9 pr-9 py-2 text-sm border border-gray-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary/30"
          />
          {q && (
            <button onClick={() => setQ('')} className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-300 hover:text-gray-500">
              <X size={14} />
            </button>
          )}
        </div>
        <button onClick={() => setVoirCriteres(v => !v)} aria-expanded={voirCriteres}
          className={`flex items-center gap-1.5 px-3 py-2 border rounded-lg text-sm ${voirCriteres ? 'border-primary text-primary' : 'border-gray-200 text-gray-600'}`}>
          Plus de critères
        </button>
        <button onClick={() => setShowExport(true)}
          className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50 hover:border-primary/40 ml-auto">
          <Download size={14} className="text-primary" /> Export
        </button>
        {plusieursSites && !cloisonne && (
          <select value={portee} onChange={e => setPortee(e.target.value as 'reseau' | 'site')}
            aria-label="Abonnés affichés"
            className="border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
            <option value="reseau">Tout le réseau</option>
            <option value="site">{siteActif?.nom ?? 'Bibliothèque connectée'}</option>
          </select>
        )}
        {cloisonne && <span className="self-center text-xs text-gray-400">Abonnés de vos bibliothèques</span>}
        <select value={typeFilter} onChange={e => setTypeFilter(e.target.value)}
          className="border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
          <option value="">Tous les types</option>
          <option value="individuel">Individuel</option>
          <option value="collectivite">Collectivité</option>
        </select>
      </div>

      {/* Liste */}
      <div className="bg-white rounded-xl shadow-card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100">
            <tr>
              <th className="px-4 py-3 w-8"><input type="checkbox" onChange={() => toggleAll(sortedUsers.map(u => u.id))} className="rounded" /></th>
              <SortHeader label="N°" sortKey="numero" sort={sort} onSort={toggleSort} className="text-xs font-semibold text-gray-500" />
              <SortHeader label="Usager" sortKey="nom" sort={sort} onSort={toggleSort} className="text-xs font-semibold text-gray-500" />
              <SortHeader label="Contact" sortKey="email" sort={sort} onSort={toggleSort} className="text-xs font-semibold text-gray-500" />
              <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500">Abonnement</th>
              {plusieursSites && <SortHeader label="Bibliothèque" sortKey="site_nom" sort={sort} onSort={toggleSort} className="text-xs font-semibold text-gray-500" />}
              <SortHeader label="Expiration" sortKey="date_expiration" sort={sort} onSort={toggleSort} className="text-xs font-semibold text-gray-500" />
              <th className="px-4 py-3"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {sortedUsers.map(u => (
              <tr key={u.id} className={clsx('hover:bg-gray-50 cursor-pointer', isSelected(u.id) && 'bg-primary/5')} onClick={() => navigate(`/usagers/${u.id}`)}>
                <td className="px-4 py-3 w-8"><input type="checkbox" checked={isSelected(u.id)} onChange={() => toggle(u.id)} onClick={e => e.stopPropagation()} className="rounded" /></td>
                <td className="px-4 py-3 font-mono text-xs text-gray-400">{u.numero}</td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <div className={clsx('w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0',
                      u.type_usager === 'collectivite' ? 'bg-purple-100 text-purple-600' : 'bg-blue-100 text-blue-600')}>
                      {u.type_usager === 'collectivite' ? <Building2 size={13} /> : <User size={13} />}
                    </div>
                    <div>
                      <p className="font-medium text-gray-900">
                        {u.type_usager === 'collectivite' ? u.raison_sociale : `${u.nom}${u.prenom ? ' ' + u.prenom : ''}`}
                      </p>
                      {u.ville && <p className="text-xs text-gray-400">{u.ville}</p>}
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3 text-gray-500">
                  <p className="text-xs">{u.email ?? ''}</p>
                  <p className="text-xs text-gray-400">{u.telephone ?? ''}</p>
                </td>
                <td className="px-4 py-3">
                  {u.abonnement ? (
                    <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full">{u.abonnement.nom}</span>
                  ) : (
                    <span className="text-xs text-gray-300">-</span>
                  )}
                </td>
                {plusieursSites && <td className="px-4 py-3 text-xs text-gray-500">{u.site_nom ?? 'Réseau'}</td>}
                <td className="px-4 py-3">
                  {u.date_expiration ? (
                    <span className={clsx('text-xs font-medium',
                      isExpired(u.date_expiration) ? 'text-red-500' :
                      expiresSOon(u.date_expiration) ? 'text-amber-500' : 'text-gray-500')}>
                      {new Date(u.date_expiration).toLocaleDateString('fr-FR')}
                    </span>
                  ) : <span className="text-xs text-gray-300">-</span>}
                </td>
                <td className="px-4 py-3" onClick={e => e.stopPropagation()}>
                  <div className="flex items-center gap-1 justify-end">
                    <RowMenu type="usager" id={u.id} label={`${u.nom} ${u.prenom}`} />
                    <Link to={`/usagers/${u.id}`} className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary">
                      <ChevronRight size={16} />
                    </Link>
                  </div>
                </td>
              </tr>
            ))}
            {users.length === 0 && (
              <tr><td colSpan={plusieursSites ? 8 : 7} className="px-4 py-10 text-center text-sm text-gray-300">Aucun usager</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
      <PanierBar typeEntite='usager' />
      {showExport && (
        <ExportDialog entity="usagers" label="Usagers" panierType="usager"
          selectedIds={Array.from(selection.ids)}
          filters={{ search: dq, type_usager: typeFilter, ...(siteFiltre ? { site_id: siteFiltre } : {}) }}
          onClose={() => setShowExport(false)} />
      )}
    </>
  )
}
