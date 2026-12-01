"""Priorités des réservations : l'ordre chronologique, corrigé par des règles réglables.

Sans règle active, la file reste strictement chronologique. Chaque règle ajoute un poids à
une réservation selon le type du document, le statut de l'exemplaire rendu, la bibliothèque
du lecteur, son abonnement, ou le fait qu'il retire là où le document se trouve. À poids égal,
la date départage. Une réservation qu'un agent a déplacée à la main garde sa place.
"""
from __future__ import annotations

CRITERES = ("type_doc", "statut_exemplaire", "site_lecteur", "type_abonnement", "meme_site")


def regles_actives(cur) -> list:
    cur.execute("SELECT critere, valeur, poids FROM reservation_priorites WHERE actif=1")
    colonnes = [d[0] for d in cur.description]
    return [l if isinstance(l, dict) else dict(zip(colonnes, l)) for l in cur.fetchall()]


def poids_de(regles: list, resa: dict, exemplaire: dict | None) -> int:
    """Fonction pure : le poids d'une réservation selon les règles."""
    total = 0
    exemplaire = exemplaire or {}
    for regle in regles:
        critere, valeur = regle["critere"], str(regle.get("valeur") or "")
        if critere == "type_doc" and str(resa.get("type_doc") or "") == valeur:
            total += regle["poids"]
        elif critere == "statut_exemplaire" and str(exemplaire.get("statut") or "") == valeur:
            total += regle["poids"]
        elif critere == "site_lecteur" and str(resa.get("site_lecteur") or "") == valeur:
            total += regle["poids"]
        elif critere == "type_abonnement" and str(resa.get("type_abonnement_id") or "") == valeur:
            total += regle["poids"]
        elif critere == "meme_site" and exemplaire.get("site_id") and resa.get("site_id") == exemplaire.get("site_id"):
            total += regle["poids"]
    return total


def reclasser(conn, notice_id: int, exemplaire_id: int | None = None) -> None:
    """Réattribue les rangs de la file d'une notice selon les règles. Sans règle, ne touche à rien."""
    cur = conn.cursor(dictionary=True)
    regles = regles_actives(cur)
    if not regles:
        cur.close()
        return
    exemplaire = None
    if exemplaire_id:
        cur.execute("SELECT statut, site_id FROM exemplaires WHERE id=%s", (exemplaire_id,))
        exemplaire = cur.fetchone()
    cur.execute("""SELECT r.id, r.priorite, r.priorite_manuelle, r.site_id, u.site_id AS site_lecteur, u.type_abonnement_id,
                          n.type_doc
                   FROM reservations r JOIN usagers u ON u.id=r.usager_id LEFT JOIN notices n ON n.id=r.notice_id
                   WHERE r.notice_id=%s AND r.statut='en_attente'
                   ORDER BY r.priorite, r.date_resa""", (notice_id,))
    file = cur.fetchall()
    libres = [r for r in file if not r["priorite_manuelle"]]
    libres.sort(key=lambda r: -poids_de(regles, r, exemplaire))  # tri stable : la date reste l'arbitre
    iterateur = iter(libres)
    nouvelle = [r if r["priorite_manuelle"] else next(iterateur) for r in file]
    for rang, resa in enumerate(nouvelle, start=1):
        cur.execute("UPDATE reservations SET priorite=%s WHERE id=%s", (rang, resa["id"]))
    conn.commit()
    cur.close()
