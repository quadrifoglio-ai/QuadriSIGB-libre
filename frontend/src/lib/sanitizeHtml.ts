import DOMPurify from 'dompurify'

const ALLOWED_TAGS = [
  'p', 'br', 'hr',
  'strong', 'em', 'b', 'i', 'u',
  'h2', 'h3',
  'ul', 'ol', 'li',
  'a',
  'blockquote',
  'img',
  'table', 'thead', 'tbody', 'tr', 'th', 'td',
  'iframe',
  'div',  // wrappers responsives + onglets
  'span',
  'details', 'summary',  // accordéon natif HTML
  'video', 'audio',  // médias hébergés par le portail ; leur source est contrôlée plus bas
]

const ALLOWED_ATTR = [
  'href', 'target', 'rel',
  'src', 'alt', 'title',
  'id', 'class',
  'colspan', 'rowspan',
  'width', 'height', 'allow', 'allowfullscreen', 'frameborder', 'referrerpolicy', 'loading',
  'controls', 'preload',
  'open',  // <details open>
  'data-tab',  // onglets
  'style',  // réduit plus bas à la couleur et à l'alignement
]

// Seules ces deux propriétés de mise en forme survivent, avec des valeurs contrôlées :
// tout autre style pourrait recouvrir la page ou appeler une adresse extérieure.
const COULEUR_SURE = /^(#[0-9a-f]{3,8}|rgba?\(\s*[\d.,\s%]+\)|[a-z]{3,20})$/i
const ALIGNEMENTS = new Set(['left', 'center', 'right', 'justify'])

function styleAdmis(el: Element): string {
  const style = (el as HTMLElement).style
  const garde: string[] = []
  if (style?.color && COULEUR_SURE.test(style.color.trim())) garde.push(`color: ${style.color.trim()}`)
  if (style?.textAlign && ALIGNEMENTS.has(style.textAlign)) garde.push(`text-align: ${style.textAlign}`)
  return garde.join('; ')
}

// Restreint les classes acceptées sur les <div> et <span> (pour ne pas laisser le client coller du Tailwind sauvage)
const ALLOWED_CLASSES = new Set([
  'iframe-wrapper',
  'cms-tabs', 'cms-faq', 'cms-gallery',
  'cms-callout', 'cms-callout-info', 'cms-callout-warning', 'cms-callout-success',
])

// Domaines autorisés pour les iframes (vidéos, formulaires, cartes : usages bibliothécaires standards)
const ALLOWED_IFRAME_HOSTS = [
  'www.youtube.com', 'youtube.com', 'youtube-nocookie.com', 'www.youtube-nocookie.com',
  'player.vimeo.com', 'vimeo.com',
  'www.dailymotion.com', 'dailymotion.com',
  'peertube.fr', 'tube.ac-lyon.fr',  // peertube communs
  'docs.google.com',  // formulaires Google
  'forms.gle',
  'framaforms.org',
  'www.openstreetmap.org', 'openstreetmap.org',
  'www.google.com',  // maps embed
  'umap.openstreetmap.fr',
]

DOMPurify.addHook('afterSanitizeAttributes', node => {
  if (node.hasAttribute?.('style')) {
    const style = styleAdmis(node)
    if (style) node.setAttribute('style', style)
    else node.removeAttribute('style')
  }
  if (node.tagName === 'VIDEO' || node.tagName === 'AUDIO') {
    if (!(node.getAttribute('src') ?? '').startsWith('/uploads/')) node.removeAttribute('src')
    node.setAttribute('controls', 'controls')
  }
  if (node.tagName === 'A') {
    node.setAttribute('rel', 'noopener noreferrer')
    node.setAttribute('target', '_blank')
  }
  if (node.tagName === 'IMG') {
    node.setAttribute('loading', 'lazy')
    node.setAttribute('decoding', 'async')
    const src = node.getAttribute('src') || ''
    if (!/^(\/uploads\/|https:\/\/|data:image\/)/.test(src)) {
      node.removeAttribute('src')
    }
  }
  // Restreint les classes des div/span aux classes connues, et conserve uniquement la classe sémantique
  if (node.tagName === 'DIV' || node.tagName === 'SPAN') {
    const cls = (node.getAttribute('class') || '').split(/\s+/).filter(c => ALLOWED_CLASSES.has(c))
    if (cls.length) node.setAttribute('class', cls.join(' '))
    else node.removeAttribute('class')
  }
  // Iframes : supprime si le host n'est pas dans la whitelist
  if (node.tagName === 'IFRAME') {
    const src = node.getAttribute('src') || ''
    let allowed = false
    try {
      const url = new URL(src, window.location.origin)
      allowed = url.protocol === 'https:' && ALLOWED_IFRAME_HOSTS.includes(url.host)
    } catch { /* URL invalide */ }
    if (!allowed) {
      node.parentNode?.removeChild(node)
      return
    }
    node.setAttribute('loading', 'lazy')
    node.setAttribute('referrerpolicy', 'no-referrer-when-downgrade')
    node.setAttribute('allowfullscreen', '')
    if (!node.hasAttribute('allow')) {
      node.setAttribute('allow', 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture')
    }
  }
})

export function sanitizeHtml(html: string | null | undefined): string {
  if (!html) return ''
  return DOMPurify.sanitize(html, { ALLOWED_TAGS, ALLOWED_ATTR })
}

// Surlignage des résultats de recherche (Meilisearch _formatted) : on n'autorise
// QUE les balises de mise en évidence, aucun attribut. Tout le reste du contenu
// (titre/auteur issus du catalogue ou d'imports) est échappé → pas de XSS stocké.
export function sanitizeHighlight(html: string | null | undefined): string {
  if (!html) return ''
  return DOMPurify.sanitize(html, {
    ALLOWED_TAGS: ['em', 'mark', 'strong', 'b', 'i'],
    ALLOWED_ATTR: [],
  })
}
