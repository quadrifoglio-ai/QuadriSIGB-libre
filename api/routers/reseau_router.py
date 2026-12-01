"""Fonctionnement en réseau : réglages, cartes, tarifs, statuts et codes-barres."""
from datetime import date
from typing import Optional

from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from auth import get_current_user, require_admin_general, require_module_admin
from db import get_db
from services import cartes_lecteur, code_barres, perimetre, statuts_exemplaire, tarifs_abonnement

router = APIRouter(prefix="/api/reseau", tags=["reseau"])


def _sites_nommes(conn, ids=None) -> list:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, code, nom FROM sites WHERE actif=1 ORDER BY nom")
    lignes = cur.fetchall()
    cur.close()
    if ids is None:
        return lignes
    return [l for l in lignes if l["id"] in ids]


# ── Périmètre de l'agent et réglages du réseau ───────────────────────────────

@router.get("/perimetre", summary="Périmètre du compte connecté",
            description="Sert aux écrans : bibliothèques accessibles et modes du réseau.")
def mon_perimetre(conn=Depends(get_db), user=Depends(get_current_user)):
    sites = perimetre.sites_du_compte(conn, user)
    return {
        "restreint": sites is not None,
        "sites": _sites_nommes(conn, sites),
        "acquisitions_mode": perimetre.mode_acquisitions(conn),
        "usagers_visibilite": perimetre.visibilite_usagers(conn),
        "cartes_mode": perimetre.mode_cartes(conn),
        "acquisitions_cloisonnees": perimetre.sites_acquisitions(conn, user) is not None,
        "usagers_cloisonnes": perimetre.sites_usagers(conn, user) is not None,
    }


class ReglagesIn(BaseModel):
    acquisitions_mode: str
    usagers_visibilite: str
    quota_pret: int = 0


def _ecrire_param(cur, cle, valeur):
    cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
                "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, valeur))


@router.get("/reglages", summary="Réglages du réseau")
def lire_reglages(conn=Depends(get_db), _=Depends(require_admin_general)):
    try:
        quota = int(perimetre.reglage(conn, "reseau_quota_pret", "0"))
    except ValueError:
        quota = 0
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM utilisateurs WHERE sites_access IS NOT NULL "
                "AND JSON_LENGTH(sites_access)>0 AND role NOT IN ('admin_general','demo')")
    restreints = cur.fetchone()[0]
    cur.close()
    return {
        "acquisitions_mode": perimetre.mode_acquisitions(conn),
        "usagers_visibilite": perimetre.visibilite_usagers(conn),
        "cartes_mode": perimetre.mode_cartes(conn),
        "quota_pret": quota,
        "comptes_limites": restreints,
    }


@router.put("/reglages", summary="Modifier les réglages du réseau")
def modifier_reglages(body: ReglagesIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    if body.acquisitions_mode not in perimetre.MODES_ACQUISITIONS:
        raise HTTPException(400, "Mode d'acquisitions inconnu")
    if body.usagers_visibilite not in perimetre.VISIBILITES_USAGERS:
        raise HTTPException(400, "Visibilité des usagers inconnue")
    if body.quota_pret < 0:
        raise HTTPException(400, "Le quota du réseau ne peut pas être négatif")
    cur = conn.cursor()
    _ecrire_param(cur, "reseau_acquisitions_mode", body.acquisitions_mode)
    _ecrire_param(cur, "reseau_usagers_visibilite", body.usagers_visibilite)
    _ecrire_param(cur, "reseau_quota_pret", str(body.quota_pret))
    conn.commit()
    cur.close()
    return lire_reglages(conn)


# ── Cartes de lecteur ────────────────────────────────────────────────────────

class CarteIn(BaseModel):
    numero: Optional[str] = None
    site_id: Optional[int] = None
    type_abonnement_id: Optional[int] = None
    date_inscription: Optional[date] = None
    date_expiration: Optional[date] = None
    cotisation: Optional[float] = None
    cotisation_reglee: bool = False
    actif: bool = True
    note: Optional[str] = None


_CARTE_SELECT = """SELECT c.id, c.usager_id, c.numero, c.numero_ancien, c.site_id, s.nom AS site_nom,
       c.type_abonnement_id, ta.nom AS abonnement_nom, c.date_inscription, c.date_expiration,
       c.cotisation, c.cotisation_reglee, c.actif, c.note
FROM usager_cartes c
LEFT JOIN sites s ON s.id=c.site_id
LEFT JOIN types_abonnement ta ON ta.id=c.type_abonnement_id"""


def _carte_fmt(r: dict) -> dict:
    for cle in ("date_inscription", "date_expiration"):
        if r.get(cle):
            r[cle] = r[cle].isoformat()
    if r.get("cotisation") is not None:
        r["cotisation"] = float(r["cotisation"])
    r["cotisation_reglee"] = bool(r["cotisation_reglee"])
    r["actif"] = bool(r["actif"])
    return r


def _contexte_lecteur(cur, usager_id: int, site_id, support=None, section=None, fonds_id=None) -> dict:
    cur.execute("SELECT ville, type_usager, date_naissance FROM usagers WHERE id=%s", (usager_id,))
    u = cur.fetchone() or {}
    return {"site_id": site_id, "commune": u.get("ville"), "type_usager": u.get("type_usager"),
            "age": tarifs_abonnement.age_a(u.get("date_naissance")),
            "support": support, "section": section, "fonds_id": fonds_id}


@router.get("/usagers/{usager_id}/cartes", summary="Cartes d'un lecteur")
def cartes_du_lecteur(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute(_CARTE_SELECT + " WHERE c.usager_id=%s ORDER BY s.nom, c.id", (usager_id,))
    lignes = [_carte_fmt(r) for r in cur.fetchall()]
    cur.close()
    return {"mode": perimetre.mode_cartes(conn), "cartes": lignes}


@router.post("/usagers/{usager_id}/cartes", status_code=201, summary="Établir une carte",
             description="En carte unique, la ligne ne porte aucun numéro : elle fixe les droits et la "
                         "cotisation du lecteur dans cette bibliothèque.")
def creer_carte(usager_id: int, body: CarteIn, conn=Depends(get_db),
                user=Depends(require_module_admin("usagers"))):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id)
    if site_id is None:
        raise HTTPException(400, "Précisez la bibliothèque de cette carte")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM usagers WHERE id=%s", (usager_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Usager introuvable")
    cur.execute("SELECT id FROM usager_cartes WHERE usager_id=%s AND site_id=%s AND actif=1",
                (usager_id, site_id))
    if cur.fetchone():
        cur.close()
        raise HTTPException(400, "Ce lecteur a déjà une carte active dans cette bibliothèque")

    numero = None
    if perimetre.mode_cartes(conn) == "multiple":
        numero = (body.numero or "").strip() or cartes_lecteur.prochain_numero(cur)
    elif (body.numero or "").strip():
        cur.close()
        raise HTTPException(400, "Le réseau fonctionne en carte unique : cette ligne ne porte pas de numéro")
    if numero and not cartes_lecteur.numero_libre(cur, numero):
        cur.close()
        raise HTTPException(400, f"Numéro déjà utilisé : {numero}")

    debut = body.date_inscription or date.today()
    fin = body.date_expiration
    cotisation = body.cotisation
    if body.type_abonnement_id:
        cur.execute("SELECT duree_mois FROM types_abonnement WHERE id=%s", (body.type_abonnement_id,))
        ab = cur.fetchone()
        if not ab:
            cur.close()
            raise HTTPException(400, "Type d'abonnement introuvable")
        if not fin and ab["duree_mois"]:
            fin = debut + relativedelta(months=ab["duree_mois"])
        if cotisation is None:
            contexte = _contexte_lecteur(cur, usager_id, site_id)
            cotisation = tarifs_abonnement.applicable(cur, body.type_abonnement_id, contexte)["montant"]

    cur.execute("INSERT INTO usager_cartes (usager_id, numero, site_id, type_abonnement_id, date_inscription, "
                "date_expiration, cotisation, cotisation_reglee, actif, note) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,1,%s)",
                (usager_id, numero, site_id, body.type_abonnement_id, debut, fin, cotisation,
                 int(body.cotisation_reglee), body.note))
    identifiant = cur.lastrowid
    conn.commit()
    cur.execute(_CARTE_SELECT + " WHERE c.id=%s", (identifiant,))
    ligne = _carte_fmt(cur.fetchone())
    cur.close()
    return ligne


@router.put("/cartes/{carte_id}", summary="Modifier une carte")
def modifier_carte(carte_id: int, body: CarteIn, conn=Depends(get_db),
                   user=Depends(require_module_admin("usagers"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, site_id, numero FROM usager_cartes WHERE id=%s", (carte_id,))
    existante = cur.fetchone()
    if not existante:
        cur.close()
        raise HTTPException(404, "Carte introuvable")
    site_id = body.site_id if body.site_id is not None else existante["site_id"]
    sites = perimetre.sites_du_compte(conn, user)
    try:
        perimetre.exiger_site(conn, user, existante["site_id"], sites)
        perimetre.exiger_site(conn, user, site_id, sites)
    except HTTPException:
        cur.close()
        raise
    numero = (body.numero or "").strip() or None
    if perimetre.mode_cartes(conn) == "unique" and numero and numero != existante["numero"]:
        cur.close()
        raise HTTPException(400, "Le réseau fonctionne en carte unique : cette ligne ne porte pas de numéro")
    if numero and not cartes_lecteur.numero_libre(cur, numero, sauf_carte=carte_id):
        cur.close()
        raise HTTPException(400, f"Numéro déjà utilisé : {numero}")
    cur.execute("UPDATE usager_cartes SET numero=%s, site_id=%s, type_abonnement_id=%s, date_inscription=%s, "
                "date_expiration=%s, cotisation=%s, cotisation_reglee=%s, actif=%s, note=%s WHERE id=%s",
                (numero, site_id, body.type_abonnement_id, body.date_inscription, body.date_expiration,
                 body.cotisation, int(body.cotisation_reglee), int(body.actif), body.note, carte_id))
    conn.commit()
    cur.execute(_CARTE_SELECT + " WHERE c.id=%s", (carte_id,))
    ligne = _carte_fmt(cur.fetchone())
    cur.close()
    return ligne


@router.delete("/cartes/{carte_id}", status_code=204, summary="Supprimer une carte")
def supprimer_carte(carte_id: int, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM usager_cartes WHERE id=%s", (carte_id,))
    conn.commit()
    cur.close()


class ModeCartesIn(BaseModel):
    mode: str


@router.get("/cartes-mode/apercu", summary="Effet du passage à la carte unique")
def apercu_carte_unique(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    apercu = cartes_lecteur.apercu_unification(cur)
    cur.close()
    return {"mode": perimetre.mode_cartes(conn), **apercu}


@router.post("/cartes-mode", summary="Changer le mode des cartes",
             description="Le passage à la carte unique retire les numéros secondaires et conserve, "
                         "bibliothèque par bibliothèque, l'abonnement et la cotisation. Les anciens "
                         "numéros continuent d'identifier le lecteur. Le retour au mode multiple "
                         "les rétablit.")
def changer_mode_cartes(body: ModeCartesIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    if body.mode not in perimetre.MODES_CARTES:
        raise HTTPException(400, "Mode de cartes inconnu")
    cur = conn.cursor()
    touchees = 0
    if body.mode != perimetre.mode_cartes(conn):
        touchees = cartes_lecteur.unifier(cur) if body.mode == "unique" else cartes_lecteur.retablir(cur)
    _ecrire_param(cur, "reseau_cartes_mode", body.mode)
    conn.commit()
    cur.close()
    return {"mode": body.mode, "cartes_modifiees": touchees}


# ── Tarifs et cotisations ────────────────────────────────────────────────────

class TarifIn(BaseModel):
    libelle: str = ""
    site_id: Optional[int] = None
    commune: Optional[str] = None
    type_usager: Optional[str] = None
    age_min: Optional[int] = None
    age_max: Optional[int] = None
    support: Optional[str] = None
    section: Optional[str] = None
    fonds_id: Optional[int] = None
    montant: float = 0
    actif: bool = True


_TARIF_COLS = ("libelle", "site_id", "commune", "type_usager", "age_min", "age_max",
               "support", "section", "fonds_id", "montant", "actif")


def _tarif_fmt(r: dict) -> dict:
    r["montant"] = float(r["montant"])
    r["actif"] = bool(r["actif"])
    r.pop("created_at", None)
    return r


def _valeurs_tarif(body: TarifIn) -> list:
    if body.montant < 0:
        raise HTTPException(400, "Le montant ne peut pas être négatif")
    if body.age_min is not None and body.age_max is not None and body.age_min > body.age_max:
        raise HTTPException(400, "L'âge minimal dépasse l'âge maximal")
    return [(getattr(body, c) or None) if c in ("commune", "type_usager", "support", "section")
            else (int(body.actif) if c == "actif" else getattr(body, c)) for c in _TARIF_COLS]


@router.get("/abonnements/{abo_id}/tarifs", summary="Lignes de tarif d'un type d'abonnement")
def lister_tarifs(abo_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT t.*, s.nom AS site_nom, f.nom AS fonds_nom FROM abonnement_tarifs t "
                "LEFT JOIN sites s ON s.id=t.site_id LEFT JOIN fonds f ON f.id=t.fonds_id "
                "WHERE t.type_abonnement_id=%s ORDER BY s.nom, t.id", (abo_id,))
    lignes = [_tarif_fmt(r) for r in cur.fetchall()]
    cur.close()
    return lignes


@router.post("/abonnements/{abo_id}/tarifs", status_code=201, summary="Ajouter une ligne de tarif")
def creer_tarif(abo_id: int, body: TarifIn, conn=Depends(get_db),
                user=Depends(require_module_admin("parametres"))):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id)
    valeurs = _valeurs_tarif(body)
    valeurs[_TARIF_COLS.index("site_id")] = site_id
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM types_abonnement WHERE id=%s", (abo_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Type d'abonnement introuvable")
    cur.execute(f"INSERT INTO abonnement_tarifs (type_abonnement_id,{','.join(_TARIF_COLS)}) "
                f"VALUES (%s,{','.join(['%s'] * len(_TARIF_COLS))})", [abo_id] + valeurs)
    identifiant = cur.lastrowid
    conn.commit()
    cur.execute("SELECT * FROM abonnement_tarifs WHERE id=%s", (identifiant,))
    ligne = _tarif_fmt(cur.fetchone())
    cur.close()
    return ligne


@router.put("/tarifs/{tarif_id}", summary="Modifier une ligne de tarif")
def modifier_tarif(tarif_id: int, body: TarifIn, conn=Depends(get_db),
                   user=Depends(require_module_admin("parametres"))):
    valeurs = _valeurs_tarif(body)
    sites = perimetre.sites_du_compte(conn, user)
    cur = conn.cursor(dictionary=True)
    if sites is not None:
        # Une ligne valable pour tout le réseau ne se modifie pas depuis une bibliothèque.
        cur.execute("SELECT COALESCE(t.site_id, a.site_id) AS site FROM abonnement_tarifs t "
                    "JOIN types_abonnement a ON a.id=t.type_abonnement_id WHERE t.id=%s", (tarif_id,))
        existante = cur.fetchone()
        if existante and (existante["site"] is None or existante["site"] not in sites):
            cur.close()
            raise HTTPException(403, "Cette ligne de tarif est hors du périmètre de votre compte")
        try:
            valeurs[_TARIF_COLS.index("site_id")] = perimetre.site_pour_creation(conn, user, body.site_id, sites)
        except HTTPException:
            cur.close()
            raise
    cur.execute(f"UPDATE abonnement_tarifs SET {','.join(c + '=%s' for c in _TARIF_COLS)} WHERE id=%s",
                valeurs + [tarif_id])
    conn.commit()
    cur.execute("SELECT * FROM abonnement_tarifs WHERE id=%s", (tarif_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Ligne de tarif introuvable")
    return _tarif_fmt(ligne)


@router.delete("/tarifs/{tarif_id}", status_code=204, summary="Supprimer une ligne de tarif")
def supprimer_tarif(tarif_id: int, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM abonnement_tarifs WHERE id=%s", (tarif_id,))
    conn.commit()
    cur.close()


@router.get("/usagers/{usager_id}/tarif", summary="Cotisation applicable à un lecteur",
            description="Rend le montant retenu pour ce type d'abonnement, cette bibliothèque et, "
                        "au besoin, ce support, cette section ou ce fonds.")
def tarif_du_lecteur(usager_id: int, type_abonnement_id: int = Query(...),
                     site_id: Optional[int] = Query(None), support: Optional[str] = Query(None),
                     section: Optional[str] = Query(None), fonds_id: Optional[int] = Query(None),
                     conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    contexte = _contexte_lecteur(cur, usager_id, site_id, support, section, fonds_id)
    resultat = tarifs_abonnement.applicable(cur, type_abonnement_id, contexte)
    cur.close()
    if not resultat["trouve"]:
        raise HTTPException(404, "Type d'abonnement introuvable")
    return resultat


# ── Statuts et codes de gestion des exemplaires ──────────────────────────────

class ValeurExemplaireIn(BaseModel):
    famille: str = "statut"
    code: Optional[str] = None
    libelle: str
    pretable: bool = False
    reservable: bool = True
    visible_portail: bool = True
    position: int = 100
    actif: bool = True


@router.get("/statuts-exemplaire", summary="Statuts et codes de gestion des exemplaires")
def lister_statuts(famille: Optional[str] = Query(None), actifs: bool = Query(False),
                   conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    lignes = statuts_exemplaire.lister(cur, famille, actifs)
    if lignes:
        cur.execute("SELECT statut, COUNT(*) FROM exemplaires GROUP BY statut")
        usage = {l[0]: l[1] for l in cur.fetchall()}
        cur.execute("SELECT code_gestion, COUNT(*) FROM exemplaires WHERE code_gestion IS NOT NULL GROUP BY code_gestion")
        usage_gestion = {l[0]: l[1] for l in cur.fetchall()}
        for l in lignes:
            l["nb_exemplaires"] = (usage if l["famille"] == "statut" else usage_gestion).get(l["code"], 0)
        # Le statut du prêt hors site se déduit du prêt : il ne se pose pas à la main.
        deduit = statuts_exemplaire.code_hors_site(cur)
        for l in lignes:
            l["deduit"] = l["famille"] == "statut" and l["code"] == deduit
    cur.close()
    return lignes


@router.post("/statuts-exemplaire", status_code=201, summary="Ajouter un statut ou un code de gestion")
def creer_statut(body: ValeurExemplaireIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    if body.famille not in statuts_exemplaire.FAMILLES:
        raise HTTPException(400, "Famille inconnue")
    if not statuts_exemplaire.code_valide(body.code or ""):
        raise HTTPException(400, "Le code admet de 2 à 40 minuscules sans accent, chiffres ou tirets bas")
    if not body.libelle.strip():
        raise HTTPException(400, "Le libellé est obligatoire")
    cur = conn.cursor()
    if statuts_exemplaire.lire(cur, body.famille, body.code):
        cur.close()
        raise HTTPException(400, "Ce code existe déjà")
    cur.execute("INSERT INTO exemplaire_statuts (famille, code, libelle, pretable, reservable, visible_portail, "
                "position, systeme, actif) VALUES (%s,%s,%s,%s,%s,%s,%s,0,%s)",
                (body.famille, body.code, body.libelle.strip(), int(body.pretable), int(body.reservable),
                 int(body.visible_portail), body.position, int(body.actif)))
    conn.commit()
    ligne = statuts_exemplaire.lire(cur, body.famille, body.code)
    cur.close()
    return ligne


@router.put("/statuts-exemplaire/{famille}/{code}", summary="Modifier un statut ou un code de gestion")
def modifier_statut(famille: str, code: str, body: ValeurExemplaireIn, conn=Depends(get_db),
                    _=Depends(require_admin_general)):
    cur = conn.cursor()
    existant = statuts_exemplaire.lire(cur, famille, code)
    if not existant:
        cur.close()
        raise HTTPException(404, "Valeur introuvable")
    if not body.libelle.strip():
        cur.close()
        raise HTTPException(400, "Le libellé est obligatoire")
    if existant["systeme"] and not body.actif:
        cur.close()
        raise HTTPException(400, "Le logiciel se sert de cette valeur : elle ne peut pas être désactivée")
    pretable = body.pretable
    if famille == "statut" and code in statuts_exemplaire.EFFETS_FIGES:
        pretable = bool(statuts_exemplaire.EFFETS_FIGES[code]["pretable"])
    cur.execute("UPDATE exemplaire_statuts SET libelle=%s, pretable=%s, reservable=%s, visible_portail=%s, "
                "position=%s, actif=%s WHERE famille=%s AND code=%s",
                (body.libelle.strip(), int(pretable), int(body.reservable), int(body.visible_portail),
                 body.position, int(body.actif), famille, code))
    conn.commit()
    ligne = statuts_exemplaire.lire(cur, famille, code)
    cur.close()
    return ligne


@router.delete("/statuts-exemplaire/{famille}/{code}", status_code=204, summary="Supprimer une valeur")
def supprimer_statut(famille: str, code: str, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    existant = statuts_exemplaire.lire(cur, famille, code)
    if not existant:
        cur.close()
        raise HTTPException(404, "Valeur introuvable")
    if existant["systeme"]:
        cur.close()
        raise HTTPException(400, "Le logiciel se sert de cette valeur : elle ne peut pas être supprimée")
    colonne = "statut" if famille == "statut" else "code_gestion"
    cur.execute(f"SELECT COUNT(*) FROM exemplaires WHERE {colonne}=%s", (code,))
    nb = cur.fetchone()[0]
    if nb:
        cur.close()
        raise HTTPException(400, f"{nb} exemplaire(s) portent encore cette valeur : changez-la d'abord par un panier")
    cur.execute("DELETE FROM exemplaire_statuts WHERE famille=%s AND code=%s", (famille, code))
    conn.commit()
    cur.close()


# ── Codes-barres ─────────────────────────────────────────────────────────────

@router.get("/code-barres/prochain", summary="Prochain code-barres d'une bibliothèque")
def prochain_code_barres(site_id: int = Query(...), conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    code = code_barres.prochain(cur, site_id)
    cur.close()
    return {"site_id": site_id, "code_barres": code}


@router.get("/code-barres/ecarts", summary="Exemplaires dont le code ne suit pas le préfixe de leur site")
def ecarts_code_barres(site_id: Optional[int] = Query(None), limite: int = Query(200, le=1000),
                       conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    resultat = code_barres.ecarts(cur, site_id, limite)
    cur.close()
    return resultat
