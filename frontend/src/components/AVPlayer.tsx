/**
 * Lecteur audio / vidéo natif HTML5 pour les documents numérisés du fonds.
 *
 * Pas de dépendance JS externe : on s'appuie sur les balises <video> et
 * <audio> du navigateur, qui supportent nativement seek, fullscreen,
 * vitesse, sous-titres, contrôles clavier, et qui sont accessibles
 * (lecteurs d'écran, RGAA).
 *
 * Le streaming utilise les requêtes Range HTTP côté serveur (FastAPI
 * FileResponse les supporte nativement → seek instantané).
 */
import { Headphones, Video, Clock } from 'lucide-react'
import { nombreFr } from '../lib/format'

interface AVPlayerProps {
  url: string
  mimeType: string
  legende?: string | null
  durationSeconds?: number | null
  videoCodec?: string | null
  audioCodec?: string | null
  bitrate?: number | null
  width?: number | null
  height?: number | null
}

function fmtDuration(s: number | null | undefined): string | null {
  if (!s || s <= 0) return null
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  if (h) return `${h}h ${String(m).padStart(2, '0')}min ${String(sec).padStart(2, '0')}s`
  if (m) return `${m}min ${String(sec).padStart(2, '0')}s`
  return `${sec}s`
}

function fmtBitrate(b: number | null | undefined): string | null {
  if (!b || b <= 0) return null
  if (b >= 1_000_000) return `${nombreFr(b / 1_000_000, 1)} Mbit/s`
  if (b >= 1_000) return `${(b / 1_000).toFixed(0)} kbit/s`
  return `${b} bit/s`
}

export default function AVPlayer({
  url, mimeType, legende, durationSeconds, videoCodec, audioCodec, bitrate, width, height,
}: AVPlayerProps) {
  const isVideo = mimeType.startsWith('video/')
  const isAudio = mimeType.startsWith('audio/')
  if (!isVideo && !isAudio) return null

  const Icon = isVideo ? Video : Headphones
  const duration = fmtDuration(durationSeconds)
  const bitrateLabel = fmtBitrate(bitrate)

  return (
    <section className="mb-6">
      <h2 className="text-sm font-semibold text-gray-700 mb-3 flex items-center gap-2">
        <Icon size={14} className="text-primary" />
        {isVideo ? 'Vidéo' : 'Audio'}
      </h2>

      <div className="rounded-xl border border-gray-200 overflow-hidden bg-gray-900">
        {isVideo ? (
          <video
            src={url}
            controls
            preload="metadata"
            className="w-full max-h-[60vh] bg-black"
            playsInline
            controlsList="nodownload"
          >
            Votre navigateur ne supporte pas la lecture vidéo.
          </video>
        ) : (
          <div className="p-6 bg-gradient-to-br from-gray-800 to-gray-900">
            <audio src={url} controls preload="metadata" className="w-full">
              Votre navigateur ne supporte pas la lecture audio.
            </audio>
          </div>
        )}
      </div>

      {/* Métadonnées techniques (extraites automatiquement via pymediainfo) */}
      {(duration || videoCodec || audioCodec || bitrateLabel) && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-3 text-xs text-gray-500">
          {duration && (
            <span className="inline-flex items-center gap-1">
              <Clock size={12} />
              {duration}
            </span>
          )}
          {videoCodec && (
            <span><span className="text-gray-400">Vidéo&nbsp;:</span> {videoCodec}{width && height ? ` · ${width}×${height}` : ''}</span>
          )}
          {audioCodec && (
            <span><span className="text-gray-400">Audio&nbsp;:</span> {audioCodec}</span>
          )}
          {bitrateLabel && (
            <span><span className="text-gray-400">Débit&nbsp;:</span> {bitrateLabel}</span>
          )}
        </div>
      )}

      {legende && (
        <p className="text-xs text-gray-500 mt-2 italic">{legende}</p>
      )}
    </section>
  )
}
