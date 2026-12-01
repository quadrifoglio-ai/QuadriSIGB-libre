"""
Extraction de métadonnées audio/vidéo via pymediainfo (binding libmediainfo).

Permet d'enrichir automatiquement une notice multimédia au moment de
l'upload : durée, codecs, débit, dimensions, ce qui évite la double
saisie pour les agents.

Retourne un dict structuré ; en cas d'erreur (fichier illisible, lib
absente), retourne un dict vide — l'upload n'est jamais bloqué.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def extract(path: Path | str) -> dict[str, Any]:
    """Renvoie un dict avec les clés suivantes (toutes optionnelles) :

    - duration_seconds : int
    - duration_human   : str (ex. "1h 23min")
    - video_codec      : str (H.264, HEVC, VP9, AV1, …)
    - audio_codec      : str (AAC, MP3, FLAC, Opus, …)
    - bitrate          : int (bits/s, global)
    - width, height    : int (pixels, vidéo)
    - frame_rate       : float
    - audio_channels   : int
    - audio_sample_rate: int (Hz)
    - file_format      : str (MP4, MKV, MP3, WAV, …)
    """
    try:
        from pymediainfo import MediaInfo
    except ImportError:
        logger.warning("[av] pymediainfo non installé — aucune métadonnée extraite")
        return {}

    p = Path(path)
    if not p.exists():
        return {}

    try:
        mi = MediaInfo.parse(str(p))
    except Exception as e:
        logger.warning(f"[av] échec lecture {p.name}: {e}")
        return {}

    out: dict[str, Any] = {}

    general = next((t for t in mi.tracks if t.track_type == "General"), None)
    video = next((t for t in mi.tracks if t.track_type == "Video"), None)
    audio = next((t for t in mi.tracks if t.track_type == "Audio"), None)

    if general:
        ms = getattr(general, "duration", None)
        if ms:
            try:
                seconds = int(float(ms) / 1000)
                out["duration_seconds"] = seconds
                out["duration_human"] = _fmt_duration(seconds)
            except (TypeError, ValueError):
                pass
        if getattr(general, "overall_bit_rate", None):
            out["bitrate"] = int(general.overall_bit_rate)
        if getattr(general, "format", None):
            out["file_format"] = str(general.format)

    if video:
        if getattr(video, "format", None):
            out["video_codec"] = str(video.format)
        if getattr(video, "width", None):
            out["width"] = int(video.width)
        if getattr(video, "height", None):
            out["height"] = int(video.height)
        if getattr(video, "frame_rate", None):
            try:
                out["frame_rate"] = float(video.frame_rate)
            except (TypeError, ValueError):
                pass

    if audio:
        if getattr(audio, "format", None):
            out["audio_codec"] = str(audio.format)
        if getattr(audio, "channel_s", None):
            out["audio_channels"] = int(audio.channel_s)
        if getattr(audio, "sampling_rate", None):
            try:
                out["audio_sample_rate"] = int(audio.sampling_rate)
            except (TypeError, ValueError):
                pass

    return out


def _fmt_duration(seconds: int) -> str:
    """Formate une durée en chaîne lisible : '2h 14min 03s' / '14min 03s' / '03s'."""
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}min {s:02d}s"
    if m:
        return f"{m}min {s:02d}s"
    return f"{s}s"


def is_av(mime_type: str | None) -> bool:
    """Indique si le mime_type correspond à un fichier audio ou vidéo."""
    if not mime_type:
        return False
    return mime_type.startswith("audio/") or mime_type.startswith("video/")
