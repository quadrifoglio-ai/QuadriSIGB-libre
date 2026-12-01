import { useEffect, useState, useRef, useId } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useParams, Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, BookOpen, MapPin, Check, Clock, BookmarkPlus, RefreshCw, Smartphone, Headphones, Download, Image, ChevronLeft, ChevronRight, List, Plus, Star, Bell, User, Archive, RotateCw, RotateCcw, Maximize2, SunMedium, Contrast, Mail, Code, ExternalLink, Heart } from 'lucide-react'
import { clsx } from 'clsx'
import BookCover from '../components/BookCover'
import PdfViewer from '../components/PdfViewer'
import AVPlayer from '../components/AVPlayer'
import Contributions from '../components/Contributions'
import LeafletMap from '../components/LeafletMap'
import PartageNotice from '../components/public/PartageNotice'
import { usePatronAuth } from '../contexts/PublicAuthContext'
import { notifier } from '../lib/dialogue'
import { PictoSupport } from '../components/public/PictoSupport'

const TYPE_LABELS: Record<string, string> = {
  monographie: 'Livre', periodique: 'Périodique', dvd: 'DVD',
  numerique: 'Numérique', manuscrit: 'Manuscrit', carte: 'Carte',
  texte_imprime: 'Texte imprimé', musique_notee: 'Musique notée', video: 'Vidéo', document_sonore: 'Document sonore', musique: 'Musique', ressource_electronique: 'Ressource électronique', multimedia: 'Multimédia', objet: 'Objet',
}

function sz(zones: any[], zoneCode: string, szCode: string): string | null {
  const z = zones?.find((z: any) => z.code === zoneCode)
  if (!z) return null
  const s = z.sous_zones?.find((s: any) => s.code === szCode)
  return s?.valeur ?? null
}

function allSz(zones: any[], zoneCode: string, szCode: string): string[] {
  return zones
    ?.filter((z: any) => z.code === zoneCode)
    .flatMap((z: any) => z.sous_zones?.filter((s: any) => s.code === szCode).map((s: any) => s.valeur) ?? [])
    ?? []
}

interface Field { id: number; zone_code: string; sous_zone_code: string; libelle: string; section: string; ordre: number; rebond?: number | boolean }

/** Valeur d'un champ : avec le rebond, chaque valeur relance une recherche. */
function ValeurChamp({ champ, zones }: { champ: Field; zones: any[] }) {
  const valeurs = allSz(zones, champ.zone_code, champ.sous_zone_code)
  if (!champ.rebond) return <>{valeurs.join(', ')}</>
  return (
    <>
      {valeurs.map((v, i) => (
        <span key={i}>
          {i > 0 && ', '}
          <Link to={`/catalogue?q=${encodeURIComponent(v)}`} className="text-primary hover:underline"
            title={`Rechercher « ${v} »`}>{v}</Link>
        </span>
      ))}
    </>
  )
}

function ListeSimilaires({ titre, items }: { titre: string; items: any[] }) {
  if (!items?.length) return null
  return (
    <div className="mb-4 last:mb-0">
      <h3 className="text-sm font-semibold text-gray-700 mb-1">{titre}</h3>
      <ul className="divide-y divide-gray-50">
        {items.map(d => (
          <li key={d.id}>
            <Link to={`/catalogue/${d.id}`} className="flex items-center gap-3 py-2 group">
              <BookCover noticeId={d.id} isbn={d.isbn} size="S" className="w-8 h-11 shrink-0" />
              <span className="min-w-0 text-sm font-medium text-gray-900 truncate group-hover:text-primary">
                {d.titre ?? 'Sans titre'}{d.libelle ? <span className="block text-xs font-normal text-gray-500">{d.libelle}</span> : null}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

function DocumentsSimilaires({ noticeId }: { noticeId: number }) {
  const { data } = useQuery<any>({
    queryKey: ['notice-similaires', noticeId],
    queryFn: () => axios.get(`/api/public/notices/${noticeId}/similaires`).then(r => r.data),
  })
  if (!data) return null
  const vide = !data.associes?.length && !data.version_numerique?.length && !data.meme_auteur?.length && !data.meme_theme?.length
  if (vide) return null
  return (
    <section className="mt-6 bg-white rounded-2xl border border-gray-100 p-5">
      <h2 className="flex items-center gap-2 font-semibold text-gray-900 mb-3">
        <BookOpen size={16} className="text-primary" aria-hidden /> Documents similaires
      </h2>
      <ListeSimilaires titre="Choisis par les bibliothécaires" items={data.associes} />
      <ListeSimilaires titre="Version numérique" items={data.version_numerique} />
      <ListeSimilaires titre={data.auteur ? `Du même auteur : ${data.auteur}` : 'Du même auteur'} items={data.meme_auteur} />
      <ListeSimilaires titre="Sur le même thème" items={data.meme_theme} />
    </section>
  )
}

function MediasNotice({ noticeId }: { noticeId: number }) {
  const { data = [] } = useQuery<{ id: number; nature_libelle: string; titre?: string | null; url: string; forme: string; adresse: string; fournisseur?: string | null }[]>({
    queryKey: ['notice-medias-public', noticeId],
    queryFn: () => axios.get(`/api/public/notices/${noticeId}/medias`).then(r => r.data),
  })
  if (!data.length) return null
  return (
    <section className="mb-6" data-testid="medias-public">
      <h2 className="text-sm font-semibold text-gray-700 mb-2">Vidéos et extraits</h2>
      <div className="grid sm:grid-cols-2 gap-4">
        {data.map(m => {
          const titre = m.titre ? `${m.nature_libelle} : ${m.titre}` : m.nature_libelle
          return (
            <figure key={m.id} className="min-w-0">
              {m.forme === 'cadre' && (
                <div className="relative w-full rounded-lg overflow-hidden bg-black" style={{ aspectRatio: '16 / 9' }}>
                  <iframe src={m.adresse} title={titre} className="absolute inset-0 w-full h-full" loading="lazy" referrerPolicy="no-referrer"
                    allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowFullScreen />
                </div>
              )}
              {m.forme === 'video' && <video src={m.adresse} controls preload="none" className="w-full rounded-lg bg-black" aria-label={titre} />}
              {m.forme === 'audio' && <audio src={m.adresse} controls preload="none" className="w-full" aria-label={titre} />}
              {m.forme === 'lien' && (
                <a href={m.adresse} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-sm text-primary border border-primary/30 px-3 py-1 rounded-lg hover:bg-primary/5">
                  <ExternalLink size={13} aria-hidden /> Ouvrir le média
                </a>
              )}
              <figcaption className="text-xs text-gray-500 mt-1">{titre}{m.fournisseur ? `, source : ${m.fournisseur}` : ''}</figcaption>
            </figure>
          )
        })}
      </div>
    </section>
  )
}

function LiensExternes({ noticeId, zones }: { noticeId: number; zones: any[] }) {
  const { data = [] } = useQuery<{ libelle: string; url: string }[]>({
    queryKey: ['notice-liens-externes', noticeId],
    queryFn: () => axios.get(`/api/public/notices/${noticeId}/liens-externes`).then(r => r.data),
  })
  const zones856 = zones.filter(z => z.code === '856').map(z => ({
    url: z.sous_zones?.find((s: any) => s.code === 'u')?.valeur as string | undefined,
    libelle: (z.sous_zones?.find((s: any) => s.code === 'y' || s.code === 'z')?.valeur as string | undefined),
  })).filter(l => l.url && /^https?:\/\//i.test(l.url))
  const liens = [...data, ...zones856.map(l => ({ url: l.url!, libelle: l.libelle || 'Lien externe' }))]
  if (!liens.length) return null
  return (
    <section className="mb-6">
      <h2 className="text-sm font-semibold text-gray-700 mb-2">Pour aller plus loin</h2>
      <ul className="flex flex-wrap gap-2">
        {liens.map((l, i) => (
          <li key={i}>
            <a href={l.url} target="_blank" rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 text-sm text-primary border border-primary/30 px-3 py-1 rounded-lg hover:bg-primary/5">
              <ExternalLink size={13} aria-hidden /> {l.libelle}
            </a>
          </li>
        ))}
      </ul>
    </section>
  )
}

interface NoticeImage {
  id: number; filename: string; legende?: string; url: string; mime_type?: string; pdf_url?: string;
  media_duration_seconds?: number | null; media_video_codec?: string | null;
  media_audio_codec?: string | null; media_bitrate?: number | null;
  width?: number | null; height?: number | null;
  geo_lat?: number | null; geo_lon?: number | null;
}

interface OcrHit { notice_image_id: number; page: number; x: number; y: number; w: number; h: number; text: string }

function ImageViewer({ images, searchTerm, noticeId, droits, token }: { images: NoticeImage[]; searchTerm?: string; noticeId: number; droits?: any; token?: string | null }) {
  const [current, setCurrent] = useState(0)

  async function downloadDoc(imageId: number, res: 'br' | 'hd') {
    try {
      const r = await fetch(`/api/public/notices/${noticeId}/images/${imageId}/download?res=${res}`,
        { headers: token ? { Authorization: `Bearer ${token}` } : {} })
      if (!r.ok) { notifier(r.status === 403 ? "Téléchargement non autorisé par votre contrat d'accès." : 'Téléchargement indisponible.', 'erreur'); return }
      const blob = await r.blob()
      const u = URL.createObjectURL(blob)
      const a = document.createElement('a'); a.href = u; a.download = `document_${imageId}_${res}`; a.click()
      URL.revokeObjectURL(u)
    } catch { notifier('Téléchargement indisponible.', 'erreur') }
  }
  const [rotation, setRotation] = useState(0)
  const [brightness, setBrightness] = useState(1)
  const [contrast, setContrast] = useState(1)
  const viewerRef = useRef<HTMLDivElement>(null)
  const wrapperRef = useRef<HTMLDivElement>(null)
  const osdRef = useRef<any>(null)
  const [showAdjust, setShowAdjust] = useState(false)

  // ── Récupération des bbox OCR pour overlay highlight ─────────────────────────
  // Endpoint dépendant du module OCR ; absent → silencieux.
  const { data: ocrHits } = useQuery<{ hits: OcrHit[] }>({
    queryKey: ['ocr-hits', noticeId, searchTerm],
    enabled: !!(searchTerm && searchTerm.length >= 2),
    queryFn: () =>
      axios
        .get(`/api/public/notices/${noticeId}/ocr-hits`, { params: { q: searchTerm } })
        .then(r => r.data)
        .catch(() => ({ hits: [] })),
  })

  // ── Initialisation OSD ────────────────────────────────────────────────────────
  useEffect(() => {
    if (!viewerRef.current || !images.length) return
    let viewer: any
    ;(async () => {
      // Visionneuse chargée depuis le paquet installé avec l'application, et
      // boutons servis par le serveur : aucune requête vers un domaine tiers.
      const OSD = (await import('openseadragon')).default
      viewer = OSD({
        element: viewerRef.current ?? undefined,
        prefixUrl: '/openseadragon/images/',
        tileSources: { type: 'image', url: images[current].url },
        showNavigator: true,
        navigatorPosition: 'BOTTOM_RIGHT',
        maxZoomLevel: 10,
        gestureSettingsMouse: { clickToZoom: false, dblClickToZoom: true },
      })
      osdRef.current = viewer

      // Ajout des overlays OCR une fois l'image chargée
      viewer.addHandler('open', () => {
        const imgId = images[current].id
        const hits = (ocrHits?.hits ?? []).filter(h => h.notice_image_id === imgId)
        hits.forEach((h, idx) => {
          const overlay = document.createElement('div')
          overlay.className = 'osd-ocr-highlight'
          overlay.setAttribute('data-ocr-idx', String(idx))
          overlay.style.cssText = 'background: rgba(255,235,59,0.35); border: 1px solid rgba(245,158,11,0.6); pointer-events: none;'
          const rect = viewer.viewport.imageToViewportRectangle(
            new OSD.Rect(h.x, h.y, h.w || 1, h.h || 1)
          )
          viewer.addOverlay({ element: overlay, location: rect })
        })
      })
    })()
    return () => { if (viewer) viewer.destroy() }
  }, [images, current, ocrHits])

  // ── Rotation : applique sur le viewport OSD ──────────────────────────────────
  useEffect(() => {
    if (osdRef.current?.viewport) osdRef.current.viewport.setRotation(rotation)
  }, [rotation])

  if (!images.length) return null

  const currentImage = images[current]
  const isPdf = currentImage.mime_type === 'application/pdf' || currentImage.pdf_url

  const rotateBy = (delta: number) => setRotation(r => ((r + delta) % 360 + 360) % 360)
  const toggleFullscreen = () => {
    const el = wrapperRef.current
    if (!el) return
    if (!document.fullscreenElement) el.requestFullscreen?.()
    else document.exitFullscreen?.()
  }

  const filterStyle: React.CSSProperties = {
    filter: `brightness(${brightness}) contrast(${contrast})`,
    transition: 'filter 120ms',
  }

  return (
    <section className="mb-6">
      <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
        <Image size={14} className="text-primary" /> Document numérisé
      </h2>
      {isPdf ? (
        <PdfViewer url={currentImage.pdf_url || currentImage.url} searchTerm={searchTerm} />
      ) : (
        <div ref={wrapperRef} className="rounded-xl border border-gray-200 overflow-hidden bg-gray-900 relative">
          <div ref={viewerRef} style={{ height: 450, width: '100%', ...filterStyle }} />

          {/* Toolbar overlay */}
          <div className="absolute top-2 left-2 flex items-center gap-1 bg-white/90 backdrop-blur rounded-lg shadow px-1 py-1 text-gray-700">
            <button onClick={() => rotateBy(-90)} title="Rotation gauche" className="p-1.5 hover:bg-gray-100 rounded-md"><RotateCcw size={15} /></button>
            <button onClick={() => rotateBy(90)} title="Rotation droite" className="p-1.5 hover:bg-gray-100 rounded-md"><RotateCw size={15} /></button>
            <span className="w-px h-4 bg-gray-200 mx-1" />
            <button onClick={() => setShowAdjust(s => !s)} title="Luminosité / Contraste"
              className={clsx('p-1.5 hover:bg-gray-100 rounded-md', showAdjust && 'bg-gray-100')}>
              <SunMedium size={15} />
            </button>
            <button onClick={toggleFullscreen} title="Plein écran" className="p-1.5 hover:bg-gray-100 rounded-md"><Maximize2 size={15} /></button>
            {droits?.dl_br ? (
              <button onClick={() => downloadDoc(currentImage.id, 'br')} title="Télécharger (basse résolution)" className="p-1.5 hover:bg-gray-100 rounded-md inline-flex items-center">
                <Download size={15} />
              </button>
            ) : null}
            {droits?.dl_hd ? (
              <button onClick={() => downloadDoc(currentImage.id, 'hd')} title="Télécharger (haute résolution)" className="p-1.5 hover:bg-gray-100 rounded-md inline-flex items-center gap-0.5 text-xs font-semibold">
                <Download size={15} /> HD
              </button>
            ) : null}
          </div>

          {/* Sliders luminosité / contraste */}
          {showAdjust && (
            <div className="absolute top-12 left-2 bg-white/95 backdrop-blur rounded-lg shadow px-3 py-2 space-y-2 text-xs text-gray-700 w-52">
              <label className="flex items-center gap-2">
                <SunMedium size={13} />
                <span className="w-16">Luminosité</span>
                <input type="range" min="0.5" max="2" step="0.05" value={brightness}
                  onChange={e => setBrightness(parseFloat(e.target.value))}
                  className="flex-1" />
                <button onClick={() => setBrightness(1)} className="text-[10px] text-gray-400 hover:text-gray-700">×</button>
              </label>
              <label className="flex items-center gap-2">
                <Contrast size={13} />
                <span className="w-16">Contraste</span>
                <input type="range" min="0.5" max="2" step="0.05" value={contrast}
                  onChange={e => setContrast(parseFloat(e.target.value))}
                  className="flex-1" />
                <button onClick={() => setContrast(1)} className="text-[10px] text-gray-400 hover:text-gray-700">×</button>
              </label>
            </div>
          )}

          {/* Indicateur de matches OCR */}
          {searchTerm && (ocrHits?.hits?.length ?? 0) > 0 && (
            <div className="absolute bottom-2 left-2 bg-amber-100 border border-amber-200 text-amber-900 rounded-md px-2 py-1 text-xs">
              {ocrHits!.hits.filter(h => h.notice_image_id === currentImage.id).length} occurrence(s) sur cette page
            </div>
          )}
        </div>
      )}
      {images.length > 1 && (
        <div className="flex items-center justify-center gap-3 mt-3">
          <button onClick={() => { setCurrent(i => Math.max(0, i - 1)); setRotation(0) }} disabled={current === 0}
            aria-label="Image précédente"
            className="p-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 disabled:opacity-30">
            <ChevronLeft size={16} />
          </button>
          <span className="text-sm text-gray-500">{current + 1} / {images.length}</span>
          <button onClick={() => { setCurrent(i => Math.min(images.length - 1, i + 1)); setRotation(0) }} disabled={current === images.length - 1}
            aria-label="Image suivante"
            className="p-1.5 rounded-lg border border-gray-200 hover:bg-gray-50 disabled:opacity-30">
            <ChevronRight size={16} />
          </button>
        </div>
      )}
      {currentImage.legende && (
        <p className="text-xs text-gray-500 text-center mt-2 italic">{currentImage.legende}</p>
      )}
      <ImageLicenceBadge imageId={currentImage.id} />
    </section>
  )
}

function ImageLicenceBadge({ imageId }: { imageId: number }) {
  const { data: licence } = useQuery({
    queryKey: ['image-licence', imageId],
    queryFn: () => axios.get(`/api/public/images/${imageId}/licence`).then(r => r.data),
  })
  if (!licence) return null
  const labels: Record<string, string> = {
    domaine_public: 'Domaine public', creative_commons: 'Creative Commons',
    licence_ouverte: 'Licence Ouverte', droit_auteur: "Droit d'auteur",
    licence_commerciale: 'Licence commerciale', usage_interne: 'Usage interne', autre: 'Autre',
  }
  return (
    <p className="text-[10px] text-gray-400 text-center mt-1">
      {labels[licence.type_contrat] || licence.type_contrat}
      {licence.licence_code && `, ${licence.licence_code}`}
      {licence.titulaire && `, © ${licence.titulaire}`}
    </p>
  )
}

interface Exemplaire {
  id: number; code_barres: string; cote: string; localisation?: string
  section?: string; statut: string; statut_libelle?: string; pret_possible: number; reservable?: number; site_nom?: string; site_present_nom?: string; transit_vers?: string; date_retour_prevue?: string
  note_publique?: string; format_exemplaire?: string; nb_licences?: number; licences_utilisees?: number; url_acces?: string; drm_type?: string; pret_numerique?: boolean
}

function ReserverButton({ noticeId, token, exemplaireId, libelle }: { noticeId: number; token: string | null; exemplaireId?: number; libelle?: string }) {
  const uid = useId()
  const [done, setDone] = useState(false)
  const [siteId, setSiteId] = useState<number | null>(null)
  const { data: options } = useQuery<{ sites: { id: number; nom: string }[]; choix_retrait: boolean }>({
    queryKey: ['notice-retrait', noticeId],
    queryFn: () => axios.get(`/api/public/notices/${noticeId}/retrait`).then(r => r.data),
  })
  const sites = options?.sites ?? []
  const choix = !!options?.choix_retrait && sites.length > 1
  const mut = useMutation({
    mutationFn: () => axios.post('/api/public/mon-compte/reserver',
      { notice_id: noticeId, ...(siteId ? { site_id: siteId } : {}), ...(exemplaireId ? { exemplaire_id: exemplaireId } : {}) },
      { headers: { Authorization: `Bearer ${token}` } }
    ),
    onSuccess: () => setDone(true),
  })
  if (done) {
    return <p className="text-sm text-green-700 font-medium flex items-center gap-2"><Check size={14} aria-hidden /> Réservation enregistrée</p>
  }
  return (
    <div>
      {choix && (
        <div className="mb-2">
          <label htmlFor={`${uid}-1`} className="text-xs text-gray-600 block mb-1">Bibliothèque de retrait</label>
          <select id={`${uid}-1`} value={siteId ?? ''} onChange={e => setSiteId(e.target.value ? Number(e.target.value) : null)}
            className="w-full border rounded-lg px-3 py-1.5 text-sm bg-white">
            <option value="">Choisir une bibliothèque</option>
            {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
        </div>
      )}
      <button onClick={() => mut.mutate()} disabled={mut.isPending || (choix && !siteId)}
        className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
        {mut.isPending ? <RefreshCw size={13} className="animate-spin" aria-hidden /> : <BookmarkPlus size={13} aria-hidden />}
        {libelle ?? 'Réserver ce titre'}
      </button>
      {mut.isError && <p className="text-xs text-red-700 mt-1.5">{(mut.error as any)?.response?.data?.detail ?? 'Erreur.'}</p>}
    </div>
  )
}

// ── Prêt de livre numérique ─────────────────────────────────────────────────

function EmprunterNumerique({ exemplaireId, token, disponible }: { exemplaireId: number; token: string | null; disponible: boolean }) {
  const qc = useQueryClient()
  const [lien, setLien] = useState<{ lien: string; date_fin: string } | null>(null)
  const mut = useMutation({
    mutationFn: () => axios.post('/api/public/pnb/emprunter', { exemplaire_id: exemplaireId },
      { headers: { Authorization: `Bearer ${token}` } }).then(r => r.data),
    onSuccess: d => { setLien({ lien: d.lien, date_fin: d.date_fin }); qc.invalidateQueries({ queryKey: ['public-notice'] }) },
    onError: (e: any) => notifier(e?.response?.data?.detail ?? 'Emprunt impossible pour le moment.', 'erreur'),
  })
  if (!token) {
    return <Link to="/mon-compte/connexion" className="text-sm text-primary underline">Connectez-vous pour emprunter</Link>
  }
  if (lien) {
    return (
      <div className="text-right">
        <a href={lien.lien} target="_blank" rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-medium bg-green-700 text-white hover:bg-green-800">
          <Download size={13} aria-hidden="true" /> Télécharger le livre
        </a>
        <p className="text-xs text-gray-600 mt-1">Prêt jusqu'au {new Date(lien.date_fin.replace(' ', 'T')).toLocaleDateString('fr-FR')}, à retrouver dans votre compte.</p>
      </div>
    )
  }
  return (
    <button type="button" onClick={() => mut.mutate()} disabled={!disponible || mut.isPending}
      className={clsx('flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-medium',
        disponible ? 'bg-blue-700 text-white hover:bg-blue-800' : 'bg-gray-200 text-gray-700 cursor-not-allowed')}>
      {mut.isPending ? <RefreshCw size={13} className="animate-spin" aria-hidden="true" /> : <Download size={13} aria-hidden="true" />}
      {disponible ? 'Emprunter' : 'Toutes les licences sont en prêt'}
    </button>
  )
}

// ── Demande de prêt entre bibliothèques (PEB) ───────────────────────────────

function DemandePebButton({ noticeId, token }: { noticeId: number; token: string | null }) {
  const [actif, setActif] = useState(false)
  const [done, setDone] = useState(false)

  useEffect(() => {
    axios.get('/api/public/params').then(r => setActif(r.data?.peb_portail_actif === '1')).catch(() => {})
  }, [])

  const mut = useMutation({
    mutationFn: () => axios.post('/api/peb/portail/demande',
      { notice_id: noticeId },
      { headers: { Authorization: `Bearer ${token}` } }
    ),
    onSuccess: () => setDone(true),
  })

  if (!actif) return null
  if (done) {
    return <p className="text-sm text-green-700 font-medium flex items-center gap-2"><Check size={14} /> Demande de PEB transmise : suivez-la dans votre compte.</p>
  }
  if (!token) {
    return (
      <p className="text-sm text-gray-600">
        <Link to="/mon-compte/login" className="text-primary font-medium hover:underline">Connectez-vous</Link>{' '}
        pour demander ce document en prêt entre bibliothèques.
      </p>
    )
  }
  return (
    <div>
      <button
        onClick={() => mut.mutate()}
        disabled={mut.isPending}
        className="flex items-center gap-2 px-4 py-2 bg-white border border-primary/40 text-primary rounded-xl text-sm font-medium hover:bg-primary/5 disabled:opacity-40">
        {mut.isPending ? <RefreshCw size={13} className="animate-spin" /> : <Archive size={13} />}
        Demander en prêt entre bibliothèques
      </button>
      <p className="text-xs text-gray-400 mt-1.5">Pour un document indisponible localement : la bibliothèque le sollicitera auprès d'un établissement partenaire.</p>
      {mut.isError && (
        <p className="text-xs text-red-600 mt-1.5">{(mut.error as any)?.response?.data?.detail ?? 'Erreur.'}</p>
      )}
    </div>
  )
}

// ── Ajouter à une liste ─────────────────────────────────────────────────────

interface ListeInfo { id: number; nom: string; nb_items: number }

function AjouterAUneListe({ noticeId, token }: { noticeId: number; token: string }) {
  const [open, setOpen] = useState(false)
  const [listes, setListes] = useState<ListeInfo[]>([])
  const [loading, setLoading] = useState(false)
  const [newName, setNewName] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [])

  const fetchListes = async () => {
    setLoading(true)
    try {
      const r = await axios.get('/api/public/listes', { headers: { Authorization: `Bearer ${token}` } })
      setListes(r.data)
    } catch {}
    setLoading(false)
  }

  const handleOpen = () => {
    setOpen(o => !o)
    if (!open) { fetchListes(); setMsg(null) }
  }

  const addToList = async (listeId: number) => {
    try {
      await axios.post(`/api/public/listes/${listeId}/items`, { notice_id: noticeId }, { headers: { Authorization: `Bearer ${token}` } })
      setMsg('Ajouté !')
      setTimeout(() => setOpen(false), 800)
    } catch (err: any) {
      setMsg(err.response?.data?.detail ?? 'Erreur')
    }
  }

  const createAndAdd = async () => {
    if (!newName.trim()) return
    try {
      const r = await axios.post('/api/public/listes', { nom: newName.trim() }, { headers: { Authorization: `Bearer ${token}` } })
      await addToList(r.data.id)
      setNewName('')
    } catch (err: any) {
      setMsg(err.response?.data?.detail ?? 'Erreur')
    }
  }

  return (
    <div className="relative" ref={ref}>
      <button onClick={handleOpen}
        className="flex items-center gap-2 px-4 py-2 border border-primary/30 text-primary rounded-xl text-sm font-medium hover:bg-primary/5 transition-colors">
        <List size={13} /> Ajouter à une liste
      </button>
      {open && (
        <div className="absolute top-full left-0 mt-2 bg-white border border-gray-200 rounded-xl shadow-lg z-50 w-64 py-2">
          {loading ? (
            <p className="text-xs text-gray-400 px-4 py-2">Chargement...</p>
          ) : (
            <>
              {listes.map(l => (
                <button key={l.id} onClick={() => addToList(l.id)}
                  className="w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 flex items-center justify-between">
                  <span className="truncate">{l.nom}</span>
                  <span className="text-xs text-gray-400">{l.nb_items}</span>
                </button>
              ))}
              <div className="border-t border-gray-100 mt-1 pt-1 px-3 pb-1">
                <div className="flex items-center gap-1.5">
                  <input type="text" value={newName} onChange={e => setNewName(e.target.value)}
                    placeholder="Nouvelle liste..."
                    className="flex-1 text-sm border border-gray-200 rounded-lg px-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-primary/30"
                    onKeyDown={e => { if (e.key === 'Enter') createAndAdd() }} />
                  <button onClick={createAndAdd} disabled={!newName.trim()}
                    className="p-1.5 rounded-lg bg-primary text-white hover:bg-primary/90 disabled:opacity-30">
                    <Plus size={14} />
                  </button>
                </div>
              </div>
              {msg && <p className="text-xs text-center px-4 py-1.5 text-green-700">{msg}</p>}
            </>
          )}
        </div>
      )}
    </div>
  )
}

// ── Avis et commentaires ────────────────────────────────────────────────────

interface Avis { id: number; note: number; commentaire: string | null; created_at: string; prenom: string }

function StarRating({ value, onChange, readonly = false }: { value: number; onChange?: (v: number) => void; readonly?: boolean }) {
  const [hover, setHover] = useState(0)
  return (
    <div className="flex items-center gap-0.5">
      {[1, 2, 3, 4, 5].map(i => (
        <button key={i} type="button" disabled={readonly}
          onClick={() => onChange?.(i)}
          onMouseEnter={() => !readonly && setHover(i)}
          onMouseLeave={() => setHover(0)}
          className={clsx('transition-colors', readonly ? 'cursor-default' : 'cursor-pointer')}
          aria-label={`${i} étoile${i > 1 ? 's' : ''}`}>
          <Star size={readonly ? 14 : 20}
            className={clsx(
              (hover || value) >= i ? 'text-yellow-400 fill-yellow-400' : 'text-gray-300'
            )} />
        </button>
      ))}
    </div>
  )
}

function AvisSection({ noticeId, token, patron }: { noticeId: number; token: string | null; patron: any }) {
  const { data, refetch } = useQuery<{ avis: Avis[]; moyenne: number | null; total: number }>({
    queryKey: ['avis', noticeId],
    queryFn: () => axios.get(`/api/public/notices/${noticeId}/avis`).then(r => r.data),
  })
  const [note, setNote] = useState(0)
  const [commentaire, setCommentaire] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [submitMsg, setSubmitMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (note < 1) return
    setSubmitting(true)
    try {
      await axios.post(`/api/public/notices/${noticeId}/avis`,
        { note, commentaire: commentaire.trim() || null },
        { headers: { Authorization: `Bearer ${token}` } }
      )
      setSubmitMsg({ type: 'ok', text: 'Merci pour votre avis ! Il sera visible après modération.' })
      setNote(0); setCommentaire('')
      refetch()
    } catch (err: any) {
      setSubmitMsg({ type: 'err', text: err.response?.data?.detail ?? 'Erreur' })
    }
    setSubmitting(false)
  }

  if (!data) return null

  return (
    <section className="mb-6">
      <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
        <Star size={14} className="text-primary" /> Avis des lecteurs
        {data.total > 0 && data.moyenne && (
          <span className="text-xs bg-yellow-50 text-yellow-700 px-2 py-0.5 rounded-full font-medium flex items-center gap-1">
            <Star size={10} className="fill-yellow-400 text-yellow-400" /> {data.moyenne}/5
            <span className="text-gray-400 ml-1">({data.total} avis)</span>
          </span>
        )}
      </h2>

      {/* Existing reviews */}
      {data.avis.length > 0 && (
        <div className="space-y-3 mb-4">
          {data.avis.map(a => (
            <div key={a.id} className="bg-white rounded-xl border border-gray-100 p-4">
              <div className="flex items-center gap-2 mb-1">
                <User size={12} className="text-gray-400" />
                <span className="text-sm font-medium text-gray-700">{a.prenom}</span>
                <StarRating value={a.note} readonly />
                <span className="text-xs text-gray-400 ml-auto">
                  {new Date(a.created_at).toLocaleDateString('fr-FR')}
                </span>
              </div>
              {a.commentaire && <p className="text-sm text-gray-600 mt-1">{a.commentaire}</p>}
            </div>
          ))}
        </div>
      )}

      {data.avis.length === 0 && !patron && (
        <p className="text-sm text-gray-400 text-center py-3">Aucun avis pour ce document.</p>
      )}

      {/* Form for logged-in patrons */}
      {patron && (
        <form onSubmit={submit} className="bg-gray-50 rounded-xl border border-gray-100 p-4">
          <p className="text-sm font-medium text-gray-700 mb-2">Votre avis</p>
          <div className="flex items-center gap-3 mb-3">
            <StarRating value={note} onChange={setNote} />
            {note > 0 && <span className="text-xs text-gray-400">{note}/5</span>}
          </div>
          <textarea value={commentaire} onChange={e => setCommentaire(e.target.value)}
            placeholder="Votre commentaire (facultatif)..."
            className="w-full border border-gray-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 resize-none"
            rows={3} maxLength={2000} />
          {submitMsg && (
            <p className={clsx('text-xs mt-2 px-3 py-1.5 rounded-lg border',
              submitMsg.type === 'ok' ? 'text-green-700 bg-green-50 border-green-200' : 'text-red-600 bg-red-50 border-red-200')}>
              {submitMsg.text}
            </p>
          )}
          <button type="submit" disabled={note < 1 || submitting}
            className="mt-2 flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
            {submitting ? <RefreshCw size={13} className="animate-spin" /> : <Star size={13} />}
            Publier mon avis
          </button>
        </form>
      )}
      {!patron && (
        <p className="text-sm text-gray-500 mt-2">
          <Link to="/mon-compte/login" className="text-primary font-medium hover:underline">Connectez-vous</Link> pour laisser un avis.
        </p>
      )}
    </section>
  )
}

// ── Alerte contextuelle ─────────────────────────────────────────────────────

function AlerteContextuelle({ zones, token }: { zones: any[]; token: string }) {
  const [msg, setMsg] = useState<string | null>(null)

  // Extract sujet (606$a) and auteur (200$f)
  const sujets: string[] = zones
    ?.filter((z: any) => z.code === '606')
    .flatMap((z: any) => z.sous_zones?.filter((s: any) => s.code === 'a').map((s: any) => s.valeur) ?? []) ?? []
  const auteur = zones?.find((z: any) => z.code === '200')?.sous_zones?.find((s: any) => s.code === 'f')?.valeur

  const createAlerte = async (type: string, valeur: string) => {
    try {
      await axios.post('/api/public/alertes', { type, valeur }, { headers: { Authorization: `Bearer ${token}` } })
      setMsg(`Alerte "${valeur}" créée !`)
      setTimeout(() => setMsg(null), 3000)
    } catch (err: any) {
      setMsg(err.response?.data?.detail ?? 'Erreur')
    }
  }

  if (!sujets.length && !auteur) return null

  return (
    <div className="flex flex-wrap items-center gap-2 mt-3">
      <Bell size={12} className="text-gray-400" />
      <span className="text-xs text-gray-400">Créer une alerte :</span>
      {auteur && (
        <button onClick={() => createAlerte('auteur', auteur)}
          className="text-xs text-primary hover:underline">
          {auteur}
        </button>
      )}
      {sujets.slice(0, 3).map(s => (
        <button key={s} onClick={() => createAlerte('sujet', s)}
          className="text-xs text-primary hover:underline">
          {s}
        </button>
      ))}
      {msg && <span className="text-xs text-green-700">{msg}</span>}
    </div>
  )
}

// ── Enrichissement externe (Wikipédia / Google Books / oEmbed) ───────────────
interface EnrichMedia { provider: string; embed_url: string; titre: string | null; vignette: string | null; source: string }
interface EnrichData {
  actif: boolean
  bio: { extrait: string; url: string | null; vignette: string | null; source: string } | null
  resume: { texte: string; source: string } | null
  media: EnrichMedia[]
}

function Enrichissement({ noticeId, showResume }: { noticeId: number; showResume: boolean }) {
  const { data } = useQuery<EnrichData>({
    queryKey: ['enrichissement', noticeId],
    queryFn: () => axios.get(`/api/public/notices/${noticeId}/enrichissement`).then(r => r.data),
    staleTime: 60 * 60 * 1000,
  })
  const [bioOuvert, setBioOuvert] = useState(false)
  if (!data || !data.actif) return null
  const { bio, resume, media } = data
  const showRes = resume && showResume
  if (!bio && !showRes && (!media || media.length === 0)) return null
  return (
    <>
      {media && media.map((m, i) => (
        <section key={i} className="mb-6">
          <h2 className="text-sm font-semibold text-gray-700 mb-2">
            Bande-annonce{m.titre ? ` : ${m.titre}` : ''}
          </h2>
          <div className="relative w-full rounded-lg overflow-hidden bg-black" style={{ aspectRatio: '16 / 9' }}>
            <iframe
              src={m.embed_url}
              title={m.titre || 'Bande-annonce'}
              className="absolute inset-0 w-full h-full"
              loading="lazy"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
              allowFullScreen
            />
          </div>
          <p className="text-xs text-gray-400 mt-1">Source : {m.provider}</p>
        </section>
      ))}

      {showRes && (
        <section className="mb-6">
          <h2 className="text-sm font-semibold text-gray-700 mb-2">Quatrième de couverture</h2>
          <p className="text-sm text-gray-600 leading-relaxed">{resume!.texte}</p>
          <p className="text-xs text-gray-400 mt-1">Source : {resume!.source}</p>
        </section>
      )}

      {bio && (
        <section className="mb-6">
          <h2 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
            <User size={14} className="text-primary" /> Biographie de l'auteur
          </h2>
          <div className="flex gap-3">
            {bio.vignette && (
              <img src={bio.vignette} alt="" className="w-16 h-16 rounded-lg object-cover shrink-0" loading="lazy" />
            )}
            <div className="min-w-0">
              <p className={clsx('text-sm text-gray-600 leading-relaxed', !bioOuvert && 'line-clamp-4')}>
                {bio.extrait}
              </p>
              <div className="mt-1 flex items-center gap-3">
                {bio.extrait.length > 280 && (
                  <button onClick={() => setBioOuvert(o => !o)} className="text-xs text-primary hover:underline">
                    {bioOuvert ? 'Réduire' : 'Lire la suite'}
                  </button>
                )}
                {bio.url && (
                  <a href={bio.url} target="_blank" rel="noopener noreferrer" className="text-xs text-gray-400 hover:text-primary">
                    Source : {bio.source}
                  </a>
                )}
              </div>
            </div>
          </div>
        </section>
      )}
    </>
  )
}

function NoticePublicTools({ noticeId, titre, zones, params }: { noticeId: number; titre: string; zones: any[]; params: Record<string, string> }) {
  const [showMail, setShowMail] = useState(false)
  const [showMarc, setShowMarc] = useState(false)
  const [email, setEmail] = useState('')
  const [state, setState] = useState<'idle' | 'sending' | 'ok' | 'err'>('idle')
  const [erreur, setErreur] = useState('')

  const envoiActif = params['catalogue_public_envoi_mail'] !== '0'
  const marcActif = params['catalogue_public_vue_unimarc'] !== '0'

  const envoyer = () => {
    setState('sending'); setErreur('')
    axios.post(`/api/public/catalogue/${noticeId}/envoyer-mail`, { email: email.trim() })
      .then(() => setState('ok'))
      .catch(e => { setState('err'); setErreur(e?.response?.data?.detail || "Envoi impossible pour le moment.") })
  }

  // Le partage reste offert même si l'envoi par courriel et la vue UNIMARC sont
  // désactivés : il ne dépend d'aucun de ces deux réglages.
  return (
    <div className="mt-8 border-t border-gray-100 pt-5">
      <div className="flex flex-wrap gap-3">
        {envoiActif && (
          <button onClick={() => { setShowMail(s => !s); setState('idle') }}
            className="inline-flex items-center gap-1.5 text-sm text-gray-600 hover:text-primary">
            <Mail size={15} /> Envoyer par courriel
          </button>
        )}
        {marcActif && (
          <button onClick={() => setShowMarc(s => !s)}
            className="inline-flex items-center gap-1.5 text-sm text-gray-600 hover:text-primary">
            <Code size={15} /> {showMarc ? 'Masquer' : 'Voir'} la notice UNIMARC
          </button>
        )}
      </div>

      {envoiActif && showMail && (
        <div className="mt-3 max-w-md bg-gray-50 border border-gray-200 rounded-xl p-4">
          {state === 'ok' ? (
            <p className="text-sm text-green-700">Notice envoyée à {email}.</p>
          ) : (
            <div className="space-y-2">
              <input type="email" value={email} onChange={e => setEmail(e.target.value)}
                placeholder="Adresse de courriel"
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
              {state === 'err' && <p className="text-xs text-red-600">{erreur}</p>}
              <button onClick={envoyer} disabled={state === 'sending' || !email.trim()}
                className="px-4 py-2 bg-primary text-white text-sm rounded-lg disabled:opacity-50">
                {state === 'sending' ? 'Envoi…' : 'Envoyer'}
              </button>
            </div>
          )}
        </div>
      )}

      {marcActif && showMarc && (
        <div className="mt-3 bg-gray-900 text-gray-100 rounded-xl p-4 overflow-x-auto">
          <table className="text-xs font-mono w-full">
            <tbody>
              {zones.map((z: any) => (
                <tr key={z.id} className="align-top">
                  <td className="pr-3 text-amber-300 whitespace-nowrap">{z.code}</td>
                  <td className="pr-3 text-gray-500 whitespace-nowrap">{(z.ind1 || ' ')}{(z.ind2 || ' ')}</td>
                  <td className="text-gray-100">
                    {(z.sous_zones ?? []).map((s: any) => (
                      <span key={s.id}>
                        <span className="text-sky-300">${s.code}</span> {s.valeur}{' '}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <PartageNotice noticeId={noticeId} titre={titre} params={params} />
    </div>
  )
}

function AutresEditions({ workKey, currentId }: { workKey: string; currentId: number }) {
  const { data } = useQuery<{ editions: any[] }>({
    queryKey: ['oeuvre-editions', workKey],
    queryFn: () => axios.get(`/api/public/catalogue/oeuvre/${workKey}`).then(r => r.data),
    enabled: !!workKey,
  })
  const autres = (data?.editions ?? []).filter((e: any) => e.id !== currentId)
  if (autres.length === 0) return null
  return (
    <section className="mt-6 bg-white rounded-2xl border border-gray-100 p-5">
      <h2 className="flex items-center gap-2 font-semibold text-gray-900 mb-3">
        <BookOpen size={16} className="text-primary" /> Autres éditions de cette œuvre ({autres.length})
      </h2>
      <ul className="divide-y divide-gray-50">
        {autres.map((e: any) => {
          const t = Array.isArray(e.titre) ? e.titre[0] : e.titre
          return (
            <li key={e.id}>
              <Link to={`/catalogue/${e.id}`} className="flex items-center gap-3 py-2 group">
                <BookCover isbn={e.isbn} noticeId={e.id} size="S" className="w-8 h-11 shrink-0" />
                <span className="flex-1 min-w-0">
                  <span className="block text-sm font-medium text-gray-900 truncate group-hover:text-primary">{t ?? 'Sans titre'}</span>
                  <span className="block text-xs text-gray-400 truncate">
                    {[e.annee, e.editeur, TYPE_LABELS[e.type_doc] ?? e.type_doc].filter(Boolean).join(' · ')}
                  </span>
                </span>
                {(e.nb_disponibles ?? 0) > 0 && <Check size={14} className="text-green-600 shrink-0" />}
              </Link>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function AussiEmpruntes({ noticeId }: { noticeId: number }) {
  const { data } = useQuery<any[]>({
    queryKey: ['aussi-empruntes', noticeId],
    queryFn: () => axios.get(`/api/public/notices/${noticeId}/aussi-empruntes`, { params: { limit: 8 } }).then(r => r.data),
    enabled: !!noticeId,
  })
  const items = data ?? []
  if (items.length === 0) return null
  return (
    <section className="mt-6 bg-white rounded-2xl border border-gray-100 p-5">
      <h2 className="flex items-center gap-2 font-semibold text-gray-900 mb-3">
        <User size={16} className="text-primary" /> Les lecteurs ont aussi emprunté
      </h2>
      <ul className="divide-y divide-gray-50">
        {items.map((e: any) => (
          <li key={e.notice_id}>
            <Link to={`/catalogue/${e.notice_id}`} className="flex items-center gap-3 py-2 group">
              <BookCover noticeId={e.notice_id} size="S" className="w-8 h-11 shrink-0" />
              <span className="flex-1 min-w-0">
                <span className="block text-sm font-medium text-gray-900 truncate group-hover:text-primary">{e.titre}</span>
                {e.auteur && <span className="block text-xs text-gray-400 truncate">{e.auteur}</span>}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

interface AccesLigne {
  titre_id?: number; bouquet_id: number; bouquet: string; fournisseur?: string; titre: string
  url?: string; profondeur?: string; libre_acces: boolean
  annee_debut?: number; annee_fin?: number; embargo?: string
  mode_acces?: string; note_acces?: string
  acces_simultanes?: number | null; acces_simultanes_libelle?: string | null
}

/** Signalement d'un problème d'accès par le lecteur, en un clic.
 *
 *  Sans authentification : demander un compte pour signaler un lien mort revient
 *  à ne pas recevoir de signalement. C'est le lecteur qui bute sur l'erreur, il
 *  est le mieux placé pour la dire. */
function SignalerAcces({ titreId, libelle }: { titreId: number; libelle: string }) {
  const [etat, setEtat] = useState<'repos' | 'envoi' | 'fait'>('repos')
  const envoyer = async () => {
    setEtat('envoi')
    try {
      await axios.post('/api/public/re/signalements',
        { portee: 'titre', cible_id: titreId, motif: 'lien_mort' })
      setEtat('fait')
    } catch { setEtat('repos') }
  }
  if (etat === 'fait') return <span className="text-xs text-green-700">Signalé, merci.</span>
  return (
    <button onClick={envoyer} disabled={etat === 'envoi'}
      aria-label={`Signaler un problème d'accès pour ${libelle}`}
      className="text-xs text-gray-400 hover:text-amber-700 underline disabled:opacity-50">
      Signaler un problème d'accès
    </button>
  )
}

function AccesEnLigne({ noticeId }: { noticeId: number }) {
  // Le module « Ressources électroniques » peut être éteint : la route répond
  // alors 404 et la section disparaît, sans message d'erreur pour le lecteur.
  const { data } = useQuery<{ acces: AccesLigne[] }>({
    queryKey: ['public-acces-en-ligne', noticeId],
    queryFn: () => axios.get(`/api/public/re/acces/${noticeId}`).then(r => r.data),
    retry: false,
  })
  const acces = data?.acces ?? []
  if (acces.length === 0) return null

  const periode = (a: AccesLigne) => {
    if (!a.annee_debut && !a.annee_fin) return null
    if (a.annee_debut && a.annee_fin) return `${a.annee_debut} à ${a.annee_fin}`
    if (a.annee_debut) return `depuis ${a.annee_debut}`
    return `jusqu'à ${a.annee_fin}`
  }

  return (
    <section className="mb-6">
      <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
        <ExternalLink size={14} className="text-primary" /> Lire en ligne
      </h2>
      <ul className="space-y-2">
        {acces.map((a, i) => (
          <li key={`${a.bouquet_id}-${i}`}
            className="rounded-xl border border-gray-200 bg-white px-4 py-3">
            <div className="flex flex-wrap items-center gap-2">
              {a.url ? (
                <a href={a.url} target="_blank" rel="noreferrer"
                  className="text-sm font-medium text-primary hover:underline">
                  Accéder au texte intégral
                </a>
              ) : (
                <span className="text-sm font-medium text-gray-700">Accès disponible</span>
              )}
              {a.libre_acces && (
                <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-green-50 text-green-700">
                  libre accès
                </span>
              )}
              {a.profondeur && a.profondeur !== 'fulltext' && (
                <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-gray-100 text-gray-600">
                  références seulement
                </span>
              )}
            </div>
            <p className="text-xs text-gray-500 mt-1">
              {a.bouquet}
              {a.fournisseur && ` · ${a.fournisseur}`}
              {periode(a) && ` · ${periode(a)}`}
            </p>
            {a.embargo && <p className="text-xs text-amber-700 mt-0.5">{a.embargo}</p>}
            {/* Limite du contrat d'abonnement, comme le nombre de licences d'un
                livre numérique : elle explique un refus venu de la plateforme. */}
            {a.acces_simultanes_libelle && (
              <p className="text-xs text-gray-500 mt-0.5">{a.acces_simultanes_libelle}</p>
            )}
            {a.note_acces && <p className="text-xs text-gray-500 mt-0.5">{a.note_acces}</p>}
            {a.titre_id && (
              <div className="mt-1.5">
                <SignalerAcces titreId={a.titre_id} libelle={a.titre} />
              </div>
            )}
          </li>
        ))}
      </ul>
      <p className="text-xs text-gray-400 mt-2">
        L'accès depuis l'extérieur de l'établissement peut demander une authentification.
      </p>
    </section>
  )
}

export default function PublicNoticeFiche() {
  const { id } = useParams<{ id: string }>()
  const [searchParams] = useSearchParams()
  const searchTerm = searchParams.get('q') || undefined
  const [notice, setNotice] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [notFound, setNotFound] = useState(false)
  const { patron, token } = usePatronAuth()

  const { data: optionsReservation } = useQuery<{ sur_exemplaire: boolean; sur_disponible: boolean }>({
    queryKey: ['notice-retrait', id],
    queryFn: () => axios.get(`/api/public/notices/${id}/retrait`).then(r => r.data),
    enabled: !!id,
  })
  const { data: fields = [] } = useQuery<Field[]>({
    queryKey: ['opac-notice-fields'],
    queryFn: () => axios.get('/api/public/notice-fields').then(r => r.data),
    staleTime: 60 * 60 * 1000,
  })

  const { data: noticeImages = [] } = useQuery<NoticeImage[]>({
    queryKey: ['notice-images', id],
    queryFn: () => axios.get(`/api/public/notices/${id}/images`).then(r => r.data),
    enabled: !!id,
  })

  // Droits d'accès DAM effectifs (anonyme ou patron) : pilotent téléchargement / impression
  const { data: damDroits } = useQuery({
    queryKey: ['dam-droits', token],
    queryFn: () => axios.get('/api/public/dam/droits', { headers: token ? { Authorization: `Bearer ${token}` } : {} }).then(r => r.data),
  })

  // Paramètres publics (vue UNIMARC, envoi par courriel)
  const { data: pubParams } = useQuery<Record<string, string>>({
    queryKey: ['public-params'],
    queryFn: () => axios.get('/api/public/params').then(r => r.data),
    staleTime: 60 * 60 * 1000,
  })

  useEffect(() => {
    fetch(`/api/public/catalogue/${id}`)
      .then(r => { if (r.status === 404) { setNotFound(true); return null } return r.json() })
      .then(d => { if (d) setNotice(d) })
      .finally(() => setLoading(false))
  }, [id])

  // Titre de la page : celui du document, pour le lecteur d'écran et l'onglet du navigateur.
  useEffect(() => {
    if (!notice) return
    const titreDocument = sz(notice.zones ?? [], '200', 'a') ?? sz(notice.zones ?? [], '245', 'a')
    const nomPortail = pubParams?.nom_bibliotheque || pubParams?.site_titre || ''
    if (titreDocument) document.title = nomPortail ? `${titreDocument} — Catalogue — ${nomPortail}` : `${titreDocument} — Catalogue`
  }, [notice, pubParams])

  if (loading) return (
    <div className="max-w-3xl mx-auto px-4 py-12 text-center text-gray-400 text-sm" role="status">Chargement…</div>
  )

  if (notFound || !notice) return (
    <div className="max-w-3xl mx-auto px-4 py-12 text-center">
      <BookOpen size={40} className="mx-auto text-gray-200 mb-4" />
      <p className="text-gray-500">Notice introuvable</p>
      <Link to="/catalogue" className="mt-4 inline-block text-sm text-primary hover:underline">Retour au catalogue</Link>
    </div>
  )

  const zones = notice.zones ?? []
  const options = optionsReservation

  // Extraire les valeurs des champs configurés
  function getFieldValue(f: Field): string | null {
    const vals = allSz(zones, f.zone_code, f.sous_zone_code)
    return vals.length > 0 ? vals.join(', ') : null
  }

  const headerFields = fields.filter(f => f.section === 'header')
  const detailFields = fields.filter(f => f.section === 'detail')

  // Champs spéciaux pour l'en-tête (toujours nécessaires pour la structure)
  const titre = getFieldValue(headerFields.find(f => f.zone_code === '200' && f.sous_zone_code === 'a')!) ?? sz(zones, '200', 'a') ?? sz(zones, '245', 'a') ?? '[Sans titre]'
  const isbn = sz(zones, '010', 'a') ?? sz(zones, '020', 'a')
  const nbDispos = (notice.exemplaires as Exemplaire[])?.filter(e => e.statut === 'disponible' && e.pret_possible).length ?? 0
  const hasReservable = ((notice.exemplaires as Exemplaire[])?.some(e => e.reservable !== 0) ?? false) || !!notice.reservable_en_commande

  // Champs header à afficher (hors titre qui est toujours le h1)
  const headerExtras = headerFields
    .filter(f => !(f.zone_code === '200' && f.sous_zone_code === 'a')) // exclure le titre
    .map(f => ({ ...f, value: getFieldValue(f) }))
    .filter(e => e.value)

  // Résumé (champ long, affiché séparément)
  const resumeField = detailFields.find(f => f.zone_code === '330' || f.zone_code === '520')
  const resume = resumeField ? getFieldValue(resumeField) : null

  // Autres champs détail
  const detailExtras = detailFields
    .filter(f => f !== resumeField)
    .map(f => ({ ...f, value: getFieldValue(f) }))
    .filter(e => e.value)

  return (
    <div className="max-w-3xl mx-auto px-4 py-8">
      <Link to="/catalogue"
        className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-gray-600 bg-gray-100 hover:bg-gray-200 rounded-xl mb-6 transition-colors"
        aria-label="Retour au catalogue">
        <ArrowLeft size={16} /> Retour au catalogue
      </Link>

      {/* En-tête notice */}
      <div className="flex gap-5 mb-8">
        <div className="shrink-0">
          <BookCover isbn={isbn} noticeId={notice.id} titre={titre} size="L" className="w-24 h-32 rounded-lg shadow-sm" />
        </div>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl font-bold text-gray-900 leading-tight">{titre}</h1>
          {headerExtras.map(f => (
            <p key={f.id} className="text-sm text-gray-600 mt-1">
              <ValeurChamp champ={f} zones={zones} />
            </p>
          ))}
          <div className="flex flex-wrap gap-2 mt-3">
            {notice.type_doc && (
              <span className="inline-flex items-center gap-1 text-xs bg-primary/10 text-primary px-2.5 py-1 rounded-full font-medium">
                <PictoSupport type={notice.type_doc} /> {TYPE_LABELS[notice.type_doc] ?? notice.type_doc}
              </span>
            )}
            {notice.coups_de_coeur?.length > 0 && (
              <span className="inline-flex items-center gap-1 text-xs font-medium text-accent-fonce bg-accent-pale px-2.5 py-1 rounded-full">
                <Heart size={11} aria-hidden /> Coup de cœur
              </span>
            )}
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {nbDispos > 0 ? (
              <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-green-700 bg-green-50 px-3 py-1 rounded-full">
                <Check size={13} /> {nbDispos} exemplaire{nbDispos > 1 ? 's' : ''} disponible{nbDispos > 1 ? 's' : ''}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-orange-600 bg-orange-50 px-3 py-1 rounded-full">
                Tous les exemplaires sont empruntés
              </span>
            )}
            {notice.en_commande > 0 && (
              <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-blue-700 bg-blue-50 px-3 py-1 rounded-full" title="Document commandé, bientôt disponible">
                <Clock size={13} /> En commande{notice.en_commande > 1 ? ` (${notice.en_commande})` : ''}
              </span>
            )}
            {patron && token && <AjouterAUneListe noticeId={notice.id} token={token} />}
          </div>
          {patron && token && <AlerteContextuelle zones={zones} token={token} />}
        </div>
      </div>

      {notice.coups_de_coeur?.filter((c: any) => c.texte).map((c: any, i: number) => (
        <blockquote key={i} className="mb-6 border-l-4 border-accent pl-4 text-sm text-gray-700">
          {c.texte}
          {c.auteur && <footer className="text-xs text-gray-500 mt-1">{c.auteur}</footer>}
        </blockquote>
      ))}

      {/* Résumé */}
      {resume && (
        <section className="mb-6">
          <h2 className="text-sm font-semibold text-gray-700 mb-2">{resumeField!.libelle}</h2>
          <p className="text-sm text-gray-600 leading-relaxed">{resume}</p>
        </section>
      )}

      {/* Accès en ligne, module « Ressources électroniques ». La section ne
          s'affiche que si un bouquet actif couvre cette notice ; module éteint,
          la requête répond 404 et rien n'apparaît. */}
      <AccesEnLigne noticeId={notice.id} />

      {/* Enrichissement externe (bande-annonce, quatrième de couverture, bio auteur) */}
      <Enrichissement noticeId={notice.id} showResume={!resume} />
      <MediasNotice noticeId={notice.id} />
      <LiensExternes noticeId={notice.id} zones={zones} />

      {/* Images patrimoine */}
      {/* Médias rattachés : images, A/V, PDF */}
      {(() => {
        const isAV = (m?: string) => !!m && (m.startsWith('audio/') || m.startsWith('video/'))
        const avMedias = noticeImages.filter(n => isAV(n.mime_type))
        const otherMedias = noticeImages.filter(n => !isAV(n.mime_type))
        return (
          <>
            {avMedias.map(m => (
              <AVPlayer
                key={m.id}
                url={m.url}
                mimeType={m.mime_type ?? ''}
                legende={m.legende}
                durationSeconds={m.media_duration_seconds}
                videoCodec={m.media_video_codec}
                audioCodec={m.media_audio_codec}
                bitrate={m.media_bitrate}
                width={m.width}
                height={m.height}
              />
            ))}
            {otherMedias.length > 0 && <ImageViewer images={otherMedias} searchTerm={searchTerm} noticeId={Number(id)} droits={damDroits} token={token} />}
            {(() => {
              const geo = noticeImages.find(n => n.geo_lat != null && n.geo_lon != null)
              if (!geo) return null
              return (
                <div className="mt-4">
                  <h3 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2"><MapPin size={14} className="text-primary" /> Localisation du document</h3>
                  <LeafletMap sites={[{ latitude: geo.geo_lat, longitude: geo.geo_lon, nom: 'Lieu de prise de vue' }]} height={220} />
                </div>
              )
            })()}
          </>
        )
      })()}

      {/* Contributions participatives (transcription, OCR, identification, témoignage) */}
      {id && <Contributions noticeId={Number(id)} />}

      {/* Informations configurées */}
      {detailExtras.length > 0 && (
        <section className="mb-6">
          <h2 className="text-sm font-semibold text-gray-700 mb-2">Informations</h2>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
            {detailExtras.map(f => (
              <div key={f.id} className="contents">
                <dt className="text-gray-400">{f.libelle}</dt>
                <dd className="text-gray-700"><ValeurChamp champ={f} zones={zones} /></dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      {/* État de collection (périodiques) */}
      {notice.etat_collection?.length > 0 && (
        <section className="mb-6">
          <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
            <Archive size={14} className="text-amber-600" /> État de collection
          </h2>
          <div className="space-y-2">
            {notice.etat_collection.map((ec: any) => (
              <div key={ec.id} className="rounded-xl border border-amber-100 bg-amber-50/40 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    {ec.site_nom && <p className="text-xs text-amber-600/70 mb-1 flex items-center gap-1"><MapPin size={10}/> {ec.site_nom}</p>}
                    <p className="text-sm font-medium text-amber-900">{ec.resume || 'Collection en cours de constitution'}</p>
                  </div>
                  <span className={clsx('text-xs px-2 py-0.5 rounded-full font-medium shrink-0', {
                    'bg-green-100 text-green-700': ec.completude === 'complete',
                    'bg-orange-100 text-orange-700': ec.completude === 'lacunaire',
                    'bg-blue-100 text-blue-700': ec.completude === 'en_cours',
                  })}>
                    {ec.completude === 'complete' ? 'Complet' : ec.completude === 'lacunaire' ? 'Lacunaire' : 'En cours'}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-xs text-amber-700/70">
                  <span>{ec.nb_recus} numéro{ec.nb_recus > 1 ? 's' : ''} reçu{ec.nb_recus > 1 ? 's' : ''}</span>
                  {ec.nb_lacunes > 0 && <span>{ec.nb_lacunes} lacune{ec.nb_lacunes > 1 ? 's' : ''}</span>}
                  {ec.support && ec.support !== 'papier' && <span className="capitalize">{ec.support}</span>}
                </div>
                {ec.note_publique && (
                  <p className="mt-2 text-xs text-amber-800/80 italic">{ec.note_publique}</p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Exemplaires */}
      {(() => {
        const allEx = (notice.exemplaires ?? []) as Exemplaire[]
        const physiques = allEx.filter(e => !e.format_exemplaire || e.format_exemplaire === 'physique')
        const numeriques = allEx.filter(e => e.format_exemplaire === 'numerique' || e.format_exemplaire === 'audio')

        return (
          <>
            {/* Exemplaires physiques */}
            {physiques.length > 0 && (
              <section className="mb-6">
                <h2 className="text-sm font-semibold text-gray-700 mb-3">
                  Exemplaires ({physiques.length})
                </h2>
                <div className="rounded-xl border border-gray-100 overflow-hidden">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="bg-gray-50 text-left">
                        <th scope="col" className="px-4 py-2.5 text-xs font-semibold text-gray-600">Bibliothèque</th>
                        <th scope="col" className="px-4 py-2.5 text-xs font-semibold text-gray-600">Cote</th>
                        <th scope="col" className="px-4 py-2.5 text-xs font-semibold text-gray-600 hidden sm:table-cell">Localisation</th>
                        <th scope="col" className="px-4 py-2.5 text-xs font-semibold text-gray-600 hidden md:table-cell">N° d'exemplaire</th>
                        <th scope="col" className="px-4 py-2.5 text-xs font-semibold text-gray-600">Disponibilité</th>
                        {patron && options?.sur_exemplaire && <th scope="col" className="px-4 py-2.5 text-xs font-semibold text-gray-600">Réserver</th>}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-50">
                      {physiques.map(ex => (
                        <tr key={ex.id} className="bg-white">
                          <td className="px-4 py-2.5">
                            <span className="flex items-center gap-1.5 text-gray-700">
                              <MapPin size={12} className="text-gray-400 shrink-0" />
                              {ex.site_nom ?? ''}
                            </span>
                            {ex.site_present_nom && <span className="block text-xs text-gray-500 ml-[18px]">Actuellement à {ex.site_present_nom}</span>}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-xs text-gray-600">{ex.cote ?? ''}</td>
                          <td className="px-4 py-2.5 text-gray-600 text-xs hidden sm:table-cell">
                            {[ex.localisation, ex.section].filter(Boolean).join(' · ')}
                            {ex.note_publique && <span className="block text-gray-500 italic">{ex.note_publique}</span>}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-xs text-gray-600 hidden md:table-cell">{ex.code_barres ?? ''}</td>
                          <td className="px-4 py-2.5">
                            {ex.statut === 'disponible' && ex.pret_possible ? (
                              <span className="inline-flex items-center gap-1 text-xs font-medium text-green-700 bg-green-50 px-2 py-0.5 rounded-full">
                                <Check size={10} /> Disponible
                              </span>
                            ) : ex.statut === 'pretee' ? (
                              <span className="inline-flex items-center gap-1 text-xs font-medium text-orange-600 bg-orange-50 px-2 py-0.5 rounded-full">
                                <Clock size={10} />
                                {ex.date_retour_prevue
                                  ? `Retour prévu ${new Date(ex.date_retour_prevue).toLocaleDateString('fr-FR')}`
                                  : 'Emprunté'}
                              </span>
                            ) : (
                              <span className={clsx(
                                'inline-flex text-xs font-medium px-2 py-0.5 rounded-full',
                                ex.statut === 'en_traitement' ? 'bg-blue-50 text-blue-700' : 'bg-gray-100 text-gray-500'
                              )}>
                                {ex.statut === 'en_transit' && ex.transit_vers ? `En cours de transfert vers ${ex.transit_vers}` : (ex.statut_libelle ?? ex.statut)}
                              </span>
                            )}
                          </td>
                          {patron && options?.sur_exemplaire && (
                            <td className="px-4 py-2.5">
                              {ex.reservable !== 0 && !['perdue', 'desherbee'].includes(ex.statut) && (options.sur_disponible || ex.statut !== 'disponible') && (
                                <ReserverButton noticeId={notice.id} token={token} exemplaireId={ex.id} libelle="Cet exemplaire" />
                              )}
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {(nbDispos === 0 || options?.sur_disponible) && hasReservable && (
                  <div className="mt-4 p-4 bg-primary/5 rounded-xl border border-primary/10">
                    {patron ? (
                      <ReserverButton noticeId={notice.id} token={token} />
                    ) : (
                      <p className="text-sm text-gray-600">
                        <Link to="/mon-compte/login" className="text-primary font-medium hover:underline">Connectez-vous</Link>{' '}
                        pour réserver ce document.
                      </p>
                    )}
                  </div>
                )}
                {!hasReservable && (
                  <div className="mt-4 p-3 bg-gray-50 rounded-xl border border-gray-200 text-sm text-gray-500">
                    Ce document n'est pas réservable.
                  </div>
                )}
                {nbDispos === 0 && (
                  <div className="mt-3">
                    <DemandePebButton noticeId={notice.id} token={token} />
                  </div>
                )}
              </section>
            )}

            {/* Exemplaires numériques (PNB) */}
            {numeriques.length > 0 && (
              <section className="mb-6">
                <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
                  <Smartphone size={14} className="text-primary" /> Version numérique
                </h2>
                <div className="space-y-2">
                  {numeriques.map(ex => {
                    const Icon = ex.format_exemplaire === 'audio' ? Headphones : Smartphone
                    const formatLabel = ex.format_exemplaire === 'audio' ? 'Livre audio' : 'Livre numérique'
                    const licenseDispo = ex.nb_licences ? ex.nb_licences - (ex.licences_utilisees ?? 0) : null
                    const disponible = licenseDispo === null || licenseDispo > 0

                    return (
                      <div key={ex.id} className="flex items-center justify-between p-4 bg-blue-50/50 border border-blue-100 rounded-xl">
                        <div className="flex items-center gap-3">
                          <Icon size={20} className="text-blue-600 shrink-0" />
                          <div>
                            <p className="text-sm font-medium text-gray-900">{formatLabel}</p>
                            {ex.drm_type && <p className="text-xs text-gray-400">DRM : {ex.drm_type}</p>}
                            {licenseDispo !== null && (
                              <p className="text-xs text-gray-400">
                                {licenseDispo} licence{licenseDispo > 1 ? 's' : ''} disponible{licenseDispo > 1 ? 's' : ''} sur {ex.nb_licences}
                              </p>
                            )}
                          </div>
                        </div>
                        {ex.pret_numerique ? (
                          <EmprunterNumerique exemplaireId={ex.id} token={token} disponible={disponible} />
                        ) : ex.url_acces ? (
                          <a href={ex.url_acces} target="_blank" rel="noopener noreferrer"
                            className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-medium bg-blue-700 text-white hover:bg-blue-800">
                            <Download size={13} aria-hidden="true" /> Consulter
                          </a>
                        ) : (
                          <span className="text-xs text-gray-600 bg-gray-100 px-3 py-1.5 rounded-full">
                            Consultation sur place
                          </span>
                        )}
                      </div>
                    )
                  })}
                </div>
              </section>
            )}
          </>
        )
      })()}

      {/* Autres éditions de la même œuvre (regroupement par œuvre) */}
      {notice.work_key && <AutresEditions workKey={notice.work_key} currentId={notice.id} />}
      <AussiEmpruntes noticeId={notice.id} />

      {/* Outils : envoi par courriel, vue UNIMARC et partage (code QR + réseaux sociaux) */}
      <NoticePublicTools noticeId={notice.id} titre={titre} zones={zones} params={pubParams ?? {}} />

      {/* Avis des lecteurs */}
      <AvisSection noticeId={notice.id} token={token} patron={patron} />
    </div>
  )
}
