import { useState } from 'react'
import { createPortal } from 'react-dom'
import { Camera } from 'lucide-react'
import BarcodeScanner from './BarcodeScanner'

interface Props {
  onScan: (code: string) => void
  className?: string
}

export default function ScanButton({ onScan, className }: Props) {
  const [open, setOpen] = useState(false)

  return (
    <>
      <button type="button" onClick={() => setOpen(true)}
        className={className ?? 'p-2 text-gray-400 hover:text-primary hover:bg-primary/5 rounded-lg transition-colors'}
        title="Scanner avec la caméra">
        <Camera size={16} />
      </button>
      {open && createPortal(
        <BarcodeScanner
          onScan={(code) => { setOpen(false); onScan(code) }}
          onClose={() => setOpen(false)}
        />,
        document.body
      )}
    </>
  )
}
