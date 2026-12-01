"""
Chargement de la configuration de reprise (data-driven).

Quatre jeux de config, extraits des annexes fournies par l'établissement
(cf. scripts d'extraction) :
- conversion_rules.json : règles d'écrasement BnF par zone UNIMARC × lot (Annexe 3)
- references.json       : localisations hiérarchiques + tables de codes (Annexe 1)
- field_mappings.json   : inventaire des champs source par type d'enregistrement (Annexe 1)
- routage_lots.json     : affectation d'une notice à un lot d'après la localisation
                          de ses exemplaires, quand la source ne porte pas de lot

Le moteur de reprise ne contient AUCUNE règle en dur : tout vit dans ces fichiers,
éditables sans toucher au code et validables en phase de spécifications. Aucun plan
de rangement particulier n'est connu du code ; il lit celui qu'on lui donne.
"""
import json
import logging
import os
import re
from functools import lru_cache

logger = logging.getLogger(__name__)

_DIR = os.path.join(os.path.dirname(__file__), "config")

# Lot 1 = fonds patrimonial importé intact (passe-plat, jamais d'écrasement BnF)
LOT_PASSE_PLAT = 1

# Lot de repli du routage par localisation, quand aucune règle ne s'applique ou
# qu'aucune configuration n'est fournie. Nommé, et non nul : une notice sans lot
# ne doit pas être rangée au hasard ni faire échouer la reprise entière.
LOT_LECTURE_PUBLIQUE_COURANTE = 2
LIBELLE_LOT_PAR_DEFAUT = "lecture publique courante"


def _load(name: str) -> dict:
    with open(os.path.join(_DIR, name), encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def conversion_rules() -> dict:
    return _load("conversion_rules.json")


@lru_cache(maxsize=1)
def references() -> dict:
    return _load("references.json")


@lru_cache(maxsize=1)
def field_mappings() -> dict:
    return _load("field_mappings.json")


@lru_cache(maxsize=1)
def routage_lots() -> dict:
    """Règles de routage en lot par préfixe de localisation.

    L'absence du fichier est un cas normal : une reprise dont la source porte
    déjà le lot en zone 990 n'a pas de plan de rangement à déclarer. Un fichier
    illisible est en revanche une erreur de préparation, signalée dans le
    journal — mais elle n'arrête pas la reprise, le lot de repli s'applique.
    """
    defaut = {"lot_par_defaut": LOT_LECTURE_PUBLIQUE_COURANTE,
              "libelle_lot_par_defaut": LIBELLE_LOT_PAR_DEFAUT,
              "regles": []}
    try:
        charge = _load("routage_lots.json")
    except FileNotFoundError:
        return defaut
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("[migration] routage_lots.json illisible (%s) : "
                       "toutes les notices partent en lot %s (%s).",
                       e, defaut["lot_par_defaut"], defaut["libelle_lot_par_defaut"])
        return defaut
    return {"lot_par_defaut": charge.get("lot_par_defaut", LOT_LECTURE_PUBLIQUE_COURANTE),
            "libelle_lot_par_defaut": charge.get("libelle_lot_par_defaut", LIBELLE_LOT_PAR_DEFAUT),
            "regles": charge.get("regles", [])}


def lot_pour_localisations(localisations) -> int:
    """Lot de conversion déduit des codes de localisation d'une notice.

    Les règles sont examinées dans l'ordre du fichier : la première dont le
    préfixe correspond à l'une des localisations l'emporte. Cet ordre est le
    moyen de dire une priorité — un fonds de conservation avant les magasins,
    par exemple, pour une notice exemplarisée des deux côtés.

    Quand rien ne correspond, ou qu'aucune règle n'est déclarée, la notice part
    dans le lot de repli plutôt que dans un lot deviné.
    """
    conf = routage_lots()
    codes = [str(l).strip().lower() for l in (localisations or []) if str(l).strip()]
    for regle in conf["regles"]:
        prefixe = str(regle.get("prefixe", "")).strip().lower()
        if not prefixe:
            continue
        if any(code.startswith(prefixe) for code in codes):
            return int(regle["lot"])
    return int(conf["lot_par_defaut"])


def _zone3(z: str) -> str:
    """Normalise un code de zone Annexe 3 en tag UNIMARC 3 caractères ('10' → '010')."""
    return z.zfill(3) if z.isdigit() and len(z) < 3 else z


@lru_cache(maxsize=1)
def _rules_index() -> tuple[dict, list]:
    """Index des règles. Les zones de l'Annexe 3 sont notées sans zéro initial
    ('10' = ISBN) et incluent des plages ('125-128') et des motifs ('3XX').
    On construit un index exact (tag UNIMARC 3 car.) + une liste de préfixes."""
    exact: dict[str, dict] = {}
    prefix: list[tuple[str, dict]] = []
    for r in conversion_rules().get("regles", []):
        z = r["zone"].strip()
        apl = r["action_par_lot"]
        if re.fullmatch(r"\d+-\d+", z):                 # plage : '125-128'
            a, b = z.split("-")
            for n in range(int(a), int(b) + 1):
                exact[str(n).zfill(3)] = apl
        elif re.fullmatch(r"\d+", z):                   # zone simple : '10' → '010'
            exact[_zone3(z)] = apl
        elif "X" in z.upper():                          # motif : '3XX' → préfixe '3'
            prefix.append((z.upper().split("X")[0], apl))
        else:
            exact[z] = apl
    prefix.sort(key=lambda p: len(p[0]), reverse=True)  # préfixe le plus précis d'abord
    return exact, prefix


def action_for(zone: str, lot: int) -> str:
    """Action de conversion pour une zone UNIMARC dans un lot donné.

    Retourne 'ecraser_bnf' | 'garder_local'. Par défaut (zone non listée à
    l'Annexe 3, ou lot patrimonial) : on garde la zone locale (conservateur).
    """
    if lot == LOT_PASSE_PLAT:
        return "garder_local"
    code = str(zone)
    exact, prefix = _rules_index()
    apl = exact.get(code)
    if apl is None:
        for p, a in prefix:
            if code.startswith(p):
                apl = a
                break
    if not apl:
        return "garder_local"
    return apl.get(str(lot)) or apl.get(lot) or "garder_local"
