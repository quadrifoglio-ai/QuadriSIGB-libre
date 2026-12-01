"""Export d'une notice vers un gestionnaire de références bibliographiques.

Un étudiant qui prépare un mémoire ne recopie pas ses références à la main : il
les verse dans le gestionnaire que son laboratoire emploie. Deux formats couvrent
l'essentiel du parc installé, celui des logiciels bureautiques et celui des
chaînes de composition scientifique, et les deux sont produits ici.

**Les formats sont écrits à partir des zones du catalogue**, sans passer par un
service tiers : la référence exportée décrit ce que la bibliothèque possède, avec
sa cote et son exemplaire lorsque c'est utile.

**Un caractère de structure présent dans un titre est neutralisé.** Une accolade
dans une notice casserait le fichier de la chaîne de composition, et un retour à
la ligne romprait un enregistrement du format tabulé.
"""

from __future__ import annotations

import re

# Types de document, du vocabulaire du catalogue vers celui des gestionnaires.
TYPES_RIS = {"monographie": "BOOK", "periodique": "JOUR", "article": "JOUR",
             "these": "THES", "audio": "SOUND", "video": "VIDEO", "carte": "MAP",
             "partition": "MUSIC", "electronique": "ELEC"}
TYPES_BIBTEX = {"monographie": "book", "periodique": "article", "article": "article",
                "these": "phdthesis", "audio": "misc", "video": "misc",
                "carte": "misc", "partition": "misc", "electronique": "misc"}


def _valeur(zones: list, code_zone: str, code_sz: str) -> str:
    for z in zones or []:
        if (z.get("code") or "") != code_zone:
            continue
        for sz in z.get("sous_zones") or []:
            if (sz.get("code") or "") == code_sz and (sz.get("valeur") or "").strip():
                return sz["valeur"].strip()
    return ""


def _valeurs(zones: list, code_zone: str, code_sz: str) -> list:
    trouvees = []
    for z in zones or []:
        if (z.get("code") or "") != code_zone:
            continue
        for sz in z.get("sous_zones") or []:
            if (sz.get("code") or "") == code_sz and (sz.get("valeur") or "").strip():
                trouvees.append(sz["valeur"].strip())
    return trouvees


def _auteurs(zones: list) -> list:
    auteurs = []
    for code in ("700", "701", "702", "710", "711"):
        for z in zones or []:
            if (z.get("code") or "") != code:
                continue
            nom = prenom = ""
            for sz in z.get("sous_zones") or []:
                if sz.get("code") == "a":
                    nom = (sz.get("valeur") or "").strip()
                elif sz.get("code") == "b":
                    prenom = (sz.get("valeur") or "").strip()
            if nom:
                auteurs.append(f"{nom}, {prenom}".strip(", "))
    return auteurs


def _propre(valeur: str) -> str:
    """Retire les retours à la ligne, qui rompraient un enregistrement."""
    return re.sub(r"\s+", " ", str(valeur or "")).strip()


def notice_vers_ris(notice: dict, *, base_url: str = "") -> str:
    """Référence au format tabulé des gestionnaires bureautiques."""
    zones = notice.get("zones") or []
    lignes = [f"TY  - {TYPES_RIS.get(notice.get('type_doc') or '', 'GEN')}"]
    for auteur in _auteurs(zones):
        lignes.append(f"AU  - {_propre(auteur)}")
    titre = _valeur(zones, "200", "a") or "Sans titre"
    lignes.append(f"TI  - {_propre(titre)}")
    complement = _valeur(zones, "200", "e")
    if complement:
        lignes.append(f"T2  - {_propre(complement)}")
    for cle, zone, sous_zone in (("PB", "210", "c"), ("CY", "210", "a"),
                                 ("PY", "210", "d"), ("ET", "205", "a"),
                                 ("SP", "215", "a"), ("LA", "101", "a")):
        valeur = _valeur(zones, zone, sous_zone)
        if valeur:
            lignes.append(f"{cle}  - {_propre(valeur)}")
    for identifiant in _valeurs(zones, "010", "a") + _valeurs(zones, "011", "a"):
        lignes.append(f"SN  - {_propre(identifiant)}")
    for sujet in _valeurs(zones, "606", "a"):
        lignes.append(f"KW  - {_propre(sujet)}")
    resume = _valeur(zones, "330", "a")
    if resume:
        lignes.append(f"AB  - {_propre(resume)}")
    if base_url and notice.get("id"):
        lignes.append(f"UR  - {base_url.rstrip('/')}/catalogue/{notice['id']}")
    lignes.append("ER  - ")
    return "\n".join(lignes) + "\n"


def _cle_bibtex(auteurs: list, annee: str, titre: str) -> str:
    base = (auteurs[0].split(",")[0] if auteurs else titre)[:20]
    base = re.sub(r"[^A-Za-z0-9]", "", base) or "reference"
    return f"{base.lower()}{annee or ''}"


def _echapper_bibtex(valeur: str) -> str:
    return _propre(valeur).replace("{", "\\{").replace("}", "\\}")


def notice_vers_bibtex(notice: dict, *, base_url: str = "") -> str:
    """Référence au format des chaînes de composition scientifique."""
    zones = notice.get("zones") or []
    auteurs = _auteurs(zones)
    titre = _valeur(zones, "200", "a") or "Sans titre"
    annee = re.sub(r"[^0-9]", "", _valeur(zones, "210", "d"))[:4]
    genre = TYPES_BIBTEX.get(notice.get("type_doc") or "", "misc")

    champs = [("title", titre), ("author", " and ".join(auteurs)),
              ("publisher", _valeur(zones, "210", "c")),
              ("address", _valeur(zones, "210", "a")), ("year", annee),
              ("edition", _valeur(zones, "205", "a")),
              ("isbn", (_valeurs(zones, "010", "a") or [""])[0]),
              ("issn", (_valeurs(zones, "011", "a") or [""])[0]),
              ("language", _valeur(zones, "101", "a")),
              ("keywords", ", ".join(_valeurs(zones, "606", "a")))]
    if base_url and notice.get("id"):
        champs.append(("url", f"{base_url.rstrip('/')}/catalogue/{notice['id']}"))

    corps = ",\n".join(f"  {cle} = {{{_echapper_bibtex(valeur)}}}"
                       for cle, valeur in champs if valeur)
    return f"@{genre}{{{_cle_bibtex(auteurs, annee, titre)},\n{corps}\n}}\n"


def lot_vers_ris(notices: list, *, base_url: str = "") -> str:
    return "\n".join(notice_vers_ris(n, base_url=base_url) for n in notices or [])


def lot_vers_bibtex(notices: list, *, base_url: str = "") -> str:
    return "\n".join(notice_vers_bibtex(n, base_url=base_url) for n in notices or [])
