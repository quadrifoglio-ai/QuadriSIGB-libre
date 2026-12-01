"""
Moteur de conversion : alignement « perfect match » BnF + application des règles
d'écrasement par zone × lot (cf. config.action_for, dérivé de l'Annexe 3).
"""
from __future__ import annotations
import re
import unicodedata
from .pivot import NoticePivot, Zone
from . import config


def _norm(s: str | None) -> str:
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^0-9a-z]+", " ", s.lower())
    return s.strip()


def _annee(notice: NoticePivot) -> str:
    """Année de publication (214$d puis 210$d), 4 chiffres."""
    for zc in ("214", "210"):
        v = notice.valeur(zc, "d")
        if v:
            m = re.search(r"\d{4}", v)
            if m:
                return m.group(0)
    return ""


def _auteur(notice: NoticePivot) -> str:
    return _norm(notice.valeur("700", "a") or notice.valeur("200", "f"))


def perfect_match(local: NoticePivot, bnf: NoticePivot) -> bool:
    """Match strict (plus strict que BiblioStratus) : titre + auteur + date.
    L'ISBN est déjà garanti par la requête. Un critère présent localement doit
    correspondre ; un critère absent des deux côtés n'est pas discriminant.
    """
    t_loc, t_bnf = _norm(local.valeur("200", "a")), _norm(bnf.valeur("200", "a"))
    if not t_loc or t_loc != t_bnf:
        return False
    a_loc = _auteur(local)
    if a_loc and a_loc != _auteur(bnf):
        return False
    an_loc = _annee(local)
    if an_loc and an_loc != _annee(bnf):
        return False
    return True


def apply_rules(local: NoticePivot, bnf: NoticePivot, lot: int) -> NoticePivot:
    """Construit la notice convertie : pour chaque zone, garde le local ou prend
    la BnF selon action_for(zone, lot). Les zones répétées sont traitées par groupe."""
    def by_code(zones: list[Zone]) -> dict[str, list[Zone]]:
        d: dict[str, list[Zone]] = {}
        for z in zones:
            d.setdefault(z.code, []).append(z)
        return d

    loc_g, bnf_g = by_code(local.zones), by_code(bnf.zones)
    codes = sorted(set(loc_g) | set(bnf_g))
    out_zones: list[Zone] = []
    for code in codes:
        if config.action_for(code, lot) == "ecraser_bnf" and code in bnf_g:
            out_zones.extend(bnf_g[code])          # remplacement par la BnF
        elif code in loc_g:
            out_zones.extend(loc_g[code])          # zone locale conservée
        # (zone BnF d'un code non présent localement et non écrasable : ignorée)
    return NoticePivot(source_id=local.source_id, zones=out_zones,
                       type_doc=local.type_doc, lot=lot, ean=local.ean,
                       champs_locaux=dict(local.champs_locaux))
