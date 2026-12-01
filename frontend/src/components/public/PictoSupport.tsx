import { Book, BookOpen, Disc3, FileText, Film, Gamepad2, Globe, Headphones, Image, Map, Music, Newspaper, Smartphone, type LucideIcon } from 'lucide-react'

/** Pictogramme du support : le libellé reste écrit à côté, le dessin ne fait qu'accélérer la lecture. */
const PICTOS: [RegExp, LucideIcon][] = [
  [/numeri|ebook|livre_num|pnb/, Smartphone],
  [/electronique|ressource|web|site/, Globe],
  [/periodique|revue|journal|presse/, Newspaper],
  [/video|dvd|film|blu/, Film],
  [/audio_livre|livre_audio|audiolivre|lu/, Headphones],
  [/cd|disque|vinyle/, Disc3],
  [/musique|partition/, Music],
  [/jeu/, Gamepad2],
  [/carte|plan/, Map],
  [/image|photo|estampe/, Image],
  [/manuscrit|these|memoire|article|rapport/, FileText],
  [/bd|bande|album/, BookOpen],
]

export function PictoSupport({ type, taille = 11 }: { type?: string | null; taille?: number }) {
  const code = (type ?? '').toLowerCase()
  const Picto = PICTOS.find(([motif]) => motif.test(code))?.[1] ?? Book
  return <Picto size={taille} aria-hidden className="shrink-0" />
}
