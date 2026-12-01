/**
 * Panneau notices analytiques : affiche les relations parent/enfant d'une notice.
 * Permet d'ajouter une notice fille (par recherche), de supprimer un lien.
 */
import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import axios from "axios"
import { Plus, X, ChevronUp, ChevronDown, BookOpen, Search, ArrowUpRight } from "lucide-react"

interface Relation {
  relation_id: number
  notice_id: number
  titre: string | null
  type_doc: string | null
  position: number
}

export default function RelationsPanel({ noticeId }: { noticeId: number }) {
  const qc = useQueryClient()
  const [searchQ, setSearchQ] = useState("")
  const [searchResults, setSearchResults] = useState<any[]>([])
  const [searching, setSearching] = useState(false)
  const [showAdd, setShowAdd] = useState(false)

  const { data: children = [] } = useQuery<Relation[]>({
    queryKey: ["notice-children", noticeId],
    queryFn: () => axios.get(`/api/notices/${noticeId}/children`).then(r => r.data),
  })

  const { data: parents = [] } = useQuery<Relation[]>({
    queryKey: ["notice-parents", noticeId],
    queryFn: () => axios.get(`/api/notices/${noticeId}/parents`).then(r => r.data),
  })

  const addChild = useMutation({
    mutationFn: (childId: number) =>
      axios.post(`/api/notices/${noticeId}/children`, {
        child_id: childId,
        position: children.length,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notice-children", noticeId] })
      setSearchResults([])
      setSearchQ("")
      setShowAdd(false)
    },
  })

  const removeRelation = useMutation({
    mutationFn: (relationId: number) =>
      axios.delete(`/api/notices/${noticeId}/relations/${relationId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notice-children", noticeId] })
      qc.invalidateQueries({ queryKey: ["notice-parents", noticeId] })
    },
  })

  const doSearch = async () => {
    if (!searchQ.trim()) return
    setSearching(true)
    try {
      const r = await axios.get("/api/search", { params: { q: searchQ, limit: 10 } })
      setSearchResults((r.data.hits ?? r.data.results ?? []).filter((h: any) => h.id !== noticeId))
    } finally {
      setSearching(false)
    }
  }

  return (
    <div className="p-6 max-w-3xl">
      {/* Parents (notices mères) */}
      {parents.length > 0 && (
        <div className="mb-8">
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3 flex items-center gap-2">
            <ArrowUpRight size={13} /> Fait partie de
          </h3>
          <div className="space-y-1">
            {parents.map(p => (
              <div key={p.relation_id} className="flex items-center gap-3 bg-blue-50/50 rounded-lg px-4 py-2.5">
                <BookOpen size={14} className="text-blue-400 shrink-0" />
                <Link to={`/notices/${p.notice_id}`} className="flex-1 text-sm text-primary hover:underline">
                  {p.titre || <span className="italic text-gray-400">Sans titre</span>}
                </Link>
                {p.type_doc && (
                  <span className="text-xs bg-blue-100 text-blue-600 px-2 py-0.5 rounded-full">{p.type_doc}</span>
                )}
                <button onClick={() => removeRelation.mutate(p.relation_id)}
                  className="p-1 rounded hover:bg-red-50 text-gray-300 hover:text-red-400">
                  <X size={13} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Enfants (parties constitutives) */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-2">
            <BookOpen size={13} /> Parties constitutives
            {children.length > 0 && (
              <span className="bg-primary/10 text-primary text-xs rounded-full px-1.5">{children.length}</span>
            )}
          </h3>
          <button onClick={() => setShowAdd(!showAdd)}
            className="flex items-center gap-1 text-xs text-primary hover:text-primary/70">
            <Plus size={13} /> Ajouter une partie
          </button>
        </div>

        {/* Recherche pour ajouter */}
        {showAdd && (
          <div className="mb-4 bg-gray-50 rounded-xl p-4">
            <form onSubmit={e => { e.preventDefault(); doSearch() }} className="flex gap-2">
              <div className="relative flex-1">
                <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                <input
                  value={searchQ}
                  onChange={e => setSearchQ(e.target.value)}
                  placeholder="Rechercher une notice à lier…"
                  autoFocus
                  className="w-full pl-9 pr-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:border-primary"
                />
              </div>
              <button type="submit" disabled={searching}
                className="px-4 py-2 bg-primary text-white rounded-lg text-sm hover:bg-primary/90">
                {searching ? "…" : "Chercher"}
              </button>
            </form>
            {searchResults.length > 0 && (
              <div className="mt-3 divide-y divide-gray-100 bg-white rounded-lg border border-gray-100 overflow-hidden">
                {searchResults.map((r: any) => (
                  <button key={r.id} onClick={() => addChild.mutate(r.id)}
                    className="w-full text-left px-4 py-2.5 text-sm hover:bg-gray-50 flex items-center gap-3">
                    <Plus size={13} className="text-primary shrink-0" />
                    <span className="flex-1 truncate">{r.titre || r.title || `#${r.id}`}</span>
                    <span className="text-xs text-gray-400">{r.type_doc}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Liste des enfants */}
        {children.length > 0 ? (
          <div className="space-y-1">
            {children.map((c, i) => (
              <div key={c.relation_id} className="flex items-center gap-3 bg-white border border-gray-100 rounded-lg px-4 py-2.5">
                <span className="text-xs text-gray-400 w-6 text-right shrink-0">{i + 1}.</span>
                <BookOpen size={14} className="text-gray-300 shrink-0" />
                <Link to={`/notices/${c.notice_id}`} className="flex-1 text-sm text-primary hover:underline truncate">
                  {c.titre || <span className="italic text-gray-400">Sans titre</span>}
                </Link>
                {c.type_doc && (
                  <span className="text-xs bg-gray-100 text-gray-500 px-2 py-0.5 rounded-full">{c.type_doc}</span>
                )}
                <button onClick={() => removeRelation.mutate(c.relation_id)}
                  className="p-1 rounded hover:bg-red-50 text-gray-300 hover:text-red-400">
                  <X size={13} />
                </button>
              </div>
            ))}
          </div>
        ) : (
          <div className="py-12 text-center text-gray-300 text-sm border-2 border-dashed border-gray-100 rounded-xl">
            <BookOpen size={32} className="mx-auto mb-2 opacity-30" />
            Aucune partie constitutive liée à cette notice
          </div>
        )}
      </div>
    </div>
  )
}
