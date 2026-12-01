"""Guichet d'assistance : plages d'ouverture, échéances, décompte des délais, avis et alertes.

Une anomalie déclarée reçoit deux échéances dès sa déclaration : l'accusé de réception et la
correction. Chaque niveau de gravité porte ses délais et leur décompte, réglés à l'écran :
« continu » compte les heures de l'horloge, « plage » ne compte que les heures d'ouverture.

Un accusé absent à l'échéance vaut accusé acquis à cette échéance. Une suspension du fait de la
collectivité repousse l'échéance de sa durée. Un contournement requalifie l'anomalie en mineure :
l'échéance de correction devient celle du niveau mineur, et le rapport retient que le contournement
a tenu, ou non, l'échéance initiale.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, time, timedelta

from services.jours_feries import jours_feries

logger = logging.getLogger(__name__)

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
NATURE_ANOMALIE = "anomalie"


# ── Réglages ─────────────────────────────────────────────────────────────────

def reglage(conn, cle: str, defaut: str = "") -> str:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    cur.close()
    return (ligne[0] if ligne and ligne[0] is not None else defaut)


def lire_plages(conn) -> dict:
    """Rend {jour ISO: [[début, fin], …]}. Un réglage illisible vaut un guichet sans plage."""
    try:
        return {int(jour): valeur for jour, valeur in json.loads(reglage(conn, "guichet_plages", "{}")).items()}
    except (ValueError, AttributeError):
        logger.error("[guichet] plages d'ouverture illisibles")
        return {}


def valider_plages(brut) -> dict:
    """Contrôle une saisie de plages. Lève ValueError avec un motif lisible."""
    propre = {}
    for jour, plages in (brut or {}).items():
        numero = int(jour)
        if numero not in range(1, 8):
            raise ValueError("Le jour doit aller de 1 (lundi) à 7 (dimanche).")
        bornes = []
        for debut, fin in plages:
            d, f = _heure(debut), _heure(fin)
            if d >= f:
                raise ValueError(f"{JOURS[numero - 1].capitalize()} : l'heure de fin doit suivre l'heure de début.")
            bornes.append([d.strftime("%H:%M"), f.strftime("%H:%M")])
        if bornes:
            propre[str(numero)] = sorted(bornes)
    return propre


def _heure(texte: str) -> time:
    try:
        return datetime.strptime(str(texte).strip(), "%H:%M").time()
    except ValueError:
        raise ValueError(f"Heure illisible : {texte}. Écrivez-la ainsi : 09:00.")


def _feries(annee: int) -> set:
    return {date.fromisoformat(str(j["date"])) for j in jours_feries(annee)}


def est_ferie(jour: date) -> bool:
    return jour in _feries(jour.year)


def ouvert_a(plages: dict, instant: datetime) -> bool:
    if est_ferie(instant.date()):
        return False
    for debut, fin in plages.get(instant.isoweekday(), []):
        if _heure(debut) <= instant.time() < _heure(fin):
            return True
    return False


def plages_en_clair(plages: dict) -> str:
    """Rend la phrase affichée à l'agent, regroupant les jours consécutifs d'horaires identiques."""
    groupes = []
    for numero in range(1, 8):
        valeur = plages.get(numero)
        if not valeur:
            continue
        if groupes and groupes[-1][1] == numero - 1 and groupes[-1][2] == valeur:
            groupes[-1][1] = numero
        else:
            groupes.append([numero, numero, valeur])
    if not groupes:
        return "aucune plage d'ouverture réglée"
    morceaux = []
    for debut, fin, valeur in groupes:
        jours = JOURS[debut - 1] if debut == fin else f"du {JOURS[debut - 1]} au {JOURS[fin - 1]}"
        heures = " et ".join(f"de {_h(a)} à {_h(b)}" for a, b in valeur)
        morceaux.append(f"{jours} {heures}")
    return ", ".join(morceaux)


def _h(texte: str) -> str:
    h, m = texte.split(":")
    return f"{int(h)} h" if m == "00" else f"{int(h)} h {m}"


# ── Échéances ────────────────────────────────────────────────────────────────

def _ajouter_heures_de_plage(debut: datetime, minutes: float, plages: dict) -> datetime:
    """Avance d'un nombre de minutes d'ouverture. Sans plage, le décompte reste continu."""
    if not any(plages.values()):
        return debut + timedelta(minutes=minutes)
    instant, reste = debut, minutes
    for _ in range(400):
        jour = instant.date()
        if not est_ferie(jour):
            for a, b in sorted(plages.get(jour.isoweekday(), [])):
                ouverture = datetime.combine(jour, _heure(a))
                fermeture = datetime.combine(jour, _heure(b))
                depart = max(instant, ouverture)
                if depart >= fermeture:
                    continue
                disponible = (fermeture - depart).total_seconds() / 60
                if disponible >= reste:
                    return depart + timedelta(minutes=reste)
                reste -= disponible
                instant = fermeture
        instant = datetime.combine(jour + timedelta(days=1), time(0, 0))
    raise ValueError("Échéance incalculable : plages trop étroites.")


def _ajouter_jours_ouvrables(debut: datetime, jours: int) -> datetime:
    """Du lundi au samedi, fériés exclus : la définition légale du jour ouvrable."""
    instant, reste = debut, jours
    while reste > 0:
        instant += timedelta(days=1)
        if instant.isoweekday() != 7 and not est_ferie(instant.date()):
            reste -= 1
    return instant


def echeance(debut: datetime, valeur: float, unite: str, decompte: str, plages: dict) -> datetime:
    if unite == "jours_ouvrables":
        return _ajouter_jours_ouvrables(debut, int(valeur))
    if decompte == "plage":
        return _ajouter_heures_de_plage(debut, float(valeur) * 60, plages)
    return debut + timedelta(hours=float(valeur))


def niveaux(conn) -> list[dict]:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM guichet_niveaux ORDER BY position, code")
    lignes = cur.fetchall()
    cur.close()
    for ligne in lignes:
        ligne["accuse_heures"] = float(ligne["accuse_heures"])
    return lignes


def niveau(conn, code: str):
    return next((n for n in niveaux(conn) if n["code"] == code), None)


def echeances_du_ticket(conn, gravite: str, declare_le: datetime) -> tuple:
    """Rend (échéance de l'accusé, échéance de la correction) d'une anomalie."""
    n = niveau(conn, gravite)
    if not n:
        raise ValueError("Niveau de gravité inconnu.")
    plages = lire_plages(conn)
    return (echeance(declare_le, n["accuse_heures"], "heures", n["decompte"], plages),
            echeance(declare_le, n["correction_valeur"], n["correction_unite"], n["decompte"], plages))


# ── Lecture des délais ───────────────────────────────────────────────────────

def etat_des_delais(t: dict, maintenant: datetime | None = None) -> dict:
    """Rend, pour un ticket, l'état de l'accusé et de la correction. Vide hors anomalie."""
    if t.get("nature") != NATURE_ANOMALIE or not t.get("echeance_correction"):
        return {}
    maintenant = maintenant or datetime.now()
    accuse_echeance = t["echeance_accuse"]
    accuse_le = t.get("accuse_le")
    accuse = {
        "echeance": accuse_echeance,
        "le": accuse_le,
        "repute": bool(not accuse_le and maintenant >= accuse_echeance),
        "tenu": True if accuse_le is None and maintenant >= accuse_echeance else (accuse_le <= accuse_echeance if accuse_le else None),
    }
    fin = t.get("resolu_le")
    echeance_c = t["echeance_correction"]
    # Un ticket suspendu ne court plus : la suspension en cours repousse l'échéance affichée.
    if t.get("suspendu_depuis") and not fin:
        echeance_c = echeance_c + (maintenant - t["suspendu_depuis"])
    initiale = t.get("echeance_initiale")
    contournement = t.get("contournement_le")
    if fin:
        tenu = fin <= echeance_c
    elif t.get("suspendu_depuis"):
        tenu = None
    else:
        tenu = False if maintenant > echeance_c else None
    if contournement and initiale and contournement > initiale:
        tenu = False
    reference = fin or maintenant
    retard = max(0, int((reference - echeance_c).total_seconds() // 60))
    if t.get("suspendu_depuis") and not fin:
        retard = 0
    return {"accuse": accuse, "correction": {"echeance": echeance_c, "le": fin, "tenu": tenu, "retard_minutes": retard,
                                             "contournement_le": contournement, "echeance_initiale": initiale,
                                             "suspendu": bool(t.get("suspendu_depuis"))}}


# ── Avis ─────────────────────────────────────────────────────────────────────

def envoyer(destinataires, sujet: str, corps: str) -> list[str]:
    """Envoie un avis et rend les motifs d'échec. Un avis perdu n'interrompt jamais le traitement."""
    from services.notification_service import send_email
    echecs = []
    for adresse in {a.strip() for a in destinataires if a and a.strip()}:
        motif = send_email(adresse, sujet, corps, habiller=False)
        if motif:
            logger.warning("[guichet] avis non envoyé : %s", motif)
            echecs.append(motif)
    return echecs


def courriel_de_l_agent(conn, login: str):
    cur = conn.cursor()
    cur.execute("SELECT email FROM utilisateurs WHERE login=%s", (login,))
    ligne = cur.fetchone()
    cur.close()
    return ligne[0] if ligne else None


def alertes_d_echeance(conn, maintenant: datetime | None = None) -> int:
    """Alerte l'astreinte, une fois par ticket, à l'approche ou au dépassement d'une échéance."""
    maintenant = maintenant or datetime.now()
    adresse = reglage(conn, "guichet_courriel_astreinte")
    if not adresse:
        return 0
    try:
        marge = int(reglage(conn, "guichet_alerte_minutes", "30"))
    except ValueError:
        marge = 30
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, titre, gravite, echeance_correction FROM support_tickets "
                "WHERE nature=%s AND resolu_le IS NULL AND suspendu_depuis IS NULL AND alerte_le IS NULL "
                "AND echeance_correction IS NOT NULL AND gravite<>'mineur' AND echeance_correction <= %s",
                (NATURE_ANOMALIE, maintenant + timedelta(minutes=marge)))
    lignes = cur.fetchall()
    cur.close()
    for t in lignes:
        echecs = envoyer([adresse], f"Échéance du ticket {t['id']} : anomalie {t['gravite']}",
                         f"Le ticket {t['id']} ({t['titre']}) doit recevoir sa correction avant le "
                         f"{t['echeance_correction']:%d/%m/%Y à %H:%M}.")
        if not echecs:
            c = conn.cursor()
            c.execute("UPDATE support_tickets SET alerte_le=%s WHERE id=%s", (maintenant, t["id"]))
            conn.commit()
            c.close()
    return len(lignes)
