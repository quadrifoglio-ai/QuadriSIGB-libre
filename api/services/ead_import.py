"""
Import EAD — parseur d'instruments de recherche archivistiques.

Importe les descriptions EAD produites par un outil tiers (typiquement Tapir, BnF)
pour les indexer et les rendre cherchables/affichables dans le portail patrimonial.
Hors périmètre : la *production* de l'EAD (assurée par Tapir) — on importe, on
n'édite pas.

Le parseur est volontairement agnostique au schéma : il gère **EAD3**
(http://ead3.archivists.org/schema/), **EAD 2002** (urn:isbn:1-931666-22-9) et
l'EAD sans namespace, en raisonnant sur le *nom local* des balises. Il gère les
deux conventions de composants : `<c level="…">` imbriqués (EAD3 / EAD 2002
récent) et `<c01>…<c12>` numérotés (EAD 2002 historique).

Sécurité : parsing XML durci (pas de résolution d'entités ni d'accès réseau →
protection XXE / milliard de rires).
"""
from __future__ import annotations

from typing import Optional
from lxml import etree

_C_NUM = {f"c{n:02d}" for n in range(1, 13)}  # c01..c12


def _safe_parser() -> etree.XMLParser:
    # resolve_entities=False + no_network : neutralise XXE et entités externes.
    return etree.XMLParser(resolve_entities=False, no_network=True,
                           dtd_validation=False, load_dtd=False)


def _ln(el) -> str:
    """Nom local d'une balise, sans namespace."""
    tag = el.tag
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].lower()


def _find(parent, *locals_):
    """Premier enfant (à un niveau quelconque sous parent) dont le nom local
    est dans locals_, recherche en profondeur d'abord limitée aux descendants."""
    want = set(locals_)
    for el in parent.iter():
        if el is parent:
            continue
        if _ln(el) in want:
            return el
    return None


def _child(parent, *locals_):
    """Premier enfant DIRECT dont le nom local est dans locals_."""
    want = set(locals_)
    for el in parent:
        if _ln(el) in want:
            return el
    return None


def _text(el) -> Optional[str]:
    if el is None:
        return None
    txt = " ".join(el.itertext())
    txt = " ".join(txt.split())
    return txt or None


def _did_field(did, *locals_) -> Optional[str]:
    if did is None:
        return None
    el = _child(did, *locals_)
    return _text(el)


def _dao_href(el) -> Optional[str]:
    """Lien vers la ressource numérisée : <dao>/<daoloc> @href ou @xlink:href."""
    for d in el.iter():
        if _ln(d) in ("dao", "daoloc"):
            for k, v in d.attrib.items():
                if k.rsplit("}", 1)[-1] == "href" and v:
                    return v
    return None


def _scopecontent(el) -> Optional[str]:
    """Contenu/portée : prend le premier <scopecontent> enfant direct de el."""
    sc = _child(el, "scopecontent")
    return _text(sc) if sc is not None else None


def _composant_from(el, parent_idx: Optional[int], idx: int) -> dict:
    """Construit un composant depuis un élément <c>/<cNN> ou <archdesc>."""
    did = _child(el, "did")
    niveau = (el.get("level") or "").strip().lower()
    if not niveau:
        ln = _ln(el)
        niveau = "fonds" if ln == "archdesc" else "composant"
    return {
        "idx": idx,
        "parent_idx": parent_idx,
        "niveau": niveau[:40] or "composant",
        "unitid": (_did_field(did, "unitid") or "")[:120] or None,
        "unittitle": (_did_field(did, "unittitle") or "Sans titre")[:500],
        "unitdate": (_did_field(did, "unitdate", "unitdatestructured") or "")[:120] or None,
        "physdesc": (_did_field(did, "physdesc", "physdescstructured") or "")[:500] or None,
        "scopecontent": _scopecontent(el),
        "dao_href": (_dao_href(el) or "")[:500] or None,
    }


def _walk_components(parent_el, parent_idx: int, out: list) -> None:
    """Parcourt récursivement les composants <c>/<cNN> sous parent_el."""
    for el in parent_el:
        ln = _ln(el)
        if ln == "c" or ln in _C_NUM:
            idx = len(out)
            out.append(_composant_from(el, parent_idx, idx))
            _walk_components(el, idx, out)  # composants imbriqués
        elif ln == "dsc":
            _walk_components(el, parent_idx, out)  # <dsc> est un conteneur


def parse_ead(xml_bytes: bytes) -> dict:
    """Parse un instrument de recherche EAD.

    Retourne {"fonds": {...}, "composants": [...]} où chaque composant porte un
    `idx` séquentiel et un `parent_idx` (None pour la racine = <archdesc>), ce qui
    permet de reconstruire la hiérarchie à l'insertion.
    """
    if isinstance(xml_bytes, str):
        xml_bytes = xml_bytes.encode("utf-8")
    try:
        root = etree.fromstring(xml_bytes, parser=_safe_parser())
    except etree.XMLSyntaxError as e:
        raise ValueError(f"XML EAD invalide : {e}") from e

    if _ln(root) != "ead":
        ead = _find(root, "ead")
        root = ead if ead is not None else root

    # Métadonnées de l'instrument de recherche
    eadid = _text(_find(root, "eadid", "recordid"))
    titre = _text(_find(root, "titleproper")) or _text(_find(root, "unittitle")) or "Instrument de recherche EAD"
    repository = _text(_find(root, "repository")) or None

    archdesc = _find(root, "archdesc")
    composants: list = []
    if archdesc is not None:
        composants.append(_composant_from(archdesc, None, 0))  # racine = fonds
        # composants : enfants <dsc> de l'archdesc (et <c>/<cNN> directs éventuels)
        _walk_components(archdesc, 0, composants)

    return {
        "fonds": {
            "eadid": (eadid or "")[:120] or None,
            "titre": (titre or "")[:500],
            "repository": (repository or "")[:300] or None,
        },
        "composants": composants,
    }
