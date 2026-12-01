import { useMemo, useRef, useState } from 'react'
import { QRCodeCanvas } from 'qrcode.react'
import { QrCode, Link2, Check, Download } from 'lucide-react'
import { SOCIAL_ITEMS, type SocialKey } from './SocialLinks'

/** Partage d'une notice du catalogue public.
 *
 *  Deux moyens sont offerts au lecteur :
 *   : un code bidimensionnel (code QR) de l'adresse stable de la notice, pour passer
 *     de l'écran au téléphone sans recopier une adresse ;
 *   : des liens de partage vers les seuls réseaux sociaux que l'établissement a
 *     déclarés dans l'administration, ce qui évite d'afficher des réseaux où la
 *     bibliothèque n'est pas présente.
 *
 *  Le code est calculé dans le navigateur par la bibliothèque `qrcode.react`, livrée
 *  avec l'application : aucune image n'est demandée à un domaine tiers, et la page
 *  publique n'expose donc jamais le lecteur à un service extérieur.
 */

/** Fabrique l'adresse de partage d'un réseau à partir de l'adresse de la notice,
 *  de son titre et du compte déclaré par l'établissement.
 *  Retourne null quand le réseau n'offre pas de partage depuis une page web. */
type Fabrique = (url: string, titre: string, compte: string) => string | null

const FABRIQUES: Partial<Record<SocialKey, Fabrique>> = {
  facebook: url => `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(url)}`,
  x: (url, titre) => `https://x.com/intent/post?url=${encodeURIComponent(url)}&text=${encodeURIComponent(titre)}`,
  linkedin: url => `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(url)}`,
  pinterest: (url, titre) =>
    `https://www.pinterest.com/pin/create/button/?url=${encodeURIComponent(url)}&description=${encodeURIComponent(titre)}`,
  bluesky: (url, titre) => `https://bsky.app/intent/compose?text=${encodeURIComponent(`${titre} ${url}`)}`,
  // Mastodon est un réseau d'instances : le partage doit viser l'instance de
  // l'établissement, que l'on déduit de l'adresse du compte déclaré.
  mastodon: (url, titre, compte) => {
    try {
      return `${new URL(compte).origin}/share?text=${encodeURIComponent(`${titre} ${url}`)}`
    } catch {
      return null
    }
  },
  // Instagram et YouTube n'offrent pas de partage d'un lien depuis une page web :
  // aucun bouton n'est affiché pour eux, plutôt qu'un bouton qui ne ferait rien.
}

interface Props {
  noticeId: number
  titre: string
  /** Paramètres publics de l'établissement, dont les comptes `social_*` du pied de page. */
  params: Record<string, string>
}

export default function PartageNotice({ noticeId, titre, params }: Props) {
  const [codeVisible, setCodeVisible] = useState(false)
  const [copie, setCopie] = useState(false)
  const canvasRef = useRef<HTMLCanvasElement>(null)

  // Adresse stable de la notice : on repart de la route publique plutôt que de
  // l'adresse courante, qui porte les critères de recherche (?q=…) et ne se partage pas.
  const urlStable = useMemo(() => {
    const origine = typeof window === 'undefined' ? '' : window.location.origin
    return `${origine}/catalogue/${noticeId}`
  }, [noticeId])

  const reseaux = SOCIAL_ITEMS.map(item => {
    const compte = params[`social_${item.key}`]
    const fabrique = FABRIQUES[item.key]
    if (!compte || !fabrique) return null
    const lien = fabrique(urlStable, titre, compte)
    return lien ? { ...item, lien } : null
  }).filter((r): r is (typeof SOCIAL_ITEMS)[number] & { lien: string } => r !== null)

  const copierLien = async () => {
    try {
      await navigator.clipboard.writeText(urlStable)
      setCopie(true)
      window.setTimeout(() => setCopie(false), 2500)
    } catch {
      // Le presse-papiers est refusé hors connexion sécurisée : l'adresse reste
      // lisible sous le code bidimensionnel, le lecteur peut la sélectionner.
      setCodeVisible(true)
    }
  }

  // Le code bidimensionnel est dessiné dans un canevas : on peut donc l'enregistrer
  // en image pour l'imprimer sur un signet ou une affichette de rayon.
  const telechargerCode = () => {
    const canvas = canvasRef.current
    if (!canvas) return
    const a = document.createElement('a')
    a.href = canvas.toDataURL('image/png')
    a.download = `notice-${noticeId}-code-qr.png`
    a.click()
  }

  return (
    <div className="mt-4">
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => setCodeVisible(v => !v)}
          aria-expanded={codeVisible}
          aria-controls={`partage-code-${noticeId}`}
          className="inline-flex items-center gap-1.5 text-sm text-gray-600 hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded">
          <QrCode size={15} aria-hidden />
          {codeVisible ? 'Masquer le code QR de cette notice' : 'Afficher le code QR de cette notice'}
        </button>

        <button
          type="button"
          onClick={copierLien}
          className="inline-flex items-center gap-1.5 text-sm text-gray-600 hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded">
          {copie ? <Check size={15} aria-hidden /> : <Link2 size={15} aria-hidden />}
          {copie ? 'Adresse de la notice copiée' : "Copier l'adresse de la notice"}
        </button>

        {reseaux.length > 0 && (
          <ul className="flex flex-wrap items-center gap-2" aria-label="Partager cette notice sur les réseaux sociaux de la bibliothèque">
            {reseaux.map(r => (
              <li key={r.key}>
                <a
                  href={r.lien}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center justify-center w-8 h-8 rounded-full text-gray-500 hover:text-primary hover:bg-primary/5 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary">
                  <r.icon size={16} />
                  <span className="sr-only">Partager cette notice sur {r.label}</span>
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>

      {codeVisible && (
        <div id={`partage-code-${noticeId}`} className="mt-3 bg-gray-50 border border-gray-200 rounded-xl p-4 inline-block">
          <QRCodeCanvas
            ref={canvasRef}
            value={urlStable}
            size={160}
            marginSize={2}
            level="M"
            title={`Code QR renvoyant à la notice « ${titre} »`}
          />
          <p className="mt-2 text-xs text-gray-600 max-w-[220px] break-all">{urlStable}</p>
          <button
            type="button"
            onClick={telechargerCode}
            className="mt-2 inline-flex items-center gap-1.5 text-xs text-gray-600 hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded">
            <Download size={13} aria-hidden /> Enregistrer le code QR en image
          </button>
        </div>
      )}
    </div>
  )
}
