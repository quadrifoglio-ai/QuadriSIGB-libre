"""Backfill des autorités personnes, collectivités, sujets et lieux depuis les
zones 6XX/7XX des notices reprises.

Crée les autorités (dédoublonnées par identifiant BnF/IdRef en priorité, sinon par
forme retenue) et les lie aux zones via zone_autorite_links. Conforme au principe
de reprise : l'identifiant ($3) prime ; à défaut, regroupement par forme.
À relancer après une reprise ou un import massif.
"""

import re

# zone UNIMARC -> type d'autorité
TYPE_BY_TAG = {
    "700": "NP", "701": "NP", "702": "NP",      # personnes (auteurs)
    "710": "NCA", "711": "NCA", "712": "NCA",   # collectivités
    "600": "NP", "602": "NP",                    # sujets personnes
    "601": "NCA",                                # sujet collectivité
    "605": "TU",                                 # sujet titre
    "606": "SC",                                 # sujet nom commun (RAMEAU et autres langages)
    "607": "NG", "716": "NG",                    # noms géographiques
    "608": "SF",                                 # forme, genre
}
ZONES_SUJET = {"605", "606", "607", "608"}


def cle_bnf(valeur) -> str | None:
    """Forme de comparaison d'un identifiant BnF : la zone $3 donne « 11931337 » ou
    « FRBNF119313370 », le référentiel RAMEAU « cb11931337w ». Les huit chiffres désignent
    la même autorité. Un identifiant d'une autre forme (PPN IdRef) reste tel quel."""
    texte = str(valeur or "").strip()
    if not texte:
        return None
    m = re.fullmatch(r"(?:ark:/12148/)?cb(\d{8})[0-9a-z]?", texte, re.I) or re.fullmatch(r"(?:FRBNF)?(\d{8})\d?", texte, re.I)
    return m.group(1) if m else texte


def _forme(code, sf_multi):
    """Vedette de la zone. Un sujet garde ses subdivisions, séparées comme dans RAMEAU."""
    premier = lambda c: (sf_multi.get(c) or [""])[0]
    nom = premier("a")
    if not nom:
        return ""
    if code in ZONES_SUJET:
        subdivisions = [v for c in ("x", "y", "z", "j") for v in sf_multi.get(c, [])]
        return " -- ".join([nom] + subdivisions)
    prenom = premier("b")
    return f"{nom}, {prenom}" if prenom else nom


def _agence(code, source, bnf, marqueurs):
    """Origine déclarée de l'autorité : le langage cité par la zone, sinon la BnF, sinon la reprise."""
    if source:
        if source.casefold() in marqueurs:
            return "Rameau"
        return source[:20]
    if code == "606" and bnf:
        return "Rameau"
    return "BnF" if bnf else "Reprise"


def backfill(conn, batch_commit=500, base=None, marqueurs_rameau=None, notice_ids=None):
    """Crée les autorités manquantes et lie les zones. `base` limite le passage aux notices
    reprises de cette base : sur un réseau, chaque base ne relit pas tout le catalogue."""
    marqueurs = {m.casefold() for m in (marqueurs_rameau or ["rameau"])}
    cur = conn.cursor()
    # autorités existantes : index par identifiant BnF et par forme retenue
    cur.execute("SELECT id, bnf_id, forme_retenue FROM autorites")
    by_id, by_forme, bnf_pris = {}, {}, set()
    for aid, bnf, forme in cur.fetchall():
        if bnf:
            by_id[cle_bnf(bnf)] = aid
            bnf_pris.add(bnf)
        if forme:
            by_forme.setdefault(forme, aid)

    placeholders = ",".join("'%s'" % t for t in TYPE_BY_TAG)
    if notice_ids is not None:
        # Un import ne relit que les notices qu'il vient d'écrire.
        if not notice_ids:
            cur.close()
            return {"zones_traitees": 0, "autorites_creees": 0, "liens": 0}
        marques = ",".join(["%s"] * len(notice_ids))
        cur.execute(f"SELECT id, code FROM zones WHERE code IN ({placeholders}) AND notice_id IN ({marques})", list(notice_ids))
    elif base:
        cur.execute(f"SELECT DISTINCT z.id, z.code FROM zones z JOIN migration_map m ON m.target_id=z.notice_id "
                    f"AND m.entite='notice' AND m.base=%s WHERE z.code IN ({placeholders})", (base,))
    else:
        cur.execute(f"SELECT id, code FROM zones WHERE code IN ({placeholders})")
    zones = cur.fetchall()

    crees = liens = 0
    n = 0
    for zid, code in zones:
        c2 = conn.cursor()
        c2.execute("SELECT code, valeur FROM sous_zones WHERE zone_id=%s ORDER BY position", (zid,))
        multi = {}
        for sc, v in c2.fetchall():
            if (v or "").strip():
                multi.setdefault(sc, []).append(v.strip())
        c2.close()
        forme = _forme(code, multi)
        if not forme:
            continue
        sf = {c: vals[0] for c, vals in multi.items()}
        bnf = sf.get("3") or None
        isni = (sf.get("o") or "").replace("ISNI", "").strip() or None

        aid = (by_id.get(cle_bnf(bnf)) if bnf else None) or by_forme.get(forme)
        if not aid:
            ins_bnf = bnf
            if ins_bnf and ins_bnf in bnf_pris:        # bnf_id est UNIQUE
                ins_bnf = None
            w = conn.cursor()
            w.execute(
                "INSERT INTO autorites (type_autorite, statut, forme_retenue, bnf_id, isni, source_agence) "
                "VALUES (%s,'validee',%s,%s,%s,%s)",
                (TYPE_BY_TAG[code], forme, ins_bnf, isni, _agence(code, sf.get("2"), bnf, marqueurs)))
            aid = w.lastrowid
            if base:
                # Une reprise à blanc retire ce qu'elle a créé : la correspondance en garde la trace.
                w.execute("INSERT IGNORE INTO migration_map (entite, source_id, target_id, base) VALUES ('autorite',%s,%s,%s)",
                          (f"{base}:a:{aid}", aid, base))
            w.close()
            crees += 1
            if bnf:
                by_id[cle_bnf(bnf)] = aid
                bnf_pris.add(bnf)
            by_forme[forme] = aid

        c3 = conn.cursor()
        c3.execute(
            "INSERT INTO zone_autorite_links (zone_id, autorite_id) VALUES (%s,%s) "
            "ON DUPLICATE KEY UPDATE autorite_id=VALUES(autorite_id)",
            (zid, aid))
        c3.close()
        liens += 1
        n += 1
        if n % batch_commit == 0:
            conn.commit()
    conn.commit()
    cur.close()
    return {"zones_traitees": len(zones), "autorites_creees": crees, "liens": liens}
