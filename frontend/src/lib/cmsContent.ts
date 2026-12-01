// Helpers de rendu de contenu CMS : extraction des titres pour TOC, slugification

export interface Heading { id: string; text: string; level: 2 | 3 }

export function slugify(text: string): string {
  return text
    .toLowerCase()
    .trim()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}

/**
 * Parcourt un HTML et :
 *   1. ajoute un attribut `id` slugifié sur chaque H2/H3 (unique)
 *   2. retourne la liste des titres trouvés pour construire un sommaire
 */
export function extractHeadings(html: string, seen = new Set<string>()): { html: string; headings: Heading[] } {
  if (!html || typeof DOMParser === 'undefined') return { html: html || '', headings: [] }
  const wrapper = `<div>${html}</div>`
  const doc = new DOMParser().parseFromString(wrapper, 'text/html')
  const root = doc.body.firstChild as HTMLElement | null
  if (!root) return { html, headings: [] }
  const headings: Heading[] = []
  root.querySelectorAll('h2, h3').forEach(el => {
    const text = (el.textContent || '').trim()
    if (!text) return
    let id = slugify(text) || `h-${headings.length + 1}`
    let suffix = 1
    while (seen.has(id)) { id = `${slugify(text) || 'h'}-${++suffix}` }
    seen.add(id)
    el.setAttribute('id', id)
    headings.push({ id, text, level: el.tagName === 'H2' ? 2 : 3 })
  })
  return { html: root.innerHTML, headings }
}
