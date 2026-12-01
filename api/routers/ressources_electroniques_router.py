"""Ressources électroniques : bouquets, titres, champs locaux, imports.

Tout le routeur est gardé par le module « Ressources électroniques » : quand il
est éteint, ces adresses n'existent pas. La garde est posée sur le routeur et non
route par route, pour qu'un ajout ultérieur soit protégé sans qu'on y pense.

Les droits suivent l'usage : consulter la base de connaissance est ouvert à tout
agent, parce qu'un bibliothécaire de banque de prêt a besoin de savoir si un
titre est accessible. Décrire, importer et activer relèvent de l'administration
du module.
"""

from typing import List, Optional

import re

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from auth import get_current_user, require_module_admin
from db import get_db
from services import audit_service, bacon, kbart, re_acquisitions, re_licences, resolveur
from services import ressources_electroniques as re_svc
from services.modules import exige_module

router = APIRouter(
    prefix="/api/re",
    tags=["ressources-electroniques"],
    dependencies=[Depends(exige_module("ressources_electroniques"))],
)

admin_re = require_module_admin("ressources_electroniques")

# Un fichier KBART de bouquet complet dépasse rarement quelques mégaoctets.
# La borne est là pour qu'un dépôt accidentel ne consomme pas la mémoire du
# service, et elle est annoncée dans le message d'erreur.
TAILLE_MAX_FICHIER = 64 * 1024 * 1024

STATUTS = ("non_actif", "en_test", "actif")
ACQUISITIONS = ("abonnement", "achat_perenne", "licence_nationale", "libre_acces")
# Comment le lecteur atteint la ressource. « proxy_inverse » est le seul mode qui
# transforme le lien servi : les autres décrivent une reconnaissance en amont.
MODES_ACCES = ("non_precise", "ip", "cas", "shibboleth", "proxy_inverse")


# ── Schémas ───────────────────────────────────────────────────────────────────

class BouquetIn(BaseModel):
    identifiant: str = Field(min_length=1, max_length=200)
    nom: str = Field(min_length=1, max_length=300)
    nom_affiche: Optional[str] = Field(default=None, max_length=300)
    fournisseur_id: Optional[int] = None
    type_publication: str = "serial"
    statut: str = "non_actif"
    acquisition: str = "abonnement"
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    priorite: int = 0
    cout_annuel: Optional[float] = Field(default=None, ge=0,
                                         description="Coût annuel TTC, base du coût par usage")
    maj_automatique: bool = True
    mode_acces: str = "non_precise"
    url_proxy: Optional[str] = Field(default=None, max_length=500)
    note_acces: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = None


class BouquetMaj(BaseModel):
    nom: Optional[str] = Field(default=None, max_length=300)
    nom_affiche: Optional[str] = Field(default=None, max_length=300)
    fournisseur_id: Optional[int] = None
    type_publication: Optional[str] = None
    statut: Optional[str] = None
    acquisition: Optional[str] = None
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    priorite: Optional[int] = None
    cout_annuel: Optional[float] = Field(default=None, ge=0)
    maj_automatique: Optional[bool] = None
    mode_acces: Optional[str] = None
    url_proxy: Optional[str] = Field(default=None, max_length=500)
    note_acces: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = None


class TitreMaj(BaseModel):
    selectionne: Optional[bool] = None
    notice_id: Optional[int] = None


class SelectionEnMasse(BaseModel):
    selectionne: bool
    titre_ids: Optional[List[int]] = None
    tous: bool = False


class ChampLocalIn(BaseModel):
    cle: str = Field(min_length=1, max_length=80)
    valeur: Optional[str] = None


class ImportBaconIn(BaseModel):
    identifiant: str = Field(min_length=1, max_length=200)
    retirer_absents: bool = True


class FournisseurIn(BaseModel):
    code: str = Field(min_length=1, max_length=60)
    nom: str = Field(min_length=1, max_length=200)
    url_administration: Optional[str] = Field(default=None, max_length=500)
    identifiant_sushi: Optional[str] = Field(default=None, max_length=200)
    contact: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = None


def _valider_enum(valeur, permis, nom):
    if valeur is not None and valeur not in permis:
        raise HTTPException(400, f"{nom} doit valoir : {', '.join(permis)}.")


def _acteur(user):
    return user.get("login") or user.get("sub") or "inconnu"


# ── Fournisseurs ──────────────────────────────────────────────────────────────

@router.get("/fournisseurs")
def lister_fournisseurs(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT f.*, COUNT(b.id) AS nb_bouquets
                   FROM re_fournisseurs f
                   LEFT JOIN re_bouquets b ON b.fournisseur_id = f.id
                   GROUP BY f.id ORDER BY f.nom""")
    rows = cur.fetchall()
    cur.close()
    return rows


@router.post("/fournisseurs")
def creer_fournisseur(body: FournisseurIn, conn=Depends(get_db), _=Depends(admin_re)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM re_fournisseurs WHERE code = %s", (body.code,))
    if cur.fetchone():
        cur.close()
        raise HTTPException(409, "Un fournisseur porte déjà ce code.")
    cur.execute(
        """INSERT INTO re_fournisseurs
             (code, nom, url_administration, identifiant_sushi, contact, notes)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (body.code, body.nom, body.url_administration, body.identifiant_sushi,
         body.contact, body.notes))
    conn.commit()
    ident = cur.lastrowid
    cur.close()
    return {"id": ident}


@router.put("/fournisseurs/{fid}")
def modifier_fournisseur(fid: int, body: FournisseurIn,
                         conn=Depends(get_db), _=Depends(admin_re)):
    cur = conn.cursor()
    cur.execute(
        """UPDATE re_fournisseurs SET code=%s, nom=%s, url_administration=%s,
             identifiant_sushi=%s, contact=%s, notes=%s WHERE id=%s""",
        (body.code, body.nom, body.url_administration, body.identifiant_sushi,
         body.contact, body.notes, fid))
    conn.commit()
    touche = cur.rowcount
    cur.close()
    if touche == 0:
        raise HTTPException(404, "Fournisseur introuvable.")
    return {"id": fid}


# ── Bouquets ──────────────────────────────────────────────────────────────────

@router.get("/bouquets")
def lister_bouquets(
    recherche: str = "",
    statut: str = "",
    type_publication: str = "",
    fournisseur_id: Optional[int] = None,
    acquisition: str = "",
    tri: str = "nom",
    sens: str = "asc",
    page: int = Query(1, ge=1),
    par_page: int = Query(50, ge=1, le=500),
    conn=Depends(get_db), _=Depends(get_current_user),
):
    """Liste filtrable et triable des bouquets.

    Le filtre par statut répond à l'attendu d'un affichage différencié des
    ressources en test, actives et non actives.
    """
    ou, params = [], []
    if recherche:
        ou.append("(b.nom LIKE %s OR b.nom_affiche LIKE %s OR b.identifiant LIKE %s)")
        params += [f"%{recherche}%"] * 3
    if statut:
        _valider_enum(statut, STATUTS, "statut")
        ou.append("b.statut = %s"); params.append(statut)
    if type_publication:
        ou.append("b.type_publication = %s"); params.append(type_publication)
    if acquisition:
        _valider_enum(acquisition, ACQUISITIONS, "acquisition")
        ou.append("b.acquisition = %s"); params.append(acquisition)
    if fournisseur_id:
        ou.append("b.fournisseur_id = %s"); params.append(fournisseur_id)
    where = ("WHERE " + " AND ".join(ou)) if ou else ""

    # Tri sur liste blanche : le nom de colonne ne peut pas venir du client.
    colonnes = {"nom": "b.nom", "identifiant": "b.identifiant", "statut": "b.statut",
                "fournisseur": "f.nom", "nb_titres": "b.nb_titres",
                "derniere_maj": "b.derniere_maj", "date_fin": "b.date_fin",
                "priorite": "b.priorite"}
    ordre = colonnes.get(tri, "b.nom")
    direction = "DESC" if str(sens).lower() == "desc" else "ASC"

    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT COUNT(*) AS total FROM re_bouquets b "
                f"LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id {where}", params)
    total = cur.fetchone()["total"]
    cur.execute(
        f"""SELECT b.*, f.nom AS fournisseur_nom, f.code AS fournisseur_code
            FROM re_bouquets b
            LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id
            {where} ORDER BY {ordre} {direction}, b.id
            LIMIT %s OFFSET %s""",
        params + [par_page, (page - 1) * par_page])
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        for c in ("date_debut", "date_fin", "derniere_maj", "created_at", "updated_at"):
            if r.get(c) is not None:
                r[c] = str(r[c])
    return {"total": total, "page": page, "par_page": par_page, "bouquets": rows}


@router.get("/bouquets/{bid}")
def fiche_bouquet(bid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT b.*, f.nom AS fournisseur_nom, f.code AS fournisseur_code,
                  f.url_administration, f.identifiant_sushi
           FROM re_bouquets b LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id
           WHERE b.id = %s""", (bid,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(404, "Bouquet introuvable.")
    for c in ("date_debut", "date_fin", "derniere_maj", "created_at", "updated_at"):
        if row.get(c) is not None:
            row[c] = str(row[c])
    cur.execute("SELECT COUNT(*) AS retires FROM re_titres "
                "WHERE bouquet_id = %s AND retire = 1", (bid,))
    row["nb_titres_retires"] = cur.fetchone()["retires"]
    cur.execute("SELECT cle, valeur FROM re_champs_locaux "
                "WHERE portee = 'bouquet' AND cible_id = %s ORDER BY cle", (bid,))
    row["champs_locaux"] = cur.fetchall()
    cur.execute("""SELECT id, origine, nom_fichier, version_source, statut,
                          lignes_lues, titres_crees, titres_mis_a_jour, titres_retires,
                          lignes_rejetees, acteur, started_at, finished_at
                   FROM re_imports WHERE bouquet_id = %s
                   ORDER BY started_at DESC LIMIT 10""", (bid,))
    imports = cur.fetchall()
    for i in imports:
        for c in ("started_at", "finished_at"):
            if i.get(c) is not None:
                i[c] = str(i[c])
    row["derniers_imports"] = imports
    cur.close()
    return row


@router.post("/bouquets")
def creer_bouquet(body: BouquetIn, request: Request,
                  conn=Depends(get_db), user=Depends(admin_re)):
    _valider_enum(body.statut, STATUTS, "statut")
    _valider_enum(body.acquisition, ACQUISITIONS, "acquisition")
    _valider_enum(body.mode_acces, MODES_ACCES, "mode d'accès")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM re_bouquets WHERE identifiant = %s", (body.identifiant,))
    if cur.fetchone():
        cur.close()
        raise HTTPException(409, "Un bouquet porte déjà cet identifiant.")
    cur.execute(
        """INSERT INTO re_bouquets
             (identifiant, fournisseur_id, nom, nom_affiche, type_publication, origine,
              statut, acquisition, date_debut, date_fin, priorite, cout_annuel,
              maj_automatique, mode_acces, url_proxy, note_acces, notes)
           VALUES (%s,%s,%s,%s,%s,'saisie',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (body.identifiant, body.fournisseur_id, body.nom, body.nom_affiche,
         body.type_publication, body.statut, body.acquisition,
         body.date_debut or None, body.date_fin or None, body.priorite, body.cout_annuel,
         1 if body.maj_automatique else 0, body.mode_acces, body.url_proxy,
         body.note_acces, body.notes))
    conn.commit()
    bid = cur.lastrowid
    cur.close()
    audit_service.journaliser(_acteur(user), "re.bouquet.creation", cible=str(bid),
                              ip=audit_service.client_ip(request),
                              details={"identifiant": body.identifiant})
    return {"id": bid}


@router.put("/bouquets/{bid}")
def modifier_bouquet(bid: int, body: BouquetMaj, request: Request,
                     conn=Depends(get_db), user=Depends(admin_re)):
    """Modifie la description d'un bouquet.

    Le passage à « actif » est journalisé à part : c'est cette bascule qui rend la
    ressource visible aux lecteurs, et elle doit rester explicable après coup.
    """
    _valider_enum(body.statut, STATUTS, "statut")
    _valider_enum(body.acquisition, ACQUISITIONS, "acquisition")
    _valider_enum(body.mode_acces, MODES_ACCES, "mode d'accès")
    champs = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if not champs:
        raise HTTPException(400, "Aucune modification transmise.")
    if "maj_automatique" in champs:
        champs["maj_automatique"] = 1 if champs["maj_automatique"] else 0

    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT statut FROM re_bouquets WHERE id = %s", (bid,))
    avant = cur.fetchone()
    if not avant:
        cur.close()
        raise HTTPException(404, "Bouquet introuvable.")
    sets = ", ".join(f"{k} = %s" for k in champs)
    cur.execute(f"UPDATE re_bouquets SET {sets} WHERE id = %s",
                list(champs.values()) + [bid])
    conn.commit()
    cur.close()

    if champs.get("statut") and champs["statut"] != avant["statut"]:
        audit_service.journaliser(
            _acteur(user), "re.bouquet.statut", cible=str(bid),
            ip=audit_service.client_ip(request),
            details={"avant": avant["statut"], "apres": champs["statut"]})
    return {"id": bid, **champs}


@router.delete("/bouquets/{bid}")
def supprimer_bouquet(bid: int, request: Request,
                      conn=Depends(get_db), user=Depends(admin_re)):
    """Supprime un bouquet et ses titres.

    Refusé si le bouquet est actif : on éteint d'abord, ce qui laisse le temps de
    constater l'effet sur le catalogue public avant de perdre la description.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT statut, nom FROM re_bouquets WHERE id = %s", (bid,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(404, "Bouquet introuvable.")
    if row["statut"] == "actif":
        cur.close()
        raise HTTPException(
            409, "Ce bouquet est actif. Passez-le en « non actif » avant de le supprimer.")
    cur.execute("DELETE FROM re_champs_locaux WHERE portee = 'titre' AND cible_id IN "
                "(SELECT id FROM re_titres WHERE bouquet_id = %s)", (bid,))
    cur.execute("DELETE FROM re_champs_locaux WHERE portee = 'bouquet' AND cible_id = %s",
                (bid,))
    cur.execute("DELETE FROM re_bouquets WHERE id = %s", (bid,))   # titres en cascade
    conn.commit()
    cur.close()
    audit_service.journaliser(_acteur(user), "re.bouquet.suppression", cible=str(bid),
                              ip=audit_service.client_ip(request),
                              details={"nom": row["nom"]})
    return {"supprime": bid}


# ── Ouverture d'une ligne de commande depuis un bouquet ───────────────────────

class LigneCommandeIn(BaseModel):
    commande_id: Optional[int] = Field(
        default=None, description="Bon existant ; à défaut, un bon est ouvert")
    fournisseur_id: Optional[int] = Field(
        default=None, description="Compte fournisseur du module des acquisitions")
    exercice: Optional[int] = Field(default=None, ge=1900, le=2999)
    montant: Optional[float] = Field(default=None, ge=0)
    enveloppe_id: Optional[int] = Field(
        default=None, description="Ligne de crédit sur laquelle imputer l'engagement")
    remise_pct: float = Field(default=0, ge=0, le=100)


@router.get("/bouquets/{bid}/commande")
def preparer_ligne_commande(bid: int, exercice: Optional[int] = Query(None, ge=1900, le=2999),
                            conn=Depends(get_db), _=Depends(get_current_user)):
    """Ce que porterait la ligne de commande, et les bons qui peuvent la recevoir.

    Rien n'est créé ici. La réponse dit d'abord si la commande a lieu d'être :
    un corpus acquis pour tous n'appelle aucune dépense, et l'écran doit
    l'expliquer plutôt que proposer un bouton sans effet.

    L'exercice est facultatif : il sert à proposer les lignes de crédit de
    l'année sur laquelle l'acquéreur engage, plutôt que celles de l'année déduite
    de la date de début de l'abonnement.
    """
    try:
        return re_acquisitions.preparer(conn, bid, exercice=exercice)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.post("/bouquets/{bid}/commande")
def engendrer_ligne_commande(bid: int, body: LigneCommandeIn, request: Request,
                             conn=Depends(get_db), user=Depends(get_current_user)):
    """Engendre une ligne de commande à partir de la fiche du bouquet.

    Le droit demandé est celui d'un agent connecté, comme partout dans le module
    des acquisitions : exiger ici l'administration de la base de connaissance
    écarterait justement l'acquéreur, qui prépare les bons sans décrire les
    bouquets.
    """
    try:
        resultat = re_acquisitions.engendrer_ligne(
            conn, bid, commande_id=body.commande_id,
            fournisseur_id=body.fournisseur_id, exercice=body.exercice,
            montant=body.montant, enveloppe_id=body.enveloppe_id,
            remise_pct=body.remise_pct, acteur=_acteur(user))
    except re_acquisitions.SansDepense as e:
        # 409 et non 400 : la demande est bien formée, c'est l'état du bouquet
        # qui la rend sans objet.
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    audit_service.journaliser(
        _acteur(user), "re.bouquet.ligne_commande", cible=str(bid),
        ip=audit_service.client_ip(request),
        details={k: resultat[k] for k in
                 ("reference", "commande_id", "exercice", "montant", "enveloppe_id",
                  "nb_titres_retenus", "a_completer")})
    return resultat


# ── Licence d'une ressource : termes du contrat et accès simultanés ───────────

class LicenceIn(BaseModel):
    nom: str = Field(min_length=1, max_length=300)
    reference: Optional[str] = Field(default=None, max_length=200)
    statut: str = "en_vigueur"
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    acces_simultanes: Optional[int] = Field(
        default=None, ge=0, le=100000,
        description="Accès simultanés autorisés par le contrat ; 0 vaut illimité")
    notes: Optional[str] = None


class LicenceMaj(BaseModel):
    nom: Optional[str] = Field(default=None, max_length=300)
    reference: Optional[str] = Field(default=None, max_length=200)
    statut: Optional[str] = None
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    acces_simultanes: Optional[int] = Field(default=None, ge=0, le=100000)
    notes: Optional[str] = None


@router.get("/bouquets/{bid}/licences")
def lister_licences(bid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Licences d'un bouquet, avec celle qui s'applique aujourd'hui.

    Ouvert à tout agent : le nombre d'accès simultanés autorisé est la première
    chose qu'on demande à la banque de renseignement quand un lecteur se voit
    refuser une connexion par la plateforme de l'éditeur.
    """
    return {"bouquet_id": bid, "licences": re_licences.lister(conn, bid)}


@router.post("/bouquets/{bid}/licences", status_code=201)
def creer_licence(bid: int, body: LicenceIn, request: Request,
                  conn=Depends(get_db), user=Depends(admin_re)):
    """Décrit à la main le contrat d'un bouquet, faute de fichier ONIX-PL."""
    if body.statut not in re_licences.STATUTS_LICENCE:
        raise HTTPException(400, "Le statut vaut : "
                                 + ", ".join(re_licences.STATUTS_LICENCE) + ".")
    cur = conn.cursor()
    cur.execute("SELECT id FROM re_bouquets WHERE id = %s", (bid,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Bouquet introuvable.")
    cur.close()
    identifiant = re_licences.creer(conn, bid, body.model_dump())
    audit_service.journaliser(
        _acteur(user), "re.licence.creation", cible=str(identifiant),
        ip=audit_service.client_ip(request),
        details={"bouquet_id": bid, "acces_simultanes": body.acces_simultanes})
    return {"id": identifiant, "bouquet_id": bid}


@router.get("/licences/{lid}")
def fiche_licence(lid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Licence complète : ses termes, section par section, et son dernier import."""
    licence = re_licences.fiche(conn, lid)
    if not licence:
        raise HTTPException(404, "Licence introuvable.")
    return licence


@router.put("/licences/{lid}")
def modifier_licence(lid: int, body: LicenceMaj, request: Request,
                     conn=Depends(get_db), user=Depends(admin_re)):
    """Corrige une licence, y compris le nombre d'accès simultanés.

    La correction l'emporte sur le fichier : c'est le contrat signé qui fait foi,
    et un prochain import ONIX-PL ne l'écrasera pas en silence.
    """
    donnees = body.model_dump(exclude_unset=True)
    if donnees.get("statut") and donnees["statut"] not in re_licences.STATUTS_LICENCE:
        raise HTTPException(400, "Le statut vaut : "
                                 + ", ".join(re_licences.STATUTS_LICENCE) + ".")
    if not re_licences.modifier(conn, lid, donnees):
        raise HTTPException(404, "Licence introuvable ou aucune modification transmise.")
    audit_service.journaliser(_acteur(user), "re.licence.modification", cible=str(lid),
                              ip=audit_service.client_ip(request), details=donnees)
    return re_licences.fiche(conn, lid)


@router.delete("/licences/{lid}")
def supprimer_licence(lid: int, request: Request,
                      conn=Depends(get_db), user=Depends(admin_re)):
    if not re_licences.supprimer(conn, lid):
        raise HTTPException(404, "Licence introuvable.")
    audit_service.journaliser(_acteur(user), "re.licence.suppression", cible=str(lid),
                              ip=audit_service.client_ip(request), details={})
    return {"supprime": lid}


@router.post("/bouquets/{bid}/licences/onixpl")
async def importer_onixpl(bid: int, request: Request,
                          licence_id: Optional[int] = None,
                          fichier: UploadFile = File(...),
                          conn=Depends(get_db), user=Depends(admin_re)):
    """Charge les termes d'une licence depuis un fichier ONIX-PL.

    Sans licence désignée, une licence est créée à partir du fichier ; avec, ses
    termes sont remplacés par ceux du fichier, comme une liste de titres l'est
    par le fichier du fournisseur.

    Un fichier illisible produit un message qui dit pourquoi, jamais une trace
    d'exception : le bibliothécaire doit savoir quoi redemander au fournisseur.
    """
    contenu = await fichier.read()
    if len(contenu) > TAILLE_MAX_FICHIER:
        raise HTTPException(413, f"Fichier trop volumineux "
                                 f"(maximum {TAILLE_MAX_FICHIER // (1024*1024)} Mo).")
    cur = conn.cursor()
    cur.execute("SELECT id FROM re_bouquets WHERE id = %s", (bid,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Bouquet introuvable.")
    cur.close()
    try:
        resultat = re_licences.importer_onixpl(
            conn, bid, contenu, nom_fichier=fichier.filename or "",
            licence_id=licence_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    audit_service.journaliser(
        _acteur(user), "re.licence.import_onixpl", cible=str(resultat["licence_id"]),
        ip=audit_service.client_ip(request),
        details={"bouquet_id": bid, "fichier": fichier.filename,
                 "termes": resultat["termes"],
                 "acces_simultanes": resultat["acces_simultanes"]})
    return resultat


# ── Titres ────────────────────────────────────────────────────────────────────

@router.get("/bouquets/{bid}/titres")
def lister_titres(
    bid: int,
    recherche: str = "",
    selection: str = "",          # « oui », « non » ou vide
    retires: bool = False,
    tri: str = "publication_title",
    sens: str = "asc",
    page: int = Query(1, ge=1),
    par_page: int = Query(100, ge=1, le=1000),
    conn=Depends(get_db), _=Depends(get_current_user),
):
    ou = ["bouquet_id = %s", "retire = %s"]
    params = [bid, 1 if retires else 0]
    if recherche:
        ou.append("(publication_title LIKE %s OR print_identifier LIKE %s "
                  "OR online_identifier LIKE %s OR publisher_name LIKE %s)")
        params += [f"%{recherche}%"] * 4
    if selection in ("oui", "non"):
        ou.append("selectionne = %s"); params.append(1 if selection == "oui" else 0)
    where = "WHERE " + " AND ".join(ou)

    colonnes = {"publication_title": "publication_title", "publisher_name": "publisher_name",
                "print_identifier": "print_identifier", "online_identifier": "online_identifier",
                "date_first_issue_online": "date_first_issue_online",
                "date_last_issue_online": "date_last_issue_online",
                "coverage_depth": "coverage_depth", "access_type": "access_type"}
    ordre = colonnes.get(tri, "publication_title")
    direction = "DESC" if str(sens).lower() == "desc" else "ASC"

    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT COUNT(*) AS total FROM re_titres {where}", params)
    total = cur.fetchone()["total"]
    cur.execute(f"SELECT * FROM re_titres {where} ORDER BY {ordre} {direction}, id "
                f"LIMIT %s OFFSET %s", params + [par_page, (page - 1) * par_page])
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["selectionne"] = bool(r.get("selectionne"))
        r["retire"] = bool(r.get("retire"))
        for c in ("created_at", "updated_at", "retire_le"):
            if r.get(c) is not None:
                r[c] = str(r[c])
        # Fenêtre RÉELLEMENT accessible, embargo appliqué. Sans elle, l'écran
        # afficherait la couverture annoncée par le fournisseur, identique sur les
        # deux lignes d'un même titre, et le bibliothécaire y verrait des doublons
        # là où il y a une part en libre accès et une part sur abonnement.
        debut, fin = resolveur.fenetre_accessible(r)
        emb = resolveur.lire_embargo(r.get("embargo_info"))
        r["fenetre"] = {
            "debut": debut, "fin": fin,
            "embargo": emb["libelle"] if emb else None,
            # Vrai quand l'embargo restreint ce que le fournisseur annonce : c'est
            # le seul cas où il faut montrer les deux périodes.
            "restreinte": bool(emb) and (
                debut != resolveur.annee(r.get("date_first_issue_online"))
                or fin != resolveur.annee(r.get("date_last_issue_online"))),
        }
    return {"total": total, "page": page, "par_page": par_page, "titres": rows}


@router.put("/titres/{tid}")
def modifier_titre(tid: int, body: TitreMaj, conn=Depends(get_db), _=Depends(admin_re)):
    """Modifie ce qui appartient à la bibliothèque : sélection et rattachement.

    Les colonnes venues du fournisseur ne sont pas modifiables ici : elles seraient
    écrasées au prochain rafraîchissement. Pour corriger une description erronée,
    passer par un champ local ou par le signalement au producteur des données.
    """
    champs = body.model_dump(exclude_unset=True)
    if not champs:
        raise HTTPException(400, "Aucune modification transmise.")
    if "selectionne" in champs:
        champs["selectionne"] = 1 if champs["selectionne"] else 0
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT bouquet_id FROM re_titres WHERE id = %s", (tid,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(404, "Titre introuvable.")
    sets = ", ".join(f"{k} = %s" for k in champs)
    cur.execute(f"UPDATE re_titres SET {sets} WHERE id = %s",
                list(champs.values()) + [tid])
    conn.commit()
    cur.close()
    re_svc.maj_compteurs(conn, row["bouquet_id"])
    return {"id": tid, **body.model_dump(exclude_unset=True)}


@router.post("/bouquets/{bid}/selection")
def selection_en_masse(bid: int, body: SelectionEnMasse,
                       conn=Depends(get_db), _=Depends(admin_re)):
    """Sélectionne ou désélectionne des titres, à l'unité ou en totalité.

    Un bouquet acheté au titre se traite ainsi : tout désélectionner, puis cocher
    ce qui est acquis, ou déposer un fichier de titres retenus.
    """
    cur = conn.cursor()
    valeur = 1 if body.selectionne else 0
    if body.tous:
        cur.execute("UPDATE re_titres SET selectionne = %s WHERE bouquet_id = %s "
                    "AND retire = 0", (valeur, bid))
    elif body.titre_ids:
        marques = ",".join(["%s"] * len(body.titre_ids))
        cur.execute(f"UPDATE re_titres SET selectionne = %s "
                    f"WHERE bouquet_id = %s AND id IN ({marques})",
                    [valeur, bid] + list(body.titre_ids))
    else:
        cur.close()
        raise HTTPException(400, "Indiquer des titres, ou « tous ».")
    conn.commit()
    touches = cur.rowcount
    cur.close()
    re_svc.maj_compteurs(conn, bid)
    return {"titres_modifies": touches}


@router.post("/bouquets/{bid}/selection/fichier")
async def selection_par_fichier(bid: int, fichier: UploadFile = File(...),
                                conn=Depends(get_db), _=Depends(admin_re)):
    """Sélectionne les titres d'un bouquet à partir d'une liste déposée.

    Le fichier est lu comme du KBART, ce qui permet d'utiliser tel quel l'extrait
    fourni par le fournisseur. Le rapprochement se fait sur la même clé que les
    imports : identifiant du fournisseur, puis identifiants normalisés, puis titre.
    Les titres absents du fichier ne sont pas touchés.
    """
    contenu = await fichier.read()
    if len(contenu) > TAILLE_MAX_FICHIER:
        raise HTTPException(413, f"Fichier trop volumineux "
                                 f"(maximum {TAILLE_MAX_FICHIER // (1024*1024)} Mo).")
    rapport = kbart.analyser_fichier(contenu, fichier.filename or "")
    cles = {kbart.cle_de_titre(t) for t in rapport["titres"]}
    if not cles:
        raise HTTPException(400, "Aucun titre lisible dans ce fichier.")

    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, title_id, online_identifier, print_identifier, best_ppn, "
                "publication_title FROM re_titres WHERE bouquet_id = %s AND retire = 0",
                (bid,))
    a_cocher = [r["id"] for r in cur.fetchall() if kbart.cle_de_titre(r) in cles]
    cur.close()

    if a_cocher:
        cur = conn.cursor()
        marques = ",".join(["%s"] * len(a_cocher))
        cur.execute(f"UPDATE re_titres SET selectionne = 1 WHERE id IN ({marques})",
                    a_cocher)
        conn.commit()
        cur.close()
        re_svc.maj_compteurs(conn, bid)
    return {"titres_du_fichier": len(cles), "titres_selectionnes": len(a_cocher),
            "non_trouves": len(cles) - len(a_cocher),
            "rejets": rapport["rejets"][:50], "alertes": rapport["alertes"]}


# ── Champs locaux ─────────────────────────────────────────────────────────────

@router.get("/champs-locaux/{portee}/{cible_id}")
def lister_champs_locaux(portee: str, cible_id: int,
                         conn=Depends(get_db), _=Depends(get_current_user)):
    if portee not in ("bouquet", "titre"):
        raise HTTPException(400, "La portée vaut « bouquet » ou « titre ».")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, cle, valeur, updated_at FROM re_champs_locaux "
                "WHERE portee = %s AND cible_id = %s ORDER BY cle", (portee, cible_id))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if r.get("updated_at") is not None:
            r["updated_at"] = str(r["updated_at"])
    return rows


@router.put("/champs-locaux/{portee}/{cible_id}")
def enregistrer_champ_local(portee: str, cible_id: int, body: ChampLocalIn,
                            conn=Depends(get_db), _=Depends(admin_re)):
    """Crée ou met à jour un champ local.

    Ces champs sont conservés lors des mises à jour de bouquet : ils vivent dans
    leur propre table et ne sont jamais touchés par un import.
    """
    if portee not in ("bouquet", "titre"):
        raise HTTPException(400, "La portée vaut « bouquet » ou « titre ».")
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO re_champs_locaux (portee, cible_id, cle, valeur)
           VALUES (%s,%s,%s,%s)
           ON DUPLICATE KEY UPDATE valeur = VALUES(valeur)""",
        (portee, cible_id, body.cle, body.valeur))
    conn.commit()
    cur.close()
    return {"portee": portee, "cible_id": cible_id, "cle": body.cle, "valeur": body.valeur}


@router.delete("/champs-locaux/{portee}/{cible_id}/{cle}")
def supprimer_champ_local(portee: str, cible_id: int, cle: str,
                          conn=Depends(get_db), _=Depends(admin_re)):
    cur = conn.cursor()
    cur.execute("DELETE FROM re_champs_locaux WHERE portee=%s AND cible_id=%s AND cle=%s",
                (portee, cible_id, cle))
    conn.commit()
    touche = cur.rowcount
    cur.close()
    if touche == 0:
        raise HTTPException(404, "Champ local introuvable.")
    return {"supprime": cle}


# ── Base de connaissance nationale ────────────────────────────────────────────

@router.get("/bacon/bouquets")
def parcourir_bacon(recherche: str = "", type_publication: str = "",
                    conn=Depends(get_db), _=Depends(admin_re)):
    """Catalogue des bouquets publiés par la base de connaissance nationale.

    Chaque entrée indique si le bouquet est déjà chargé localement, pour que
    l'écran distingue « charger » de « rafraîchir ».
    """
    try:
        liste = bacon.lister_bouquets(filtre=recherche, type_publication=type_publication)
    except bacon.ErreurBacon as e:
        raise HTTPException(502, str(e))
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT identifiant, id, version_source FROM re_bouquets")
    locaux = {r["identifiant"]: r for r in cur.fetchall()}
    cur.close()
    for b in liste:
        local = locaux.get(b["identifiant"])
        b["charge"] = local is not None
        b["bouquet_id"] = local["id"] if local else None
        b["version_locale"] = local["version_source"] if local else None
        b["a_rafraichir"] = bool(local and local["version_source"] != b["version"])
    return {"total": len(liste), "bouquets": liste}


@router.post("/import/bacon")
def importer_depuis_bacon(body: ImportBaconIn, request: Request,
                          conn=Depends(get_db), user=Depends(admin_re)):
    """Charge ou rafraîchit un bouquet depuis la base de connaissance nationale.

    Le bouquet est créé « non actif » : charger sa liste de titres n'est pas la
    même décision que le rendre visible aux lecteurs.
    """
    try:
        resultat = re_svc.importer_depuis_bacon(
            conn, body.identifiant, acteur=_acteur(user),
            retirer_absents=body.retirer_absents)
    except bacon.ErreurBacon as e:
        raise HTTPException(502, str(e))
    audit_service.journaliser(
        _acteur(user), "re.import.bacon", cible=body.identifiant,
        ip=audit_service.client_ip(request),
        details={k: resultat.get(k) for k in
                 ("titres_crees", "titres_mis_a_jour", "titres_retires")})
    return resultat


@router.post("/bouquets/{bid}/rafraichir")
def rafraichir_bouquet(bid: int, request: Request,
                       conn=Depends(get_db), user=Depends(admin_re)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT identifiant, origine FROM re_bouquets WHERE id = %s", (bid,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Bouquet introuvable.")
    if row["origine"] != "bacon":
        raise HTTPException(
            409, "Ce bouquet ne vient pas de la base de connaissance nationale. "
                 "Déposez un fichier pour le mettre à jour.")
    try:
        resultat = re_svc.importer_depuis_bacon(conn, row["identifiant"],
                                                acteur=_acteur(user))
    except bacon.ErreurBacon as e:
        raise HTTPException(502, str(e))
    audit_service.journaliser(_acteur(user), "re.import.rafraichissement",
                              cible=row["identifiant"],
                              ip=audit_service.client_ip(request), details=resultat)
    return resultat


@router.post("/import/fichier")
async def importer_fichier(identifiant: str, request: Request,
                           nom: str = "", retirer_absents: bool = False,
                           fichier: UploadFile = File(...),
                           conn=Depends(get_db), user=Depends(admin_re)):
    """Charge un bouquet depuis un fichier KBART déposé.

    « retirer_absents » vaut faux par défaut : un fichier de fournisseur est
    souvent un extrait, et marquer retiré tout ce qui n'y figure pas viderait le
    bouquet. À activer seulement si le fichier est une liste complète.
    """
    contenu = await fichier.read()
    if len(contenu) > TAILLE_MAX_FICHIER:
        raise HTTPException(413, f"Fichier trop volumineux "
                                 f"(maximum {TAILLE_MAX_FICHIER // (1024*1024)} Mo).")
    resultat = re_svc.importer_depuis_fichier(
        conn, identifiant=identifiant, contenu=contenu,
        nom_fichier=fichier.filename or "", acteur=_acteur(user),
        defauts={"nom": nom or identifiant}, retirer_absents=retirer_absents)
    audit_service.journaliser(_acteur(user), "re.import.fichier", cible=identifiant,
                              ip=audit_service.client_ip(request),
                              details={"fichier": fichier.filename})
    return resultat


@router.get("/imports")
def lister_imports(bouquet_id: Optional[int] = None,
                   page: int = Query(1, ge=1), par_page: int = Query(50, ge=1, le=200),
                   tri: str = Query("started_at"),
                   sens: str = Query("desc", pattern="^(asc|desc)$"),
                   conn=Depends(get_db), _=Depends(admin_re)):
    ou, params = [], []
    if bouquet_id:
        ou.append("i.bouquet_id = %s"); params.append(bouquet_id)
    where = ("WHERE " + " AND ".join(ou)) if ou else ""
    # La liste est paginée : le classement se fait en base, sinon il ne porterait
    # que sur les cinquante lignes de la page affichée. Colonne et sens viennent
    # d'une liste fermée, rien de l'appelant n'entre dans le SQL.
    colonnes = {
        "started_at": "i.started_at", "bouquet_nom": "b.nom", "origine": "i.origine",
        "lignes_lues": "i.lignes_lues", "titres_crees": "i.titres_crees",
        "titres_mis_a_jour": "i.titres_mis_a_jour", "titres_retires": "i.titres_retires",
        "lignes_rejetees": "i.lignes_rejetees", "acteur": "i.acteur",
    }
    order = colonnes.get(tri, "i.started_at") + (" DESC" if sens == "desc" else " ASC")
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT COUNT(*) AS total FROM re_imports i {where}", params)
    total = cur.fetchone()["total"]
    cur.execute(
        f"""SELECT i.*, b.nom AS bouquet_nom FROM re_imports i
            LEFT JOIN re_bouquets b ON b.id = i.bouquet_id
            {where} ORDER BY {order} LIMIT %s OFFSET %s""",
        params + [par_page, (page - 1) * par_page])
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        for c in ("started_at", "finished_at"):
            if r.get(c) is not None:
                r[c] = str(r[c])
    return {"total": total, "page": page, "par_page": par_page, "imports": rows}


# ── Comparaison de deux bouquets ──────────────────────────────────────────────

@router.get("/comparaison")
def comparer_bouquets(a: int, b: int,
                      limite: int = Query(500, ge=1, le=20000),
                      conn=Depends(get_db), _=Depends(get_current_user)):
    """Compare le contenu de deux bouquets.

    Sert à décider d'un renouvellement : ce qu'on perdrait en quittant l'un, ce
    qu'on gagnerait en prenant l'autre, et ce qui est couvert deux fois. Le
    rapprochement utilise la même clé que les imports.

    Les listes détaillées sont bornées par « limite », que l'appelant choisit ; les
    effectifs, eux, sont toujours complets, et « tronque » dit si le détail a été
    coupé. Un bouquet de plusieurs milliers de titres peut ainsi être comparé sans
    que l'écran mente sur les volumes.
    """
    if a == b:
        raise HTTPException(400, "Comparer deux bouquets différents.")
    cur = conn.cursor(dictionary=True)
    contenu, noms = {}, {}
    for bid in (a, b):
        cur.execute("SELECT nom, nom_affiche FROM re_bouquets WHERE id = %s", (bid,))
        row = cur.fetchone()
        if not row:
            cur.close()
            raise HTTPException(404, f"Bouquet {bid} introuvable.")
        noms[bid] = row["nom_affiche"] or row["nom"]
        cur.execute("SELECT id, publication_title, title_id, online_identifier, "
                    "print_identifier, best_ppn, date_first_issue_online, "
                    "date_last_issue_online FROM re_titres "
                    "WHERE bouquet_id = %s AND retire = 0", (bid,))
        contenu[bid] = {kbart.cle_de_titre(r): r for r in cur.fetchall()}
    cur.close()

    cles_a, cles_b = set(contenu[a]), set(contenu[b])
    communs = sorted(cles_a & cles_b, key=lambda c: contenu[a][c]["publication_title"])
    seuls_a = sorted((contenu[a][c] for c in cles_a - cles_b),
                     key=lambda r: r["publication_title"])
    seuls_b = sorted((contenu[b][c] for c in cles_b - cles_a),
                     key=lambda r: r["publication_title"])
    return {
        "bouquets": {"a": {"id": a, "nom": noms[a], "titres": len(cles_a)},
                     "b": {"id": b, "nom": noms[b], "titres": len(cles_b)}},
        # Effectifs complets, listes bornées : l'écran ne peut pas se tromper sur
        # les volumes même quand le détail est coupé.
        "effectifs": {"communs": len(communs),
                      "seulement_a": len(seuls_a), "seulement_b": len(seuls_b)},
        "limite": limite,
        "tronque": max(len(seuls_a), len(seuls_b), len(communs)) > limite,
        "seulement_a": seuls_a[:limite],
        "seulement_b": seuls_b[:limite],
        "titres_communs": [contenu[a][c] for c in communs][:limite],
    }


# ── Rapprochement avec le catalogue local ─────────────────────────────────────

@router.post("/rapprochement")
def lancer_rapprochement(bouquet_id: Optional[int] = None,
                         limite: int = Query(5000, ge=1, le=200000),
                         request: Request = None,
                         conn=Depends(get_db), user=Depends(admin_re)):
    """Rattache les titres des bouquets aux notices du catalogue local.

    Trois voies, de la plus sûre à la moins sûre : le PPN du catalogue collectif
    fourni par la base nationale, puis l'ISSN, puis l'ISBN. Aucun rapprochement
    sur le titre : sur des dizaines de milliers de lignes il produirait des faux
    positifs qu'aucun bibliothécaire ne pourrait relire.

    Les rattachements déjà posés ne sont jamais défaits : un lien vérifié à la
    main survit à tous les traitements de masse. La borne « limite » est
    administrable et le compte examiné est retourné, pour qu'un traitement partiel
    se voie au lieu de passer pour complet.
    """
    comptes = resolveur.rapprocher_notices(conn, bouquet_id=bouquet_id, limite=limite)
    if request is not None:
        audit_service.journaliser(
            _acteur(user), "re.rapprochement", cible=str(bouquet_id or "tous"),
            ip=audit_service.client_ip(request), details=comptes)
    return {**comptes, "limite": limite,
            "complet": comptes["examines"] < limite}


@router.get("/acces/{notice_id}")
def acces_notice(notice_id: int, annee: Optional[int] = None,
                 conn=Depends(get_db), _=Depends(get_current_user)):
    """Accès électroniques d'une notice, vue professionnelle.

    Les bouquets en test sont inclus : un bibliothécaire doit pouvoir vérifier un
    accès avant de le rendre visible aux lecteurs.
    """
    return {"notice_id": notice_id,
            "acces": resolveur.acces_pour_notice(conn, notice_id, an=annee,
                                                 inclure_test=True)}


# ── Résolveur et listes, côté catalogue public ────────────────────────────────

public_router = APIRouter(
    prefix="/api/public/re",
    tags=["ressources-electroniques"],
    dependencies=[Depends(exige_module("ressources_electroniques"))],
)


@public_router.get("/acces/{notice_id}")
def acces_public(notice_id: int, annee: Optional[int] = None, conn=Depends(get_db)):
    """Accès électroniques d'une notice, vue lecteur.

    Seuls les bouquets actifs et dans leur période de validité comptent, et
    seulement leurs titres sélectionnés et non retirés. Un bouquet en test reste
    invisible ici.
    """
    return {"notice_id": notice_id,
            "acces": resolveur.acces_pour_notice(conn, notice_id, an=annee)}


@public_router.get("/resolveur")
def resolveur_public(issn: Optional[str] = None, isbn: Optional[str] = None,
                     titre: Optional[str] = None, annee: Optional[int] = None,
                     conn=Depends(get_db)):
    """Résolveur de liens : d'une référence citée vers le texte intégral.

    Les paramètres reprennent les noms usuels d'une adresse de résolution, pour
    qu'un lien construit par une base de données bibliographique fonctionne sans
    adaptation. L'identifiant est préféré au titre ; le titre n'est utilisé qu'à
    défaut et sur correspondance exacte, un rapprochement approximatif produisant
    des liens faux, ce qui est pire que pas de lien.
    """
    if not any((issn, isbn, titre)):
        raise HTTPException(400, "Fournir un ISSN, un ISBN ou un titre.")
    acces = resolveur.resoudre(conn, issn=issn, isbn=isbn, titre=titre,
                               annee_demandee=annee)
    return {"reference": {"issn": issn, "isbn": isbn, "titre": titre, "annee": annee},
            "acces": acces, "accessible": bool(acces)}


@public_router.get("/ressources")
def liste_publique(lettre: Optional[str] = None, recherche: Optional[str] = None,
                   discipline: Optional[str] = None,
                   page: int = Query(1, ge=1), par_page: int = Query(100, ge=1, le=500),
                   conn=Depends(get_db)):
    """Liste alphabétique ou thématique des ressources accessibles."""
    if lettre and len(lettre) > 1:
        raise HTTPException(400, "La lettre doit être un seul caractère.")
    return resolveur.liste_ressources(conn, lettre=lettre, recherche=recherche,
                                      discipline=discipline, page=page, par_page=par_page)


@public_router.get("/disciplines")
def disciplines_publiques(conn=Depends(get_db)):
    """Disciplines déclarées par la bibliothèque en champ local sur les bouquets."""
    return resolveur.disciplines(conn)


# ── Signalement d'une erreur dans la base de connaissance ─────────────────────

MOTIFS = ("lien_mort", "couverture_erronee", "titre_absent", "titre_en_trop",
          "description_erronee", "autre")
STATUTS_SIGNALEMENT = ("ouvert", "transmis", "resolu", "sans_suite")


class SignalementIn(BaseModel):
    portee: str
    cible_id: int
    motif: str = "autre"
    message: Optional[str] = Field(default=None, max_length=2000)


class SignalementMaj(BaseModel):
    statut: Optional[str] = None
    reponse: Optional[str] = Field(default=None, max_length=2000)


def _enregistrer_signalement(conn, body: SignalementIn, *, origine: str, auteur: str):
    """Écrit un signalement et rattache son bouquet, quelle que soit la portée.

    Rattacher le bouquet dès l'écriture évite d'avoir à le retrouver à chaque
    lecture, et permet de suivre les signalements par bouquet sans jointure
    conditionnelle sur la portée.
    """
    if body.portee not in ("bouquet", "titre"):
        raise HTTPException(400, "La portée vaut « bouquet » ou « titre ».")
    if body.motif not in MOTIFS:
        raise HTTPException(400, f"Le motif doit valoir : {', '.join(MOTIFS)}.")
    cur = conn.cursor(dictionary=True)
    if body.portee == "titre":
        cur.execute("SELECT bouquet_id FROM re_titres WHERE id = %s", (body.cible_id,))
    else:
        cur.execute("SELECT id AS bouquet_id FROM re_bouquets WHERE id = %s",
                    (body.cible_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(404, "Ressource introuvable.")
    bouquet_id = row["bouquet_id"]
    cur.execute(
        """INSERT INTO re_signalements
             (portee, cible_id, bouquet_id, motif, message, origine, auteur)
           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (body.portee, body.cible_id, bouquet_id, body.motif, body.message,
         origine, auteur[:120]))
    conn.commit()
    ident = cur.lastrowid
    cur.close()
    return {"id": ident, "bouquet_id": bouquet_id, "statut": "ouvert"}


@router.post("/signalements")
def signaler(body: SignalementIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Signale une erreur, depuis n'importe quel écran professionnel.

    Ouvert à tout agent connecté et non aux seuls administrateurs : la personne
    qui constate l'erreur est rarement celle qui administre le module.
    """
    return _enregistrer_signalement(conn, body, origine="professionnel",
                                    auteur=_acteur(user))


@router.get("/signalements")
def lister_signalements(statut: str = "", bouquet_id: Optional[int] = None,
                        page: int = Query(1, ge=1), par_page: int = Query(50, ge=1, le=200),
                        conn=Depends(get_db), _=Depends(get_current_user)):
    ou, params = [], []
    if statut:
        _valider_enum(statut, STATUTS_SIGNALEMENT, "statut")
        ou.append("s.statut = %s"); params.append(statut)
    if bouquet_id:
        ou.append("s.bouquet_id = %s"); params.append(bouquet_id)
    where = ("WHERE " + " AND ".join(ou)) if ou else ""
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT COUNT(*) AS total FROM re_signalements s {where}", params)
    total = cur.fetchone()["total"]
    cur.execute(
        f"""SELECT s.*, b.nom AS bouquet_nom, t.publication_title AS titre
            FROM re_signalements s
            LEFT JOIN re_bouquets b ON b.id = s.bouquet_id
            LEFT JOIN re_titres t ON t.id = s.cible_id AND s.portee = 'titre'
            {where} ORDER BY s.created_at DESC LIMIT %s OFFSET %s""",
        params + [par_page, (page - 1) * par_page])
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        for c in ("created_at", "updated_at"):
            if r.get(c) is not None:
                r[c] = str(r[c])
    return {"total": total, "page": page, "par_page": par_page, "signalements": rows}


@router.put("/signalements/{sid}")
def traiter_signalement(sid: int, body: SignalementMaj,
                        conn=Depends(get_db), _=Depends(admin_re)):
    """Fait avancer un signalement : transmis au producteur, résolu, sans suite."""
    champs = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if not champs:
        raise HTTPException(400, "Aucune modification transmise.")
    if "statut" in champs:
        _valider_enum(champs["statut"], STATUTS_SIGNALEMENT, "statut")
    cur = conn.cursor()
    sets = ", ".join(f"{k} = %s" for k in champs)
    cur.execute(f"UPDATE re_signalements SET {sets} WHERE id = %s",
                list(champs.values()) + [sid])
    conn.commit()
    touche = cur.rowcount
    cur.close()
    if touche == 0:
        raise HTTPException(404, "Signalement introuvable.")
    return {"id": sid, **champs}


@public_router.post("/signalements")
def signaler_public(body: SignalementIn, conn=Depends(get_db)):
    """Signalement par un lecteur, depuis la notice ou la liste des ressources.

    Aucune authentification n'est demandée : exiger un compte pour signaler un
    lien mort revient à ne pas recevoir de signalement. Le message est borné et
    l'origine est tracée, ce qui suffit à faire le tri côté professionnel.
    """
    return _enregistrer_signalement(conn, body, origine="lecteur", auteur="lecteur")


# ── Export KBART d'un bouquet ─────────────────────────────────────────────────

@router.get("/bouquets/{bid}/export.kbart")
def exporter_kbart(bid: int, seulement_selection: bool = True,
                   conn=Depends(get_db), _=Depends(get_current_user)):
    """Exporte la liste de titres d'un bouquet au format d'échange KBART.

    Les colonnes sont celles de la norme, dans leur ordre canonique, suivies du
    PPN du catalogue collectif que la base de connaissance nationale ajoute. Le
    fichier produit est donc réutilisable tel quel par un autre système, ce qui
    sert autant l'échange courant que la réversibilité.

    Par défaut, seuls les titres de la sélection acquise et non retirés sont
    exportés : c'est l'état réel de l'abonnement. L'export complet reste
    accessible pour communiquer la description intégrale du bouquet.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT identifiant, nom FROM re_bouquets WHERE id = %s", (bid,))
    bouquet = cur.fetchone()
    if not bouquet:
        cur.close()
        raise HTTPException(404, "Bouquet introuvable.")
    ou = ["bouquet_id = %s", "retire = 0"]
    if seulement_selection:
        ou.append("selectionne = 1")
    cur.execute(f"SELECT * FROM re_titres WHERE {' AND '.join(ou)} "
                f"ORDER BY publication_title", (bid,))
    titres = cur.fetchall()
    cur.close()

    colonnes = list(kbart.CHAMPS_KBART) + ["best_ppn"]
    lignes = ["\t".join(colonnes)]
    for t in titres:
        lignes.append("\t".join((t.get(c) or "").replace("\t", " ").replace("\n", " ")
                                if isinstance(t.get(c), str) else ""
                                for c in colonnes))
    corps = "\r\n".join(lignes) + "\r\n"

    nom = re.sub(r"[^A-Za-z0-9._-]+", "_", bouquet["identifiant"] or f"bouquet_{bid}")
    return Response(
        content=corps.encode("utf-8-sig"),
        media_type="text/tab-separated-values; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nom}.kbart.txt"'},
    )
