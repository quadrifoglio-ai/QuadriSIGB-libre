import { createContext, useContext, useState, ReactNode } from "react"

interface SelectionState {
  type: string
  ids: Set<number>
}

interface SelectionCtx {
  selection: SelectionState
  setType: (t: string) => void
  toggle: (id: number) => void
  toggleAll: (ids: number[]) => void
  clear: () => void
  isSelected: (id: number) => boolean
  count: number
}

const Ctx = createContext<SelectionCtx | null>(null)

export function SelectionProvider({ children }: { children: ReactNode }) {
  const [selection, setSelection] = useState<SelectionState>({ type: "", ids: new Set() })

  const setType = (t: string) => setSelection({ type: t, ids: new Set() })

  const toggle = (id: number) => setSelection(s => {
    const ids = new Set(s.ids)
    if (ids.has(id)) ids.delete(id); else ids.add(id)
    return { ...s, ids }
  })

  const toggleAll = (ids: number[]) => setSelection(s => {
    const allSelected = ids.every(id => s.ids.has(id))
    const next = new Set(s.ids)
    if (allSelected) ids.forEach(id => next.delete(id))
    else ids.forEach(id => next.add(id))
    return { ...s, ids: next }
  })

  const clear = () => setSelection(s => ({ ...s, ids: new Set() }))
  const isSelected = (id: number) => selection.ids.has(id)

  return (
    <Ctx.Provider value={{ selection, setType, toggle, toggleAll, clear, isSelected, count: selection.ids.size }}>
      {children}
    </Ctx.Provider>
  )
}

export const useSelection = () => {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error("useSelection must be inside SelectionProvider")
  return ctx
}
