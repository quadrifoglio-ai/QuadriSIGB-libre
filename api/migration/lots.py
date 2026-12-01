"""
Routage par lot — le n° de lot est porté par la notice en zone 990 (« Lot N »),
d'un commun accord entre l'établissement et l'intégrateur. Il pilote ensuite les
règles de conversion (cf. config.action_for).
"""
import re
from .pivot import NoticePivot

ZONE_LOT = "990"
_RE_LOT = re.compile(r"(\d+)")


def lot_from_notice(notice: NoticePivot) -> int | None:
    """Extrait le n° de lot depuis la zone 990 ('Lot 1' → 1). None si absent."""
    z = notice.zone(ZONE_LOT)
    if not z:
        return None
    for sz in z.sous_zones:
        m = _RE_LOT.search(sz.valeur or "")
        if m:
            return int(m.group(1))
    return None
