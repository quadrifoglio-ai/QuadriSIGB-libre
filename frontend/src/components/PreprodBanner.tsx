import { useEffect, useState } from 'react'
import { AlertTriangle } from 'lucide-react'
import { api } from '../lib/api'

export default function PreprodBanner() {
  const [isPreprod, setIsPreprod] = useState(false)

  useEffect(() => {
    api.get('/system/env')
      .then((r) => setIsPreprod(!!r.data?.is_preprod))
      .catch(() => setIsPreprod(false))
  }, [])

  useEffect(() => {
    if (!isPreprod) return
    const prev = document.body.style.paddingTop
    document.body.style.paddingTop = '36px'
    return () => { document.body.style.paddingTop = prev }
  }, [isPreprod])

  if (!isPreprod) return null

  return (
    <div
      className="fixed top-0 left-0 right-0 z-[9999] bg-red-600 text-white text-sm font-medium px-4 py-2 flex items-center justify-center gap-2 shadow-md"
      role="alert"
    >
      <AlertTriangle size={16} className="shrink-0" />
      <span>
        PRÉPRODUCTION : données non opposables, envois externes désactivés
      </span>
    </div>
  )
}
