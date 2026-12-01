import { useState } from "react"
import { BookOpen } from "lucide-react"

interface Props {
  isbn?: string | null
  noticeId?: number | null
  titre?: string | null
  size?: "S" | "M" | "L"
  className?: string
}

const BG_COLORS = [
  'bg-blue-100 text-blue-400',
  'bg-amber-100 text-amber-500',
  'bg-emerald-100 text-emerald-400',
  'bg-purple-100 text-purple-400',
  'bg-rose-100 text-rose-400',
  'bg-cyan-100 text-cyan-400',
  'bg-orange-100 text-orange-400',
]

function hashColor(id: number | null | undefined) {
  return BG_COLORS[(id ?? 0) % BG_COLORS.length]
}

export default function BookCover({ isbn, noticeId, titre, size = "M", className = "" }: Props) {
  const [failed, setFailed] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [localFailed, setLocalFailed] = useState(false)

  const clean = isbn?.replace(/[-\s]/g, "").match(/\d{10,13}/)?.[0]

  const placeholder = (
    <div className={`flex flex-col items-center justify-center rounded ${hashColor(noticeId)} ${className}`}>
      <BookOpen size={size === "S" ? 14 : size === "M" ? 20 : 28} />
      {titre && size !== "S" && (
        <span className="text-[8px] leading-tight text-center px-1 mt-1 text-gray-900 line-clamp-2">{titre}</span>
      )}
    </div>
  )

  // Priorité 1 : couverture locale par notice_id
  if (noticeId && !localFailed) {
    return (
      <>
        {!loaded && placeholder}
        <img
          src={`/api/cover/notice/${noticeId}`}
          alt={titre || "Couverture"}
          className={`rounded object-cover ${className} ${loaded ? "" : "hidden"}`}
          onLoad={e => {
            const img = e.target as HTMLImageElement
            if (img.naturalWidth <= 1) { setLocalFailed(true); setLoaded(false) }
            else setLoaded(true)
          }}
          onError={() => { setLocalFailed(true); setLoaded(false) }}
        />
      </>
    )
  }

  // Priorité 2 : couverture par ISBN (sources externes)
  if (!clean || failed) return placeholder

  return (
    <>
      {!loaded && placeholder}
      <img
        src={`/api/cover/${clean}`}
        alt={titre || "Couverture"}
        className={`rounded object-cover ${className} ${loaded ? "" : "hidden"}`}
        onLoad={e => {
          // Sans couverture connue, la route renvoie une image d'un pixel : l'icône reste.
          if ((e.target as HTMLImageElement).naturalWidth <= 1) setFailed(true)
          else setLoaded(true)
        }}
        onError={() => setFailed(true)}
      />
    </>
  )
}
