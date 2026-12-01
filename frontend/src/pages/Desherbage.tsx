import React, { useState, useEffect, useCallback, useId } from 'react'
import { notifier, saisir } from '../lib/dialogue'
import { Trash2, RefreshCw, Search, Download, Settings2, ShoppingBasket, AlertTriangle, Shield, BookCopy, ChevronDown, ChevronUp, Bookmark, X, Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import { clsx } from 'clsx'
import { useSortServeur } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { dateFr, nombreFr } from '../lib/format'

const ETAT_LABELS: Record<number, string> = { 5: 'Neuf', 4: 'Bon', 3: 'Usé', 2: 'Abîmé', 1: 'Impropre' }
const CURRENT_YEAR = new Date().getFullYear()

function scoreColor(score: number) {
  if (score >= 80) return { bg: 'bg-red-100', text: 'text-red-700', bar: 'bg-red-500' }
  if (score >= 60) return { bg: 'bg-orange-100', text: 'text-orange-700', bar: 'bg-orange-400' }
  if (score >= 40) return { bg: 'bg-amber-100', text: 'text-amber-700', bar: 'bg-amber-400' }
  if (score >= 20) return { bg: 'bg-green-100', text: 'text-green-700', bar: 'bg-green-400' }
  return { bg: 'bg-green-50', text: 'text-green-600', bar: 'bg-green-300' }
}

function ProbaBadge({ proba }: { proba: number | null | undefined }) {
  if (proba === null || proba === undefined) {
    return <span className="text-xs text-gray-300" title="Probabilité non calculée : lancer l'apprentissage">-</span>
  }
  const pct = Math.round(proba * 100)
  // Cohérent avec le score : proba élevée (titre "vivant") = vert,
  // proba basse (titre "dormant") = rouge, et dégradé entre les deux.
  const intent = pct >= 70 ? { bg: 'bg-green-50',  text: 'text-green-700',  bar: 'bg-green-500' }
               : pct >= 40 ? { bg: 'bg-amber-50',  text: 'text-amber-700',  bar: 'bg-amber-400' }
               : pct >= 20 ? { bg: 'bg-orange-50', text: 'text-orange-700', bar: 'bg-orange-400' }
               :              { bg: 'bg-red-50',    text: 'text-red-700',    bar: 'bg-red-500' }
  const tooltip = `Probabilité estimée qu'au moins un emprunt ait lieu dans les 12 mois à venir, d'après un modèle entraîné sur l'historique du fonds.`
  return (
    <div className={clsx('inline-flex items-center gap-2 px-2 py-0.5 rounded-full', intent.bg)} title={tooltip}>
      <div className="w-10 h-1.5 bg-gray-200 rounded-full overflow-hidden">
        <div className={clsx('h-full rounded-full', intent.bar)} style={{ width: `${pct}%` }} />
      </div>
      <span className={clsx('text-xs font-semibold', intent.text)}>{pct}%</span>
    </div>
  )
}

function ScoreBadge({ score }: { score: number }) {
  const c = scoreColor(score)
  return (
    <div className={clsx('inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-bold', c.bg, c.text)}>
      <div className="w-8 h-1.5 rounded-full bg-gray-200 overflow-hidden">
        <div className={clsx('h-full rounded-full', c.bar)} style={{ width: `${score}%` }} />
      </div>
      {score}
    </div>
  )
}

export default function Desherbage() {
  const uid = useId()
  const [items, setItems] = useState<any[]>([])
  const [stats, setStats] = useState<any>({})
  const [profil, setProfil] = useState<any>({})
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [calculating, setCalculating] = useState(false)
  const [search, setSearch] = useState('')
  const [siteId, setSiteId] = useState('')
  const [section, setSection] = useState('')
  const [seuil, setSeuil] = useState('')
  const [sites, setSites] = useState<any[]>([])
  const [showConfig, setShowConfig] = useState(false)
  const [expanded, setExpanded] = useState<number | null>(null)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [page, setPage] = useState(0)
  const [facets, setFacets] = useState<Record<string, Record<string, number>>>({})
  const [localisation, setLocalisation] = useState('')
  const [auteur, setAuteur] = useState('')
  const [collection, setCollection] = useState('')
  const [etatMax, setEtatMax] = useState('')
  const [cote, setCote] = useState('')

  const [savedSearches, setSavedSearches] = useState<any[]>([])
  const [showSaved, setShowSaved] = useState(false)
  // Liste paginée par le serveur : le tri part dans la requête. Les colonnes
  // sont des scores et des comptages, on entre donc par les valeurs hautes.
  const { sort, toggle: basculerTri } = useSortServeur('score', 'desc', 'desc')
  const toggleSort = (key: string) => { basculerTri(key); setPage(0) }

  const LIMIT = 50

  useEffect(() => {
    api.get('/sites').then(r => setSites(r.data || []))
    api.get('/desherbage/profil').then(r => setProfil(r.data || {}))
    api.get('/desherbage/stats').then(r => setStats(r.data || {}))
    api.get('/recherches-enregistrees', { params: { module: 'desherbage' } }).then(r => setSavedSearches(r.data || []))
  }, [])

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params: any = { limit: LIMIT, offset: page * LIMIT }
      if (siteId) params.site_id = siteId
      if (section) params.section = section
      if (localisation) params.localisation = localisation
      if (seuil) params.seuil = seuil
      if (search) params.search = search
      if (auteur) params.auteur = auteur
      if (cote) params.cote = cote
      if (collection) params.collection = collection
      if (etatMax) params.etat_max = etatMax
      if (sort.key) { params.sort_key = sort.key; params.sort_dir = sort.dir }
      const r = await api.get('/desherbage/scores', { params })
      setItems(r.data.items || [])
      setTotal(r.data.total || 0)
      setFacets(r.data.facets || {})
    } finally { setLoading(false) }
  }, [siteId, section, localisation, seuil, search, auteur, collection, cote, etatMax, page, sort])

  useEffect(() => { load() }, [load])

  async function recalculer() {
    setCalculating(true)
    try {
      await api.post('/desherbage/calculer')
      await load()
      const s = await api.get('/desherbage/stats')
      setStats(s.data || {})
    } catch (e: any) {
      notifier(e.response?.data?.detail || 'Erreur', 'erreur')
    } finally { setCalculating(false) }
  }

  const [calculatingProba, setCalculatingProba] = useState(false)

  async function calculerProba() {
    setCalculatingProba(true)
    try {
      const r = await api.post('/desherbage/proba/calculer')
      const d = r.data
      const aucStr = d.auc !== null && d.auc !== undefined ? ` · AUC ${nombreFr(d.auc)}` : ''
      notifier(`Probabilités calculées : ${d.n_predicted} exemplaires scorés (entraînement sur ${d.n_train}${aucStr}). Confiance : ${d.confiance}.`, 'succes')
      await load()
    } catch (e: any) {
      notifier(e.response?.data?.detail || 'Erreur lors du calcul probabiliste', 'erreur')
    } finally { setCalculatingProba(false) }
  }

  async function saveProfil() {
    try {
      await api.put('/desherbage/profil', profil)
    } catch (e: any) {
      notifier(e.response?.data?.detail || 'Erreur', 'erreur')
    }
  }

  function toggleSelect(id: number) {
    setSelected(s => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  }
  function selectAll() {
    if (selected.size === items.length) setSelected(new Set())
    else setSelected(new Set(items.map(i => i.exemplaire_id)))
  }

  async function envoyerPanier() {
    if (selected.size === 0) return
    const nom = await saisir('Nom du panier de désherbage', `Désherbage ${new Date().toLocaleDateString('fr-FR')}`)
    if (!nom) return
    try {
      const r = await api.post('/paniers', { nom, type_entite: 'exemplaire' })
      const panierId = r.data.id
      await api.post(`/paniers/${panierId}/items`, {
        item_ids: Array.from(selected)
      })
      notifier(`${selected.size} exemplaire(s) ajouté(s) au panier « ${nom} »`, 'succes')
      setSelected(new Set())
    } catch (e: any) {
      notifier(e.response?.data?.detail || 'Erreur', 'erreur')
    }
  }

  async function sauvegarderRecherche() {
    const nom = await saisir('Nom de la recherche')
    if (!nom) return
    const filtres = { siteId, section, localisation, seuil, search, auteur, collection, cote, etatMax }
    await api.post('/recherches-enregistrees', { module: 'desherbage', nom, filtres })
    const r = await api.get('/recherches-enregistrees', { params: { module: 'desherbage' } })
    setSavedSearches(r.data || [])
  }

  function chargerRecherche(r: any) {
    const f = r.filtres || {}
    setSiteId(f.siteId || ''); setSection(f.section || '')
    setLocalisation(f.localisation || ''); setSeuil(f.seuil || '')
    setSearch(f.search || ''); setAuteur(f.auteur || '')
    setCollection(f.collection || ''); setCote(f.cote || ''); setEtatMax(f.etatMax || '')
    setPage(0); setShowSaved(false)
  }

  async function supprimerRecherche(id: number) {
    await api.delete('/recherches-enregistrees/' + id)
    setSavedSearches(s => s.filter(r => r.id !== id))
  }

  function exportCSV() {
    const header = `Score;Titre;Auteur;Cote;Code-barres;Section;Site;État;Prêts ${CURRENT_YEAR};Prêts ${CURRENT_YEAR-1};Prêts ${CURRENT_YEAR-2};Prêts ${CURRENT_YEAR-3};Total prêts;Dernier prêt;Doublons;Dernier ex;Série\n`
    const rows = items.map(r =>
      [r.score, r.titre, r.auteur, r.cote, r.code_barres, r.section, r.site_nom,
       ETAT_LABELS[r.etat_physique] || '', r.detail?.prets_an ?? 0, r.detail?.prets_n1 ?? 0, r.detail?.prets_n2 ?? 0, r.detail?.prets_n3 ?? 0, r.nb_prets, r.dernier_pret?.slice(0,10) || '',
       r.nb_exemplaires_reseau, r.dernier_exemplaire ? 'Oui' : '', r.fait_partie_serie ? 'Oui' : '']
      .map(v => `"${String(v || '').replace(/"/g, '""')}"`)
      .join(';')
    ).join('\n')
    const blob = new Blob(['\uFEFF' + header + rows], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = `desherbage-${new Date().toISOString().slice(0,10)}.csv`
    a.click(); URL.revokeObjectURL(url)
  }

  return (
    <div className="p-6">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <Trash2 className="text-primary" size={22} />
          <div>
            <h1 className="text-xl font-bold text-gray-800">Désherbage intelligent</h1>
            {stats.dernier_calcul && (
              <p className="text-xs text-gray-400">Dernier calcul : {new Date(stats.dernier_calcul).toLocaleString('fr-FR')}</p>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => setShowConfig(c => !c)}
            className="flex items-center gap-1.5 px-3 py-2 border rounded-xl text-sm text-gray-600 hover:bg-gray-50">
            <Settings2 size={14} /> Pondération
          </button>
          <button onClick={calculerProba} disabled={calculatingProba}
            className="flex items-center gap-1.5 px-3 py-2 border border-primary text-primary rounded-xl text-sm font-medium hover:bg-primary/5"
            title="Entraîne un RandomForest sur l'historique et produit une probabilité de réemprunt à 12 mois pour chaque exemplaire.">
            <Sparkles size={14} className={calculatingProba ? 'animate-spin' : ''} />
            {calculatingProba ? 'Apprentissage…' : 'Calculer probabilités'}
          </button>
          <button onClick={recalculer} disabled={calculating}
            className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-xl text-sm font-semibold">
            <RefreshCw size={14} className={calculating ? 'animate-spin' : ''} />
            {calculating ? 'Calcul…' : 'Recalculer'}
          </button>
        </div>
      </div>

      {/* Stats cards */}
      <div className="grid grid-cols-5 gap-3 mb-5">
        {[
          { label: 'À garder', value: stats.vert, color: 'bg-green-50 text-green-700 border-green-200' },
          { label: 'Correct', value: stats.vert_clair, color: 'bg-green-50 text-green-600 border-green-100' },
          { label: 'À examiner', value: stats.orange, color: 'bg-amber-50 text-amber-700 border-amber-200' },
          { label: 'Candidats', value: stats.rouge_clair, color: 'bg-orange-50 text-orange-700 border-orange-200' },
          { label: 'À désherber', value: stats.rouge, color: 'bg-red-50 text-red-700 border-red-200' },
        ].map(({ label, value, color }) => (
          <div key={label} className={clsx('rounded-xl border p-3', color)}>
            <div className="text-2xl font-bold">{value ?? 0}</div>
            <div className="text-xs opacity-70">{label}</div>
          </div>
        ))}
      </div>

      {/* Config pondération */}
      {showConfig && (
        <div className="bg-white border rounded-xl p-5 mb-5 shadow-sm">
          <h3 className="font-semibold text-gray-700 mb-4">Profil de pondération</h3>
          <div className="grid grid-cols-3 gap-4 mb-4">
            {[
              ['poids_age', 'Âge du document'],
              ['poids_nb_prets', 'Nombre de prêts'],
              ['poids_dernier_pret', 'Dernier prêt'],
              ['poids_etat_physique', 'État physique'],
              ['poids_doublons', 'Doublons réseau'],
              ['poids_date_publication', 'Ancienneté'],
            ].map(([key, label]) => (
              <div key={key}>
                <label htmlFor={`${uid}-${key}`} className="text-xs font-medium text-gray-500 block mb-1">{label}</label>
                <input id={`${uid}-${key}`} type="number" min={0} max={100} value={profil[key] ?? 0}
                  onChange={e => setProfil((p: any) => ({ ...p, [key]: Number(e.target.value) }))}
                  className="w-full border rounded-lg px-3 py-2 text-sm" />
              </div>
            ))}
          </div>
          <div className="grid grid-cols-3 gap-4 mb-4">
            <div>
              <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-500 block mb-1">Seuil d'alerte (score)</label>
              <input id={`${uid}-1`} type="number" min={0} max={100} value={profil.seuil_alerte ?? 60}
                onChange={e => setProfil((p: any) => ({ ...p, seuil_alerte: Number(e.target.value) }))}
                className="w-full border rounded-lg px-3 py-2 text-sm" />
            </div>
            <div>
              <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-500 block mb-1">Sections exclues (CSV)</label>
              <input id={`${uid}-2`} value={profil.exclure_sections ?? ''}
                onChange={e => setProfil((p: any) => ({ ...p, exclure_sections: e.target.value }))}
                placeholder="patrimoine,archives" className="w-full border rounded-lg px-3 py-2 text-sm" />
            </div>
            <div>
              <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-500 block mb-1">Types exclus (CSV)</label>
              <input id={`${uid}-3`} value={profil.exclure_types_doc ?? ''}
                onChange={e => setProfil((p: any) => ({ ...p, exclure_types_doc: e.target.value }))}
                placeholder="manuscrit,carte" className="w-full border rounded-lg px-3 py-2 text-sm" />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button onClick={() => setShowConfig(false)} className="text-sm text-gray-500 px-4 py-2 border rounded-lg">Fermer</button>
            <button onClick={async () => { await saveProfil(); setShowConfig(false) }}
              className="text-sm bg-primary text-white px-4 py-2 rounded-lg font-semibold">Enregistrer</button>
          </div>
        </div>
      )}

      {/* Recherche + score */}
      <div className="flex items-center gap-3 mb-4 flex-wrap">
        <div className="relative flex-1 max-w-sm">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={search} onChange={e => { setSearch(e.target.value); setPage(0) }}
            className="w-full border rounded-xl pl-8 pr-3 py-2 text-sm bg-white"
            placeholder="Titre, auteur, cote, code-barres…" />
        </div>
        <input value={auteur} onChange={e => { setAuteur(e.target.value); setPage(0) }}
          placeholder="Auteur…" className="border rounded-xl px-3 py-2 text-sm bg-white w-32" />
        <input value={cote} onChange={e => { setCote(e.target.value); setPage(0) }}
          placeholder="Cote / préfixe…" className="border rounded-xl px-3 py-2 text-sm bg-white w-32" />
        <select value={seuil} onChange={e => { setSeuil(e.target.value); setPage(0) }}
          className="border rounded-xl px-3 py-2 text-sm bg-white">
          <option value="">Tous les scores</option>
          <option value="80">Score ≥ 80 (rouge)</option>
          <option value="60">Score ≥ 60</option>
          <option value="40">Score ≥ 40</option>
          <option value="20">Score ≥ 20</option>
        </select>
        <div className="flex gap-1 ml-auto">
          <button onClick={exportCSV}
            className="flex items-center gap-1.5 text-xs border px-3 py-2 rounded-lg text-gray-600 hover:bg-gray-50">
            <Download size={13} /> CSV
          </button>
          <div className="relative">
            <button onClick={() => setShowSaved(s => !s)}
              className="flex items-center gap-1.5 text-xs border px-3 py-2 rounded-lg text-gray-600 hover:bg-gray-50">
              <Bookmark size={13} /> Recherches
              {savedSearches.length > 0 && <span className="bg-primary/10 text-primary text-[10px] px-1.5 rounded-full">{savedSearches.length}</span>}
            </button>
            {showSaved && (
              <div className="absolute right-0 top-full mt-1 bg-white border rounded-xl shadow-xl z-50 w-64 overflow-hidden">
                <div className="px-3 py-2 border-b bg-gray-50 flex items-center justify-between">
                  <span className="text-xs font-semibold text-gray-500">Recherches enregistrées</span>
                  <button onClick={() => setShowSaved(false)} className="text-gray-400 hover:text-gray-600"><X size={12}/></button>
                </div>
                {savedSearches.length === 0 && (
                  <div className="px-3 py-4 text-xs text-gray-400 text-center">Aucune recherche enregistrée</div>
                )}
                {savedSearches.map(r => (
                  <div key={r.id} className="flex items-center gap-2 px-3 py-2 hover:bg-gray-50 group">
                    <button onClick={() => chargerRecherche(r)} className="flex-1 text-left text-sm text-gray-700 truncate">{r.nom}</button>
                    <button onClick={() => supprimerRecherche(r.id)}
                      className="text-gray-300 hover:text-red-500 opacity-0 group-hover:opacity-100"><X size={12}/></button>
                  </div>
                ))}
                <div className="border-t px-3 py-2">
                  <button onClick={sauvegarderRecherche}
                    className="w-full text-xs text-primary font-medium hover:underline text-left">
                    + Enregistrer la recherche actuelle
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>


      {/* Barre de sélection */}
      {selected.size > 0 && (
        <div className="bg-primary/5 border border-primary/20 rounded-xl px-4 py-2.5 mb-4 flex items-center gap-3">
          <span className="text-sm font-medium text-primary">{selected.size} sélectionné(s)</span>
          <button onClick={envoyerPanier}
            className="flex items-center gap-1.5 text-xs bg-primary text-white px-3 py-1.5 rounded-lg font-semibold">
            <ShoppingBasket size={12} /> Envoyer dans un panier
          </button>
          <button onClick={() => setSelected(new Set())}
            className="text-xs text-gray-500 hover:text-gray-700 ml-auto">Désélectionner</button>
        </div>
      )}

      {/* Layout facettes + contenu */}
      <div className="flex gap-4">

        {/* Panneau facettes */}
        <div className="w-48 shrink-0 space-y-4">
          {Object.entries(facets).filter(([, vals]) => Object.keys(vals).length > 0).map(([key, vals]) => {
            const labels: Record<string, string> = { section: 'Section', localisation: 'Localisation', type_doc: 'Type', etat_physique: 'État', site: 'Site' }
            const sorted = Object.entries(vals).sort((a, b) => b[1] - a[1])
            const currentVal = key === 'section' ? section : key === 'localisation' ? localisation : ''
            const setter = (v: string) => {
              if (key === 'section') setSection(v === section ? '' : v)
              else if (key === 'localisation') setLocalisation(v === localisation ? '' : v)
              setPage(0)
            }
            return (
              <div key={key}>
                <div className="text-xs font-semibold text-gray-400 uppercase mb-1.5">{labels[key] || key}</div>
                <div className="space-y-0.5 max-h-40 overflow-y-auto">
                  {sorted.slice(0, 15).map(([val, count]) => {
                    const active = val === currentVal
                    return (
                      <button key={val} onClick={() => setter(val)}
                        className={clsx('w-full flex items-center justify-between text-left px-2 py-1 rounded text-xs transition-colors',
                          active ? 'bg-primary/10 text-primary font-medium' : 'text-gray-600 hover:bg-gray-50')}>
                        <span className="truncate">{val}</span>
                        <span className="text-gray-400 ml-1 shrink-0">{count}</span>
                      </button>
                    )
                  })}
                </div>
              </div>
            )
          })}

          {/* Filtres actifs */}
          {(section || localisation || auteur || collection || cote || etatMax) && (
            <div>
              <div className="text-xs font-semibold text-gray-400 uppercase mb-1.5">Filtres actifs</div>
              <div className="flex flex-wrap gap-1">
                {section && <span className="text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded-full cursor-pointer" onClick={() => {setSection(''); setPage(0)}}>Section: {section} ×</span>}
                {localisation && <span className="text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded-full cursor-pointer" onClick={() => {setLocalisation(''); setPage(0)}}>Loc: {localisation} ×</span>}
                {cote && <span className="text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded-full cursor-pointer" onClick={() => {setCote(''); setPage(0)}}>Cote: {cote} ×</span>}
                {auteur && <span className="text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded-full cursor-pointer" onClick={() => {setAuteur(''); setPage(0)}}>Auteur: {auteur} ×</span>}
                {collection && <span className="text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded-full cursor-pointer" onClick={() => {setCollection(''); setPage(0)}}>Coll: {collection} ×</span>}
                {etatMax && <span className="text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded-full cursor-pointer" onClick={() => {setEtatMax(''); setPage(0)}}>État ≤ {etatMax} ×</span>}
              </div>
            </div>
          )}
        </div>

        {/* Contenu principal */}
        <div className="flex-1 min-w-0">
          {/* Compteur */}
          <div className="mb-3 text-sm text-gray-500">
            {total} exemplaire{total > 1 ? 's' : ''} évalué{total > 1 ? 's' : ''}
          </div>

          {/* Tableau */}
          {items.length === 0 && !loading && (
            <div className="text-center py-12 text-gray-400 text-sm">
              {stats.total ? 'Aucun résultat pour ces filtres' : 'Aucun score calculé : cliquez sur Recalculer'}
            </div>
          )}
          {items.length > 0 && (
            <div className="bg-white border rounded-xl overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 border-b text-left">
                    <th className="px-3 py-2.5 w-8">
                      <input type="checkbox" checked={selected.size === items.length && items.length > 0}
                        onChange={selectAll} className="rounded" />
                    </th>
                    <SortHeader label="Score" sortKey="score" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase w-20" />
                    <SortHeader label="P(12m)" sortKey="proba_reemprunt" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase w-20 text-center" />
                    <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase" />
                    <SortHeader label="Cote" sortKey="cote" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase" />
                    <SortHeader label="Site" sortKey="site" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase" />
                    <SortHeader label="État" sortKey="etat" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase w-16" />
                    <SortHeader label={`Prêts ${CURRENT_YEAR}`} sortKey="prets_an" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase w-12 text-center" />
                    <SortHeader label={`Prêts ${CURRENT_YEAR-1}`} sortKey="prets_n1" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase w-12 text-center" />
                    <SortHeader label={`Prêts ${CURRENT_YEAR-2}`} sortKey="prets_n2" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase w-12 text-center" />
                    <SortHeader label={`Prêts ${CURRENT_YEAR-3}`} sortKey="prets_n3" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase w-12 text-center" />
                    <SortHeader label="Total" sortKey="nb_prets" sort={sort} onSort={toggleSort} className="!px-3 !py-2.5 !text-xs !font-semibold text-gray-500 uppercase w-12 text-center" />
                    <th className="w-8" />
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {items.map(r => {
                    const isOpen = expanded === r.exemplaire_id
                    return (
                      <React.Fragment key={r.exemplaire_id}>
                        <tr className="hover:bg-gray-50 group">
                          <td className="px-3 py-2.5">
                            <input type="checkbox" checked={selected.has(r.exemplaire_id)}
                              onChange={() => toggleSelect(r.exemplaire_id)} className="rounded" />
                          </td>
                          <td className="px-3 py-2.5"><ScoreBadge score={r.score} /></td>
                          <td className="px-3 py-2.5 text-center">
                            <ProbaBadge proba={r.proba_reemprunt} />
                          </td>
                          <td className="px-3 py-2.5">
                            <div className="font-medium text-gray-800 truncate max-w-xs">{r.titre}</div>
                            <div className="text-xs text-gray-400">{r.auteur}</div>
                            <div className="flex gap-1 mt-0.5">
                              {r.dernier_exemplaire ? (
                                <span className="text-[10px] bg-red-50 text-red-600 px-1.5 py-0.5 rounded-full flex items-center gap-0.5">
                                  <Shield size={9} /> Dernier ex.
                                </span>
                              ) : null}
                              {r.fait_partie_serie ? (
                                <span className="text-[10px] bg-blue-50 text-blue-600 px-1.5 py-0.5 rounded-full flex items-center gap-0.5">
                                  <BookCopy size={9} /> Série
                                </span>
                              ) : null}
                              {r.reservations_actives > 0 ? (
                                <span className="text-[10px] bg-amber-50 text-amber-600 px-1.5 py-0.5 rounded-full flex items-center gap-0.5">
                                  <AlertTriangle size={9} /> Réservé
                                </span>
                              ) : null}
                            </div>
                          </td>
                          <td className="px-3 py-2.5 font-mono text-xs text-gray-600">{r.cote || ''}</td>
                          <td className="px-3 py-2.5 text-xs text-gray-500">{r.site_nom || ''}</td>
                          <td className="px-3 py-2.5 text-xs">
                            <span className={clsx('font-medium',
                              r.etat_physique <= 1 ? 'text-red-600' :
                              r.etat_physique <= 2 ? 'text-orange-600' :
                              'text-gray-500'
                            )}>{ETAT_LABELS[r.etat_physique] || ''}</span>
                          </td>
                          <td className="px-3 py-2.5 text-center text-xs text-gray-600">{r.detail?.prets_an ?? ''}</td>
                          <td className="px-3 py-2.5 text-center text-xs text-gray-400">{r.detail?.prets_n1 ?? ''}</td>
                          <td className="px-3 py-2.5 text-center text-xs text-gray-400">{r.detail?.prets_n2 ?? ''}</td>
                          <td className="px-3 py-2.5 text-center text-xs text-gray-400">{r.detail?.prets_n3 ?? ''}</td>
                          <td className="px-3 py-2.5 text-center text-xs font-medium text-gray-600">{r.nb_prets}</td>
                          <td className="px-3 py-2.5">
                            <button onClick={() => setExpanded(isOpen ? null : r.exemplaire_id)}
                              className="text-gray-300 hover:text-gray-500">
                              {isOpen ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                            </button>
                          </td>
                        </tr>
                        {isOpen && (
                          <tr>
                            <td colSpan={12} className="px-4 py-3 bg-gray-50 border-t">
                              <div className="grid grid-cols-6 gap-3 text-xs">
                                {r.detail && Object.entries(r.detail as Record<string, number>).map(([k, v]) => (
                                  <div key={k}>
                                    <div className="text-gray-400 capitalize">{k.replace('_', ' ')}</div>
                                    <div className="flex items-center gap-1.5 mt-0.5">
                                      <div className="w-full h-1.5 rounded-full bg-gray-200 overflow-hidden">
                                        <div className={clsx('h-full rounded-full', scoreColor(v as number).bar)}
                                          style={{ width: `${v}%` }} />
                                      </div>
                                      <span className="text-gray-600 font-mono">{Math.round(v as number)}</span>
                                    </div>
                                  </div>
                                ))}
                              </div>
                              <div className="mt-2 text-xs text-gray-400">
                                {r.nb_exemplaires_reseau} ex. sur le réseau · CB : {r.code_barres || ''} · Acquis : {dateFr(r.date_acquisition)}
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination */}
          {total > LIMIT && (
            <div className="flex items-center justify-center gap-2 mt-4">
              <button onClick={() => setPage(p => Math.max(0, p - 1))} disabled={page === 0}
                className="px-3 py-1.5 border rounded-lg text-sm disabled:opacity-30">Précédent</button>
              <span className="text-sm text-gray-500">Page {page + 1} / {Math.ceil(total / LIMIT)}</span>
              <button onClick={() => setPage(p => p + 1)} disabled={(page + 1) * LIMIT >= total}
                className="px-3 py-1.5 border rounded-lg text-sm disabled:opacity-30">Suivant</button>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
