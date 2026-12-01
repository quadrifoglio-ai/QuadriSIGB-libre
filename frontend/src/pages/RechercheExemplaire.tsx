import { useState, useMemo, useEffect } from 'react'
import { exemplairesApi } from '../lib/api'
import { notifier } from '../lib/dialogue'
import RecherchesEnregistrees from '../components/RecherchesEnregistrees'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { Search, Barcode, MapPin, Tag, CheckCircle2, BookOpen, Clock, AlertTriangle, XCircle, Package, X, Filter, Edit, Save, Gauge, Download } from 'lucide-react'
import ExportDialog from '../components/ExportDialog'
import { clsx } from 'clsx'
import axios from 'axios'
import { useSelection } from '../contexts/SelectionContext'
import { useSite } from '../contexts/SiteContext'
import PanierBar from '../components/PanierBar'
import { RowMenu } from '../components/ContextMenu'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { ExemplaireForm, useTypesCote, useZonesLocales } from '../components/ExemplairesPanel'
import { api } from '../lib/api'
import { deplacementEnCours, mentionDeplacement, libelleTypeCote, abregeTypeCote } from '../lib/localisation_exemplaire'
import { useStatutsExemplaire } from '../hooks/useStatutsExemplaire'

const STATUTS = [
  { value: '',              label: 'Tous les statuts' },
  { value: 'disponible',   label: 'Disponible',    color: 'text-green-600 bg-green-50',   icon: CheckCircle2 },
  { value: 'pretee',       label: 'Prêtée',         color: 'text-blue-600 bg-blue-50',     icon: BookOpen },
  { value: 'reservee',     label: 'Réservée',       color: 'text-amber-600 bg-amber-50',   icon: Clock },
  { value: 'en_traitement',label: 'En traitement',  color: 'text-purple-600 bg-purple-50', icon: Package },
  { value: 'perdue',       label: 'Perdue',         color: 'text-red-600 bg-red-50',       icon: AlertTriangle },
  { value: 'desherbee',label: 'Désherbée',      color: 'text-gray-400 bg-gray-50',     icon: XCircle },
]

function StatutBadge({ statut }: { statut: string }) {
  const { libelle } = useStatutsExemplaire()
  const s = STATUTS.find(x => x.value === statut)
  if (!s || !s.color) return <span className="text-xs text-gray-500">{libelle(statut)}</span>
  const Icon = s.icon!
  return (
    <span className={clsx('inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium', s.color)}>
      <Icon size={11} />
      {libelle(statut)}
    </span>
  )
}

const FACET_LABELS: Record<string, string> = {
  section: 'Section', localisation: 'Localisation', type_doc: 'Type doc', statut: 'Statut', site: 'Site',
  cote_type: 'Type de cote',
  zone_locale_1: 'Zone locale 1', zone_locale_2: 'Zone locale 2', zone_locale_3: 'Zone locale 3',
}

export default function RechercheExemplaire() {
  const navigate = useNavigate()

  const SS_KEY = 'exemplaires_search_state'
  const loadSaved = (): { q?: string; facets?: Record<string, string>; flottant?: '' | '1' | '0'; deplace?: '' | '1' | '0'; page?: number } => {
    try { return JSON.parse(sessionStorage.getItem(SS_KEY) || '{}') } catch { return {} }
  }
  const saved = loadSaved()

  const [q, setQ] = useState(saved.q || '')
  const [activeFacets, setActiveFacets] = useState<Record<string, string>>(saved.facets || {})
  const [flottantFilter, setFlottantFilter] = useState<'' | '1' | '0'>(saved.flottant || '')
  const [deplaceFilter, setDeplaceFilter] = useState<'' | '1' | '0'>(saved.deplace || '')
  const [page, setPage] = useState(saved.page || 1)
  const [motif, setMotif] = useState('')
  const { data: motifs = [] } = useQuery<string[]>({ queryKey: ['codes-pilon'], queryFn: () => exemplairesApi.codesPilon() as Promise<string[]> })
  const [debouncedQ, setDebouncedQ] = useState(saved.q || '')
  const { toggle, toggleAll, isSelected, count, setType, selection } = useSelection()
  const [showExport, setShowExport] = useState(false)
  useState(() => setType("exemplaire"))
  const qc = useQueryClient()
  const { siteActif, sites } = useSite()
  const [editModal, setEditModal] = useState<any>(null)
  const [editTab, setEditTab] = useState<'desc' | 'gestion'>('desc')
  const [editSaving, setEditSaving] = useState(false)

  const { data: refsLoc = [] } = useQuery({
    queryKey: ['refs-localisation', siteActif?.id, 'with-used'],
    queryFn: () => api.get('/refs/localisations', { params: { site_id: siteActif?.id, include_used: '1' } }).then(r => r.data),
    enabled: !!siteActif,
  })
  const { data: typesCote = [] } = useTypesCote()
  const { data: zonesLocales = [] } = useZonesLocales()
  // Les facettes portent le nom que l'établissement a donné à ses zones, et les
  // zones qu'il n'ouvre pas ne s'affichent pas du tout.
  const facetLabels: Record<string, string> = { ...FACET_LABELS }
  for (const zone of zonesLocales) facetLabels[`zone_locale_${zone.numero}`] = zone.libelle
  const facetsAffichables = (cle: string) =>
    !cle.startsWith('zone_locale_') || zonesLocales.some(z => `zone_locale_${z.numero}` === cle)
  const valeurFacette = (cle: string, valeur: string) =>
    cle === 'cote_type' ? abregeTypeCote(valeur, typesCote) : valeur

  const saveEdit = async (data: any) => {
    if (!editModal) return
    setEditSaving(true)
    try {
      await axios.put(`/api/exemplaires/${editModal.id}`, data)
      setEditModal(null)
      qc.invalidateQueries({ queryKey: ['exemplaires-search'] })
    } catch (e: any) {
      notifier(e?.response?.data?.detail || 'Erreur', 'erreur')
    } finally {
      setEditSaving(false)
    }
  }

  // Persist search state
  useEffect(() => {
    sessionStorage.setItem(SS_KEY, JSON.stringify({ q: debouncedQ, facets: activeFacets, flottant: flottantFilter, deplace: deplaceFilter, page }))
  }, [debouncedQ, activeFacets, flottantFilter, deplaceFilter, page])

  // Debounce search
  const [debounceTimer] = useState({ t: 0 as any })
  const handleQ = (val: string) => {
    setQ(val)
    clearTimeout(debounceTimer.t)
    debounceTimer.t = setTimeout(() => { setDebouncedQ(val); setPage(1) }, 300)
  }

  const { data, isFetching } = useQuery({
    queryKey: ['exemplaires-search', debouncedQ, activeFacets, flottantFilter, deplaceFilter, motif, page],
    queryFn: () =>
      axios.get('/api/exemplaires/search', {
        params: {
          q: debouncedQ || undefined,
          statut: activeFacets.statut || undefined,
          section: activeFacets.section || undefined,
          localisation: activeFacets.localisation || undefined,
          type_doc: activeFacets.type_doc || undefined,
          site: activeFacets.site || undefined,
          cote_type: activeFacets.cote_type || undefined,
          zone_locale_1: activeFacets.zone_locale_1 || undefined,
          zone_locale_2: activeFacets.zone_locale_2 || undefined,
          zone_locale_3: activeFacets.zone_locale_3 || undefined,
          flottant: flottantFilter || undefined,
          deplace: deplaceFilter || undefined,
          motif_pilon: motif || undefined,
          page, limit: 25
        }
      }).then(r => r.data),
    placeholderData: (prev: any) => prev,
  })

  const items = data?.items ?? []
  const { sorted: sortedItems, sort, toggle: toggleSort } = useSort(items as any[], 'cote')

  const toggleFacet = (key: string, val: string) => {
    setActiveFacets(prev => {
      const next = { ...prev }
      if (next[key] === val) delete next[key]
      else next[key] = val
      return next
    })
    setPage(1)
  }

  const clearAll = () => { setActiveFacets({}); setFlottantFilter(''); setDeplaceFilter(''); setQ(''); setDebouncedQ(''); setPage(1) }
  const hasFacets = Object.keys(activeFacets).length > 0 || flottantFilter !== '' || deplaceFilter !== ''

  return (
    <div className="flex h-full">
      {/* Facettes */}
      <aside className="w-56 bg-white border-r border-gray-100 overflow-auto p-4 shrink-0">
        <div className="flex items-center justify-between mb-4">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-1.5">
            <Filter size={12} /> Filtres
          </span>
          {hasFacets && (
            <button onClick={clearAll} className="text-xs text-red-400 hover:text-red-600">Effacer</button>
          )}
        </div>
        <div className="mb-4 space-y-2">
          <RecherchesEnregistrees module="exemplaires" filtres={{ q, facets: activeFacets, flottant: flottantFilter, deplace: deplaceFilter, motif }}
            onAppliquer={(f: any) => { setQ(f.q ?? ''); setDebouncedQ(f.q ?? ''); setActiveFacets(f.facets ?? {}); setFlottantFilter(f.flottant ?? ''); setDeplaceFilter(f.deplace ?? ''); setMotif(f.motif ?? ''); setPage(1) }} />
          <div>
            <label htmlFor="motif-desherbage" className="text-xs font-semibold text-gray-600 uppercase tracking-wide mb-1 block">Motif de désherbage</label>
            <select id="motif-desherbage" value={motif} onChange={e => { setMotif(e.target.value); setPage(1) }} className="w-full border border-gray-200 rounded-lg px-2 py-1.5 text-xs">
              <option value="">Tous</option>
              {motifs.map(m => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>
        </div>
        {data?.facets && Object.entries(data.facets as Record<string, Record<string, number>>).map(([key, vals]) => {
          const entries = Object.entries(vals).sort((a, b) => b[1] - a[1])
          if (entries.length === 0 || !facetsAffichables(key)) return null
          return (
            <div key={key} className="mb-4">
              <p className="text-xs font-semibold text-gray-600 uppercase tracking-wide mb-2">{facetLabels[key] || key}</p>
              <div className="space-y-1">
                {entries.slice(0, 10).map(([val, nb]) => {
                  const active = activeFacets[key] === val
                  return (
                    <button key={val} onClick={() => toggleFacet(key, val)}
                      className={clsx('flex items-center justify-between w-full text-left px-2 py-1.5 rounded-lg text-sm transition-colors',
                        active ? 'bg-primary text-white' : 'hover:bg-gray-100 text-gray-700')}>
                      <span className="truncate">{valeurFacette(key, val)}</span>
                      <span className={clsx('text-xs ml-2 shrink-0', active ? 'text-white/70' : 'text-gray-400')}>{nb}</span>
                    </button>
                  )
                })}
              </div>
            </div>
          )
        })}
        {/* Déplacement provisoire */}
        <div className="mb-4">
          <p className="text-xs font-semibold text-gray-600 uppercase tracking-wide mb-2">Déplacement provisoire</p>
          <div className="space-y-1">
            {[
              { value: '1', label: 'Hors de son rayon' },
              { value: '0', label: 'À sa place' },
            ].map(opt => (
              <button key={opt.value} onClick={() => { setDeplaceFilter(f => f === opt.value ? '' : opt.value as '1' | '0'); setPage(1) }}
                className={clsx('flex items-center justify-between w-full text-left px-2 py-1.5 rounded-lg text-sm transition-colors',
                  deplaceFilter === opt.value ? 'bg-primary text-white' : 'hover:bg-gray-100 text-gray-700')}>
                <span>{opt.label}</span>
              </button>
            ))}
          </div>
        </div>
        {/* Filtre fonds flottant */}
        <div className="mb-4">
          <p className="text-xs font-semibold text-gray-600 uppercase tracking-wide mb-2">Fonds flottant</p>
          <div className="space-y-1">
            {[
              { value: '1', label: 'Flottant' },
              { value: '0', label: 'Non flottant' },
            ].map(opt => (
              <button key={opt.value} onClick={() => { setFlottantFilter(f => f === opt.value ? '' : opt.value as '1' | '0'); setPage(1) }}
                className={clsx('flex items-center justify-between w-full text-left px-2 py-1.5 rounded-lg text-sm transition-colors',
                  flottantFilter === opt.value ? 'bg-primary text-white' : 'hover:bg-gray-100 text-gray-700')}>
                <span>{opt.label}</span>
              </button>
            ))}
          </div>
        </div>

        {!data?.facets && (
          <p className="text-xs text-gray-300 italic">Recherchez pour voir les filtres</p>
        )}
      </aside>

      {/* Zone principale */}
      <div className="flex-1 overflow-auto flex flex-col">
        {/* Barre de recherche */}
        <div className="sticky top-0 z-10 bg-white border-b border-gray-100 px-6 py-4">
          <div className="flex items-center gap-3">
            <Barcode size={20} className="text-primary shrink-0" />
            <div className="relative flex-1 max-w-2xl">
              <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input value={q} onChange={e => handleQ(e.target.value)}
                placeholder="Code-barres, cote, titre, auteur, éditeur, section…"
                autoFocus
                className="w-full pl-9 pr-9 py-2.5 border border-gray-200 rounded-xl text-sm focus:outline-none focus:border-primary" />
              {q && (
                <button type="button" aria-label="Effacer la recherche" onClick={() => { setQ(''); setDebouncedQ('') }} className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 inline-flex items-center justify-center rounded-lg text-gray-600 hover:text-gray-900 hover:bg-gray-100">
                  <X size={14} />
                </button>
              )}
            </div>
            <button onClick={() => setShowExport(true)}
              className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50 hover:border-primary/40 shrink-0">
              <Download size={14} className="text-primary" /> Export
            </button>
          </div>

          {/* Filtres actifs */}
          {hasFacets && (
            <div className="flex flex-wrap gap-2 mt-3">
              {Object.entries(activeFacets).map(([k, v]) => (
                <span key={k} className="flex items-center gap-1 text-xs bg-primary/10 text-primary px-2 py-1 rounded-full">
                  {facetLabels[k] || k}: {valeurFacette(k, v)}
                  <button onClick={() => toggleFacet(k, v)}><X size={10} /></button>
                </span>
              ))}
              {flottantFilter && (
                <span className="flex items-center gap-1 text-xs bg-cyan-100 text-cyan-700 px-2 py-1 rounded-full">
                  {flottantFilter === '1' ? 'Flottant' : 'Non flottant'}
                  <button onClick={() => setFlottantFilter('')}><X size={10} /></button>
                </span>
              )}
              {deplaceFilter && (
                <span className="flex items-center gap-1 text-xs bg-amber-100 text-amber-700 px-2 py-1 rounded-full">
                  {deplaceFilter === '1' ? 'Hors de son rayon' : 'À sa place'}
                  <button onClick={() => setDeplaceFilter('')}><X size={10} /></button>
                </span>
              )}
            </div>
          )}
        </div>

        {/* Résultats */}
        <div className="flex-1 p-6">
          {isFetching && !data ? (
            <div className="text-center py-8 text-gray-400 text-sm">Recherche…</div>
          ) : data ? (
            <>
              <p className="text-xs text-gray-400 mb-3">
                {isFetching ? 'Mise à jour…' : `${data.total} résultat${data.total !== 1 ? 's' : ''}`}
              </p>
              <div className="bg-white rounded-2xl shadow-card overflow-hidden">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-gray-100 text-xs text-gray-500 uppercase tracking-wide">
                      <th className="px-4 py-3 w-8">
                        <input type="checkbox" onChange={() => toggleAll(items.map((ex: any) => ex.id))} className="rounded" />
                      </th>
                      <SortHeader label="Code-barres" sortKey="code_barres" sort={sort} onSort={toggleSort} className="px-4 py-3" />
                      <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggleSort} className="px-4 py-3" />
                      <SortHeader label="Auteur" sortKey="auteur" sort={sort} onSort={toggleSort} className="px-4 py-3" />
                      <SortHeader label="Cote" sortKey="cote" sort={sort} onSort={toggleSort} className="px-4 py-3" />
                      <SortHeader label="Type de cote" sortKey="cote_type" sort={sort} onSort={toggleSort} className="px-4 py-3" />
                      <SortHeader label="Section" sortKey="section" sort={sort} onSort={toggleSort} className="px-4 py-3" />
                      <SortHeader label="Statut" sortKey="statut" sort={sort} onSort={toggleSort} className="px-4 py-3" />
                      <SortHeader label="Site" sortKey="site_nom" sort={sort} onSort={toggleSort} className="px-4 py-3" />
                      <th className="px-4 py-3 text-[10px]">Liens</th>
                      <th className="px-4 py-3"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-50">
                    {sortedItems.map((ex: any) => (
                      <tr key={ex.id} className={clsx("hover:bg-gray-50 cursor-pointer", isSelected(ex.id) && "bg-primary/5")} onClick={() => { setEditModal(ex); setEditTab('desc') }}>
                        <td className="px-4 py-3 w-8">
                          <input type="checkbox" checked={isSelected(ex.id)} onChange={() => toggle(ex.id)} onClick={e => e.stopPropagation()} className="rounded" />
                        </td>
                        <td className="px-4 py-3">
                          {ex.code_barres
                            ? <span className="font-mono text-xs bg-gray-50 border border-gray-200 px-2 py-0.5 rounded">{ex.code_barres}</span>
                            : <span className="text-gray-300">-</span>}
                        </td>
                        <td className="px-4 py-3" onClick={e => e.stopPropagation()}>
                          {ex.notice_id ? (
                            <Link to={`/notices/${ex.notice_id}`} className="text-primary hover:underline text-sm">
                              {ex.titre || <span className="italic text-gray-400">Notice #{ex.notice_id}</span>}
                            </Link>
                          ) : ''}
                        </td>
                        <td className="px-4 py-3 text-xs text-gray-500">{ex.auteur || ''}</td>
                        <td className="px-4 py-3 font-medium text-gray-800 text-xs">{ex.cote || ''}</td>
                        <td className="px-4 py-3 text-xs text-gray-500" title={libelleTypeCote(ex.cote_type, typesCote)}>
                          {abregeTypeCote(ex.cote_type, typesCote)}
                        </td>
                        <td className="px-4 py-3 text-xs text-gray-500">
                          {[ex.section, ex.localisation_effective || ex.localisation].filter(Boolean).join(' › ') || ''}
                          {deplacementEnCours(ex) && (
                            <span className="block text-[10px] text-amber-700" title={mentionDeplacement(ex)}>
                              déplacé : rayon : {ex.localisation || ''}
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <StatutBadge statut={ex.statut} />
                            {ex.flottant ? <span className="text-[10px] bg-cyan-50 text-cyan-600 px-1.5 py-0.5 rounded-full font-medium">Flottant</span> : null}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-xs text-gray-400">{ex.site_nom || ''}</td>
                        <td className="px-4 py-3" onClick={e => e.stopPropagation()}>
                          <div className="flex items-center gap-2 text-[10px]">
                            <Link to={`/recherche-prets?search=${encodeURIComponent(ex.code_barres || '')}`}
                              className="text-blue-500 hover:underline" title="Historique des prets">Prets</Link>
                            <Link to={`/recherche-reservations?search=${encodeURIComponent(ex.titre || ex.code_barres || '')}`}
                              className="text-amber-500 hover:underline" title="Reservations">Resas</Link>
                          </div>
                        </td>
                        <td className="px-4 py-3" onClick={e => e.stopPropagation()}>
                          <div className="flex items-center gap-1">
                            <button onClick={() => { setEditModal(ex); setEditTab('gestion') }}
                              className="flex items-center gap-1 px-2 py-1 rounded border border-gray-200 text-[11px] font-medium text-gray-500 hover:bg-amber-50 hover:text-amber-700 hover:border-amber-200"
                              title="Données de gestion (prêts cumulés, dernière circulation, code gestion…)">
                              <Gauge size={12} /> Gestion
                            </button>
                            <button onClick={() => { setEditModal(ex); setEditTab('desc') }}
                              className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary"
                              title="Editer l'exemplaire">
                              <Edit size={14} />
                            </button>
                            <RowMenu type="exemplaire" id={ex.id} label={ex.code_barres || ex.cote || `#${ex.id}`} />
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {items.length === 0 && (
                  <div className="py-12 text-center text-gray-400 text-sm">Aucun résultat</div>
                )}
              </div>

              {data.total > 25 && (
                <div className="flex justify-center gap-2 mt-4">
                  <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1}
                    className="px-4 py-2 text-sm border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50">
                    ← Précédent
                  </button>
                  <span className="px-4 py-2 text-sm text-gray-500">Page {page} / {Math.ceil(data.total / 25)}</span>
                  <button onClick={() => setPage(p => p + 1)} disabled={page >= Math.ceil(data.total / 25)}
                    className="px-4 py-2 text-sm border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50">
                    Suivant →
                  </button>
                </div>
              )}
            </>
          ) : null}
        </div>
      </div>

      {/* Modal edition exemplaire */}
      {editModal && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4"
          onKeyDown={e => e.key === 'Escape' && setEditModal(null)}>
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-2xl" tabIndex={-1} ref={el => el?.focus()}>
            <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
              <div>
                <h2 className="font-semibold text-gray-900">Editer l'exemplaire #{editModal.id}</h2>
                {editModal.titre && <p className="text-xs text-gray-400 mt-0.5 truncate max-w-[300px]">{editModal.titre}</p>}
              </div>
              <button onClick={() => setEditModal(null)} className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
            </div>
            {/* Liens rapides */}
            <div className="px-6 py-2.5 bg-gray-50 border-b border-gray-100 flex items-center gap-3 text-xs flex-wrap">
              <Link to={`/recherche-prets?search=${encodeURIComponent(editModal.code_barres || '')}`}
                onClick={() => setEditModal(null)}
                className="text-primary hover:underline flex items-center gap-1">
                <BookOpen size={11} /> Historique prets
              </Link>
              <span className="text-gray-300">|</span>
              <Link to={`/recherche-reservations?search=${encodeURIComponent(editModal.titre || editModal.code_barres || '')}`}
                onClick={() => setEditModal(null)}
                className="text-primary hover:underline flex items-center gap-1">
                <Clock size={11} /> Reservations
              </Link>
              {editModal.notice_id && (
                <>
                  <span className="text-gray-300">|</span>
                  <Link to={`/notices/${editModal.notice_id}`}
                    onClick={() => setEditModal(null)}
                    className="text-primary hover:underline flex items-center gap-1">
                    <Tag size={11} /> Notice
                  </Link>
                </>
              )}
            </div>
            <div className="p-6 max-h-[75vh] overflow-y-auto">
              <ExemplaireForm
                initial={editModal}
                initialTab={editTab}
                onSave={saveEdit}
                onCancel={() => setEditModal(null)}
                saving={editSaving}
                refsLoc={refsLoc}
                sites={sites}
              />
            </div>
          </div>
        </div>
      )}

      <PanierBar typeEntite="exemplaire" />
      {showExport && (
        <ExportDialog entity="exemplaires" label="Exemplaires" panierType="exemplaire"
          selectedIds={Array.from(selection.ids)}
          filters={{ search: debouncedQ, statut: activeFacets.statut || '', section: activeFacets.section || '',
            localisation: activeFacets.localisation || '', type_doc: activeFacets.type_doc || '',
            site: activeFacets.site || '', flottant: flottantFilter || '',
            cote_type: activeFacets.cote_type || '',
            zone_locale_1: activeFacets.zone_locale_1 || '', zone_locale_2: activeFacets.zone_locale_2 || '',
            zone_locale_3: activeFacets.zone_locale_3 || '' }}
          onClose={() => setShowExport(false)} />
      )}
    </div>
  )
}
