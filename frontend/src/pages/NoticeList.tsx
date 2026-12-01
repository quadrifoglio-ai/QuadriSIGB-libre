import { useState, useEffect, useRef, Fragment, useId } from 'react'
import { demander, notifier } from '../lib/dialogue'
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "react-router-dom"
import { BookmarkPlus } from "lucide-react"
import ReservationRapide from "../components/ReservationRapide"
import { searchApi, SearchResult, noticesApi, Notice } from "../lib/api"
import { sanitizeHighlight } from "../lib/sanitizeHtml"
import {
  Plus, Trash2, Edit, BookOpen, Download, Code2, X, GitMerge,
  FileDown, Pencil, Search, Filter, ChevronDown, ChevronRight, FileText, Barcode, Sparkles, Film, Mail,
} from "lucide-react"
import { useSelection } from "../contexts/SelectionContext"
import PanierBar from "../components/PanierBar"
import { RowMenu } from "../components/ContextMenu"
import BookCover from "../components/BookCover"
import { useLargeursColonnes, PoigneeColonne } from "../hooks/useLargeursColonnes"
import DeriverDialog from "../components/DeriverDialog"
import axios from "axios"
import { clsx } from "clsx"
import { useSort } from "../hooks/useSort"
import SortHeader from "../components/SortHeader"
import UnimarcRawModal from "../components/UnimarcRawModal"
import { usePreferencesIa } from "../hooks/usePreferencesIa"

const TYPE_LABELS: Record<string, string> = {
  monographie: "Monographie", dvd: "DVD / Vidéo", periodique: "Périodique",
  numerique: "Numérique", manuscrit: "Manuscrit", carte: "Carte",
  texte_imprime: "Texte imprimé", musique_notee: "Musique notée", video: "Vidéo", document_sonore: "Document sonore", musique: "Musique", ressource_electronique: "Ressource électronique", multimedia: "Multimédia", objet: "Objet",
}

const EXPORT_FORMATS = [
  { value: "csv",     label: "CSV (champs paramétrables)" },
  { value: "unimarc", label: "UNIMARC ISO 2709" },
  { value: "marc21",  label: "MARC21 ISO 2709" },
  { value: "marcxml", label: "MarcXML" },
]

const BATCH_ACTIONS = [
  { value: "set_statut",   label: "Changer le statut" },
  { value: "set_type_doc", label: "Changer le type de document" },
  { value: "set_zone",     label: "Modifier une zone MARC" },
  { value: "supprimer",    label: "Supprimer" },
]

/* ---------- Facet panel (from Recherche.tsx) ---------- */

function FacetPanel({
  distribution, facetsCfg, activeFilters, onToggle,
}: {
  distribution: Record<string, Record<string, number>>
  facetsCfg: SearchResult["facets_cfg"]
  activeFilters: Record<string, string>
  onToggle: (key: string, value: string) => void
}) {
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})

  return (
    <div className="space-y-4">
      {facetsCfg.map(f => {
        const dist = distribution[f.facet_key] ?? {}
        const entries = Object.entries(dist).sort((a, b) => b[1] - a[1])
        if (entries.length === 0) return null
        const isCollapsed = collapsed[f.facet_key]
        const shown = isCollapsed === false ? entries : entries.slice(0, 5)

        return (
          <div key={f.facet_key}>
            <button
              onClick={() => setCollapsed(c => ({ ...c, [f.facet_key]: !c[f.facet_key] }))}
              className="flex items-center justify-between w-full text-left mb-2"
            >
              <span className="text-xs font-semibold text-gray-600 uppercase tracking-wide">{f.label}</span>
              {isCollapsed !== false ? <ChevronRight size={12} className="text-gray-400" /> : <ChevronDown size={12} className="text-gray-400" />}
            </button>
            <div className="space-y-1">
              {shown.map(([val, count]) => {
                const active = activeFilters[f.facet_key] === val
                return (
                  <button
                    key={val}
                    onClick={() => onToggle(f.facet_key, val)}
                    className={clsx(
                      "flex items-center justify-between w-full text-left px-2 py-1.5 rounded-lg text-sm transition-colors",
                      active ? "bg-primary text-white" : "hover:bg-gray-100 text-gray-700"
                    )}
                  >
                    <span className="truncate">{val}</span>
                    <span className={clsx("text-xs ml-2 shrink-0", active ? "text-white/70" : "text-gray-400")}>{count}</span>
                  </button>
                )
              })}
              {entries.length > 5 && (
                <button
                  onClick={() => setCollapsed(c => ({ ...c, [f.facet_key]: !c[f.facet_key] }))}
                  className="text-xs text-primary hover:underline pl-2 mt-1"
                >
                  {isCollapsed ? `Voir ${entries.length - 5} de plus…` : "Voir moins"}
                </button>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

/* ====================================================================== */

// Largeurs d'origine des colonnes de la liste, en pixels ; l'agent peut les modifier.
const LARGEURS_NOTICES: Record<string, number> = {
  isbd: 28, selection: 36, couverture: 60, titre: 240, auteur: 160, type: 116, statut: 84, actions: 140,
}

export default function NoticeList() {
  const colonnes = useLargeursColonnes("notices", LARGEURS_NOTICES)
  const uid = useId()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const mediaInputRef = useRef<HTMLInputElement>(null)
  const [mediaBusy, setMediaBusy] = useState(false)

  async function importMedia(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0]
    if (!f) return
    setMediaBusy(true)
    try {
      const fd = new FormData()
      fd.append("file", f)
      const r = await axios.post("/api/notices/import-media", fd)
      navigate(`/notices/${r.data.notice_id}`)
    } catch (err: any) {
      notifier(err?.response?.data?.detail || "Échec de l'import du média", 'erreur')
    } finally {
      setMediaBusy(false)
      if (mediaInputRef.current) mediaInputRef.current.value = ""
    }
  }
  const { selection, toggle: toggleSel, toggleAll, isSelected, count, clear } = useSelection()

  /* ---- search state: persisted in sessionStorage for back-navigation ---- */
  const SS_KEY = "notices_search_state"
  const loadSaved = (): { q?: string; typeDoc?: string; filters?: Record<string, string>; page?: number } => {
    try { return JSON.parse(sessionStorage.getItem(SS_KEY) || "{}") } catch { return {} }
  }
  const saved = loadSaved()

  const [q, setQ] = useState(saved.q || "")
  const [debouncedQ, setDebouncedQ] = useState(saved.q || "")
  const [typeDoc, setTypeDoc] = useState(saved.typeDoc || "")
  const [activeFilters, setActiveFilters] = useState<Record<string, string>>(saved.filters || {})
  const [page, setPage] = useState(saved.page || 1)

  // Debounce search text
  useEffect(() => {
    const t = setTimeout(() => { setDebouncedQ(q); setPage(1) }, 300)
    return () => clearTimeout(t)
  }, [q])

  // Persist state to sessionStorage
  useEffect(() => {
    sessionStorage.setItem(SS_KEY, JSON.stringify({ q: debouncedQ, typeDoc, filters: activeFilters, page }))
  }, [debouncedQ, typeDoc, activeFilters, page])

  const facetsParam = Object.entries(activeFilters).map(([k, v]) => `${k}:${v}`).join(",") || undefined

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["search", debouncedQ, typeDoc, facetsParam, page],
    queryFn: () => searchApi.search({ q: debouncedQ, type_doc: typeDoc || undefined, facets: facetsParam, page, limit: 20 }),
    placeholderData: prev => prev,
  })

  const hits = data?.hits ?? []
  const idsAffiches = hits.map((h: any) => Number(h.id)).filter(Boolean).join(',')
  // Le catalogue professionnel dit d'emblée quels titres sont en commande ou en suggestion.
  const [reserverNotice, setReserverNotice] = useState<{ id: number; titre: string } | null>(null)
  const { data: etatsTitres } = useQuery<Record<string, any>>({
    queryKey: ['etats-titres', idsAffiches],
    queryFn: () => axios.post('/api/acquisitions/etats-titres', { notice_ids: idsAffiches.split(',').map(Number) }).then(r => r.data),
    enabled: !!idsAffiches,
  })
  const totalPages = data ? Math.ceil(data.total / data.limit) : 0

  /* ---- semantic search (fallback when few results) ----
     L'agent qui a éteint les suggestions dans ses préférences ne déclenche même
     plus la requête : le serveur refuserait de la servir, autant ne pas la
     faire partir. */
  const { data: preferencesIa } = usePreferencesIa()
  const suggestionsActives = preferencesIa?.suggestions ?? true
  const { data: semanticData } = useQuery({
    queryKey: ["semantic", debouncedQ],
    queryFn: () => searchApi.semantic(debouncedQ),
    enabled: suggestionsActives && !!debouncedQ && debouncedQ.length >= 3 && (data?.total ?? 999) < 5,
  })

  /* ---- sort ---- */
  const { sorted: sortedHits, sort, toggle: toggleSort } = useSort(hits as Record<string, unknown>[], "")

  /* ---- dialogs (from NoticeList.tsx) ---- */
  const [showDeriver, setShowDeriver] = useState(false)
  const [unimarcNotice, setUnimarcNotice] = useState<{ id: number; titre: string; raw: string } | null>(null)
  const [showExport, setShowExport] = useState(false)
  const [exportFormat, setExportFormat] = useState("unimarc")
  const [csvNoticeFields, setCsvNoticeFields] = useState<Set<string>>(new Set(["titre", "auteur", "editeur", "isbn", "type_doc"]))
  const [csvExemplaireFields, setCsvExemplaireFields] = useState<Set<string>>(new Set(["ex_code_barres", "ex_cote", "ex_statut"]))
  const [csvExporting, setCsvExporting] = useState(false)
  const [showBatch, setShowBatch] = useState(false)
  const [batchAction, setBatchAction] = useState("")
  const [batchParams, setBatchParams] = useState<Record<string, string>>({})
  const [expandedIsbd, setExpandedIsbd] = useState<Record<number, string | null>>({})
  const [isbdLoading, setIsbdLoading] = useState<Record<number, boolean>>({})
  const [showMerge, setShowMerge] = useState(false)
  const [mergeQuery, setMergeQuery] = useState("")
  const [mergeResults, setMergeResults] = useState<Notice[]>([])
  const [mergeTarget, setMergeTarget] = useState<Notice | null>(null)

  /* ---- mutations ---- */
  const createMutation = useMutation({
    mutationFn: () => noticesApi.create({ type_doc: "monographie", statut: "en_cours", zones: [] }),
    onSuccess: (notice) => {
      qc.invalidateQueries({ queryKey: ["search"] })
      navigate(`/notices/${notice.id}`)
    },
  })

  const deleteMutation = useMutation({
    mutationFn: noticesApi.delete,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["search"] }),
  })

  /* ---- helpers ---- */
  const showUnimarc = async (hit: Record<string, unknown>) => {
    const r = await axios.get(`/api/notices/${hit.id}/unimarc`)
    setUnimarcNotice({ id: Number(hit.id), titre: String(hit.titre || `#${hit.id}`), raw: r.data.unimarc })
  }

  const toggleIsbd = async (noticeId: number) => {
    if (expandedIsbd[noticeId] !== undefined) {
      setExpandedIsbd(prev => { const next = { ...prev }; delete next[noticeId]; return next })
      return
    }
    setIsbdLoading(prev => ({ ...prev, [noticeId]: true }))
    try {
      const r = await axios.get(`/api/notices/${noticeId}/isbd`)
      setExpandedIsbd(prev => ({ ...prev, [noticeId]: r.data.isbd }))
    } catch {
      setExpandedIsbd(prev => ({ ...prev, [noticeId]: "Erreur de chargement" }))
    }
    setIsbdLoading(prev => ({ ...prev, [noticeId]: false }))
  }

  const toggleFilter = (key: string, value: string) => {
    setActiveFilters(prev => {
      if (prev[key] === value) {
        const next = { ...prev }; delete next[key]; return next
      }
      return { ...prev, [key]: value }
    })
    setPage(1)
  }

  const clearAllFilters = () => { setQ(""); setTypeDoc(""); setDebouncedQ(""); setPage(1); setActiveFilters({}); sessionStorage.removeItem(SS_KEY) }
  const hasFilters = !!typeDoc || Object.keys(activeFilters).length > 0

  /* ---- export ---- */
  const CSV_NOTICE_PRESETS = [
    { key: "titre", label: "Titre" }, { key: "auteur", label: "Auteur" },
    { key: "editeur", label: "Editeur" }, { key: "isbn", label: "ISBN" },
    { key: "type_doc", label: "Type doc" }, { key: "date_publication", label: "Date pub." },
    { key: "zone_200", label: "200 Titre" }, { key: "zone_700", label: "700 Auteur" },
    { key: "zone_606", label: "606 Matieres" }, { key: "zone_225", label: "225 Collection" },
  ]
  const CSV_EXEMPLAIRE_PRESETS = [
    { key: "ex_code_barres", label: "Code-barres" }, { key: "ex_cote", label: "Cote" },
    { key: "ex_statut", label: "Statut" }, { key: "ex_localisation", label: "Localisation" },
    { key: "ex_section", label: "Section" }, { key: "ex_site", label: "Site" },
    { key: "ex_prix", label: "Prix" }, { key: "ex_date_acquisition", label: "Date acq." },
    { key: "ex_thesaurus", label: "Thesaurus" },
  ]

  const toggleCsvNotice = (key: string) => setCsvNoticeFields(prev => {
    const n = new Set(prev); if (n.has(key)) n.delete(key); else n.add(key); return n
  })
  const toggleCsvExemplaire = (key: string) => setCsvExemplaireFields(prev => {
    const n = new Set(prev); if (n.has(key)) n.delete(key); else n.add(key); return n
  })

  async function doExport() {
    const ids = [...selection.ids]
    if (exportFormat === "csv") {
      setCsvExporting(true)
      try {
        const resp = await axios.post("/api/export/download", {
          notice_fields: Array.from(csvNoticeFields),
          exemplaire_fields: Array.from(csvExemplaireFields),
          format: "csv",
          filters: {},
          notice_ids: ids,
        }, { responseType: "blob" })
        const url = URL.createObjectURL(resp.data)
        const a = document.createElement("a"); a.href = url
        a.download = `export_${new Date().toISOString().split("T")[0]}.csv`
        a.click(); URL.revokeObjectURL(url)
        setShowExport(false)
      } catch { notifier("Erreur lors de l'export CSV", 'erreur') }
      setCsvExporting(false)
      return
    }
    const r = await axios.post("/api/notices/export", { notice_ids: ids, format: exportFormat }, { responseType: "blob" })
    const ext = exportFormat === "marcxml" ? "xml" : "mrc"
    const url = URL.createObjectURL(r.data)
    const a = document.createElement("a"); a.href = url
    a.download = `export_${new Date().toISOString().split("T")[0]}.${ext}`
    a.click(); URL.revokeObjectURL(url)
    setShowExport(false)
  }

  /* ---- batch edit ---- */
  const batchMut = useMutation({
    mutationFn: () => axios.post("/api/notices/batch", {
      notice_ids: [...selection.ids],
      action: batchAction,
      params: batchParams,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["search"] })
      setShowBatch(false); setBatchAction(""); setBatchParams({}); clear()
    },
  })

  /* ---- merge ---- */
  async function searchMerge(mq: string) {
    setMergeQuery(mq)
    if (mq.length < 2) { setMergeResults([]); return }
    const r = await axios.get("/api/notices", { params: { q: mq } })
    const sourceId = [...selection.ids][0]
    setMergeResults((r.data as Notice[]).filter((n: Notice) => n.id !== sourceId).slice(0, 8))
  }

  const mergeMut = useMutation({
    mutationFn: () => axios.post('/api/notices/merge', {
      target_id: mergeTarget!.id,
      source_ids: [...selection.ids].filter(id => id !== mergeTarget!.id),
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["search"] })
      setShowMerge(false); setMergeTarget(null); setMergeQuery(""); setMergeResults([]); clear()
    },
  })

  /* ---- envoi par courriel ---- */
  const [showMail, setShowMail] = useState(false)
  const [mailEmail, setMailEmail] = useState("")
  const [mailMsg, setMailMsg] = useState("")
  const mailMut = useMutation({
    mutationFn: () => noticesApi.envoyerListeMail([...selection.ids], mailEmail.trim(), mailMsg),
    onSuccess: () => { setShowMail(false); setMailEmail(""); setMailMsg("") },
  })

  /* ============================================================ */
  return (
    <div className="flex h-full">
      {/* ---- Facet sidebar ---- */}
      <aside className="w-56 bg-white border-r border-gray-100 overflow-auto p-4 shrink-0">
        <div className="flex items-center justify-between mb-4">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-1.5">
            <Filter size={12} /> Filtres
          </span>
          {hasFilters && (
            <button onClick={clearAllFilters} className="text-xs text-red-400 hover:text-red-600">Effacer</button>
          )}
        </div>

        {/* Type de document : depuis la distribution (libellé + décompte), comme les autres facettes */}
        {data?.facet_distribution?.type_doc && Object.keys(data.facet_distribution.type_doc).length > 0 && (
        <div className="mb-4">
          <p className="text-xs font-semibold text-gray-600 uppercase tracking-wide mb-2">Type</p>
          <div className="space-y-1">
            {Object.entries(data.facet_distribution.type_doc).sort((a, b) => Number(b[1]) - Number(a[1])).map(([val, count]) => (
              <button key={val} onClick={() => { setTypeDoc(t => t === val ? "" : val); setPage(1) }}
                className={clsx("flex items-center justify-between w-full text-left px-2 py-1.5 rounded-lg text-sm transition-colors",
                  typeDoc === val ? "bg-primary text-white" : "hover:bg-gray-100 text-gray-700")}>
                <span>{TYPE_LABELS[val] ?? val}</span>
                <span className={clsx("text-xs ml-2 shrink-0", typeDoc === val ? "text-white/70" : "text-gray-400")}>{String(count)}</span>
              </button>
            ))}
          </div>
        </div>
        )}

        {data && (
          <FacetPanel
            distribution={data.facet_distribution}
            facetsCfg={data.facets_cfg}
            activeFilters={activeFilters}
            onToggle={toggleFilter}
          />
        )}
      </aside>

      {/* ---- Main content ---- */}
      <div className="flex-1 overflow-auto flex flex-col">
        {/* Header bar */}
        <div className="sticky top-0 z-10 bg-white border-b border-gray-100 px-6 py-4">
          <div className="flex items-center gap-3">
            {/* Search input */}
            <div className="relative flex-1 max-w-2xl">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                value={q}
                onChange={e => setQ(e.target.value)}
                onKeyDown={async e => {
                  if (e.key !== "Enter") return
                  const v = q.trim().replace(/^001:/i, "")
                  if (!/^\.[a-z]\w+$/i.test(v)) return   // ressemble à un n° d'origine du système sortant (.b / .i)
                  try {
                    const r = await axios.get(`/api/notices/by-source/${encodeURIComponent(v)}`)
                    navigate(`/notices/${r.data.notice_id}`)
                  } catch { notifier("Identifiant source introuvable", 'erreur') }
                }}
                placeholder="Rechercher titres, auteurs, sujets, ISBN, ou n° source (.b/.i) + Entrée…"
                className="w-full pl-9 pr-9 py-2.5 border border-gray-200 rounded-xl text-sm focus:outline-none focus:border-primary"
                autoFocus
              />
              {q && (
                <button type="button" aria-label="Effacer la recherche" onClick={() => setQ("")} className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 inline-flex items-center justify-center rounded-lg text-gray-600 hover:text-gray-900 hover:bg-gray-100">
                  <X size={14} />
                </button>
              )}
            </div>

            {/* Action buttons */}
            <button onClick={() => setShowDeriver(true)}
              className="flex items-center gap-2 border border-gray-200 text-gray-600 px-4 py-2.5 rounded-xl text-sm font-medium hover:bg-gray-50 hover:border-primary/40 transition-colors shrink-0">
              <Download size={15} className="text-primary" />
              Dériver
            </button>
            <input ref={mediaInputRef} type="file" accept="audio/*,video/*" className="hidden" onChange={importMedia} />
            <button onClick={() => mediaInputRef.current?.click()} disabled={mediaBusy}
              title="Créer une notice à partir d'un fichier audio ou vidéo"
              className="flex items-center gap-2 border border-gray-200 text-gray-600 px-4 py-2.5 rounded-xl text-sm font-medium hover:bg-gray-50 hover:border-primary/40 transition-colors shrink-0 disabled:opacity-50">
              <Film size={15} className="text-primary" />
              {mediaBusy ? "Import…" : "Importer un média"}
            </button>
            <button onClick={() => createMutation.mutate()}
              className="flex items-center gap-2 bg-primary text-white px-4 py-2.5 rounded-xl text-sm font-medium hover:bg-primary-700 transition-colors shadow-btn shrink-0">
              <Plus size={16} />
              Nouvelle notice
            </button>
          </div>

          {/* Active filter chips */}
          {hasFilters && (
            <div className="flex flex-wrap gap-2 mt-3">
              {typeDoc && (
                <span className="flex items-center gap-1 text-xs bg-primary/10 text-primary px-2 py-1 rounded-full">
                  {TYPE_LABELS[typeDoc]}
                  <button onClick={() => setTypeDoc("")}><X size={10} /></button>
                </span>
              )}
              {Object.entries(activeFilters).map(([k, v]) => (
                <span key={k} className="flex items-center gap-1 text-xs bg-primary/10 text-primary px-2 py-1 rounded-full">
                  {v}
                  <button onClick={() => toggleFilter(k, v)}><X size={10} /></button>
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Global action: see all exemplaires matching current search */}
        {count === 0 && debouncedQ && (
          <div className="mx-6 mt-3">
            <button onClick={() => navigate(`/exemplaires?q=${encodeURIComponent(debouncedQ)}`)}
              className="flex items-center gap-1.5 text-xs text-primary hover:underline">
              <Barcode size={12} /> Voir les exemplaires correspondants
            </button>
          </div>
        )}

        {/* Selection action bar */}
        {count > 0 && (
          <div className="mx-6 mt-4 flex items-center gap-2 bg-primary/5 border border-primary/20 rounded-xl px-4 py-2.5">
            <span className="text-sm text-primary font-medium">{count} sélectionnée{count > 1 ? "s" : ""}</span>
            <div className="h-4 w-px bg-primary/20 mx-1" />
            <button onClick={() => setShowExport(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-gray-600 hover:bg-white border border-transparent hover:border-gray-200 transition-colors">
              <FileDown size={13} className="text-primary" />Exporter
            </button>
            <button onClick={() => { setShowBatch(true); setBatchAction(""); setBatchParams({}) }}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-gray-600 hover:bg-white border border-transparent hover:border-gray-200 transition-colors">
              <Pencil size={13} className="text-primary" />Modifier
            </button>
            {count === 1 && (
              <button onClick={() => { setShowMerge(true); setMergeQuery(""); setMergeResults([]) }}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-gray-600 hover:bg-white border border-transparent hover:border-gray-200 transition-colors">
                <GitMerge size={13} className="text-primary" />Fusionner
              </button>
            )}
            <button onClick={() => navigate(`/exemplaires?notice_ids=${Array.from(selection.ids).join(",")}`)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-gray-600 hover:bg-white border border-transparent hover:border-gray-200 transition-colors">
              <Barcode size={13} className="text-primary" />Voir les exemplaires
            </button>
            <button onClick={() => { setShowMail(true); setMailEmail(""); setMailMsg("") }}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-gray-600 hover:bg-white border border-transparent hover:border-gray-200 transition-colors">
              <Mail size={13} className="text-primary" />Envoyer par courriel
            </button>
            <button onClick={clear} className="ml-auto text-xs text-gray-400 hover:text-gray-600">
              <X size={14} />
            </button>
          </div>
        )}

        {/* Results area */}
        <div className="flex-1 p-6">
          {isLoading ? (
            <div className="text-gray-400 text-sm">Recherche…</div>
          ) : !data ? null : data.hits.length === 0 ? (
            <div className="text-center py-20 text-gray-300">
              <BookOpen size={48} className="mx-auto mb-4 opacity-30" />
              <p className="text-sm">Aucun résultat{q ? ` pour « ${q} »` : ""}</p>
              {hasFilters && <p className="text-xs mt-1">Essayez de supprimer des filtres</p>}
              {semanticData && semanticData.hits.length > 0 && (
                <div className="mt-8 text-left max-w-2xl mx-auto">
                  <div className="flex items-center gap-2 mb-3">
                    <Sparkles size={14} className="text-primary" />
                    <span className="text-sm font-medium text-gray-600">Suggestions sémantiques</span>
                  </div>
                  <div className="space-y-2">
                    {semanticData.hits.map(hit => (
                      <Link key={hit.id} to={`/notices/${hit.id}`}
                        className="block bg-white rounded-xl border border-primary/20 px-4 py-3 hover:border-primary/40 hover:shadow-sm transition-all">
                        <div className="flex items-center justify-between">
                          <div>
                            <p className="font-medium text-gray-800">{hit.titre}</p>
                            {hit.auteur && <p className="text-xs text-gray-500">{hit.auteur}</p>}
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full">{TYPE_LABELS[String(hit.type_doc ?? '')] ?? hit.type_doc}</span>
                            <span className="text-xs text-gray-400">{Math.round(hit.score * 100)}%</span>
                          </div>
                        </div>
                      </Link>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <>
              <p className="text-xs text-gray-400 mb-4">
                {isFetching ? "Mise à jour…" : `${data.total} résultat${data.total > 1 ? "s" : ""}`}
              </p>

              {/* Table layout */}
              <div className="bg-white rounded-xl shadow-card overflow-x-auto">
                <table data-colonnes-reglables className="w-full text-sm table-fixed" style={{ minWidth: colonnes.total }}>
                  <colgroup>
                    {Object.keys(LARGEURS_NOTICES).map(c => <col key={c} style={{ width: colonnes.largeurs[c] }} />)}
                  </colgroup>
                  <thead className="bg-gray-50 border-b border-gray-100">
                    <tr>
                      <th className="pl-2 pr-0 py-3 w-6"></th>
                      <th className="px-2 py-3 w-8">
                        <input
                          type="checkbox"
                          aria-label="Sélectionner toutes les notices de la page"
                          onChange={() => toggleAll(sortedHits.map((h: Record<string, unknown>) => Number(h.id)))}
                          className="rounded"
                        />
                      </th>
                      <th className="relative px-2 py-3"><span className="sr-only">Couverture</span><PoigneeColonne colonne="couverture" libelle="couverture" largeur={colonnes.largeurs.couverture} regler={colonnes.regler} reinitialiser={colonnes.reinitialiser} /></th>
                      <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggleSort} className="text-xs font-semibold text-gray-500 uppercase tracking-wide"><PoigneeColonne colonne="titre" libelle="titre" largeur={colonnes.largeurs.titre} regler={colonnes.regler} reinitialiser={colonnes.reinitialiser} /></SortHeader>
                      <SortHeader label="Auteur" sortKey="auteur" sort={sort} onSort={toggleSort} className="text-xs font-semibold text-gray-500 uppercase tracking-wide"><PoigneeColonne colonne="auteur" libelle="auteur" largeur={colonnes.largeurs.auteur} regler={colonnes.regler} reinitialiser={colonnes.reinitialiser} /></SortHeader>
                      <SortHeader label="Type" sortKey="type_doc" sort={sort} onSort={toggleSort} className="text-xs font-semibold text-gray-500 uppercase tracking-wide"><PoigneeColonne colonne="type" libelle="type" largeur={colonnes.largeurs.type} regler={colonnes.regler} reinitialiser={colonnes.reinitialiser} /></SortHeader>
                      <th className="relative text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wide">Statut<PoigneeColonne colonne="statut" libelle="statut" largeur={colonnes.largeurs.statut} regler={colonnes.regler} reinitialiser={colonnes.reinitialiser} /></th>
                      <th className="px-4 py-3"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-50">
                    {sortedHits.map((hit: Record<string, unknown>) => {
                      const id = Number(hit.id)
                      const formatted = (hit as Record<string, Record<string, string>>)._formatted
                      const isbdOpen = expandedIsbd[id] !== undefined
                      return (
                        <Fragment key={id}>
                        <tr className={clsx("hover:bg-gray-50 transition-colors cursor-pointer", isSelected(id) && "bg-primary/5")} onClick={() => navigate(`/notices/${id}`)}>
                          <td className="pl-2 pr-0 py-3 w-6" onClick={e => e.stopPropagation()}>
                            <button onClick={() => toggleIsbd(id)} className="text-gray-300 hover:text-primary transition-colors" title="ISBD">
                              {isbdLoading[id] ? (
                                <span className="block w-3 h-3 border-2 border-primary/30 border-t-primary rounded-full animate-spin" />
                              ) : isbdOpen ? (
                                <ChevronDown size={14} />
                              ) : (
                                <ChevronRight size={14} />
                              )}
                            </button>
                          </td>
                          <td className="px-2 py-3 w-8">
                            <input type="checkbox" checked={isSelected(id)} onChange={() => toggleSel(id)} onClick={e => e.stopPropagation()} className="rounded"
                              aria-label={`Sélectionner « ${String(hit.titre ?? `notice ${id}`)} »`} />
                          </td>
                          <td className="px-2 py-2">
                            <BookCover isbn={hit.isbn ? String(hit.isbn) : null} size="S" className="w-9 h-[52px] max-w-none" />
                          </td>
                          <td className="px-4 py-3 font-medium text-gray-900 break-words">
                            <Link to={`/notices/${id}`} className="hover:text-primary transition-colors">
                              <span dangerouslySetInnerHTML={{ __html: sanitizeHighlight(String(formatted?.titre ?? hit.titre ?? "Sans titre")) }} />
                            </Link>
                            {hit.par_phonetique ? <span className="ml-2 text-[10px] font-normal text-purple-700 bg-purple-50 rounded-full px-2 py-0.5" title="Trouvée par le son des mots">Orthographe voisine</span> : null}
                            {etatsTitres?.[String(id)]?.en_commande > 0 && <span className="ml-2 text-[10px] font-normal text-blue-700 bg-blue-50 rounded-full px-2 py-0.5">En commande : {etatsTitres?.[String(id)]?.en_commande}</span>}
                            {etatsTitres?.[String(id)]?.suggestions > 0 && <span className="ml-2 text-[10px] font-normal text-amber-700 bg-amber-50 rounded-full px-2 py-0.5">Suggéré</span>}
                          </td>
                          <td className="px-4 py-3 text-gray-600 break-words">
                            {hit.auteur ? (
                              <span dangerouslySetInnerHTML={{ __html: sanitizeHighlight(String(formatted?.auteur ?? hit.auteur)) }} />
                            ) : ""}
                          </td>
                          <td className="px-4 py-3">
                            <span className="bg-blue-50 text-blue-700 text-xs px-2 py-0.5 rounded-full">{TYPE_LABELS[String(hit.type_doc ?? "")] ?? String(hit.type_doc ?? "")}</span>
                          </td>
                          <td className="px-4 py-3">
                            {!!hit.statut && (
                              <span className={`text-xs px-2 py-0.5 rounded-full ${
                                hit.statut === "valide" ? "bg-green-50 text-green-700" : "bg-amber-50 text-amber-700"
                              }`}>{String(hit.statut)}</span>
                            )}
                          </td>
                          <td className="px-4 py-3" onClick={e => e.stopPropagation()}>
                            <div className="flex items-center gap-2 justify-end">
                              <button onClick={() => showUnimarc(hit)} className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary" title="UNIMARC brut">
                                <Code2 size={14} />
                              </button>
                              <RowMenu type="notice" id={id} label={String(hit.titre || `#${id}`)} />
                              <button type="button" onClick={e => { e.stopPropagation(); setReserverNotice({ id: Number(id), titre: String(hit.titre ?? '') }) }}
                                aria-label={`Réserver ${hit.titre ?? ''}`} title="Réserver ce titre" data-testid="reserver-notice"
                                className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary"><BookmarkPlus size={14} /></button>
                              <Link to={`/notices/${id}`} className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary"
                                aria-label={`Modifier « ${String(hit.titre ?? `notice ${id}`)} »`}>
                                <Edit size={14} />
                              </Link>
                              <button onClick={async () => { if (await demander("Supprimer cette notice ?", "Supprimer")) deleteMutation.mutate(id) }}
                                aria-label={`Supprimer « ${String(hit.titre ?? `notice ${id}`)} »`}
                                className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500">
                                <Trash2 size={14} />
                              </button>
                            </div>
                          </td>
                        </tr>
                        {isbdOpen && (
                          <tr className="bg-gray-50/80">
                            <td colSpan={8} className="px-4 py-3">
                              <div className="ml-12 font-serif text-sm leading-relaxed text-gray-700 whitespace-pre-wrap">
                                {expandedIsbd[id] || <span className="text-gray-400 italic">Aucune donnee ISBD</span>}
                              </div>
                            </td>
                          </tr>
                        )}
                        </Fragment>
                      )
                    })}
                  </tbody>
                </table>
              </div>

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="flex items-center justify-center gap-2 mt-8">
                  <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1}
                    className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg disabled:opacity-40 hover:border-primary hover:text-primary">
                    ← Précédent
                  </button>
                  <span className="text-sm text-gray-500">Page {page} / {totalPages}</span>
                  <button onClick={() => setPage(p => Math.min(totalPages, p + 1))} disabled={page === totalPages}
                    className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg disabled:opacity-40 hover:border-primary hover:text-primary">
                    Suivant →
                  </button>
                </div>
              )}

              {/* Semantic suggestions when few results */}
              {semanticData && semanticData.hits.length > 0 && (
                <div className="mt-6 border-t pt-6">
                  <div className="flex items-center gap-2 mb-3">
                    <Sparkles size={14} className="text-primary" />
                    <span className="text-sm font-medium text-gray-600">Suggestions sémantiques</span>
                  </div>
                  <div className="space-y-2">
                    {semanticData.hits.filter(h => !hits.some(r => r.id === h.id)).map(hit => (
                      <Link key={hit.id} to={`/notices/${hit.id}`}
                        className="block bg-white rounded-xl border border-primary/20 px-4 py-3 hover:border-primary/40 hover:shadow-sm transition-all">
                        <div className="flex items-center justify-between">
                          <div>
                            <p className="font-medium text-gray-800">{hit.titre}</p>
                            {hit.auteur && <p className="text-xs text-gray-500">{hit.auteur}</p>}
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full">{TYPE_LABELS[String(hit.type_doc ?? '')] ?? hit.type_doc}</span>
                            <span className="text-xs text-gray-400">{Math.round(hit.score * 100)}%</span>
                          </div>
                        </div>
                      </Link>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {/* ============ Dialogs ============ */}

      {/* UNIMARC viewer */}
      <UnimarcRawModal notice={unimarcNotice} onClose={() => setUnimarcNotice(null)} />

      {/* Export dialog */}
      {showExport && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className={clsx("bg-white rounded-2xl shadow-2xl w-full p-6 space-y-4", exportFormat === "csv" ? "max-w-2xl" : "max-w-md")}>
            <h2 className="font-semibold text-gray-900">Exporter {count} notice{count > 1 ? "s" : ""}</h2>
            <div className="space-y-2">
              {EXPORT_FORMATS.map(f => (
                <label key={f.value} className={clsx("flex items-center gap-3 p-3 rounded-xl border cursor-pointer transition-colors",
                  exportFormat === f.value ? "border-primary bg-primary/5" : "border-gray-200 hover:border-gray-300")}>
                  <input type="radio" checked={exportFormat === f.value} onChange={() => setExportFormat(f.value)} className="text-primary" />
                  <span className="text-sm font-medium text-gray-800">{f.label}</span>
                </label>
              ))}
            </div>
            {/* Inline CSV field selection */}
            {exportFormat === "csv" && (
              <div className="space-y-3 border-t pt-3">
                <div>
                  <p className="text-xs font-semibold text-gray-600 mb-2">Champs bibliographiques</p>
                  <div className="flex flex-wrap gap-1.5">
                    {CSV_NOTICE_PRESETS.map(f => (
                      <button key={f.key} onClick={() => toggleCsvNotice(f.key)}
                        className={clsx("px-2.5 py-1 rounded-md text-xs font-medium transition-colors border",
                          csvNoticeFields.has(f.key) ? "bg-primary/10 text-primary border-primary/20" : "bg-gray-50 text-gray-500 border-gray-200 hover:bg-gray-100")}>
                        {f.label}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="text-xs font-semibold text-gray-600 mb-2">Champs exemplaire <span className="font-normal text-gray-400">(1 ligne / exemplaire)</span></p>
                  <div className="flex flex-wrap gap-1.5">
                    {CSV_EXEMPLAIRE_PRESETS.map(f => (
                      <button key={f.key} onClick={() => toggleCsvExemplaire(f.key)}
                        className={clsx("px-2.5 py-1 rounded-md text-xs font-medium transition-colors border",
                          csvExemplaireFields.has(f.key) ? "bg-primary/10 text-primary border-primary/20" : "bg-gray-50 text-gray-500 border-gray-200 hover:bg-gray-100")}>
                        {f.label}
                      </button>
                    ))}
                  </div>
                </div>
                <p className="text-xs text-gray-400">Pour plus d'options, utilisez la page Exports complete.</p>
              </div>
            )}
            <div className="flex gap-2 pt-1">
              <button onClick={doExport} disabled={csvExporting || (exportFormat === "csv" && csvNoticeFields.size === 0 && csvExemplaireFields.size === 0)}
                className={clsx("flex-1 py-2 rounded-lg text-sm font-medium", csvExporting || (exportFormat === "csv" && csvNoticeFields.size === 0 && csvExemplaireFields.size === 0)
                  ? "bg-gray-200 text-gray-400 cursor-not-allowed" : "bg-primary text-white hover:bg-primary/90")}>
                <FileDown size={14} className="inline mr-1.5" />{csvExporting ? "Export..." : "Télécharger"}
              </button>
              <button onClick={() => setShowExport(false)} className="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200">
                Annuler
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Batch edit dialog */}
      {showBatch && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md p-6 space-y-4">
            <h2 className="font-semibold text-gray-900">Modifier {count} notice{count > 1 ? "s" : ""}</h2>
            <div>
              <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Action</label>
              <select id={`${uid}-1`} value={batchAction} onChange={e => { setBatchAction(e.target.value); setBatchParams({}) }}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
                <option value="">Choisir</option>
                {BATCH_ACTIONS.map(a => <option key={a.value} value={a.value}>{a.label}</option>)}
              </select>
            </div>
            {batchAction === "set_statut" && (
              <div>
                <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Statut</label>
                <select id={`${uid}-2`} value={batchParams.valeur ?? ""} onChange={e => setBatchParams({ valeur: e.target.value })}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
                  <option value="">Choisir</option>
                  <option value="en_cours">En cours</option>
                  <option value="valide">Validée</option>
                </select>
              </div>
            )}
            {batchAction === "set_type_doc" && (
              <div>
                <label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Type</label>
                <select id={`${uid}-3`} value={batchParams.valeur ?? ""} onChange={e => setBatchParams({ valeur: e.target.value })}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary">
                  <option value="">Choisir</option>
                  {["monographie", "periodique", "dvd", "numerique", "manuscrit", "carte"].map(t => <option key={t} value={t}>{t}</option>)}
                </select>
              </div>
            )}
            {batchAction === "set_zone" && (
              <div className="space-y-2">
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor={`${uid}-4`} className="text-xs text-gray-500 mb-1 block">Code zone (ex: 210)</label>
                    <input id={`${uid}-4`} value={batchParams.zone ?? ""} onChange={e => setBatchParams(p => ({ ...p, zone: e.target.value }))}
                      className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm font-mono focus:outline-none focus:border-primary" />
                  </div>
                  <div>
                    <label htmlFor={`${uid}-5`} className="text-xs text-gray-500 mb-1 block">Sous-zone (ex: c)</label>
                    <input id={`${uid}-5`} value={batchParams.sous_zone ?? ""} onChange={e => setBatchParams(p => ({ ...p, sous_zone: e.target.value }))}
                      className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm font-mono focus:outline-none focus:border-primary" />
                  </div>
                </div>
                <div>
                  <label htmlFor={`${uid}-6`} className="text-xs text-gray-500 mb-1 block">Nouvelle valeur</label>
                  <input id={`${uid}-6`} value={batchParams.valeur ?? ""} onChange={e => setBatchParams(p => ({ ...p, valeur: e.target.value }))}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
                </div>
              </div>
            )}
            {batchAction === "supprimer" && (
              <p className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">
                Supprimer définitivement {count} notice{count > 1 ? "s" : ""} ?
              </p>
            )}
            <div className="flex gap-2 pt-1">
              <button
                onClick={() => batchMut.mutate()}
                disabled={!batchAction || batchMut.isPending}
                className={clsx("flex-1 py-2 rounded-lg text-sm font-medium",
                  batchAction === "supprimer" ? "bg-red-600 text-white hover:bg-red-700" : "bg-primary text-white hover:bg-primary/90",
                  "disabled:opacity-40")}>
                {batchMut.isPending ? "En cours…" : "Appliquer"}
              </button>
              <button onClick={() => setShowBatch(false)} className="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200">
                Annuler
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Merge dialog */}
      {showMerge && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg p-6 space-y-4">
            <h2 className="font-semibold text-gray-900 flex items-center gap-2">
              <GitMerge size={16} className="text-primary" />Fusionner {count} notice{count > 1 ? 's' : ''} sélectionnée{count > 1 ? 's' : ''} dans…
            </h2>
            <p className="text-xs text-gray-500">Les exemplaires, les réservations et les zones manquantes des notices sélectionnées sont transférés vers la notice cible (plusieurs notices peuvent être fusionnées en une seule opération). Les notices source sont ensuite supprimées.</p>
            <div className="relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                value={mergeQuery}
                onChange={e => searchMerge(e.target.value)}
                placeholder="Rechercher la notice cible…"
                className="w-full pl-8 pr-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:border-primary"
              />
            </div>
            {mergeResults.length > 0 && !mergeTarget && (
              <div className="border border-gray-100 rounded-xl overflow-hidden divide-y divide-gray-50">
                {mergeResults.map(n => (
                  <button key={n.id} onClick={() => setMergeTarget(n)}
                    className="w-full text-left px-4 py-2.5 hover:bg-primary/5 transition-colors">
                    <p className="text-sm font-medium text-gray-800">{n.titre || `#${n.id}`}</p>
                    <p className="text-xs text-gray-400">{n.auteur_nom ?? ""} {n.isbn ? `· ${n.isbn}` : ""}</p>
                  </button>
                ))}
              </div>
            )}
            {mergeTarget && (
              <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3">
                <p className="text-sm font-medium text-amber-800">Cible : {mergeTarget.titre || `#${mergeTarget.id}`}</p>
                <p className="text-xs text-amber-600 mt-0.5">{mergeTarget.auteur_nom ?? ""} {mergeTarget.isbn ? `· ${mergeTarget.isbn}` : ""}</p>
                <button onClick={() => setMergeTarget(null)} className="text-xs text-amber-500 underline mt-1">Changer</button>
              </div>
            )}
            <div className="flex gap-2 pt-1">
              <button
                onClick={() => mergeMut.mutate()}
                disabled={!mergeTarget || mergeMut.isPending}
                className="flex-1 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
                {mergeMut.isPending ? "Fusion…" : "Confirmer la fusion"}
              </button>
              <button onClick={() => { setShowMerge(false); setMergeTarget(null) }}
                className="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200">
                Annuler
              </button>
            </div>
          </div>
        </div>
      )}

      {showMail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md p-6">
            <h3 className="text-sm font-semibold text-gray-800 mb-1 flex items-center gap-2">
              <Mail size={16} className="text-primary" />Envoyer {count} notice{count > 1 ? "s" : ""} par courriel
            </h3>
            <p className="text-xs text-gray-500 mb-4">Titre, auteur et lien sont joints au message.</p>
            <input type="email" value={mailEmail} onChange={e => setMailEmail(e.target.value)}
              placeholder="Adresse du destinataire"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm mb-2 focus:outline-none focus:border-primary" />
            <textarea value={mailMsg} onChange={e => setMailMsg(e.target.value)} rows={3}
              placeholder="Message (facultatif)"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm mb-2 focus:outline-none focus:border-primary" />
            {mailMut.isError && (
              <p className="text-xs text-red-600 mb-2">{(mailMut.error as any)?.response?.data?.detail || "Échec de l'envoi."}</p>
            )}
            <div className="flex gap-2">
              <button onClick={() => mailMut.mutate()} disabled={!mailEmail.trim() || mailMut.isPending}
                className="flex-1 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
                {mailMut.isPending ? "Envoi…" : "Envoyer"}
              </button>
              <button onClick={() => setShowMail(false)}
                className="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200">Annuler</button>
            </div>
          </div>
        </div>
      )}

      <PanierBar typeEntite="notice" />

      {showDeriver && (
        <DeriverDialog
          mode="notice"
          onImport={(noticeId) => {
            setShowDeriver(false)
            qc.invalidateQueries({ queryKey: ["search"] })
            navigate(`/notices/${noticeId}`, { state: { fromDerive: true } })
          }}
          onClose={() => setShowDeriver(false)}
        />
      )}
      {reserverNotice && <ReservationRapide noticeId={reserverNotice.id} titre={reserverNotice.titre} onClose={() => setReserverNotice(null)} />}
    </div>
  )
}
