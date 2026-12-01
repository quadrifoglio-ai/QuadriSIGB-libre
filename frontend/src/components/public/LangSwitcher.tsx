import { Languages, Check } from 'lucide-react'
import { useState, useRef, useEffect } from 'react'
import { useCmsLang } from '../../hooks/useSiteConfig'

const AVAILABLE: { code: string; label: string }[] = [
  { code: 'fr', label: 'Français' },
  { code: 'en', label: 'English' },
  { code: 'es', label: 'Español' },
  { code: 'de', label: 'Deutsch' },
  { code: 'it', label: 'Italiano' },
  { code: 'nl', label: 'Nederlands' },
  { code: 'ar', label: 'العربية' },
  { code: 'zh-CN', label: '中文' },
  { code: 'pt', label: 'Português' },
  { code: 'ru', label: 'Русский' },
]

export default function LangSwitcher() {
  const [lang, setLang] = useCmsLang()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])
  const current = AVAILABLE.find(l => l.code === lang) || AVAILABLE[0]
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen(o => !o)}
        className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-gray-600 hover:bg-gray-100"
        aria-haspopup="menu" aria-expanded={open}
        aria-label="Choisir la langue du site">
        <Languages size={14} />
        <span className="uppercase">{current.code}</span>
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-full mt-1 bg-white border border-gray-100 rounded-xl shadow-lg py-1 min-w-[160px] z-50">
          {AVAILABLE.map(l => (
            <button key={l.code} role="menuitem"
              onClick={() => { setLang(l.code); setOpen(false) }}
              className={`w-full text-left px-3 py-2 text-sm hover:bg-gray-50 flex items-center justify-between ${
                l.code === lang ? 'text-primary font-medium' : 'text-gray-700'
              }`}>
              <span>{l.label}</span>
              {l.code === lang && <Check size={13} />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
