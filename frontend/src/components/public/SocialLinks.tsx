import type { JSX } from 'react'
import { Facebook, Instagram, Linkedin, Youtube } from 'lucide-react'
import type { SiteConfig } from '../../hooks/useSiteConfig'

interface Props {
  social: SiteConfig['social']
  size?: number
  className?: string
}

function IconX({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
    </svg>
  )
}

function IconPinterest({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M12.017 0C5.396 0 .029 5.367.029 11.987c0 5.079 3.158 9.417 7.618 11.162-.105-.949-.199-2.403.041-3.439.219-.937 1.406-5.957 1.406-5.957s-.359-.72-.359-1.781c0-1.663.967-2.911 2.168-2.911 1.024 0 1.518.769 1.518 1.688 0 1.029-.653 2.567-.992 3.992-.285 1.193.6 2.165 1.775 2.165 2.128 0 3.768-2.245 3.768-5.487 0-2.861-2.063-4.869-5.008-4.869-3.41 0-5.409 2.562-5.409 5.199 0 1.033.394 2.143.889 2.741.099.12.112.225.085.345-.09.375-.293 1.199-.334 1.363-.053.225-.172.271-.401.165-1.495-.69-2.433-2.878-2.433-4.646 0-3.776 2.748-7.252 7.92-7.252 4.158 0 7.392 2.967 7.392 6.923 0 4.135-2.607 7.462-6.233 7.462-1.214 0-2.357-.629-2.747-1.378l-.748 2.853c-.271 1.043-1.002 2.35-1.492 3.146C9.57 23.812 10.763 24 12.017 24c6.624 0 11.99-5.367 11.99-11.987C24.007 5.367 18.641.001 12.017.001z" />
    </svg>
  )
}

function IconMastodon({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M23.268 5.313c-.35-2.578-2.617-4.61-5.304-5.004C17.51.242 15.307 0 12.001 0c-3.305 0-5.508.242-5.962.309C3.353.703 1.085 2.735.735 5.313 0 13.025 1.122 17.39 5.005 19.165c1.736.793 3.65 1.236 5.594 1.318 1.946.07 3.84.144 5.86-.314.146-.034.291-.07.435-.105 1.32-.313 2.872-.842 4.207-1.668.013-.008.022-.022.022-.038v-2.07c0-.014-.005-.027-.014-.038-.01-.01-.022-.018-.036-.02-.013 0-.026 0-.04.005-1.728.41-3.493.617-5.27.616-3.06 0-3.882-1.444-3.882-1.444 2.62.46 5.295.467 7.918.018.6-.103 1.198-.226 1.79-.366 1.293-.324 2.62-.84 3.6-1.7 1.55-1.36 2.252-3.31 2.376-5.49.117-2.057.061-4.123-.166-6.17zm-3.3 11.07c-.06 1.65-.96 2.21-1.73 2.46-.63.21-1.94.31-3.92.31-3.18 0-3.93-.5-4.74-1.04-1.49-1.04-1.34-2.69-.6-3.42 1.5 0 2.13.83 2.66 1.42v-3.79c0-.18-.014-.36-.054-.55-.17-.94-.95-1.66-1.93-1.66-1.21 0-2.06.92-2.06 2.06v4.54l-.04.04h-2.36v-4.42c0-1.13.21-2.06.6-2.74.36-.62.86-1.12 1.5-1.5.66-.4 1.42-.6 2.27-.6 1.74 0 3.04.95 3.7 2.83.66-1.88 1.96-2.83 3.7-2.83.85 0 1.61.2 2.27.6.64.38 1.14.88 1.5 1.5.39.68.6 1.61.6 2.74z" />
    </svg>
  )
}

function IconBluesky({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M5.84 4.61c2.48 1.86 5.16 5.63 6.16 7.66 1-2.03 3.68-5.8 6.16-7.66C19.95 3.4 22.48 2.46 22.48 5.34c0 .57-.33 4.83-.52 5.52-.66 2.4-3.1 3.01-5.27 2.64 3.79.65 4.76 2.78 2.67 4.92-3.96 4.06-5.69-1.02-6.13-2.32-.08-.24-.12-.36-.12-.27 0-.09-.04.03-.12.27-.44 1.3-2.17 6.38-6.13 2.32-2.09-2.14-1.13-4.27 2.67-4.92-2.18.37-4.61-.24-5.27-2.64C3.85 10.17 3.52 5.91 3.52 5.34c0-2.88 2.53-1.94 4.32-.73z" />
    </svg>
  )
}

export type SocialKey = keyof SiteConfig['social']

/** Liste de référence des réseaux sociaux gérés par l'établissement.
 *  Exportée pour que le partage d'une notice s'appuie sur la même liste que le pied de page :
 *  un seul réglage dans l'administration alimente les deux affichages. */
export const SOCIAL_ITEMS: { key: SocialKey; label: string; icon: (p: { size?: number }) => JSX.Element }[] = [
  { key: 'facebook',  label: 'Facebook',     icon: ({ size }) => <Facebook size={size} /> },
  { key: 'x',         label: 'X',            icon: IconX },
  { key: 'instagram', label: 'Instagram',    icon: ({ size }) => <Instagram size={size} /> },
  { key: 'linkedin',  label: 'LinkedIn',     icon: ({ size }) => <Linkedin size={size} /> },
  { key: 'youtube',   label: 'YouTube',      icon: ({ size }) => <Youtube size={size} /> },
  { key: 'pinterest', label: 'Pinterest',    icon: IconPinterest },
  { key: 'mastodon',  label: 'Mastodon',     icon: IconMastodon },
  { key: 'bluesky',   label: 'Bluesky',      icon: IconBluesky },
]

export default function SocialLinks({ social, size = 16, className = '' }: Props) {
  const present = SOCIAL_ITEMS.filter(it => social[it.key])
  if (present.length === 0) return null
  return (
    <ul className={`flex items-center gap-3 ${className}`} aria-label="Réseaux sociaux">
      {present.map(it => (
        <li key={it.key}>
          <a href={social[it.key]!} target="_blank" rel="noopener noreferrer me"
            title={it.label}
            className="inline-flex items-center justify-center w-8 h-8 rounded-full text-gray-500 hover:text-primary hover:bg-primary/5 transition-colors">
            <it.icon size={size} />
            <span className="sr-only">{it.label}</span>
          </a>
        </li>
      ))}
    </ul>
  )
}
