"""Fiche lecteur paramétrable : champs du socle réglables et champs ajoutés par l'établissement.

Les champs portés par la table des lecteurs restent des colonnes : l'administrateur règle s'ils
sont obligatoires, présents et dans quel ordre. Les champs ajoutés vivent à part, avec leur
genre et, pour une liste fermée, leurs valeurs permises. Le serveur contrôle ce que l'écran
demande : un appel direct à l'API obéit aux mêmes règles.
"""
from __future__ import annotations

import json
import re
from datetime import date

from fastapi import HTTPException

GENRES = ("texte", "nombre", "date", "liste", "case")
ONGLETS = ("identite", "adresse", "abonnement", "famille", "notes")
_FORMAT_CODE = re.compile(r"^[a-z][a-z0-9_]{1,58}$")


def _lignes(cur):
    colonnes = [d[0] for d in cur.description]
    return [l if isinstance(l, dict) else dict(zip(colonnes, l)) for l in cur.fetchall()]


def lister(cur, actifs_seulement: bool = False) -> list:
    filtre = "WHERE actif=1" if actifs_seulement else ""
    cur.execute("SELECT id, code, libelle, genre, valeurs, obligatoire, visible, onglet, position, systeme, actif "
                f"FROM usager_champs {filtre} ORDER BY onglet, position, id")
    sortie = []
    for ligne in _lignes(cur):
        ligne["valeurs"] = json.loads(ligne["valeurs"]) if ligne.get("valeurs") else []
        for cle in ("obligatoire", "visible", "systeme", "actif"):
            ligne[cle] = bool(ligne[cle])
        sortie.append(ligne)
    return sortie


def code_valide(code: str) -> bool:
    return bool(_FORMAT_CODE.match(code or ""))


def _valeur_valide(champ: dict, valeur) -> str | None:
    """Rend le motif de refus d'une valeur, ou None."""
    genre, texte = champ["genre"], str(valeur)
    if genre == "nombre" and not re.fullmatch(r"-?\d+(?:[.,]\d+)?", texte):
        return f"{champ['libelle']} : un nombre est attendu"
    if genre == "date":
        try:
            date.fromisoformat(texte[:10])
        except ValueError:
            return f"{champ['libelle']} : une date est attendue"
    if genre == "liste" and texte not in (champ.get("valeurs") or []):
        return f"{champ['libelle']} : valeur hors de la liste"
    return None


def controler(cur, fiche: dict) -> None:
    """Refuse une fiche à laquelle manque un champ obligatoire ou dont une valeur est hors règle."""
    collectivite = fiche.get("type_usager") == "collectivite"
    manquants = []
    for champ in lister(cur, actifs_seulement=True):
        if champ["systeme"]:
            # Une collectivité n'a ni date de naissance ni sexe : ces champs ne s'imposent qu'aux personnes.
            if champ["obligatoire"] and champ["visible"] and not fiche.get(champ["code"]):
                if not (collectivite and champ["code"] in ("date_naissance", "sexe", "csp")):
                    manquants.append(champ["libelle"])
            continue
        valeur = (fiche.get("champs") or {}).get(champ["code"])
        if valeur in (None, "", False):
            if champ["obligatoire"] and champ["visible"]:
                manquants.append(champ["libelle"])
            continue
        motif = _valeur_valide(champ, valeur)
        if motif:
            raise HTTPException(422, motif)
    if manquants:
        raise HTTPException(422, "Champs obligatoires à renseigner : " + ", ".join(manquants))


def enregistrer_valeurs(cur, usager_id: int, valeurs: dict | None) -> None:
    if not valeurs:
        return
    champs = {c["code"]: c for c in lister(cur, actifs_seulement=True) if not c["systeme"]}
    for code, valeur in valeurs.items():
        champ = champs.get(code)
        if not champ:
            continue
        if valeur in (None, ""):
            cur.execute("DELETE FROM usager_champs_valeurs WHERE usager_id=%s AND champ_id=%s", (usager_id, champ["id"]))
        else:
            cur.execute("INSERT INTO usager_champs_valeurs (usager_id, champ_id, valeur) VALUES (%s,%s,%s) "
                        "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (usager_id, champ["id"], str(valeur)))


def valeurs(cur, usager_id: int) -> dict:
    cur.execute("SELECT c.code, v.valeur FROM usager_champs_valeurs v JOIN usager_champs c ON c.id=v.champ_id "
                "WHERE v.usager_id=%s", (usager_id,))
    return {l["code"]: l["valeur"] for l in _lignes(cur)}


# ── Comptes inactifs ─────────────────────────────────────────────────────────

SQL_INACTIFS = """
    SELECT u.id, u.numero, u.nom, u.prenom, u.date_expiration,
           (SELECT MAX(p.date_pret) FROM prets p WHERE p.usager_id=u.id) AS dernier_pret
    FROM usagers u
    WHERE u.anonymise_le IS NULL AND u.fusionne_dans_id IS NULL
      AND COALESCE(u.date_expiration, DATE(u.created_at)) < DATE_SUB(CURDATE(), INTERVAL %(mois)s MONTH)
      AND NOT EXISTS (SELECT 1 FROM usager_inscriptions i WHERE i.usager_id=u.id
                      AND i.date_expiration >= DATE_SUB(CURDATE(), INTERVAL %(mois)s MONTH))
      AND NOT EXISTS (SELECT 1 FROM usager_cartes c WHERE c.usager_id=u.id AND c.actif=1
                      AND c.date_expiration >= DATE_SUB(CURDATE(), INTERVAL %(mois)s MONTH))
      AND NOT EXISTS (SELECT 1 FROM prets p WHERE p.usager_id=u.id
                      AND (p.statut='en_cours' OR p.date_pret >= DATE_SUB(CURDATE(), INTERVAL %(mois)s MONTH)))
      AND NOT EXISTS (SELECT 1 FROM reservations r WHERE r.usager_id=u.id
                      AND r.statut IN ('en_attente','disponible','en_transit','suspendue'))
      AND NOT EXISTS (SELECT 1 FROM amendes a WHERE a.usager_id=u.id AND a.statut='en_cours')
      AND NOT EXISTS (SELECT 1 FROM usagers f WHERE f.compte_maitre_id=u.id AND f.actif=1)
"""

# Ces lignes nomment le lecteur ou parlent de lui : l'anonymisation les retire.
_TABLES_PERSONNELLES = ("usager_champs_valeurs", "usager_marqueurs", "usager_messages_circulation", "usager_responsables",
                        "usager_cartes", "usager_inscriptions", "usager_avis", "usager_listes", "usager_alertes",
                        "usager_preferences", "usager_suggestions", "notification_courriers", "mailing_destinataires")


def inactifs(conn, mois: int, limite: int = 200, sites=None) -> list:
    from services import perimetre
    filtre, complement = perimetre.clause_usagers(sites)
    cur = conn.cursor(dictionary=True)
    # La clause de périmètre emploie des paramètres positionnels : on la résout d'abord.
    sql = SQL_INACTIFS.replace("%(mois)s", str(int(mois)))
    cur.execute(f"{sql} AND {filtre} ORDER BY u.id LIMIT {int(limite)}", complement)
    lignes = [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in cur.fetchall()]
    cur.close()
    return lignes


def anonymiser(conn, usager_id: int) -> None:
    """Efface l'identité d'un compte inactif. Les statistiques gardent la caractérisation des prêts."""
    cur = conn.cursor()
    for table in _TABLES_PERSONNELLES:
        cur.execute("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s", (table,))
        if not cur.fetchone()[0]:
            continue
        cur.execute(f"DELETE FROM `{table}` WHERE usager_id=%s", (usager_id,))
    cur.execute("DELETE FROM usager_responsables WHERE responsable_id=%s", (usager_id,))
    cur.execute("UPDATE prets SET usager_id=NULL WHERE usager_id=%s AND statut<>'en_cours'", (usager_id,))
    cur.execute("UPDATE circulation_log SET usager_id=NULL, usager_nom='[anonymise]', anonymise=1 WHERE usager_id=%s", (usager_id,))
    cur.execute("DELETE FROM notification_log WHERE usager_id=%s", (usager_id,))
    cur.execute("""UPDATE usagers SET nom='Compte anonymisé', prenom=NULL, raison_sociale=NULL, date_naissance=NULL, email=NULL,
                   telephone=NULL, adresse=NULL, complement=NULL, note=NULL, sip2_pin=NULL, sexe=NULL, csp=NULL,
                   numero=CONCAT('ANON-', id), actif=0, compte_maitre_id=NULL, anonymise_le=NOW() WHERE id=%s""", (usager_id,))
    conn.commit()
    cur.close()


def purger_inactifs(conn) -> dict:
    """Tâche de nuit. Le délai se règle à l'écran ; zéro la laisse éteinte."""
    from services.guichet_lecteur import reglage
    cur = conn.cursor()
    mois = int(reglage(cur, "rgpd_purge_inactifs_mois", "0") or 0)
    cur.close()
    if mois <= 0:
        return {"actif": False, "anonymises": 0}
    lignes = inactifs(conn, mois, limite=1000)
    for ligne in lignes:
        anonymiser(conn, ligne["id"])
    return {"actif": True, "anonymises": len(lignes)}
