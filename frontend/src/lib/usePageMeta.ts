import { useEffect } from 'react'

interface PageMeta {
  title?: string
  description?: string | null
  ogTitle?: string | null
  ogImage?: string | null
  ogType?: string
}

function setMetaProperty(property: string, content: string | null | undefined) {
  if (typeof document === 'undefined') return
  let el = document.head.querySelector<HTMLMetaElement>(`meta[property="${property}"]`)
  if (content) {
    if (!el) {
      el = document.createElement('meta')
      el.setAttribute('property', property)
      document.head.appendChild(el)
    }
    el.setAttribute('content', content)
  } else if (el) {
    el.remove()
  }
}

function setMetaName(name: string, content: string | null | undefined) {
  if (typeof document === 'undefined') return
  let el = document.head.querySelector<HTMLMetaElement>(`meta[name="${name}"]`)
  if (content) {
    if (!el) {
      el = document.createElement('meta')
      el.setAttribute('name', name)
      document.head.appendChild(el)
    }
    el.setAttribute('content', content)
  } else if (el) {
    el.remove()
  }
}

/**
 * Hook qui synchronise document.title et les balises <meta> SEO/OpenGraph
 * avec les valeurs reçues. Restaure le titre précédent au démontage.
 */
export function usePageMeta(meta: PageMeta) {
  useEffect(() => {
    if (typeof document === 'undefined') return
    const previousTitle = document.title
    if (meta.title) document.title = meta.title
    setMetaName('description', meta.description)
    setMetaProperty('og:title', meta.ogTitle || meta.title || null)
    setMetaProperty('og:description', meta.description || null)
    setMetaProperty('og:image', meta.ogImage)
    setMetaProperty('og:type', meta.ogType || 'website')
    return () => {
      document.title = previousTitle
      setMetaName('description', null)
      setMetaProperty('og:title', null)
      setMetaProperty('og:description', null)
      setMetaProperty('og:image', null)
      setMetaProperty('og:type', null)
    }
  }, [meta.title, meta.description, meta.ogTitle, meta.ogImage, meta.ogType])
}
