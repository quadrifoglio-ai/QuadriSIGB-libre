// Bloc « widget » CMS : intègre une URL externe (oEmbed/iframe) de
// façon encadrée. La validation de domaine (liste blanche) est faite côté API ;
// ici on transforme les URL « page » des fournisseurs courants en URL embarquable.

function toEmbedUrl(raw: string): string {
  const url = (raw || '').trim()
  try {
    const u = new URL(url)
    const host = u.hostname.replace(/^www\./, '')
    // YouTube
    if (host === 'youtube.com' && u.searchParams.get('v')) {
      return `https://www.youtube.com/embed/${u.searchParams.get('v')}`
    }
    if (host === 'youtu.be') {
      return `https://www.youtube.com/embed${u.pathname}`
    }
    // Vimeo
    if (host === 'vimeo.com' && /^\/\d+/.test(u.pathname)) {
      return `https://player.vimeo.com/video${u.pathname}`
    }
    // Dailymotion
    if (host === 'dailymotion.com' && u.pathname.startsWith('/video/')) {
      return `https://geo.dailymotion.com/player.html?video=${u.pathname.split('/video/')[1]}`
    }
  } catch {
    /* URL invalide : on renvoie tel quel, l'iframe restera vide */
  }
  return url
}

export default function CmsWidget({ url, titre }: { url: string; titre?: string | null }) {
  const src = toEmbedUrl(url)
  return (
    <div className="rounded-2xl overflow-hidden border border-gray-100 bg-white shadow-sm">
      {titre && <h2 className="text-lg font-semibold text-gray-900 px-6 pt-5">{titre}</h2>}
      <div className="p-4">
        <div className="relative w-full overflow-hidden rounded-xl" style={{ aspectRatio: '16 / 9' }}>
          <iframe
            src={src}
            title={titre || 'Contenu intégré'}
            className="absolute inset-0 w-full h-full"
            loading="lazy"
            referrerPolicy="strict-origin-when-cross-origin"
            sandbox="allow-scripts allow-same-origin allow-popups allow-presentation"
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; fullscreen"
            allowFullScreen
          />
        </div>
      </div>
    </div>
  )
}
