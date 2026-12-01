"""Agenda du portail : présentation publique d'un événement et règles d'inscription."""
import re
from datetime import datetime

import bcrypt
from fastapi import HTTPException

from services import rate_limit, verrou_carte
from services.heure_locale import maintenant

_MOIS = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet",
         "août", "septembre", "octobre", "novembre", "décembre"]
_COURRIEL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_LEURRE = None


def _date_longue(dt) -> str:
    if not hasattr(dt, "day"):
        return ""
    texte = f"{dt.day} {_MOIS[dt.month]} {dt.year}"
    if hasattr(dt, "hour") and (dt.hour or dt.minute):
        texte += f" à {dt.hour} h {dt.minute:02d}"
    return texte


def champs_obligatoires(conn, evenement: dict) -> list:
    """Champs exigés à l'inscription : ceux de l'événement, sinon le réglage général."""
    valeur = evenement.get("champs_obligatoires")
    if not valeur:
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='agenda_champs_obligatoires'")
        ligne = cur.fetchone()
        cur.close()
        valeur = ligne[0] if ligne else ""
    return [c.strip() for c in (valeur or "").split(",") if c.strip()]


def etat_inscription(conn, evenement: dict) -> dict:
    """Dit si l'inscription est ouverte à cet instant, et sinon pourquoi."""
    instant = maintenant(conn)
    if not evenement.get("inscription_active", 1):
        return {"ouverte": False, "motif": "Sans inscription", "ouverture": None}
    if evenement.get("statut") != "publie":
        return {"ouverte": False, "motif": "Les inscriptions ne sont pas ouvertes.", "ouverture": None}
    debut = evenement.get("date_debut")
    if isinstance(debut, datetime) and debut < instant:
        return {"ouverte": False, "motif": "L'événement a commencé.", "ouverture": None}
    ouverture = evenement.get("date_ouverture_inscriptions")
    if isinstance(ouverture, datetime) and ouverture > instant:
        return {"ouverte": False, "motif": f"Les inscriptions ouvriront le {_date_longue(ouverture)}.",
                "ouverture": ouverture.isoformat()}
    cloture = evenement.get("date_cloture_inscriptions")
    if isinstance(cloture, datetime) and cloture < instant:
        return {"ouverte": False, "motif": "Les inscriptions sont closes.", "ouverture": None}
    return {"ouverte": True, "motif": None, "ouverture": ouverture.isoformat() if isinstance(ouverture, datetime) else None}


def evenement_public(conn, e: dict) -> dict:
    """Forme publique d'un événement : aucune donnée de gestion ni d'inscrit."""
    debut, fin = e.get("date_debut"), e.get("date_fin")
    duree = None
    if isinstance(debut, datetime) and isinstance(fin, datetime):
        duree = int((fin - debut).total_seconds() // 60)
    capacite = e.get("capacite")
    inscrits = int(e.get("nb_inscrits") or 0)
    inscription = etat_inscription(conn, e)
    return {
        "uid": e["id"], "id": e["id"], "slug": str(e["id"]), "titre": e["titre"],
        "description": e.get("description") or "",
        "date_debut": debut.isoformat() if hasattr(debut, "isoformat") else None,
        "date_fin": fin.isoformat() if hasattr(fin, "isoformat") else None,
        "date_affichage": _date_longue(debut),
        "lieu": e.get("lieu") or "", "site_id": e.get("site_id"), "site_nom": e.get("site_nom") or "",
        "image": e.get("image_url"), "url": f"/agenda/{e['id']}",
        "categorie": e.get("categorie"), "public_cible": e.get("public_cible"),
        "intervenant": e.get("intervenant") or "", "gratuit": bool(e.get("gratuit")),
        "tarif": float(e["tarif"]) if e.get("tarif") is not None else None,
        "duree_minutes": duree, "capacite": capacite,
        "places_restantes": max(0, capacite - inscrits) if capacite else None,
        "inscription": inscription,
    }


def _empreinte_leurre() -> bytes:
    """Empreinte comparée quand la carte n'existe pas : la réponse prend alors le même temps."""
    global _LEURRE
    if _LEURRE is None:
        _LEURRE = bcrypt.hashpw(b"carte inconnue", bcrypt.gensalt())
    return _LEURRE


def _carte_et_code(conn, numero: str, code: str) -> dict:
    """Rend le lecteur qui a prouvé son identité ; même refus pour une carte inconnue ou un code faux."""
    rate_limit.check_cle(f"agenda_code:{numero}", max_calls=5, window_s=900)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, numero, nom, prenom, email, telephone, sip2_pin FROM usagers WHERE numero=%s AND actif=1", (numero,))
    usager = cur.fetchone()
    cur.close()
    empreinte = usager["sip2_pin"].encode() if usager and usager.get("sip2_pin") else _empreinte_leurre()
    code_juste = bcrypt.checkpw(code.encode(), empreinte) and bool(usager and usager.get("sip2_pin"))
    # Le verrou passe avant le résultat, sous le même refus : le code juste ne se distingue plus.
    if usager and verrou_carte.verrouillee(conn, usager["id"]):
        raise HTTPException(400, "Numéro de carte ou code incorrect.")
    if not code_juste:
        if usager and usager.get("sip2_pin"):
            verrou_carte.noter_echec(conn, usager["id"])
        raise HTTPException(400, "Numéro de carte ou code incorrect.")
    verrou_carte.noter_succes(conn, usager["id"])
    return usager


def inscrire(conn, evenement_id: int, donnees: dict, usager_connecte: int | None = None) -> dict:
    """Enregistre une inscription après contrôle des dates, de l'identité et des champs.

    Trois situations, à ne jamais confondre :
    - identité prouvée (jeton de lecteur, agent, ou carte et code) : l'inscription se rattache
      au compte et reprend ses coordonnées ;
    - numéro de carte seul : simple valeur déclarée, que la bibliothèque vérifiera. Aucune
      donnée du compte n'est lue, fusionnée, renvoyée ni utilisée, et la réponse ne dépend
      pas de l'existence de la carte : sinon, essayer des numéros livrerait les lecteurs ;
    - adresse de courriel : inscription sans compte.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM ac_evenements WHERE id=%s", (evenement_id,))
    evenement = cur.fetchone()
    if not evenement:
        cur.close(); raise HTTPException(404, "Événement introuvable")
    etat = etat_inscription(conn, evenement)
    if not etat["ouverte"]:
        cur.close(); raise HTTPException(400, etat["motif"])

    numero = (donnees.get("numero_carte") or "").strip()[:40]
    code = donnees.get("code") or ""
    usager = None
    if usager_connecte:
        cur.execute("SELECT id, numero, nom, prenom, email, telephone FROM usagers WHERE id=%s AND actif=1", (usager_connecte,))
        usager = cur.fetchone()
        if not usager:
            cur.close(); raise HTTPException(400, "Ce compte de lecteur n'est pas actif.")
    elif numero and code:
        usager = _carte_et_code(conn, numero, code)

    valeurs = {c: (donnees.get(c) or "").strip() for c in ("nom", "prenom", "email", "telephone", "tranche_age")}
    if usager:
        numero = usager["numero"]
        for champ in ("nom", "prenom", "email", "telephone"):
            valeurs[champ] = valeurs[champ] or (usager.get(champ) or "")
    if not usager and not numero and not valeurs["email"]:
        cur.close(); raise HTTPException(400, "Indiquez votre numéro de carte ou votre adresse de courriel.")
    if valeurs["email"] and not _COURRIEL.match(valeurs["email"]):
        cur.close(); raise HTTPException(400, "Adresse de courriel invalide.")
    cur.execute("SELECT code, libelle FROM ac_referentiels WHERE famille='champ_inscription'")
    libelles = {r["code"]: r["libelle"] for r in cur.fetchall()}
    # Le cadre admet l'une ou l'autre entrée : un numéro de carte tient lieu de courriel.
    manquants = [c for c in champs_obligatoires(conn, evenement)
                 if c in valeurs and not valeurs[c] and not (c == "email" and numero)]
    if manquants:
        cur.close()
        raise HTTPException(400, "Champs obligatoires manquants : " + ", ".join(libelles.get(c, c) for c in manquants) + ".")

    nb_places = max(1, min(int(donnees.get("nb_places") or 1), 20))
    if usager:
        cur.execute("SELECT id FROM ac_inscriptions WHERE evenement_id=%s AND usager_id=%s "
                    "AND statut IN ('inscrit','liste_attente')", (evenement_id, usager["id"]))
        if cur.fetchone():
            cur.close(); raise HTTPException(400, "Vous êtes déjà inscrit à cet événement.")
    else:
        # Sans identité prouvée, un doublon ne se signale pas : le message apprendrait à un
        # tiers qu'une personne participe. La demande déjà reçue est simplement rendue.
        if numero:
            cur.execute("SELECT id, statut FROM ac_inscriptions WHERE evenement_id=%s AND numero_carte=%s "
                        "AND carte_a_verifier=1 AND statut IN ('inscrit','liste_attente')", (evenement_id, numero))
        else:
            cur.execute("SELECT id, statut FROM ac_inscriptions WHERE evenement_id=%s AND email=%s AND usager_id IS NULL "
                        "AND statut IN ('inscrit','liste_attente')", (evenement_id, valeurs["email"]))
        existante = cur.fetchone()
        if existante:
            cur.close()
            return {"id": existante["id"], "statut": existante["statut"], "email": "", "nom": "", "titre": evenement["titre"]}

    cur.execute("SELECT COALESCE(SUM(nb_places),0) AS total FROM ac_inscriptions "
                "WHERE evenement_id=%s AND statut='inscrit'", (evenement_id,))
    total = cur.fetchone()["total"]
    statut = "liste_attente" if evenement["capacite"] and total + nb_places > evenement["capacite"] else "inscrit"
    cur.execute("""INSERT INTO ac_inscriptions (evenement_id, usager_id, nom, prenom, email, telephone,
                                                tranche_age, numero_carte, carte_a_verifier, nb_places, statut)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (evenement_id, usager["id"] if usager else None, valeurs["nom"], valeurs["prenom"], valeurs["email"],
                 valeurs["telephone"], valeurs["tranche_age"], numero, int(bool(numero and not usager)), nb_places, statut))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant, "statut": statut, "email": valeurs["email"], "nom": valeurs["nom"],
            "titre": evenement["titre"], "lie_au_compte": bool(usager)}
