/**
 * Éditeur de cotes : modifier les cotes d'un panier d'exemplaires puis imprimer les étiquettes.
 */
import { useState } from "react"
import { useParams, useNavigate } from "react-router-dom"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import axios from "axios"
import { ChevronLeft, Save, Printer } from "lucide-react"
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

interface ExemplaireItem {
  id: number
  cote: string
  code_barres: string | null
  titre: string | null
  localisation: string | null
}

export default function CoteEditor() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [edits, setEdits] = useState<Record<number, string>>({})
  const [saved, setSaved] = useState(false)

  const { data, isLoading } = useQuery({
    queryKey: ["panier-cotes", id],
    queryFn: () => axios.get(`/api/paniers/${id}/items`).then(r => r.data),
    enabled: !!id,
  })

  const saveMut = useMutation({
    mutationFn: async () => {
      const updates = Object.entries(edits)
      await Promise.all(
        updates.map(([exId, cote]) =>
          axios.put(`/api/exemplaires/${exId}`, { cote })
        )
      )
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["panier-cotes", id] })
      setEdits({})
      setSaved(true)
      setTimeout(() => setSaved(false), 3000)
    },
  })

  const items: ExemplaireItem[] = data?.items ?? []
  const { sorted: itemsSorted, sort, toggle: sortBy } = useSort<ExemplaireItem>(items)

  if (isLoading) return <div className="p-8 text-gray-400 text-sm">Chargement…</div>
  if (!data || data.panier?.type_entite !== "exemplaire") {
    return <div className="p-8 text-red-500 text-sm">Ce panier n'est pas un panier d'exemplaires.</div>
  }

  const hasEdits = Object.keys(edits).length > 0

  return (
    <div className="p-8 max-w-3xl mx-auto">
      <div className="flex items-center gap-4 mb-6">
        <button onClick={() => navigate(`/paniers/${id}`)} className="p-1.5 rounded hover:bg-gray-100 text-gray-400">
          <ChevronLeft size={18} />
        </button>
        <div className="flex-1">
          <h1 className="text-xl font-bold text-gray-900">Éditeur de cotes</h1>
          <p className="text-xs text-gray-400 mt-0.5">Panier «{data.panier.nom}» : {items.length} exemplaire{items.length !== 1 ? "s" : ""}</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => saveMut.mutate()}
            disabled={!hasEdits}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium ${
              hasEdits ? "bg-primary text-white shadow-btn hover:bg-primary/90" : "bg-gray-100 text-gray-400 cursor-not-allowed"
            }`}>
            <Save size={14} />
            Enregistrer
          </button>
          <button
            onClick={() => window.open(`/api/etiquettes/pdf/panier/${id}?format=dos&contenu=cote`, "_blank")}
            className="flex items-center gap-2 px-4 py-2 border border-gray-200 text-gray-700 rounded-lg text-sm hover:bg-gray-50">
            <Printer size={14} className="text-primary" />
            Imprimer les étiquettes
          </button>
        </div>
      </div>

      {saved && (
        <div className="mb-4 bg-green-50 border border-green-200 text-green-700 px-4 py-2.5 rounded-xl text-sm">
          Cotes enregistrées avec succès.
        </div>
      )}

      <div className="bg-white rounded-2xl shadow-card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100">
            <tr>
              <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide w-12">#</th>
              <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={sortBy} className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide" />
              <SortHeader label="Code-barres" sortKey="code_barres" sort={sort} onSort={sortBy} className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide" />
              <SortHeader label="Cote" sortKey="cote" sort={sort} onSort={sortBy} className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide w-48" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {itemsSorted.map((ex, i) => {
              const currentCote = edits[ex.id] ?? ex.cote ?? ""
              const isEdited = ex.id in edits
              return (
                <tr key={ex.id} className={isEdited ? "bg-amber-50/50" : "hover:bg-gray-50"}>
                  <td className="px-4 py-2.5 text-xs text-gray-400">{i + 1}</td>
                  <td className="px-4 py-2.5 text-gray-700 truncate max-w-xs">
                    {ex.titre || <span className="italic text-gray-300">Sans titre</span>}
                  </td>
                  <td className="px-4 py-2.5">
                    {ex.code_barres
                      ? <span className="font-mono text-xs bg-gray-50 border border-gray-200 px-2 py-0.5 rounded">{ex.code_barres}</span>
                      : <span className="text-gray-300">-</span>}
                  </td>
                  <td className="px-4 py-2.5">
                    <input
                      value={currentCote}
                      onChange={e => setEdits(prev => ({ ...prev, [ex.id]: e.target.value }))}
                      className={`w-full text-sm border rounded-lg px-3 py-1.5 focus:outline-none focus:border-primary ${
                        isEdited ? "border-amber-300 bg-amber-50" : "border-gray-200"
                      }`}
                    />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
