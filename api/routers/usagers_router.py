"""
CRUD usagers + types d'abonnement.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, field_validator
from typing import Optional
from datetime import date, datetime, timedelta
from db import get_db
from auth import get_current_user, require_module_admin, require_admin_general
from services import usagers_doublons, usagers_fusion, perimetre, cartes_lecteur, fiche_lecteur
import bcrypt

router = APIRouter(prefix="/api/usagers", tags=["usagers"])
abos_router = APIRouter(prefix="/api/admin/abonnements", tags=["admin-abonnements"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class AbonnementIn(BaseModel):
    nom: str
    type_usager: str = "tous"
    duree_mois: int = 12
    quota_pret: int = 5
    quota_reservation: int = 3
    duree_pret_jours: int = 21
    duree_prolongation_jours: int = 14
    tarif: float = 0.0
    mode_retard: str = "aucun"
    tarif_retard_jour: float = 0.10
    retard_amende_max: float = 5.00
    suspension_jours_par_jour: int = 1
    actif: bool = True
    # Vide : type commun au réseau. Renseigné : type propre à une bibliothèque.
    site_id: Optional[int] = None
    # Plafond de prêts simultanés sur tout le réseau pour ce type ; vide : réglage du réseau.
    quota_reseau: Optional[int] = None

class UsagerIn(BaseModel):
    numero: Optional[str] = None          # None = auto-incrémental
    type_usager: str = "individuel"
    accept_courrier: bool = True
    accept_newsletter: bool = True
    sous_tutelle: bool = False
    champs: Optional[dict] = None         # champs personnalisés, par code
    nom: str
    prenom: Optional[str] = None
    raison_sociale: Optional[str] = None
    date_naissance: Optional[date] = None
    email: Optional[str] = None
    telephone: Optional[str] = None
    adresse: Optional[str] = None
    complement: Optional[str] = None
    code_postal: Optional[str] = None
    ville: Optional[str] = None
    pays: str = "France"
    type_abonnement_id: Optional[int] = None
    date_inscription: Optional[date] = None
    date_expiration: Optional[date] = None
    compte_maitre_id: Optional[int] = None
    solde_portefeuille: float = 0.0
    site_id: Optional[int] = None
    actif: bool = True
    note: Optional[str] = None
    accept_mail: bool = True
    accept_sms: bool = True
    sip2_pin: Optional[str] = None  # texte brut → hashé bcrypt en base
    # Champs propres au réseau
    sexe: Optional[str] = None
    csp: Optional[str] = None
    etablissement: Optional[str] = None
    classe: Optional[str] = None
    code_quartier: Optional[str] = None

    @field_validator("sip2_pin")
    @classmethod
    def _pin_assez_long(cls, v: Optional[str]) -> Optional[str]:
        """Même exigence que l'espace lecteur : huit caractères au moins.
        Sans ce contrôle, la règle ne tenait que dans le navigateur et un appel
        direct à l'API posait un mot de passe de deux caractères."""
        if v and len(v) < 8:
            raise ValueError("Le mot de passe doit comporter au moins 8 caractères")
        return v

class CreditPortefeuille(BaseModel):
    montant: float
    sens: str = "credit"   # credit | debit


# ── Helpers ───────────────────────────────────────────────────────────────────

def _row_to_dict(row, cols) -> dict:
    d = dict(zip(cols, row))
    for k, v in d.items():
        if isinstance(v, (date, datetime)):
            d[k] = v.isoformat()
    return d

def _next_numero(cur) -> str:
    return cartes_lecteur.prochain_numero(cur)


# ── Types d'abonnement ────────────────────────────────────────────────────────

ABO_COLS = ["id","nom","type_usager","duree_mois","quota_pret","quota_reservation","duree_pret_jours",
            "duree_prolongation_jours","tarif","mode_retard","tarif_retard_jour","retard_amende_max",
            "suspension_jours_par_jour","actif","site_id","quota_reseau"]


@abos_router.get("")
def list_abonnements(conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "site_id", avec_nul=True)
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(ABO_COLS)} FROM types_abonnement WHERE {filtre} ORDER BY nom", valeurs)
    rows = [_row_to_dict(r, ABO_COLS) for r in cur.fetchall()]
    cur.close()
    return rows

@abos_router.post("", status_code=201)
def create_abonnement(body: AbonnementIn, conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO types_abonnement (nom,type_usager,duree_mois,quota_pret,quota_reservation,duree_pret_jours,duree_prolongation_jours,tarif,mode_retard,tarif_retard_jour,retard_amende_max,suspension_jours_par_jour,actif,site_id,quota_reseau) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (body.nom, body.type_usager, body.duree_mois, body.quota_pret, body.quota_reservation, body.duree_pret_jours, body.duree_prolongation_jours, body.tarif, body.mode_retard, body.tarif_retard_jour, body.retard_amende_max, body.suspension_jours_par_jour, int(body.actif), site_id, body.quota_reseau or None)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.execute(f"SELECT {','.join(ABO_COLS)} FROM types_abonnement WHERE id=%s", (new_id,))
    row = cur.fetchone()
    cur.close()
    return _row_to_dict(row, ABO_COLS)

@abos_router.put("/{abo_id}")
def update_abonnement(abo_id: int, body: AbonnementIn, conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id)
    cur = conn.cursor()
    cur.execute(
        "UPDATE types_abonnement SET nom=%s,type_usager=%s,duree_mois=%s,quota_pret=%s,quota_reservation=%s,duree_pret_jours=%s,duree_prolongation_jours=%s,tarif=%s,mode_retard=%s,tarif_retard_jour=%s,retard_amende_max=%s,suspension_jours_par_jour=%s,actif=%s,site_id=%s,quota_reseau=%s WHERE id=%s",
        (body.nom, body.type_usager, body.duree_mois, body.quota_pret, body.quota_reservation, body.duree_pret_jours, body.duree_prolongation_jours, body.tarif, body.mode_retard, body.tarif_retard_jour, body.retard_amende_max, body.suspension_jours_par_jour, int(body.actif), site_id, body.quota_reseau or None, abo_id)
    )
    conn.commit()
    cur.execute(f"SELECT {','.join(ABO_COLS)} FROM types_abonnement WHERE id=%s", (abo_id,))
    row = cur.fetchone()
    cur.close()
    return _row_to_dict(row, ABO_COLS)

@abos_router.delete("/{abo_id}", status_code=204)
def delete_abonnement(abo_id: int, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor()
    cur.execute("UPDATE types_abonnement SET actif=0 WHERE id=%s", (abo_id,))
    conn.commit()
    cur.close()


# ── Usagers CRUD ──────────────────────────────────────────────────────────────

COLS = ["id","numero","type_usager","nom","prenom","raison_sociale","date_naissance",
        "email","telephone","adresse","complement","code_postal","ville","pays","site_id",
        "type_abonnement_id","date_inscription","date_expiration",
        "compte_maitre_id","solde_portefeuille","actif","note",
        "accept_mail","accept_sms","accept_courrier","accept_newsletter","sous_tutelle","courriel_invalide_le",
        "sexe","csp","etablissement","classe","code_quartier",
        "fusionne_dans_id","created_at"]


def _tranche_age(conn, date_naissance):
    """Tranche d'âge calculée à la volée depuis la date de naissance.
    Les bornes sont paramétrables (usager_tranches_age)."""
    if not date_naissance:
        return None
    try:
        from datetime import date as _d
        dn = date_naissance if isinstance(date_naissance, _d) else datetime.strptime(str(date_naissance)[:10], "%Y-%m-%d").date()
    except Exception:
        return None
    today = date.today()
    age = today.year - dn.year - ((today.month, today.day) < (dn.month, dn.day))
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='usager_tranches_age'")
    r = cur.fetchone()
    cur.close()
    raw = (r[0] if r and r[0] else "3,6,11,15,18,26,45,65")
    try:
        bornes = sorted({int(x) for x in raw.split(",") if x.strip().isdigit()})
    except Exception:
        bornes = [3, 6, 11, 15, 18, 26, 45, 65]
    prev = 0
    for b in bornes:
        if age < b:
            return f"{prev}-{b-1} ans"
        prev = b
    return f"{prev} ans et +"

@router.get("", summary="Rechercher des usagers", description="Recherche par nom, prénom, numéro de carte, email. Résultats paginés avec informations d'abonnement.")
def list_usagers(
    q: str = Query("", description="Recherche nom/prénom/numéro/email"),
    inclure_fusionnes: bool = Query(False, description="Montrer aussi les fiches absorbées par une fusion"),
    type_usager: str = Query(""),
    actif: Optional[bool] = Query(None),
    limit: int = Query(50),
    offset: int = Query(0),
    site_id: Optional[int] = Query(None, description="Seuls les lecteurs de cette bibliothèque : "
                                                     "rattachés ou détenteurs d'une carte. Sans valeur : tout le réseau."),
    nom: str = Query("", description="Début ou partie du nom"),
    prenom: str = Query("", description="Partie du prénom"),
    email: str = Query("", description="Partie de l'adresse électronique"),
    ville: str = Query("", description="Commune de résidence"),
    code_postal: str = Query("", description="Début du code postal"),
    age_min: Optional[int] = Query(None, description="Âge minimal, en années révolues"),
    age_max: Optional[int] = Query(None, description="Âge maximal, en années révolues"),
    csp: str = Query("", description="Catégorie socioprofessionnelle"),
    code_quartier: str = Query("", description="Quartier"),
    type_abonnement_id: Optional[int] = Query(None),
    abonnement: str = Query("", description="valide ou expire"),
    conn=Depends(get_db),
    user=Depends(get_current_user),
):
    filtre, valeurs_site = perimetre.clause_usagers(perimetre.sites_usagers(conn, user))
    cur = conn.cursor()
    where, vals = [filtre], list(valeurs_site)
    if not inclure_fusionnes:
        where.append("u.fusionne_dans_id IS NULL")
    if site_id:
        where.append("(u.site_id=%s OR EXISTS (SELECT 1 FROM usager_cartes c_s WHERE c_s.usager_id=u.id "
                     "AND c_s.actif=1 AND c_s.site_id=%s))")
        vals += [site_id, site_id]
    if q and q.strip() not in ("*", "%"):
        where.append("(u.nom LIKE %s OR u.prenom LIKE %s OR u.numero LIKE %s OR u.email LIKE %s OR u.raison_sociale LIKE %s "
                     "OR EXISTS (SELECT 1 FROM usager_cartes c_n WHERE c_n.usager_id=u.id "
                     "AND (c_n.numero LIKE %s OR c_n.numero_ancien LIKE %s)))")
        like = f"%{q}%"
        vals += [like, like, like, like, like, like, like]
    if type_usager:
        where.append("type_usager=%s"); vals.append(type_usager)
    if actif is not None:
        where.append("actif=%s"); vals.append(int(actif))
    for colonne, valeur in (("u.nom", nom), ("u.prenom", prenom), ("u.email", email), ("u.ville", ville), ("u.csp", csp)):
        if valeur.strip():
            where.append(f"{colonne} LIKE %s"); vals.append(f"%{valeur.strip()}%")
    if code_postal.strip():
        where.append("u.code_postal LIKE %s"); vals.append(f"{code_postal.strip()}%")
    if code_quartier.strip():
        where.append("u.code_quartier=%s"); vals.append(code_quartier.strip())
    if age_min is not None:
        where.append("TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE())>=%s"); vals.append(age_min)
    if age_max is not None:
        where.append("TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE())<=%s"); vals.append(age_max)
    if type_abonnement_id:
        where.append("u.type_abonnement_id=%s"); vals.append(type_abonnement_id)
    if abonnement == "valide":
        where.append("u.date_expiration>=CURDATE()")
    elif abonnement == "expire":
        where.append("u.date_expiration<CURDATE()")

    colonnes = ",".join(f"u.{c}" for c in COLS)
    # Le numéro lu au guichet peut être celui d'une carte : l'écran de prêt ouvre alors ce lecteur.
    sql = (f"SELECT {colonnes}, s.nom AS site_nom, ta.nom AS abonnement_nom, "
           "EXISTS (SELECT 1 FROM usager_cartes c_e WHERE c_e.usager_id=u.id AND c_e.actif=1 "
           "AND (c_e.numero=%s OR c_e.numero_ancien=%s)) AS carte_exacte FROM usagers u "
           "LEFT JOIN sites s ON s.id=u.site_id LEFT JOIN types_abonnement ta ON ta.id=u.type_abonnement_id "
           f"WHERE {' AND '.join(where)} ORDER BY u.nom, u.prenom LIMIT %s OFFSET %s")
    cur.execute(sql, [q.strip(), q.strip()] + vals + [limit, offset])
    rows = []
    for r in cur.fetchall():
        ligne = _row_to_dict(r, COLS + ["site_nom", "abonnement_nom", "carte_exacte"])
        ligne["carte_exacte"] = bool(ligne["carte_exacte"])
        ligne["abonnement"] = {"nom": ligne["abonnement_nom"]} if ligne["abonnement_nom"] else None
        rows.append(ligne)

    cur.execute(f"SELECT COUNT(*) FROM usagers u WHERE {' AND '.join(where)}", vals)
    total = cur.fetchone()[0]
    cur.close()
    return {"total": total, "items": rows}


# ── Rapprochement (contrôle de doublon) ──────────────────────────────────────
# Déclaré avant « /{usager_id} » : FastAPI retient la première route qui
# correspond, et « /doublons » serait sinon lu comme un identifiant.

@router.get("/doublons", summary="Comptes proches d'une identité",
            description="Contrôle de rapprochement avant inscription : renvoie les comptes "
                        "lecteurs proches sur la combinaison nom + prénom + date de naissance "
                        "ou sur l'adresse électronique. Insensible à la casse et aux accents. "
                        "Ce contrôle avertit, il ne bloque pas : l'agent décide.")
def rechercher_doublons(
    nom: str = Query("", description="Nom de famille saisi"),
    prenom: str = Query("", description="Prénom saisi"),
    date_naissance: Optional[date] = Query(None, description="Date de naissance saisie"),
    email: str = Query("", description="Adresse électronique saisie"),
    exclure_id: Optional[int] = Query(None, description="Fiche en cours de modification, à ignorer"),
    limite: int = Query(20, description="Nombre maximum de comptes proches remontés"),
    conn=Depends(get_db), _=Depends(get_current_user),
):
    return usagers_doublons.rapprocher(conn, nom, prenom, date_naissance, email,
                                       exclure_id=exclure_id, limite=limite)


# ── Fusion de deux comptes lecteurs ──────────────────────────────────────────

class FusionIn(BaseModel):
    garde_id: int      # compte conservé
    absorbe_id: int    # compte désactivé au profit du précédent


@router.get("/fusion/apercu", summary="Aperçu d'une fusion de comptes",
            description="Décrit, sans rien modifier, les deux comptes et le volume exact "
                        "de ce que la fusion transférerait.")
def apercu_fusion(garde_id: int = Query(...), absorbe_id: int = Query(...),
                  conn=Depends(get_db), _=Depends(require_admin_general)):
    try:
        return usagers_fusion.apercu(conn, garde_id, absorbe_id)
    except usagers_fusion.FusionImpossible as e:
        raise HTTPException(400, str(e))


@router.post("/fusion", summary="Fusionner deux comptes lecteurs",
             description="Transfère vers le compte conservé les prêts en cours et l'historique, "
                         "les réservations, les amendes, les marqueurs et l'ensemble des données "
                         "rattachées, puis désactive le compte absorbé sans le supprimer. "
                         "Opération réservée à l'administration générale et tracée au journal d'audit.")
def fusionner_comptes(body: FusionIn, request: Request,
                      conn=Depends(get_db), user=Depends(require_admin_general)):
    try:
        return usagers_fusion.fusionner(
            conn, body.garde_id, body.absorbe_id,
            acteur_login=(user.get("login") or user.get("sub") or "inconnu"),
            acteur_id=user.get("id"),
            ip=_ip_appelant(request),
        )
    except usagers_fusion.FusionImpossible as e:
        raise HTTPException(400, str(e))


def _ip_appelant(request) -> str:
    """Adresse IP de l'agent, pour le journal d'audit."""
    try:
        from services import audit_service
        return audit_service.client_ip(request)
    except Exception:
        return ""


@router.get("/{usager_id}", summary="Fiche usager", description="Retourne la fiche complète d'un usager : informations personnelles, abonnement, prêts en cours, réservations, historique.")
def get_usager(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(COLS)} FROM usagers WHERE id=%s", (usager_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(404, "Usager introuvable")
    u = _row_to_dict(row, COLS)
    # Abonnement
    if u["type_abonnement_id"]:
        cur.execute("SELECT id,nom,quota_pret,quota_reservation,duree_mois,tarif FROM types_abonnement WHERE id=%s", (u["type_abonnement_id"],))
        ab = cur.fetchone()
        u["abonnement"] = _row_to_dict(ab, ["id","nom","quota_pret","quota_reservation","duree_mois","tarif"]) if ab else None
    else:
        u["abonnement"] = None
    # Compte maître
    if u["compte_maitre_id"]:
        cur.execute("SELECT id,numero,nom,prenom FROM usagers WHERE id=%s", (u["compte_maitre_id"],))
        m = cur.fetchone()
        u["maitre"] = _row_to_dict(m, ["id","numero","nom","prenom"]) if m else None
    else:
        u["maitre"] = None
    # Comptes fils
    cur.execute("SELECT id,numero,nom,prenom,type_usager FROM usagers WHERE compte_maitre_id=%s", (usager_id,))
    u["fils"] = [_row_to_dict(r, ["id","numero","nom","prenom","type_usager"]) for r in cur.fetchall()]
    # Comptes absorbés par une fusion : la fiche doit dire d'où viennent les
    # prêts et les amendes qu'elle porte.
    cur.execute("SELECT id,numero,nom,prenom FROM usagers WHERE fusionne_dans_id=%s", (usager_id,))
    u["comptes_fusionnes"] = [_row_to_dict(r, ["id","numero","nom","prenom"]) for r in cur.fetchall()]
    # Réciproque : cette fiche a-t-elle été absorbée ailleurs ?
    if u.get("fusionne_dans_id"):
        cur.execute("SELECT id,numero,nom,prenom FROM usagers WHERE id=%s", (u["fusionne_dans_id"],))
        f = cur.fetchone()
        u["fusionne_dans"] = _row_to_dict(f, ["id","numero","nom","prenom"]) if f else None
    else:
        u["fusionne_dans"] = None
    u["champs"] = fiche_lecteur.valeurs(cur, usager_id)
    cur.close()
    u["tranche_age"] = _tranche_age(conn, u.get("date_naissance"))
    return u


@router.post("", status_code=201, summary="Inscrire un usager", description="Crée un nouvel usager avec ses informations personnelles et son type d'abonnement.")
def create_usager(body: UsagerIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    body.site_id = perimetre.site_pour_creation(conn, user, body.site_id)
    cur = conn.cursor()
    fiche_lecteur.controler(cur, body.model_dump())
    numero = body.numero or _next_numero(cur)
    # Vérif unicité : le numéro d'une fiche ne doit pas reprendre celui d'une carte.
    if not cartes_lecteur.numero_libre(cur, numero):
        cur.close()
        raise HTTPException(400, f"Numéro '{numero}' déjà utilisé")
    # Date expiration auto si abonnement connu
    date_exp = body.date_expiration
    if not date_exp and body.type_abonnement_id and body.date_inscription:
        cur.execute("SELECT duree_mois FROM types_abonnement WHERE id=%s", (body.type_abonnement_id,))
        ab = cur.fetchone()
        if ab:
            from dateutil.relativedelta import relativedelta
            date_exp = body.date_inscription + relativedelta(months=ab[0])
    cur.execute(
        """INSERT INTO usagers (numero,type_usager,nom,prenom,raison_sociale,date_naissance,
           email,telephone,adresse,complement,code_postal,ville,pays,site_id,
           type_abonnement_id,date_inscription,date_expiration,
           compte_maitre_id,solde_portefeuille,actif,note,accept_mail,accept_sms,
           accept_courrier,accept_newsletter,sous_tutelle,
           sexe,csp,etablissement,classe,code_quartier)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (numero, body.type_usager, body.nom, body.prenom, body.raison_sociale,
         body.date_naissance, body.email, body.telephone,
         body.adresse, body.complement, body.code_postal, body.ville, body.pays,
         body.site_id,
         body.type_abonnement_id, body.date_inscription, date_exp,
         body.compte_maitre_id, body.solde_portefeuille, int(body.actif), body.note,
         int(body.accept_mail), int(body.accept_sms),
         int(body.accept_courrier), int(body.accept_newsletter), int(body.sous_tutelle),
         body.sexe, body.csp, body.etablissement, body.classe, body.code_quartier)
    )
    new_id = cur.lastrowid
    fiche_lecteur.enregistrer_valeurs(cur, new_id, body.champs)
    if body.sip2_pin:
        pin_hash = bcrypt.hashpw(body.sip2_pin.encode(), bcrypt.gensalt()).decode()
        cur.execute("UPDATE usagers SET sip2_pin=%s WHERE id=%s", (pin_hash, new_id))
    conn.commit()
    cur.close()
    usager_out = get_usager(new_id, conn)
    # Rappel du contrôle de rapprochement dans la réponse : l'interface le fait
    # avant d'enregistrer, mais un client qui appelle l'API directement doit lui
    # aussi être averti. On avertit sans bloquer — le compte est bien créé.
    try:
        proches = usagers_doublons.rapprocher(
            conn, body.nom, body.prenom, body.date_naissance, body.email,
            exclure_id=new_id)
        usager_out["doublons_signales"] = proches["items"]
    except Exception:
        usager_out["doublons_signales"] = []
    try:
        from services.rule_engine import emit_event_safe
        emit_event_safe(conn, "usager_inscrit",
                        {"usager": usager_out, "id": new_id},
                        entity_id=new_id)
    except Exception:
        pass
    return usager_out


@router.put("/{usager_id}", summary="Modifier un usager", description="Met à jour les informations d'un usager.")
def update_usager(usager_id: int, body: UsagerIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("SELECT id, site_id, email FROM usagers WHERE id=%s", (usager_id,))
    existant = cur.fetchone()
    if not existant:
        cur.close()
        raise HTTPException(404, "Usager introuvable")
    fiche_lecteur.controler(cur, body.model_dump())
    # Un agent limité n'a pas à effacer le rattachement d'un lecteur en laissant le champ vide.
    if body.site_id is None and perimetre.sites_du_compte(conn, user) is not None:
        body.site_id = existant[1]
    date_exp = body.date_expiration
    if not date_exp and body.type_abonnement_id and body.date_inscription:
        cur.execute("SELECT duree_mois FROM types_abonnement WHERE id=%s", (body.type_abonnement_id,))
        ab = cur.fetchone()
        if ab:
            try:
                from dateutil.relativedelta import relativedelta
                date_exp = body.date_inscription + relativedelta(months=ab[0])
            except Exception:
                pass
    cur.execute(
        """UPDATE usagers SET type_usager=%s,nom=%s,prenom=%s,raison_sociale=%s,date_naissance=%s,
           email=%s,telephone=%s,adresse=%s,complement=%s,code_postal=%s,ville=%s,pays=%s,
           site_id=%s,type_abonnement_id=%s,date_inscription=%s,date_expiration=%s,
           compte_maitre_id=%s,solde_portefeuille=%s,actif=%s,note=%s,
           accept_mail=%s,accept_sms=%s,accept_courrier=%s,accept_newsletter=%s,sous_tutelle=%s,
           sexe=%s,csp=%s,etablissement=%s,classe=%s,code_quartier=%s
           WHERE id=%s""",
        (body.type_usager, body.nom, body.prenom, body.raison_sociale, body.date_naissance,
         body.email, body.telephone, body.adresse, body.complement,
         body.code_postal, body.ville, body.pays,
         body.site_id,
         body.type_abonnement_id, body.date_inscription, date_exp,
         body.compte_maitre_id, body.solde_portefeuille, int(body.actif), body.note,
         int(body.accept_mail), int(body.accept_sms),
         int(body.accept_courrier), int(body.accept_newsletter), int(body.sous_tutelle),
         body.sexe, body.csp, body.etablissement, body.classe, body.code_quartier, usager_id)
    )
    fiche_lecteur.enregistrer_valeurs(cur, usager_id, body.champs)
    # Une adresse corrigée redevient joignable : le signalement de non-distribution tombe.
    if (body.email or "") != (existant[2] or ""):
        cur.execute("UPDATE usagers SET courriel_invalide_le=NULL WHERE id=%s", (usager_id,))
    if body.sip2_pin:
        pin_hash = bcrypt.hashpw(body.sip2_pin.encode(), bcrypt.gensalt()).decode()
        cur.execute("UPDATE usagers SET sip2_pin=%s WHERE id=%s", (pin_hash, usager_id))
    conn.commit()
    cur.close()
    return get_usager(usager_id, conn)


@router.post("/{usager_id}/portefeuille")
def update_portefeuille(usager_id: int, body: CreditPortefeuille, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    if body.sens not in ("credit", "debit"):
        raise HTTPException(400, "sens doit être 'credit' ou 'debit'")
    cur = conn.cursor()
    op = "+" if body.sens == "credit" else "-"
    cur.execute(f"UPDATE usagers SET solde_portefeuille = solde_portefeuille {op} %s WHERE id=%s",
                (abs(body.montant), usager_id))
    conn.commit()
    cur.execute("SELECT solde_portefeuille FROM usagers WHERE id=%s", (usager_id,))
    solde = cur.fetchone()[0]
    cur.close()
    return {"solde_portefeuille": float(solde)}


@router.post("/{usager_id}/renouveler")
def renouveler_abonnement(usager_id: int, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    """Renouvelle l'abonnement depuis la date du jour (ou depuis l'expiration si future)."""
    cur = conn.cursor()
    cur.execute("SELECT type_abonnement_id, date_expiration FROM usagers WHERE id=%s", (usager_id,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Usager introuvable")
    abo_id, date_exp_actuelle = row
    if not abo_id:
        cur.close(); raise HTTPException(400, "Pas d'abonnement configuré — impossible de renouveler")
    cur.execute("SELECT duree_mois FROM types_abonnement WHERE id=%s", (abo_id,))
    ab = cur.fetchone()
    if not ab:
        cur.close(); raise HTTPException(400, "Type d'abonnement introuvable")
    from dateutil.relativedelta import relativedelta
    # Partir de la plus récente entre aujourd'hui et l'expiration actuelle
    base = date.today()
    if date_exp_actuelle and date_exp_actuelle > base:
        base = date_exp_actuelle
    new_exp = base + relativedelta(months=ab[0])
    cur.execute("UPDATE usagers SET date_expiration=%s, updated_at=NOW() WHERE id=%s", (new_exp, usager_id))
    conn.commit()
    cur.close()
    return {"ok": True, "date_expiration": new_exp.isoformat()}


@router.get("/{usager_id}/inscriptions")
def inscriptions_par_site(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Inscriptions du lecteur site par site : chacune garde sa propre échéance."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS n FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='usager_inscriptions'")
    if not cur.fetchone()["n"]:
        cur.close()
        return []
    cur.execute("SELECT i.id, i.site_id, s.nom AS site_nom, i.date_inscription, i.date_expiration, t.nom AS abonnement "
                "FROM usager_inscriptions i LEFT JOIN sites s ON s.id=i.site_id "
                "LEFT JOIN types_abonnement t ON t.id=i.type_abonnement_id WHERE i.usager_id=%s ORDER BY s.nom", (usager_id,))
    lignes = [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in cur.fetchall()]
    cur.close()
    return lignes


@router.get("/{usager_id}/historique-prets")
def historique_prets(
    usager_id: int,
    limit: int = Query(50),
    offset: int = Query(0),
    conn=Depends(get_db), _=Depends(get_current_user),
):
    """Historique complet des prêts (tous statuts) pour un usager."""
    cur = conn.cursor()
    cur.execute("""
        SELECT p.id, p.exemplaire_id, e.code_barres, e.cote, p.date_pret,
               p.date_retour_prevue, p.date_retour_effective, p.statut, p.nb_prolongations,
               (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
        FROM prets p
        JOIN exemplaires e ON e.id = p.exemplaire_id
        WHERE p.usager_id = %s
        ORDER BY p.date_pret DESC
        LIMIT %s OFFSET %s
    """, (usager_id, limit, offset))
    cols = ["id","exemplaire_id","code_barres","cote","date_pret","date_retour_prevue",
            "date_retour_effective","statut","nb_prolongations","titre"]
    rows = [_row_to_dict(r, cols) for r in cur.fetchall()]
    cur.execute("SELECT COUNT(*) FROM prets WHERE usager_id=%s", (usager_id,))
    total = cur.fetchone()[0]
    cur.close()
    return {"total": total, "items": rows}


@router.get("/{usager_id}/historique-reservations")
def historique_reservations(
    usager_id: int,
    limit: int = Query(50),
    offset: int = Query(0),
    conn=Depends(get_db), _=Depends(get_current_user),
):
    """Historique complet des réservations pour un usager."""
    cur = conn.cursor()
    cur.execute("""
        SELECT r.id, r.exemplaire_id, r.notice_id, r.statut, r.date_reservation,
               r.date_disponible, r.date_expiration, r.date_annulation,
               e.code_barres, e.cote,
               (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                WHERE z.notice_id=COALESCE(r.notice_id, e.notice_id) AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
        FROM reservations r
        LEFT JOIN exemplaires e ON e.id = r.exemplaire_id
        WHERE r.usager_id = %s
        ORDER BY r.date_reservation DESC
        LIMIT %s OFFSET %s
    """, (usager_id, limit, offset))
    cols = ["id","exemplaire_id","notice_id","statut","date_reservation",
            "date_disponible","date_expiration","date_annulation","code_barres","cote","titre"]
    rows = [_row_to_dict(r, cols) for r in cur.fetchall()]
    cur.execute("SELECT COUNT(*) FROM reservations WHERE usager_id=%s", (usager_id,))
    total = cur.fetchone()[0]
    cur.close()
    return {"total": total, "items": rows}


# ── Marqueurs usager ─────────────────────────────────────────────────────────

class MarqueurIn(BaseModel):
    type_marqueur: str  # carte_perdue, adresse_douteuse, dette_impayee, custom
    message: str = ""
    bloquant: bool = False

@router.get("/{usager_id}/marqueurs")
def get_marqueurs(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id, type_marqueur, message, bloquant, created_at FROM usager_marqueurs WHERE usager_id=%s ORDER BY created_at DESC", (usager_id,))
    rows = [_row_to_dict(r, ["id","type_marqueur","message","bloquant","created_at"]) for r in cur.fetchall()]
    cur.close()
    return rows

@router.post("/{usager_id}/marqueurs", status_code=201)
def add_marqueur(usager_id: int, body: MarqueurIn, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("INSERT INTO usager_marqueurs (usager_id, type_marqueur, message, bloquant) VALUES (%s,%s,%s,%s)",
                (usager_id, body.type_marqueur, body.message, int(body.bloquant)))
    mid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": mid}

@router.delete("/{usager_id}/marqueurs/{marqueur_id}")
def remove_marqueur(usager_id: int, marqueur_id: int, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM usager_marqueurs WHERE id=%s AND usager_id=%s", (marqueur_id, usager_id))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Messages de circulation ──────────────────────────────────────────────────

class MessageCircIn(BaseModel):
    message: str

@router.get("/{usager_id}/messages-circulation")
def get_messages_circ(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id, message, created_at, created_by FROM usager_messages_circulation WHERE usager_id=%s ORDER BY created_at DESC", (usager_id,))
    rows = [_row_to_dict(r, ["id","message","created_at","created_by"]) for r in cur.fetchall()]
    cur.close()
    return rows

@router.post("/{usager_id}/messages-circulation", status_code=201)
def add_message_circ(usager_id: int, body: MessageCircIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("INSERT INTO usager_messages_circulation (usager_id, message, created_by) VALUES (%s,%s,%s)",
                (usager_id, body.message, user.get("login", "")))
    mid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": mid}

@router.delete("/{usager_id}/messages-circulation/{msg_id}")
def remove_message_circ(usager_id: int, msg_id: int, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM usager_messages_circulation WHERE id=%s AND usager_id=%s", (msg_id, usager_id))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Carte de lecteur (PDF) ───────────────────────────────────────────────────

@router.get("/{usager_id}/carte-pdf")
def carte_lecteur_pdf(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Génère une carte de lecteur PDF avec code-barres."""
    from fpdf import FPDF
    from fastapi.responses import Response
    import io

    cur = conn.cursor()
    cur.execute("SELECT numero, nom, prenom, raison_sociale, type_usager, date_expiration FROM usagers WHERE id=%s", (usager_id,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Usager introuvable")
    numero, nom, prenom, raison_sociale, type_usager, date_exp = row

    # Récupérer le nom de l'abonnement
    cur.execute("SELECT ta.nom FROM types_abonnement ta JOIN usagers u ON u.type_abonnement_id=ta.id WHERE u.id=%s", (usager_id,))
    abo_row = cur.fetchone()
    abo_nom = abo_row[0] if abo_row else ""
    cur.close()

    nom_complet = raison_sociale if type_usager == "collectivite" else f"{prenom or ''} {nom}".strip()

    pdf = FPDF(orientation="L", unit="mm", format=(54, 86))  # Format carte de crédit
    pdf.set_auto_page_break(False)
    pdf.add_page()

    # Fond blanc avec bordure
    pdf.set_draw_color(180, 180, 180)
    pdf.rect(1, 1, 84, 52, "D")

    # En-tête bibliothèque
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_text_color(0, 0, 0)
    pdf.set_xy(4, 4)
    pdf.cell(78, 5, "CARTE DE LECTEUR", align="C")

    # Nom
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_xy(4, 12)
    pdf.cell(78, 6, nom_complet[:30], align="C")

    # Abonnement
    if abo_nom:
        pdf.set_font("Helvetica", "", 7)
        pdf.set_text_color(100, 100, 100)
        pdf.set_xy(4, 19)
        pdf.cell(78, 4, abo_nom, align="C")

    # Code-barres
    pdf.set_text_color(0, 0, 0)
    try:
        pdf.code128(numero, 12, 26, w=62, h=12)
    except Exception:
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_xy(4, 28)
        pdf.cell(78, 10, numero, align="C")

    # Numéro sous le code-barres
    pdf.set_font("Helvetica", "", 7)
    pdf.set_xy(4, 39)
    pdf.cell(78, 4, numero, align="C")

    # Date d'expiration
    if date_exp:
        pdf.set_font("Helvetica", "", 6)
        pdf.set_text_color(120, 120, 120)
        pdf.set_xy(4, 46)
        pdf.cell(78, 4, f"Valable jusqu'au {date_exp.strftime('%d/%m/%Y')}", align="C")

    buf = io.BytesIO()
    pdf.output(buf)
    buf.seek(0)
    return Response(content=buf.read(), media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename=carte_{numero}.pdf"})


@router.delete("/{usager_id}", status_code=204)
def delete_usager(usager_id: int, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("UPDATE usagers SET actif=0 WHERE id=%s", (usager_id,))
    conn.commit()
    cur.close()
