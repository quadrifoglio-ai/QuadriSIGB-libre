"""Ce que le guichet doit savoir d'un lecteur et d'un document, au moment du geste.

Blocage de la carte, échéance valable dans cette bibliothèque, alertes à montrer, document
déjà emprunté : le prêt, le retour, les réservations et le mode de secours lisent ici les
mêmes réponses.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional


def _lignes(cur):
    colonnes = [d[0] for d in cur.description]
    return [l if isinstance(l, dict) else dict(zip(colonnes, l)) for l in cur.fetchall()]


def reglage(cur, cle: str, defaut: str = "") -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    valeur = (ligne["valeur"] if isinstance(ligne, dict) else ligne[0]) if ligne else None
    return valeur if valeur not in (None, "") else defaut


def motif_blocage(cur, usager_id: int) -> Optional[str]:
    """Une carte bloquée interdit le prêt et la réservation. Le retour reste permis."""
    cur.execute("SELECT type_marqueur, message FROM usager_marqueurs WHERE usager_id=%s AND bloquant=1 "
                "ORDER BY created_at DESC LIMIT 1", (usager_id,))
    lignes = _lignes(cur)
    if not lignes:
        return None
    precision = lignes[0].get("message")
    return "Carte bloquée" + (f" : {precision}" if precision else "")


def motif_prolongation_refusee(cur, usager_id: int) -> Optional[str]:
    """Carte bloquée ou compte suspendu : la prolongation se refuse partout, guichet, lot et portail."""
    motif = motif_blocage(cur, usager_id)
    if motif:
        return motif
    cur.execute("SELECT date_fin FROM suspensions WHERE usager_id=%s AND levee=0 "
                "AND (date_fin IS NULL OR date_fin>=%s) ORDER BY date_fin DESC LIMIT 1", (usager_id, date.today()))
    lignes = _lignes(cur)
    if lignes:
        return f"Compte suspendu jusqu'au {lignes[0]['date_fin']}" if lignes[0]["date_fin"] else "Compte suspendu"
    return None


def echeance_du_site(cur, usager_id: int, site_id: Optional[int]) -> dict:
    """Date de validité du lecteur dans cette bibliothèque.

    L'inscription du site prime, puis la carte de ce site, puis la fiche. Deux échéances
    peuvent ainsi courir pour un même lecteur : celle de chaque lieu où il s'est inscrit.
    """
    if site_id:
        cur.execute("SELECT i.date_expiration AS fin, s.nom AS site FROM usager_inscriptions i "
                    "LEFT JOIN sites s ON s.id=i.site_id WHERE i.usager_id=%s AND i.site_id=%s", (usager_id, site_id))
        lignes = _lignes(cur)
        if lignes and lignes[0]["fin"]:
            return {"echeance": lignes[0]["fin"], "source": "inscription", "site": lignes[0]["site"]}
        cur.execute("SELECT c.date_expiration AS fin, s.nom AS site FROM usager_cartes c LEFT JOIN sites s ON s.id=c.site_id "
                    "WHERE c.usager_id=%s AND c.site_id=%s AND c.actif=1 ORDER BY c.id LIMIT 1", (usager_id, site_id))
        lignes = _lignes(cur)
        if lignes and lignes[0]["fin"]:
            return {"echeance": lignes[0]["fin"], "source": "carte", "site": lignes[0]["site"]}
    cur.execute("SELECT date_expiration AS fin FROM usagers WHERE id=%s", (usager_id,))
    lignes = _lignes(cur)
    return {"echeance": lignes[0]["fin"] if lignes else None, "source": "fiche", "site": None}


def motif_echeance(cur, usager_id: int, site_id: Optional[int], aujourd_hui: Optional[date] = None) -> Optional[str]:
    jour = aujourd_hui or date.today()
    info = echeance_du_site(cur, usager_id, site_id)
    fin = info["echeance"]
    if not fin or fin >= jour:
        return None
    if info["source"] == "inscription":
        return f"Inscription à {info['site'] or 'cette bibliothèque'} expirée depuis le {fin}"
    if info["source"] == "carte":
        return f"Carte de cette bibliothèque expirée depuis le {fin}"
    return f"Abonnement expiré depuis le {fin}"


def alerte_renouvellement(cur, usager_id: int, site_id: Optional[int]) -> dict:
    """Résumé de l'échéance pour l'écran de prêt, avec le signal à l'approche du terme."""
    info = echeance_du_site(cur, usager_id, site_id)
    fin = info["echeance"]
    delai = int(reglage(cur, "usager_alerte_renouvellement_jours", "30") or 0)
    jours = (fin - date.today()).days if fin else None
    return {
        "echeance": str(fin) if fin else None,
        "source": info["source"],
        "site": info["site"],
        "jours_restants": jours,
        "expire": jours is not None and jours < 0,
        "a_renouveler": jours is not None and 0 <= jours <= delai,
        "delai_alerte": delai,
    }


def alertes_lecteur(cur, usager_id: int, site_id: Optional[int] = None) -> dict:
    """Marqueurs, messages et échéance : ce que l'agent doit voir à l'ouverture d'un dossier."""
    cur.execute("SELECT id, type_marqueur, message, bloquant FROM usager_marqueurs WHERE usager_id=%s "
                "ORDER BY created_at DESC", (usager_id,))
    marqueurs = _lignes(cur)
    cur.execute("SELECT id, message FROM usager_messages_circulation WHERE usager_id=%s ORDER BY created_at DESC", (usager_id,))
    messages = _lignes(cur)
    cur.execute("SELECT COUNT(*) AS n FROM prets WHERE usager_id=%s AND statut='en_cours' AND date_retour_prevue<CURDATE()", (usager_id,))
    retards = _lignes(cur)[0]["n"]
    cur.execute("SELECT COUNT(*) AS n FROM reservations WHERE usager_id=%s AND statut='disponible'", (usager_id,))
    disponibles = _lignes(cur)[0]["n"]
    return {"marqueurs": marqueurs, "messages": messages, "retards": int(retards or 0),
            "reservations_disponibles": int(disponibles or 0),
            "renouvellement": alerte_renouvellement(cur, usager_id, site_id),
            "bloque": any(m["bloquant"] for m in marqueurs)}


def deja_emprunte(cur, usager_id: int, notice_id: int, pret_exclu: Optional[int] = None) -> Optional[dict]:
    """Ce lecteur a-t-il déjà emprunté ce titre ? Seulement s'il a choisi de garder son historique.

    Le réglage général ouvre la fonction, et le consentement du lecteur l'autorise : sans lui,
    le lien entre le prêt rendu et le lecteur est effacé, et rien ne doit le reconstituer.
    """
    if reglage(cur, "alerte_deja_emprunte", "false") != "true":
        return None
    cur.execute("SELECT opt_suggestions AS consentement FROM usagers WHERE id=%s", (usager_id,))
    lignes = _lignes(cur)
    if not lignes or not lignes[0]["consentement"]:
        return None
    cur.execute("SELECT p.id, p.date_pret, p.date_retour_effective FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id "
                "WHERE p.usager_id=%s AND e.notice_id=%s AND p.statut='rendu' AND p.id<>%s "
                "ORDER BY p.date_pret DESC LIMIT 1", (usager_id, notice_id, pret_exclu or 0))
    lignes = _lignes(cur)
    if not lignes:
        return None
    return {"date_pret": str(lignes[0]["date_pret"]),
            "date_retour": str(lignes[0]["date_retour_effective"]) if lignes[0]["date_retour_effective"] else None}


def duree_de_secours(cur, usager_id, exemplaire_id, site_id) -> int:
    """Durée d'un prêt enregistré en panne : la règle applicable, sinon le réglage du réseau."""
    from services import regles_pret, cartes_lecteur
    cur.execute("SELECT e.type_doc, e.section, e.fonds_id, e.depot_duree_pret_jours, e.depot_site_id, ta.type_usager, "
                "ta.duree_pret_jours FROM exemplaires e, usagers u LEFT JOIN types_abonnement ta ON ta.id=u.type_abonnement_id "
                "WHERE e.id=%s AND u.id=%s", (exemplaire_id, usager_id))
    lignes = _lignes(cur)
    if lignes:
        d = lignes[0]
        if d["depot_site_id"] == site_id and d["depot_duree_pret_jours"]:
            return int(d["depot_duree_pret_jours"])
        abonnement = cartes_lecteur.abonnement_applicable(cur, usager_id, site_id)
        regle = regles_pret.resoudre(cur, site_id, d["type_doc"], d["type_usager"], section=d["section"],
                                     fonds_id=d["fonds_id"], type_abonnement_id=abonnement)
        if regle and regle.get("duree_pret_jours"):
            return int(regle["duree_pret_jours"])
        if d["duree_pret_jours"]:
            return int(d["duree_pret_jours"])
    return int(reglage(cur, "circulation_secours_duree_jours", "21") or 21)


def retour_prevu_secours(date_pret: date, duree: int) -> date:
    return date_pret + timedelta(days=duree)
