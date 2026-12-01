import { useEffect } from "react"
import { X, Download } from "lucide-react"

/** Modale UNIMARC brut partagée (catalogue + éditeur) : téléchargement, fermeture
 *  sur Échap / clic hors zone, retour à la ligne, redimensionnable. */
export default function UnimarcRawModal({ notice, onClose }: {
  notice: { id: number; titre: string; raw: string } | null
  onClose: () => void
}) {
  useEffect(() => {
    if (!notice) return
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose() }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [notice, onClose])

  if (!notice) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div onClick={e => e.stopPropagation()}
        className="bg-white rounded-2xl shadow-2xl w-[64rem] max-w-[95vw] h-[80vh] max-h-[90vh] min-w-[24rem] min-h-[12rem] flex flex-col resize overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
          <div>
            <h2 className="font-semibold text-gray-900">UNIMARC brut</h2>
            <p className="text-xs text-gray-400 mt-0.5">{notice.titre}</p>
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={() => {
                const blob = new Blob([notice.raw], { type: "text/plain;charset=utf-8" })
                const url = URL.createObjectURL(blob)
                const a = document.createElement("a")
                a.href = url; a.download = `unimarc_${notice.id}.txt`; a.click()
                URL.revokeObjectURL(url)
              }}
              title="Télécharger pour l'ouvrir dans un éditeur de texte"
              className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50">
              <Download size={14} /> Télécharger
            </button>
            <button onClick={onClose} className="p-1.5 rounded hover:bg-gray-100 text-gray-400">
              <X size={18} />
            </button>
          </div>
        </div>
        <pre className="flex-1 overflow-auto p-6 text-xs font-mono text-gray-700 bg-gray-50 rounded-b-2xl leading-relaxed whitespace-pre-wrap break-words">
          {notice.raw}
        </pre>
      </div>
    </div>
  )
}
