import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'

/**
 * Notifications et boîtes de dialogue de l'application.
 * Aucune fenêtre du navigateur : elles bloquent la page, ignorent la charte
 * et se lisent comme un prototype. Celles-ci se ferment au clavier.
 */
type Genre = 'info' | 'succes' | 'erreur'

function zone(id: string, role: string): HTMLElement {
  let el = document.getElementById(id)
  if (!el) {
    el = document.createElement('div')
    el.id = id
    el.setAttribute('role', role)
    el.setAttribute('aria-live', 'polite')
    el.className = 'fixed bottom-4 left-1/2 -translate-x-1/2 z-[100] flex flex-col gap-2 w-[min(28rem,calc(100%-2rem))]'
    document.body.appendChild(el)
  }
  return el
}

export function notifier(texte: string, genre: Genre = 'info') {
  const carte = document.createElement('div')
  const couleur = genre === 'erreur' ? 'bg-red-700' : genre === 'succes' ? 'bg-green-700' : 'bg-gray-800'
  carte.className = `${couleur} text-white text-sm rounded-xl shadow-lg px-4 py-3`
  carte.textContent = texte
  zone('zone-notifications', 'status').appendChild(carte)
  setTimeout(() => carte.remove(), genre === 'erreur' ? 8000 : 4500)
}

function Dialogue({ question, avecSaisie, multiligne, defaut, valider, fermer }: {
  question: string; avecSaisie: boolean; multiligne: boolean; defaut: string
  valider: string; fermer: (reponse: string | null) => void
}) {
  const [valeur, setValeur] = useState(defaut)
  const boite = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const precedent = document.activeElement as HTMLElement | null
    boite.current?.querySelector<HTMLElement>('input,textarea,button')?.focus()
    return () => precedent?.focus?.()
  }, [])
  const classeChamp = 'mt-3 w-full border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-900'
  return (
    <div className="fixed inset-0 z-[110] flex items-center justify-center bg-black/40 p-4"
      onKeyDown={e => { e.stopPropagation(); if (e.key === 'Escape') fermer(null) }}>
      <div ref={boite} role="dialog" aria-modal="true" aria-label={question}
        className="bg-white rounded-2xl shadow-xl w-full max-w-md p-5">
        <form onSubmit={e => { e.preventDefault(); fermer(avecSaisie ? valeur : '') }}>
          <p className="text-sm font-medium text-gray-900 whitespace-pre-line">{question}</p>
          {avecSaisie && (multiligne
            ? <textarea aria-label={question} rows={5} value={valeur} onChange={e => setValeur(e.target.value)} className={classeChamp} />
            : <input aria-label={question} value={valeur} onChange={e => setValeur(e.target.value)} className={classeChamp} />)}
          <div className="mt-4 flex justify-end gap-2">
            <button type="button" onClick={() => fermer(null)}
              className="px-4 py-2 rounded-lg text-sm font-medium text-gray-700 bg-gray-100 hover:bg-gray-200">Annuler</button>
            <button type="submit" className="px-4 py-2 rounded-lg text-sm font-medium text-white bg-primary hover:bg-primary/90">{valider}</button>
          </div>
        </form>
      </div>
    </div>
  )
}

function ouvrir(question: string, avecSaisie: boolean, defaut: string, multiligne: boolean, valider: string): Promise<string | null> {
  return new Promise(resoudre => {
    const hote = document.createElement('div')
    document.body.appendChild(hote)
    const racine = createRoot(hote)
    racine.render(<Dialogue question={question} avecSaisie={avecSaisie} defaut={defaut} multiligne={multiligne} valider={valider}
      fermer={reponse => { racine.unmount(); hote.remove(); resoudre(reponse) }} />)
  })
}

/** Rend true si l'usager confirme. */
export async function demander(question: string, valider = 'Confirmer'): Promise<boolean> {
  return (await ouvrir(question, false, '', false, valider)) !== null
}

/** Rend le texte saisi, ou null si l'usager renonce. */
export function saisir(question: string, defaut = '', multiligne = false): Promise<string | null> {
  return ouvrir(question, true, defaut, multiligne, 'Valider')
}

/** Motif lisible d'un refus du serveur. */
export function messageErreur(e: any, defaut = 'Erreur'): string {
  const d = e?.response?.data?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x: any) => x.msg).join(' ; ')
  return e?.message ?? defaut
}
