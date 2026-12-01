import { useRegisterSW } from 'virtual:pwa-register/react'
import { RefreshCw, X } from 'lucide-react'

export default function PwaUpdateBanner() {
  const {
    needRefresh: [needRefresh],
    updateServiceWorker,
  } = useRegisterSW()

  if (!needRefresh) return null

  return (
    <div className="fixed bottom-4 right-4 z-50 bg-white border border-gray-200 rounded-xl shadow-xl p-4 flex items-center gap-3 max-w-sm">
      <RefreshCw size={18} className="text-primary shrink-0" />
      <div className="flex-1">
        <p className="text-sm font-medium text-gray-900">Mise à jour disponible</p>
        <p className="text-xs text-gray-400">Cliquez pour charger la nouvelle version</p>
      </div>
      <button onClick={() => updateServiceWorker(true)}
        className="px-3 py-1.5 bg-primary text-white rounded-lg text-xs font-medium hover:bg-primary/90">
        Mettre à jour
      </button>
    </div>
  )
}
