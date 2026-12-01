"""Rapport de suivi de l'exploitation : disponibilité, tickets, respect des délais, correctifs.

Le rapport ne présente que des mesures. La disponibilité vient de la sonde extérieure : une période
sans mesure reste signalée par le taux de couverture et ne compte jamais comme du temps de service.
Les maintenances annoncées sortent du calcul et figurent au rapport.
"""
from __future__ import annotations

import csv
import html
import io
from datetime import date, datetime, timedelta

from services import guichet


def _borne(texte) -> datetime:
    if isinstance(texte, datetime):
        return texte
    if isinstance(texte, date):
        return datetime.combine(texte, datetime.min.time())
    try:
        return datetime.fromisoformat(str(texte))
    except ValueError:
        raise ValueError(f"Date illisible : {texte}")


def _lignes(conn, requete: str, *parametres) -> list[dict]:
    cur = conn.cursor(dictionary=True)
    cur.execute(requete, parametres)
    lignes = cur.fetchall()
    cur.close()
    return lignes


def _iso(valeur):
    return valeur.isoformat() if isinstance(valeur, (date, datetime)) else valeur


def disponibilite(conn, debut: datetime, fin: datetime) -> dict:
    """Mesure la disponibilité sur la période demandée, bornée à l'instant présent."""
    fin_mesure = min(fin, datetime.now())
    try:
        intervalle = max(1, int(guichet.reglage(conn, "sonde_intervalle_minutes", "5") or 5))
    except ValueError:
        intervalle = 5
    maintenances = _lignes(conn, "SELECT debut, fin, motif, annoncee_le FROM exploitation_maintenances "
                                 "WHERE fin>%s AND debut<%s ORDER BY debut", debut, fin)
    mesures = _lignes(conn, "SELECT horodatage, ok, detail FROM exploitation_sonde "
                            "WHERE horodatage>=%s AND horodatage<%s ORDER BY horodatage", debut, fin)
    hors_maintenance = [m for m in mesures
                        if not any(x["debut"] <= m["horodatage"] < x["fin"] for x in maintenances)]
    defauts = [m for m in hors_maintenance if not m["ok"]]
    # Fenêtre mesurable : la période, moins les maintenances annoncées.
    minutes = max(0.0, (fin_mesure - debut).total_seconds() / 60)
    for x in maintenances:
        a, b = max(x["debut"], debut), min(x["fin"], fin_mesure)
        if b > a:
            minutes -= (b - a).total_seconds() / 60
    attendues = int(minutes // intervalle)
    objectif_brut = guichet.reglage(conn, "disponibilite_objectif")
    objectif = float(objectif_brut.replace(",", ".")) if objectif_brut.strip() else None
    taux = round(100 * (1 - len(defauts) / len(hors_maintenance)), 3) if hors_maintenance else None

    incidents, courant = [], None
    for m in hors_maintenance:
        if not m["ok"]:
            if courant is None:
                courant = {"debut": m["horodatage"], "fin": m["horodatage"], "mesures": 0, "detail": m["detail"]}
            courant["fin"] = m["horodatage"]
            courant["mesures"] += 1
        elif courant:
            incidents.append(courant)
            courant = None
    if courant:
        incidents.append(courant)
    return {
        "mesures": len(hors_maintenance),
        "mesures_attendues": attendues,
        "couverture": round(100 * min(1, len(hors_maintenance) / attendues), 1) if attendues else None,
        "defauts": len(defauts),
        "minutes_indisponibles": len(defauts) * intervalle,
        "taux": taux,
        "objectif": objectif,
        "objectif_tenu": (taux >= objectif) if (taux is not None and objectif is not None) else None,
        "incidents": [{"debut": _iso(i["debut"]), "fin": _iso(i["fin"]), "minutes": i["mesures"] * intervalle,
                       "detail": i["detail"]} for i in incidents],
        "maintenances": [{k: _iso(v) for k, v in x.items()} for x in maintenances],
    }


def _anomalies(conn, debut: datetime, fin: datetime) -> list[dict]:
    """Rend les anomalies déclarées sur la période ou encore ouvertes à son début."""
    return _lignes(conn, "SELECT * FROM support_tickets WHERE nature=%s AND created_at<%s "
                         "AND (created_at>=%s OR resolu_le IS NULL OR resolu_le>=%s) ORDER BY created_at, id",
                   guichet.NATURE_ANOMALIE, fin, debut, debut)


def tickets(conn, debut: datetime, fin: datetime) -> dict:
    lignes = _anomalies(conn, debut, fin)
    par_gravite = {}
    for n in guichet.niveaux(conn):
        par_gravite[n["code"]] = {"libelle": n["libelle"], "declares": 0, "corriges": 0, "en_cours": 0,
                                  "accuses_tenus": 0, "accuses_depasses": 0, "corrections_tenues": 0,
                                  "corrections_depassees": 0, "retard_minutes": 0}
    for t in lignes:
        bloc = par_gravite.setdefault(t["gravite_initiale"] or t["gravite"] or "?", {
            "libelle": t["gravite"] or "?", "declares": 0, "corriges": 0, "en_cours": 0, "accuses_tenus": 0,
            "accuses_depasses": 0, "corrections_tenues": 0, "corrections_depassees": 0, "retard_minutes": 0})
        delais = guichet.etat_des_delais(t, min(fin, datetime.now()))
        if debut <= t["created_at"] < fin:
            bloc["declares"] += 1
        corrige = t["resolu_le"] and t["resolu_le"] < fin
        bloc["corriges"] += 1 if corrige else 0
        bloc["en_cours"] += 0 if corrige else 1
        accuse, correction = delais.get("accuse", {}), delais.get("correction", {})
        if accuse.get("tenu") is True:
            bloc["accuses_tenus"] += 1
        elif accuse.get("tenu") is False:
            bloc["accuses_depasses"] += 1
        if correction.get("tenu") is True:
            bloc["corrections_tenues"] += 1
        elif correction.get("tenu") is False:
            bloc["corrections_depassees"] += 1
            bloc["retard_minutes"] += correction.get("retard_minutes", 0)
    demandes = _lignes(conn, "SELECT COUNT(*) AS n, SUM(statut IN ('resolu','ferme')) AS clos FROM support_tickets "
                             "WHERE nature<>%s AND created_at>=%s AND created_at<%s",
                       guichet.NATURE_ANOMALIE, debut, fin)[0]
    return {"par_gravite": par_gravite,
            "ouverts_a_la_fin": sum(b["en_cours"] for b in par_gravite.values()),
            "autres_demandes": {"recues": int(demandes["n"] or 0), "closes": int(demandes["clos"] or 0)}}


def rapport(conn, debut, fin) -> dict:
    d, f = _borne(debut), _borne(fin)
    if f <= d:
        raise ValueError("La fin de la période doit suivre son début.")
    journal = _lignes(conn, "SELECT nature, issue, objet, duree_s, taille_octets, horodatage FROM exploitation_journal "
                            "WHERE horodatage>=%s AND horodatage<%s ORDER BY horodatage DESC", d, f)
    natures = {}
    for ligne in journal:
        bloc = natures.setdefault(ligne["nature"], {"reussies": 0, "echecs": 0, "derniere": None})
        bloc["reussies" if ligne["issue"] == "ok" else "echecs"] += 1
        bloc["derniere"] = bloc["derniere"] or _iso(ligne["horodatage"])
    return {
        "periode": {"debut": d.isoformat(), "fin": f.isoformat()},
        "disponibilite": disponibilite(conn, d, f),
        "tickets": tickets(conn, d, f),
        "correctifs": [{k: _iso(v) for k, v in x.items()} for x in _lignes(
            conn, "SELECT applique_le, composant, reference, gravite, description, version FROM exploitation_correctifs "
                  "WHERE applique_le>=%s AND applique_le<%s ORDER BY applique_le DESC", d.date(), f.date())],
        "versions": [{k: _iso(v) for k, v in x.items()} for x in _lignes(
            conn, "SELECT numero, nature, annoncee_le, preproduction_le, production_le, notes FROM exploitation_versions "
                  "WHERE production_le>=%s AND production_le<%s ORDER BY production_le DESC", d.date(), f.date())],
        "sauvegardes": natures,
    }


def anomalies_csv(conn, debut, fin) -> bytes:
    """Tableau détaillé : un ticket par ligne, chaque horodatage et le verdict de chaque délai."""
    d, f = _borne(debut), _borne(fin)
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";")
    ecrivain.writerow(["Ticket", "Titre", "Gravité déclarée", "Gravité actuelle", "Déclaré le", "Accusé le", "Accusé réputé",
                       "Échéance de l'accusé", "Pris en charge le", "Contournement le", "Corrigé le", "Clos le",
                       "Échéance de correction", "Suspension (min)", "Délai tenu", "Retard (min)"])
    for t in _anomalies(conn, d, f):
        delais = guichet.etat_des_delais(t, min(f, datetime.now()))
        correction = delais.get("correction", {})
        tenu = {True: "oui", False: "non", None: "en cours"}[correction.get("tenu")]
        ecrivain.writerow([t["id"], t["titre"], t["gravite_initiale"], t["gravite"], t["created_at"], t["accuse_le"],
                           "oui" if delais.get("accuse", {}).get("repute") else "non", t["echeance_accuse"],
                           t["pris_en_charge_le"], t["contournement_le"], t["resolu_le"], t["clos_le"],
                           correction.get("echeance"), t["suspension_minutes"], tenu, correction.get("retard_minutes", 0)])
    return ("﻿" + tampon.getvalue()).encode("utf-8")


def _duree(minutes: int) -> str:
    h, m = divmod(int(minutes), 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"


def rapport_html(r: dict) -> str:
    """Rend le rapport dans une page autonome, à conserver ou à joindre à un envoi."""
    e = html.escape
    d = r["disponibilite"]
    jour = lambda s: datetime.fromisoformat(s).strftime("%d/%m/%Y") if s else "—"
    instant = lambda s: datetime.fromisoformat(s).strftime("%d/%m/%Y %H:%M") if s else "—"
    taux = f"{d['taux']:.3f} %".replace(".", ",") if d["taux"] is not None else "aucune mesure"
    objectif = f"{d['objectif']:g} %".replace(".", ",") if d["objectif"] is not None else "non arrêté"
    couverture = f"{d['couverture']:g} %".replace(".", ",") if d["couverture"] is not None else "—"
    lignes_t = "".join(
        f"<tr><td>{e(b['libelle'])}</td><td>{b['declares']}</td><td>{b['corriges']}</td><td>{b['en_cours']}</td>"
        f"<td>{b['accuses_tenus']}/{b['accuses_tenus'] + b['accuses_depasses']}</td>"
        f"<td>{b['corrections_tenues']}/{b['corrections_tenues'] + b['corrections_depassees']}</td>"
        f"<td>{_duree(b['retard_minutes'])}</td></tr>" for b in r["tickets"]["par_gravite"].values())
    incidents = "".join(f"<tr><td>{instant(i['debut'])}</td><td>{instant(i['fin'])}</td><td>{_duree(i['minutes'])}</td>"
                        f"<td>{e(i['detail'] or '')}</td></tr>" for i in d["incidents"]) or '<tr><td colspan="4">Aucun défaut relevé.</td></tr>'
    maintenances = "".join(f"<tr><td>{instant(m['debut'])}</td><td>{instant(m['fin'])}</td><td>{e(m['motif'])}</td></tr>"
                           for m in d["maintenances"]) or '<tr><td colspan="3">Aucune.</td></tr>'
    correctifs = "".join(f"<tr><td>{jour(c['applique_le'])}</td><td>{e(c['composant'])}</td><td>{e(c['reference'] or '')}</td>"
                         f"<td>{e(c['gravite'] or '')}</td><td>{e(c['description'] or '')}</td></tr>"
                         for c in r["correctifs"]) or '<tr><td colspan="5">Aucun correctif sur la période.</td></tr>'
    versions = "".join(f"<tr><td>{e(v['numero'])}</td><td>{e(v['nature'])}</td><td>{jour(v['annoncee_le'])}</td>"
                       f"<td>{jour(v['preproduction_le'])}</td><td>{jour(v['production_le'])}</td></tr>"
                       for v in r["versions"]) or '<tr><td colspan="5">Aucune version livrée sur la période.</td></tr>'
    libelles = {"sauvegarde": "Sauvegardes", "depot_client": "Copies déposées chez le client", "essai_restauration": "Essais de restauration"}
    sauvegardes = "".join(f"<tr><td>{e(libelles.get(n, n))}</td><td>{b['reussies']}</td><td>{b['echecs']}</td><td>{instant(b['derniere'])}</td></tr>"
                          for n, b in r["sauvegardes"].items()) or '<tr><td colspan="4">Aucune opération consignée.</td></tr>'
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Rapport de suivi</title><style>
body{{font:14px/1.5 system-ui,sans-serif;color:#1f2937;max-width:960px;margin:2rem auto;padding:0 1rem}}
h1{{font-size:1.5rem}}h2{{font-size:1.1rem;margin-top:1.8rem}}table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #d1d5db;padding:.35rem .55rem;text-align:left;vertical-align:top}}th{{background:#f3f4f6}}
</style></head><body>
<h1>Rapport de suivi de l'exploitation</h1>
<p>Période du {instant(r['periode']['debut'])} au {instant(r['periode']['fin'])}.</p>
<h2>Disponibilité</h2>
<table><tr><th>Taux mesuré</th><th>Objectif</th><th>Temps d'indisponibilité</th><th>Mesures de la sonde</th><th>Couverture</th></tr>
<tr><td>{taux}</td><td>{objectif}</td><td>{_duree(d['minutes_indisponibles'])}</td><td>{d['mesures']} sur {d['mesures_attendues']} attendues</td><td>{couverture}</td></tr></table>
<h3>Défauts relevés</h3><table><tr><th>Début</th><th>Fin</th><th>Durée</th><th>Détail</th></tr>{incidents}</table>
<h3>Maintenances annoncées</h3><table><tr><th>Début</th><th>Fin</th><th>Motif</th></tr>{maintenances}</table>
<h2>Tickets et respect des délais</h2>
<table><tr><th>Gravité</th><th>Déclarés</th><th>Corrigés</th><th>En cours</th><th>Accusés dans le délai</th><th>Corrections dans le délai</th><th>Retard cumulé</th></tr>{lignes_t}</table>
<p>Autres demandes reçues : {r['tickets']['autres_demandes']['recues']}, dont {r['tickets']['autres_demandes']['closes']} closes.</p>
<h2>Correctifs de sécurité appliqués</h2>
<table><tr><th>Date</th><th>Composant</th><th>Référence</th><th>Gravité</th><th>Description</th></tr>{correctifs}</table>
<h2>Versions livrées</h2>
<table><tr><th>Version</th><th>Nature</th><th>Annoncée</th><th>Préproduction</th><th>Production</th></tr>{versions}</table>
<h2>Sauvegardes et restaurations</h2>
<table><tr><th>Opération</th><th>Réussies</th><th>Échecs</th><th>Dernière</th></tr>{sauvegardes}</table>
</body></html>"""


def periode_ecoulee(periodicite: str, aujourd_hui: date) -> tuple | None:
    """Rend la période qui vient de se clore, ou None si aucune ne se clôt aujourd'hui."""
    if aujourd_hui.day != 1:
        return None
    if periodicite == "mensuel":
        debut = (aujourd_hui - timedelta(days=1)).replace(day=1)
    elif periodicite == "trimestriel" and aujourd_hui.month in (1, 4, 7, 10):
        debut = (aujourd_hui - timedelta(days=80)).replace(day=1)
    else:
        return None
    return debut, aujourd_hui


def envoi_periodique(conn, aujourd_hui: date | None = None) -> bool:
    periode = periode_ecoulee(guichet.reglage(conn, "rapport_suivi_periodicite"), aujourd_hui or date.today())
    destinataires = guichet.reglage(conn, "rapport_suivi_destinataires")
    if not periode or not destinataires.strip():
        return False
    return not envoyer(conn, periode[0], periode[1], destinataires)


def envoyer(conn, debut, fin, destinataires: str) -> list[str]:
    """Envoie le rapport en pièce jointe et rend les motifs d'échec."""
    from services.notification_service import send_email
    d, f = _borne(debut), _borne(fin)
    page = rapport_html(rapport(conn, d, f)).encode("utf-8")
    nom = f"rapport_suivi_{d:%Y-%m-%d}_{(f - timedelta(days=1)):%Y-%m-%d}.html"
    corps = f"Vous trouverez ci-joint le rapport de suivi de la période du {d:%d/%m/%Y} au {(f - timedelta(days=1)):%d/%m/%Y}."
    echecs = []
    for adresse in {a.strip() for a in destinataires.split(",") if a.strip()}:
        motif = send_email(adresse, "Rapport de suivi de l'exploitation", corps, attachments=[(nom, page, "text/html")], habiller=False)
        if motif:
            echecs.append(motif)
    return echecs
