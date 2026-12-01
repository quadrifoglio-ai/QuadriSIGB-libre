"""Veille thématique sur les nouveautés de l'index central.

Un lecteur enregistre une recherche qui l'intéresse et reçoit un courriel quand
de nouvelles références y répondent. C'est le pendant, pour la littérature
savante, de ce qu'une bibliothèque fait depuis toujours avec ses acquisitions :
signaler ce qui vient d'arriver à qui l'attendait.

**La nouveauté se compte à l'entrée dans l'index, pas à la date de publication.**
Un article paru en 2019 mais moissonné cette semaine est une nouveauté pour le
lecteur qui veille : il ne l'avait pas vu passer, et c'est bien là ce qu'il
demande. Chaque référence porte donc sa date d'entrée, et une veille interroge
l'index sur les seules références entrées depuis son dernier envoi.

**Un envoi vide n'est pas envoyé.** Une veille qui écrit « rien de neuf » chaque
semaine finit à la corbeille et emporte les autres avec elle. La date du dernier
envoi n'est avancée que si quelque chose est parti, de sorte qu'une semaine
creuse est simplement reportée sur la suivante.

**Le lecteur se désabonne sans compte.** Chaque veille porte un jeton propre, qui
figure en clair au bas de chaque message : un lien suffit à l'arrêter.
"""

from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta

from db import get_db_connection
from services import index_central as ic

# Le service de courrier et le moteur de l'index ouvrent l'un et l'autre une
# connexion dès leur chargement : ils sont importés au moment de l'envoi, pour
# que les règles d'échéance et la rédaction du message restent vérifiables sans
# base ni serveur.

FREQUENCES = {"hebdomadaire": 7, "mensuelle": 30}
MAX_REFERENCES_PAR_ENVOI = 20


def _entier_du_jour(jour: date) -> int:
    """Date en entier AAAAMMJJ, forme sous laquelle l'index la range."""
    return int(jour.strftime("%Y%m%d"))


def creer(*, courriel: str, libelle: str, requete: str, facettes: list | None = None,
          frequence: str = "hebdomadaire") -> dict:
    """Enregistre une veille. Le jeton renvoyé sert au désabonnement."""
    if frequence not in FREQUENCES:
        raise ValueError("Fréquence inconnue.")
    if not (courriel or "").strip() or "@" not in courriel:
        raise ValueError("Une adresse de courrier électronique est nécessaire.")
    if not (requete or "").strip() and not facettes:
        raise ValueError("Une veille sans recherche ni filtre signalerait tout l'index.")

    jeton = secrets.token_urlsafe(24)
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO index_central_veilles
               (courriel, libelle, requete, facettes, frequence, jeton, actif, cree_le)
               VALUES (%s, %s, %s, %s, %s, %s, 1, NOW())""",
            (courriel.strip()[:200], (libelle or requete or "Veille").strip()[:200],
             (requete or "").strip()[:500], ",".join(facettes or [])[:1000], frequence, jeton))
        conn.commit()
        identifiant = cur.lastrowid
        cur.close()
    finally:
        conn.close()
    return {"id": identifiant, "jeton": jeton, "libelle": libelle, "frequence": frequence}


def lister(actives_seulement: bool = False) -> list:
    """Veilles enregistrées, pour l'écran d'administration."""
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT id, courriel, libelle, requete, facettes, frequence, actif, "
            "       cree_le, dernier_envoi, nb_envois "
            "FROM index_central_veilles "
            + ("WHERE actif = 1 " if actives_seulement else "")
            + "ORDER BY cree_le DESC")
        lignes = cur.fetchall()
        cur.close()
        return lignes
    finally:
        conn.close()


def arreter(jeton: str) -> bool:
    """Désabonnement par jeton, sans compte ni mot de passe."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE index_central_veilles SET actif = 0 WHERE jeton = %s", (jeton,))
        conn.commit()
        touchees = cur.rowcount
        cur.close()
        return touchees > 0
    finally:
        conn.close()


def supprimer(identifiant: int) -> bool:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM index_central_veilles WHERE id = %s", (identifiant,))
        conn.commit()
        touchees = cur.rowcount
        cur.close()
        return touchees > 0
    finally:
        conn.close()


def echue(veille: dict, aujourdhui: date | None = None) -> bool:
    """Une veille est due si son délai est écoulé depuis le dernier envoi.

    Une veille qui n'a jamais rien envoyé est due immédiatement : le lecteur vient
    de s'inscrire, il attend un premier signal.
    """
    if not veille.get("actif"):
        return False
    dernier = veille.get("dernier_envoi")
    if not dernier:
        return True
    if isinstance(dernier, datetime):
        dernier = dernier.date()
    jours = FREQUENCES.get(veille.get("frequence"), 7)
    return (aujourdhui or date.today()) - dernier >= timedelta(days=jours)


def depuis_quand(veille: dict, aujourdhui: date | None = None) -> int:
    """Borne d'ancienneté à partir de laquelle une référence est nouvelle.

    Pour une première exécution, on remonte d'une période : le lecteur reçoit
    d'emblée un aperçu représentatif plutôt qu'un message vide.
    """
    aujourdhui = aujourdhui or date.today()
    dernier = veille.get("dernier_envoi")
    if isinstance(dernier, datetime):
        dernier = dernier.date()
    if not dernier:
        dernier = aujourdhui - timedelta(days=FREQUENCES.get(veille.get("frequence"), 7))
    return _entier_du_jour(dernier)


def corps_du_message(veille: dict, references: list, base_url: str = "") -> str:
    """Message envoyé au lecteur. Texte simple : il se lit partout."""
    lignes = [f"Bonjour,", "",
              f"Voici les nouveautés de votre veille « {veille['libelle']} » :", ""]
    for r in references:
        lignes.append(f"— {ic.citation(r)}")
        if r.get("acces"):
            lignes.append("  Accessible par nos abonnements.")
        elif r.get("libre_acces"):
            lignes.append("  Disponible en libre accès.")
        if base_url and r.get("id"):
            lignes.append(f"  {base_url.rstrip('/')}/articles/{r['id']}")
        lignes.append("")
    lignes += [
        "Cette veille porte sur les références entrées dans notre index depuis le",
        "dernier envoi ; la date de publication peut être antérieure.",
        "",
        "Pour arrêter cette veille, ouvrez l'adresse suivante :",
        f"{base_url.rstrip('/')}/articles/veille/arret/{veille['jeton']}" if base_url
        else f"jeton de désabonnement : {veille['jeton']}",
    ]
    return "\n".join(lignes)


def _base_url(conn) -> str:
    """Adresse publique du catalogue, sous le même paramètre que les autres envois."""
    import os
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle = 'url_publique'")
    row = cur.fetchone()
    cur.close()
    if row and row[0]:
        return row[0].rstrip("/")
    return os.getenv("PUBLIC_BASE_URL", "").rstrip("/")


def executer(*, aujourdhui: date | None = None, forcer_id: int | None = None) -> dict:
    """Passe en revue les veilles dues et envoie ce qui a du nouveau.

    Renvoie le compte rendu du passage, veille par veille : c'est ce que l'écran
    d'administration affiche, et c'est aussi ce qui permet de comprendre après
    coup pourquoi un lecteur n'a rien reçu.
    """
    from services import index_central_moteur as moteur
    from services import notification_service

    aujourdhui = aujourdhui or date.today()
    conn = get_db_connection()
    try:
        base = _base_url(conn)
    finally:
        conn.close()

    rapport = []
    for veille in lister():
        if forcer_id is not None and veille["id"] != forcer_id:
            continue
        if forcer_id is None and not echue(veille, aujourdhui):
            continue

        facettes = [f for f in (veille.get("facettes") or "").split(",") if f]
        resultat = moteur.rechercher(
            veille.get("requete") or "",
            filtres=ic.filtres_depuis_facettes(facettes),
            page=1, par_page=MAX_REFERENCES_PAR_ENVOI, tri="",
            depuis=depuis_quand(veille, aujourdhui))
        references = resultat.get("resultats", [])

        if not references:
            # Rien de neuf : on n'écrit pas, et surtout on n'avance pas la date,
            # pour que la semaine creuse se reporte au lieu de se perdre.
            rapport.append({"veille": veille["id"], "libelle": veille["libelle"],
                            "nouveautes": 0, "envoye": False})
            continue

        erreur = notification_service.send_email(
            veille["courriel"],
            f"Veille : {len(references)} nouveauté(s) — {veille['libelle']}",
            corps_du_message(veille, references, base))

        conn = get_db_connection()
        try:
            cur = conn.cursor()
            if not erreur:
                cur.execute("UPDATE index_central_veilles "
                            "SET dernier_envoi = %s, nb_envois = nb_envois + 1 WHERE id = %s",
                            (aujourdhui, veille["id"]))
                conn.commit()
            cur.close()
        finally:
            conn.close()

        rapport.append({"veille": veille["id"], "libelle": veille["libelle"],
                        "nouveautes": len(references), "envoye": not erreur,
                        "erreur": erreur})

    return {"date": aujourdhui.isoformat(), "veilles": rapport,
            "envoyees": sum(1 for r in rapport if r.get("envoye"))}
