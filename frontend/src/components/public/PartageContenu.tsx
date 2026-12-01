import { Link2, Mail, Share2 } from 'lucide-react'
import { notifier } from '../../lib/dialogue'

/** Partage d'un contenu du portail : réseaux, courriel, adresse. */
export default function PartageContenu({ titre, libelle }: { titre: string; libelle: string }) {
  const adresse = window.location.href
  const reseaux = [
    ['Facebook', `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(adresse)}`],
    ['X', `https://x.com/intent/post?url=${encodeURIComponent(adresse)}&text=${encodeURIComponent(titre)}`],
    ['LinkedIn', `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(adresse)}`],
  ]
  async function copier() {
    try {
      await navigator.clipboard.writeText(adresse)
      notifier("L'adresse est copiée.", 'succes')
    } catch { notifier("Votre navigateur n'a pas pu copier l'adresse.", 'erreur') }
  }
  const classe = 'inline-flex items-center gap-1.5 text-xs font-medium text-primary border border-primary/30 px-3 py-1.5 rounded-lg hover:bg-primary/5'
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label={libelle}>
      <Share2 size={14} className="text-gray-600" aria-hidden />
      {reseaux.map(([nom, url]) => (
        <a key={nom} href={url} target="_blank" rel="noopener noreferrer" className={classe}>{nom}<span className="sr-only"> (nouvel onglet)</span></a>
      ))}
      <a href={`mailto:?subject=${encodeURIComponent(titre)}&body=${encodeURIComponent(adresse)}`} className={classe}><Mail size={12} aria-hidden /> Courriel</a>
      <button type="button" onClick={copier} className={classe}><Link2 size={12} aria-hidden /> Copier le lien</button>
    </div>
  )
}
