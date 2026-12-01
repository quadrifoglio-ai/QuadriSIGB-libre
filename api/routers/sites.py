"""
CRUD sites + paramètres globaux.

La fiche d'une bibliothèque ne se réduit pas à son adresse postale. Une commande
part vers un quai de livraison, une facture vers un service facturier, un
correspondant se cherche par sa fonction, un poste se reconnaît par son adresse
réseau et une étiquette sort d'une imprimante nommée. Ces cinq compléments sont
tenus ici, les trois derniers en tables filles parce que leur nombre est ouvert.
"""
import ipaddress
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from typing import Optional
from db import get_db
from auth import get_current_user, require_admin_general
from services import sites_reseau
from services.marqueurs_secrets import est_cle_secrete
from services import courriel_html
from services import code_barres

router = APIRouter(prefix="/api/sites", tags=["sites"])
params_router = APIRouter(prefix="/api/parametres", tags=["parametres"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class SiteIn(BaseModel):
    code: str
    nom: str
    adresse: Optional[str] = None
    complement: Optional[str] = None
    code_postal: Optional[str] = None
    ville: Optional[str] = None
    telephone: Optional[str] = None
    email: Optional[str] = None
    logo_url: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    actif: bool = True
    # Système de cotation attendu ici. Une bibliothèque de santé range en NLM
    # quand ses voisines rangent en Dewey : le catalogueur reçoit la bonne
    # proposition sans avoir à y penser à chaque exemplaire.
    cote_type_defaut: Optional[str] = None
    # Préfixe des codes-barres de cette bibliothèque et longueur totale d'un code généré.
    prefixe_code_barres: Optional[str] = None
    longueur_code_barres: Optional[int] = None
    # Prêts simultanés qu'un lecteur peut avoir dans cette bibliothèque.
    quota_pret_max: Optional[int] = None
    # Livraison. Laissés vides, ces champs retombent sur l'adresse postale : une
    # bibliothèque qui reçoit ses colis par sa porte d'entrée n'a rien à saisir.
    livraison_intitule: Optional[str] = None
    livraison_adresse: Optional[str] = None
    livraison_complement: Optional[str] = None
    livraison_code_postal: Optional[str] = None
    livraison_ville: Optional[str] = None
    livraison_contact: Optional[str] = None
    livraison_horaires: Optional[str] = None
    # Facturation. Dans une université, elle part presque toujours ailleurs que
    # la livraison, vers un service facturier central identifié par son code.
    facturation_intitule: Optional[str] = None
    facturation_adresse: Optional[str] = None
    facturation_complement: Optional[str] = None
    facturation_code_postal: Optional[str] = None
    facturation_ville: Optional[str] = None
    facturation_email: Optional[str] = None
    facturation_siret: Optional[str] = None
    facturation_code_service: Optional[str] = None

class ParamIn(BaseModel):
    valeur: str


class ContactIn(BaseModel):
    fonction: str = Field(..., min_length=2, max_length=120)
    nom: str = ""
    email: str = ""
    telephone: str = ""
    note: str = ""
    position: int = 0
    actif: bool = True


class PlageIpIn(BaseModel):
    cidr: str = Field(..., min_length=3, max_length=49)
    libelle: str = ""
    usage_prevu: str = "publique"
    note: str = ""
    actif: bool = True


class ImprimanteIn(BaseModel):
    nom: str = Field(..., min_length=1, max_length=120)
    file_impression: str = ""
    usage_prevu: str = "etiquettes"
    emplacement: str = ""
    adresse_ip: str = ""
    par_defaut: bool = False
    actif: bool = True


# ── Helpers ───────────────────────────────────────────────────────────────────

# Adresse postale : celle que le catalogue public affiche.
COLS_BASE = ["id","code","nom","adresse","complement","code_postal","ville","telephone","email","logo_url","latitude","longitude","actif","cote_type_defaut",
             "prefixe_code_barres","longueur_code_barres","quota_pret_max"]
COLS_LIVRAISON = ["livraison_intitule","livraison_adresse","livraison_complement",
                  "livraison_code_postal","livraison_ville","livraison_contact",
                  "livraison_horaires"]
COLS_FACTURATION = ["facturation_intitule","facturation_adresse","facturation_complement",
                    "facturation_code_postal","facturation_ville","facturation_email",
                    "facturation_siret","facturation_code_service"]
COLS = COLS_BASE + COLS_LIVRAISON + COLS_FACTURATION
# Colonnes écrites par les formulaires : toutes sauf l'identifiant.
COLS_ECRITURE = [c for c in COLS if c != "id"]

USAGES_PLAGE = ("publique", "professionnelle", "automate", "impression", "autre")
USAGES_IMPRIMANTE = ("etiquettes", "tickets", "recus", "bureautique", "autre")

def _row(row) -> dict:
    from decimal import Decimal
    d = dict(zip(COLS, row))
    for k in ("latitude", "longitude"):
        if isinstance(d.get(k), Decimal):
            d[k] = float(d[k])
    return d


def _valeurs_ecriture(body: SiteIn) -> tuple:
    """Valeurs du formulaire dans l'ordre de COLS_ECRITURE.

    Passer par la liste de colonnes plutôt que par une énumération manuelle
    évite le décalage silencieux qui survient dès qu'une colonne s'ajoute au
    milieu : la valeur d'un champ partirait dans la colonne du voisin.
    """
    from services import exemplaire_cotation
    if not exemplaire_cotation.valide(body.cote_type_defaut):
        raise HTTPException(400, f"Type de cote inconnu : {body.cote_type_defaut}")
    donnees = body.model_dump()
    donnees["actif"] = int(bool(body.actif))
    donnees["prefixe_code_barres"] = (body.prefixe_code_barres or "").strip() or None
    donnees["longueur_code_barres"] = body.longueur_code_barres or None
    donnees["quota_pret_max"] = body.quota_pret_max or None
    return tuple(donnees.get(c) for c in COLS_ECRITURE)


def _site_existe(cur, site_id: int):
    cur.execute("SELECT id FROM sites WHERE id=%s", (site_id,))
    if not cur.fetchone():
        raise HTTPException(404, "Site introuvable")


def _reseau_valide(cidr: str) -> str:
    """Valide une plage et la renvoie sous sa forme canonique."""
    try:
        return sites_reseau.plage_canonique(cidr)
    except ValueError:
        raise HTTPException(400, f"Plage d'adresses invalide : {cidr}")


# ── Sites ─────────────────────────────────────────────────────────────────────

@router.get("", summary="Liste des sites", description="Retourne tous les sites (bibliothèques) du réseau.")
def list_sites(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(COLS)} FROM sites ORDER BY nom")
    rows = cur.fetchall()
    cur.close()
    return [_row(r) for r in rows]


@router.post("", status_code=201)
def create_site(body: SiteIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM sites WHERE code=%s", (body.code,))
    if cur.fetchone():
        raise HTTPException(400, "Code déjà utilisé")
    code_barres.controler_prefixe_de_site(cur, None, (body.prefixe_code_barres or "").strip())
    cur.execute(
        f"INSERT INTO sites ({','.join(COLS_ECRITURE)}) "
        f"VALUES ({','.join(['%s'] * len(COLS_ECRITURE))})",
        _valeurs_ecriture(body)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.execute(f"SELECT {','.join(COLS)} FROM sites WHERE id=%s", (new_id,))
    row = cur.fetchone()
    cur.close()
    return _row(row)


@router.put("/{site_id}")
def update_site(site_id: int, body: SiteIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    _site_existe(cur, site_id)
    code_barres.controler_prefixe_de_site(cur, site_id, (body.prefixe_code_barres or "").strip())
    cur.execute(
        f"UPDATE sites SET {','.join(c + '=%s' for c in COLS_ECRITURE)} WHERE id=%s",
        _valeurs_ecriture(body) + (site_id,)
    )
    conn.commit()
    cur.execute(f"SELECT {','.join(COLS)} FROM sites WHERE id=%s", (site_id,))
    row = cur.fetchone()
    cur.close()
    return _row(row)


@router.delete("/{site_id}", status_code=204)
def delete_site(site_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM exemplaires WHERE site_id=%s", (site_id,))
    if cur.fetchone()[0] > 0:
        raise HTTPException(400, "Ce site possède des exemplaires — désactivez-le plutôt que de le supprimer")
    cur.execute("DELETE FROM sites WHERE id=%s", (site_id,))
    conn.commit()
    cur.close()


# ── Paramètres globaux ────────────────────────────────────────────────────────

# Clés contenant des secrets : jamais renvoyées en clair au navigateur.
_SECRET_SENTINEL = "••••••"

_is_secret_key = est_cle_secrete


@params_router.get("")
def get_params(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur, description FROM parametres_globaux ORDER BY cle")
    rows = cur.fetchall()
    cur.close()
    out = {}
    for cle, valeur, desc in rows:
        # Masquage des secrets : on signale qu'une valeur est définie sans la divulguer
        if _is_secret_key(cle) and valeur:
            valeur = _SECRET_SENTINEL
        out[cle] = {"valeur": valeur, "description": desc}
    return out


_FORME_DES_CLES = re.compile(r"[a-z0-9_]{1,100}")
_REGLAGES_A_ECRAN = (("ldap_", "Administration → Annuaire"), ("pnb_", "Administration → Prêt numérique"))


@params_router.put("/{cle}")
def set_param(cle: str, body: ParamIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    # Les réglages qui ont leur propre écran passent par lui, avec ses contrôles : chiffrement du
    # secret, liaisons chiffrées seules, secret jamais remis à un autre serveur que le sien.
    # La colonne cle compare sans tenir compte de la casse : « LDAP_serveur » écrirait le réglage
    # « ldap_serveur ». Toute clé hors de la forme canonique est donc refusée avant les préfixes.
    if not _FORME_DES_CLES.fullmatch(cle):
        raise HTTPException(400, "Nom de paramètre invalide : minuscules, chiffres et soulignés seulement.")
    for prefixe, ecran in _REGLAGES_A_ECRAN:
        if cle.startswith(prefixe):
            raise HTTPException(400, f"Ce réglage se modifie à l'écran {ecran}.")
    # Si le client renvoie le sentinel sur un secret, on ne réécrit pas (valeur inchangée)
    if _is_secret_key(cle) and body.valeur == _SECRET_SENTINEL:
        return {"cle": cle, "valeur": _SECRET_SENTINEL, "unchanged": True}
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
        "ON DUPLICATE KEY UPDATE valeur=%s, updated_at=NOW()",
        (cle, body.valeur, body.valeur)
    )
    conn.commit()
    cur.close()
    # La charte des courriels est mise en cache le temps d'un lot d'envois :
    # un changement de logo ou de couleur doit se voir sur le message suivant
    # et non au bout d'une minute.
    if cle in courriel_html.CLES_CHARTE:
        courriel_html.vider_cache()
    return {"cle": cle, "valeur": _SECRET_SENTINEL if _is_secret_key(cle) else body.valeur}


# ── Réseaux ──────────────────────────────────────────────────────────────────

class ReseauIn(BaseModel):
    code: str
    nom: str
    description: Optional[str] = None
    logo_url: Optional[str] = None

@router.get("/reseaux", summary="Liste des réseaux",
    description="Retourne les réseaux avec leurs sites rattachés.", tags=["sites"])
def list_reseaux(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM reseaux WHERE actif=1 ORDER BY nom")
    reseaux = cur.fetchall()
    for r in reseaux:
        cur.execute("SELECT id, code, nom, ville, actif FROM sites WHERE reseau_id=%s ORDER BY nom", (r["id"],))
        r["sites"] = cur.fetchall()
        for k in ("created_at", "updated_at"):
            if r.get(k): r[k] = str(r[k])
    cur.close()
    return reseaux

@router.post("/reseaux", status_code=201, summary="Créer un réseau", tags=["sites"])
def create_reseau(body: ReseauIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("INSERT INTO reseaux (code, nom, description, logo_url) VALUES (%s,%s,%s,%s)",
                (body.code, body.nom, body.description, body.logo_url))
    conn.commit()
    rid = cur.lastrowid
    cur.close()
    return {"id": rid, "ok": True}

@router.put("/reseaux/{rid}", summary="Modifier un réseau", tags=["sites"])
def update_reseau(rid: int, body: ReseauIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("UPDATE reseaux SET code=%s, nom=%s, description=%s, logo_url=%s WHERE id=%s",
                (body.code, body.nom, body.description, body.logo_url, rid))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Contacts, plages d'adresses et imprimantes d'une bibliothèque ─────────────

# Les trois listes suivent le même contrat : lecture ouverte à tout agent
# connecté, écriture réservée à l'administration générale. Un agent de banque de
# prêt doit pouvoir lire le nom de l'imprimante d'étiquettes de son site sans
# détenir le droit de la reconfigurer.

CONTACT_COLS = ["id", "site_id", "fonction", "nom", "email", "telephone", "note",
                "position", "actif"]
PLAGE_COLS = ["id", "site_id", "libelle", "cidr", "usage_prevu", "note", "actif"]
IMPRIMANTE_COLS = ["id", "site_id", "nom", "file_impression", "usage_prevu",
                   "emplacement", "adresse_ip", "par_defaut", "actif"]


def _lignes(cur, table, colonnes, site_id, tri):
    cur.execute(f"SELECT {','.join(colonnes)} FROM {table} WHERE site_id=%s ORDER BY {tri}",
                (site_id,))
    return [dict(zip(colonnes, r)) for r in cur.fetchall()]


@router.get("/{site_id}/contacts", summary="Correspondants d'une bibliothèque",
            description="Un contact est identifié par sa fonction : c'est elle qui "
                        "survit au départ de la personne qui l'occupe.")
def list_contacts(site_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    lignes = _lignes(cur, "site_contacts", CONTACT_COLS, site_id, "position, fonction")
    cur.close()
    return lignes


@router.post("/{site_id}/contacts", status_code=201, summary="Ajouter un correspondant")
def create_contact(site_id: int, body: ContactIn, conn=Depends(get_db),
                   _=Depends(require_admin_general)):
    cur = conn.cursor()
    _site_existe(cur, site_id)
    cur.execute("INSERT INTO site_contacts (site_id, fonction, nom, email, telephone, note, "
                "position, actif) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (site_id, body.fonction, body.nom, body.email, body.telephone,
                 body.note, body.position, int(body.actif)))
    conn.commit()
    nouveau = cur.lastrowid
    cur.close()
    return {"id": nouveau, "site_id": site_id, **body.model_dump()}


@router.put("/{site_id}/contacts/{contact_id}", summary="Modifier un correspondant")
def update_contact(site_id: int, contact_id: int, body: ContactIn, conn=Depends(get_db),
                   _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM site_contacts WHERE id=%s AND site_id=%s", (contact_id, site_id))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Contact introuvable pour cette bibliothèque")
    cur.execute("UPDATE site_contacts SET fonction=%s, nom=%s, email=%s, telephone=%s, "
                "note=%s, position=%s, actif=%s WHERE id=%s",
                (body.fonction, body.nom, body.email, body.telephone, body.note,
                 body.position, int(body.actif), contact_id))
    conn.commit()
    cur.close()
    return {"id": contact_id, "site_id": site_id, **body.model_dump()}


@router.delete("/{site_id}/contacts/{contact_id}", status_code=204,
               summary="Supprimer un correspondant")
def delete_contact(site_id: int, contact_id: int, conn=Depends(get_db),
                   _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("DELETE FROM site_contacts WHERE id=%s AND site_id=%s", (contact_id, site_id))
    conn.commit()
    cur.close()


@router.get("/{site_id}/plages-ip", summary="Plages d'adresses réseau reconnues")
def list_plages(site_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    lignes = _lignes(cur, "site_plages_ip", PLAGE_COLS, site_id, "usage_prevu, cidr")
    cur.close()
    return lignes


@router.post("/{site_id}/plages-ip", status_code=201, summary="Déclarer une plage d'adresses")
def create_plage(site_id: int, body: PlageIpIn, conn=Depends(get_db),
                 _=Depends(require_admin_general)):
    if body.usage_prevu not in USAGES_PLAGE:
        raise HTTPException(400, f"Usage inconnu : {body.usage_prevu}")
    cidr = _reseau_valide(body.cidr)
    cur = conn.cursor()
    _site_existe(cur, site_id)
    cur.execute("INSERT INTO site_plages_ip (site_id, libelle, cidr, usage_prevu, note, actif) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (site_id, body.libelle, cidr, body.usage_prevu, body.note, int(body.actif)))
    conn.commit()
    nouveau = cur.lastrowid
    cur.close()
    return {"id": nouveau, "site_id": site_id, **body.model_dump(), "cidr": cidr}


@router.put("/{site_id}/plages-ip/{plage_id}", summary="Modifier une plage d'adresses")
def update_plage(site_id: int, plage_id: int, body: PlageIpIn, conn=Depends(get_db),
                 _=Depends(require_admin_general)):
    if body.usage_prevu not in USAGES_PLAGE:
        raise HTTPException(400, f"Usage inconnu : {body.usage_prevu}")
    cidr = _reseau_valide(body.cidr)
    cur = conn.cursor()
    cur.execute("SELECT id FROM site_plages_ip WHERE id=%s AND site_id=%s", (plage_id, site_id))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Plage introuvable pour cette bibliothèque")
    cur.execute("UPDATE site_plages_ip SET libelle=%s, cidr=%s, usage_prevu=%s, note=%s, "
                "actif=%s WHERE id=%s",
                (body.libelle, cidr, body.usage_prevu, body.note, int(body.actif), plage_id))
    conn.commit()
    cur.close()
    return {"id": plage_id, "site_id": site_id, **body.model_dump(), "cidr": cidr}


@router.delete("/{site_id}/plages-ip/{plage_id}", status_code=204,
               summary="Supprimer une plage d'adresses")
def delete_plage(site_id: int, plage_id: int, conn=Depends(get_db),
                 _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("DELETE FROM site_plages_ip WHERE id=%s AND site_id=%s", (plage_id, site_id))
    conn.commit()
    cur.close()


@router.get("/{site_id}/imprimantes", summary="Imprimantes rattachées à une bibliothèque",
            description="Le nom de file est celui que le poste expose au pilote "
                        "d'impression : c'est cette chaîne, et elle seule, qui adresse "
                        "la machine.")
def list_imprimantes(site_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    lignes = _lignes(cur, "site_imprimantes", IMPRIMANTE_COLS, site_id, "usage_prevu, nom")
    cur.close()
    return lignes


def _defaut_unique(cur, site_id: int, usage: str, garde_id: int):
    """Une seule imprimante par défaut et par usage sur un site.

    Deux imprimantes d'étiquettes marquées par défaut donneraient un tirage au
    sort à chaque impression, et l'agent croirait à une panne intermittente.
    """
    cur.execute("UPDATE site_imprimantes SET par_defaut=0 "
                "WHERE site_id=%s AND usage_prevu=%s AND id<>%s", (site_id, usage, garde_id))


@router.post("/{site_id}/imprimantes", status_code=201, summary="Déclarer une imprimante")
def create_imprimante(site_id: int, body: ImprimanteIn, conn=Depends(get_db),
                      _=Depends(require_admin_general)):
    if body.usage_prevu not in USAGES_IMPRIMANTE:
        raise HTTPException(400, f"Usage inconnu : {body.usage_prevu}")
    cur = conn.cursor()
    _site_existe(cur, site_id)
    cur.execute("INSERT INTO site_imprimantes (site_id, nom, file_impression, usage_prevu, "
                "emplacement, adresse_ip, par_defaut, actif) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (site_id, body.nom, body.file_impression, body.usage_prevu,
                 body.emplacement, body.adresse_ip, int(body.par_defaut), int(body.actif)))
    nouveau = cur.lastrowid
    if body.par_defaut:
        _defaut_unique(cur, site_id, body.usage_prevu, nouveau)
    conn.commit()
    cur.close()
    return {"id": nouveau, "site_id": site_id, **body.model_dump()}


@router.put("/{site_id}/imprimantes/{imprimante_id}", summary="Modifier une imprimante")
def update_imprimante(site_id: int, imprimante_id: int, body: ImprimanteIn,
                      conn=Depends(get_db), _=Depends(require_admin_general)):
    if body.usage_prevu not in USAGES_IMPRIMANTE:
        raise HTTPException(400, f"Usage inconnu : {body.usage_prevu}")
    cur = conn.cursor()
    cur.execute("SELECT id FROM site_imprimantes WHERE id=%s AND site_id=%s",
                (imprimante_id, site_id))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Imprimante introuvable pour cette bibliothèque")
    cur.execute("UPDATE site_imprimantes SET nom=%s, file_impression=%s, usage_prevu=%s, "
                "emplacement=%s, adresse_ip=%s, par_defaut=%s, actif=%s WHERE id=%s",
                (body.nom, body.file_impression, body.usage_prevu, body.emplacement,
                 body.adresse_ip, int(body.par_defaut), int(body.actif), imprimante_id))
    if body.par_defaut:
        _defaut_unique(cur, site_id, body.usage_prevu, imprimante_id)
    conn.commit()
    cur.close()
    return {"id": imprimante_id, "site_id": site_id, **body.model_dump()}


@router.delete("/{site_id}/imprimantes/{imprimante_id}", status_code=204,
               summary="Supprimer une imprimante")
def delete_imprimante(site_id: int, imprimante_id: int, conn=Depends(get_db),
                      _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("DELETE FROM site_imprimantes WHERE id=%s AND site_id=%s",
                (imprimante_id, site_id))
    conn.commit()
    cur.close()


@router.get("/reconnaissance", summary="Bibliothèque reconnue par son adresse réseau",
            description="Rend la bibliothèque dont une plage déclarée contient "
                        "l'adresse indiquée, ou celle de l'appelant si aucune n'est "
                        "fournie. Les imprimantes du site sont jointes, de sorte qu'un "
                        "poste sache où imprimer sans être configuré un par un.")
def reconnaissance(request: Request, ip: Optional[str] = Query(None),
                   conn=Depends(get_db), _=Depends(get_current_user)):
    adresse = (ip or (request.client.host if request.client else "") or "").strip()
    if not adresse:
        raise HTTPException(400, "Aucune adresse à reconnaître")
    try:
        ipaddress.ip_address(adresse)
    except ValueError:
        raise HTTPException(400, f"Adresse invalide : {adresse}")
    cur = conn.cursor()
    cur.execute("SELECT p.site_id, p.cidr, p.libelle, p.usage_prevu, s.code, s.nom "
                "FROM site_plages_ip p JOIN sites s ON s.id = p.site_id "
                "WHERE p.actif=1 AND s.actif=1")
    plages = [{"site_id": r[0], "cidr": r[1], "libelle": r[2], "usage_prevu": r[3],
               "code": r[4], "nom": r[5], "actif": 1} for r in cur.fetchall()]
    meilleure = sites_reseau.site_pour_adresse(plages, adresse)
    if not meilleure:
        cur.close()
        return {"adresse": adresse, "reconnue": False, "site": None, "imprimantes": []}
    imprimantes = _lignes(cur, "site_imprimantes", IMPRIMANTE_COLS,
                          meilleure["site_id"], "usage_prevu, nom")
    cur.close()
    return {"adresse": adresse, "reconnue": True, "site": meilleure,
            "imprimantes": [i for i in imprimantes if i["actif"]]}
