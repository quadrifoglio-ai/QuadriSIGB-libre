import ReservationRapide from '../components/ReservationRapide'
import { demander, messageErreur, notifier } from '../lib/dialogue'
import { useState, useEffect, useRef, useId } from 'react'
import axios from "axios"
import { useParams, useNavigate, useLocation } from "react-router-dom"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { noticesApi, grillesApi, Zone, SousZone, Grille, GrilleZone } from "../lib/api"
import { ZONES, ZONES_MAP, FAMILLES, type ZoneDef } from "../lib/unimarc"
import { Trash2, ChevronLeft, Save, ChevronDown, ChevronRight, Plus, AlertCircle, Download, Upload, X, Code, Trash, ImagePlus, FileText, CheckSquare, Shield, Droplets, Scale, Copy } from "lucide-react"
import { clsx } from "clsx"
import ExemplairesPanel from "../components/ExemplairesPanel"
import MediasNoticePanel from "../components/MediasNoticePanel"
import RelationsPanel from "../components/RelationsPanel"
import OeuvreExpressionPanel from "../components/OeuvreExpressionPanel"
import LivreNumeriquePnbPanel from "../components/LivreNumeriquePnbPanel"
import HistoriquePanel from "../components/HistoriquePanel"
import MiseEnValeurPanel from "../components/MiseEnValeurPanel"
import BookCover from "../components/BookCover"
import AutoriteAutocomplete from "../components/AutoriteAutocomplete"
import DeriverDialog from "../components/DeriverDialog"
import { TypeAutorite } from "../lib/unimarc_autorites"
import UnimarcRawModal from "../components/UnimarcRawModal"
import { useSelection } from "../contexts/SelectionContext"

// Zones bibliographiques liées aux autorités UNIMARC
const ZONE_AUTORITE_TYPES: Record<string, TypeAutorite[]> = {
  "600": ["NP"], "601": ["NCA"], "602": ["NF"], "604": ["NP", "TU"],
  "605": ["TU"], "606": ["VM"], "607": ["NG"], "608": ["SF"],
  "700": ["NP"], "701": ["NP"], "702": ["NP"],
  "710": ["NCA"], "711": ["NCA"], "712": ["NCA"],
  "720": ["NCA"], "721": ["NCA"], "722": ["NCA"],
}

function zonesFromGrille(grille: Grille): Zone[] {
  return grille.zones.map((gz, i) => ({
    code: gz.code, ind1: " ", ind2: " ", position: i,
    sous_zones: gz.sous_zones
      .filter(sz => sz.visible)
      .map((sz, j) => ({ code: sz.code, valeur: sz.valeur_defaut ?? "", position: j })),
  }))
}

function ZoneRow({ zone, def, obligatoire, extraUnimarc, onChange, onDelete, autoriteTypes, autoriteLinked, onAutoriteChange, grilleZone }: {
  zone: Zone
  grilleZone?: GrilleZone
  def: ZoneDef | undefined
  obligatoire: boolean
  extraUnimarc: boolean
  onChange: (z: Zone) => void
  onDelete: () => void
  autoriteTypes?: TypeAutorite[]
  autoriteLinked?: { id: number; type_autorite: TypeAutorite; forme_retenue: string; idref?: string } | null
  onAutoriteChange?: (a: { id: number; type_autorite: TypeAutorite; forme_retenue: string; idref?: string } | null) => void
}) {
  const uid = useId()
  const [open, setOpen] = useState(true)

  const addSz = () => {
    const next = def?.sousZones.find(d => !zone.sous_zones.find(s => s.code === d.code))
    onChange({ ...zone, sous_zones: [...zone.sous_zones, { code: next?.code ?? "a", valeur: "", position: zone.sous_zones.length }] })
  }

  const updateSz = (i: number, sz: SousZone) => {
    const list = [...zone.sous_zones]; list[i] = sz; onChange({ ...zone, sous_zones: list })
  }

  const removeSz = (i: number) => {
    onChange({ ...zone, sous_zones: zone.sous_zones.filter((_, idx) => idx !== i) })
  }

  return (
    <div className={clsx("border rounded-lg overflow-hidden mb-2", obligatoire ? "border-primary/30" : "border-gray-200")}>
      <div
        className={clsx("flex items-center gap-2 px-3 py-2 cursor-pointer select-none hover:bg-gray-50", obligatoire ? "bg-primary/5" : "bg-gray-50")}
        onClick={() => setOpen(o => !o)}
      >
        <button type="button" className="text-gray-400 shrink-0"
          aria-expanded={open} aria-label={`${open ? "Replier" : "Déplier"} la zone ${zone.code}`}>
          {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
        <span className="font-mono text-sm font-bold text-primary w-10 shrink-0">{zone.code}</span>
        <span className="text-sm text-gray-700 flex-1 truncate">{def?.label ?? "Zone personnalisée"}</span>
        {obligatoire && <span className="flex items-center gap-1 text-xs text-primary/70 shrink-0"><AlertCircle size={11} /> req.</span>}
        {extraUnimarc && <span className="text-xs bg-gray-100 text-gray-400 px-1.5 py-0.5 rounded shrink-0">+UNIMARC</span>}
        <span className="font-mono text-xs text-gray-400 bg-white border border-gray-200 px-1.5 py-0.5 rounded shrink-0">
          {zone.ind1 === " " ? "#" : zone.ind1}{zone.ind2 === " " ? "#" : zone.ind2}
        </span>
        <button type="button" onClick={e => { e.stopPropagation(); onDelete() }}
          aria-label={`Supprimer la zone ${zone.code}`}
          className="p-1 rounded hover:bg-red-50 hover:text-red-400 text-gray-300 shrink-0">
          <Trash2 size={12} />
        </button>
      </div>

      {open && (
        <div className="p-3 space-y-2">
          <div className="flex gap-4 pb-2 border-b border-gray-100">
            {(["ind1", "ind2"] as const).map((indKey, idx) => {
              const indDef = def?.[indKey]
              return (
                <div key={indKey}>
                  <label htmlFor={`${uid}-${indKey}`} className="text-xs text-gray-400 mb-1 block">Ind.{idx + 1}{indDef ? ` : ${indDef.label}` : ""}</label>
                  {indDef ? (
                    <select id={`${uid}-${indKey}`} value={zone[indKey].trim() || " "} onChange={e => onChange({ ...zone, [indKey]: e.target.value })}
                      className="font-mono text-xs border border-gray-200 rounded px-2 py-1">
                      <option value=" "># (non défini)</option>
                      {Object.entries(indDef.values).map(([v, l]) => <option key={v} value={v}>{v} : {l}</option>)}
                    </select>
                  ) : (
                    <input id={`${uid}-${indKey}`} value={zone[indKey] === " " ? "" : zone[indKey]}
                      onChange={e => onChange({ ...zone, [indKey]: e.target.value.slice(0, 1) || " " })}
                      placeholder="#" className="font-mono text-xs border border-gray-200 rounded px-2 py-1 w-10 text-center" />
                  )}
                </div>
              )
            })}
          </div>
          {zone.sous_zones.map((sz, i) => {
            const szDef = def?.sousZones.find(d => d.code === sz.code)
            return (
              <div key={i} className="flex items-center gap-2">
                <span className="font-mono text-xs text-primary font-bold w-5">$</span>
                {def?.sousZones.length ? (
                  <select value={sz.code} onChange={e => updateSz(i, { ...sz, code: e.target.value })}
                    aria-label={`Code de la sous-zone ${i + 1} de la zone ${zone.code}`}
                    className="font-mono text-xs border border-gray-200 rounded px-2 py-1 w-44 shrink-0">
                    {def.sousZones.map(d => <option key={d.code} value={d.code}>{d.code} : {d.label}</option>)}
                  </select>
                ) : (
                  <input value={sz.code} onChange={e => updateSz(i, { ...sz, code: e.target.value.slice(0, 1) })}
                    aria-label={`Code de la sous-zone ${i + 1} de la zone ${zone.code}`}
                    className="font-mono text-xs border border-gray-200 rounded px-2 py-1 w-10 text-center shrink-0" />
                )}
                {(() => {
                  // La grille peut imposer une liste : fermée, seules ses valeurs passent ; ouverte, elle suggère.
                  const regle = grilleZone?.sous_zones.find(g => g.code === sz.code)
                  const liste = (regle?.liste_valeurs ?? '').split('\n').map(v => v.trim()).filter(Boolean)
                  const libelle = `${szDef?.label ?? "Valeur"} : sous-zone $${sz.code} de la zone ${zone.code}`
                  if (liste.length && regle?.liste_fermee) {
                    return (
                      <select value={sz.valeur} onChange={e => updateSz(i, { ...sz, valeur: e.target.value })} aria-label={libelle}
                        className="flex-1 text-sm border border-gray-200 rounded px-3 py-1.5 focus:outline-none focus:border-primary">
                        <option value="">Choisir</option>
                        {!liste.includes(sz.valeur) && sz.valeur && <option value={sz.valeur}>{sz.valeur} (hors liste)</option>}
                        {liste.map(v => <option key={v} value={v}>{v}</option>)}
                      </select>
                    )
                  }
                  return (
                    <>
                      <input value={sz.valeur} onChange={e => updateSz(i, { ...sz, valeur: e.target.value })}
                        placeholder={szDef?.label ?? "Valeur…"} aria-label={libelle} list={liste.length ? `${uid}-liste-${i}` : undefined}
                        className="flex-1 text-sm border border-gray-200 rounded px-3 py-1.5 focus:outline-none focus:border-primary" />
                      {liste.length > 0 && <datalist id={`${uid}-liste-${i}`}>{liste.map(v => <option key={v} value={v} />)}</datalist>}
                    </>
                  )
                })()}
                <button type="button" onClick={() => removeSz(i)}
                  aria-label={`Supprimer la sous-zone $${sz.code} de la zone ${zone.code}`}
                  className="p-1 rounded hover:bg-red-50 text-gray-300 hover:text-red-400 shrink-0">
                  <Trash2 size={12} />
                </button>
              </div>
            )
          })}
          <button type="button" onClick={addSz} className="flex items-center gap-1 text-xs text-primary/70 hover:text-primary mt-1">
            <Plus size={12} /> Ajouter une sous-zone
          </button>
          {autoriteTypes && autoriteTypes.length > 0 && (
            <div className="border-t border-gray-100 pt-2 mt-2">
              <p className="text-xs text-gray-400 mb-1">Lien autorité</p>
              <AutoriteAutocomplete
                zoneId={zone.id}
                types={autoriteTypes}
                linked={autoriteLinked}
                onChange={onAutoriteChange}
              />
            </div>
          )}
        </div>
      )}
    </div>
  )
}

type Tab = 'unimarc' | 'exemplaires' | 'numerique' | 'relations' | 'oeuvre' | 'images' | 'historique' | 'valeur'

function IndexStatus({ noticeId }: { noticeId: number }) {
  const [status, setStatus] = useState<null | boolean>(null)
  const [reindexing, setReindexing] = useState(false)

  useEffect(() => {
    if (!noticeId) return
    axios.get(`/api/search/index-status/${noticeId}`).then(r => setStatus(r.data.indexed)).catch(() => setStatus(null))
  }, [noticeId])

  const reindex = async () => {
    setReindexing(true)
    try {
      await axios.post(`/api/search/reindex/${noticeId}`)
      setStatus(true)
    } catch { /* ignore */ }
    setReindexing(false)
  }

  if (status === null) return null
  return (
    <span className="inline-flex items-center gap-1 ml-2">
      {status ? (
        <span className="text-[10px] text-emerald-500">indexee</span>
      ) : (
        <>
          <span className="text-[10px] text-red-500">non indexée</span>
          <button onClick={reindex} disabled={reindexing}
            className="text-[10px] text-primary hover:underline disabled:opacity-50">
            {reindexing ? '...' : 'reindexer'}
          </button>
        </>
      )}
    </span>
  )
}

function AccesElectroniquesPanel({ noticeId }: { noticeId: number }) {
  // Vue professionnelle : les bouquets en test sont inclus, ce qui permet de
  // contrôler un accès avant de rendre la ressource visible aux lecteurs.
  const { data } = useQuery<{ acces: any[] }>({
    queryKey: ["notice-acces-electroniques", noticeId],
    queryFn: () => axios.get(`/api/re/acces/${noticeId}`).then(r => r.data),
    retry: false,
    enabled: Boolean(noticeId),
  })
  const acces = data?.acces ?? []
  if (acces.length === 0) return null

  return (
    <div className="mt-6 bg-white rounded-xl border border-gray-100 shadow-sm">
      <div className="px-4 py-2.5 border-b border-gray-100 text-xs font-semibold text-gray-500 uppercase tracking-wide">
        Accès électroniques ({acces.length})
      </div>
      <ul className="divide-y divide-gray-50">
        {acces.map((a, i) => (
          <li key={`${a.bouquet_id}-${i}`} className="px-4 py-2.5 text-sm">
            <div className="flex flex-wrap items-baseline gap-2">
              <span className="font-medium text-gray-900">{a.bouquet}</span>
              {a.libre_acces && (
                <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-green-50 text-green-700">
                  libre accès
                </span>
              )}
              {a.priorite > 0 && (
                <span className="text-xs text-gray-400">priorité {a.priorite}</span>
              )}
              {a.url && (
                <a href={a.url} target="_blank" rel="noreferrer"
                  className="text-xs text-primary hover:underline ml-auto">
                  vérifier le lien
                </a>
              )}
            </div>
            <p className="text-xs text-gray-500 mt-0.5">
              {a.titre}
              {a.fournisseur && ` · ${a.fournisseur}`}
              {(a.annee_debut || a.annee_fin) &&
                ` · ${a.annee_debut ?? '?'} à ${a.annee_fin ?? 'en cours'}`}
              {a.profondeur && a.profondeur !== 'fulltext' && ` · ${a.profondeur}`}
            </p>
            {a.embargo && <p className="text-xs text-amber-700 mt-0.5">{a.embargo}</p>}
            {/* Limite du contrat, pas une limite de l'application : c'est la
                réponse à donner au lecteur que la plateforme a refusé. */}
            {a.acces_simultanes_libelle && (
              <p className="text-xs text-gray-500 mt-0.5">{a.acces_simultanes_libelle}</p>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Ce que les acquisitions disent de ce titre : visible des professionnels seuls. */
function EtatAcquisition({ noticeId }: { noticeId: number }) {
  const { data } = useQuery<Record<string, any>>({
    queryKey: ['etats-titres', String(noticeId)],
    queryFn: () => axios.post('/api/acquisitions/etats-titres', { notice_ids: [noticeId] }).then(r => r.data),
    enabled: !!noticeId,
  })
  const etat = data?.[String(noticeId)]
  return (
    <>
      {etat?.en_commande > 0 && <span className="ml-2 text-[10px] text-blue-700 bg-blue-50 rounded-full px-2 py-0.5">En commande : {etat.en_commande}</span>}
      {etat?.suggestions > 0 && <span className="ml-2 text-[10px] text-amber-700 bg-amber-50 rounded-full px-2 py-0.5" data-testid="badge-suggere">Suggéré</span>}
    </>
  )
}

export default function NoticeEditor() {
  const { id } = useParams<{ id: string }>()
  const [reserver, setReserver] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const qc = useQueryClient()

  const { data: notice, isLoading } = useQuery({
    queryKey: ["notice", id],
    queryFn: () => noticesApi.get(Number(id)),
    enabled: !!id,
  })

  const [zones, setZones] = useState<Zone[]>([])
  const [typDoc, setTypDoc] = useState("monographie")
  const [statut, setStatut] = useState("en_cours")
  const [activeFamille, setActiveFamille] = useState("2")
  const [activeTab, setActiveTab] = useState<Tab>("unimarc")
  const [dirty, setDirty] = useState(!!(location.state as any)?.fromDerive)
  const [showDeriver, setShowDeriver] = useState(false)
  const [rawModal, setRawModal] = useState<{ id: number; titre: string; raw: string } | null>(null)
  const [showIsbd, setShowIsbd] = useState(false)
  const [isbdText, setIsbdText] = useState("")
  const [isbdLoading, setIsbdLoading] = useState(false)
  const [grille, setGrille] = useState<Grille | null>(null)
  const [noticeLinks, setNoticeLinks] = useState<Record<number, { id: number; type_autorite: TypeAutorite; forme_retenue: string; idref?: string }>>({})

  // Charger les liens d'autorité de la notice
  useEffect(() => {
    if (!id) return
    axios.get(`/api/autorites/links/notice/${id}`).then(r => {
      const map: Record<number, any> = {}
      for (const link of r.data) {
        map[link.zone_id] = { id: link.autorite_id, type_autorite: link.type_autorite, forme_retenue: link.forme_retenue, idref: link.idref }
      }
      setNoticeLinks(map)
    }).catch(() => {})
  }, [id])

  useEffect(() => {
    grillesApi.byType(typDoc).then(g => setGrille(g)).catch(() => setGrille(null))
  }, [typDoc])

  useEffect(() => {
    if (!notice) return
    setTypDoc(notice.type_doc)
    setStatut(notice.statut)
    if (notice.zones && notice.zones.length > 0) setZones(notice.zones)
  }, [notice])

  useEffect(() => {
    if (grille && notice && notice.zones.length === 0) setZones(zonesFromGrille(grille))
  }, [grille, notice])


  // ISBN depuis zone 010$a
  const isbn = zones.find(z => z.code === "010")?.sous_zones.find(s => s.code === "a")?.valeur ?? notice?.isbn ?? null

  const saveMutation = useMutation({
    mutationFn: () => noticesApi.update(Number(id), { type_doc: typDoc, statut, zones }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notices"] })
      qc.invalidateQueries({ queryKey: ["notice", id] })
      setDirty(false)
    },
  })

  const deleteMutation = useMutation({
    mutationFn: () => noticesApi.delete(Number(id)),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notices"] })
      navigate("/notices")
    },
  })

  const duplicateMutation = useMutation({
    mutationFn: () => noticesApi.duplicate(Number(id)),
    onSuccess: (n) => {
      qc.invalidateQueries({ queryKey: ["notices"] })
      navigate(`/notices/${n.id}`)
    },
  })

  const mark = () => setDirty(true)

  const updateZone = (i: number, z: Zone) => { const list = [...zones]; list[i] = z; setZones(list); mark() }
  const deleteZone = (i: number) => { setZones(zones.filter((_, idx) => idx !== i)); mark() }
  const addZone = (code: string) => {
    const def = ZONES_MAP[code]
    const sz = def?.sousZones.slice(0, 3).map((s, j) => ({ code: s.code, valeur: "", position: j })) ?? []
    setZones(prev => [...prev, { code, ind1: " ", ind2: " ", position: prev.length, sous_zones: sz }])
    mark()
  }

  const grilleCodesInFamille = new Set((grille?.zones ?? []).filter(gz => gz.code[0] === activeFamille).map(gz => gz.code))
  const zonesInFamille = zones.filter(z => z.code[0] === activeFamille)
  const presentCodes = new Set(zones.map(z => z.code))
  const available = ZONES.filter(d => d.famille === activeFamille && (!presentCodes.has(d.code) || d.repeatable))
  const titre = zones.find(z => z.code === "200")?.sous_zones.find(s => s.code === "a")?.valeur

  if (isLoading) return <div className="p-8 text-gray-400">Chargement…</div>

  return (
    <>
    <div className="flex h-full">
      {/* Sidebar */}
      <div className="w-48 bg-white border-r border-gray-100 flex flex-col shrink-0">
        {/* Onglets Zones / Exemplaires */}
        <div className="flex flex-wrap border-b border-gray-100 shrink-0">
          <button onClick={() => setActiveTab("unimarc")}
            className={clsx("flex-1 px-2 py-3 text-xs font-semibold transition-colors whitespace-nowrap",
              activeTab === "unimarc" ? "text-primary border-b-2 border-primary" : "text-gray-400 hover:text-gray-700")}>
            Zones
          </button>
          <button onClick={() => setActiveTab("exemplaires")}
            className={clsx("flex-1 px-2 py-3 text-xs font-semibold transition-colors whitespace-nowrap",
              activeTab === "exemplaires" ? "text-primary border-b-2 border-primary" : "text-gray-400 hover:text-gray-700")}>
            Exemplaires
          </button>
          {/* Livre numérique PNB : rattacher à cette notice un titre acquis chez Dilicom. */}
          <button onClick={() => setActiveTab("numerique")}
            className={clsx("flex-1 px-2 py-3 text-xs font-semibold transition-colors whitespace-nowrap",
              activeTab === "numerique" ? "text-primary border-b-2 border-primary" : "text-gray-400 hover:text-gray-700")}>
            Livre numérique
          </button>
          <button onClick={() => setActiveTab("relations")}
            className={clsx("flex-1 px-2 py-3 text-xs font-semibold transition-colors whitespace-nowrap",
              activeTab === "relations" ? "text-primary border-b-2 border-primary" : "text-gray-400 hover:text-gray-700")}>
            Relations
          </button>
          <button onClick={() => setActiveTab("oeuvre")}
            className={clsx("flex-1 px-2 py-3 text-xs font-semibold transition-colors whitespace-nowrap",
              activeTab === "oeuvre" ? "text-primary border-b-2 border-primary" : "text-gray-400 hover:text-gray-700")}>
            Œuvre
          </button>
          {/* Historique : qui est intervenu sur cette notice, et sur quel champ. */}
          <button onClick={() => setActiveTab("historique")}
            className={clsx("flex-1 px-2 py-3 text-xs font-semibold transition-colors whitespace-nowrap",
              activeTab === "historique" ? "text-primary border-b-2 border-primary" : "text-gray-400 hover:text-gray-700")}>
            Historique
          </button>
          <button onClick={() => setActiveTab("valeur")}
            className={clsx("flex-1 px-2 py-3 text-xs font-semibold transition-colors whitespace-nowrap",
              activeTab === "valeur" ? "text-primary border-b-2 border-primary" : "text-gray-400 hover:text-gray-700")}>
            Mise en valeur
          </button>

        </div>

        {/* Familles (visible seulement en mode zones) */}
        {activeTab === "unimarc" && (
          <div className="flex-1 overflow-auto pt-2">
            {FAMILLES.map(f => {
              const count = zones.filter(z => z.code[0] === f.code).length
              const grilleCount = (grille?.zones ?? []).filter(gz => gz.code[0] === f.code).length
              return (
                <button key={f.code} onClick={() => setActiveFamille(f.code)}
                  className={clsx("w-full text-left px-4 py-2.5 text-xs font-medium border-l-2 transition-colors",
                    activeFamille === f.code ? "border-primary text-primary bg-primary/5" : "border-transparent text-gray-500 hover:text-gray-800 hover:bg-gray-50")}>
                  <span>{f.code}xx</span>
                  {count > 0 && <span className="ml-2 bg-primary/10 text-primary text-xs rounded-full px-1.5">{count}</span>}
                  {count === 0 && grilleCount > 0 && <span className="ml-2 bg-gray-100 text-gray-400 text-xs rounded-full px-1.5">{grilleCount}</span>}
                </button>
              )
            })}
          </div>
        )}
        {/* Vignette couverture + upload */}
        <div className="p-3 border-t border-gray-100 flex flex-col items-center gap-2">
          <BookCover isbn={isbn} noticeId={Number(id)} size="M" className="w-20 h-28" />
          <label className="flex items-center gap-1 text-xs text-gray-400 hover:text-primary cursor-pointer">
            <Upload size={11} />
            <span>Image</span>
            <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden"
              onChange={async e => {
                const file = e.target.files?.[0]
                if (!file) return
                const fd = new FormData()
                fd.append("file", file)
                await axios.post(`/api/cover/notice/${id}`, fd)
                qc.invalidateQueries({ queryKey: ["notice", id] })
                window.location.reload()
              }}
            />
          </label>
        </div>
      </div>

      {/* Main */}
      <div className="flex-1 overflow-auto">
        {/* Header commun */}
        <div className="sticky top-0 z-10 bg-white border-b border-gray-100 px-6 py-3 flex items-center gap-4">
          <button onClick={() => navigate(-1)} title="Retour à la liste"
            className="flex items-center gap-1 px-2 py-1.5 rounded hover:bg-gray-100 text-gray-400 text-sm">
            <ChevronLeft size={16} />
            <span className="hidden sm:inline">Liste</span>
          </button>
          <div className="flex-1 min-w-0">
            <span className="text-sm font-semibold text-gray-900 truncate block">
              {titre || <span className="text-gray-400 italic font-normal">Nouvelle notice</span>}
            </span>
            <span className="text-xs text-gray-400">#{id}</span>
            <IndexStatus noticeId={Number(id)} />
            <EtatAcquisition noticeId={Number(id)} />
          </div>
          <select value={typDoc} onChange={e => { setTypDoc(e.target.value); mark() }}
            aria-label="Type de document de la notice"
            className="text-xs border border-gray-200 rounded px-2 py-1">
            {["monographie","periodique","dvd","numerique","manuscrit","carte"].map(t => <option key={t} value={t}>{t}</option>)}
          </select>
          <select value={statut} onChange={e => { setStatut(e.target.value); mark() }}
            aria-label="Statut de la notice"
            className="text-xs border border-gray-200 rounded px-2 py-1">
            <option value="en_cours">en cours</option>
            <option value="valide">validée</option>
          </select>
          <button
                onClick={() => setActiveTab("images")}
                className={clsx("flex items-center gap-1.5 px-3 py-2 border rounded-lg text-sm transition-colors shrink-0",
                  activeTab === "images" ? "border-primary bg-primary/10 text-primary" : "border-gray-200 text-gray-600 hover:bg-gray-50 hover:border-primary/40")}>
                <ImagePlus size={14} className="text-primary" />
                Images
              </button>
          {activeTab === "unimarc" && (
            <>
              <button
                onClick={() => {
                  const titre = zones.find(z => z.code === "200")?.sous_zones.find(s => s.code === "a")?.valeur
                  const raw = zones.map(z => {
                    const ind = `${z.ind1 === " " || !z.ind1 ? "#" : z.ind1}${z.ind2 === " " || !z.ind2 ? "#" : z.ind2}`
                    const subs = z.sous_zones.map(sz => `$${sz.code} ${sz.valeur}`).join(" ")
                    return `${z.code} ${ind} ${subs}`
                  }).join("\n")
                  setRawModal({ id: Number(id), titre: String(titre || `Notice #${id}`), raw })
                }}
                title="Voir le code UNIMARC brut"
                className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-400 hover:bg-gray-50 hover:text-gray-600 transition-colors shrink-0">
                <Code size={14} />
                <span className="text-xs">UNIMARC</span>
              </button>
              <button
                onClick={async () => {
                  if (showIsbd) { setShowIsbd(false); return }
                  setIsbdLoading(true)
                  try {
                    const r = await axios.get(`/api/notices/${id}/isbd`)
                    setIsbdText(r.data.isbd)
                  } catch { setIsbdText("Erreur lors du chargement ISBD") }
                  setIsbdLoading(false)
                  setShowIsbd(true)
                }}
                title="Affichage ISBD"
                className={clsx("flex items-center gap-1.5 px-3 py-2 border rounded-lg text-sm transition-colors shrink-0",
                  showIsbd ? "border-primary bg-primary/10 text-primary" : "border-gray-200 text-gray-400 hover:bg-gray-50 hover:text-gray-600")}>
                <FileText size={14} />
                <span className="text-xs">ISBD</span>
              </button>
              <button
                onClick={() => setShowDeriver(true)}
                className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50 hover:border-primary/40 transition-colors shrink-0">
                <Download size={14} className="text-primary" />
                Dériver
              </button>
              <button onClick={() => setReserver(true)} data-testid="reserver-notice"
                title="Réserver ce document pour un lecteur"
                className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50 transition-colors">
                Réserver
              </button>
              {reserver && <ReservationRapide noticeId={Number(id)} onClose={() => setReserver(false)} />}
              <button
                onClick={() => duplicateMutation.mutate()}
                disabled={duplicateMutation.isPending}
                title="Dupliquer cette notice (crée un brouillon avec les mêmes zones)"
                className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50 hover:border-primary/40 transition-colors shrink-0">
                <Copy size={14} className="text-primary" />
                {duplicateMutation.isPending ? "Duplication…" : "Dupliquer"}
              </button>
              <button
                onClick={async () => {
                  try {
                    const r = await axios.post(`/api/catalogue/notices/${id}/rda`).then(x => x.data)
                    notifier(r.ajoutees.length ? `Zones RDA ajoutées : ${r.ajoutees.join(', ')}.` : 'Les zones 181, 182 et 183 sont déjà présentes.', 'succes')
                    qc.invalidateQueries({ queryKey: ['notice', id] })
                  } catch (e) { notifier(messageErreur(e), 'erreur') }
                }}
                title="Déduire du type de document le contenu, la médiation et le support (zones 181, 182, 183)"
                className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">
                RDA
              </button>
              <button
                onClick={async () => { if (await demander("Supprimer cette notice et tous ses exemplaires ?", "Supprimer")) deleteMutation.mutate() }}
                title="Supprimer la notice"
                className="p-2 border border-gray-200 rounded-lg text-gray-400 hover:bg-red-50 hover:text-red-500 hover:border-red-200 transition-colors shrink-0">
                <Trash size={14} />
              </button>
              <button onClick={() => navigate(-1)}
                className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium text-gray-500 hover:bg-gray-100 transition-colors shrink-0">
                <X size={14} /> Annuler
              </button>
              <button onClick={() => saveMutation.mutate()} disabled={!dirty}
                className={clsx("flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors shrink-0",
                  dirty ? "bg-primary text-white shadow-btn hover:bg-primary-700" : "bg-gray-100 text-gray-400 cursor-not-allowed")}>
                <Save size={14} />
                {saveMutation.isPending ? "Enregistrement…" : "Enregistrer"}
              </button>
            </>
          )}
        </div>

        {/* Bouton sélection exemplaires */}
        {activeTab === "exemplaires" && <SelectExemplairesButton noticeId={Number(id)} />}

        {/* Contenu selon onglet */}
        {activeTab === "exemplaires" && <ExemplairesPanel noticeId={Number(id)} />}
        {/* Accès électroniques du module « Ressources électroniques » : bouquets en
            test compris, pour qu'un accès se vérifie AVANT d'être rendu public.
            Module éteint, la route répond 404 et le bloc ne s'affiche pas. */}
        {activeTab === "exemplaires" && <AccesElectroniquesPanel noticeId={Number(id)} />}
        {activeTab === "numerique" && <LivreNumeriquePnbPanel noticeId={Number(id)} />}
        {activeTab === "relations" && <RelationsPanel noticeId={Number(id)} />}
        {activeTab === "oeuvre" && <OeuvreExpressionPanel noticeId={Number(id)} />}
        {activeTab === "historique" && <HistoriquePanel entite="notice" entiteId={Number(id)} />}
        {activeTab === "valeur" && <MiseEnValeurPanel noticeId={Number(id)} />}
        {activeTab === "valeur" && <MediasNoticePanel noticeId={Number(id)} />}
        {activeTab === "images" && <ImagesIIIFPanel noticeId={Number(id)} />}

        {activeTab === "unimarc" && showIsbd && (
          <div className="p-6">
            {isbdLoading ? (
              <div className="text-gray-400 text-sm">Chargement ISBD…</div>
            ) : (
              <div className="bg-amber-50/50 border border-amber-200/60 rounded-xl p-6 max-w-3xl">
                <div className="flex items-center gap-2 mb-3">
                  <FileText size={14} className="text-amber-600" />
                  <span className="text-xs font-semibold text-amber-700 uppercase tracking-wide">Description ISBD</span>
                </div>
                <div className="font-serif text-[15px] leading-relaxed text-gray-800 whitespace-pre-wrap">
                  {isbdText || <span className="text-gray-400 italic">Aucune donnee ISBD disponible</span>}
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === "unimarc" && (
          <div className="p-6">
            <div className="mb-3">
              <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
                {FAMILLES.find(f => f.code === activeFamille)?.label}
                {grille && <span className="ml-2 text-gray-300 normal-case font-normal">· grille {grille.nom}</span>}
              </h2>
            </div>

            {zonesInFamille.length === 0 && (
              <div className="text-center py-8 text-gray-300 text-sm">Aucune zone {activeFamille}xx dans cette notice</div>
            )}

            {zonesInFamille.map(z => {
              const realIdx = zones.indexOf(z)
              const isObl = (grille?.zones ?? []).find(gz => gz.code === z.code)?.obligatoire ?? false
              const isExtra = !grilleCodesInFamille.has(z.code)
              return (
                <ZoneRow key={`${z.code}-${realIdx}`} zone={z} def={ZONES_MAP[z.code]}
                  grilleZone={(grille?.zones ?? []).find(gz => gz.code === z.code)}
                  obligatoire={isObl} extraUnimarc={isExtra}
                  onChange={updated => updateZone(realIdx, updated)}
                  onDelete={() => deleteZone(realIdx)}
                  autoriteTypes={ZONE_AUTORITE_TYPES[z.code]}
                  autoriteLinked={z.id != null ? noticeLinks[z.id] ?? null : null}
                  onAutoriteChange={(a) => {
                    if (z.id == null) return
                    setNoticeLinks(prev => a ? { ...prev, [z.id!]: a } : Object.fromEntries(Object.entries(prev).filter(([k]) => k !== String(z.id))))
                  }}
                />
              )
            })}

            {available.length > 0 && (
              <div className="mt-6 pt-5 border-t border-dashed border-gray-200">
                <p className="text-xs text-gray-400 mb-3 font-medium">Ajouter un champ UNIMARC</p>
                <div className="flex flex-wrap gap-2">
                  {available.map(d => (
                    <button key={d.code} onClick={() => addZone(d.code)}
                      className="flex items-center gap-1.5 text-xs border border-gray-200 bg-white hover:border-primary hover:text-primary hover:bg-primary/5 text-gray-500 px-3 py-1.5 rounded-lg transition-colors">
                      <span className="font-mono font-bold text-primary/70">{d.code}</span>
                      <span>{d.label}</span>
                      <Plus size={11} className="opacity-50" />
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>

    {showDeriver && (
      <DeriverDialog
        mode="notice"
        noticeId={Number(id)}
        onImport={(_nid, _preview) => {
          setShowDeriver(false)
          qc.invalidateQueries({ queryKey: ["notice", id] })
          setDirty(true)
        }}
        onClose={() => setShowDeriver(false)}
      />
    )}

    <UnimarcRawModal notice={rawModal} onClose={() => setRawModal(null)} />
    </>
  )
}

// ── Sélection exemplaires pour panier ────────────────────────────────────────

function SelectExemplairesButton({ noticeId }: { noticeId: number }) {
  const { setType, toggleAll } = useSelection()
  const { data: exemplaires = [] } = useQuery({
    queryKey: ['exemplaires', noticeId],
    queryFn: () => axios.get(`/api/exemplaires/notice/${noticeId}`).then(r => r.data),
  })

  const handleSelect = () => {
    setType('exemplaire')
    const ids = exemplaires.map((e: { id: number }) => e.id)
    if (ids.length > 0) toggleAll(ids)
  }

  if (exemplaires.length === 0) return null

  return (
    <div className="px-6 pt-3">
      <button
        onClick={handleSelect}
        className="flex items-center gap-1.5 text-xs text-primary border border-primary/30 rounded-lg px-3 py-1.5 hover:bg-primary/5 transition-colors"
      >
        <CheckSquare size={13} />
        Selectionner les {exemplaires.length} exemplaires
      </button>
    </div>
  )
}

// ── Images numérisées (IIIF) ────────────────────────────────────────────────

const TYPE_CONTRAT_LABELS: Record<string, string> = {
  domaine_public: 'Domaine public',
  creative_commons: 'Creative Commons',
  licence_ouverte: 'Licence Ouverte',
  droit_auteur: "Droit d'auteur",
  licence_commerciale: 'Licence commerciale',
  usage_interne: 'Usage interne',
  autre: 'Autre',
}

const LICENCE_CC_CODES = ['CC-BY-4.0', 'CC-BY-SA-4.0', 'CC-BY-NC-4.0', 'CC-BY-NC-SA-4.0', 'CC-BY-ND-4.0', 'CC-BY-NC-ND-4.0', 'CC0-1.0']

function ContratBadge({ contrat }: { contrat: any }) {
  if (!contrat) return <span className="text-[9px] text-gray-300 italic">Sans contrat</span>
  const color = contrat.type_contrat === 'domaine_public' ? 'text-green-600 bg-green-50' :
    contrat.type_contrat === 'creative_commons' || contrat.type_contrat === 'licence_ouverte' ? 'text-blue-600 bg-blue-50' :
    contrat.type_contrat === 'usage_interne' ? 'text-orange-600 bg-orange-50' :
    'text-gray-600 bg-gray-100'
  return (
    <div className="flex items-center gap-1">
      <span className={`text-[9px] px-1.5 py-0.5 rounded-full font-medium ${color}`}>
        {TYPE_CONTRAT_LABELS[contrat.type_contrat] || contrat.type_contrat}
      </span>
      {contrat.licence_code && <span className="text-[9px] text-gray-400">{contrat.licence_code}</span>}
      {contrat.filigrane_requis && <span title="Filigrane actif"><Droplets size={10} className="text-blue-400" /></span>}
    </div>
  )
}

function ContratForm({ imageId, initial, onDone }: {
  imageId: number; initial?: any; onDone: () => void
}) {
  const uid = useId()
  const [form, setForm] = useState({
    type_contrat: initial?.type_contrat || 'droit_auteur',
    licence_code: initial?.licence_code || '',
    titulaire: initial?.titulaire || '',
    date_debut: initial?.date_debut || '',
    date_fin: initial?.date_fin || '',
    conditions: initial?.conditions || '',
    filigrane_requis: initial?.filigrane_requis || false,
    filigrane_texte: initial?.filigrane_texte || '',
  })
  const [saving, setSaving] = useState(false)
  const set = (k: string, v: any) => setForm(f => ({ ...f, [k]: v }))

  const save = async () => {
    setSaving(true)
    try {
      await axios.put(`/api/images/${imageId}/contrat`, form)
      onDone()
    } catch (e: any) {
      notifier(messageErreur(e), 'erreur')
    }
    setSaving(false)
  }

  const remove = async () => {
    if (!await demander('Supprimer le contrat de cette image ?', 'Supprimer')) return
    await axios.delete(`/api/images/${imageId}/contrat`)
    onDone()
  }

  return (
    <div className="space-y-2 p-3 bg-gray-50 rounded-lg border border-gray-200 text-xs">
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label htmlFor={`${uid}-1`} className="text-[10px] text-gray-500 font-medium">Type de contrat</label>
          <select id={`${uid}-1`} value={form.type_contrat} onChange={e => set('type_contrat', e.target.value)}
            className="w-full border border-gray-200 rounded px-2 py-1 text-xs">
            {Object.entries(TYPE_CONTRAT_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-licence`} className="text-[10px] text-gray-500 font-medium">Code licence</label>
          {form.type_contrat === 'creative_commons' ? (
            <select id={`${uid}-licence`} value={form.licence_code} onChange={e => set('licence_code', e.target.value)}
              className="w-full border border-gray-200 rounded px-2 py-1 text-xs">
              <option value="">-</option>
              {LICENCE_CC_CODES.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          ) : (
            <input id={`${uid}-licence`} value={form.licence_code} onChange={e => set('licence_code', e.target.value)}
              placeholder="Ex: LO-2.0" className="w-full border border-gray-200 rounded px-2 py-1" />
          )}
        </div>
      </div>
      <div>
        <label htmlFor={`${uid}-2`} className="text-[10px] text-gray-500 font-medium">Titulaire des droits</label>
        <input id={`${uid}-2`} value={form.titulaire} onChange={e => set('titulaire', e.target.value)}
          className="w-full border border-gray-200 rounded px-2 py-1" />
      </div>
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label htmlFor={`${uid}-3`} className="text-[10px] text-gray-500 font-medium">Date début</label>
          <input id={`${uid}-3`} type="date" value={form.date_debut} onChange={e => set('date_debut', e.target.value)}
            className="w-full border border-gray-200 rounded px-2 py-1" />
        </div>
        <div>
          <label htmlFor={`${uid}-4`} className="text-[10px] text-gray-500 font-medium">Date fin (vide = illimité)</label>
          <input id={`${uid}-4`} type="date" value={form.date_fin} onChange={e => set('date_fin', e.target.value)}
            className="w-full border border-gray-200 rounded px-2 py-1" />
        </div>
      </div>
      <div>
        <label htmlFor={`${uid}-5`} className="text-[10px] text-gray-500 font-medium">Conditions particulières</label>
        <textarea id={`${uid}-5`} value={form.conditions} onChange={e => set('conditions', e.target.value)}
          rows={2} className="w-full border border-gray-200 rounded px-2 py-1" />
      </div>
      <div className="flex items-center gap-4">
        <label className="flex items-center gap-1.5 cursor-pointer">
          <input type="checkbox" checked={form.filigrane_requis}
            onChange={e => set('filigrane_requis', e.target.checked)}
            className="rounded border-gray-300" />
          <span className="text-[10px] text-gray-600">Filigrane requis</span>
        </label>
        {form.filigrane_requis && (
          <input value={form.filigrane_texte} onChange={e => set('filigrane_texte', e.target.value)}
            placeholder="Texte filigrane (vide = texte global)" className="flex-1 border border-gray-200 rounded px-2 py-1" />
        )}
      </div>
      <div className="flex items-center gap-2 pt-1">
        <button onClick={save} disabled={saving}
          className="text-xs bg-primary text-white rounded px-3 py-1 hover:bg-primary/90 disabled:opacity-50">
          {saving ? 'Enregistrement…' : 'Enregistrer'}
        </button>
        <button onClick={() => onDone()} className="text-xs text-gray-500 hover:text-gray-700">Annuler</button>
        {initial && (
          <button onClick={remove} className="text-xs text-red-500 hover:text-red-700 ml-auto">Supprimer le contrat</button>
        )}
      </div>
    </div>
  )
}

function ImagesIIIFPanel({ noticeId }: { noticeId: number }) {
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [uploading, setUploading] = useState(false)
  const [uploadingZip, setUploadingZip] = useState(false)
  const [editId, setEditId] = useState<number | null>(null)
  const [editLegende, setEditLegende] = useState('')
  const [contratId, setContratId] = useState<number | null>(null)
  const [batchContrat, setBatchContrat] = useState(false)
  const [selectedImgs, setSelectedImgs] = useState<number[]>([])

  const { data: images = [], isLoading } = useQuery({
    queryKey: ['notice-images', noticeId],
    queryFn: () => axios.get(`/api/notices/${noticeId}/images`).then(r => r.data),
  })

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files
    if (!files) return
    setUploading(true)
    for (const file of Array.from(files)) {
      const fd = new FormData()
      fd.append('file', file)
      fd.append('legende', file.name.replace(/\.[^.]+$/, ''))
      await axios.post(`/api/notices/${noticeId}/images`, fd)
    }
    setUploading(false)
    qc.invalidateQueries({ queryKey: ['notice-images', noticeId] })
    if (fileRef.current) fileRef.current.value = ''
  }

  const handleZip = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploadingZip(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const r = await axios.post(`/api/notices/${noticeId}/images/batch`, fd)
      const d = r.data as { imported: number; errors: number }
      notifier(`${d.imported} image(s) importée(s)${d.errors ? ` : ${d.errors} erreur(s)` : ''}`, 'succes')
    } catch (err: any) {
      notifier(messageErreur(err, "Erreur lors de l'import"), 'erreur')
    }
    setUploadingZip(false)
    qc.invalidateQueries({ queryKey: ['notice-images', noticeId] })
    e.target.value = ''
  }

  const deleteMut = useMutation({
    mutationFn: (imgId: number) => axios.delete(`/api/notices/${noticeId}/images/${imgId}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notice-images', noticeId] }),
  })

  const updateMut = useMutation({
    mutationFn: ({ imgId, legende }: { imgId: number; legende: string }) =>
      axios.put(`/api/notices/${noticeId}/images/${imgId}`, { legende }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['notice-images', noticeId] }); setEditId(null) },
  })

  const toggleSelect = (id: number) =>
    setSelectedImgs(s => s.includes(id) ? s.filter(x => x !== id) : [...s, id])

  const manifestUrl = `/api/iiif/${noticeId}/manifest.json`

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-700">Images numérisées</h3>
        <div className="flex items-center gap-2">
          <a href={manifestUrl} target="_blank" rel="noopener"
            className="text-xs text-primary hover:underline">Manifeste IIIF</a>
          {images.length > 0 && (
            <button onClick={() => { setBatchContrat(!batchContrat); setSelectedImgs([]) }}
              className={`flex items-center gap-1 text-xs border rounded-lg px-3 py-1.5 ${batchContrat ? 'bg-amber-50 border-amber-300 text-amber-700' : 'border-gray-200 text-gray-600 hover:bg-gray-50'}`}>
              <Scale size={12} /> Contrats
            </button>
          )}
          <label className="flex items-center gap-1.5 text-xs text-primary border border-primary/30 rounded-lg px-3 py-1.5 hover:bg-primary/5 cursor-pointer">
            {uploading ? 'Upload…' : '+ Ajouter des fichiers'}
            <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp,image/tiff,application/pdf" multiple
              onChange={handleUpload} className="hidden" />
          </label>
          <label className="flex items-center gap-1.5 text-xs text-gray-600 border border-gray-200 rounded-lg px-3 py-1.5 hover:bg-gray-50 cursor-pointer">
            {uploadingZip ? 'Import…' : 'Import ZIP'}
            <input type="file" accept=".zip" onChange={handleZip} className="hidden" />
          </label>
        </div>
      </div>

      {/* Batch contrat */}
      {batchContrat && selectedImgs.length > 0 && (
        <div className="bg-amber-50/50 rounded-lg border border-amber-200 p-3">
          <p className="text-xs text-amber-700 mb-2 font-medium">
            Appliquer un contrat à {selectedImgs.length} image(s) sélectionnée(s)
          </p>
          <BatchContratApply noticeId={noticeId} imageIds={selectedImgs} onDone={() => {
            setBatchContrat(false)
            setSelectedImgs([])
            qc.invalidateQueries({ queryKey: ['notice-images', noticeId] })
          }} />
        </div>
      )}
      {batchContrat && selectedImgs.length === 0 && (
        <p className="text-xs text-amber-600 bg-amber-50 rounded-lg p-3">
          Cliquez sur les images pour les sélectionner, puis remplissez le contrat.
        </p>
      )}

      {isLoading ? (
        <p className="text-sm text-gray-400">Chargement…</p>
      ) : images.length === 0 ? (
        <p className="text-sm text-gray-300 text-center py-8">Aucune image numérisée. Cliquez « Ajouter » pour commencer.</p>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {images.map((img: any) => {
            const isPdf = img.mime_type === 'application/pdf'
            const selected = selectedImgs.includes(img.id)
            return (
              <div key={img.id} className={`group relative bg-gray-50 rounded-lg overflow-hidden border ${selected ? 'border-amber-400 ring-2 ring-amber-200' : 'border-gray-200'}`}>
                {batchContrat && (
                  <button onClick={() => toggleSelect(img.id)}
                    className={`absolute top-1 left-1 z-10 rounded-full p-1 ${selected ? 'bg-amber-500 text-white' : 'bg-white/80 text-gray-400'}`}>
                    <CheckSquare size={14} />
                  </button>
                )}
                {isPdf ? (
                  <a href={img.pdf_url || img.url} target="_blank" rel="noopener noreferrer"
                    className="w-full h-40 flex flex-col items-center justify-center bg-gray-100 hover:bg-gray-200 transition-colors">
                    <FileText size={32} className="text-red-500 mb-2" />
                    <span className="text-xs text-gray-500 font-medium">PDF</span>
                    <span className="text-[10px] text-gray-400 mt-0.5">{img.original_filename || 'document.pdf'}</span>
                  </a>
                ) : (
                  <img src={img.thumbnail} alt={img.legende || ''} className="w-full h-40 object-cover" />
                )}
                {/* Contrat badge */}
                <div className="absolute bottom-12 left-1">
                  <ContratBadge contrat={img.contrat} />
                </div>
                <div className="p-2">
                  {editId === img.id ? (
                    <div className="flex gap-1">
                      <input value={editLegende} onChange={e => setEditLegende(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') updateMut.mutate({ imgId: img.id, legende: editLegende }) }}
                        className="flex-1 text-xs border border-gray-200 rounded px-2 py-1" autoFocus />
                      <button onClick={() => updateMut.mutate({ imgId: img.id, legende: editLegende })}
                        className="text-xs text-primary">OK</button>
                    </div>
                  ) : (
                    <p className="text-xs text-gray-600 truncate cursor-pointer hover:text-primary"
                      onClick={() => { setEditId(img.id); setEditLegende(img.legende || '') }}>
                      {img.legende || <span className="italic text-gray-300">Sans légende</span>}
                    </p>
                  )}
                  <div className="flex items-center justify-between">
                    {!isPdf && <p className="text-[10px] text-gray-400">{img.width}×{img.height}px</p>}
                    {!batchContrat && (
                      <button onClick={() => setContratId(contratId === img.id ? null : img.id)}
                        className="text-[10px] text-gray-400 hover:text-primary flex items-center gap-0.5"
                        title="Gérer le contrat">
                        <Shield size={10} /> Contrat
                      </button>
                    )}
                  </div>
                </div>
                {/* Inline contrat form */}
                {contratId === img.id && (
                  <div className="p-2 border-t border-gray-200">
                    <ContratForm imageId={img.id} initial={img.contrat} onDone={() => {
                      setContratId(null)
                      qc.invalidateQueries({ queryKey: ['notice-images', noticeId] })
                    }} />
                  </div>
                )}
                <button onClick={async () => { if (await demander('Supprimer ce fichier ?', 'Supprimer')) deleteMut.mutate(img.id) }}
                  className="absolute top-1 right-1 opacity-0 group-hover:opacity-100 bg-red-500/80 text-white rounded-full p-1 hover:bg-red-600 transition-opacity">
                  <X size={12} />
                </button>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function BatchContratApply({ noticeId, imageIds, onDone }: {
  noticeId: number; imageIds: number[]; onDone: () => void
}) {
  const uid = useId()
  const [form, setForm] = useState({
    type_contrat: 'droit_auteur',
    licence_code: '',
    titulaire: '',
    date_debut: '',
    date_fin: '',
    conditions: '',
    filigrane_requis: false,
    filigrane_texte: '',
  })
  const [saving, setSaving] = useState(false)
  const set = (k: string, v: any) => setForm(f => ({ ...f, [k]: v }))

  const save = async () => {
    setSaving(true)
    try {
      await axios.post(`/api/notices/${noticeId}/contrats-images/batch`, {
        image_ids: imageIds, ...form,
      })
      onDone()
    } catch (e: any) {
      notifier(messageErreur(e), 'erreur')
    }
    setSaving(false)
  }

  return (
    <div className="space-y-2 text-xs mt-2">
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label htmlFor={`${uid}-1`} className="text-[10px] text-gray-500 font-medium">Type de contrat</label>
          <select id={`${uid}-1`} value={form.type_contrat} onChange={e => set('type_contrat', e.target.value)}
            className="w-full border border-gray-200 rounded px-2 py-1 text-xs">
            {Object.entries(TYPE_CONTRAT_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${uid}-licence`} className="text-[10px] text-gray-500 font-medium">Code licence</label>
          {form.type_contrat === 'creative_commons' ? (
            <select id={`${uid}-licence`} value={form.licence_code} onChange={e => set('licence_code', e.target.value)}
              className="w-full border border-gray-200 rounded px-2 py-1 text-xs">
              <option value="">-</option>
              {LICENCE_CC_CODES.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          ) : (
            <input id={`${uid}-licence`} value={form.licence_code} onChange={e => set('licence_code', e.target.value)}
              placeholder="Ex: LO-2.0" className="w-full border border-gray-200 rounded px-2 py-1" />
          )}
        </div>
      </div>
      <div>
        <label htmlFor={`${uid}-2`} className="text-[10px] text-gray-500 font-medium">Titulaire des droits</label>
        <input id={`${uid}-2`} value={form.titulaire} onChange={e => set('titulaire', e.target.value)}
          className="w-full border border-gray-200 rounded px-2 py-1" />
      </div>
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label htmlFor={`${uid}-3`} className="text-[10px] text-gray-500 font-medium">Date début</label>
          <input id={`${uid}-3`} type="date" value={form.date_debut} onChange={e => set('date_debut', e.target.value)}
            className="w-full border border-gray-200 rounded px-2 py-1" />
        </div>
        <div>
          <label htmlFor={`${uid}-4`} className="text-[10px] text-gray-500 font-medium">Date fin</label>
          <input id={`${uid}-4`} type="date" value={form.date_fin} onChange={e => set('date_fin', e.target.value)}
            className="w-full border border-gray-200 rounded px-2 py-1" />
        </div>
      </div>
      <div className="flex items-center gap-4">
        <label className="flex items-center gap-1.5 cursor-pointer">
          <input type="checkbox" checked={form.filigrane_requis}
            onChange={e => set('filigrane_requis', e.target.checked)}
            className="rounded border-gray-300" />
          <span className="text-[10px] text-gray-600">Filigrane requis</span>
        </label>
        {form.filigrane_requis && (
          <input value={form.filigrane_texte} onChange={e => set('filigrane_texte', e.target.value)}
            placeholder="Texte filigrane" className="flex-1 border border-gray-200 rounded px-2 py-1" />
        )}
      </div>
      <button onClick={save} disabled={saving || imageIds.length === 0}
        className="text-xs bg-amber-600 text-white rounded px-3 py-1.5 hover:bg-amber-700 disabled:opacity-50">
        {saving ? 'Application…' : `Appliquer à ${imageIds.length} image(s)`}
      </button>
    </div>
  )
}
