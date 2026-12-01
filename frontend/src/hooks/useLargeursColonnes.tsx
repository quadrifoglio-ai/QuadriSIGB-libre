import { useCallback, useState, type KeyboardEvent, type PointerEvent } from 'react'

const LARGEUR_MIN = 40
const PAS_CLAVIER = 16

function lire(cle: string): Record<string, number> {
  try {
    const brut = localStorage.getItem(`colonnes:${cle}`)
    return brut ? JSON.parse(brut) : {}
  } catch {
    return {}
  }
}

function ecrire(cle: string, largeurs: Record<string, number>) {
  try {
    localStorage.setItem(`colonnes:${cle}`, JSON.stringify(largeurs))
  } catch {
    // Navigation privée ou stockage bloqué : les largeurs valent pour la séance seulement.
  }
}

/**
 * Largeurs de colonnes réglables à la souris et au clavier, mémorisées par tableau
 * dans le navigateur de l'agent. Le tableau passe en disposition fixe : chaque
 * colonne prend la largeur de son élément <col>, que la poignée modifie.
 */
export function useLargeursColonnes(cle: string, defauts: Record<string, number>) {
  const [largeurs, setLargeurs] = useState<Record<string, number>>(() => ({ ...defauts, ...lire(cle) }))

  const regler = useCallback((colonne: string, largeur: number) => {
    setLargeurs(prec => {
      const suivantes = { ...prec, [colonne]: Math.max(LARGEUR_MIN, Math.round(largeur)) }
      ecrire(cle, suivantes)
      return suivantes
    })
  }, [cle])

  const reinitialiser = useCallback((colonne: string) => {
    regler(colonne, defauts[colonne])
  }, [regler, defauts])

  const total = Object.values(largeurs).reduce((a, b) => a + b, 0)

  return { largeurs, regler, reinitialiser, total }
}

interface PoigneeProps {
  colonne: string
  libelle: string
  largeur: number
  regler: (colonne: string, largeur: number) => void
  reinitialiser: (colonne: string) => void
}

/** Poignée posée au bord droit d'un en-tête ; l'en-tête doit être en position relative. */
export function PoigneeColonne({ colonne, libelle, largeur, regler, reinitialiser }: PoigneeProps) {
  const saisir = (e: PointerEvent<HTMLSpanElement>) => {
    e.preventDefault()
    e.stopPropagation()
    const depart = e.clientX
    const initiale = largeur
    const bouger = (ev: globalThis.PointerEvent) => regler(colonne, initiale + ev.clientX - depart)
    const lacher = () => {
      window.removeEventListener('pointermove', bouger)
      window.removeEventListener('pointerup', lacher)
      document.body.style.cursor = ''
    }
    document.body.style.cursor = 'col-resize'
    window.addEventListener('pointermove', bouger)
    window.addEventListener('pointerup', lacher)
  }
  const clavier = (e: KeyboardEvent<HTMLSpanElement>) => {
    if (e.key === 'ArrowLeft') { e.preventDefault(); regler(colonne, largeur - PAS_CLAVIER) }
    if (e.key === 'ArrowRight') { e.preventDefault(); regler(colonne, largeur + PAS_CLAVIER) }
  }
  return (
    <span
      role="separator"
      aria-orientation="vertical"
      aria-label={`Largeur de la colonne ${libelle}`}
      aria-valuenow={largeur}
      tabIndex={0}
      title="Tirer pour élargir ; double clic pour revenir à la largeur d'origine"
      onPointerDown={saisir}
      onDoubleClick={() => reinitialiser(colonne)}
      onKeyDown={clavier}
      onClick={e => e.stopPropagation()}
      className="absolute top-0 right-0 h-full w-2 cursor-col-resize select-none touch-none
                 after:absolute after:right-0.5 after:top-1/4 after:h-1/2 after:w-px after:bg-gray-200
                 hover:after:bg-primary focus-visible:outline-none focus-visible:after:bg-primary"
    />
  )
}
