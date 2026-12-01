import { ReactElement, useCallback, useEffect, useRef, useState } from 'react'

interface Demande {
  texte: string
  action: string
  resoudre: (accord: boolean) => void
}

/** Boîte de confirmation de l'application : `await demander('…')` rend vrai ou faux, Échap refuse. */
export function useConfirmation(): [(texte: string, action?: string) => Promise<boolean>, ReactElement | null] {
  const [demande, setDemande] = useState<Demande | null>(null)
  const bouton = useRef<HTMLButtonElement>(null)

  const demander = useCallback((texte: string, action = 'Confirmer') =>
    new Promise<boolean>(resoudre => setDemande({ texte, action, resoudre })), [])

  const fermer = useCallback((accord: boolean) => {
    setDemande(d => { d?.resoudre(accord); return null })
  }, [])

  useEffect(() => {
    if (!demande) return
    bouton.current?.focus()
    const touche = (e: KeyboardEvent) => { if (e.key === 'Escape') fermer(false) }
    document.addEventListener('keydown', touche)
    return () => document.removeEventListener('keydown', touche)
  }, [demande, fermer])

  const element = demande ? (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/40 p-4" onClick={() => fermer(false)}>
      <div role="alertdialog" aria-modal="true" aria-label="Confirmation" onClick={e => e.stopPropagation()}
        className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full">
        <p className="text-sm text-gray-700 whitespace-pre-line">{demande.texte}</p>
        <div className="flex justify-end gap-2 mt-5">
          <button onClick={() => fermer(false)} className="px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
          <button ref={bouton} onClick={() => fermer(true)} className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90">{demande.action}</button>
        </div>
      </div>
    </div>
  ) : null

  return [demander, element]
}
