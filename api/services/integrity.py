"""
Contrôle d'intégrité UNIMARC.

Valide une notice par rapport à sa grille de catalogage (zones / sous-zones
obligatoires) et à quelques règles UNIMARC génériques (clé ISBN, titre,
zones non répétables). Fonctions pures (sans base) → testables.

Le contrôle ne modifie rien : il produit une liste de problèmes
{code, zone, gravite, message}. gravite ∈ {"erreur", "avertissement"}.
"""

# Zones UNIMARC usuellement NON répétables (un seul exemplaire par notice).
NON_REPETABLES = {"100", "101", "102", "200", "205", "210", "214", "215", "010", "011", "073"}


def isbn_valide(raw: str) -> bool:
    """Valide la clé de contrôle d'un ISBN-10 ou ISBN-13."""
    if not raw:
        return False
    s = raw.strip().replace("-", "").replace(" ", "").upper()
    if len(s) == 10:
        if not s[:9].isdigit() or not (s[9].isdigit() or s[9] == "X"):
            return False
        total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(s))
        return total % 11 == 0
    if len(s) == 13:
        if not s.isdigit():
            return False
        total = sum((1 if i % 2 == 0 else 3) * int(c) for i, c in enumerate(s[:12]))
        cle = (10 - total % 10) % 10
        return cle == int(s[12])
    return False


def _sz_values(zone: dict, code: str):
    return [sz.get("valeur") for sz in zone.get("sous_zones", []) if sz.get("code") == code]


def verifier_notice(zones: list, grille: dict) -> list:
    """
    zones  : [{"code": "200", "sous_zones": [{"code":"a","valeur":"…"}, …]}, …]
    grille : {zone_code: {"obligatoire": bool, "sous_zones": {sz_code: obligatoire_bool}}}
    Renvoie la liste des problèmes.
    """
    problemes = []
    codes_presents = [z.get("code") for z in zones]

    # 1. Zones obligatoires de la grille
    for zcode, zdef in grille.items():
        if zdef.get("obligatoire") and zcode not in codes_presents:
            problemes.append({"code": "zone_obligatoire_manquante", "zone": zcode,
                              "gravite": "erreur", "message": f"Zone obligatoire {zcode} absente."})

    # 2. Sous-zones obligatoires (dans les zones présentes) + valeurs vides
    for z in zones:
        zcode = z.get("code")
        zdef = grille.get(zcode)
        if not zdef:
            continue
        for szcode, oblig in zdef.get("sous_zones", {}).items():
            if not oblig:
                continue
            vals = _sz_values(z, szcode)
            if not vals:
                problemes.append({"code": "sous_zone_obligatoire_manquante", "zone": f"{zcode}${szcode}",
                                  "gravite": "erreur", "message": f"Sous-zone obligatoire {zcode}${szcode} absente."})
            elif all((v is None or str(v).strip() == "") for v in vals):
                problemes.append({"code": "sous_zone_vide", "zone": f"{zcode}${szcode}",
                                  "gravite": "avertissement", "message": f"Sous-zone obligatoire {zcode}${szcode} présente mais vide."})

    # 3. Titre 200$a (garde-fou générique même si la grille ne l'impose pas)
    z200 = next((z for z in zones if z.get("code") == "200"), None)
    titre_vals = _sz_values(z200, "a") if z200 else []
    if not titre_vals or all((v is None or str(v).strip() == "") for v in titre_vals):
        if not any(p["zone"] == "200$a" for p in problemes):
            problemes.append({"code": "titre_manquant", "zone": "200$a",
                              "gravite": "erreur", "message": "Titre (200$a) absent ou vide."})

    # 4. ISBN 010$a
    if z010 := next((z for z in zones if z.get("code") == "010"), None):
        for isbn in _sz_values(z010, "a"):
            if isbn and str(isbn).strip() and not isbn_valide(str(isbn)):
                problemes.append({"code": "isbn_invalide", "zone": "010$a",
                                  "gravite": "erreur", "message": f"ISBN invalide (clé de contrôle) : {isbn}."})

    # 5. Zones non répétables dupliquées
    for zcode in NON_REPETABLES:
        if codes_presents.count(zcode) > 1:
            problemes.append({"code": "zone_non_repetable_dupliquee", "zone": zcode,
                              "gravite": "avertissement",
                              "message": f"Zone {zcode} non répétable présente {codes_presents.count(zcode)} fois."})

    return problemes
