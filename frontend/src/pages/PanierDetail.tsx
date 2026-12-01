import { useState, useRef, useId } from "react"
import { demander, notifier } from '../lib/dialogue'
import TraitementsRecurrents from '../components/TraitementsRecurrents'
import { useParams, useNavigate, Link } from "react-router-dom"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import axios from "axios"
import { ChevronLeft, Trash2, Play, ShoppingBasket, X, AlertTriangle, Printer, PenLine, Upload, ClipboardPaste, ScanBarcode, RotateCcw, Download, Check, Minus, ArrowUpRight, ArrowDownLeft, Search, RefreshCw, History } from "lucide-react"
import { clsx } from "clsx"
import SortHeader from "../components/SortHeader"
import { useSort } from "../hooks/useSort"
import { dateHeureFr } from "../lib/format"
import { useStatutsExemplaire, useValeursExemplaire } from '../hooks/useStatutsExemplaire'

// ── Formulaires d'action selon type ──────────────────────────────────────────

function ActionForm({ type, onSubmit }: { type: string; onSubmit: (a: string, p: object) => void }) {
  const uid = useId()
  const [action, setAction] = useState("")
  const [params, setParams] = useState<Record<string, string>>({})

  const { data: sitesData } = useQuery({
    queryKey: ["sites"],
    queryFn: () => axios.get("/api/sites").then(r => r.data),
    enabled: type === "exemplaire",
  })
  const sites: { id: number; nom: string }[] = sitesData ?? []
  const { actifs: statutsActifs } = useStatutsExemplaire()
  const codesGestion = useValeursExemplaire('gestion').filter(v => v.actif)

  const ACTIONS: Record<string, { label: string; fields: {key: string; label: string; type?: string; options?: string[]; libelles?: Record<string, string>; site?: boolean}[] }[]> = {
    notice: [
      { label: "Changer le statut", fields: [{ key: "valeur", label: "Statut", options: ["en_cours","valide"] }] },
      { label: "Changer le type", fields: [{ key: "valeur", label: "Type", options: ["monographie","periodique","dvd","numerique","manuscrit","carte"] }] },
      { label: "Modifier une zone", fields: [
        { key: "zone", label: "Code zone (ex: 210)" },
        { key: "sous_zone", label: "Sous-zone (ex: c)" },
        { key: "valeur", label: "Nouvelle valeur" },
      ]},
      { label: "Supprimer toutes les notices", fields: [] },
    ],
    usager: [
      { label: "Changer le statut", fields: [{ key: "valeur", label: "Statut", options: ["actif","inactif","en_attente"] }] },
      { label: "Prolonger l'abonnement", fields: [{ key: "jours", label: "Nombre de jours", type: "number" }] },
      { label: "Suspendre", fields: [
        { key: "jours", label: "Durée (jours)", type: "number" },
        { key: "motif", label: "Motif" },
      ]},
    ],
    exemplaire: [
      { label: "Changer le statut", fields: [{ key: "valeur", label: "Statut", options: statutsActifs.map(v => v.code), libelles: Object.fromEntries(statutsActifs.map(v => [v.code, v.libelle])) }] },
      { label: "Changer le code de gestion", fields: [{ key: "valeur", label: "Code de gestion", options: codesGestion.map(v => v.code), libelles: Object.fromEntries(codesGestion.map(v => [v.code, v.libelle])) }] },
      { label: "Changer la bibliothèque (site)", fields: [{ key: "site_id", label: "Bibliothèque", site: true }, { key: "motif", label: "Motif (optionnel)" }] },
      { label: "Changer la localisation", fields: [{ key: "valeur", label: "Localisation" }, { key: "motif", label: "Motif (optionnel)" }] },
      { label: "Changer la section", fields: [{ key: "valeur", label: "Section" }, { key: "motif", label: "Motif (optionnel)" }] },
      { label: "Changer le type de document", fields: [{ key: "valeur", label: "Type", options: ["monographie","periodique","dvd","numerique","manuscrit","carte"] }] },
      { label: "Rendre prêtable", fields: [] },
      { label: "Rendre non prêtable", fields: [] },
      { label: "Rendre réservable", fields: [] },
      { label: "Rendre non réservable", fields: [] },
      { label: "Activer le fonds flottant", fields: [] },
      { label: "Désactiver le fonds flottant", fields: [] },
      { label: "Désherber (statut)", fields: [] },
      { label: "Désherber + supprimer", fields: [] },
      { label: "Supprimer les exemplaires", fields: [] },
    ],
    autorite: [
      { label: "Changer le statut", fields: [{ key: "valeur", label: "Statut", options: ["validee","provisoire","supprimee"] }] },
      { label: "Fusionner vers une autorité", fields: [{ key: "cible_id", label: "ID autorité cible", type: "number" }] },
    ],
  }

  const ACTION_KEYS: Record<string, Record<string, string>> = {
    notice: { "Changer le statut": "set_statut", "Changer le type": "set_type_doc", "Modifier une zone": "set_zone", "Supprimer toutes les notices": "supprimer" },
    usager: { "Changer le statut": "set_statut", "Prolonger l'abonnement": "prolonger_abonnement", "Suspendre": "suspendre" },
    exemplaire: { "Changer le statut": "set_statut", "Changer le code de gestion": "set_code_gestion", "Changer la bibliothèque (site)": "set_site", "Changer la localisation": "set_localisation", "Changer la section": "set_section", "Changer le type de document": "set_type_doc", "Rendre prêtable": "set_pret_possible", "Rendre non prêtable": "set_pret_possible", "Rendre réservable": "set_reservable", "Rendre non réservable": "set_reservable", "Activer le fonds flottant": "set_flottant", "Désactiver le fonds flottant": "set_flottant", "Désherber (statut)": "desherber", "Désherber + supprimer": "desherber_complet", "Supprimer les exemplaires": "supprimer" },
    autorite: { "Changer le statut": "set_statut", "Fusionner vers une autorité": "fusionner" },
  }

  const actions = ACTIONS[type] ?? []
  const selected = actions.find(a => a.label === action)

  return (
    <div className="space-y-3">
      <select value={action} onChange={e => { setAction(e.target.value); setParams({}) }}
        className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary">
        <option value="">Choisir une action</option>
        {actions.map(a => <option key={a.label} value={a.label}>{a.label}</option>)}
      </select>

      {selected && selected.fields.map(f => (
        <div key={f.key}>
          <label htmlFor={`${uid}-${f.key}`} className="block text-xs text-gray-500 mb-1">{f.label}</label>
          {f.site ? (
            <select id={`${uid}-${f.key}`} value={params[f.key] ?? ""} onChange={e => setParams(p => ({ ...p, [f.key]: e.target.value }))}
              className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary">
              <option value="">Choisir une bibliothèque</option>
              {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select>
          ) : f.options ? (
            <select id={`${uid}-${f.key}`} value={params[f.key] ?? ""} onChange={e => setParams(p => ({ ...p, [f.key]: e.target.value }))}
              className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary">
              <option value="">Choisir</option>
              {f.options.map(o => <option key={o} value={o}>{f.libelles?.[o] ?? o}</option>)}
            </select>
          ) : (
            <input id={`${uid}-${f.key}`} type={f.type ?? "text"} value={params[f.key] ?? ""}
              onChange={e => setParams(p => ({ ...p, [f.key]: e.target.value }))}
              className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary" />
          )}
        </div>
      ))}

      {action && (
        <button
          onClick={() => {
            let finalParams: Record<string, string | number | boolean> = { ...params }
            if (action === "Rendre prêtable") finalParams = { ...finalParams, valeur: true }
            if (action === "Rendre non prêtable") finalParams = { ...finalParams, valeur: false }
            if (action === "Rendre réservable") finalParams = { ...finalParams, valeur: true }
            if (action === "Rendre non réservable") finalParams = { ...finalParams, valeur: false }
            if (action === "Activer le fonds flottant") finalParams = { ...finalParams, flottant: true }
            if (action === "Désactiver le fonds flottant") finalParams = { ...finalParams, flottant: false }
            if (action === "Changer la bibliothèque (site)") finalParams = { ...finalParams, site_id: Number(params.site_id) }
            onSubmit(ACTION_KEYS[type]?.[action] ?? action, finalParams)
          }}
          className="w-full flex items-center justify-center gap-2 bg-primary text-white py-2.5 rounded-lg text-sm font-medium hover:bg-primary/90">
          <Play size={14} /> Exécuter sur tous les éléments
        </button>
      )}
    </div>
  )
}

// ── Import section ───────────────────────────────────────────────────────────

function ImportSection({ panierId, type, onDone }: { panierId: string; type: string; onDone: () => void }) {
  const [mode, setMode] = useState<"" | "file" | "paste">("")
  const [pasteText, setPasteText] = useState("")
  const [importResult, setImportResult] = useState<{ added: number; not_found: string[]; duplicates: number } | null>(null)
  const [loading, setLoading] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const canImport = type === "exemplaire" || type === "notice"
  if (!canImport) return null

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setLoading(true)
    try {
      const fd = new FormData()
      fd.append("file", file)
      const res = await axios.post(`/api/paniers/${panierId}/import-txt`, fd)
      setImportResult(res.data)
      onDone()
    } catch {
      setImportResult(null)
    } finally {
      setLoading(false)
      if (fileRef.current) fileRef.current.value = ""
    }
  }

  const handlePaste = async () => {
    const barcodes = pasteText.split("\n").map(l => l.trim()).filter(Boolean)
    if (!barcodes.length) return
    setLoading(true)
    try {
      const res = await axios.post(`/api/paniers/${panierId}/import-barcodes`, { barcodes })
      setImportResult(res.data)
      setPasteText("")
      onDone()
    } catch {
      setImportResult(null)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mt-6 pt-4 border-t border-gray-100">
      <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Importer des codes-barres</h3>

      <div className="flex gap-2 mb-3">
        <button onClick={() => { setMode(mode === "file" ? "" : "file"); setImportResult(null) }}
          className={clsx("flex-1 flex items-center gap-1.5 border text-xs py-2 px-2 rounded-lg hover:bg-gray-50",
            mode === "file" ? "border-primary text-primary" : "border-gray-200 text-gray-600")}>
          <Upload size={13} /> Fichier .txt
        </button>
        <button onClick={() => { setMode(mode === "paste" ? "" : "paste"); setImportResult(null) }}
          className={clsx("flex-1 flex items-center gap-1.5 border text-xs py-2 px-2 rounded-lg hover:bg-gray-50",
            mode === "paste" ? "border-primary text-primary" : "border-gray-200 text-gray-600")}>
          <ClipboardPaste size={13} /> Coller
        </button>
      </div>

      {mode === "file" && (
        <div>
          <input ref={fileRef} type="file" accept=".txt,.csv" onChange={handleFile}
            className="w-full text-xs text-gray-500 file:mr-2 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:bg-primary/10 file:text-primary" />
          <p className="text-[10px] text-gray-400 mt-1">Un code-barres par ligne</p>
        </div>
      )}

      {mode === "paste" && (
        <div className="space-y-2">
          <textarea value={pasteText} onChange={e => setPasteText(e.target.value)}
            placeholder="Coller les codes-barres (un par ligne)..."
            rows={5}
            className="w-full text-xs border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary resize-none font-mono" />
          <button onClick={handlePaste} disabled={loading || !pasteText.trim()}
            className="w-full flex items-center justify-center gap-2 bg-primary text-white py-2 rounded-lg text-xs font-medium hover:bg-primary/90 disabled:opacity-50">
            {loading ? "Import..." : "Importer"}
          </button>
        </div>
      )}

      {importResult && (
        <div className="mt-3 bg-gray-50 rounded-lg p-3 text-xs space-y-1">
          <p className="text-green-700 font-medium">{importResult.added} ajouté{importResult.added !== 1 ? "s" : ""}</p>
          {importResult.duplicates > 0 && (
            <p className="text-gray-500">{importResult.duplicates} doublon{importResult.duplicates !== 1 ? "s" : ""} ignoré{importResult.duplicates !== 1 ? "s" : ""}</p>
          )}
          {importResult.not_found.length > 0 && (
            <div>
              <p className="text-red-600 font-medium">{importResult.not_found.length} non trouvé{importResult.not_found.length !== 1 ? "s" : ""} :</p>
              <div className="mt-1 max-h-24 overflow-auto font-mono text-gray-500">
                {importResult.not_found.map(bc => <div key={bc}>{bc}</div>)}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// ── Pointage section ─────────────────────────────────────────────────────────

function PointageSection({ panierId, type, onRefresh }: { panierId: string; type: string; onRefresh: () => void }) {
  const [barcode, setBarcode] = useState("")
  const [feedback, setFeedback] = useState<{ ok: boolean; msg: string } | null>(null)
  const [lotResult, setLotResult] = useState<{ pointed: number; not_in_panier: string[]; already_pointed: number } | null>(null)
  const [showLotImport, setShowLotImport] = useState(false)
  const [lotText, setLotText] = useState("")
  const [loading, setLoading] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const qc = useQueryClient()

  const canPoint = type === "exemplaire" || type === "notice"
  if (!canPoint) return null

  const { data: stats, refetch: refetchStats } = useQuery({
    queryKey: ["pointage-stats", panierId],
    queryFn: () => axios.get(`/api/paniers/${panierId}/pointage-stats`).then(r => r.data),
  })

  const handleScan = async () => {
    const bc = barcode.trim()
    if (!bc) return
    try {
      const res = await axios.post(`/api/paniers/${panierId}/pointer`, { code_barres: bc })
      const d = res.data
      if (d.found) {
        setFeedback({ ok: true, msg: d.already_pointed ? `Déjà pointé : ${d.titre}` : `Pointé : ${d.titre}` })
      } else {
        setFeedback({ ok: false, msg: d.message || "Non trouvé dans le panier" })
      }
      onRefresh()
      refetchStats()
    } catch {
      setFeedback({ ok: false, msg: "Erreur de communication" })
    }
    setBarcode("")
    setTimeout(() => inputRef.current?.focus(), 50)
  }

  const handleLotFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setLoading(true)
    try {
      const text = await file.text()
      const barcodes = text.split("\n").map(l => l.trim()).filter(Boolean)
      const res = await axios.post(`/api/paniers/${panierId}/pointer-lot`, { barcodes })
      setLotResult(res.data)
      onRefresh()
      refetchStats()
    } catch {
      setLotResult(null)
    } finally {
      setLoading(false)
      if (fileRef.current) fileRef.current.value = ""
    }
  }

  const handleLotPaste = async () => {
    const barcodes = lotText.split("\n").map(l => l.trim()).filter(Boolean)
    if (!barcodes.length) return
    setLoading(true)
    try {
      const res = await axios.post(`/api/paniers/${panierId}/pointer-lot`, { barcodes })
      setLotResult(res.data)
      setLotText("")
      onRefresh()
      refetchStats()
    } catch {
      setLotResult(null)
    } finally {
      setLoading(false)
    }
  }

  const handleDepointer = async () => {
    if (!await demander("Réinitialiser tout le pointage ?", 'Réinitialiser')) return
    await axios.post(`/api/paniers/${panierId}/depointer`)
    onRefresh()
    refetchStats()
    setFeedback(null)
    setLotResult(null)
  }

  const percent = stats?.percent ?? 0

  return (
    <div className="mt-6 pt-4 border-t border-gray-100">
      <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Pointage</h3>

      {/* Progress bar */}
      {stats && stats.total > 0 && (
        <div className="mb-3">
          <div className="flex justify-between text-[10px] text-gray-500 mb-1">
            <span>{stats.pointe}/{stats.total} pointé{stats.pointe !== 1 ? "s" : ""}</span>
            <span>{percent}%</span>
          </div>
          <div className="w-full bg-gray-100 rounded-full h-2">
            <div className="bg-green-500 h-2 rounded-full transition-all duration-300"
              style={{ width: `${percent}%` }} />
          </div>
          {stats.manquant > 0 && (
            <p className="text-[10px] text-amber-600 mt-1">{stats.manquant} manquant{stats.manquant !== 1 ? "s" : ""}</p>
          )}
        </div>
      )}

      {/* Scanner input */}
      <div className="relative mb-2">
        <ScanBarcode size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
        <input ref={inputRef} value={barcode} onChange={e => setBarcode(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter") handleScan() }}
          placeholder="Scanner un code-barres..."
          className="w-full text-sm border border-gray-200 rounded-lg pl-9 pr-3 py-2 focus:outline-none focus:border-primary font-mono" />
      </div>

      {feedback && (
        <div className={clsx("text-xs px-3 py-2 rounded-lg mb-2",
          feedback.ok ? "bg-green-50 text-green-700" : "bg-red-50 text-red-600")}>
          {feedback.ok ? "\u2713" : "\u2717"} {feedback.msg}
        </div>
      )}

      {/* Lot import */}
      <button onClick={() => { setShowLotImport(!showLotImport); setLotResult(null) }}
        className="w-full flex items-center gap-1.5 border border-gray-200 text-gray-600 py-1.5 px-3 rounded-lg text-xs hover:bg-gray-50 mb-2">
        <Upload size={12} /> Pointage en lot
      </button>

      {showLotImport && (
        <div className="space-y-2 mb-2">
          <input ref={fileRef} type="file" accept=".txt,.csv" onChange={handleLotFile}
            className="w-full text-xs text-gray-500 file:mr-2 file:py-1 file:px-2 file:rounded-lg file:border-0 file:text-xs file:bg-primary/10 file:text-primary" />
          <textarea value={lotText} onChange={e => setLotText(e.target.value)}
            placeholder="Ou coller des codes-barres..."
            rows={3}
            className="w-full text-xs border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary resize-none font-mono" />
          {lotText.trim() && (
            <button onClick={handleLotPaste} disabled={loading}
              className="w-full flex items-center justify-center gap-2 bg-primary text-white py-1.5 rounded-lg text-xs font-medium hover:bg-primary/90 disabled:opacity-50">
              {loading ? "En cours..." : "Pointer en lot"}
            </button>
          )}
        </div>
      )}

      {lotResult && (
        <div className="bg-gray-50 rounded-lg p-3 text-xs space-y-1 mb-2">
          <p className="text-green-700 font-medium">{lotResult.pointed} pointé{lotResult.pointed !== 1 ? "s" : ""}</p>
          {lotResult.already_pointed > 0 && (
            <p className="text-gray-500">{lotResult.already_pointed} déjà pointé{lotResult.already_pointed !== 1 ? "s" : ""}</p>
          )}
          {lotResult.not_in_panier.length > 0 && (
            <div>
              <p className="text-red-600 font-medium">{lotResult.not_in_panier.length} absent{lotResult.not_in_panier.length !== 1 ? "s" : ""} du panier :</p>
              <div className="mt-1 max-h-24 overflow-auto font-mono text-gray-500">
                {lotResult.not_in_panier.map(bc => <div key={bc}>{bc}</div>)}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Depointer + Export */}
      <div className="flex gap-2">
        <button onClick={handleDepointer}
          className="flex-1 flex items-center justify-center gap-1 border border-gray-200 text-gray-500 py-1.5 rounded-lg text-xs hover:bg-gray-50">
          <RotateCcw size={11} /> RAZ
        </button>
        <button onClick={() => {
          // Export missing items as CSV
          axios.get(`/api/paniers/${panierId}/items`).then(r => {
            const missing = (r.data.items || []).filter((i: any) => !i.pointe)
            if (!missing.length) { notifier("Aucun manquant.", 'info'); return }
            const headers = Object.keys(missing[0]).join(";")
            const rows = missing.map((i: any) => Object.values(i).join(";"))
            const csv = [headers, ...rows].join("\n")
            const blob = new Blob([csv], { type: "text/csv;charset=utf-8" })
            const a = document.createElement("a")
            a.href = URL.createObjectURL(blob)
            a.download = `manquants_panier_${panierId}.csv`
            a.click()
          })
        }}
          className="flex-1 flex items-center justify-center gap-1 border border-gray-200 text-gray-500 py-1.5 rounded-lg text-xs hover:bg-gray-50">
          <Download size={11} /> Manquants
        </button>
      </div>
    </div>
  )
}

// ── Circulation depuis panier ────────────────────────────────────────────────

interface UsagerResult { id: number; nom: string; prenom?: string; numero: string }
interface CircResult { code_barres: string; ok: boolean; titre?: string; date_retour_prevue?: string; erreur?: string; retard_jours?: number }

function CirculationPanierSection({ panierId, itemCount }: { panierId: number; itemCount: number }) {
  const [showPret, setShowPret] = useState(false)
  const [showRetour, setShowRetour] = useState(false)
  const [usagerQ, setUsagerQ] = useState("")
  const [usagers, setUsagers] = useState<UsagerResult[]>([])
  const [usager, setUsager] = useState<UsagerResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [results, setResults] = useState<CircResult[] | null>(null)
  const searchTimeout = useRef<ReturnType<typeof setTimeout> | null>(null)

  function searchUsager(q: string) {
    setUsagerQ(q)
    setUsager(null)
    if (searchTimeout.current) clearTimeout(searchTimeout.current)
    if (q.length < 2) { setUsagers([]); return }
    searchTimeout.current = setTimeout(async () => {
      try {
        const r = await axios.get(`/api/usagers?q=${encodeURIComponent(q)}&limit=6`)
        setUsagers((r.data as any).items ?? r.data)
      } catch { setUsagers([]) }
    }, 300)
  }

  function selectUsager(u: UsagerResult) {
    setUsager(u)
    setUsagers([])
    setUsagerQ(`${u.prenom ?? ''} ${u.nom} (${u.numero})`.trim())
  }

  async function preterTout() {
    if (!usager) return
    setLoading(true)
    try {
      const r = await axios.post('/api/circulation/pret/panier', {
        panier_id: panierId, usager_id: usager.id
      })
      setResults(r.data)
    } catch (err: any) {
      notifier(err.response?.data?.detail ?? 'Erreur', 'erreur')
    } finally { setLoading(false) }
  }

  async function retournerTout() {
    if (!await demander(`Retourner les ${itemCount} exemplaires de ce panier ?`, 'Retourner')) return
    setLoading(true)
    try {
      const r = await axios.post('/api/circulation/retour/panier', { panier_id: panierId })
      setResults(r.data)
      setShowRetour(false)
    } catch (err: any) {
      notifier(err.response?.data?.detail ?? 'Erreur', 'erreur')
    } finally { setLoading(false) }
  }

  return (
    <div className="mt-6 pt-4 border-t border-gray-100">
      <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Circulation</h3>

      <div className="space-y-2">
        <button onClick={() => { setShowPret(!showPret); setShowRetour(false); setResults(null) }}
          className={clsx("w-full flex items-center gap-2 border text-gray-700 py-2 px-3 rounded-lg text-sm hover:bg-gray-50",
            showPret ? "border-primary bg-primary/5" : "border-gray-200")}>
          <ArrowUpRight size={14} className="text-primary" /> Preter tout a un usager
        </button>

        {showPret && (
          <div className="space-y-2 pl-1">
            <div className="relative">
              <Search size={12} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400" />
              <input value={usagerQ} onChange={e => searchUsager(e.target.value)}
                placeholder="Chercher un usager..."
                className="w-full pl-7 pr-2 py-1.5 border border-gray-200 rounded-lg text-xs focus:outline-none focus:border-primary" />
              {usagers.length > 0 && (
                <ul className="absolute z-10 w-full bg-white border border-gray-200 rounded-lg shadow-lg mt-1 overflow-hidden">
                  {usagers.map(u => (
                    <li key={u.id} onClick={() => selectUsager(u)}
                      className="px-3 py-2 text-xs hover:bg-gray-50 cursor-pointer">
                      <span className="font-medium">{u.prenom} {u.nom}</span>
                      <span className="text-gray-400 ml-1">#{u.numero}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            {usager && (
              <button onClick={preterTout} disabled={loading}
                className="w-full py-2 bg-primary text-white rounded-lg text-xs font-medium hover:bg-primary/90 disabled:opacity-50 flex items-center justify-center gap-2">
                {loading ? <RefreshCw size={12} className="animate-spin" /> : <ArrowUpRight size={12} />}
                Preter {itemCount} ex. a {usager.prenom} {usager.nom}
              </button>
            )}
          </div>
        )}

        <button onClick={() => { setShowRetour(true); setShowPret(false); setResults(null); retournerTout() }}
          disabled={loading}
          className="w-full flex items-center gap-2 border border-gray-200 text-gray-700 py-2 px-3 rounded-lg text-sm hover:bg-gray-50">
          <ArrowDownLeft size={14} className="text-green-600" /> Retourner tout
        </button>
      </div>

      {results && (
        <div className="mt-3 bg-gray-50 rounded-lg p-3 text-xs space-y-1 max-h-48 overflow-y-auto">
          {(() => {
            const ok = results.filter(r => r.ok)
            const errors = results.filter(r => !r.ok)
            return (
              <>
                <p className="font-medium text-gray-700 mb-2">
                  {ok.length} traite{ok.length > 1 ? 's' : ''}
                  {errors.length > 0 && <span className="text-red-500 ml-1">· {errors.length} erreur{errors.length > 1 ? 's' : ''}</span>}
                </p>
                {ok.map((r, i) => (
                  <div key={i} className="text-green-700 flex items-center gap-1">
                    <Check size={10} />
                    <span className="font-mono">{r.code_barres}</span>
                    <span className="truncate ml-1">{r.titre}</span>
                  </div>
                ))}
                {errors.map((r, i) => (
                  <div key={`e${i}`} className="text-red-600 flex items-center gap-1">
                    <X size={10} />
                    <span className="font-mono">{r.code_barres}</span>
                    <span className="truncate ml-1">{r.erreur}</span>
                  </div>
                ))}
              </>
            )
          })()}
          <button onClick={() => setResults(null)} className="text-[10px] text-gray-400 hover:text-gray-600 mt-2">Fermer</button>
        </div>
      )}
    </div>
  )
}

// ── Page principale ───────────────────────────────────────────────────────────

// ── Modal historique de localisation d'un exemplaire ──────────────────────────

function HistoriqueLocalisationModal({ exemplaireId, onClose }: { exemplaireId: number; onClose: () => void }) {
  const { data, isLoading } = useQuery({
    queryKey: ["hist-localisation", exemplaireId],
    queryFn: () => axios.get(`/api/exemplaires/${exemplaireId}/historique-localisation`).then(r => r.data),
  })
  const lignes: any[] = data ?? []
  const fmtLoc = (site: string | null, loc: string | null, sec: string | null) =>
    [site, sec, loc].filter(Boolean).join(" · ") || ""
  const { sorted, sort, toggle } = useSort<any>(lignes, "created_at", "desc", {
    de: (l: any) => fmtLoc(l.ancien_site_nom, l.ancienne_localisation, l.ancienne_section),
    vers: (l: any) => fmtLoc(l.nouveau_site_nom, l.nouvelle_localisation, l.nouvelle_section),
    origine_affichee: (l: any) => l.panier_nom || l.origine || "",
  })

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={onClose}>
      <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-2xl w-full mx-4 max-h-[80vh] overflow-auto" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-semibold text-gray-900 flex items-center gap-2">
            <History size={16} className="text-primary" /> Historique de localisation : exemplaire #{exemplaireId}
          </h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X size={16} /></button>
        </div>
        {isLoading ? (
          <p className="text-sm text-gray-400 py-8 text-center">Chargement…</p>
        ) : lignes.length === 0 ? (
          <p className="text-sm text-gray-400 py-8 text-center">Aucun mouvement de localisation enregistré.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs text-gray-400 text-left border-b border-gray-100">
                <SortHeader label="Date" sortKey="created_at" sort={sort} onSort={toggle} className="py-2 pr-3" />
                <SortHeader label="De" sortKey="de" sort={sort} onSort={toggle} className="py-2 pr-3" />
                <SortHeader label="Vers" sortKey="vers" sort={sort} onSort={toggle} className="py-2 pr-3" />
                <SortHeader label="Origine" sortKey="origine_affichee" sort={sort} onSort={toggle} className="py-2 pr-3" />
                <SortHeader label="Agent" sortKey="agent_nom" sort={sort} onSort={toggle} className="py-2 pr-3" />
                <SortHeader label="Motif" sortKey="motif" sort={sort} onSort={toggle} className="py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {sorted.map((l: any) => (
                <tr key={l.id}>
                  <td className="py-2 pr-3 text-gray-500 whitespace-nowrap">{dateHeureFr(l.created_at)}</td>
                  <td className="py-2 pr-3 text-gray-400">{fmtLoc(l.ancien_site_nom, l.ancienne_localisation, l.ancienne_section)}</td>
                  <td className="py-2 pr-3 text-gray-700 font-medium">{fmtLoc(l.nouveau_site_nom, l.nouvelle_localisation, l.nouvelle_section)}</td>
                  <td className="py-2 pr-3 text-xs">{l.panier_nom ? `panier « ${l.panier_nom} »` : l.origine}</td>
                  <td className="py-2 pr-3 text-gray-500">{l.agent_nom || ""}</td>
                  <td className="py-2 text-gray-500">{l.motif || ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}

export default function PanierDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [confirm, setConfirm] = useState<{ action: string; params: object } | null>(null)
  const [planifDate, setPlanifDate] = useState("")
  const [result, setResult] = useState<{ affected: number; operation_id?: number | null } | null>(null)
  const [sortNonPointe, setSortNonPointe] = useState(false)
  const [histId, setHistId] = useState<number | null>(null)

  const { data, isLoading } = useQuery({
    queryKey: ["panier", id],
    queryFn: () => axios.get(`/api/paniers/${id}/items`).then(r => r.data),
    enabled: !!id,
  })

  const removeMut = useMutation({
    mutationFn: (itemId: number) => axios.delete(`/api/paniers/${id}/items/${itemId}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["panier", id] }),
  })

  const actionMut = useMutation({
    mutationFn: ({ action, params }: { action: string; params: object }) =>
      axios.post(`/api/paniers/${id}/actions`, { action, params }),
    onSuccess: (res) => {
      setResult(res.data)
      setConfirm(null)
      qc.invalidateQueries({ queryKey: ["panier", id] })
      qc.invalidateQueries({ queryKey: ["notices"] })
      qc.invalidateQueries({ queryKey: ["usagers"] })
    },
  })

  const planifMut = useMutation({
    mutationFn: ({ action, params, date }: { action: string; params: object; date: string }) =>
      axios.post(`/api/paniers/${id}/actions/planifier`, { action, params, date_execution: date.replace("T", " ") }),
    onSuccess: () => { setConfirm(null); setPlanifDate(""); qc.invalidateQueries({ queryKey: ["batch-jobs"] }) },
    onError: (e: any) => notifier(e?.response?.data?.detail || "Planification impossible", 'erreur'),
  })

  // Aperçu (dry-run) de l'action en cours de confirmation
  const preview = useQuery({
    queryKey: ["panier-preview", id, confirm?.action, JSON.stringify(confirm?.params)],
    queryFn: () => axios.post(`/api/paniers/${id}/actions`, { ...confirm, dry_run: true }).then(r => r.data),
    enabled: !!confirm,
  })

  // Annulation d'une correction en masse
  const undoMut = useMutation({
    mutationFn: (opId: number) => axios.post(`/api/paniers/batch-operations/${opId}/undo`),
    onSuccess: () => {
      setResult(null)
      qc.invalidateQueries({ queryKey: ["panier", id] })
      qc.invalidateQueries({ queryKey: ["notices"] })
      qc.invalidateQueries({ queryKey: ["usagers"] })
    },
  })

  const refreshItems = () => {
    qc.invalidateQueries({ queryKey: ["panier", id] })
  }

  if (isLoading) return <div className="p-8 text-gray-400 text-sm">Chargement...</div>
  if (!data) return null

  const { panier, items: rawItems } = data

  // Sort: non-pointed first if requested
  const items = sortNonPointe
    ? [...rawItems].sort((a: any, b: any) => (a.pointe ? 1 : 0) - (b.pointe ? 1 : 0))
    : rawItems

  const hasPointage = rawItems.some((i: any) => i.pointe)

  return (
    <div className="flex h-screen">
      {/* Sidebar actions */}
      <div className="w-72 bg-white border-r border-gray-100 flex flex-col shrink-0">
        <div className="p-4 border-b border-gray-100">
          <button onClick={() => navigate("/paniers")} className="flex items-center gap-1 text-xs text-gray-400 hover:text-gray-700 mb-3">
            <ChevronLeft size={14} /> Tous les paniers
          </button>
          <div className="flex items-center gap-2">
            <ShoppingBasket size={16} className="text-primary" />
            <div>
              <h2 className="font-semibold text-gray-900 text-sm">{panier.nom}</h2>
              {(panier.type_entite ?? 'notice') === 'notice' && (
                <div className="flex gap-2 mt-1" data-testid="bibliographie">
                  {[['docx', 'Bibliographie Word'], ['odt', 'Bibliographie OpenDocument']].map(([f, l]) => (
                    <button key={f} type="button" className="text-xs text-primary hover:underline" onClick={async () => {
                      try {
                        const r = await axios.get(`/api/documents-gestion/bibliographie/${panier.id}`, { params: { format: f }, responseType: 'blob' })
                        const a = document.createElement('a')
                        a.href = URL.createObjectURL(r.data); a.download = `bibliographie.${f}`; a.click()
                      } catch { notifier('Bibliographie impossible', 'erreur') }
                    }}>{l}</button>
                  ))}
                </div>
              )}
              <p className="text-xs text-gray-400">{rawItems.length} element{rawItems.length !== 1 ? "s" : ""} · {panier.type_entite}</p>
            </div>
          </div>
        </div>

        <div className="flex-1 overflow-auto p-4">
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Action en masse</h3>
          <ActionForm type={panier.type_entite} onSubmit={(action, params) => setConfirm({ action, params })} />

          {panier.type_entite === "exemplaire" && rawItems.length > 0 && (
            <div className="mt-6 pt-4 border-t border-gray-100">
              <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Bibliothèque éphémère</h3>
              <button
                onClick={async () => {
                  if (!await demander("Restaurer la localisation précédente de tous les exemplaires de ce panier (annule la dernière réaffectation faite via ce panier) ?")) return
                  const r = await axios.post(`/api/paniers/${id}/restaurer-localisation`)
                  qc.invalidateQueries({ queryKey: ["panier", id] })
                  notifier(`${r.data.restored} exemplaire(s) restauré(s).`, 'succes')
                }}
                className="w-full flex items-center gap-2 border border-gray-200 text-gray-700 py-2 px-3 rounded-lg text-sm hover:bg-gray-50">
                <RotateCcw size={14} className="text-primary" /> Restaurer la localisation
              </button>
            </div>
          )}

          {panier.type_entite === "exemplaire" && rawItems.length > 0 && (
            <div className="mt-6 pt-4 border-t border-gray-100">
              <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Cotes & etiquettes</h3>
              <button
                onClick={() => navigate(`/paniers/${id}/cotes`)}
                className="w-full flex items-center gap-2 border border-gray-200 text-gray-700 py-2 px-3 rounded-lg text-sm hover:bg-gray-50 mb-2">
                <PenLine size={14} className="text-primary" /> Editer les cotes
              </button>
              <div className="space-y-2">
                <button
                  onClick={() => window.open(`/api/etiquettes/pdf/panier/${id}?format=standard&contenu=code_barres_cote`, "_blank")}
                  className="w-full flex items-center gap-2 border border-gray-200 text-gray-700 py-2 px-3 rounded-lg text-sm hover:bg-gray-50">
                  <Printer size={14} className="text-primary" /> Codes-barres + cotes
                </button>
                <button
                  onClick={() => window.open(`/api/etiquettes/pdf/panier/${id}?format=standard&contenu=code_barres`, "_blank")}
                  className="w-full flex items-center gap-2 border border-gray-200 text-gray-700 py-2 px-3 rounded-lg text-sm hover:bg-gray-50">
                  <Printer size={14} className="text-primary" /> Codes-barres seuls
                </button>
                <button
                  onClick={() => window.open(`/api/etiquettes/pdf/panier/${id}?format=dos&contenu=cote`, "_blank")}
                  className="w-full flex items-center gap-2 border border-gray-200 text-gray-700 py-2 px-3 rounded-lg text-sm hover:bg-gray-50">
                  <Printer size={14} className="text-primary" /> Etiquettes de dos
                </button>
              </div>
            </div>
          )}

          {panier.type_entite === "exemplaire" && rawItems.length > 0 && (
            <CirculationPanierSection panierId={Number(id)} itemCount={rawItems.length} />
          )}

          <ImportSection panierId={id!} type={panier.type_entite} onDone={refreshItems} />
          <PointageSection panierId={id!} type={panier.type_entite} onRefresh={refreshItems} />
          {panier.type_entite === "exemplaire" && <TraitementsRecurrents panierId={Number(id)} />}
        </div>
      </div>

      {/* Liste items */}
      <div className="flex-1 overflow-auto p-8">
        {result && (
          <div className="mb-4 flex items-center gap-3 bg-green-50 border border-green-200 text-green-700 px-4 py-3 rounded-xl text-sm">
            <span className="font-semibold">Action exécutée : </span> {result.affected} élément{result.affected !== 1 ? "s" : ""} modifié{result.affected !== 1 ? "s" : ""}
            {result.operation_id && (
              <button onClick={() => undoMut.mutate(result.operation_id!)} disabled={undoMut.isPending}
                className="ml-3 inline-flex items-center gap-1 px-2.5 py-1 bg-white border border-green-300 rounded-lg text-xs font-medium text-green-700 hover:bg-green-100 disabled:opacity-50">
                <RotateCcw size={12} /> {undoMut.isPending ? "Annulation…" : "Annuler"}
              </button>
            )}
            <button onClick={() => setResult(null)} className="ml-auto"><X size={14} /></button>
          </div>
        )}

        {/* Sort toggle */}
        {(panier.type_entite === "exemplaire" || panier.type_entite === "notice") && rawItems.length > 0 && (
          <div className="mb-3 flex items-center gap-3">
            <label className="flex items-center gap-2 text-xs text-gray-500 cursor-pointer select-none">
              <input type="checkbox" checked={sortNonPointe} onChange={e => setSortNonPointe(e.target.checked)}
                className="rounded border-gray-300 text-primary focus:ring-primary" />
              Non-pointes en premier
            </label>
          </div>
        )}

        <div className="bg-white rounded-2xl shadow-card overflow-hidden">
          <table className="w-full text-sm">
            <tbody className="divide-y divide-gray-50">
              {items.map((item: any) => (
                <tr key={item.id} className={clsx("hover:bg-gray-50 cursor-pointer", item.pointe && "bg-green-50/30")} onClick={() => {
                  const routes: Record<string, string> = { notice: '/notices/', usager: '/usagers/', autorite: '/autorites/', exemplaire: '/notices/' }
                  const prefix = routes[panier.type_entite]
                  if (prefix) navigate(`${prefix}${panier.type_entite === 'exemplaire' ? (item.notice_id || item.id) : item.id}`)
                }}>
                  {/* Pointage indicator */}
                  {(panier.type_entite === "exemplaire" || panier.type_entite === "notice") && (
                    <td className="pl-4 py-3 w-8">
                      {item.pointe ? (
                        <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-green-100 text-green-600">
                          <Check size={12} />
                        </span>
                      ) : (
                        <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-gray-100 text-gray-300">
                          <Minus size={12} />
                        </span>
                      )}
                    </td>
                  )}
                  <td className="px-4 py-3 text-gray-700">
                    {panier.type_entite === "notice" && (
                      <Link to={`/notices/${item.id}`} className="font-medium hover:text-primary">
                        {item.titre || <span className="italic text-gray-400">Sans titre</span>}
                        {item.auteur_nom && <span className="text-gray-400 font-normal ml-2 text-xs">-- {item.auteur_nom}</span>}
                      </Link>
                    )}
                    {panier.type_entite === "usager" && (
                      <Link to={`/usagers/${item.id}`} className="font-medium hover:text-primary">
                        {item.nom} {item.prenom}
                        <span className="text-xs text-gray-400 ml-2">{item.email}</span>
                      </Link>
                    )}
                    {panier.type_entite === "exemplaire" && (
                      <span className="font-mono font-medium">{item.cote}
                        <span className="text-gray-400 font-normal font-sans ml-2 text-xs">-- {item.titre}</span>
                      </span>
                    )}
                    {panier.type_entite === "autorite" && (
                      <Link to={`/autorites/${item.id}`} className="font-medium hover:text-primary">
                        {item.forme_retenue}
                        <span className="text-xs text-gray-400 ml-2">{item.type_autorite}</span>
                      </Link>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-gray-400 whitespace-nowrap">#{item.id}</td>
                  <td className="px-4 py-3 whitespace-nowrap" onClick={e => e.stopPropagation()}>
                    {panier.type_entite === "exemplaire" && (
                      <button onClick={() => setHistId(item.id)} title="Historique de localisation"
                        className="p-1.5 rounded hover:bg-primary/5 text-gray-300 hover:text-primary">
                        <History size={13} />
                      </button>
                    )}
                    <button onClick={() => removeMut.mutate(item.id)}
                      className="p-1.5 rounded hover:bg-red-50 text-gray-300 hover:text-red-400">
                      <X size={13} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {items.length === 0 && (
            <div className="py-16 text-center text-gray-400 text-sm">Panier vide</div>
          )}
        </div>
      </div>

      {histId !== null && (
        <HistoriqueLocalisationModal exemplaireId={histId} onClose={() => setHistId(null)} />
      )}

      {/* Modal de confirmation */}
      {confirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-lg w-full mx-4">
            <div className="flex items-center gap-3 mb-4">
              <AlertTriangle size={20} className="text-amber-500 shrink-0" />
              <h3 className="font-semibold text-gray-900">Aperçu avant application</h3>
            </div>
            <p className="text-sm text-gray-600 mb-3">
              Action <strong>{confirm.action}</strong> sur <strong>{rawItems.length} élément{rawItems.length !== 1 ? "s" : ""}</strong>.
            </p>

            {preview.isLoading && <p className="text-xs text-gray-400 mb-4">Calcul de l'aperçu…</p>}
            {preview.data && !preview.data.previsualisable && (
              <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 mb-4">
                {preview.data.note || "Cette action n'est pas prévisualisable et n'est pas annulable."}
              </p>
            )}
            {preview.data && preview.data.previsualisable && (
              <div className="mb-4">
                <p className="text-sm text-gray-700 mb-2">
                  <strong>{preview.data.nb_modifies}</strong> élément{preview.data.nb_modifies !== 1 ? "s" : ""} sur {preview.data.total} {preview.data.nb_modifies !== 1 ? "seront modifiés" : "sera modifié"}
                  {preview.data.nb_modifies === 0 && " (aucun changement)"}.
                </p>
                <div className="max-h-48 overflow-auto border border-gray-100 rounded-lg divide-y divide-gray-50">
                  {preview.data.apercu.map((a: any) => (
                    <div key={a.id} className={`flex items-center gap-2 px-3 py-1.5 text-xs ${a.change ? "" : "opacity-40"}`}>
                      <span className="flex-1 truncate text-gray-600">{a.label}</span>
                      <span className="text-gray-400 line-through">{a.avant === null ? "∅" : String(a.avant)}</span>
                      <span className="text-gray-300">→</span>
                      <span className="font-medium text-primary">{a.apres === null ? "∅" : String(a.apres)}</span>
                    </div>
                  ))}
                </div>
                <p className="text-xs text-green-700 mt-2">Cette opération sera annulable après application.</p>
              </div>
            )}

            {preview.data?.undoable && (
              <div className="flex items-center gap-2 mb-3 pt-3 border-t border-gray-100">
                <span className="text-xs text-gray-500 shrink-0">Différer à :</span>
                <input type="datetime-local" value={planifDate} onChange={e => setPlanifDate(e.target.value)}
                  className="flex-1 border border-gray-200 rounded-lg px-2 py-1.5 text-sm" />
                <button disabled={!planifDate || planifMut.isPending}
                  onClick={() => planifMut.mutate({ action: confirm.action, params: confirm.params, date: planifDate })}
                  className="px-3 py-1.5 border border-primary text-primary rounded-lg text-sm font-medium hover:bg-primary/5 disabled:opacity-40">
                  Planifier
                </button>
              </div>
            )}
            <div className="flex gap-3">
              <button onClick={() => { setConfirm(null); setPlanifDate("") }}
                className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">
                Annuler
              </button>
              <button onClick={() => actionMut.mutate(confirm)}
                disabled={actionMut.isPending}
                className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90">
                {actionMut.isPending ? "En cours..." : "Appliquer"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
