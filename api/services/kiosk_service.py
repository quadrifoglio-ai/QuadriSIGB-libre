"""Règles de l'espace public numérique : droits, créneaux, sessions, crédits d'impression.

Les routes des agents, des postes et du portail appellent toutes ce module : une
règle ne se contourne donc pas en changeant de porte d'entrée.

Toutes les heures du module sont exprimées dans le fuseau de la bibliothèque
(réglage kiosk_fuseau). Le serveur peut tourner en temps universel alors qu'un
lecteur réserve « 14 h » à l'heure de sa commune.
"""
import hashlib
import json
import secrets
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException

# Clé : (valeur par défaut, description). Le type de la valeur par défaut donne celui du réglage.
REGLAGES = {
    "kiosk_duree_session": (60, "Créneau d'utilisation courant d'un poste, en minutes"),
    "kiosk_duree_min": (15, "Durée la plus courte accordée à une session ou à une réservation, en minutes"),
    "kiosk_duree_max": (180, "Durée la plus longue accordée à une session ou à une réservation, en minutes"),
    "kiosk_fuseau": ("Europe/Paris", "Fuseau horaire de la bibliothèque"),
    "kiosk_profil_defaut": ("adulte", "Profil d'un lecteur dont ni l'âge ni la catégorie ne désignent un profil"),
    "kiosk_tentatives_max": (5, "Échecs d'identification tolérés par carte en quinze minutes sur un poste"),
    "kiosk_resa_active": (1, "Réservation des postes par les lecteurs (0/1)"),
    "kiosk_resa_carence": (10, "Avance et retard admis sur le début d'une réservation, en minutes"),
    "kiosk_resa_horizon": (14, "Nombre de jours à l'avance où un lecteur peut réserver"),
    "kiosk_resa_max_jour": (2, "Réservations d'un lecteur pour une même journée"),
    "kiosk_impression_active": (0, "Impression contingentée (0/1)"),
    "kiosk_impression_url": ("", "Adresse de la file d'impression CUPS (ipp://serveur:631/printers/nom)"),
    "kiosk_impression_utilisateur": ("quadrisigb", "Nom d'utilisateur présenté à la file d'impression"),
    "kiosk_impression_cout_noir": (1, "Crédits par page en noir et blanc"),
    "kiosk_impression_cout_couleur": (3, "Crédits par page en couleur"),
    "kiosk_impression_dotation": (20, "Crédits accordés chaque mois quand la catégorie n'en fixe pas"),
    "kiosk_impression_taille_max": (10, "Taille maximale d'un document déposé, en mégaoctets"),
    "kiosk_impression_conservation": (48, "Conservation d'un document déposé, en heures"),
    "kiosk_code_session_duree": (5, "Validité du code remis au lecteur pour une session ouverte par un agent, en minutes"),
    "kiosk_code_enrolement_duree": (30, "Validité du code d'enrôlement d'un poste, en minutes"),
}
CLE_FILTRAGE = "kiosk_cle_filtrage_hash"
MODES_ACCES = ("libre", "reservation", "mixte")
# Le code d'enrôlement se saisit sans compte : il est long, et son alphabet écarte les signes qui se confondent.
ALPHABET_ENROLEMENT = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
LONGUEUR_ENROLEMENT = 10
# En deçà de ce temps utile avant le créneau suivant, le poste ne s'ouvre plus.
TEMPS_UTILE_MIN = 5
TAILLE_MAX_ABSOLUE_MO = 15   # la colonne du document et le paquet SQL ne vont pas au-delà
COPIES_MAX = 20

# Profils amorcés une seule fois : l'administrateur les modifie ensuite à l'écran.
# Code, libellé, âge min, âge max, sévérité, catégories bloquées, usager, poste, sans identification, ordre.
PROFILS_INITIAUX = (
    ("enfant", "Enfant", 0, 12, 30,
     "adult,agressif,dangerous_material,drogue,gambling,hacking,malware,phishing,publicite,sect,violence,"
     "chat,forums,dating,social_networks", 1, 1, 0, 1),
    ("adolescent", "Adolescent", 13, 17, 20,
     "adult,agressif,dangerous_material,drogue,gambling,hacking,malware,phishing,sect,violence,dating", 1, 1, 0, 2),
    ("adulte", "Adulte", 18, None, 10, "malware,phishing", 1, 1, 0, 3),
    ("catalogue", "Catalogue seul", None, None, 40, "", 0, 1, 1, 4),
    ("aucun", "Sans filtrage", None, None, 0, "", 0, 1, 0, 5),
)


def empreinte(valeur: str) -> str:
    return hashlib.sha256(valeur.encode()).hexdigest()


def lire_reglages(conn) -> dict:
    cur = conn.cursor()
    marques = ",".join(["%s"] * len(REGLAGES))
    cur.execute(f"SELECT cle, valeur FROM parametres_globaux WHERE cle IN ({marques})", tuple(REGLAGES))
    lus = dict(cur.fetchall())
    cur.close()
    reglages = {}
    for cle, (defaut, _) in REGLAGES.items():
        brut = lus.get(cle)
        if isinstance(defaut, int):
            try:
                reglages[cle] = int(brut)
            except (TypeError, ValueError):
                reglages[cle] = defaut
        else:
            reglages[cle] = brut if brut is not None else defaut
    return reglages


def ecrire_reglage(conn, cle: str, valeur, description: str = "") -> None:
    cur = conn.cursor()
    cur.execute("INSERT INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, str(valeur), description))
    cur.close()


def maintenant(reglages: dict) -> datetime:
    """Heure locale de la bibliothèque, sans fuseau, comme les colonnes du module."""
    try:
        fuseau = ZoneInfo(reglages["kiosk_fuseau"])
    except Exception:
        fuseau = ZoneInfo("Europe/Paris")
    return datetime.now(fuseau).replace(tzinfo=None, microsecond=0)


def journaliser(conn, type_evenement, numero_carte=None, usager_id=None, poste_id=None,
                session_id=None, adresse_ip=None, details=None, quand=None) -> None:
    """Trace un événement (décret 2006-358) et valide la transaction en cours."""
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO kiosk_logs (usager_id, poste_id, session_id, type_evenement,
                                adresse_ip, numero_carte, details, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,COALESCE(%s,NOW()))
    """, (usager_id, poste_id, session_id, type_evenement, adresse_ip, numero_carte,
          json.dumps(details, ensure_ascii=False) if details else None, quand))
    conn.commit()
    cur.close()


# ── Tenue à jour ─────────────────────────────────────────────────────────────

def balayer(conn, reglages: dict) -> None:
    """Clôt ce que le temps a clos : un poste éteint n'envoie plus rien, l'état doit rester juste."""
    now = maintenant(reglages)
    cur = conn.cursor()
    cur.execute("SELECT id, poste_id, usager_id, debut, fin_prevue FROM kiosk_sessions "
                "WHERE statut='en_cours' AND fin_prevue<=%s", (now,))
    for sid, poste_id, usager_id, debut, fin in cur.fetchall():
        minutes = max(1, int((fin - debut).total_seconds() / 60))
        cur.execute("UPDATE kiosk_sessions SET statut='expiree', fin_effective=%s, minutes_utilisees=%s, "
                    "jeton_hash=NULL, code_hash=NULL, code_expire=NULL WHERE id=%s AND statut='en_cours'",
                    (fin, minutes, sid))
        cur.execute("UPDATE kiosk_postes SET statut='libre' WHERE id=%s AND statut='occupe'", (poste_id,))
        journaliser(conn, "expiration", usager_id=usager_id, poste_id=poste_id, session_id=sid,
                    details={"minutes_utilisees": minutes}, quand=now)
    limite = now - timedelta(minutes=reglages["kiosk_resa_carence"])
    cur.execute("UPDATE kiosk_reservations SET statut='expiree' "
                "WHERE statut='confirmee' AND TIMESTAMP(date_resa, heure_debut) < %s", (limite,))
    cur.execute("""
        UPDATE kiosk_postes p SET p.statut='libre'
        WHERE p.statut='occupe' AND NOT EXISTS(
            SELECT 1 FROM kiosk_sessions s WHERE s.poste_id=p.id AND s.statut='en_cours')
    """)
    # Un poste libre porte « réservé » tant qu'un créneau d'un lecteur le couvre.
    cur.execute("""
        UPDATE kiosk_postes p SET p.statut = IF(EXISTS(
            SELECT 1 FROM kiosk_reservations r
            WHERE r.poste_id=p.id AND r.statut='confirmee'
              AND TIMESTAMP(r.date_resa, r.heure_debut) <= %s
              AND TIMESTAMP(r.date_resa, r.heure_fin) > %s), 'reserve', 'libre')
        WHERE p.statut IN ('libre','reserve')
    """, (now, now))
    borne = now - timedelta(hours=reglages["kiosk_impression_conservation"])
    cur.execute("UPDATE kiosk_impressions SET statut='expire' WHERE statut='en_attente' AND created_at<%s", (borne,))
    cur.execute("UPDATE kiosk_impressions SET contenu=NULL WHERE contenu IS NOT NULL "
                "AND (created_at<%s OR statut IN ('imprime','annule','expire'))", (borne,))
    conn.commit()
    cur.close()


# ── Profils et droits ────────────────────────────────────────────────────────

def lire_profils(conn, seulement_actifs=True) -> list:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, code, libelle, age_min, age_max, severite, categories_bloquees, acces, "
                "duree_max_minutes, pour_usager, pour_poste, sans_identification, actif, ordre "
                f"FROM kiosk_profils {'WHERE actif=1' if seulement_actifs else ''} ORDER BY ordre, libelle")
    profils = cur.fetchall()
    cur.close()
    return profils


def age_le(naissance, jour: date):
    if not naissance:
        return None
    return jour.year - naissance.year - ((jour.month, jour.day) < (naissance.month, naissance.day))


def profil_du_lecteur(profils: list, impose, age, profil_categorie, profil_defaut) -> tuple:
    """Rend (profil, source). Ordre : choix de l'agent, âge, catégorie, réglage général."""
    par_code = {p["code"]: p for p in profils}
    if impose in par_code:
        return par_code[impose], "fiche"
    if age is not None:
        for p in profils:
            if p["pour_usager"] and (p["age_min"] is not None or p["age_max"] is not None) \
                    and (p["age_min"] is None or age >= p["age_min"]) \
                    and (p["age_max"] is None or age <= p["age_max"]):
                return p, "age"
    if profil_categorie in par_code:
        return par_code[profil_categorie], "categorie"
    if profil_defaut in par_code:
        return par_code[profil_defaut], "defaut"
    return (profils[0] if profils else None), "defaut"


def droits_lecteur(conn, usager_id: int, reglages: dict) -> dict:
    """Situation d'un lecteur : profil, accès, durée maximale, motif d'un refus."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT u.id, u.numero, u.nom, u.prenom, u.actif, u.date_expiration, u.date_naissance,
               u.type_abonnement_id, ta.nom AS categorie,
               COALESCE(ta.minutes_internet_jour, 60) AS quota_jour,
               COALESCE(ta.minutes_internet_semaine, 300) AS quota_semaine,
               COALESCE(ta.kiosk_acces, 1) AS acces_categorie,
               ta.kiosk_duree_max AS duree_categorie, ta.kiosk_profil_defaut AS profil_categorie,
               ta.kiosk_credits_mensuels AS credits_categorie,
               r.profil_code AS profil_impose
        FROM usagers u
        LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id
        LEFT JOIN kiosk_usager_reglages r ON r.usager_id = u.id
        WHERE u.id=%s
    """, (usager_id,))
    u = cur.fetchone()
    cur.close()
    if not u:
        raise HTTPException(404, "Lecteur introuvable")
    jour = maintenant(reglages).date()
    age = age_le(u["date_naissance"], jour)
    profil, source = profil_du_lecteur(lire_profils(conn), u["profil_impose"], age,
                                       u["profil_categorie"], reglages["kiosk_profil_defaut"])
    motif = None
    if not u["actif"]:
        motif = "Ce compte est désactivé."
    elif u["date_expiration"] and u["date_expiration"] < jour:
        motif = "Cet abonnement a expiré."
    elif not u["acces_categorie"]:
        motif = f"La catégorie « {u['categorie']} » n'ouvre pas l'accès aux postes."
    elif profil and not profil["acces"]:
        motif = f"Le profil « {profil['libelle']} » n'ouvre pas l'accès aux postes."
    plafonds = [v for v in ((profil or {}).get("duree_max_minutes"), u["duree_categorie"]) if v]
    return {
        "usager_id": u["id"], "numero": u["numero"], "nom": u["nom"], "prenom": u["prenom"],
        "age": age, "categorie": u["categorie"], "profil": profil, "profil_source": source,
        "profil_impose": u["profil_impose"], "acces": motif is None, "motif_refus": motif,
        "duree_max": min(plafonds + [reglages["kiosk_duree_max"]]),
        "quota_jour": u["quota_jour"], "quota_semaine": u["quota_semaine"],
        "credits_categorie": u["credits_categorie"],
    }


def profil_applique(profils: list, code_poste, profil_lecteur):
    """Le plus strict du poste et du lecteur : un enfant reste filtré sur un poste adulte."""
    du_poste = next((p for p in profils if p["code"] == code_poste), None)
    candidats = [p for p in (du_poste, profil_lecteur) if p]
    return max(candidats, key=lambda p: p["severite"]) if candidats else None


def quota(conn, usager_id: int, limite_jour: int, limite_semaine: int, now: datetime) -> dict:
    lundi = (now - timedelta(days=now.weekday())).date()
    cur = conn.cursor()
    cur.execute("""
        SELECT debut, statut, minutes_utilisees FROM kiosk_sessions
        WHERE usager_id=%s AND debut>=%s AND statut IN ('en_cours','terminee','expiree')
    """, (usager_id, datetime.combine(lundi, time.min)))
    jour = semaine = 0
    for debut, statut, minutes in cur.fetchall():
        consomme = max(0, int((now - debut).total_seconds() / 60)) if statut == "en_cours" else int(minutes or 0)
        semaine += consomme
        if debut.date() == now.date():
            jour += consomme
    cur.close()
    reste_jour = max(0, limite_jour - jour)
    reste_semaine = max(0, limite_semaine - semaine)
    return {"limite_jour": limite_jour, "limite_semaine": limite_semaine,
            "reste_jour": reste_jour, "reste_semaine": reste_semaine,
            "reste": min(reste_jour, reste_semaine)}


# ── Sessions ─────────────────────────────────────────────────────────────────

def nouveau_jeton() -> str:
    return secrets.token_urlsafe(32)


def _fin_creneau(r_date, heure: timedelta) -> datetime:
    return datetime.combine(r_date, time.min) + heure


def ouvrir_session(conn, poste_id: int, usager_id: int, reglages: dict, duree=None,
                   origine="poste", agent=False, adresse_ip=None) -> dict:
    """Ouvre ou reprend une session. Toute réponse positive porte un jeton neuf, rendu une seule fois."""
    balayer(conn, reglages)
    now = maintenant(reglages)
    droits = droits_lecteur(conn, usager_id, reglages)
    if not droits["acces"]:
        raise HTTPException(403, droits["motif_refus"])
    if duree is not None and not reglages["kiosk_duree_min"] <= duree <= reglages["kiosk_duree_max"]:
        raise HTTPException(400, f"La durée doit rester entre {reglages['kiosk_duree_min']} "
                                 f"et {reglages['kiosk_duree_max']} minutes.")
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT id, nom, site_id, statut, actif, mode_acces, profil_filtrage "
                    "FROM kiosk_postes WHERE id=%s FOR UPDATE", (poste_id,))
        poste = cur.fetchone()
        if not poste or not poste["actif"]:
            raise HTTPException(404, "Poste introuvable")
        if poste["statut"] == "hors_service":
            raise HTTPException(409, "Ce poste est hors service.")
        jeton = nouveau_jeton()

        cur.execute("SELECT id, usager_id, fin_prevue, profil_code FROM kiosk_sessions "
                    "WHERE poste_id=%s AND statut='en_cours' FOR UPDATE", (poste_id,))
        en_cours = cur.fetchone()
        if en_cours:
            if en_cours["usager_id"] != usager_id or agent:
                raise HTTPException(409, "Ce poste est occupé.")
            # Le poste a redémarré : le lecteur reprend son temps, l'ancien jeton meurt.
            cur.execute("UPDATE kiosk_sessions SET jeton_hash=%s, code_hash=NULL, code_expire=NULL WHERE id=%s",
                        (empreinte(jeton), en_cours["id"]))
            conn.commit()
            return {"id": en_cours["id"], "jeton": jeton, "fin_prevue": en_cours["fin_prevue"],
                    "duree_minutes": max(0, int((en_cours["fin_prevue"] - now).total_seconds() / 60)),
                    "reprise": True, "profil_code": en_cours["profil_code"], "poste_nom": poste["nom"],
                    "droits": droits}

        carence = timedelta(minutes=reglages["kiosk_resa_carence"])
        cur.execute("""
            SELECT id, usager_id, poste_id, date_resa, heure_debut, heure_fin FROM kiosk_reservations
            WHERE statut='confirmee' AND date_resa=%s AND (poste_id=%s OR (poste_id IS NULL AND site_id=%s))
            ORDER BY heure_debut FOR UPDATE
        """, (now.date(), poste_id, poste["site_id"]))
        creneaux = cur.fetchall()
        le_mien = next((r for r in creneaux if r["usager_id"] == usager_id
                        and _fin_creneau(r["date_resa"], r["heure_debut"]) - carence <= now
                        < _fin_creneau(r["date_resa"], r["heure_fin"])), None)
        autres = [r for r in creneaux if r["usager_id"] != usager_id and r["poste_id"] == poste_id]
        if not le_mien:
            if poste["mode_acces"] == "reservation" and not agent:
                raise HTTPException(409, "Ce poste s'utilise sur réservation : aucun créneau à votre nom n'est en cours.")
            for r in autres:
                if _fin_creneau(r["date_resa"], r["heure_debut"]) <= now:
                    raise HTTPException(409, "Ce poste est réservé par un autre lecteur à cette heure.")

        if le_mien:
            souhait = int((_fin_creneau(le_mien["date_resa"], le_mien["heure_fin"]) - now).total_seconds() / 60)
        else:
            souhait = duree if duree is not None else reglages["kiosk_duree_session"]
        conso = quota(conn, usager_id, droits["quota_jour"], droits["quota_semaine"], now)
        if conso["reste"] < 1:
            raise HTTPException(409, f"Quota épuisé : {conso['reste_jour']} min restantes sur {conso['limite_jour']} "
                                     f"par jour, {conso['reste_semaine']} sur {conso['limite_semaine']} par semaine.")
        plafonds = [souhait, droits["duree_max"], conso["reste"]]
        suivants = [_fin_creneau(r["date_resa"], r["heure_debut"]) for r in autres
                    if _fin_creneau(r["date_resa"], r["heure_debut"]) > now]
        if suivants:
            avant_suivant = int((min(suivants) - now).total_seconds() / 60)
            if avant_suivant < TEMPS_UTILE_MIN:
                raise HTTPException(409, "Ce poste est réservé dans quelques minutes par un autre lecteur.")
            plafonds.append(avant_suivant)
        accordee = max(1, min(plafonds))
        fin = now + timedelta(minutes=accordee)

        applique = profil_applique(lire_profils(conn), poste["profil_filtrage"], droits["profil"])
        code_applique = applique["code"] if applique else None
        # Une session ouverte par un agent n'a pas de jeton : le poste l'obtient contre le code remis au lecteur.
        cur.execute("""
            INSERT INTO kiosk_sessions (poste_id, usager_id, debut, fin_prevue, jeton_hash,
                                        profil_code, reservation_id, origine)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (poste_id, usager_id, now, fin, None if agent else empreinte(jeton),
              code_applique, le_mien["id"] if le_mien else None, origine))
        session_id = cur.lastrowid
        cur.execute("UPDATE kiosk_postes SET statut='occupe', derniere_activite=%s WHERE id=%s", (now, poste_id))
        if le_mien:
            cur.execute("UPDATE kiosk_reservations SET statut='utilisee', session_id=%s, poste_id=%s WHERE id=%s",
                        (session_id, poste_id, le_mien["id"]))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
    journaliser(conn, "connexion", numero_carte=droits["numero"], usager_id=usager_id, poste_id=poste_id,
                session_id=session_id, adresse_ip=adresse_ip,
                details={"duree_minutes": accordee, "origine": origine, "profil": code_applique}, quand=now)
    return {"id": session_id, "jeton": None if agent else jeton, "fin_prevue": fin, "duree_minutes": accordee, "reprise": False,
            "profil_code": code_applique, "poste_nom": poste["nom"], "droits": droits,
            "quota_restant_jour": max(0, conso["reste_jour"] - accordee),
            "quota_restant_semaine": max(0, conso["reste_semaine"] - accordee),
            "reservation_id": le_mien["id"] if le_mien else None}


def _empreinte_code(session_id: int, code: str) -> str:
    return empreinte(f"{session_id}:{code}")


def code_de_session(conn, session_id: int, reglages: dict) -> dict:
    """Délivre un code à usage unique pour une session en cours : il remplace le précédent."""
    balayer(conn, reglages)
    code = f"{secrets.randbelow(10 ** 6):06d}"
    duree = reglages["kiosk_code_session_duree"]
    cur = conn.cursor()
    cur.execute("UPDATE kiosk_sessions SET code_hash=%s, code_expire=%s, code_essais=0 WHERE id=%s AND statut='en_cours'",
                (_empreinte_code(session_id, code), maintenant(reglages) + timedelta(minutes=duree), session_id))
    trouvee = cur.rowcount
    conn.commit()
    cur.close()
    if not trouvee:
        raise HTTPException(404, "Aucune session en cours sous ce numéro.")
    return {"code_poste": code, "code_valable_minutes": duree}


def remettre_session(conn, poste_id: int, code: str, reglages: dict) -> dict:
    """Échange le code saisi sur ce poste contre un jeton de session. Le code ne vaut qu'une fois, et que sur ce poste."""
    balayer(conn, reglages)
    now = maintenant(reglages)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, usager_id, fin_prevue, profil_code, code_hash, code_expire, code_essais FROM kiosk_sessions "
                "WHERE poste_id=%s AND statut='en_cours' FOR UPDATE", (poste_id,))
    session = cur.fetchone()
    jeton = None
    if session and session["code_hash"]:
        if session["code_expire"] <= now:
            cur.execute("UPDATE kiosk_sessions SET code_hash=NULL, code_expire=NULL WHERE id=%s", (session["id"],))
        elif secrets.compare_digest(_empreinte_code(session["id"], code), session["code_hash"]):
            jeton = nouveau_jeton()
            cur.execute("UPDATE kiosk_sessions SET jeton_hash=%s, code_hash=NULL, code_expire=NULL, code_essais=0 WHERE id=%s",
                        (empreinte(jeton), session["id"]))
        elif session["code_essais"] + 1 >= reglages["kiosk_tentatives_max"]:
            cur.execute("UPDATE kiosk_sessions SET code_hash=NULL, code_expire=NULL, code_essais=0 WHERE id=%s", (session["id"],))
        else:
            cur.execute("UPDATE kiosk_sessions SET code_essais=code_essais+1 WHERE id=%s", (session["id"],))
    conn.commit()
    cur.close()
    if not jeton:
        raise HTTPException(403, "Ce code est inconnu, expiré ou déjà utilisé. Demandez-en un nouveau à l'accueil.")
    return {"id": session["id"], "usager_id": session["usager_id"], "fin_prevue": session["fin_prevue"],
            "profil_code": session["profil_code"], "jeton": jeton}


def code_d_enrolement(conn, poste_id: int, reglages: dict) -> dict:
    """Délivre le code à saisir sur le poste : l'échange lui donnera son secret, que personne d'autre ne verra."""
    code = "".join(secrets.choice(ALPHABET_ENROLEMENT) for _ in range(LONGUEUR_ENROLEMENT))
    duree = reglages["kiosk_code_enrolement_duree"]
    cur = conn.cursor()
    cur.execute("SELECT id FROM kiosk_postes WHERE id=%s AND actif=1", (poste_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Poste introuvable")
    cur.execute("UPDATE kiosk_postes SET enrolement_hash=%s, enrolement_expire=%s WHERE id=%s",
                (empreinte(code), maintenant(reglages) + timedelta(minutes=duree), poste_id))
    conn.commit()
    cur.close()
    return {"code": code, "valable_minutes": duree}


def enroler_poste(conn, code: str, reglages: dict) -> dict:
    """Échange un code d'enrôlement contre le secret du poste : la base n'en garde que l'empreinte."""
    propre = code.strip().upper().replace(" ", "").replace("-", "")
    now = maintenant(reglages)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom FROM kiosk_postes WHERE enrolement_hash=%s AND enrolement_expire>%s AND actif=1 FOR UPDATE",
                (empreinte(propre), now))
    poste = cur.fetchone()
    secret = None
    if poste:
        secret = nouveau_jeton()
        cur.execute("UPDATE kiosk_postes SET secret_hash=%s, secret_cree_le=%s, enrolement_hash=NULL, enrolement_expire=NULL "
                    "WHERE id=%s", (empreinte(secret), now, poste["id"]))
    conn.commit()
    cur.close()
    if not poste:
        raise HTTPException(403, "Ce code d'enrôlement est inconnu, expiré ou déjà utilisé.")
    return {"secret": secret, "poste_id": poste["id"], "nom": poste["nom"]}


def revoquer_poste(conn, poste_id: int, reglages: dict, agent: str) -> None:
    """Le secret cesse aussitôt de valoir : la session en cours sur ce poste se ferme avec lui."""
    balayer(conn, reglages)
    cur = conn.cursor()
    cur.execute("UPDATE kiosk_postes SET secret_hash=NULL, secret_cree_le=NULL, enrolement_hash=NULL, enrolement_expire=NULL "
                "WHERE id=%s AND actif=1", (poste_id,))
    cur.execute("SELECT COUNT(*) FROM kiosk_postes WHERE id=%s AND actif=1", (poste_id,))
    existe = cur.fetchone()[0]
    cur.execute("SELECT id FROM kiosk_sessions WHERE poste_id=%s AND statut='en_cours'", (poste_id,))
    en_cours = cur.fetchone()
    conn.commit()
    cur.close()
    if not existe:
        raise HTTPException(404, "Poste introuvable")
    if en_cours:
        terminer_session(conn, en_cours[0], reglages, par=agent)


def terminer_session(conn, session_id: int, reglages: dict, par=None) -> int:
    now = maintenant(reglages)
    cur = conn.cursor()
    cur.execute("SELECT poste_id, usager_id, debut, statut FROM kiosk_sessions WHERE id=%s", (session_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Session introuvable")
    poste_id, usager_id, debut, statut = ligne
    if statut != "en_cours":
        cur.close()
        raise HTTPException(409, f"Session déjà {statut}")
    minutes = max(1, int((now - debut).total_seconds() / 60))
    cur.execute("UPDATE kiosk_sessions SET statut='terminee', fin_effective=%s, minutes_utilisees=%s, "
                "jeton_hash=NULL, code_hash=NULL, code_expire=NULL WHERE id=%s", (now, minutes, session_id))
    cur.execute("UPDATE kiosk_postes SET statut='libre', derniere_activite=%s WHERE id=%s", (now, poste_id))
    cur.close()
    journaliser(conn, "deconnexion", usager_id=usager_id, poste_id=poste_id, session_id=session_id,
                details={"minutes_utilisees": minutes, **({"par": par} if par else {})}, quand=now)
    return minutes


def prolonger_session(conn, session_id: int, minutes: int, reglages: dict, agent: str, forcer=False) -> datetime:
    balayer(conn, reglages)
    if not 1 <= minutes <= reglages["kiosk_duree_max"]:
        raise HTTPException(400, f"La prolongation doit rester entre 1 et {reglages['kiosk_duree_max']} minutes.")
    cur = conn.cursor()
    cur.execute("SELECT poste_id, usager_id, fin_prevue, statut FROM kiosk_sessions WHERE id=%s FOR UPDATE",
                (session_id,))
    ligne = cur.fetchone()
    if not ligne:
        conn.rollback(); cur.close()
        raise HTTPException(404, "Session introuvable")
    poste_id, usager_id, fin, statut = ligne
    if statut != "en_cours":
        conn.rollback(); cur.close()
        raise HTTPException(409, "Cette session n'est plus en cours.")
    nouvelle = fin + timedelta(minutes=minutes)
    cur.execute("""
        SELECT heure_debut FROM kiosk_reservations
        WHERE poste_id=%s AND statut='confirmee' AND usager_id<>%s
          AND TIMESTAMP(date_resa, heure_debut) >= %s AND TIMESTAMP(date_resa, heure_debut) < %s
        ORDER BY heure_debut LIMIT 1
    """, (poste_id, usager_id, fin, nouvelle))
    gene = cur.fetchone()
    if gene and not forcer:
        conn.rollback(); cur.close()
        heure = str(gene[0])[:5]
        raise HTTPException(409, f"Un autre lecteur a réservé ce poste à {heure}. Confirmez pour prolonger malgré tout.")
    cur.execute("UPDATE kiosk_sessions SET fin_prevue=%s, minutes_prolongees=COALESCE(minutes_prolongees,0)+%s "
                "WHERE id=%s", (nouvelle, minutes, session_id))
    cur.close()
    journaliser(conn, "prolongation", usager_id=usager_id, poste_id=poste_id, session_id=session_id,
                details={"minutes": minutes, "par": agent, "nouvelle_fin": nouvelle.isoformat()},
                quand=maintenant(reglages))
    return nouvelle


# ── Réservations ─────────────────────────────────────────────────────────────

def plages_ouverture(conn, site_id: int, jour: date) -> list:
    """Rend les plages d'ouverture du jour, [] si la bibliothèque est fermée, None si rien n'est saisi."""
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM fermetures_exceptionnelles "
                "WHERE (site_id=%s OR site_id IS NULL) AND date_debut<=%s AND date_fin>=%s", (site_id, jour, jour))
    if cur.fetchone()[0]:
        cur.close()
        return []
    cur.execute("SELECT COUNT(*) FROM horaires WHERE site_id=%s", (site_id,))
    if not cur.fetchone()[0]:
        cur.close()
        return None
    cur.execute("SELECT heure_ouverture, heure_fermeture FROM horaires WHERE site_id=%s AND jour_semaine=%s "
                "AND COALESCE(ferme,0)=0 AND heure_ouverture IS NOT NULL AND heure_fermeture IS NOT NULL "
                "ORDER BY heure_ouverture", (site_id, jour.isoweekday()))
    plages = cur.fetchall()
    cur.close()
    return plages


def postes_reservables(conn, site_id: int, verrou=False) -> list:
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT p.id, p.nom, p.emplacement, p.profil_filtrage FROM kiosk_postes p
        LEFT JOIN kiosk_profils f ON f.code = p.profil_filtrage
        WHERE p.site_id=%s AND p.actif=1 AND p.statut<>'hors_service' AND p.mode_acces<>'libre'
          AND COALESCE(f.sans_identification,0)=0
        ORDER BY p.nom {'FOR UPDATE' if verrou else ''}
    """, (site_id,))
    postes = cur.fetchall()
    cur.close()
    return postes


def creer_reservation(conn, usager_id: int, site_id: int, jour: date, debut: time, fin: time, reglages: dict,
                      poste_id=None, origine="portail", agent=False) -> dict:
    balayer(conn, reglages)
    now = maintenant(reglages)
    droits = droits_lecteur(conn, usager_id, reglages)
    if not droits["acces"]:
        raise HTTPException(403, droits["motif_refus"])
    if not agent and not reglages["kiosk_resa_active"]:
        raise HTTPException(409, "La réservation des postes n'est pas ouverte aux lecteurs.")
    t_debut, t_fin = datetime.combine(jour, debut), datetime.combine(jour, fin)
    if t_fin <= t_debut:
        raise HTTPException(400, "L'heure de fin doit suivre l'heure de début.")
    minutes = int((t_fin - t_debut).total_seconds() / 60)
    if not reglages["kiosk_duree_min"] <= minutes <= reglages["kiosk_duree_max"]:
        raise HTTPException(400, f"Un créneau dure de {reglages['kiosk_duree_min']} à "
                                 f"{reglages['kiosk_duree_max']} minutes.")
    if not agent:
        if t_debut < now:
            raise HTTPException(400, "Ce créneau est déjà passé.")
        if minutes > droits["duree_max"]:
            raise HTTPException(400, f"Votre profil limite un créneau à {droits['duree_max']} minutes.")
        if jour > now.date() + timedelta(days=reglages["kiosk_resa_horizon"]):
            raise HTTPException(400, f"La réservation s'ouvre {reglages['kiosk_resa_horizon']} jours à l'avance.")
    plages = plages_ouverture(conn, site_id, jour)
    if plages is not None and not any(o <= timedelta(hours=debut.hour, minutes=debut.minute)
                                      and timedelta(hours=fin.hour, minutes=fin.minute) <= f for o, f in plages):
        raise HTTPException(409, "La bibliothèque est fermée sur ce créneau.")

    cur = conn.cursor()
    try:
        candidats = postes_reservables(conn, site_id, verrou=True)
        if poste_id:
            candidats = [p for p in candidats if p["id"] == poste_id]
            if not candidats:
                raise HTTPException(409, "Ce poste ne se réserve pas.")
        if not candidats:
            raise HTTPException(409, "Aucun poste réservable sur ce site.")
        cur.execute("SELECT COUNT(*) FROM kiosk_reservations WHERE usager_id=%s AND date_resa=%s "
                    "AND statut='confirmee' AND heure_debut<%s AND heure_fin>%s", (usager_id, jour, fin, debut))
        if cur.fetchone()[0]:
            raise HTTPException(409, "Vous avez déjà une réservation sur ce créneau.")
        if not agent:
            cur.execute("SELECT COUNT(*) FROM kiosk_reservations WHERE usager_id=%s AND date_resa=%s "
                        "AND statut='confirmee'", (usager_id, jour))
            if cur.fetchone()[0] >= reglages["kiosk_resa_max_jour"]:
                raise HTTPException(409, f"Vous avez atteint {reglages['kiosk_resa_max_jour']} réservations pour ce jour.")
        retenu = None
        for p in candidats:
            cur.execute("SELECT COUNT(*) FROM kiosk_reservations WHERE poste_id=%s AND date_resa=%s "
                        "AND statut='confirmee' AND heure_debut<%s AND heure_fin>%s", (p["id"], jour, fin, debut))
            if not cur.fetchone()[0]:
                retenu = p
                break
        if not retenu:
            raise HTTPException(409, "Créneau déjà réservé pour ce poste." if poste_id
                                else "Aucun poste libre sur ce créneau.")
        cur.execute("INSERT INTO kiosk_reservations (poste_id, usager_id, site_id, date_resa, heure_debut, heure_fin, "
                    "origine) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (retenu["id"], usager_id, site_id, jour, debut, fin, origine))
        resa_id = cur.lastrowid
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
    return {"id": resa_id, "poste_id": retenu["id"], "poste_nom": retenu["nom"], "message": "Réservation créée"}


def disponibilites(conn, site_id: int, jour: date, duree, reglages: dict) -> dict:
    balayer(conn, reglages)
    now = maintenant(reglages)
    duree = duree or reglages["kiosk_duree_session"]
    plages = plages_ouverture(conn, site_id, jour)
    if plages is None:      # horaires non saisis : amplitude de la journée
        plages = [(timedelta(hours=8), timedelta(hours=20))]
    postes = postes_reservables(conn, site_id)
    cur = conn.cursor()
    cur.execute("SELECT poste_id, heure_debut, heure_fin FROM kiosk_reservations "
                "WHERE site_id=%s AND date_resa=%s AND statut='confirmee'", (site_id, jour))
    occupations = cur.fetchall()
    cur.close()
    pas = timedelta(minutes=max(5, reglages["kiosk_duree_min"]))
    longueur = timedelta(minutes=duree)
    creneaux = []
    for ouverture, fermeture in plages:
        t = ouverture
        while t + longueur <= fermeture:
            if datetime.combine(jour, time.min) + t >= now:
                libres = [p["id"] for p in postes
                          if not any(o[0] == p["id"] and o[1] < t + longueur and o[2] > t for o in occupations)]
                creneaux.append({"debut": _hhmm(t), "fin": _hhmm(t + longueur), "postes_libres": len(libres)})
            t += pas
    return {"date": jour.isoformat(), "duree": duree, "creneaux": creneaux,
            "postes": [{"id": p["id"], "nom": p["nom"], "emplacement": p["emplacement"]} for p in postes]}


def _hhmm(delta: timedelta) -> str:
    total = int(delta.total_seconds() / 60)
    return f"{total // 60:02d}:{total % 60:02d}"


# ── Crédits d'impression ─────────────────────────────────────────────────────

def cout_travail(pages: int, copies: int, couleur: bool, reglages: dict) -> int:
    unite = reglages["kiosk_impression_cout_couleur"] if couleur else reglages["kiosk_impression_cout_noir"]
    return pages * copies * unite


def solde_credits(conn, usager_id: int, reglages: dict, droits=None) -> int:
    """Rend le solde, après la remise à niveau du mois si elle reste à faire."""
    droits = droits or droits_lecteur(conn, usager_id, reglages)
    periode = maintenant(reglages).strftime("%Y-%m")
    dotation = droits["credits_categorie"]
    if dotation is None:
        dotation = reglages["kiosk_impression_dotation"]
    cur = conn.cursor()
    cur.execute("INSERT IGNORE INTO kiosk_usager_reglages (usager_id) VALUES (%s)", (usager_id,))
    cur.execute("SELECT solde_credits, dotation_periode FROM kiosk_usager_reglages WHERE usager_id=%s FOR UPDATE",
                (usager_id,))
    solde, deja = cur.fetchone()
    if deja != periode:
        apport = max(0, dotation - solde)
        cur.execute("UPDATE kiosk_usager_reglages SET solde_credits=solde_credits+%s, dotation_periode=%s "
                    "WHERE usager_id=%s", (apport, periode, usager_id))
        if apport:
            mouvement_credits(cur, usager_id, apport, "dotation", commentaire=f"Dotation de {periode}")
        solde += apport
    conn.commit()
    cur.close()
    return solde


def mouvement_credits(cur, usager_id: int, delta: int, motif: str, travail_id=None, agent=None, commentaire=None):
    cur.execute("INSERT INTO kiosk_credits_mouvements (usager_id, delta, motif, travail_id, agent, commentaire) "
                "VALUES (%s,%s,%s,%s,%s,%s)", (usager_id, delta, motif, travail_id, agent, commentaire))


def ajuster_credits(conn, usager_id: int, delta: int, reglages: dict, agent: str, commentaire=None) -> int:
    solde_credits(conn, usager_id, reglages)
    cur = conn.cursor()
    cur.execute("UPDATE kiosk_usager_reglages SET solde_credits=solde_credits+%s "
                "WHERE usager_id=%s AND solde_credits+%s>=0", (delta, usager_id, delta))
    if cur.rowcount == 0:
        conn.rollback(); cur.close()
        raise HTTPException(409, "Ce retrait rendrait le solde négatif.")
    mouvement_credits(cur, usager_id, delta, "ajustement", agent=agent, commentaire=commentaire)
    cur.execute("SELECT solde_credits FROM kiosk_usager_reglages WHERE usager_id=%s", (usager_id,))
    solde = cur.fetchone()[0]
    conn.commit()
    cur.close()
    return solde


def analyser_document(contenu: bytes) -> tuple:
    """Reconnaît le format aux premiers octets et compte les pages : (type, pages)."""
    if contenu[:5] == b"%PDF-":
        import io
        import pikepdf
        try:
            with pikepdf.open(io.BytesIO(contenu)) as pdf:
                return "application/pdf", len(pdf.pages)
        except pikepdf.PasswordError:
            raise HTTPException(400, "Ce PDF est protégé par un mot de passe : retirez la protection pour l'imprimer.")
        except pikepdf.PdfError:
            raise HTTPException(400, "Ce PDF est illisible.")
    if contenu[:3] == b"\xff\xd8\xff":
        return "image/jpeg", 1
    if contenu[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", 1
    raise HTTPException(400, "Format refusé : déposez un PDF, un JPEG ou un PNG.")


def deposer_document(conn, usager_id: int, nom_fichier: str, contenu: bytes, copies: int, couleur: bool,
                     recto_verso: bool, reglages: dict, origine="portail", poste_id=None) -> dict:
    if not reglages["kiosk_impression_active"]:
        raise HTTPException(409, "L'impression n'est pas ouverte.")
    droits = droits_lecteur(conn, usager_id, reglages)
    if not droits["acces"]:
        raise HTTPException(403, droits["motif_refus"])
    if not 1 <= copies <= COPIES_MAX:
        raise HTTPException(400, f"Le nombre de copies va de 1 à {COPIES_MAX}.")
    plafond = min(reglages["kiosk_impression_taille_max"], TAILLE_MAX_ABSOLUE_MO)
    if len(contenu) > plafond * 1024 * 1024:
        raise HTTPException(413, f"Ce document dépasse {plafond} Mo.")
    if not contenu:
        raise HTTPException(400, "Ce document est vide.")
    type_mime, pages = analyser_document(contenu)
    credits = cout_travail(pages, copies, couleur, reglages)
    nom = (nom_fichier or "document").replace("\\", "/").split("/")[-1][:200]
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO kiosk_impressions (usager_id, poste_id, origine, nom_fichier, type_mime, taille, contenu,
                                       pages, copies, couleur, recto_verso, credits, statut, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'en_attente',%s)
    """, (usager_id, poste_id, origine, nom, type_mime, len(contenu), contenu, pages, copies,
          int(couleur), int(recto_verso), credits, maintenant(reglages)))
    travail = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": travail, "nom_fichier": nom, "pages": pages, "copies": copies, "credits": credits,
            "statut": "en_attente"}


def lancer_impression(conn, travail_id: int, reglages: dict, usager_id=None, agent=None) -> dict:
    """Débite puis envoie à la file. Un envoi manqué rend les crédits : personne ne paie une page non sortie."""
    from services import impression_ipp as ipp
    if not reglages["kiosk_impression_active"]:
        raise HTTPException(409, "L'impression n'est pas ouverte.")
    url = reglages["kiosk_impression_url"]
    if not url:
        raise HTTPException(409, "Aucune file d'impression n'est configurée.")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, usager_id, nom_fichier, type_mime, contenu, copies, couleur, recto_verso, pages, statut "
                "FROM kiosk_impressions WHERE id=%s", (travail_id,))
    t = cur.fetchone()
    cur.close()
    if not t or (usager_id is not None and t["usager_id"] != usager_id):
        raise HTTPException(404, "Document introuvable")
    if t["statut"] not in ("en_attente", "erreur") or not t["contenu"]:
        raise HTTPException(409, "Ce document ne peut plus partir à l'impression.")
    credits = cout_travail(t["pages"], t["copies"], bool(t["couleur"]), reglages)
    solde_credits(conn, t["usager_id"], reglages)
    cur = conn.cursor()
    cur.execute("UPDATE kiosk_usager_reglages SET solde_credits=solde_credits-%s "
                "WHERE usager_id=%s AND solde_credits>=%s", (credits, t["usager_id"], credits))
    if cur.rowcount == 0:
        conn.rollback(); cur.close()
        raise HTTPException(409, f"Crédits insuffisants : ce document en demande {credits}.")
    mouvement_credits(cur, t["usager_id"], -credits, "debit", travail_id=travail_id, agent=agent)
    cur.execute("UPDATE kiosk_impressions SET statut='envoi', credits=%s, erreur=NULL, file_cups=%s WHERE id=%s",
                (credits, url, travail_id))
    conn.commit()
    try:
        numero = ipp.envoyer(url, reglages["kiosk_impression_utilisateur"], t["nom_fichier"], bytes(t["contenu"]),
                             t["type_mime"], copies=t["copies"], couleur=bool(t["couleur"]),
                             recto_verso=bool(t["recto_verso"]))
    except ipp.ErreurImpression as erreur:
        _rembourser(cur, t["usager_id"], credits, travail_id, str(erreur))
        cur.execute("UPDATE kiosk_impressions SET statut='erreur', erreur=%s WHERE id=%s", (str(erreur)[:500], travail_id))
        conn.commit()
        cur.close()
        raise HTTPException(502, f"{erreur} Vos crédits ne sont pas débités.")
    cur.execute("UPDATE kiosk_impressions SET statut='envoye', job_cups_id=%s, envoye_at=%s WHERE id=%s",
                (numero, maintenant(reglages), travail_id))
    conn.commit()
    cur.close()
    return {"id": travail_id, "statut": "envoye", "job_cups_id": numero, "credits": credits,
            "solde": solde_credits(conn, t["usager_id"], reglages)}


def _rembourser(cur, usager_id: int, credits: int, travail_id: int, commentaire: str, agent=None) -> None:
    cur.execute("UPDATE kiosk_usager_reglages SET solde_credits=solde_credits+%s WHERE usager_id=%s",
                (credits, usager_id))
    mouvement_credits(cur, usager_id, credits, "remboursement", travail_id=travail_id, agent=agent,
                      commentaire=commentaire[:255])


def actualiser_travail(conn, travail_id: int, reglages: dict) -> str:
    """Relit l'état du travail dans la file ; un travail abandonné par la file rend ses crédits."""
    from services import impression_ipp as ipp
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT usager_id, statut, job_cups_id, credits, file_cups FROM kiosk_impressions WHERE id=%s",
                (travail_id,))
    t = cur.fetchone()
    cur.close()
    if not t:
        raise HTTPException(404, "Document introuvable")
    if t["statut"] != "envoye" or not t["job_cups_id"]:
        return t["statut"]
    try:
        etat = ipp.etat_travail(t["file_cups"], reglages["kiosk_impression_utilisateur"], t["job_cups_id"])
    except ipp.ErreurImpression as erreur:
        raise HTTPException(502, str(erreur))
    if etat == "envoye":
        return etat
    cur = conn.cursor()
    if etat in ("annule", "erreur"):
        _rembourser(cur, t["usager_id"], t["credits"], travail_id, "Travail abandonné par la file")
    cur.execute("UPDATE kiosk_impressions SET statut=%s, termine_at=%s WHERE id=%s",
                (etat, maintenant(reglages), travail_id))
    conn.commit()
    cur.close()
    return etat
