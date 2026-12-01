"""
Moteur de corrélation et de détection — supervision de sécurité de la solution.

Ce service est un « SIEM à l'échelle de la solution QuadriSIGB » : il surveille
en continu le journal d'audit de sécurité applicatif (`audit_securite`) et en
dérive des ALERTES graduées (info / alerte / critique) selon un catalogue de
règles paramétrables.

PÉRIMÈTRE ASSUMÉ, à ne jamais dépasser dans les libellés et la documentation :
la supervision porte sur les événements de sécurité PROPRES à la solution
(authentification, gestion des comptes, habilitations, exports). Elle ne prétend
pas remplacer le SIEM central du système d'information de l'acheteur, qui agrège
l'ensemble du SI. L'export JSON Lines du journal d'audit reste disponible pour
alimenter un tel collecteur externe.

Principes d'implémentation :
- chaque règle travaille sur une FENÊTRE GLISSANTE bornée (index sur
  `horodatage` et `action`), jamais sur toute la table ;
- une CLÉ D'IDEMPOTENCE (règle + entité + tranche temporelle) empêche de
  ré-émettre la même alerte à chaque passage du planificateur ;
- l'évaluation est ROBUSTE : l'échec d'une règle est journalisé mais ne bloque
  pas les autres.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime

from db import get_db_connection

logger = logging.getLogger("siem")

# Gravités ordonnées (pour l'IHM et les comparaisons).
GRAVITES = ("info", "alerte", "critique")

# --------------------------------------------------------------------------
# Catalogue des règles. `seuil` et `fenetre_minutes` constituent les valeurs
# PAR DÉFAUT ; elles sont surchargeables par exploitant via `siem_regles_config`.
# `gravite` est la gravité de base ; certaines règles escaladent en « critique »
# quand le volume dépasse largement le seuil (voir `_gravite_escalade`).
# --------------------------------------------------------------------------
REGLES = {
    "force_brute_compte": {
        "libelle": "Force brute sur un compte",
        "gravite": "alerte",
        "seuil": 5,
        "fenetre_minutes": 10,
        "description": (
            "Nombre élevé d'échecs d'authentification (auth.login.echec) visant "
            "un même identifiant sur une courte période. Signe une tentative de "
            "devinette de mot de passe ciblée. Escalade en « critique » au-delà "
            "du double du seuil."
        ),
    },
    "force_brute_ip": {
        "libelle": "Force brute distribuée depuis une IP",
        "gravite": "alerte",
        "seuil": 10,
        "fenetre_minutes": 10,
        "params": {"comptes_distincts_min": 3},
        "description": (
            "Nombreux échecs d'authentification depuis une même adresse IP visant "
            "plusieurs comptes différents. Signe un balayage d'identifiants "
            "(credential stuffing) depuis une source unique. Escalade en "
            "« critique » au-delà du double du seuil."
        ),
    },
    "verrous_serie": {
        "libelle": "Verrouillages de comptes en série",
        "gravite": "alerte",
        "seuil": 3,
        "fenetre_minutes": 10,
        "description": (
            "Plusieurs verrouillages de compte (auth.verrou) déclenchés dans une "
            "même fenêtre. Peut indiquer une attaque en cours à grande échelle ou "
            "un déni de service sur l'authentification."
        ),
    },
    "habilitation_rafale": {
        "libelle": "Rafale de changements d'habilitation",
        "gravite": "alerte",
        "seuil": 4,
        "fenetre_minutes": 10,
        "description": (
            "Un même acteur enchaîne les modifications d'habilitation "
            "(habilitation.modif) sur une courte période. Signal d'une élévation "
            "de privilèges suspecte ou d'un compte administrateur compromis."
        ),
    },
    "exports_massifs": {
        "libelle": "Exports de données massifs",
        "gravite": "alerte",
        "seuil": 5,
        "fenetre_minutes": 10,
        "description": (
            "Un même acteur déclenche de nombreux exports (export.donnees) sur une "
            "courte période. Signal possible d'exfiltration de données."
        ),
    },
    "admin_hors_heures": {
        "libelle": "Administration hors heures ouvrées",
        "gravite": "alerte",
        "seuil": 1,
        "fenetre_minutes": 15,
        "params": {
            "heure_debut": 7,
            "heure_fin": 20,
            "jours_ouvres": [1, 2, 3, 4, 5],  # 1 = lundi … 7 = dimanche (ISO)
        },
        "description": (
            "Action d'administration sensible (création/suppression de compte, "
            "modification d'habilitation) réalisée en dehors de la plage horaire "
            "ouvrée paramétrée. Une alerte par événement concerné."
        ),
    },
    "ip_inconnue": {
        "libelle": "Connexion depuis une IP jamais vue",
        "gravite": "info",
        "seuil": 1,
        "fenetre_minutes": 60,
        "description": (
            "Authentification réussie (auth.login.ok) depuis une adresse IP "
            "qui n'apparaît dans aucune connexion réussie antérieure de ce compte. "
            "Information de contexte : nouveau poste, télétravail, ou début de "
            "compromission. Une alerte par nouveau couple compte / IP."
        ),
    },
}


# ==========================================================================
# Configuration (fusion catalogue + surcharges exploitant)
# ==========================================================================
def charger_config(conn) -> dict:
    """Renvoie le catalogue des règles fusionné avec la table de configuration.

    Chaque entrée contient : code, libelle, gravite, description, actif, seuil,
    fenetre_minutes et params (dict). Les valeurs de `siem_regles_config`
    priment sur les défauts du catalogue."""
    surcharges = {}
    try:
        cur = conn.cursor()
        cur.execute("SELECT code, actif, seuil, fenetre_minutes, params FROM siem_regles_config")
        for code, actif, seuil, fenetre, params in cur.fetchall():
            surcharges[code] = {
                "actif": bool(actif),
                "seuil": int(seuil),
                "fenetre_minutes": int(fenetre),
                "params": json.loads(params) if params else {},
            }
        cur.close()
    except Exception as e:
        logger.warning("[siem] configuration non chargée, défauts utilisés : %s", e)

    fusion = {}
    for code, base in REGLES.items():
        s = surcharges.get(code, {})
        params = dict(base.get("params") or {})
        params.update(s.get("params") or {})
        fusion[code] = {
            "code": code,
            "libelle": base["libelle"],
            "gravite": base["gravite"],
            "description": base["description"],
            "actif": s.get("actif", True),
            "seuil": s.get("seuil", base["seuil"]),
            "fenetre_minutes": s.get("fenetre_minutes", base["fenetre_minutes"]),
            "params": params,
        }
    return fusion


def _tranche(fenetre_minutes: int, ref: datetime | None = None) -> int:
    """Numéro de tranche temporelle pour la clé d'idempotence : l'horloge est
    découpée en tranches de `fenetre_minutes`. Deux passages du planificateur
    dans la même tranche produisent la même clé, donc une seule alerte."""
    ref = ref or datetime.now()
    epoch_min = int(ref.timestamp() // 60)
    largeur = max(1, int(fenetre_minutes))
    return epoch_min // largeur


def _gravite_escalade(cfg: dict, valeur: int) -> str:
    """Escalade la gravité de base en « critique » quand le volume observé
    dépasse le double du seuil (règles de type force brute / rafale)."""
    base = cfg["gravite"]
    if base == "info":
        return "info"
    if valeur >= 2 * cfg["seuil"]:
        return "critique"
    return base


# ==========================================================================
# Règles de détection. Chacune renvoie une liste de dicts d'alerte candidats.
# Requêtes bornées sur une fenêtre glissante (INTERVAL … MINUTE) et indexées.
# ==========================================================================
def _regle_force_brute_compte(conn, cfg) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT acteur_login, COUNT(*) n, MAX(horodatage) dernier "
        "FROM audit_securite "
        "WHERE action='auth.login.echec' "
        "  AND horodatage >= NOW() - INTERVAL %s MINUTE "
        "  AND acteur_login <> '' "
        "GROUP BY acteur_login HAVING n >= %s",
        (cfg["fenetre_minutes"], cfg["seuil"]),
    )
    rows = cur.fetchall()
    cur.close()
    tr = _tranche(cfg["fenetre_minutes"])
    alertes = []
    for login, n, dernier in rows:
        gravite = _gravite_escalade(cfg, n)
        alertes.append({
            "regle": "force_brute_compte",
            "gravite": gravite,
            "titre": f"Force brute sur le compte « {login} »",
            "resume": (f"{n} échecs d'authentification en {cfg['fenetre_minutes']} min "
                       f"sur l'identifiant « {login} » (seuil {cfg['seuil']})."),
            "entite": login,
            "details": {"acteur_login": login, "nb_echecs": int(n),
                        "fenetre_minutes": cfg["fenetre_minutes"],
                        "dernier_echec": str(dernier)},
            "cle_idempotence": f"force_brute_compte|{login}|{tr}",
        })
    return alertes


def _regle_force_brute_ip(conn, cfg) -> list[dict]:
    comptes_min = int(cfg["params"].get("comptes_distincts_min", 3))
    cur = conn.cursor()
    cur.execute(
        "SELECT adresse_ip, COUNT(*) n, COUNT(DISTINCT acteur_login) nb_comptes "
        "FROM audit_securite "
        "WHERE action='auth.login.echec' "
        "  AND horodatage >= NOW() - INTERVAL %s MINUTE "
        "  AND adresse_ip <> '' "
        "GROUP BY adresse_ip HAVING n >= %s AND nb_comptes >= %s",
        (cfg["fenetre_minutes"], cfg["seuil"], comptes_min),
    )
    rows = cur.fetchall()
    cur.close()
    tr = _tranche(cfg["fenetre_minutes"])
    alertes = []
    for ip, n, nb_comptes in rows:
        gravite = _gravite_escalade(cfg, n)
        alertes.append({
            "regle": "force_brute_ip",
            "gravite": gravite,
            "titre": f"Balayage d'identifiants depuis {ip}",
            "resume": (f"{n} échecs d'authentification depuis {ip} sur "
                       f"{nb_comptes} comptes distincts en {cfg['fenetre_minutes']} min."),
            "entite": ip,
            "details": {"adresse_ip": ip, "nb_echecs": int(n),
                        "nb_comptes_distincts": int(nb_comptes),
                        "fenetre_minutes": cfg["fenetre_minutes"]},
            "cle_idempotence": f"force_brute_ip|{ip}|{tr}",
        })
    return alertes


def _regle_verrous_serie(conn, cfg) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) n, COUNT(DISTINCT cible) nb_cibles "
        "FROM audit_securite "
        "WHERE action='auth.verrou' "
        "  AND horodatage >= NOW() - INTERVAL %s MINUTE",
        (cfg["fenetre_minutes"],),
    )
    n, nb_cibles = cur.fetchone()
    cur.close()
    if not n or n < cfg["seuil"]:
        return []
    tr = _tranche(cfg["fenetre_minutes"])
    gravite = _gravite_escalade(cfg, n)
    return [{
        "regle": "verrous_serie",
        "gravite": gravite,
        "titre": "Verrouillages de comptes en série",
        "resume": (f"{n} verrouillages de compte en {cfg['fenetre_minutes']} min "
                   f"({nb_cibles} comptes concernés) — attaque possible."),
        "entite": "global",
        "details": {"nb_verrous": int(n), "nb_comptes": int(nb_cibles or 0),
                    "fenetre_minutes": cfg["fenetre_minutes"]},
        "cle_idempotence": f"verrous_serie|global|{tr}",
    }]


def _regle_rafale_par_acteur(conn, cfg, action: str, regle: str, titre_modele: str,
                             resume_modele: str) -> list[dict]:
    """Fabrique commune aux règles « rafale d'une action par un même acteur »
    (habilitation_rafale, exports_massifs)."""
    cur = conn.cursor()
    cur.execute(
        "SELECT acteur_login, COUNT(*) n, MAX(horodatage) dernier "
        "FROM audit_securite "
        "WHERE action=%s "
        "  AND horodatage >= NOW() - INTERVAL %s MINUTE "
        "  AND acteur_login <> '' "
        "GROUP BY acteur_login HAVING n >= %s",
        (action, cfg["fenetre_minutes"], cfg["seuil"]),
    )
    rows = cur.fetchall()
    cur.close()
    tr = _tranche(cfg["fenetre_minutes"])
    alertes = []
    for login, n, dernier in rows:
        gravite = _gravite_escalade(cfg, n)
        alertes.append({
            "regle": regle,
            "gravite": gravite,
            "titre": titre_modele.format(login=login),
            "resume": resume_modele.format(login=login, n=int(n),
                                           fenetre=cfg["fenetre_minutes"],
                                           seuil=cfg["seuil"]),
            "entite": login,
            "details": {"acteur_login": login, "nb_evenements": int(n),
                        "fenetre_minutes": cfg["fenetre_minutes"],
                        "dernier": str(dernier)},
            "cle_idempotence": f"{regle}|{login}|{tr}",
        })
    return alertes


def _regle_habilitation_rafale(conn, cfg) -> list[dict]:
    return _regle_rafale_par_acteur(
        conn, cfg, "habilitation.modif", "habilitation_rafale",
        "Rafale de changements d'habilitation par « {login} »",
        "{n} modifications d'habilitation par « {login} » en {fenetre} min "
        "(seuil {seuil}) — élévation de privilèges suspecte.",
    )


def _regle_exports_massifs(conn, cfg) -> list[dict]:
    return _regle_rafale_par_acteur(
        conn, cfg, "export.donnees", "exports_massifs",
        "Exports massifs par « {login} »",
        "{n} exports de données par « {login} » en {fenetre} min "
        "(seuil {seuil}) — exfiltration possible.",
    )


def _regle_admin_hors_heures(conn, cfg) -> list[dict]:
    """Actions d'administration sensibles hors de la plage ouvrée paramétrée.
    Filtrage de la plage horaire en Python pour rester lisible et paramétrable
    ; requête bornée à la fenêtre glissante. Une alerte par événement."""
    heure_debut = int(cfg["params"].get("heure_debut", 7))
    heure_fin = int(cfg["params"].get("heure_fin", 20))
    jours = set(cfg["params"].get("jours_ouvres", [1, 2, 3, 4, 5]))
    actions = ("compte.creation", "compte.suppression", "habilitation.modif")
    cur = conn.cursor()
    cur.execute(
        "SELECT id, horodatage, acteur_login, action, cible, adresse_ip "
        "FROM audit_securite "
        "WHERE action IN (%s, %s, %s) "
        "  AND horodatage >= NOW() - INTERVAL %s MINUTE",
        (*actions, cfg["fenetre_minutes"]),
    )
    rows = cur.fetchall()
    cur.close()
    alertes = []
    for ev_id, horo, login, action, cible, ip in rows:
        if not isinstance(horo, datetime):
            continue
        iso_jour = horo.isoweekday()  # 1 = lundi … 7 = dimanche
        hors = (iso_jour not in jours) or not (heure_debut <= horo.hour < heure_fin)
        if not hors:
            continue
        alertes.append({
            "regle": "admin_hors_heures",
            "gravite": cfg["gravite"],
            "titre": f"Administration hors heures ouvrées ({action})",
            "resume": (f"Action « {action} » par « {login or '?'} » le "
                       f"{horo:%d/%m/%Y à %H:%M} (cible : {cible or '—'}), "
                       "hors plage ouvrée."),
            "entite": login or ip or "?",
            "details": {"evenement_id": int(ev_id), "action": action,
                        "acteur_login": login, "cible": cible,
                        "adresse_ip": ip, "horodatage": str(horo)},
            "cle_idempotence": f"admin_hors_heures|{ev_id}",
        })
    return alertes


def _regle_ip_inconnue(conn, cfg) -> list[dict]:
    """Connexion réussie depuis une IP jamais vue pour ce compte.
    Pour chaque connexion réussie récente, on vérifie qu'aucune connexion
    réussie ANTÉRIEURE du même compte ne provient de la même IP. Requête de
    contexte bornée par la fenêtre ; sous-requête indexée sur (action, acteur)."""
    cur = conn.cursor()
    cur.execute(
        "SELECT a.id, a.horodatage, a.acteur_login, a.adresse_ip "
        "FROM audit_securite a "
        "WHERE a.action='auth.login.ok' "
        "  AND a.horodatage >= NOW() - INTERVAL %s MINUTE "
        "  AND a.adresse_ip <> '' AND a.acteur_login <> '' "
        "  AND NOT EXISTS ("
        "     SELECT 1 FROM audit_securite b "
        "     WHERE b.action='auth.login.ok' "
        "       AND b.acteur_login = a.acteur_login "
        "       AND b.adresse_ip = a.adresse_ip "
        "       AND b.id < a.id)",
        (cfg["fenetre_minutes"],),
    )
    rows = cur.fetchall()
    cur.close()
    alertes = []
    for ev_id, horo, login, ip in rows:
        alertes.append({
            "regle": "ip_inconnue",
            "gravite": "info",
            "titre": f"Nouvelle IP pour le compte « {login} »",
            "resume": (f"Connexion réussie de « {login} » depuis {ip}, "
                       "adresse jamais observée pour ce compte."),
            "entite": login,
            "details": {"acteur_login": login, "adresse_ip": ip,
                        "evenement_id": int(ev_id), "horodatage": str(horo)},
            # Une seule alerte par couple compte / IP (pas de tranche temporelle).
            "cle_idempotence": f"ip_inconnue|{login}|{ip}",
        })
    return alertes


# Table de dispatch règle -> fonction.
_EXECUTEURS = {
    "force_brute_compte": _regle_force_brute_compte,
    "force_brute_ip": _regle_force_brute_ip,
    "verrous_serie": _regle_verrous_serie,
    "habilitation_rafale": _regle_habilitation_rafale,
    "exports_massifs": _regle_exports_massifs,
    "admin_hors_heures": _regle_admin_hors_heures,
    "ip_inconnue": _regle_ip_inconnue,
}


# ==========================================================================
# Création d'alerte (idempotente) + notification
# ==========================================================================
def _inserer_alerte(conn, a: dict) -> bool:
    """Insère une alerte si sa clé d'idempotence est nouvelle.
    Renvoie True si une NOUVELLE ligne a été créée, False si déjà présente."""
    cur = conn.cursor()
    cur.execute(
        "INSERT IGNORE INTO alertes_securite "
        "(regle, gravite, titre, resume, entite, details, cle_idempotence) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (
            a["regle"], a["gravite"], a["titre"][:200],
            (a.get("resume") or "")[:500], (a.get("entite") or "")[:255],
            json.dumps(a.get("details") or {}, ensure_ascii=False),
            a["cle_idempotence"][:255],
        ),
    )
    cree = cur.rowcount == 1
    if cree:
        alerte_id = cur.lastrowid
    conn.commit()
    cur.close()
    if cree:
        a["id"] = alerte_id
    return cree


def _emails_admins_securite(conn) -> list[str]:
    """Destinataires des alertes : administrateurs généraux actifs disposant d'un
    e-mail. Une boîte de sécurité dédiée peut être imposée par variable
    d'environnement `SIEM_ALERTE_EMAIL` (prioritaire, sans exclure les autres).

    Deux garde-fous encadrent cette liste. `SIEM_NOTIFICATION=0` la vide, ce qui laisse
    les alertes s'inscrire à la supervision sans qu'aucun courriel parte : c'est le
    réglage d'une instance de démonstration. `SIEM_DOMAINES_AUTORISES` restreint
    l'envoi aux domaines énumérés, séparés par des virgules.

    Le 3 septembre 2026, une instance de démonstration a écrit à trois professionnels
    dont les adresses réelles avaient servi à peupler ses comptes administrateurs. Un
    jeu de démonstration n'est pas un carnet d'adresses.
    """
    if (os.getenv("SIEM_NOTIFICATION") or "1").strip() in ("0", "non", "false"):
        return []
    emails = []
    dedie = (os.getenv("SIEM_ALERTE_EMAIL") or "").strip()
    if dedie:
        emails.append(dedie)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT email FROM utilisateurs "
            "WHERE role='admin_general' AND actif=1 AND email <> ''"
        )
        emails.extend(r[0] for r in cur.fetchall() if r[0])
        cur.close()
    except Exception as e:
        logger.warning("[siem] destinataires non résolus : %s", e)
    autorises = [d.strip().lower() for d in
                 (os.getenv("SIEM_DOMAINES_AUTORISES") or "").split(",") if d.strip()]
    if autorises:
        gardes = [e for e in emails
                  if any(e.lower().endswith("@" + d) for d in autorises)]
        if len(gardes) < len(emails):
            logger.warning("[siem] %s destinataire(s) écarté(s) : domaine non autorisé.",
                           len(emails) - len(gardes))
        emails = gardes
    # Dédoublonnage en conservant l'ordre.
    vus, uniques = set(), []
    for e in emails:
        if e not in vus:
            vus.add(e)
            uniques.append(e)
    return uniques


def _notifier(conn, a: dict) -> None:
    """Notifie sobrement les administrateurs sécurité d'une alerte de gravité
    « alerte » ou « critique ». Sans divulguer de secret : on ne cite que le
    type d'événement, l'entité concernée et l'invitation à consulter la
    supervision. Marque l'alerte comme notifiée. Ne lève jamais."""
    if a["gravite"] not in ("alerte", "critique"):
        return
    try:
        from services.notification_service import send_email
    except Exception as e:
        logger.warning("[siem] service de notification indisponible : %s", e)
        return

    destinataires = _emails_admins_securite(conn)
    if not destinataires:
        logger.info("[siem] alerte #%s sans destinataire de notification.", a.get("id"))
        return

    nom_bib = os.getenv("NOM_BIBLIOTHEQUE", "QuadriSIGB")
    sujet = f"[{nom_bib} — Sécurité] {a['gravite'].upper()} : {a['titre']}"
    corps = (
        "Alerte de la supervision de sécurité de la solution.\n\n"
        f"Gravité   : {a['gravite']}\n"
        f"Règle     : {a['regle']}\n"
        f"Objet     : {a['titre']}\n"
        f"Détail    : {a.get('resume') or ''}\n"
        f"Entité    : {a.get('entite') or '—'}\n"
        f"Horodatage: {datetime.now():%d/%m/%Y %H:%M}\n\n"
        "Consultez la supervision de sécurité (espace d'administration) pour "
        "prendre en compte et traiter cette alerte.\n\n"
        "Ce message est émis automatiquement ; il ne contient aucun secret."
    )
    envoyes = 0
    for dest in destinataires:
        try:
            # Alerte technique destinée à l'exploitant : pas d'habillage public.
            err = send_email(dest, sujet, corps, habiller=False)
            if err:
                logger.warning("[siem] notification à %s non émise : %s", dest, err)
            else:
                envoyes += 1
        except Exception as e:
            logger.warning("[siem] échec d'envoi à %s : %s", dest, e)

    try:
        cur = conn.cursor()
        cur.execute("UPDATE alertes_securite SET notifiee=1 WHERE id=%s", (a.get("id"),))
        conn.commit()
        cur.close()
    except Exception as e:
        logger.warning("[siem] marquage 'notifiee' impossible : %s", e)
    if envoyes:
        logger.info("[siem] alerte #%s notifiée à %s destinataire(s).", a.get("id"), envoyes)


# ==========================================================================
# Boucle d'évaluation
# ==========================================================================
def evaluer(conn=None, notifier: bool = True) -> dict:
    """Évalue toutes les règles actives sur les événements récents.

    Robuste : l'échec d'une règle est journalisé mais n'interrompt pas les
    autres. Renvoie un bilan {nouvelles, par_regle, evaluees, erreurs}."""
    own = False
    if conn is None:
        conn = get_db_connection()
        own = True
    bilan = {"nouvelles": 0, "par_regle": {}, "evaluees": 0, "erreurs": {}}
    try:
        cfgs = charger_config(conn)
        for code, cfg in cfgs.items():
            if not cfg["actif"]:
                continue
            executeur = _EXECUTEURS.get(code)
            if not executeur:
                continue
            bilan["evaluees"] += 1
            try:
                candidats = executeur(conn, cfg)
            except Exception as e:
                logger.error("[siem] règle %s en échec : %s", code, e)
                bilan["erreurs"][code] = str(e)
                continue
            nouvelles = 0
            for a in candidats:
                try:
                    if _inserer_alerte(conn, a):
                        nouvelles += 1
                        if notifier:
                            _notifier(conn, a)
                except Exception as e:
                    logger.error("[siem] création d'alerte %s en échec : %s", code, e)
            if nouvelles:
                bilan["par_regle"][code] = nouvelles
                bilan["nouvelles"] += nouvelles
        logger.info("[siem] évaluation : %s nouvelle(s) alerte(s) sur %s règle(s).",
                    bilan["nouvelles"], bilan["evaluees"])
        return bilan
    finally:
        if own:
            try:
                conn.close()
            except Exception:
                pass


def compter_alertes_ouvertes(conn) -> dict:
    """Compteur d'alertes ouvertes par gravité (indicateur pour l'IHM).
    Renvoie {total, info, alerte, critique}."""
    resultat = {"total": 0, "info": 0, "alerte": 0, "critique": 0}
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT gravite, COUNT(*) FROM alertes_securite "
            "WHERE statut='ouverte' GROUP BY gravite"
        )
        for gravite, n in cur.fetchall():
            resultat[gravite] = int(n)
            resultat["total"] += int(n)
        cur.close()
    except Exception as e:
        logger.warning("[siem] comptage des alertes ouvertes impossible : %s", e)
    return resultat
