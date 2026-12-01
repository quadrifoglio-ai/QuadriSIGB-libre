/**
 * Barre flottante en bas de page quand des items sont sélectionnés.
 * Permet d'ajouter au panier ou d'exécuter des actions en masse directement.
 */
import { useState, useId } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { ShoppingBasket, X, Plus, ChevronDown, Zap } from "lucide-react"
import axios from "axios"
import { useSelection } from "../contexts/SelectionContext"
import { notifier } from '../lib/dialogue'

interface Props {
  typeEntite: string
}

/** Une option de liste déroulante : la valeur envoyée, le texte lu par l'agent. */
type Option = string | { value: string; label: string }

interface Champ { key: string; label: string; type?: string; options?: Option[] }
interface ActionLot { label: string; action: string; fields: Champ[]; defaultParams?: Record<string, unknown> }

const valeurOption = (o: Option) => (typeof o === 'string' ? o : o.value)
const texteOption = (o: Option) => (typeof o === 'string' ? o : o.label)

const ACTIONS: Record<string, ActionLot[]> = {
  notice: [
    { label: "Changer le statut", action: "set_statut", fields: [{ key: "valeur", label: "Statut", options: ["en_cours","valide"] }] },
    { label: "Changer le type", action: "set_type_doc", fields: [{ key: "valeur", label: "Type", options: ["monographie","periodique","dvd","numerique","manuscrit","carte"] }] },
    { label: "Modifier une zone", action: "set_zone", fields: [
      { key: "zone", label: "Code zone (ex: 210)" },
      { key: "sous_zone", label: "Sous-zone (ex: c)" },
      { key: "valeur", label: "Nouvelle valeur" },
    ]},
    { label: "Supprimer", action: "supprimer", fields: [] },
  ],
  usager: [
    { label: "Changer le statut", action: "set_statut", fields: [{ key: "valeur", label: "Statut", options: ["actif","inactif","en_attente"] }] },
    { label: "Prolonger l\u2019abonnement", action: "prolonger_abonnement", fields: [{ key: "jours", label: "Nombre de jours", type: "number" }] },
    { label: "Suspendre", action: "suspendre", fields: [
      { key: "jours", label: "Dur\u00e9e (jours)", type: "number" },
      { key: "motif", label: "Motif" },
    ]},
  ],
  exemplaire: [
    { label: "Changer le statut", action: "set_statut", fields: [{ key: "valeur", label: "Statut", options: ["disponible","en_traitement","perdue","desherbee"] }] },
    { label: "Changer la localisation", action: "set_localisation", fields: [{ key: "valeur", label: "Localisation" }] },
    { label: "Changer la section", action: "set_section", fields: [{ key: "valeur", label: "Section" }] },
    { label: "Activer le fonds flottant", action: "set_flottant", fields: [], defaultParams: { flottant: true } },
    { label: "D\u00e9sactiver le fonds flottant", action: "set_flottant", fields: [], defaultParams: { flottant: false } },
    { label: "D\u00e9sherber", action: "desherber", fields: [] },
    { label: "Supprimer", action: "supprimer", fields: [] },
  ],
  autorite: [
    { label: "Changer le statut", action: "set_statut", fields: [{ key: "valeur", label: "Statut", options: ["validee","provisoire","supprimee"] }] },
  ],
}

export default function PanierBar({ typeEntite }: Props) {
  const uid = useId()
  const { count, selection, clear } = useSelection()
  const qc = useQueryClient()
  const [openPanier, setOpenPanier] = useState(false)
  const [openAction, setOpenAction] = useState(false)
  const [newName, setNewName] = useState("")
  const [creating, setCreating] = useState(false)
  const [selectedAction, setSelectedAction] = useState("")
  const [params, setParams] = useState<Record<string, string>>({})
  const [executing, setExecuting] = useState(false)

  const { data: typesCote = [] } = useQuery<{ code: string; libelle: string }[]>({
    queryKey: ["types-cote"],
    queryFn: () => axios.get("/api/exemplaires/refs/types-cote").then(r => r.data),
    enabled: typeEntite === "exemplaire",
  })

  const { data: zonesLocales = [] } = useQuery<{ numero: number; libelle: string; valeurs: { valeur: string }[] }[]>({
    queryKey: ["zones-locales-exemplaire"],
    queryFn: () => axios.get("/api/zones-locales-exemplaire").then(r => r.data),
    enabled: typeEntite === "exemplaire",
  })

  const actionsReferentiels: ActionLot[] = typeEntite !== "exemplaire" ? [] : [
    {
      label: "Changer le type de cote", action: "set_cote_type",
      fields: [{ key: "valeur", label: "Type de cote",
                 options: typesCote.map(t => ({ value: t.code, label: t.libelle })) }],
    },
    {
      label: "Envoyer en localisation temporaire", action: "set_localisation_temporaire",
      fields: [
        { key: "valeur", label: "Localisation temporaire (vide = retour au rayon)" },
        { key: "date_fin", label: "Retour prévu le", type: "date" },
        { key: "motif", label: "Motif" },
      ],
    },
    ...zonesLocales.map(zone => ({
      label: `Renseigner « ${zone.libelle} »`,
      action: `set_zone_locale_${zone.numero}`,
      fields: [{ key: "valeur", label: zone.libelle, options: zone.valeurs.map(v => v.valeur) }],
    })),
  ]

  const { data: paniers = [] } = useQuery({
    queryKey: ["paniers", typeEntite],
    queryFn: () => axios.get("/api/paniers").then(r =>
      r.data.filter((p: any) => p.type_entite === typeEntite)
    ),
    enabled: count > 0,
  })

  const addToExisting = async (panierIdArg: number) => {
    await axios.post(`/api/paniers/${panierIdArg}/items`, { item_ids: Array.from(selection.ids) })
    qc.invalidateQueries({ queryKey: ["paniers"] })
    setOpenPanier(false)
    clear()
  }

  const createAndAdd = async () => {
    if (!newName.trim()) return
    const res = await axios.post("/api/paniers", { nom: newName.trim(), type_entite: typeEntite })
    await axios.post(`/api/paniers/${res.data.id}/items`, { item_ids: Array.from(selection.ids) })
    qc.invalidateQueries({ queryKey: ["paniers"] })
    setNewName(""); setCreating(false); setOpenPanier(false); clear()
  }

  const executeAction = async () => {
    const act = actions.find(a => a.label === selectedAction)
    if (!act) return
    setExecuting(true)
    try {
      // Créer un panier temporaire, y mettre les items, exécuter l'action, supprimer le panier
      const res = await axios.post("/api/paniers", { nom: `__tmp_${Date.now()}`, type_entite: typeEntite })
      const tmpId = res.data.id
      await axios.post(`/api/paniers/${tmpId}/items`, { item_ids: Array.from(selection.ids) })
      await axios.post(`/api/paniers/${tmpId}/actions`, { action: act.action, params: { ...act.defaultParams, ...params } })
      await axios.delete(`/api/paniers/${tmpId}`)
      qc.invalidateQueries()
      setOpenAction(false); setSelectedAction(""); setParams({}); clear()
    } catch (err: any) {
      notifier(err?.response?.data?.detail || "Erreur lors de l'exécution", 'erreur')
    }
    setExecuting(false)
  }

  // Les actions sur les exemplaires empruntent leurs listes aux référentiels :
  // les systèmes de cotation sont fixes, les zones locales portent le nom et les
  // valeurs que l'établissement leur a donnés.
  const actions = [...(ACTIONS[typeEntite] ?? []), ...actionsReferentiels]
  const currentAction = actions.find(a => a.label === selectedAction)

  if (count === 0) return null

  return (
    <>
    <div className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 flex items-center gap-3 bg-gray-900 text-white px-5 py-3 rounded-2xl shadow-2xl">
      <span className="text-sm font-medium">{count} sélectionné{count > 1 ? "s" : ""}</span>

      {/* Bouton Actions en masse */}
      {actions.length > 0 && (
        <button
          onClick={() => { setOpenAction(true); setOpenPanier(false); setSelectedAction(""); setParams({}) }}
          className="flex items-center gap-1.5 bg-amber-500 text-white px-3 py-1.5 rounded-lg text-sm font-medium hover:bg-amber-600"
        >
          <Zap size={13} /> Actions
        </button>
      )}

      {/* Bouton Panier */}
      <div className="relative">
        <button
          onClick={() => { setOpenPanier(o => !o); setOpenAction(false) }}
          className="flex items-center gap-1.5 bg-white/10 text-white px-3 py-1.5 rounded-lg text-sm font-medium hover:bg-white/20"
        >
          <ShoppingBasket size={13} /> Panier <ChevronDown size={11} />
        </button>

        {openPanier && (
          <div className="absolute bottom-full mb-2 left-0 bg-white rounded-xl shadow-2xl border border-gray-100 min-w-52 overflow-hidden">
            {paniers.length > 0 && (
              <>
                <p className="text-xs text-gray-400 px-3 pt-2 pb-1 uppercase tracking-wide">Paniers existants</p>
                {paniers.map((p: any) => (
                  <button key={p.id} onClick={() => addToExisting(p.id)}
                    className="w-full text-left px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 flex items-center justify-between">
                    <span>{p.nom}</span>
                    <span className="text-xs text-gray-400">{p.nb_items} items</span>
                  </button>
                ))}
                <div className="border-t border-gray-100" />
              </>
            )}
            {!creating ? (
              <button onClick={() => setCreating(true)}
                className="w-full text-left px-3 py-2 text-sm text-primary hover:bg-primary/5 flex items-center gap-2">
                <Plus size={13} /> Nouveau panier
              </button>
            ) : (
              <div className="p-2 flex gap-1">
                <input autoFocus value={newName} onChange={e => setNewName(e.target.value)}
                  onKeyDown={e => { if (e.key === "Enter") createAndAdd(); if (e.key === "Escape") setCreating(false) }}
                  placeholder="Nom du panier\u2026"
                  className="flex-1 text-sm border border-gray-200 rounded px-2 py-1 text-gray-800 focus:outline-none focus:border-primary" />
                <button onClick={createAndAdd} className="px-2 py-1 bg-primary text-white rounded text-xs">OK</button>
              </div>
            )}
          </div>
        )}
      </div>

      <button onClick={clear} className="text-white/50 hover:text-white p-1">
        <X size={15} />
      </button>
    </div>

    {/* Dialog Actions en masse */}
    {openAction && (
      <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/40 p-4">
        <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-gray-900 flex items-center gap-2">
              <Zap size={16} className="text-amber-500" />
              Action sur {count} élément{count > 1 ? "s" : ""}
            </h2>
            <button onClick={() => setOpenAction(false)} className="p-1.5 rounded hover:bg-gray-100 text-gray-400">
              <X size={18} />
            </button>
          </div>

          <select value={selectedAction} onChange={e => { setSelectedAction(e.target.value); setParams({}) }}
            className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary">
            <option value="">Choisir une action</option>
            {actions.map(a => <option key={a.label} value={a.label}>{a.label}</option>)}
          </select>

          {currentAction && currentAction.fields.map(f => (
            <div key={f.key}>
              <label htmlFor={`${uid}-${f.key}`} className="block text-xs text-gray-500 mb-1">{f.label}</label>
              {f.options ? (
                <select id={`${uid}-${f.key}`} value={params[f.key] ?? ""} onChange={e => setParams(p => ({ ...p, [f.key]: e.target.value }))}
                  className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary">
                  <option value="">Choisir</option>
                  {f.options.map(o => (
                    <option key={valeurOption(o)} value={valeurOption(o)}>{texteOption(o)}</option>
                  ))}
                </select>
              ) : (
                <input id={`${uid}-${f.key}`} type={f.type ?? "text"} value={params[f.key] ?? ""}
                  onChange={e => setParams(p => ({ ...p, [f.key]: e.target.value }))}
                  className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary" />
              )}
            </div>
          ))}

          {currentAction && currentAction.fields.length === 0 && (
            <p className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">
              Cette action est irréversible.
            </p>
          )}

          <div className="flex gap-2 pt-1">
            <button
              onClick={executeAction}
              disabled={!selectedAction || executing}
              className="flex-1 flex items-center justify-center gap-2 py-2.5 bg-amber-500 text-white rounded-lg text-sm font-medium hover:bg-amber-600 disabled:opacity-40">
              <Zap size={14} />
              {executing ? "Exécution\u2026" : "Exécuter"}
            </button>
            <button onClick={() => setOpenAction(false)} className="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200">
              Annuler
            </button>
          </div>
        </div>
      </div>
    )}
    </>
  )
}
