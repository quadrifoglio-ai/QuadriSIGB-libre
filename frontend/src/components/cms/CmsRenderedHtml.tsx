import { useState, useMemo } from 'react'

interface Props {
  html: string
  className?: string
}

interface ParsedTab {
  titre: string
  contenu: string  // HTML
}

/**
 * Parse le HTML pour extraire les structures spéciales (.cms-tabs) et les rendre
 * interactivement. Les autres parties sont rendues telles quelles via dangerouslySetInnerHTML.
 *
 * Le HTML doit déjà avoir été assaini par sanitizeHtml() en amont.
 */
export default function CmsRenderedHtml({ html, className }: Props) {
  const segments = useMemo(() => parseHtmlSegments(html), [html])
  return (
    <div className={className}>
      {segments.map((seg, i) => {
        if (seg.kind === 'tabs') return <CmsTabs key={i} tabs={seg.tabs} />
        if (seg.kind === 'faq') return <CmsFaq key={i} html={seg.html} entries={seg.entries} />
        return <div key={i} dangerouslySetInnerHTML={{ __html: seg.html }} />
      })}
    </div>
  )
}

function CmsFaq({ html, entries }: { html: string; entries: ParsedFaq[] }) {
  const ld = entries.length > 0 ? JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: entries.map(e => ({
      '@type': 'Question',
      name: e.question,
      acceptedAnswer: { '@type': 'Answer', text: e.reponse },
    })),
  }) : ''
  return (
    <>
      <div dangerouslySetInnerHTML={{ __html: html }} />
      {ld && <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ld }} />}
    </>
  )
}

interface ParsedFaq {
  question: string
  reponse: string
}

type Segment =
  | { kind: 'html'; html: string }
  | { kind: 'tabs'; tabs: ParsedTab[] }
  | { kind: 'faq'; html: string; entries: ParsedFaq[] }

function parseHtmlSegments(html: string): Segment[] {
  if (!html || typeof DOMParser === 'undefined') return [{ kind: 'html', html: html || '' }]
  const doc = new DOMParser().parseFromString(`<div>${html}</div>`, 'text/html')
  const root = doc.body.firstElementChild as HTMLElement | null
  if (!root) return [{ kind: 'html', html }]

  // On itère sur les enfants directs de la racine du contenu et on extrait les blocs .cms-tabs
  const segments: Segment[] = []
  let buffer = ''
  for (const node of Array.from(root.childNodes)) {
    if (node.nodeType === 1 && (node as HTMLElement).classList?.contains('cms-tabs')) {
      if (buffer) { segments.push({ kind: 'html', html: buffer }); buffer = '' }
      const tabsEl = node as HTMLElement
      const tabs: ParsedTab[] = []
      tabsEl.querySelectorAll(':scope > [data-tab]').forEach(t => {
        tabs.push({ titre: t.getAttribute('data-tab') || '', contenu: t.innerHTML })
      })
      if (tabs.length) segments.push({ kind: 'tabs', tabs })
    } else if (node.nodeType === 1 && (node as HTMLElement).classList?.contains('cms-faq')) {
      if (buffer) { segments.push({ kind: 'html', html: buffer }); buffer = '' }
      const faqEl = node as HTMLElement
      const entries: ParsedFaq[] = []
      faqEl.querySelectorAll(':scope > details').forEach(d => {
        const summary = d.querySelector('summary')
        if (summary) {
          const question = (summary.textContent || '').trim()
          const clone = d.cloneNode(true) as HTMLElement
          clone.querySelector('summary')?.remove()
          const reponse = clone.innerHTML.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim()
          if (question) entries.push({ question, reponse })
        }
      })
      segments.push({ kind: 'faq', html: faqEl.outerHTML, entries })
    } else {
      buffer += nodeToHtml(node)
    }
  }
  if (buffer) segments.push({ kind: 'html', html: buffer })
  return segments
}

function nodeToHtml(node: Node): string {
  if (node.nodeType === 3) return node.textContent || ''
  if (node.nodeType !== 1) return ''
  const el = node as HTMLElement
  return el.outerHTML
}

function CmsTabs({ tabs }: { tabs: ParsedTab[] }) {
  const [active, setActive] = useState(0)
  if (tabs.length === 0) return null
  return (
    <div className="my-4 rounded-2xl border border-gray-100 overflow-hidden">
      <div role="tablist" className="flex flex-wrap border-b border-gray-100 bg-gray-50/60">
        {tabs.map((t, i) => (
          <button key={i} role="tab" aria-selected={active === i}
            onClick={() => setActive(i)}
            className={`px-4 py-2 text-sm font-medium transition-colors ${
              active === i ? 'text-primary border-b-2 border-primary -mb-px bg-white' : 'text-gray-600 hover:text-gray-900'
            }`}>
            {t.titre}
          </button>
        ))}
      </div>
      <div role="tabpanel" className="p-4 prose-cms"
        dangerouslySetInnerHTML={{ __html: tabs[active].contenu }} />
    </div>
  )
}
