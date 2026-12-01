import { useEffect, useRef, useState } from 'react'
import { X, Camera } from 'lucide-react'

interface Props {
  onScan: (code: string) => void
  onClose: () => void
}

const READER_ID = 'qr-reader'

export default function BarcodeScanner({ onScan, onClose }: Props) {
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState('Initialisation…')
  const scannerRef = useRef<any>(null)
  const doneRef = useRef(false)

  useEffect(() => {
    let mounted = true

    async function start() {
      try {
        if (mounted) setStatus('Chargement…')
        const { Html5Qrcode } = await import('html5-qrcode')
        if (!mounted) return

        // Vérifier que le conteneur existe dans le DOM
        const el = document.getElementById(READER_ID)
        if (!el) {
          if (mounted) setError('Conteneur vidéo introuvable')
          return
        }

        if (mounted) setStatus('Accès à la caméra…')
        const scanner = new Html5Qrcode(READER_ID, { verbose: false })
        scannerRef.current = scanner

        await scanner.start(
          { facingMode: 'environment' },
          { fps: 10, qrbox: { width: 280, height: 120 } },
          (text: string) => {
            if (doneRef.current) return
            doneRef.current = true
            // Stop d'abord, callback ensuite
            scanner.stop()
              .catch(() => {})
              .finally(() => onScan(text))
          },
          () => {},
        )
        if (mounted) setStatus('')
      } catch (err: any) {
        if (mounted) setError(err?.message || String(err))
      }
    }

    start()

    return () => {
      mounted = false
      doneRef.current = true
      const s = scannerRef.current
      if (s) {
        try { s.stop().catch(() => {}) } catch {}
      }
    }
  }, [])

  return (
    <div className="fixed inset-0 z-[9999] bg-black/80 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-100">
          <h3 className="text-sm font-semibold text-gray-900 flex items-center gap-2">
            <Camera size={15} className="text-primary" /> Scanner un code-barres
          </h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X size={18} /></button>
        </div>
        <div className="p-4">
          {error ? (
            <div className="text-center py-8">
              <p className="text-sm text-red-600 mb-2">{error}</p>
              <p className="text-xs text-gray-400">Vérifiez que l'accès à la caméra est autorisé</p>
            </div>
          ) : (
            <>
              {status && <p className="text-xs text-gray-400 text-center mb-2">{status}</p>}
              <div id={READER_ID} className="rounded-lg overflow-hidden" style={{ minHeight: 250 }} />
            </>
          )}
        </div>
      </div>
    </div>
  )
}
