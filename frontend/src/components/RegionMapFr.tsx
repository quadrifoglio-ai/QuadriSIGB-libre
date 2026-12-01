import { useState } from 'react'
import regionsData from '../data/regions_fr.json'

type RegionInfo = { nom: string; d: string; code_insee: string }
const regions = regionsData as Record<string, RegionInfo>

interface Props {
  selected?: string | null
  counts?: Record<string, number>
  onSelect?: (code: string | null) => void
  className?: string
}

export default function RegionMapFr({ selected, counts, onSelect, className }: Props) {
  const [hover, setHover] = useState<string | null>(null)

  const handleClick = (code: string) => {
    if (onSelect) onSelect(selected === code ? null : code)
  }

  const max = counts ? Math.max(1, ...Object.values(counts)) : 0
  const fillFor = (code: string): string => {
    if (selected === code) return '#D2961F'
    if (hover === code) return '#E5C572'
    if (counts && counts[code]) {
      // intensité proportionnelle
      const intensity = counts[code] / max
      const alpha = 0.15 + intensity * 0.55
      return `rgba(210, 150, 31, ${alpha.toFixed(2)})`
    }
    return '#F0F0EC'
  }

  return (
    <div className={className}>
      <svg viewBox="0 0 800 850" className="w-full h-auto" role="img" aria-label="Carte des régions de France">
        {Object.entries(regions).map(([code, r]) => (
          <path
            key={code}
            d={r.d}
            fill={fillFor(code)}
            stroke="#888"
            strokeWidth={selected === code ? 2 : 0.8}
            className="cursor-pointer transition-colors"
            onMouseEnter={() => setHover(code)}
            onMouseLeave={() => setHover(null)}
            onClick={() => handleClick(code)}
            aria-label={r.nom}
          >
            <title>
              {r.nom}{counts && counts[code] ? ` : ${counts[code]} actualité${counts[code] > 1 ? 's' : ''}` : ''}
            </title>
          </path>
        ))}
      </svg>
      {(selected || hover) && (
        <div className="text-center text-xs text-gray-500 mt-2">
          {regions[hover || selected || '']?.nom}
          {counts && counts[hover || selected || ''] != null && (
            <span> : {counts[hover || selected || '']} actualité{counts[hover || selected || ''] > 1 ? 's' : ''}</span>
          )}
        </div>
      )}
    </div>
  )
}

export const REGIONS_FR = regions
