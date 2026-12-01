"""
SIP2 Handlers — All 16 SC→ACS commands.
Each handler receives the parsed message + session dict,
performs DB operations, returns a SIP2 response string (no AY/AZ yet).
"""
from __future__ import annotations
import os
import logging
import bcrypt
from datetime import date, datetime, timedelta
from typing import Optional

from protocol import (
    sip_date, sip_due_date, var, fv, ff,
    LANGUAGE_FRENCH, CURRENCY_EUR, STATUT_TO_CIRC, SUPPORTED_MESSAGES,
)
from db import get_conn

INSTITUTION_ID = os.getenv("SIP2_INSTITUTION_ID", "QUADRISIGB")
LIBRARY_NAME   = os.getenv("SIP2_LIBRARY_NAME",   "QuadriSIGB")
ACS_LOGIN      = os.getenv("SIP2_ACS_LOGIN",      "sip2")
ACS_PASSWORD   = os.getenv("SIP2_ACS_PASSWORD",   "sip2")
DEFAULT_SITE   = int(os.getenv("SIP2_DEFAULT_SITE", "1"))


# ── DB Helpers ────────────────────────────────────────────────────────────────

_PATRON_SELECT = """
SELECT u.id, u.numero, u.nom, u.prenom, u.actif, u.date_expiration,
       u.solde_portefeuille, u.email, u.telephone, u.adresse,
       u.code_postal, u.ville, u.sip2_pin,
       COALESCE(ta.quota_pret, 0)               AS quota_pret,
       COALESCE(ta.duree_pret_jours, 21)         AS duree_pret,
       COALESCE(ta.duree_prolongation_jours, 14) AS duree_prolong,
       COALESCE(ta.mode_retard, 'aucun')         AS mode_retard,
       COALESCE(u.type_usager, 'individuel')     AS type_usager
FROM usagers u
JOIN (SELECT %s AS carte_lue) q
  ON u.numero = q.carte_lue OR u.id IN (
     SELECT uc.usager_id FROM usager_cartes uc
     WHERE uc.actif = 1 AND (uc.numero = q.carte_lue OR uc.numero_ancien = q.carte_lue))
LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id
"""

_ITEM_SELECT = """
SELECT e.id, e.code_barres, e.statut, e.pret_possible, e.cote,
       COALESCE(e.localisation, '') AS localisation,
       e.site_id, e.notice_id,
       COALESCE(sz.valeur, '[sans titre]') AS titre,
       COALESCE(e.type_doc, n.type_doc)        AS type_doc
FROM exemplaires e
LEFT JOIN notices  n   ON n.id          = e.notice_id
LEFT JOIN zones    z   ON z.notice_id  = e.notice_id AND z.code  = '200'
LEFT JOIN sous_zones sz ON sz.zone_id = z.id         AND sz.code = 'a'
WHERE e.code_barres = %s
"""


def _statut_pretable(cur, statut: str) -> bool:
    """Le référentiel des statuts décide : un statut propre à l'établissement peut autoriser le prêt."""
    cur.execute("SELECT pretable FROM exemplaire_statuts WHERE famille='statut' AND code=%s", (statut,))
    ligne = cur.fetchone()
    return bool(ligne and ligne[0])


def _collection(cur, exemplaire_id: int):
    """Section et fonds de l'exemplaire : les parties de collection qu'une règle peut viser."""
    cur.execute("SELECT section, fonds_id FROM exemplaires WHERE id=%s", (exemplaire_id,))
    return cur.fetchone() or (None, None)


def _abonnement_applicable(cur, usager_id: int, site_id):
    """Abonnement qui régit un prêt de cette bibliothèque : celui de sa carte, sinon celui de la fiche.

    Même décision que `cartes_lecteur.abonnement_applicable` de l'API, que ce service n'embarque pas.
    """
    cur.execute("SELECT type_abonnement_id FROM usager_cartes WHERE usager_id=%s AND site_id=%s AND actif=1 "
                "ORDER BY id LIMIT 1", (usager_id, site_id))
    carte = cur.fetchone()
    if carte and carte[0]:
        return carte[0]
    cur.execute("SELECT type_abonnement_id FROM usagers WHERE id=%s", (usager_id,))
    ligne = cur.fetchone()
    return ligne[0] if ligne else None


def _droits_de_prolongation(cur, patron: dict, exemplaire_id: int, type_doc, site_pret_id):
    """Rend (plafond de prolongations, durée) d'un prêt, selon la règle retenue à ce prêt."""
    cur.execute("SELECT section, fonds_id, site_id FROM exemplaires WHERE id=%s", (exemplaire_id,))
    section, fonds_id, site_exemplaire = cur.fetchone() or (None, None, None)
    site = site_pret_id or site_exemplaire
    abonnement = _abonnement_applicable(cur, patron["id"], site)
    regle = _get_circulation_rule(cur, site, type_doc, patron["type_usager"], section=section,
                                  fonds_id=fonds_id, type_abonnement_id=abonnement)
    if regle.get("id"):
        return regle["nb_prolongations_max"], regle["duree_prolongation_jours"] or patron["duree_prolong"]
    cur.execute("SELECT duree_prolongation_jours FROM types_abonnement WHERE id=%s", (abonnement,))
    ligne = cur.fetchone()
    return None, (ligne[0] if ligne and ligne[0] else patron["duree_prolong"])


def _prets_en_cours(cur, usager_id, site_id=None, type_doc=None, section=None, fonds_id=None) -> int:
    """Prêts en cours du lecteur, restreints aux critères fournis."""
    conditions = ["p.usager_id=%s", "p.statut='en_cours'"]
    valeurs = [usager_id]
    for condition, valeur in (("p.site_pret_id=%s", site_id), ("e.type_doc=%s", type_doc),
                              ("e.section=%s", section), ("e.fonds_id=%s", fonds_id)):
        if valeur not in (None, ""):
            conditions.append(condition)
            valeurs.append(valeur)
    cur.execute("SELECT COUNT(*) FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id "
                f"WHERE {' AND '.join(conditions)}", valeurs)
    return cur.fetchone()[0]


def _droits_reseau(cur, patron: dict, item: dict, site_id, aujourd_hui):
    """Rend (motif de refus, durée du prêt) : l'automate décide comme la banque de prêt.

    Une carte propre à la bibliothèque remplace l'abonnement de la fiche, une règle de
    circulation l'emporte sur l'abonnement, puis viennent le quota de la bibliothèque et
    celui du réseau. Les deux services partagent la base, pas le code.
    """
    usager_id = patron["id"]
    abonnement = _abonnement_applicable(cur, usager_id, site_id)
    quota, duree = patron["quota_pret"], patron["duree_pret"]
    cur.execute("SELECT ta.quota_reseau, u.site_id FROM usagers u "
                "LEFT JOIN types_abonnement ta ON ta.id=u.type_abonnement_id WHERE u.id=%s", (usager_id,))
    quota_reseau, site_lecteur = cur.fetchone() or (None, None)
    cur.execute("SELECT c.date_expiration, c.type_abonnement_id, ta.quota_pret, ta.quota_reseau, ta.duree_pret_jours "
                "FROM usager_cartes c LEFT JOIN types_abonnement ta ON ta.id=c.type_abonnement_id "
                "WHERE c.usager_id=%s AND c.site_id=%s AND c.actif=1 ORDER BY c.id LIMIT 1", (usager_id, site_id))
    carte = cur.fetchone()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='reseau_cartes_mode'")
    mode = cur.fetchone()
    carte_a_son_abonnement = bool(carte and carte[1])
    if carte:
        if carte[0] and carte[0] < aujourd_hui:
            return f"Carte de cette bibliothèque expirée depuis le {carte[0]}", duree
        if carte_a_son_abonnement:
            quota, quota_reseau = carte[2], carte[3]
            duree = carte[4] or duree
    elif mode and mode[0] == "multiple" and site_lecteur and site_lecteur != site_id:
        return "Ce lecteur n'a pas de carte valable dans cette bibliothèque", duree

    section, fonds_id = _collection(cur, item["id"])
    regle = _get_circulation_rule(cur, site_id, item["type_doc"], patron["type_usager"],
                                  section=section, fonds_id=fonds_id, type_abonnement_id=abonnement)
    if regle.get("id"):
        if not regle["pret_possible"]:
            return "Ce type de document n'est pas prêtable pour ce type d'usager", duree
        duree = regle["duree_pret_jours"] or duree

    if regle.get("quota_pret") is not None:
        nb = _prets_en_cours(cur, usager_id, site_id=regle["site_id"], type_doc=regle["type_doc"],
                             section=regle["section"], fonds_id=regle["fonds_id"])
        if nb >= int(regle["quota_pret"]):
            return f"Quota de prêts atteint ({nb}/{regle['quota_pret']})", duree
    elif quota:
        nb = _prets_en_cours(cur, usager_id, site_id=site_id if carte_a_son_abonnement else None)
        if nb >= int(quota):
            return f"Quota de prêts atteint ({nb}/{quota})", duree

    cur.execute("SELECT quota_pret_max FROM sites WHERE id=%s", (site_id,))
    quota_site = cur.fetchone()
    if quota_site and quota_site[0]:
        nb = _prets_en_cours(cur, usager_id, site_id=site_id)
        if nb >= int(quota_site[0]):
            return f"Quota de cette bibliothèque atteint ({nb}/{quota_site[0]})", duree

    plafond = regle.get("quota_reseau") or quota_reseau
    if not plafond:
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='reseau_quota_pret'")
        reglage = cur.fetchone()
        plafond = int(reglage[0]) if reglage and str(reglage[0]).isdigit() else 0
    if plafond:
        nb = _prets_en_cours(cur, usager_id)
        if nb >= int(plafond):
            return f"Quota du réseau atteint ({nb}/{plafond})", duree
    return "", duree


def _patron_status_bits(cur, usager_id: int, quota_pret: int) -> str:
    """Build 14-char patron status bit string."""
    today = date.today()

    cur.execute(
        "SELECT actif, date_expiration, COALESCE(solde_portefeuille,0) FROM usagers WHERE id=%s",
        (usager_id,)
    )
    row = cur.fetchone()
    if not row:
        return "Y" * 14
    actif, date_exp, solde = row

    cur.execute(
        "SELECT COUNT(*) FROM suspensions WHERE usager_id=%s AND levee=0 AND date_fin>=%s",
        (usager_id, today)
    )
    has_suspension = cur.fetchone()[0] > 0

    cur.execute("SELECT COUNT(*) FROM usager_marqueurs WHERE usager_id=%s AND bloquant=1", (usager_id,))
    has_marqueur = cur.fetchone()[0] > 0

    blocked = (not actif) or has_suspension or has_marqueur or (date_exp and date_exp < today)

    cur.execute(
        "SELECT COUNT(*) FROM prets WHERE usager_id=%s AND statut='en_cours'",
        (usager_id,)
    )
    prets_count = cur.fetchone()[0]

    cur.execute(
        "SELECT COUNT(*) FROM prets WHERE usager_id=%s AND statut='en_cours' AND date_retour_prevue<%s",
        (usager_id, today)
    )
    overdue_count = cur.fetchone()[0]

    cur.execute(
        "SELECT COUNT(*) FROM amendes WHERE usager_id=%s AND statut='en_cours'",
        (usager_id,)
    )
    fines_count = cur.fetchone()[0]

    quota_exceeded = quota_pret > 0 and prets_count >= quota_pret

    b = lambda v: "Y" if v else "N"
    return (
        b(blocked)          # 0  charge privileges denied
        + b(blocked)        # 1  renewal privileges denied
        + "N"               # 2  recall privileges denied
        + "N"               # 3  hold privileges denied
        + "N"               # 4  card reported lost
        + b(quota_exceeded) # 5  too many items charged
        + b(overdue_count)  # 6  too many items overdue
        + "N"               # 7  too many renewals
        + "N"               # 8  too many claims returned
        + "N"               # 9  too many items lost
        + b(fines_count)    # 10 excessive outstanding fines
        + b(float(solde) < 0) # 11 excessive outstanding fees
        + "N"               # 12 recall overdue
        + "N"               # 13 too many items billed
    )


def _motif_carte_fermee(cur, usager_id: int):
    """Carte bloquée ou compte suspendu : plus de prêt ni de prolongation à l'automate. Le retour reste permis."""
    cur.execute("SELECT 1 FROM usager_marqueurs WHERE usager_id=%s AND bloquant=1 LIMIT 1", (usager_id,))
    if cur.fetchone():
        return "Carte bloquée"
    cur.execute("SELECT date_fin FROM suspensions WHERE usager_id=%s AND levee=0 "
                "AND (date_fin IS NULL OR date_fin>=%s) ORDER BY date_fin DESC LIMIT 1", (usager_id, date.today()))
    ligne = cur.fetchone()
    if ligne:
        return f"Compte suspendu jusqu'au {ligne[0]}" if ligne[0] else "Compte suspendu"
    return None


def _check_patron_password(patron: dict, password: str) -> bool:
    pin = patron.get("sip2_pin")
    if not pin:
        return True   # no PIN set → accept any
    try:
        return bcrypt.checkpw(password.encode(), pin.encode())
    except Exception:
        return False


def _patron_dict(row) -> dict:
    return {
        "id":         row[0],
        "numero":     row[1],
        "nom":        row[2],
        "prenom":     row[3] or "",
        "actif":      bool(row[4]),
        "date_exp":   row[5],
        "solde":      float(row[6] or 0),
        "email":      row[7] or "",
        "telephone":  row[8] or "",
        "adresse":    row[9] or "",
        "cp":         row[10] or "",
        "ville":      row[11] or "",
        "sip2_pin":   row[12],
        "quota_pret": int(row[13] or 0),
        "duree_pret": int(row[14] or 21),
        "duree_prolong": int(row[15] or 14),
        "mode_retard": row[16] or "aucun",
        "type_usager": row[17] or "individuel",
    }


def _resolve_site_id(cur, code: Optional[str]) -> Optional[int]:
    """Map a SIP2 terminal location code (CP/AP field) to sites.id, or None."""
    if not code:
        return None
    cur.execute("SELECT id FROM sites WHERE code=%s LIMIT 1", (code,))
    row = cur.fetchone()
    return row[0] if row else None


def _item_dict(row) -> dict:
    return {
        "id":           row[0],
        "code_barres":  row[1],
        "statut":       row[2],
        "pret_possible": bool(row[3]),
        "cote":         row[4] or "",
        "localisation": row[5],
        "site_id":      row[6],
        "notice_id":    row[7],
        "titre":        row[8],
        "type_doc":     row[9],
    }


def _get_circulation_rule(cur, site_id, type_doc, type_usager, section=None, fonds_id=None,
                          type_abonnement_id=None) -> dict:
    """Résout la règle la plus précise, dans le même ordre que `services/regles_pret.py` de l'API."""
    cur.execute(
        """
        SELECT id, site_id, type_doc, type_usager,
               duree_pret_jours, duree_prolongation_jours,
               nb_prolongations_max, quota_pret, pret_possible, reservable,
               section, fonds_id, quota_reseau
        FROM regles_circulation
        WHERE (site_id = %s OR site_id IS NULL)
          AND (type_doc = %s OR type_doc IS NULL)
          AND (type_usager = %s OR type_usager IS NULL)
          AND (type_abonnement_id = %s OR type_abonnement_id IS NULL)
          AND (section = %s OR section IS NULL OR section = '')
          AND (fonds_id = %s OR fonds_id IS NULL)
        ORDER BY (site_id IS NOT NULL) DESC,
                 (fonds_id IS NOT NULL) DESC,
                 (section IS NOT NULL AND section <> '') DESC,
                 (type_doc IS NOT NULL) DESC,
                 (type_abonnement_id IS NOT NULL) DESC,
                 (type_usager IS NOT NULL) DESC
        LIMIT 1
        """,
        (site_id, type_doc, type_usager, type_abonnement_id, section, fonds_id)
    )
    row = cur.fetchone()
    if not row:
        return {"nb_prolongations_max": None, "duree_prolongation_jours": 14,
                "pret_possible": True, "reservable": True}
    return {
        "id": row[0],
        "site_id": row[1],
        "type_doc": row[2],
        "type_usager": row[3],
        "duree_pret_jours": row[4],
        "duree_prolongation_jours": row[5],
        "nb_prolongations_max": row[6],
        "quota_pret": row[7],
        "pret_possible": bool(row[8]),
        "reservable": bool(row[9]),
        "section": row[10],
        "fonds_id": row[11],
        "quota_reseau": row[12],
    }


# ── Handlers ──────────────────────────────────────────────────────────────────

def handle_sc_status(p: dict, session: dict) -> str:
    """99 → 98 ACS Status"""
    now = sip_date()
    fixed = (
        "Y"              # online_status
        + "Y"            # checkin_ok
        + "Y"            # checkout_ok
        + "Y"            # acs_renewal_policy
        + "N"            # status_update_ok
        + "Y"            # offline_ok
        + "010"          # timeout_period (10 min)
        + "003"          # retries_allowed
        + now            # date_time_sync
        + "2.00"         # protocol_version
    )
    return "98" + fixed + var(
        AO=INSTITUTION_ID,
        AM=LIBRARY_NAME,
        BX=SUPPORTED_MESSAGES,
        AN=session.get("terminal_location", ""),
    )


def handle_login(p: dict, session: dict) -> str:
    """93 → 94 Login Response.

    CP (terminal location) est résolu vers sites.code si présent ; l'identifiant
    résultant est stocké dans session["site_id"] et sert ensuite de site de prêt
    par défaut pour tous les checkouts de la connexion. Si CP est absent ou
    inconnu, on retombera sur le site d'appartenance de l'exemplaire.
    """
    login_id  = fv(p, "CN")
    password  = fv(p, "CO")
    location  = fv(p, "CP")

    ok = (login_id == ACS_LOGIN and password == ACS_PASSWORD)
    if ok:
        session["authenticated"] = True
        session["terminal_location"] = location
        if location:
            conn = get_conn()
            try:
                cur = conn.cursor()
                site_id = _resolve_site_id(cur, location)
                cur.close()
            finally:
                conn.close()
            if site_id:
                session["site_id"] = site_id
            else:
                logging.warning(
                    f"SIP2 login: CP={location!r} ne correspond à aucun site — "
                    f"les prêts seront attribués au site d'appartenance des exemplaires"
                )

    return "94" + ("1" if ok else "0") + var(AO=INSTITUTION_ID)


def handle_patron_status_request(p: dict, session: dict) -> str:
    """23 → 24 Patron Status Response"""
    patron_id  = fv(p, "AA")
    patron_pwd = fv(p, "AD")
    now        = sip_date()

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_PATRON_SELECT, (patron_id,))
        row = cur.fetchone()
        if not row:
            status = "Y" * 14
            return "24" + status + LANGUAGE_FRENCH + now + var(
                AO=INSTITUTION_ID, AA=patron_id, AE="Inconnu",
                BL="N", CQ="N", AF="Usager introuvable",
            )
        patron = _patron_dict(row)
        pwd_ok = _check_patron_password(patron, patron_pwd)
        status = _patron_status_bits(cur, patron["id"], patron["quota_pret"])
        name = f"{patron['prenom']} {patron['nom']}".strip()
        cur.close()
        return "24" + status + LANGUAGE_FRENCH + now + var(
            AO=INSTITUTION_ID, AA=patron_id, AE=name,
            BL="Y", CQ=("Y" if pwd_ok else "N"),
            BH=CURRENCY_EUR,
            BV=f"{patron['solde']:.2f}",
        )
    finally:
        conn.close()


def handle_patron_information(p: dict, session: dict) -> str:
    """63 → 64 Patron Information Response"""
    # fixed: language(3) + date(18) + summary(10)
    summary    = ff(p, 21, 10)     # 10-char Y/N flags
    patron_id  = fv(p, "AA")
    patron_pwd = fv(p, "AD")
    start_item = int(fv(p, "BP") or "1") - 1   # 0-indexed
    end_item   = int(fv(p, "BQ") or "9999") - 1
    now        = sip_date()

    want_holds        = len(summary) > 0 and summary[0] == "Y"
    want_overdue      = len(summary) > 1 and summary[1] == "Y"
    want_charged      = len(summary) > 2 and summary[2] == "Y"
    want_fines        = len(summary) > 3 and summary[3] == "Y"
    want_recalls      = len(summary) > 4 and summary[4] == "Y"
    want_unavail_holds = len(summary) > 5 and summary[5] == "Y"

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_PATRON_SELECT, (patron_id,))
        row = cur.fetchone()
        if not row:
            return "64" + "Y"*14 + LANGUAGE_FRENCH + now + "0000"*6 + var(
                AO=INSTITUTION_ID, AA=patron_id, AE="Inconnu",
                BL="N", CQ="N", AF="Usager introuvable",
            )
        patron = _patron_dict(row)
        pwd_ok = _check_patron_password(patron, patron_pwd)
        status = _patron_status_bits(cur, patron["id"], patron["quota_pret"])
        name   = f"{patron['prenom']} {patron['nom']}".strip()

        today = date.today()

        # Counts
        cur.execute("SELECT COUNT(*) FROM reservations WHERE usager_id=%s AND statut='disponible'", (patron["id"],))
        hold_count = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM reservations WHERE usager_id=%s AND statut='en_attente'", (patron["id"],))
        unavailable_hold_count = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM prets WHERE usager_id=%s AND statut='en_cours' AND date_retour_prevue<%s",
                    (patron["id"], today))
        overdue_count = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM prets WHERE usager_id=%s AND statut='en_cours'", (patron["id"],))
        charged_count = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM amendes WHERE usager_id=%s AND statut='en_cours'", (patron["id"],))
        fine_count = cur.fetchone()[0]

        # Item lists (paginated)
        extra_fields = {}

        if want_charged:
            cur.execute("""SELECT e.code_barres FROM prets p
                           JOIN exemplaires e ON e.id = p.exemplaire_id
                           WHERE p.usager_id=%s AND p.statut='en_cours'
                           LIMIT 200""", (patron["id"],))
            items = [r[0] for r in cur.fetchall()][start_item:end_item+1]
            for cb in items:
                extra_fields.setdefault("AU", []).append(cb)

        if want_overdue:
            cur.execute("""SELECT e.code_barres FROM prets p
                           JOIN exemplaires e ON e.id = p.exemplaire_id
                           WHERE p.usager_id=%s AND p.statut='en_cours' AND p.date_retour_prevue<%s
                           LIMIT 200""", (patron["id"], today))
            items = [r[0] for r in cur.fetchall()][start_item:end_item+1]
            for cb in items:
                extra_fields.setdefault("AT", []).append(cb)

        if want_holds:
            cur.execute("""SELECT e.code_barres FROM reservations r
                           LEFT JOIN exemplaires e ON e.id = r.exemplaire_id
                           WHERE r.usager_id=%s AND r.statut='disponible'
                           LIMIT 200""", (patron["id"],))
            items = [r[0] or "" for r in cur.fetchall()][start_item:end_item+1]
            for cb in items:
                extra_fields.setdefault("AS", []).append(cb)

        if want_unavail_holds:
            cur.execute("""SELECT e.code_barres FROM reservations r
                           LEFT JOIN exemplaires e ON e.id = r.exemplaire_id
                           WHERE r.usager_id=%s AND r.statut='en_attente'
                           LIMIT 200""", (patron["id"],))
            items = [r[0] or "" for r in cur.fetchall()][start_item:end_item+1]
            for cb in items:
                extra_fields.setdefault("CD", []).append(cb)

        if want_fines:
            cur.execute("""SELECT a.montant FROM amendes a
                           WHERE a.usager_id=%s AND a.statut='en_cours'
                           LIMIT 200""", (patron["id"],))
            items = [f"{float(r[0]):.2f}" for r in cur.fetchall()][start_item:end_item+1]
            for m in items:
                extra_fields.setdefault("AV", []).append(m)

        total_fines = 0.0
        cur.execute("SELECT COALESCE(SUM(montant),0) FROM amendes WHERE usager_id=%s AND statut='en_cours'",
                    (patron["id"],))
        total_fines = float(cur.fetchone()[0])

        home_addr = " ".join(filter(None, [patron["adresse"], patron["cp"], patron["ville"]]))

        fixed = (
            status
            + LANGUAGE_FRENCH
            + now
            + f"{hold_count:04d}"
            + f"{overdue_count:04d}"
            + f"{charged_count:04d}"
            + f"{fine_count:04d}"
            + "0000"   # recall_items_count
            + f"{unavailable_hold_count:04d}"
        )

        v = var(AO=INSTITUTION_ID, AA=patron_id, AE=name,
                BL="Y", CQ=("Y" if pwd_ok else "N"),
                BH=CURRENCY_EUR, BV=f"{total_fines:.2f}",
                BD=(home_addr or None),
                BE=(patron["email"] or None),
                BF=(patron["telephone"] or None),
                BY="0999", BZ="0099", CA=f"{patron['quota_pret']:04d}")

        for cb in extra_fields.get("AS", []):
            v += f"AS{cb}|"
        for cb in extra_fields.get("AT", []):
            v += f"AT{cb}|"
        for cb in extra_fields.get("AU", []):
            v += f"AU{cb}|"
        for m in extra_fields.get("AV", []):
            v += f"AV{m}|"
        for cb in extra_fields.get("CD", []):
            v += f"CD{cb}|"

        cur.close()
        return "64" + fixed + v

    finally:
        conn.close()


def handle_checkout(p: dict, session: dict) -> str:
    """11 → 12 Check Out Response"""
    patron_id = fv(p, "AA")
    item_id   = fv(p, "AB")
    now       = sip_date()

    try:
        conn = get_conn()
        try:
            cur = conn.cursor()

            # Item
            cur.execute(_ITEM_SELECT, (item_id,))
            row = cur.fetchone()
            if not row:
                return _checkout_fail(now, patron_id, item_id, "", "Code-barres inconnu")
            item = _item_dict(row)

            if not item["pret_possible"]:
                return _checkout_fail(now, patron_id, item_id, item["titre"], "Exemplaire non prêtable")
            if item["statut"] not in ("disponible", "reservee") and not _statut_pretable(cur, item["statut"]):
                return _checkout_fail(now, patron_id, item_id, item["titre"],
                                      f"Exemplaire non disponible ({item['statut']})")

            # Patron
            cur.execute(_PATRON_SELECT, (patron_id,))
            row = cur.fetchone()
            if not row:
                return _checkout_fail(now, patron_id, item_id, item["titre"], "Usager introuvable")
            patron = _patron_dict(row)

            # Un exemplaire mis de côté ne sort que pour le lecteur qui l'attend.
            if item["statut"] == "reservee":
                cur.execute("SELECT usager_id FROM reservations WHERE exemplaire_id=%s "
                            "AND statut IN ('disponible','en_transit') ORDER BY date_disponible LIMIT 1",
                            (item["id"],))
                attente = cur.fetchone()
                if attente and attente[0] != patron["id"]:
                    return _checkout_fail(now, patron_id, item_id, item["titre"],
                                          "Exemplaire mis de côté pour un autre lecteur")

            today = date.today()
            if not patron["actif"]:
                return _checkout_fail(now, patron_id, item_id, item["titre"], "Compte inactif")
            # Carte bloquée ou compte suspendu : l'automate refuse comme le guichet.
            motif_fermeture = _motif_carte_fermee(cur, patron["id"])
            if motif_fermeture:
                return _checkout_fail(now, patron_id, item_id, item["titre"], motif_fermeture)
            # L'échéance se lit dans la bibliothèque de l'automate : inscription, puis carte, puis fiche.
            site_automate = session.get("site_id") or item["site_id"]
            cur.execute("SELECT date_expiration FROM usager_inscriptions WHERE usager_id=%s AND site_id=%s", (patron["id"], site_automate))
            inscription = cur.fetchone()
            cur.execute("SELECT date_expiration FROM usager_cartes WHERE usager_id=%s AND site_id=%s AND actif=1 ORDER BY id LIMIT 1",
                        (patron["id"], site_automate))
            carte_du_site = cur.fetchone()
            # La carte expirée a son propre refus, plus loin, avec les droits du réseau.
            echeance = inscription[0] if inscription and inscription[0] else (None if carte_du_site and carte_du_site[0] else patron["date_exp"])
            if echeance and echeance < today:
                return _checkout_fail(now, patron_id, item_id, item["titre"], f"Abonnement expiré le {echeance}")

            # Site du prêt = site déclaré par l'automate (CP du login 93),
            # à défaut site d'appartenance de l'exemplaire.
            site_pret_id = session.get("site_id") or item["site_id"]
            motif_reseau, duree = _droits_reseau(cur, patron, item, site_pret_id, today)
            if motif_reseau:
                return _checkout_fail(now, patron_id, item_id, item["titre"], motif_reseau)
            due = today + timedelta(days=duree)
            cur.execute(
                "INSERT INTO prets (exemplaire_id,usager_id,site_pret_id,date_pret,date_retour_prevue,statut) "
                "VALUES (%s,%s,%s,%s,%s,'en_cours')",
                (item["id"], patron["id"], site_pret_id, today, due)
            )
            cur.execute("UPDATE exemplaires SET statut='pretee' WHERE id=%s", (item["id"],))
            # Le prêt honore la réservation de ce lecteur sur ce titre, celle de cet exemplaire d'abord.
            cur.execute("UPDATE reservations SET statut='honoree' WHERE usager_id=%s AND notice_id=%s "
                        "AND statut IN ('disponible','en_transit','en_attente') "
                        "ORDER BY exemplaire_id=%s DESC, date_resa LIMIT 1",
                        (patron["id"], item["notice_id"], item["id"]))
            conn.commit()
            cur.close()

            return ("12"
                    + "1"   # ok
                    + "N"   # renewal_ok
                    + "U"   # magnetic_media (unknown)
                    + "Y"   # desensitize (yes — let through the gate)
                    + now
                    + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id,
                          AJ=item["titre"], AH=sip_due_date(due))
                    )

        finally:
            conn.close()

    except Exception as e:
        logging.exception(f"handle_checkout failure: {e}")
        return _checkout_fail(now, patron_id, item_id, "", "Erreur interne du serveur")


def _checkout_fail(now: str, patron_id: str, item_id: str, titre: str, msg: str) -> str:
    return ("12"
            + "0"   # ok = false
            + "N"   # renewal_ok
            + "U"   # magnetic_media
            + "N"   # desensitize = no (keep alarm armed)
            + now
            + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id,
                  AJ=(titre or None), AF=msg)
            )


def handle_checkin(p: dict, session: dict) -> str:
    """09 → 10 Check In Response"""
    item_id  = fv(p, "AB")
    location = fv(p, "AP") or fv(p, "AQ")
    now      = sip_date()

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_ITEM_SELECT, (item_id,))
        row = cur.fetchone()
        if not row:
            return _checkin_fail(now, item_id, "Code-barres inconnu")
        item = _item_dict(row)

        cur.execute(
            "SELECT id, usager_id, date_retour_prevue FROM prets "
            "WHERE exemplaire_id=%s AND statut='en_cours' "
            "ORDER BY date_pret DESC LIMIT 1",
            (item["id"],)
        )
        loan = cur.fetchone()
        if not loan:
            # Accept checkin even with no active loan (item may already be back)
            cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s", (item["id"],))
            conn.commit()
            cur.close()
            return ("10" + "1" + "Y" + "U" + "N" + now
                    + var(AO=INSTITUTION_ID, AB=item_id,
                          AQ=(location or item["localisation"] or ""),
                          AJ=item["titre"])
                    )

        pret_id, usager_id, date_retour_prevue = loan
        today = date.today()
        retard = (today - date_retour_prevue).days if date_retour_prevue and today > date_retour_prevue else 0

        cur.execute(
            "UPDATE prets SET statut='rendu', date_retour_effective=%s WHERE id=%s",
            (today, pret_id)
        )
        cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s", (item["id"],))
        conn.commit()

        # Apply overdue sanctions
        if retard > 0:
            _apply_retard(cur, conn, usager_id, pret_id, retard)

        # Check if item has waiting holds (alert needed)
        cur.execute(
            "SELECT id FROM reservations WHERE notice_id=%s AND statut='en_attente' LIMIT 1",
            (item["notice_id"],)
        )
        alert = "Y" if cur.fetchone() else "N"

        cur.close()
        return ("10"
                + "1"   # ok
                + "Y"   # resensitize (re-arm alarm)
                + "U"   # magnetic_media
                + alert # alert (hold waiting)
                + now
                + var(AO=INSTITUTION_ID, AB=item_id,
                      AQ=(location or item["localisation"] or ""),
                      AJ=item["titre"])
                )
    finally:
        conn.close()


def _checkin_fail(now: str, item_id: str, msg: str) -> str:
    return ("10" + "0" + "N" + "U" + "N" + now
            + var(AO=INSTITUTION_ID, AB=item_id, AF=msg))


def _apply_retard(cur, conn, usager_id: int, pret_id: int, jours: int) -> None:
    cur.execute("""SELECT ta.mode_retard, ta.tarif_retard_jour,
                          ta.retard_amende_max, ta.suspension_jours_par_jour
                   FROM usagers u
                   LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id
                   WHERE u.id = %s""", (usager_id,))
    row = cur.fetchone()
    if not row or not row[0] or row[0] == "aucun":
        return
    mode, tarif, amende_max, susp_ratio = row
    if mode in ("amende", "amende_et_suspension"):
        montant = min(round(jours * float(tarif or 0), 2), float(amende_max or 0))
        if montant > 0:
            cur.execute(
                "INSERT INTO amendes (usager_id,pret_id,jours_retard,montant,statut) VALUES (%s,%s,%s,%s,'en_cours')",
                (usager_id, pret_id, jours, montant)
            )
            cur.execute("UPDATE usagers SET solde_portefeuille=solde_portefeuille-%s WHERE id=%s",
                        (montant, usager_id))
    if mode in ("suspension", "amende_et_suspension"):
        susp_jours = max(1, min(jours * int(susp_ratio or 1), 365))
        date_fin = date.today() + timedelta(days=susp_jours)
        cur.execute(
            "INSERT INTO suspensions (usager_id,pret_id,date_debut,date_fin,motif) VALUES (%s,%s,%s,%s,%s)",
            (usager_id, pret_id, date.today(), date_fin, f"Retard {jours}j (SIP2)")
        )
    conn.commit()


def handle_renew(p: dict, session: dict) -> str:
    """29 → 30 Renew Response"""
    patron_id = fv(p, "AA")
    item_id   = fv(p, "AB")
    now       = sip_date()

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_ITEM_SELECT, (item_id,))
        row = cur.fetchone()
        if not row:
            return "30" + "0" + "N" + "U" + "N" + now + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id, AF="Code-barres inconnu")
        item = _item_dict(row)

        cur.execute(_PATRON_SELECT, (patron_id,))
        row = cur.fetchone()
        if not row:
            return "30" + "0" + "N" + "U" + "N" + now + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id, AJ=item["titre"], AF="Usager introuvable")
        patron = _patron_dict(row)
        if not _check_patron_password(patron, fv(p, "AD")):
            return ("30" + "0" + "N" + "U" + "N" + now
                    + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id, AJ=item["titre"], AF="Mot de passe incorrect"))
        motif_fermeture = _motif_carte_fermee(cur, patron["id"])
        if motif_fermeture:
            return ("30" + "0" + "N" + "U" + "N" + now
                    + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id, AJ=item["titre"], AF=motif_fermeture))

        cur.execute(
            "SELECT id, date_retour_prevue, COALESCE(nb_prolongations,0), site_pret_id "
            "FROM prets WHERE exemplaire_id=%s AND usager_id=%s AND statut='en_cours' "
            "ORDER BY date_pret DESC LIMIT 1",
            (item["id"], patron["id"])
        )
        loan = cur.fetchone()
        if not loan:
            return "30" + "0" + "N" + "U" + "N" + now + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id, AJ=item["titre"], AF="Aucun prêt en cours pour cet exemplaire")

        pret_id, date_prevue, nb_prolong, site_pret_id = loan

        max_prolong, duree = _droits_de_prolongation(cur, patron, item["id"], item["type_doc"], site_pret_id)
        if max_prolong is not None and nb_prolong >= max_prolong:
            return ("30" + "0" + "N" + "U" + "N" + now
                    + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id, AJ=item["titre"],
                          AF=f"Nombre maximum de prolongations atteint ({max_prolong})"))

        cur.execute(
            "SELECT COUNT(*) FROM reservations WHERE exemplaire_id=%s AND statut='en_attente'",
            (item["id"],)
        )
        if cur.fetchone()[0] > 0:
            return ("30" + "0" + "N" + "U" + "N" + now
                    + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id, AJ=item["titre"],
                          AF="Document réservé par un autre usager"))

        today = date.today()
        base = date_prevue if date_prevue else today
        new_due = base + timedelta(days=duree)
        cur.execute(
            "UPDATE prets SET date_retour_prevue=%s, nb_prolongations=nb_prolongations+1 WHERE id=%s",
            (new_due, pret_id)
        )
        conn.commit()
        cur.close()

        return ("30"
                + "1"   # ok
                + "Y"   # renewal_ok
                + "U"   # magnetic_media
                + "Y"   # desensitize
                + now
                + var(AO=INSTITUTION_ID, AA=patron_id, AB=item_id,
                      AJ=item["titre"], AH=sip_due_date(new_due))
                )
    finally:
        conn.close()


def handle_renew_all(p: dict, session: dict) -> str:
    """65 → 66 Renew All Response"""
    patron_id  = fv(p, "AA")
    patron_pwd = fv(p, "AD")
    now        = sip_date()

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_PATRON_SELECT, (patron_id,))
        row = cur.fetchone()
        if not row:
            return "66" + "0" + "0000" + "0000" + now + var(AO=INSTITUTION_ID, AF="Usager introuvable")
        patron = _patron_dict(row)
        if not _check_patron_password(patron, patron_pwd):
            return "66" + "0" + "0000" + "0000" + now + var(AO=INSTITUTION_ID, AF="Mot de passe incorrect")
        motif_fermeture = _motif_carte_fermee(cur, patron["id"])
        if motif_fermeture:
            return "66" + "0" + "0000" + "0000" + now + var(AO=INSTITUTION_ID, AF=motif_fermeture)

        today = date.today()
        cur.execute(
            "SELECT p.id, e.code_barres, p.date_retour_prevue, "
            "       COALESCE(p.nb_prolongations,0), p.site_pret_id, "
            "       e.id, COALESCE(e.type_doc, n.type_doc) "
            "FROM prets p "
            "JOIN exemplaires e ON e.id = p.exemplaire_id "
            "LEFT JOIN notices n ON n.id = e.notice_id "
            "WHERE p.usager_id=%s AND p.statut='en_cours'",
            (patron["id"],)
        )
        loans = cur.fetchall()
        renewed, unrenewed = [], []
        for pret_id, cb, date_prevue, nb_prolong, site_pret_id, exemplaire_id, type_doc in loans:
            max_prolong, duree = _droits_de_prolongation(cur, patron, exemplaire_id, type_doc, site_pret_id)
            if max_prolong is not None and nb_prolong >= max_prolong:
                unrenewed.append(cb)
                continue
            cur.execute(
                "SELECT COUNT(*) FROM reservations WHERE exemplaire_id=%s AND statut='en_attente'",
                (exemplaire_id,)
            )
            if cur.fetchone()[0] > 0:
                unrenewed.append(cb)
                continue
            base = date_prevue if date_prevue else today
            new_due = base + timedelta(days=duree)
            try:
                cur.execute(
                    "UPDATE prets SET date_retour_prevue=%s, nb_prolongations=nb_prolongations+1 WHERE id=%s",
                    (new_due, pret_id)
                )
                renewed.append(cb)
            except Exception:
                unrenewed.append(cb)
        conn.commit()
        cur.close()

        v = var(AO=INSTITUTION_ID)
        for cb in renewed:
            v += f"BM{cb}|"
        for cb in unrenewed:
            v += f"BN{cb}|"

        return ("66"
                + "1"
                + f"{len(renewed):04d}"
                + f"{len(unrenewed):04d}"
                + now + v
                )
    finally:
        conn.close()


def handle_hold(p: dict, session: dict) -> str:
    """15 → 16 Hold Response"""
    # hold_mode: + (add), - (delete), ? (query)
    hold_mode  = ff(p, 0, 1)
    patron_id  = fv(p, "AA")
    item_id    = fv(p, "AB")
    pickup_loc = fv(p, "BS")
    expire_str = fv(p, "BW")
    now        = sip_date()

    exp_date: Optional[date] = None
    if expire_str:
        try:
            exp_date = datetime.strptime(expire_str[:8], "%Y%m%d").date()
        except ValueError:
            pass

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_PATRON_SELECT, (patron_id,))
        row = cur.fetchone()
        if not row:
            return "16" + "0" + "N" + now + var(AO=INSTITUTION_ID, AA=patron_id, AF="Usager introuvable")
        patron = _patron_dict(row)

        item = None
        notice_id = None
        if item_id:
            cur.execute(_ITEM_SELECT, (item_id,))
            row = cur.fetchone()
            if row:
                item = _item_dict(row)
                notice_id = item["notice_id"]

        if hold_mode in ("+", ""):
            cur.execute(
                "INSERT INTO reservations (usager_id,notice_id,exemplaire_id,date_expiration,pickup_location,statut) "
                "VALUES (%s,%s,%s,%s,%s,'en_attente')",
                (patron["id"], notice_id, item["id"] if item else None, exp_date, pickup_loc or None)
            )
            conn.commit()
            queue_pos = cur.lastrowid
            titre = item["titre"] if item else ""
            return ("16" + "1" + "N" + now
                    + var(AO=INSTITUTION_ID, AA=patron_id,
                          AB=(item_id or None), AJ=(titre or None),
                          BW=(str(exp_date) if exp_date else None),
                          BR=str(queue_pos), BS=(pickup_loc or None))
                    )

        elif hold_mode == "-":
            if item:
                cur.execute(
                    "UPDATE reservations SET statut='annulee' WHERE usager_id=%s AND exemplaire_id=%s AND statut='en_attente'",
                    (patron["id"], item["id"])
                )
            else:
                cur.execute(
                    "UPDATE reservations SET statut='annulee' WHERE usager_id=%s AND statut='en_attente'",
                    (patron["id"],)
                )
            conn.commit()
            return "16" + "1" + "N" + now + var(AO=INSTITUTION_ID, AA=patron_id, AB=(item_id or None))

        else:  # ? query
            cur.execute(
                "SELECT r.id, r.statut, r.date_expiration, r.position_queue FROM reservations r "
                "WHERE r.usager_id=%s AND r.statut IN ('en_attente','disponible') LIMIT 1",
                (patron["id"],)
            )
            res = cur.fetchone()
            if res:
                avail = "Y" if res[1] == "disponible" else "N"
                return "16" + "1" + avail + now + var(AO=INSTITUTION_ID, AA=patron_id, AB=(item_id or None), BR=str(res[3] or 1))
            return "16" + "0" + "N" + now + var(AO=INSTITUTION_ID, AA=patron_id, AF="Aucune réservation")

    finally:
        conn.close()


def handle_item_information(p: dict, session: dict) -> str:
    """17 → 18 Item Information Response"""
    item_id = fv(p, "AB")
    now     = sip_date()

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_ITEM_SELECT, (item_id,))
        row = cur.fetchone()
        if not row:
            return ("18" + "00" + "01" + "01" + now
                    + var(AO=INSTITUTION_ID, AB=item_id, AJ="Inconnu", AF="Code-barres inconnu"))
        item = _item_dict(row)

        circ_status = STATUT_TO_CIRC.get(item["statut"], "00")
        security    = "02"   # Tattle-Tape / RFID
        fee_type    = "01"   # Other

        due_date = None
        if item["statut"] == "pretee":
            cur.execute(
                "SELECT date_retour_prevue FROM prets WHERE exemplaire_id=%s AND statut='en_cours' ORDER BY date_pret DESC LIMIT 1",
                (item["id"],)
            )
            r = cur.fetchone()
            due_date = r[0] if r else None

        cur.close()
        return ("18"
                + circ_status
                + security
                + fee_type
                + now
                + var(AO=INSTITUTION_ID, AB=item_id, AJ=item["titre"],
                      AH=(sip_due_date(due_date) if due_date else None),
                      AQ=item["localisation"],
                      AP=item["localisation"],
                      CK="001")   # media type = other
                )
    finally:
        conn.close()


def handle_item_status_update(p: dict, session: dict) -> str:
    """19 → 20 Item Status Update Response"""
    item_id    = fv(p, "AB")
    properties = fv(p, "CH")
    now        = sip_date()

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_ITEM_SELECT, (item_id,))
        row = cur.fetchone()
        if not row:
            return "20" + "0" + now + var(AO=INSTITUTION_ID, AB=item_id, AF="Code-barres inconnu")
        item = _item_dict(row)

        # Store properties in note field if provided
        if properties:
            cur.execute("UPDATE exemplaires SET note=%s WHERE id=%s", (properties, item["id"]))
            conn.commit()
        cur.close()

        return ("20" + "1" + now
                + var(AO=INSTITUTION_ID, AB=item_id, AJ=item["titre"],
                      CH=(properties or None))
                )
    finally:
        conn.close()


def handle_block_patron(p: dict, session: dict) -> str:
    """01 → 24 Patron Status Response (same as patron status)"""
    patron_id     = fv(p, "AA")
    blocked_msg   = fv(p, "AL")
    now           = sip_date()

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_PATRON_SELECT, (patron_id,))
        row = cur.fetchone()
        if not row:
            return "24" + "Y"*14 + LANGUAGE_FRENCH + now + var(
                AO=INSTITUTION_ID, AA=patron_id, AE="Inconnu", BL="N", CQ="N")
        patron = _patron_dict(row)

        # Create a suspension with the blocked card message
        date_fin = date.today() + timedelta(days=365)
        cur.execute(
            "INSERT INTO suspensions (usager_id, date_debut, date_fin, motif) VALUES (%s,%s,%s,%s)",
            (patron["id"], date.today(), date_fin, blocked_msg or "Carte bloquée (SIP2)")
        )
        conn.commit()

        status = _patron_status_bits(cur, patron["id"], patron["quota_pret"])
        name = f"{patron['prenom']} {patron['nom']}".strip()
        cur.close()
        return "24" + status + LANGUAGE_FRENCH + now + var(
            AO=INSTITUTION_ID, AA=patron_id, AE=name, BL="Y", CQ="Y",
            AF=(blocked_msg or None))
    finally:
        conn.close()


def handle_patron_enable(p: dict, session: dict) -> str:
    """25 → 26 Patron Enable Response"""
    patron_id  = fv(p, "AA")
    patron_pwd = fv(p, "AD")
    now        = sip_date()

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_PATRON_SELECT, (patron_id,))
        row = cur.fetchone()
        if not row:
            return "26" + "Y"*14 + LANGUAGE_FRENCH + now + var(
                AO=INSTITUTION_ID, AA=patron_id, AE="Inconnu", BL="N", CQ="N",
                AF="Usager introuvable")
        patron = _patron_dict(row)
        pwd_ok = _check_patron_password(patron, patron_pwd)

        if pwd_ok:
            # Lift any active suspensions
            cur.execute(
                "UPDATE suspensions SET levee=1 WHERE usager_id=%s AND levee=0",
                (patron["id"],)
            )
            # Reactivate account
            cur.execute("UPDATE usagers SET actif=1 WHERE id=%s", (patron["id"],))
            conn.commit()

        status = _patron_status_bits(cur, patron["id"], patron["quota_pret"])
        name = f"{patron['prenom']} {patron['nom']}".strip()
        cur.close()
        return "26" + status + LANGUAGE_FRENCH + now + var(
            AO=INSTITUTION_ID, AA=patron_id, AE=name,
            BL="Y", CQ=("Y" if pwd_ok else "N"),
            AF=(None if pwd_ok else "Mot de passe incorrect"))
    finally:
        conn.close()


def handle_end_session(p: dict, session: dict) -> str:
    """35 → 36 End Session Response"""
    patron_id = fv(p, "AA")
    now = sip_date()
    return "36" + "Y" + now + var(AO=INSTITUTION_ID, AA=patron_id)


def handle_fee_paid(p: dict, session: dict) -> str:
    """37 → 38 Fee Paid Response"""
    patron_id   = fv(p, "AA")
    fee_amount  = fv(p, "BV")
    txn_id      = fv(p, "BK")
    now         = sip_date()

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_PATRON_SELECT, (patron_id,))
        row = cur.fetchone()
        if not row:
            return "38" + "0" + now + var(AO=INSTITUTION_ID, AA=patron_id, AF="Usager introuvable")
        patron = _patron_dict(row)

        try:
            amount = float(fee_amount)
        except (ValueError, TypeError):
            amount = 0.0

        if amount > 0:
            # Credit the wallet (payment received)
            cur.execute(
                "UPDATE usagers SET solde_portefeuille=solde_portefeuille+%s WHERE id=%s",
                (amount, patron["id"])
            )
            # Mark oldest unpaid fines as paid up to the amount
            cur.execute(
                "SELECT id, montant FROM amendes WHERE usager_id=%s AND statut='en_cours' ORDER BY created_at",
                (patron["id"],)
            )
            remaining = amount
            for amende_id, montant_amende in cur.fetchall():
                if remaining <= 0:
                    break
                montant_amende = float(montant_amende)
                if remaining >= montant_amende:
                    cur.execute("UPDATE amendes SET statut='payee' WHERE id=%s", (amende_id,))
                    remaining -= montant_amende
                else:
                    cur.execute("UPDATE amendes SET montant=montant-%s WHERE id=%s", (remaining, amende_id))
                    remaining = 0
            conn.commit()

        cur.close()
        return "38" + "1" + now + var(AO=INSTITUTION_ID, AA=patron_id, BK=(txn_id or None))

    finally:
        conn.close()


# ── Dispatch ──────────────────────────────────────────────────────────────────

_HANDLERS = {
    "99": handle_sc_status,
    "93": handle_login,
    "23": handle_patron_status_request,
    "63": handle_patron_information,
    "11": handle_checkout,
    "09": handle_checkin,
    "29": handle_renew,
    "65": handle_renew_all,
    "15": handle_hold,
    "17": handle_item_information,
    "19": handle_item_status_update,
    "01": handle_block_patron,
    "25": handle_patron_enable,
    "35": handle_end_session,
    "37": handle_fee_paid,
}


def dispatch(parsed: dict, session: dict) -> str:
    code = parsed["code"]
    handler = _HANDLERS.get(code)
    if handler is None:
        logging.warning(f"SIP2: unhandled command {code!r}")
        return ""
    try:
        return handler(parsed, session)
    except Exception as e:
        logging.exception(f"SIP2 handler error for command {code}: {e}")
        return ""
