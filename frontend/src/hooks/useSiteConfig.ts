import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, useEffect, useCallback } from 'react'
import axios from 'axios'

const LANG_STORAGE_KEY = 'cms_lang'

/** Hook qui retourne la langue courante côté public et une fonction pour la changer.
 *  La langue est persistée dans localStorage et déclenche l'invalidation des queries publiques. */
export function useCmsLang(): [string, (lang: string) => void] {
  const qc = useQueryClient()
  const [lang, setLangState] = useState<string>(() => {
    if (typeof window === 'undefined') return 'fr'
    return localStorage.getItem(LANG_STORAGE_KEY) || 'fr'
  })
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === LANG_STORAGE_KEY) setLangState(e.newValue || 'fr')
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])
  const setLang = useCallback((l: string) => {
    localStorage.setItem(LANG_STORAGE_KEY, l)
    setLangState(l)
    qc.invalidateQueries({ queryKey: ['public-nav'] })
    qc.invalidateQueries({ queryKey: ['public-blocs'] })
    qc.invalidateQueries({ queryKey: ['public-blocs-accueil'] })
    qc.invalidateQueries({ queryKey: ['public-page-meta'] })
  }, [qc])
  return [lang, setLang]
}

export interface NavItem {
  id: number
  type: string
  slug: string
  titre: string
  parent_id: number | null
  ordre: number
  children: NavItem[]
  masque_mobile?: number | boolean
}

export interface SiteConfig {
  nomBib: string
  logoUrl?: string
  siteDescription: string
  themeCouleur?: string
  matomoUrl?: string
  matomoSiteId?: string
  /** Couleur primaire hex (ex: "#1D6A96") */
  couleurPrimaire?: string
  /** Couleur d'accent hex (optionnel) */
  couleurAccent?: string
  /** Police principale (nom Google Fonts) */
  policeSans?: string
  faviconUrl?: string
  banniereUrl?: string
  /** HTML additionnel à injecter dans le header (après la nav) */
  headerHtml?: string
  /** HTML libre à injecter dans le footer */
  footerHtml?: string
  /** Preset de style : doux | equilibre | net */
  stylePreset?: string
  /** Preset d'ombres : doux | marque | aucune */
  shadowPreset?: string
  /** Densité de l'interface : confortable | compacte */
  densityPreset?: string
  social: {
    facebook?: string
    x?: string
    instagram?: string
    linkedin?: string
    youtube?: string
    pinterest?: string
    mastodon?: string
    bluesky?: string
  }
  googleTranslateActif: boolean
  googleTranslateLanguages: string
  /** Police de la charte déposée dans Personnalisation */
  policeFichierUrl?: string
  policeFichierNom?: string
  /** Position du logo : gauche | centre | droite */
  enteteDisposition: string
  /** Feuille de style de la charte */
  cssPersonnalise?: string
  /** Sections de l'accueil, dans l'ordre d'affichage */
  accueilDisposition: string[]
  /** Fonctions du portail que l'administrateur peut couper */
  affichageAdapteActif: boolean
  versionAllegeeActive: boolean
  articlesActifs: boolean
  carteServicesActive: boolean
  nav: NavItem[]
}

export function useSiteConfig(): SiteConfig {
  const [lang] = useCmsLang()
  const { data: params = {} } = useQuery({
    queryKey: ['public-params'],
    queryFn: () => axios.get('/api/public/params').then(r => r.data),
  })
  const { data: nav = [] } = useQuery<NavItem[]>({
    queryKey: ['public-nav', lang],
    queryFn: () => axios.get('/api/public/nav', { params: { lang } }).then(r => r.data),
  })
  const p = params as Record<string, string | undefined>
  return {
    nomBib: p.nom_bibliotheque || 'Ma bibliothèque',
    logoUrl: p.logo_url || undefined,
    siteDescription: p.site_description || '',
    themeCouleur: p.theme_couleur,
    matomoUrl: p.matomo_url,
    matomoSiteId: p.matomo_site_id,
    couleurPrimaire: p.couleur_primaire || p.theme_couleur || undefined,
    couleurAccent: p.couleur_accent || undefined,
    policeSans: p.police_sans || undefined,
    faviconUrl: p.favicon_url || undefined,
    banniereUrl: p.banniere_url || undefined,
    headerHtml: p.header_html || undefined,
    footerHtml: p.footer_html || undefined,
    stylePreset: p.style_preset || undefined,
    shadowPreset: p.shadow_preset || undefined,
    densityPreset: p.density_preset || undefined,
    social: {
      facebook:  p.social_facebook  || undefined,
      x:         p.social_x         || undefined,
      instagram: p.social_instagram || undefined,
      linkedin:  p.social_linkedin  || undefined,
      youtube:   p.social_youtube   || undefined,
      pinterest: p.social_pinterest || undefined,
      mastodon:  p.social_mastodon  || undefined,
      bluesky:   p.social_bluesky   || undefined,
    },
    googleTranslateActif: p.google_translate_actif === '1',
    googleTranslateLanguages: p.google_translate_languages || '',
    policeFichierUrl: p.police_fichier_url || undefined,
    policeFichierNom: p.police_fichier_nom || undefined,
    enteteDisposition: p.entete_disposition || 'gauche',
    cssPersonnalise: p.css_personnalise || undefined,
    accueilDisposition: (p.accueil_disposition || 'blocs,articles,coups-de-coeur,nouveautes,carte')
      .split(',').map(x => x.trim()).filter(Boolean),
    affichageAdapteActif: p.accessibilite_mode_actif !== '0',
    versionAllegeeActive: p.version_allegee_active !== '0',
    articlesActifs: p.articles_actifs !== '0',
    carteServicesActive: p.carte_services_active !== '0',
    nav,
  }
}
