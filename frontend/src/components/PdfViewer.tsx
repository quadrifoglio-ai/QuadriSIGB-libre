import { useEffect, useRef, useState, useCallback } from 'react'
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut, Search } from 'lucide-react'


interface PdfViewerProps {
  url: string
  searchTerm?: string
}

interface TextItem {
  str: string
  transform: number[]
  width: number
  height: number
}

interface MatchInfo {
  page: number
}

// La bibliothèque et son processus de travail viennent du paquet installé avec
// l'application, jamais d'un réseau de diffusion extérieur : le lecteur qui ouvre
// un document numérisé n'adresse aucune requête à un domaine tiers.
async function loadPdfJs(): Promise<any> {
  if ((window as any).pdfjsLib) return (window as any).pdfjsLib
  const lib = await import('pdfjs-dist')
  const worker = await import('pdfjs-dist/build/pdf.worker.min.mjs?url')
  lib.GlobalWorkerOptions.workerSrc = worker.default
  ;(window as any).pdfjsLib = lib
  return lib
}

export default function PdfViewer({ url, searchTerm }: PdfViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const textLayerRef = useRef<HTMLDivElement>(null)

  const [pdf, setPdf] = useState<any>(null)
  const [pageNum, setPageNum] = useState(1)
  const [numPages, setNumPages] = useState(0)
  const [scale, setScale] = useState(1.2)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [matches, setMatches] = useState<MatchInfo[]>([])
  const [currentMatch, setCurrentMatch] = useState(0)

  // Load pdf.js and document
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        setLoading(true)
        setError(null)
        const lib = await loadPdfJs()
        const pdfDoc = await lib.getDocument(url).promise
        if (cancelled) return
        setPdf(pdfDoc)
        setNumPages(pdfDoc.numPages)
      } catch (e: any) {
        if (!cancelled) setError(e?.message || 'Impossible de charger le PDF')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => { cancelled = true }
  }, [url])

  // Render page
  const renderPage = useCallback(async (pdfDoc: any, num: number, s: number) => {
    if (!pdfDoc || !canvasRef.current || !textLayerRef.current) return
    try {
      const page = await pdfDoc.getPage(num)
      const viewport = page.getViewport({ scale: s })

      const canvas = canvasRef.current
      const ctx = canvas.getContext('2d')!
      canvas.width = viewport.width
      canvas.height = viewport.height

      await page.render({ canvasContext: ctx, viewport }).promise

      // Text layer
      const textContent = await page.getTextContent()
      const textLayer = textLayerRef.current
      textLayer.innerHTML = ''
      textLayer.style.width = `${viewport.width}px`
      textLayer.style.height = `${viewport.height}px`

      for (const item of textContent.items as TextItem[]) {
        if (!item.str.trim()) continue
        const span = document.createElement('span')
        const [,,,, tx, ty] = item.transform
        const pt = viewport.convertToViewportPoint(tx, ty)
        const fontSize = Math.sqrt(item.transform[0] ** 2 + item.transform[1] ** 2)
        span.textContent = item.str
        Object.assign(span.style, {
          position: 'absolute',
          left: `${pt[0]}px`,
          top: `${pt[1] - fontSize * s}px`,
          fontSize: `${fontSize * s}px`,
          fontFamily: 'sans-serif',
          color: 'transparent',
          whiteSpace: 'pre',
          lineHeight: '1',
        })
        textLayer.appendChild(span)
      }

      // Highlight
      if (searchTerm?.trim()) {
        highlightInTextLayer(textLayer, searchTerm)
      }
    } catch (e: any) {
      console.warn('Render error:', e)
    }
  }, [searchTerm])

  useEffect(() => { if (pdf) renderPage(pdf, pageNum, scale) }, [pdf, pageNum, scale, renderPage])

  // Search all pages
  useEffect(() => {
    if (!pdf || !searchTerm?.trim()) { setMatches([]); return }
    let cancelled = false
    ;(async () => {
      const term = searchTerm.toLowerCase()
      const found: MatchInfo[] = []
      for (let p = 1; p <= pdf.numPages; p++) {
        const page = await pdf.getPage(p)
        const content = await page.getTextContent()
        const text = content.items.map((i: TextItem) => i.str).join(' ').toLowerCase()
        console.log(`[PdfViewer] Page ${p} text (${text.length} chars):`, text.slice(0, 100))
        if (text.includes(term)) { found.push({ page: p }); console.log(`[PdfViewer] Match on page ${p}`) }
      }
      if (!cancelled) {
        setMatches(found)
        setCurrentMatch(0)
        if (found.length > 0 && found[0].page !== pageNum) setPageNum(found[0].page)
      }
    })()
    return () => { cancelled = true }
  }, [pdf, searchTerm])

  const goToMatch = (idx: number) => {
    if (!matches.length) return
    const wrapped = ((idx % matches.length) + matches.length) % matches.length
    setCurrentMatch(wrapped)
    setPageNum(matches[wrapped].page)
  }

  if (loading) return <div className="flex items-center justify-center h-[450px] bg-gray-900 rounded-xl text-gray-200 text-sm">Chargement du PDF...</div>
  if (error) return <div className="flex items-center justify-center h-[450px] bg-gray-900 rounded-xl text-red-300 text-sm">{error}</div>

  return (
    <div className="rounded-xl border border-gray-200 overflow-hidden bg-gray-900">
      <div className="flex items-center justify-between px-3 py-2 bg-gray-800 border-b border-gray-700 gap-2 flex-wrap">
        <div className="flex items-center gap-1.5">
          <button onClick={() => setPageNum(p => Math.max(1, p - 1))} disabled={pageNum <= 1}
            className="p-1.5 rounded-lg bg-gray-700 hover:bg-gray-600 disabled:opacity-30 text-white"><ChevronLeft size={14} /></button>
          <span className="text-xs text-gray-200 min-w-[80px] text-center">{pageNum} / {numPages}</span>
          <button onClick={() => setPageNum(p => Math.min(numPages, p + 1))} disabled={pageNum >= numPages}
            className="p-1.5 rounded-lg bg-gray-700 hover:bg-gray-600 disabled:opacity-30 text-white"><ChevronRight size={14} /></button>
        </div>
        <div className="flex items-center gap-1.5">
          <button onClick={() => setScale(s => Math.max(0.4, s - 0.2))} className="p-1.5 rounded-lg bg-gray-700 hover:bg-gray-600 text-white"><ZoomOut size={14} /></button>
          <span className="text-xs text-gray-200 min-w-[45px] text-center">{Math.round(scale * 100)}%</span>
          <button onClick={() => setScale(s => Math.min(3, s + 0.2))} className="p-1.5 rounded-lg bg-gray-700 hover:bg-gray-600 text-white"><ZoomIn size={14} /></button>
        </div>
        {searchTerm?.trim() && (
          <div className="flex items-center gap-1.5">
            <Search size={12} className="text-gray-200" />
            {matches.length > 0 ? (
              <>
                <span className="text-xs text-yellow-400 font-medium">{matches.length} page{matches.length > 1 ? 's' : ''}</span>
                <button onClick={() => goToMatch(currentMatch - 1)} className="p-1 rounded bg-gray-700 hover:bg-gray-600 text-white"><ChevronLeft size={12} /></button>
                <span className="text-xs text-gray-200">{currentMatch + 1}/{matches.length}</span>
                <button onClick={() => goToMatch(currentMatch + 1)} className="p-1 rounded bg-gray-700 hover:bg-gray-600 text-white"><ChevronRight size={12} /></button>
              </>
            ) : (
              <span className="text-xs text-gray-200">Aucune occurrence</span>
            )}
          </div>
        )}
      </div>
      <div className="overflow-auto max-h-[500px] flex justify-center p-4" style={{ background: '#1a1a2e' }}>
        <div className="relative inline-block shadow-2xl">
          <canvas ref={canvasRef} />
          <div ref={textLayerRef} className="absolute top-0 left-0 overflow-hidden" style={{ pointerEvents: 'none' }} />
        </div>
      </div>
    </div>
  )
}

function highlightInTextLayer(textLayer: HTMLDivElement, term: string) {
  const lower = term.toLowerCase()
  textLayer.querySelectorAll('span').forEach(span => {
    const text = span.textContent || ''
    if (!text.toLowerCase().includes(lower)) return
    const frag = document.createDocumentFragment()
    let lastIdx = 0, idx = 0
    const lowerText = text.toLowerCase()
    while ((idx = lowerText.indexOf(lower, lastIdx)) !== -1) {
      if (idx > lastIdx) {
        const before = document.createElement('span')
        before.textContent = text.slice(lastIdx, idx)
        before.style.color = 'transparent'
        frag.appendChild(before)
      }
      const mark = document.createElement('mark')
      mark.textContent = text.slice(idx, idx + term.length)
      mark.style.backgroundColor = 'rgba(255, 180, 0, 0.6)'
      mark.style.color = 'rgba(0, 0, 0, 0.01)'
      mark.style.borderRadius = '2px'
      frag.appendChild(mark)
      lastIdx = idx + term.length
    }
    if (lastIdx < text.length) {
      const after = document.createElement('span')
      after.textContent = text.slice(lastIdx)
      after.style.color = 'transparent'
      frag.appendChild(after)
    }
    span.textContent = ''
    span.appendChild(frag)
  })
}
