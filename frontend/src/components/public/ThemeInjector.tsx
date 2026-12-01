import { useEffect } from 'react'
import { useSiteConfig } from '../../hooks/useSiteConfig'

/**
 * Convertit un code couleur hex (#RRGGBB ou #RGB) en triplet "R G B"
 * compatible avec les CSS variables consommées par Tailwind via
 * rgb(var(--color-primary-600) / <alpha-value>).
 * Retourne null si le format est invalide.
 */
function hexToRgbTriplet(hex?: string): string | null {
  if (!hex) return null
  const clean = hex.trim().replace(/^#/, '')
  if (clean.length === 3) {
    const [r, g, b] = clean.split('').map(c => parseInt(c + c, 16))
    if ([r, g, b].some(Number.isNaN)) return null
    return `${r} ${g} ${b}`
  }
  if (clean.length === 6) {
    const r = parseInt(clean.slice(0, 2), 16)
    const g = parseInt(clean.slice(2, 4), 16)
    const b = parseInt(clean.slice(4, 6), 16)
    if ([r, g, b].some(Number.isNaN)) return null
    return `${r} ${g} ${b}`
  }
  return null
}

/**
 * Assombrit un triplet RGB d'un facteur donné (0-1, où 1 = noir).
 * Utilisé pour dériver automatiquement la nuance 700 (hover) à partir de la 600.
 */
function darkenRgb(triplet: string, factor: number): string {
  const [r, g, b] = triplet.split(' ').map(Number)
  const f = 1 - factor
  return `${Math.round(r * f)} ${Math.round(g * f)} ${Math.round(b * f)}`
}

/**
 * Injecte dynamiquement les CSS variables de thème sur document.documentElement
 * en fonction de la configuration du site (couleur primaire, police).
 * Aucun rendu : ce composant manipule uniquement le DOM/head.
 */
// Familles installées en paquet avec l'interface. En ajouter une suppose d'ajouter
// le paquet correspondant, ce qui garde la maîtrise de ce que le navigateur charge.
const POLICES_SERVIES = {
  Inter: '"Inter", system-ui, sans-serif',
  'Source Sans 3': '"Source Sans 3", system-ui, sans-serif',
  Lato: '"Lato", system-ui, sans-serif',
  'Open Sans': '"Open Sans", system-ui, sans-serif',
} as const

export default function ThemeInjector() {
  const { couleurPrimaire, couleurAccent, policeSans, policeFichierUrl, policeFichierNom, cssPersonnalise,
    faviconUrl, stylePreset, shadowPreset, densityPreset } = useSiteConfig()

  useEffect(() => {
    const root = document.documentElement
    const triplet = hexToRgbTriplet(couleurPrimaire)
    if (triplet) {
      root.style.setProperty('--color-primary-600', triplet)
      root.style.setProperty('--color-primary-700', darkenRgb(triplet, 0.18))
      root.style.setProperty('--color-primary-500', darkenRgb(triplet, -0.1))
    } else {
      root.style.removeProperty('--color-primary-600')
      root.style.removeProperty('--color-primary-700')
      root.style.removeProperty('--color-primary-500')
    }
  }, [couleurPrimaire])

  // Sans accent propre, les variables de la feuille de style retombent sur la couleur principale.
  useEffect(() => {
    const root = document.documentElement
    const triplet = hexToRgbTriplet(couleurAccent)
    if (triplet) {
      const [r, g, b] = triplet.split(' ').map(Number)
      const pale = [r, g, b].map(c => Math.round(c + (255 - c) * 0.88)).join(' ')
      root.style.setProperty('--color-accent', triplet)
      root.style.setProperty('--color-accent-pale', pale)
      root.style.setProperty('--color-accent-fonce', darkenRgb(triplet, 0.45))
    } else {
      ['--color-accent', '--color-accent-pale', '--color-accent-fonce'].forEach(v => root.style.removeProperty(v))
    }
  }, [couleurAccent])

  // Feuille de style de la charte, retirée en quittant le portail : l'administration garde son apparence.
  useEffect(() => {
    if (!cssPersonnalise) return
    const style = document.createElement('style')
    style.id = 'charte-css'
    style.textContent = cssPersonnalise
    document.head.appendChild(style)
    return () => style.remove()
  }, [cssPersonnalise])

  // Le choix de police porte sur des familles servies avec l'application, jamais
  // sur un catalogue distant : charger une police depuis un domaine tiers ferait
  // partir vers lui l'adresse du lecteur à chaque page du site public. Une famille
  // inconnue de cette liste retombe donc sur la police par défaut.
  useEffect(() => {
    if (policeFichierUrl && policeFichierNom && policeSans === policeFichierNom) {
      const style = document.createElement('style')
      style.textContent = `@font-face { font-family: "${policeFichierNom}"; src: url("${policeFichierUrl}"); font-display: swap; }`
      document.head.appendChild(style)
      document.documentElement.style.setProperty('--font-sans', `"${policeFichierNom}", system-ui, sans-serif`)
      return () => {
        style.remove()
        document.documentElement.style.removeProperty('--font-sans')
      }
    }
    const famille = POLICES_SERVIES[policeSans as keyof typeof POLICES_SERVIES]
    if (!famille) {
      document.documentElement.style.removeProperty('--font-sans')
      return
    }
    document.documentElement.style.setProperty('--font-sans', famille)
  }, [policeSans, policeFichierUrl, policeFichierNom])

  useEffect(() => {
    if (!faviconUrl) return
    const selector = "link[rel='icon']"
    let link = document.querySelector<HTMLLinkElement>(selector)
    if (!link) {
      link = document.createElement('link')
      link.rel = 'icon'
      document.head.appendChild(link)
    }
    link.href = faviconUrl
  }, [faviconUrl])

  useEffect(() => {
    const root = document.documentElement
    // "doux" = défaut, on retire l'attribut pour laisser les valeurs de :root s'appliquer
    if (!stylePreset || stylePreset === 'doux') root.removeAttribute('data-style-preset')
    else root.setAttribute('data-style-preset', stylePreset)
  }, [stylePreset])

  useEffect(() => {
    const root = document.documentElement
    if (!shadowPreset || shadowPreset === 'doux') root.removeAttribute('data-shadow-preset')
    else root.setAttribute('data-shadow-preset', shadowPreset)
  }, [shadowPreset])

  useEffect(() => {
    const root = document.documentElement
    if (!densityPreset || densityPreset === 'confortable') root.removeAttribute('data-density')
    else root.setAttribute('data-density', densityPreset)
  }, [densityPreset])

  return null
}
