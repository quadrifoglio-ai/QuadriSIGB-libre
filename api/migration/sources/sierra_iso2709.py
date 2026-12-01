"""
Adaptateur source : notices bibliographiques Sierra en ISO 2709 UNIMARC (UTF-8).

Parseur ISO 2709 TOLÉRANT : segmentation sur le séparateur d'enregistrement (0x1D)
et lecture des champs via les séparateurs de champ (0x1E) et de sous-zone (0x1F),
SANS se fier à la longueur déclarée dans le leader. Nécessaire pour les exports
Sierra en UTF-8, dont la longueur de notice du leader est exprimée en caractères et
non en octets : un lecteur strict (pymarc) se désynchronise dès le premier caractère
accentué et abandonne. La segmentation par séparateurs y est insensible et reste
correcte sur de l'ISO 2709 standard.
"""
from .. import config
from ..pivot import NoticePivot, Zone, SousZone, ExemplairePivot
from ..lots import lot_from_notice

GS, RS, US = 0x1D, 0x1E, 0x1F  # record / field / subfield separators

try:
    from pymarc.marc8 import marc8_to_unicode as _marc8
except Exception:  # pragma: no cover
    _marc8 = None


def _decode(raw: bytes) -> str:
    """Décodage robuste d'un champ : UTF-8 si valide, sinon MARC-8/ANSEL (diacritiques
    flottants, cas des exports Sierra), sinon repli Latin-1. Les exports Sierra sont en
    MARC-8 malgré l'étiquette UTF-8 (l'accent précède la lettre : 0xE2 'acute' + 'e' = é)."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        if _marc8 is not None:
            try:
                return _marc8(raw)
            except Exception:
                pass
        return raw.decode("latin-1", "replace")

_EAN_ZONES = [("073", "a"), ("010", "a"), ("020", "a")]  # EAN/ISBN ; 020 = résidu MARC21 (Sierra)
_ID_ZONES = ["001", "035"]                   # n° de notice Sierra (.b…) en 001


def _type_doc_from_leader(leader: bytes) -> str:
    """Nature du document, FIDÈLE À UNIMARC : leader position 6 (type de notice) +
    position 7 (niveau bibliographique) pour distinguer le périodique.

    UNIMARC pos. 6 : a=texte imprimé, b=texte manuscrit, c/d=musique notée,
    e/f=cartographique, g=images animées/vidéo, i=enr. sonore non musical,
    j=enr. sonore musical, l=ressource électronique, m=multimédia, r=objet 3D.
    On ne confond plus le support (« dvd ») avec la nature (« images animées »)."""
    pos6 = chr(leader[6]) if len(leader) > 6 else "a"
    pos7 = chr(leader[7]) if len(leader) > 7 else "m"
    if pos7 == "s":                       # niveau série → périodique, quelle que soit la nature
        return "periodique"
    return {
        "a": "texte_imprime", "b": "manuscrit",
        "c": "musique_notee", "d": "musique_notee",
        "e": "carte", "f": "carte",
        "g": "video",                     # images animées / matériel vidéo
        "i": "document_sonore",           # enregistrement sonore non musical
        "j": "musique",                   # enregistrement sonore musical
        "l": "ressource_electronique",
        "m": "multimedia",
        "r": "objet",
    }.get(pos6, "texte_imprime")


def _parse_iso_tolerant(data: bytes) -> list[dict]:
    """ISO 2709 -> liste de dicts {type_doc, zones:[{code,ind1,ind2,sous_zones}]}."""
    out = []
    for rec in data.split(bytes([GS])):
        if len(rec) < 26:
            continue
        try:
            leader = rec[:24]
            rest = rec[24:]
            ie = rest.find(bytes([RS]))          # fin du répertoire = 1er 0x1E
            if ie < 1:
                continue
            directory = rest[:ie]
            body = rest[ie + 1:]
            ntags = len(directory) // 12
            tags = [directory[i * 12:i * 12 + 3].decode("ascii", "replace") for i in range(ntags)]
            fields_raw = body.split(bytes([RS]))
            zones = []
            for idx, tag in enumerate(tags):
                if idx >= len(fields_raw):
                    break
                fb = fields_raw[idx]
                if tag < "010":                  # champ de contrôle (001-009)
                    zones.append({"code": tag, "ind1": " ", "ind2": " ",
                                  "sous_zones": [{"code": "a", "valeur": _decode(fb)}]})
                else:                            # champ de données : ind1 ind2 puis sous-zones
                    ind1 = chr(fb[0]) if len(fb) > 0 else " "
                    ind2 = chr(fb[1]) if len(fb) > 1 else " "
                    subs = []
                    for part in fb[2:].split(bytes([US])):
                        if not part:
                            continue
                        subs.append({"code": chr(part[0]),
                                     "valeur": _decode(part[1:])})
                    zones.append({"code": tag, "ind1": ind1 or " ", "ind2": ind2 or " ",
                                  "sous_zones": subs})
            out.append({"type_doc": _type_doc_from_leader(leader), "zones": zones})
        except Exception:
            continue
    return out


def _to_zone(zd: dict) -> Zone:
    return Zone(
        code=zd.get("code", ""),
        ind1=zd.get("ind1", " ") or " ",
        ind2=zd.get("ind2", " ") or " ",
        sous_zones=[SousZone(code=s.get("code", ""), valeur=s.get("valeur", ""))
                    for s in zd.get("sous_zones", [])],
    )


def read_notices(data: bytes) -> list[NoticePivot]:
    """Parse un fichier ISO 2709 UNIMARC (UTF-8, export Sierra) -> liste de NoticePivot."""
    notices = []
    for nd in _parse_iso_tolerant(data):
        zones = [_to_zone(z) for z in nd.get("zones", [])]
        piv = NoticePivot(source_id="", zones=zones, type_doc=nd.get("type_doc", "monographie"))
        for zc in _ID_ZONES:
            z = piv.zone(zc)
            if z and z.sous_zones:
                piv.source_id = z.sous_zones[0].valeur
                break
        for zc, sz in _EAN_ZONES:
            v = piv.valeur(zc, sz)
            if v:
                piv.ean = v
                break
        piv.lot = lot_from_notice(piv) or _lot_from_localisations(piv)
        notices.append(piv)
    return notices


def _lot_from_localisations(piv: NoticePivot) -> int:
    """Routage en lot à partir des localisations des exemplaires (945 $l), quand
    l'export Sierra ne porte pas de zone 990.

    Aucun plan de rangement n'est connu d'ici : les préfixes de localisation et
    les lots qu'ils désignent sont déclarés dans `config/routage_lots.json`, au
    même titre que les règles de conversion. Sans configuration, ou pour une
    localisation qui ne correspond à rien de déclaré, la notice part dans le lot
    de repli — jamais dans un lot deviné.

    Le lot 1 (« exclus total ») reste réservé aux notices que l'établissement
    désigne lui-même, par la zone 990."""
    locs = [(sz.valeur or "").strip().lower()
            for z in piv.zones if z.code == "945"
            for sz in z.sous_zones if sz.code == "l"]
    return config.lot_pour_localisations(locs)


def read_exemplaires(data: bytes) -> list[ExemplairePivot]:
    """Extrait les exemplaires embarqués en zone 945 des notices Sierra.

    L'export Sierra place les exemplaires DANS la notice bibliographique (zone 945),
    nativement reliés au bib : $i code-barres, $a cote, $l localisation, $t type,
    $y n° d'exemplaire (.i…). Aucun lien bib n'existe dans l'export CSV d'exemplaires :
    c'est le 945 qui porte le rattachement. notice_source_id = identifiant bib (001)."""
    exemplaires = []
    for nd in _parse_iso_tolerant(data):
        bib = ""
        for z in nd["zones"]:
            if z["code"] in _ID_ZONES and z["sous_zones"]:
                bib = z["sous_zones"][0]["valeur"]
                break
        if not bib:
            continue
        for z in nd["zones"]:
            if z["code"] != "945":
                continue
            sf = {}
            for s in z["sous_zones"]:
                sf.setdefault(s["code"], s["valeur"])
            code_barres = (sf.get("i") or sf.get("y") or "").strip()
            if not code_barres:
                continue
            locaux = {k: v for k, v in sf.items() if k not in ("a", "i", "l", "t")}
            exemplaires.append(ExemplairePivot(
                code_barres=code_barres,
                notice_source_id=bib,
                localisation_code=(sf.get("l") or "").strip() or None,
                cote=sf.get("a"),
                type_exemplaire=(sf.get("t") or "").strip() or None,
                champs_locaux=locaux,
            ))
    return exemplaires
