/**
 * Menu contextuel déclenché au clic sur le bouton ⋮ de chaque ligne.
 * Usage: <RowMenu type="notice" id={n.id} label={n.titre} />
 */
import { useEffect, useRef, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { MoreVertical, ShoppingBasket, Plus } from "lucide-react"
import axios from "axios"

interface Props {
  type: string
  id: number
  label?: string
}

export function RowMenu({ type, id, label }: Props) {
  const [open, setOpen] = useState(false)
  const [creating, setCreating] = useState(false)
  const [newName, setNewName] = useState("")
  const ref = useRef<HTMLDivElement>(null)
  const qc = useQueryClient()

  const { data: paniers = [] } = useQuery({
    queryKey: ["paniers", type],
    queryFn: () => axios.get("/api/paniers").then(r =>
      r.data.filter((p: any) => p.type_entite === type)
    ),
    enabled: open,
  })

  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false); setCreating(false); setNewName("")
      }
    }
    document.addEventListener("mousedown", close)
    return () => document.removeEventListener("mousedown", close)
  }, [open])

  const addTo = async (panierId: number) => {
    await axios.post(`/api/paniers/${panierId}/items`, { item_ids: [id] })
    qc.invalidateQueries({ queryKey: ["paniers"] })
    setOpen(false)
  }

  const createAndAdd = async () => {
    if (!newName.trim()) return
    const res = await axios.post("/api/paniers", { nom: newName.trim(), type_entite: type })
    await axios.post(`/api/paniers/${res.data.id}/items`, { item_ids: [id] })
    qc.invalidateQueries({ queryKey: ["paniers"] })
    setOpen(false); setCreating(false); setNewName("")
  }

  return (
    <div ref={ref} className="relative" onClick={e => e.stopPropagation()}>
      <button
        onClick={() => setOpen(o => !o)}
        className="p-1.5 rounded hover:bg-gray-100 text-gray-300 hover:text-gray-600 transition-colors"
        title="Actions"
      >
        <MoreVertical size={14} />
      </button>

      {open && (
        <div className="absolute right-0 top-full mt-1 bg-white rounded-xl shadow-2xl border border-gray-100 min-w-52 z-50 py-1 overflow-hidden">
          <p className="text-xs text-gray-400 px-3 pt-1.5 pb-1 flex items-center gap-1.5 border-b border-gray-50 mb-1">
            <ShoppingBasket size={11} />
            <span className="truncate">{label ?? `#${id}`}</span>
          </p>

          {paniers.length > 0 ? (
            paniers.map((p: any) => (
              <button key={p.id} onClick={() => addTo(p.id)}
                className="w-full text-left px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 flex items-center justify-between gap-3">
                <span className="truncate">Ajouter à «{p.nom}»</span>
                <span className="text-xs text-gray-400 shrink-0">{p.nb_items}</span>
              </button>
            ))
          ) : (
            <p className="px-3 py-2 text-xs text-gray-400 italic">Aucun panier {type}</p>
          )}

          <div className="border-t border-gray-100 mt-1 pt-1">
            {!creating ? (
              <button onClick={() => setCreating(true)}
                className="w-full text-left px-3 py-2 text-sm text-primary hover:bg-primary/5 flex items-center gap-2">
                <Plus size={13} /> Nouveau panier
              </button>
            ) : (
              <div className="p-2 flex gap-1">
                <input autoFocus value={newName} onChange={e => setNewName(e.target.value)}
                  onKeyDown={e => { if (e.key === "Enter") createAndAdd(); if (e.key === "Escape") setCreating(false) }}
                  placeholder="Nom du panier…"
                  className="flex-1 text-sm border border-gray-200 rounded px-2 py-1 text-gray-800 focus:outline-none focus:border-primary" />
                <button onClick={createAndAdd}
                  className="px-2 py-1 bg-primary text-white rounded text-xs font-medium">OK</button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

// Compat : showContextMenu désactivé (remplacé par RowMenu)
export function showContextMenu(_e: React.MouseEvent, _item: any) {}
export function ContextMenuProvider() { return null }
