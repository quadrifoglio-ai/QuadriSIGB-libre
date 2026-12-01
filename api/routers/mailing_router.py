"""Mailing et lettre d'information : requêtes enregistrées, modèles, campagnes, publipostage."""
from __future__ import annotations

import csv
import io
import json
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from auth import get_current_user, require_module_admin
from db import get_db
from services import mailing, perimetre, notification_service as notif

router = APIRouter(prefix="/api/mailing", tags=["mailing"])
public_router = APIRouter(prefix="/api/public/mailing", tags=["mailing"])

TAILLE_MAX_PIECE = 10 * 1024 * 1024
SEPARATEURS = {"point-virgule": ";", "virgule": ",", "tabulation": "\t", "barre": "|"}


def _propre(ligne):
    return {k: (str(v) if hasattr(v, "isoformat") else v) for k, v in ligne.items()}


def _sites(conn, user):
    return perimetre.sites_du_compte(conn, user)


def _campagne(conn, user, campagne_id):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM mailing_campagnes WHERE id=%s", (campagne_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Campagne introuvable")
    if ligne["site_id"]:
        perimetre.exiger_site(conn, user, ligne["site_id"])
    return ligne


# ── Référentiels de l'écran ──────────────────────────────────────────────────

@router.get("/referentiels", summary="Valeurs proposées par les critères")
def referentiels(conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    filtre, valeurs = perimetre.clause_usagers(_sites(conn, user))
    cur = conn.cursor(dictionary=True)
    sortie = {}
    for cle, colonne in (("villes", "u.ville"), ("codes_postaux", "u.code_postal"), ("secteurs", "u.code_quartier")):
        cur.execute(f"SELECT DISTINCT {colonne} AS v FROM usagers u WHERE {colonne} IS NOT NULL AND {colonne}<>'' AND {filtre} ORDER BY v LIMIT 500", valeurs)
        sortie[cle] = [l["v"] for l in cur.fetchall()]
    cur.execute("SELECT code, libelle FROM referentiel_csp WHERE actif=1 ORDER BY position")
    sortie["csp"] = cur.fetchall()
    cur.execute("SELECT id, nom FROM types_abonnement WHERE actif=1 ORDER BY nom")
    sortie["abonnements"] = cur.fetchall()
    cur.execute("SELECT id, nom FROM sites WHERE actif=1 ORDER BY nom")
    sortie["sites"] = cur.fetchall()
    cur.execute("SELECT code, libelle FROM usager_champs WHERE systeme=0 AND actif=1 ORDER BY libelle")
    sortie["champs"] = cur.fetchall()
    cur.execute("SELECT id, libelle FROM portail_centres_interet WHERE actif=1 ORDER BY libelle")
    sortie["centres"] = cur.fetchall()
    cur.close()
    sortie["types_usager"] = [{"code": "individuel", "libelle": "Individuel"}, {"code": "collectivite", "libelle": "Collectivité"}]
    return sortie


class ApercuIn(BaseModel):
    criteres: dict = {}
    lettre_information: bool = True


@router.post("/apercu", summary="Dénombrer le public d'une requête")
def apercu(body: ApercuIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    sites = _sites(conn, user)
    comptes = mailing.compter(conn, body.criteres, sites)
    extrait = mailing.selection(conn, body.criteres, sites, body.lettre_information, limite=20)
    comptes["extrait"] = [{"id": d["id"], "numero": d["numero"], "nom": d["nom"], "prenom": d["prenom"],
                           "email": d["email"], "ville": d["ville"], "site_nom": d["site_nom"]} for d in extrait]
    return comptes


# ── Publipostage et export des destinataires ─────────────────────────────────

class ExportIn(BaseModel):
    criteres: dict = {}
    separateur: str = "point-virgule"
    joignables_seulement: bool = False


def _csv_public(lignes: list, separateur: str) -> bytes:
    tampon = io.StringIO()
    ecriture = csv.writer(tampon, delimiter=separateur, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    ecriture.writerow(["numero", "civilite_nom", "prenom", "courriel", "telephone", "adresse", "complement",
                       "code_postal", "ville", "categorie", "secteur", "bibliotheque"])
    for d in lignes:
        ecriture.writerow([d.get("numero"), d.get("nom") or d.get("raison_sociale"), d.get("prenom"), d.get("email"), d.get("telephone"),
                           d.get("adresse"), d.get("complement"), d.get("code_postal"), d.get("ville"), d.get("csp"),
                           d.get("code_quartier"), d.get("site_nom")])
    return b"\xef\xbb\xbf" + tampon.getvalue().encode("utf-8")


@router.post("/publipostage", summary="Fichier de publipostage, séparateur au choix")
def publipostage(body: ExportIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    separateur = SEPARATEURS.get(body.separateur)
    if not separateur:
        raise HTTPException(422, "Séparateur inconnu")
    sites = _sites(conn, user)
    if body.joignables_seulement:
        lignes = mailing.selection(conn, body.criteres, sites, False)
    else:
        clause, valeurs = mailing.clause_criteres(body.criteres, sites)
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT u.numero, u.nom, u.prenom, u.raison_sociale, u.email, u.telephone, u.adresse, u.complement, u.code_postal, u.ville, "
                    f"u.csp, u.code_quartier, s.nom AS site_nom FROM usagers u LEFT JOIN sites s ON s.id=u.site_id WHERE {clause} ORDER BY u.nom, u.prenom", valeurs)
        lignes = cur.fetchall()
        cur.close()
    notif_rapport(conn, user, "export", "Publipostage des lecteurs", len(lignes))
    return Response(content=_csv_public(lignes, separateur), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="publipostage.csv"'})


def notif_rapport(conn, user, sens, objet, reussies, refus=None, fichier=None):
    """Garde la trace d'un échange de données, avec le motif de chaque refus."""
    refus = refus or []
    cur = conn.cursor()
    cur.execute("INSERT INTO echanges_rapports (sens, objet, fichier, agent_login, nb_lignes, nb_reussies, nb_refus, detail) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (sens, objet, fichier, user.get("login", ""), reussies + len(refus), reussies, len(refus),
                 json.dumps(refus, ensure_ascii=False)))
    conn.commit()
    cur.close()


# ── Requêtes enregistrées ────────────────────────────────────────────────────

class RequeteIn(BaseModel):
    titre: str
    criteres: dict = {}
    site_id: Optional[int] = None


@router.get("/requetes", summary="Requêtes enregistrées")
def lister_requetes(conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    filtre, valeurs = perimetre.clause(_sites(conn, user), "site_id", avec_nul=True)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT * FROM mailing_requetes WHERE {filtre} ORDER BY titre", valeurs)
    lignes = [{**_propre(l), "criteres": json.loads(l["criteres"])} for l in cur.fetchall()]
    cur.close()
    return lignes


@router.post("/requetes", status_code=201, summary="Enregistrer une requête")
def creer_requete(body: RequeteIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    if not body.titre.strip():
        raise HTTPException(422, "Donnez un titre à la requête")
    site = perimetre.site_pour_creation(conn, user, body.site_id)
    cur = conn.cursor()
    cur.execute("INSERT INTO mailing_requetes (titre, criteres, site_id, cree_par) VALUES (%s,%s,%s,%s)",
                (body.titre.strip(), json.dumps(body.criteres, ensure_ascii=False), site, user.get("login", "")))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@router.put("/requetes/{requete_id}", summary="Modifier une requête")
def modifier_requete(requete_id: int, body: RequeteIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    _garde_requete(conn, user, requete_id)
    cur = conn.cursor()
    cur.execute("UPDATE mailing_requetes SET titre=%s, criteres=%s WHERE id=%s",
                (body.titre.strip(), json.dumps(body.criteres, ensure_ascii=False), requete_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/requetes/{requete_id}", status_code=204, summary="Retirer une requête")
def retirer_requete(requete_id: int, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    _garde_requete(conn, user, requete_id)
    cur = conn.cursor()
    cur.execute("DELETE FROM mailing_requetes WHERE id=%s", (requete_id,))
    conn.commit()
    cur.close()


def _garde_requete(conn, user, requete_id):
    cur = conn.cursor()
    cur.execute("SELECT site_id FROM mailing_requetes WHERE id=%s", (requete_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Requête introuvable")
    perimetre.exiger_site_de_l_objet(conn, user, ligne[0])


# ── Modèles ──────────────────────────────────────────────────────────────────

class ModeleIn(BaseModel):
    titre: str
    sujet: str
    corps: str
    usage_modele: str = "tous"
    actif: bool = True


@router.get("/modeles", summary="Modèles de courriel")
def lister_modeles(usage: Optional[str] = None, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    if usage:
        cur.execute("SELECT * FROM mailing_modeles WHERE actif=1 AND usage_modele IN (%s,'tous') ORDER BY titre", (usage,))
    else:
        cur.execute("SELECT * FROM mailing_modeles ORDER BY titre")
    lignes = cur.fetchall()
    cur.close()
    return lignes


@router.post("/modeles", status_code=201, summary="Ajouter un modèle")
def creer_modele(body: ModeleIn, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    if not body.titre.strip() or not body.sujet.strip():
        raise HTTPException(422, "Le titre et le sujet sont obligatoires")
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM mailing_modeles WHERE titre=%s", (body.titre.strip(),))
    if cur.fetchone():
        cur.close()
        raise HTTPException(409, "Un modèle porte déjà ce titre")
    cur.execute("INSERT INTO mailing_modeles (titre, sujet, corps, usage_modele, actif) VALUES (%s,%s,%s,%s,%s)",
                (body.titre.strip(), body.sujet, mailing.assainir(body.corps), body.usage_modele, int(body.actif)))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@router.put("/modeles/{modele_id}", summary="Modifier un modèle")
def modifier_modele(modele_id: int, body: ModeleIn, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("UPDATE mailing_modeles SET titre=%s, sujet=%s, corps=%s, usage_modele=%s, actif=%s WHERE id=%s",
                (body.titre.strip(), body.sujet, mailing.assainir(body.corps), body.usage_modele, int(body.actif), modele_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/modeles/{modele_id}", status_code=204, summary="Retirer un modèle")
def retirer_modele(modele_id: int, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM mailing_modeles WHERE id=%s", (modele_id,))
    conn.commit()
    cur.close()


# ── Campagnes ────────────────────────────────────────────────────────────────

class CampagneIn(BaseModel):
    titre: str
    sujet: str
    corps: str
    criteres: dict = {}
    requete_id: Optional[int] = None
    site_id: Optional[int] = None
    lettre_information: bool = True
    masquer_destinataires: bool = True
    expediteur_libelle: Optional[str] = None


@router.get("/campagnes", summary="Campagnes")
def lister_campagnes(conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    filtre, valeurs = perimetre.clause(_sites(conn, user), "site_id", avec_nul=True)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, titre, sujet, statut, total, envoyes, erreurs, lettre_information, masquer_destinataires, site_id, cree_par, created_at, lancee_le, terminee_le "
                f"FROM mailing_campagnes WHERE {filtre} ORDER BY id DESC LIMIT 200", valeurs)
    lignes = [_propre(l) for l in cur.fetchall()]
    cur.close()
    return lignes


@router.post("/campagnes", status_code=201, summary="Rédiger une campagne")
def creer_campagne(body: CampagneIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    if not body.titre.strip() or not body.sujet.strip() or not body.corps.strip():
        raise HTTPException(422, "Le titre, le sujet et le message sont obligatoires")
    site = perimetre.site_pour_creation(conn, user, body.site_id)
    cur = conn.cursor()
    cur.execute("INSERT INTO mailing_campagnes (titre, sujet, corps, criteres, requete_id, site_id, lettre_information, masquer_destinataires, expediteur_libelle, cree_par) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (body.titre.strip(), body.sujet.strip(), mailing.assainir(body.corps), json.dumps(body.criteres, ensure_ascii=False), body.requete_id, site,
                 int(body.lettre_information), int(body.masquer_destinataires), body.expediteur_libelle, user.get("login", "")))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@router.get("/campagnes/{campagne_id}", summary="Détail d'une campagne")
def lire_campagne(campagne_id: int, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    ligne = _campagne(conn, user, campagne_id)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, fichier, type_mime, taille, en_ligne FROM mailing_pieces WHERE campagne_id=%s", (campagne_id,))
    pieces = cur.fetchall()
    cur.execute("SELECT id, email, statut, erreur, envoye_le FROM mailing_destinataires WHERE campagne_id=%s ORDER BY statut='erreur' DESC, id LIMIT 500", (campagne_id,))
    destinataires = [_propre(l) for l in cur.fetchall()]
    cur.close()
    return {**_propre(ligne), "criteres": json.loads(ligne["criteres"]), "pieces": pieces, "destinataires": destinataires}


@router.put("/campagnes/{campagne_id}", summary="Modifier un brouillon")
def modifier_campagne(campagne_id: int, body: CampagneIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    if _campagne(conn, user, campagne_id)["statut"] != "brouillon":
        raise HTTPException(400, "Seul un brouillon se modifie")
    cur = conn.cursor()
    cur.execute("UPDATE mailing_campagnes SET titre=%s, sujet=%s, corps=%s, criteres=%s, requete_id=%s, lettre_information=%s, masquer_destinataires=%s, expediteur_libelle=%s WHERE id=%s",
                (body.titre.strip(), body.sujet.strip(), mailing.assainir(body.corps), json.dumps(body.criteres, ensure_ascii=False), body.requete_id,
                 int(body.lettre_information), int(body.masquer_destinataires), body.expediteur_libelle, campagne_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/campagnes/{campagne_id}", status_code=204, summary="Supprimer un brouillon")
def retirer_campagne(campagne_id: int, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    if _campagne(conn, user, campagne_id)["statut"] == "en_cours":
        raise HTTPException(400, "Interrompez d'abord cette campagne")
    cur = conn.cursor()
    cur.execute("DELETE FROM mailing_pieces WHERE campagne_id=%s", (campagne_id,))
    cur.execute("DELETE FROM mailing_destinataires WHERE campagne_id=%s", (campagne_id,))
    cur.execute("DELETE FROM mailing_campagnes WHERE id=%s", (campagne_id,))
    conn.commit()
    cur.close()


@router.post("/campagnes/{campagne_id}/pieces", status_code=201, summary="Joindre un fichier ou une image")
async def joindre_piece(campagne_id: int, en_ligne: bool = False, fichier: UploadFile = File(...),
                        conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    if _campagne(conn, user, campagne_id)["statut"] != "brouillon":
        raise HTTPException(400, "Seul un brouillon reçoit des pièces")
    contenu = await fichier.read()
    if len(contenu) > TAILLE_MAX_PIECE:
        raise HTTPException(413, "Fichier trop lourd : 10 Mo au plus")
    type_mime = fichier.content_type or "application/octet-stream"
    if en_ligne and not type_mime.startswith("image/"):
        raise HTTPException(422, "Seule une image s'insère dans le message")
    cur = conn.cursor()
    cur.execute("INSERT INTO mailing_pieces (campagne_id, fichier, type_mime, contenu, taille, en_ligne) VALUES (%s,%s,%s,%s,%s,%s)",
                (campagne_id, (fichier.filename or "piece")[:255], type_mime, contenu, len(contenu), int(en_ligne)))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant, "cid": f"cid:piece{identifiant}"}


@router.delete("/campagnes/{campagne_id}/pieces/{piece_id}", status_code=204, summary="Retirer une pièce")
def retirer_piece(campagne_id: int, piece_id: int, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    _campagne(conn, user, campagne_id)
    cur = conn.cursor()
    cur.execute("DELETE FROM mailing_pieces WHERE id=%s AND campagne_id=%s", (piece_id, campagne_id))
    conn.commit()
    cur.close()


def _envoyer_en_tache(campagne_id):
    connexion = notif.get_db_conn()
    try:
        mailing.traiter(connexion, campagne_id)
    finally:
        connexion.close()


@router.post("/campagnes/{campagne_id}/lancer", summary="Lancer l'envoi")
def lancer_campagne(campagne_id: int, taches: BackgroundTasks, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    if _campagne(conn, user, campagne_id)["statut"] != "brouillon":
        raise HTTPException(400, "Cette campagne a déjà été lancée")
    resultat = mailing.lancer(conn, campagne_id, _sites(conn, user))
    if not resultat["total"]:
        cur = conn.cursor()
        cur.execute("UPDATE mailing_campagnes SET statut='brouillon', lancee_le=NULL WHERE id=%s", (campagne_id,))
        conn.commit()
        cur.close()
        raise HTTPException(400, "Aucun destinataire joignable pour cette requête")
    taches.add_task(_envoyer_en_tache, campagne_id)
    return resultat


@router.post("/campagnes/{campagne_id}/interrompre", summary="Interrompre l'envoi")
def interrompre_campagne(campagne_id: int, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    _campagne(conn, user, campagne_id)
    cur = conn.cursor()
    cur.execute("UPDATE mailing_campagnes SET statut='interrompue' WHERE id=%s AND statut='en_cours'", (campagne_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.get("/campagnes/{campagne_id}/destinataires.csv", summary="Exporter la liste des destinataires")
def exporter_destinataires(campagne_id: int, separateur: str = "point-virgule", conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    ligne = _campagne(conn, user, campagne_id)
    sep = SEPARATEURS.get(separateur)
    if not sep:
        raise HTTPException(422, "Séparateur inconnu")
    if ligne["statut"] == "brouillon":
        lignes = mailing.selection(conn, json.loads(ligne["criteres"]), _sites(conn, user), bool(ligne["lettre_information"]))
    else:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT u.numero, u.nom, u.prenom, d.email, u.telephone, u.adresse, u.complement, u.code_postal, u.ville, u.csp, u.code_quartier, s.nom AS site_nom "
                    "FROM mailing_destinataires d LEFT JOIN usagers u ON u.id=d.usager_id LEFT JOIN sites s ON s.id=u.site_id WHERE d.campagne_id=%s ORDER BY d.id", (campagne_id,))
        lignes = cur.fetchall()
        cur.close()
    return Response(content=_csv_public(lignes, sep), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="destinataires_{campagne_id}.csv"'})


# ── Rapports d'échange ───────────────────────────────────────────────────────

@router.get("/echanges", summary="Rapports d'import et d'export")
def lister_echanges(conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM echanges_rapports ORDER BY id DESC LIMIT 100")
    lignes = []
    for ligne in cur.fetchall():
        ligne["detail"] = json.loads(ligne["detail"] or "[]")
        lignes.append(_propre(ligne))
    cur.close()
    return lignes


# ── Se désinscrire de la lettre, sans compte ni mot de passe ─────────────────

def _page_simple(titre, texte, formulaire=""):
    return HTMLResponse(f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titre}</title><style>body{{font-family:system-ui,sans-serif;max-width:32rem;margin:4rem auto;padding:0 1rem;color:#222}}button{{padding:.6rem 1.2rem;font-size:1rem}}</style></head>
<body><h1 style="font-size:1.4rem">{titre}</h1><p>{texte}</p>{formulaire}</body></html>""")


@public_router.get("/desinscription", include_in_schema=False)
def page_desinscription(lecteur: int, jeton: str):
    import hmac
    if not hmac.compare_digest(jeton, mailing.jeton_desinscription(lecteur)):
        return _page_simple("Lien non valable", "Ce lien de désinscription n'est pas valable.")
    formulaire = (f'<form method="post" action="/api/public/mailing/desinscription?lecteur={lecteur}&jeton={jeton}">'
                  '<button type="submit">Ne plus recevoir la lettre</button></form>')
    return _page_simple("Lettre d'information", "Confirmez que vous ne souhaitez plus recevoir la lettre d'information. "
                        "Les avis liés à vos emprunts continueront de vous parvenir.", formulaire)


@public_router.post("/desinscription", include_in_schema=False)
def desinscrire(lecteur: int, jeton: str, conn=Depends(get_db)):
    import hmac
    if not hmac.compare_digest(jeton, mailing.jeton_desinscription(lecteur)):
        return _page_simple("Lien non valable", "Ce lien de désinscription n'est pas valable.")
    cur = conn.cursor()
    cur.execute("UPDATE usagers SET accept_newsletter=0 WHERE id=%s", (lecteur,))
    conn.commit()
    cur.close()
    return _page_simple("C'est fait", "Vous ne recevrez plus la lettre d'information.")
