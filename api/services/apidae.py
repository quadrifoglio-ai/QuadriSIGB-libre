"""Connecteur APIDAE de l'agenda : lecture d'une sélection, dépôt des événements.

L'adresse, le projet, la clé et la sélection se règlent dans Portail > Réglages : le
produit n'en contient aucun. Tant que ces réglages manquent, les routes le disent
et n'appellent rien. Le dépôt vers APIDAE suppose un droit d'écriture accordé par la
plateforme au projet de la collectivité : le connecteur envoie à l'adresse réglée,
et le fichier reste téléchargeable pour un dépôt manuel.
"""
import json

import httpx
from fastapi import HTTPException

import secret_box
from services import sortie_http

CLES = ("apidae_url_recherche", "apidae_projet_id", "apidae_cle_api", "apidae_selection_id",
        "apidae_url_ecriture", "apidae_jeton_ecriture")


def _reglages(conn) -> dict:
    cur = conn.cursor()
    marques = ",".join(["%s"] * len(CLES))
    cur.execute(f"SELECT cle, valeur FROM parametres_globaux WHERE cle IN ({marques})", CLES)
    valeurs = dict(cur.fetchall())
    cur.close()
    for secret in ("apidae_cle_api", "apidae_jeton_ecriture"):
        if valeurs.get(secret):
            valeurs[secret] = secret_box.decrypt(valeurs[secret])
    return valeurs


def _adresse_sure(url: str):
    """L'adresse se règle à l'écran et le serveur l'appelle avec la clé : elle reste publique."""
    try:
        sortie_http.verifier_adresse(url)
    except sortie_http.AdresseRefusee as refus:
        raise HTTPException(400, f"Adresse APIDAE refusée : {refus}")


def _lire_objets(reglages: dict, nombre=200) -> list:
    manquants = [c for c in ("apidae_url_recherche", "apidae_projet_id", "apidae_cle_api") if not reglages.get(c)]
    if manquants:
        raise HTTPException(400, "Raccordement APIDAE incomplet : renseignez l'adresse, le projet et la clé dans Portail > Réglages.")
    _adresse_sure(reglages["apidae_url_recherche"])
    requete = {"projetId": reglages["apidae_projet_id"], "apiKey": reglages["apidae_cle_api"],
               "first": 0, "count": nombre, "criteresQuery": "type:FETE_ET_MANIFESTATION"}
    if reglages.get("apidae_selection_id"):
        requete["selectionIds"] = [reglages["apidae_selection_id"]]
    try:
        reponse = httpx.get(reglages["apidae_url_recherche"], params={"query": json.dumps(requete)}, timeout=20)
    except httpx.HTTPError as souci:
        raise HTTPException(502, f"APIDAE ne répond pas : {type(souci).__name__}")
    if reponse.status_code >= 300:
        raise HTTPException(502, f"APIDAE a répondu {reponse.status_code}.")
    try:
        return reponse.json().get("objetsTouristiques") or []
    except ValueError:
        raise HTTPException(502, "La réponse d'APIDAE n'est pas lisible.")


def _texte(objet, *chemin):
    for morceau in chemin:
        if not isinstance(objet, dict):
            return None
        objet = objet.get(morceau)
    return objet


def _vers_evenement(objet: dict) -> dict | None:
    periodes = _texte(objet, "ouverture", "periodesOuvertures") or []
    periode = periodes[0] if periodes else {}
    debut = periode.get("dateDebut")
    titre = _texte(objet, "nom", "libelleFr")
    if not titre or not debut:
        return None
    heure = (periode.get("horaireOuverture") or "00:00:00")[:8]
    fin = periode.get("dateFin")
    heure_fin = (periode.get("horaireFermeture") or "23:59:00")[:8]
    illustrations = objet.get("illustrations") or []
    fichiers = illustrations[0].get("traductionFichiers") if illustrations else None
    return {
        "apidae_id": str(objet.get("id")),
        "titre": titre[:300],
        "description": _texte(objet, "presentation", "descriptifCourt", "libelleFr"),
        "date_debut": f"{debut} {heure}",
        "date_fin": f"{fin} {heure_fin}" if fin else None,
        "lieu": (_texte(objet, "localisation", "adresse", "commune", "nom") or "")[:255],
        "image_url": (fichiers[0].get("url") if fichiers else None),
    }


def essai(conn) -> dict:
    return {"ok": True, "objets_lus": len(_lire_objets(_reglages(conn), nombre=1))}


def importer(conn, login: str) -> dict:
    """Crée ou met à jour les événements ; un nouvel arrivant reste en brouillon, à relire."""
    objets = _lire_objets(_reglages(conn))
    crees, maj, ignores = 0, 0, 0
    cur = conn.cursor()
    for objet in objets:
        evt = _vers_evenement(objet)
        if not evt:
            ignores += 1
            continue
        cur.execute("SELECT id FROM ac_evenements WHERE apidae_id=%s", (evt["apidae_id"],))
        ligne = cur.fetchone()
        if ligne:
            cur.execute("UPDATE ac_evenements SET titre=%s, description=%s, date_debut=%s, date_fin=%s, lieu=%s, "
                        "image_url=COALESCE(%s, image_url) WHERE id=%s",
                        (evt["titre"], evt["description"], evt["date_debut"], evt["date_fin"], evt["lieu"],
                         evt["image_url"], ligne[0]))
            maj += 1
        else:
            cur.execute("INSERT INTO ac_evenements (titre, description, date_debut, date_fin, lieu, image_url, "
                        "apidae_id, statut, publier_site, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,'brouillon',0,%s)",
                        (evt["titre"], evt["description"], evt["date_debut"], evt["date_fin"], evt["lieu"],
                         evt["image_url"], evt["apidae_id"], login))
            crees += 1
    conn.commit()
    cur.close()
    return {"lus": len(objets), "crees": crees, "mis_a_jour": maj, "ignores": ignores}


def objets_a_exporter(conn) -> list:
    """Événements publiés de l'agenda, hors ceux qui viennent d'APIDAE."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT e.id, e.titre, e.description, e.date_debut, e.date_fin, e.lieu, e.image_url, s.ville,
                          s.adresse, s.code_postal
                   FROM ac_evenements e LEFT JOIN sites s ON s.id=e.site_id
                   WHERE e.statut='publie' AND e.publier_site=1 AND e.apidae_id IS NULL ORDER BY e.date_debut""")
    lignes = cur.fetchall()
    cur.close()
    return [{
        "type": "FETE_ET_MANIFESTATION",
        "identifiantLocal": str(e["id"]),
        "nom": {"libelleFr": e["titre"]},
        "presentation": {"descriptifCourt": {"libelleFr": e["description"] or ""}},
        "ouverture": {"periodesOuvertures": [{
            "dateDebut": e["date_debut"].strftime("%Y-%m-%d"),
            "dateFin": (e["date_fin"] or e["date_debut"]).strftime("%Y-%m-%d"),
            "horaireOuverture": e["date_debut"].strftime("%H:%M:%S"),
            "horaireFermeture": e["date_fin"].strftime("%H:%M:%S") if e["date_fin"] else None,
        }]},
        "localisation": {"adresse": {"adresse1": e["adresse"] or e["lieu"] or "", "codePostal": e["code_postal"] or "",
                                     "commune": {"nom": e["ville"] or ""}}},
        "illustrations": [{"traductionFichiers": [{"url": e["image_url"]}]}] if e["image_url"] else [],
    } for e in lignes]


def exporter(conn) -> dict:
    reglages = _reglages(conn)
    if not reglages.get("apidae_url_ecriture") or not reglages.get("apidae_jeton_ecriture"):
        raise HTTPException(400, "Dépôt APIDAE non réglé : renseignez l'adresse et le jeton d'écriture, "
                                 "ou téléchargez le fichier pour un dépôt manuel.")
    _adresse_sure(reglages["apidae_url_ecriture"])
    objets = objets_a_exporter(conn)
    try:
        reponse = httpx.post(reglages["apidae_url_ecriture"], json={"objets": objets}, timeout=30,
                             headers={"Authorization": f"Bearer {reglages['apidae_jeton_ecriture']}"})
    except httpx.HTTPError as souci:
        raise HTTPException(502, f"APIDAE ne répond pas : {type(souci).__name__}")
    if reponse.status_code >= 300:
        raise HTTPException(502, f"APIDAE a répondu {reponse.status_code}.")
    return {"deposes": len(objets)}
