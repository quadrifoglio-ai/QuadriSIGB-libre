"""
Extraction des coordonnées GPS depuis les métadonnées EXIF d'une image.

Utilisé à l'upload d'images patrimoniales pour géolocaliser les documents
(affichage cartographique du portail). Best-effort : renvoie None si l'image
ne porte pas de tag GPS.
"""
import io
import logging

logger = logging.getLogger("exif_geo")


def _to_degrees(value) -> float:
    """Convertit une coordonnée EXIF (degrés, minutes, secondes) en degrés décimaux."""
    d, m, s = value
    return float(d) + float(m) / 60.0 + float(s) / 3600.0


def extract_gps(content: bytes) -> tuple[float, float] | None:
    """Retourne (latitude, longitude) en degrés décimaux, ou None."""
    try:
        from PIL import Image, ExifTags
        img = Image.open(io.BytesIO(content))
        exif = img._getexif()
        if not exif:
            return None
        # Repérer le bloc GPSInfo
        gps_tag = next((k for k, v in ExifTags.TAGS.items() if v == "GPSInfo"), None)
        gps = exif.get(gps_tag) if gps_tag else None
        if not gps:
            return None
        # Mapper les sous-tags GPS par nom
        g = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps.items()}
        lat = g.get("GPSLatitude"); lat_ref = g.get("GPSLatitudeRef")
        lon = g.get("GPSLongitude"); lon_ref = g.get("GPSLongitudeRef")
        if not (lat and lon and lat_ref and lon_ref):
            return None
        latitude = _to_degrees(lat) * (-1 if str(lat_ref).upper().startswith("S") else 1)
        longitude = _to_degrees(lon) * (-1 if str(lon_ref).upper().startswith("W") else 1)
        if abs(latitude) > 90 or abs(longitude) > 180:
            return None
        return (round(latitude, 7), round(longitude, 7))
    except Exception as e:
        logger.debug(f"[exif_geo] pas de GPS exploitable : {e}")
        return None
