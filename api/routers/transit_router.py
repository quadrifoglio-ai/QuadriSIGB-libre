"""
Module Transits — transferts intersite d'exemplaires.

Un transit naît au retour d'un document hors de son lieu de destination, ou à la mise à la navette
d'un document sans réservation, à l'unité ou depuis un panier. Il se clôt quand le site destinataire
le réceptionne, ou de lui-même si le réglage d'arrivée automatique le demande.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from datetime import datetime
from typing import Optional
from db import get_db
from auth import get_current_user, require_module_admin
from services import navette, perimetre

router = APIRouter(prefix="/api/transits", tags=["transits"])
navette_router = APIRouter(prefix="/api/navette", tags=["transits"])

TRANSIT_SELECT = """
    SELECT t.id, t.exemplaire_id, t.notice_id, t.code_barres, t.titre,
           t.site_origine_id, t.site_destination_id,
           t.statut, t.created_at, t.received_at,
           so.nom AS site_origine_nom,
           sd.nom AS site_destination_nom
    FROM transits t
    LEFT JOIN sites so ON so.id = t.site_origine_id
    LEFT JOIN sites sd ON sd.id = t.site_destination_id
"""

def _fmt(row) -> dict:
    (id_, ex_id, notice_id, cb, titre,
     orig_id, dest_id, statut, created_at, received_at,
     orig_nom, dest_nom) = row
    return {
        "id": id_,
        "exemplaire_id": ex_id,
        "notice_id": notice_id,
        "code_barres": cb,
        "titre": titre,
        "site_origine_id": orig_id,
        "site_destination_id": dest_id,
        "statut": statut,
        "created_at": str(created_at) if created_at else None,
        "received_at": str(received_at) if received_at else None,
        "site_origine_nom": orig_nom,
        "site_destination_nom": dest_nom,
    }


# ── GET /api/transits — tous les transits en cours (filtrables par site) ──────

@router.get("")
def liste_transits(
    site_destination_id: int = None,
    site_origine_id: int = None,
    statut: str = "en_cours",
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    conditions = []
    params = []
    if statut:
        conditions.append("t.statut = %s")
        params.append(statut)
    if site_destination_id:
        conditions.append("t.site_destination_id = %s")
        params.append(site_destination_id)
    if site_origine_id:
        conditions.append("t.site_origine_id = %s")
        params.append(site_origine_id)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    cur = conn.cursor()
    cur.execute(TRANSIT_SELECT + " " + where + " ORDER BY t.created_at DESC LIMIT 200", params)
    rows = cur.fetchall()
    cur.close()
    return [_fmt(r) for r in rows]


# ── POST /api/transits/{id}/recevoir — réceptionner un transit ────────────────

@router.post("/{transit_id}/recevoir")
def recevoir_transit(transit_id: int, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    return _recevoir_transit(transit_id, None, conn)


def _recevoir_transit(transit_id: int, site_retour_id, conn) -> dict:
    """
    Réceptionne un transit.
    Marque l'exemplaire disponible et déclenche une éventuelle réservation.
    Retourne un dict compatible avec la réponse du retour circulation.
    """
    from routers.reservations_router import notifier_premiere_resa

    cur = conn.cursor()
    cur.execute(
        "SELECT id, exemplaire_id, notice_id, code_barres, titre, site_destination_id, statut"
        " FROM transits WHERE id=%s", (transit_id,)
    )
    transit = cur.fetchone()
    if not transit:
        cur.close(); raise HTTPException(404, "Transit introuvable")
    tid, ex_id, notice_id, cb, titre, dest_id, statut = transit
    if statut != 'en_cours':
        cur.close(); raise HTTPException(400, "Ce transit est déjà clôturé")

    now = datetime.now()
    cur.execute(
        "UPDATE transits SET statut='recu', received_at=%s WHERE id=%s", (now, tid)
    )
    # Arrivé à son lieu de dépôt, le document garde le statut qui le dit.
    cur.execute("UPDATE exemplaires SET statut=IF(depot_site_id=%s,'en_depot','disponible'), site_present_id=NULLIF(%s, site_id) WHERE id=%s",
                (dest_id, dest_id, ex_id))
    conn.commit()

    # ── Log circulation (transit_reception) ──
    site_nom_log = None
    cur2 = conn.cursor()
    cur2.execute("SELECT nom FROM sites WHERE id=%s", (dest_id,))
    sn = cur2.fetchone()
    cur2.close()
    if sn:
        site_nom_log = sn[0]
    from routers.circulation import _log_event
    _log_event(conn, ex_id, notice_id, cb, 'transit_reception',
               site_id=dest_id, site_nom=site_nom_log,
               details={"transit_id": tid})

    cur.close()

    # Déclencher réservation si en attente sur cette notice
    resa_activee = None
    if notice_id:
        resa_activee = notifier_premiere_resa(conn, notice_id, ex_id)

    return {
        "transit_recu": True,
        "transit_id": tid,
        "exemplaire_id": ex_id,
        "code_barres": cb,
        "titre": titre,
        "resa_activee": resa_activee,
    }


# ── POST /api/transits/{id}/annuler ──────────────────────────────────────────

@router.post("/{transit_id}/annuler")
def annuler_transit(transit_id: int, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    cur = conn.cursor()
    cur.execute("SELECT id, exemplaire_id, statut, site_origine_id FROM transits WHERE id=%s", (transit_id,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404)
    if row[2] != 'en_cours':
        cur.close(); raise HTTPException(400, "Transit non annulable")
    cur.execute("UPDATE transits SET statut='annule' WHERE id=%s", (transit_id,))
    # Le document reste à son point de départ ; une réservation qui l'attendait reprend sa place.
    cur.execute("UPDATE exemplaires SET statut='disponible', site_present_id=NULLIF(%s, site_id) WHERE id=%s", (row[3], row[1]))
    cur.execute("UPDATE reservations SET statut='en_attente', exemplaire_id=NULL WHERE exemplaire_id=%s AND statut='en_transit'", (row[1],))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Mise à la navette d'un document sans réservation ─────────────────────────

class MiseEnNavetteIn(BaseModel):
    code_barres: str
    site_destination_id: int


class NavettePanierIn(BaseModel):
    panier_id: int
    site_destination_id: int


def _site_existe(conn, site_id: int) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM sites WHERE id=%s", (site_id,))
    ligne = cur.fetchone()
    cur.close()
    return bool(ligne)


def _mettre_a_la_navette(conn, user, code_barres: str, destination: int) -> dict:
    """Refuse par HTTPException ce qui ne peut pas partir ; rend le transit sinon."""
    from routers.circulation import _apres_depart, _creer_transit, _log_event
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT e.id, e.notice_id, e.statut, e.type_doc, e.code_barres,
                          COALESCE(e.site_present_id, e.site_id) AS site_courant
                   FROM exemplaires e WHERE e.code_barres=%s""", (code_barres,))
    exemplaire = cur.fetchone()
    cur.close()
    if not exemplaire:
        raise HTTPException(404, "Code-barres inconnu")
    origine = exemplaire["site_courant"]
    perimetre.exiger_site(conn, user, origine)
    if exemplaire["statut"] != "disponible":
        raise HTTPException(409, "Seul un document disponible part à la navette : celui-ci porte un autre statut.")
    regle = navette.retour_impose(conn, exemplaire["type_doc"])
    if regle and regle["hors_navette"]:
        raise HTTPException(409, f"Ce type de document ne circule pas par la navette : il reste à {regle['site_nom']}.")
    if origine == destination:
        raise HTTPException(409, "Le document se trouve déjà à cette bibliothèque.")
    curseur = conn.cursor()
    transit = _creer_transit(curseur, exemplaire["id"], exemplaire["notice_id"], exemplaire["code_barres"], origine, destination)
    conn.commit()
    curseur.close()
    _log_event(conn, exemplaire["id"], exemplaire["notice_id"], exemplaire["code_barres"], "transit_depart",
               site_id=origine, site_nom=transit["site_origine"],
               details={"site_destination": transit["site_destination"], "site_destination_id": destination, "sans_reservation": True})
    _apres_depart(conn, transit)
    return transit


@router.post("", status_code=201, summary="Mettre à la navette un document sans réservation",
             description="Le document disponible part de la bibliothèque où il se trouve vers celle que l'agent désigne.")
def mettre_a_la_navette(body: MiseEnNavetteIn, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    if not _site_existe(conn, body.site_destination_id):
        raise HTTPException(404, "Bibliothèque de destination introuvable")
    return _mettre_a_la_navette(conn, user, body.code_barres.strip(), body.site_destination_id)


@router.post("/panier", summary="Mettre à la navette les documents d'un panier",
             description="Chaque document suit les mêmes règles qu'à l'unité ; la réponse dit, ligne par ligne, ce qui est parti et pourquoi le reste ne part pas.")
def mettre_panier_a_la_navette(body: NavettePanierIn, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    if not _site_existe(conn, body.site_destination_id):
        raise HTTPException(404, "Bibliothèque de destination introuvable")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s", (body.panier_id,))
    panier = cur.fetchone()
    if not panier:
        cur.close(); raise HTTPException(404, "Panier introuvable")
    if panier["type_entite"] != "exemplaire":
        cur.close(); raise HTTPException(400, "Ce panier ne contient pas d'exemplaires")
    cur.execute("""SELECT e.code_barres FROM panier_items pi JOIN exemplaires e ON e.id=pi.item_id
                   WHERE pi.panier_id=%s AND e.code_barres IS NOT NULL""", (body.panier_id,))
    codes = [ligne["code_barres"] for ligne in cur.fetchall()]
    cur.close()
    if not codes:
        raise HTTPException(400, "Panier vide")
    lignes = []
    for code in codes:
        try:
            transit = _mettre_a_la_navette(conn, user, code, body.site_destination_id)
            lignes.append({"code_barres": code, "ok": True, "site_destination": transit["site_destination"]})
        except HTTPException as refus:
            conn.rollback()
            lignes.append({"code_barres": code, "ok": False, "motif": str(refus.detail)})
    return {"partis": sum(1 for l in lignes if l["ok"]), "refuses": sum(1 for l in lignes if not l["ok"]), "lignes": lignes}


# ── GET /api/transits/stats ───────────────────────────────────────────────────

@router.get("/stats")
def stats_transits(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM transits WHERE statut='en_cours'")
    en_cours = cur.fetchone()[0]
    cur.close()
    return {"en_cours": en_cours}


# ── Réglages de la navette ───────────────────────────────────────────────────

class ReglagesNavetteIn(BaseModel):
    automatique: bool = False
    delai_heures: int = 24


class RetourImposeIn(BaseModel):
    type_doc: str
    site_id: int
    hors_navette: bool = False
    actif: bool = True


def _reserve_au_reseau(conn, user) -> None:
    if perimetre.sites_du_compte(conn, user) is not None:
        raise HTTPException(403, "Cette opération s'effectue à l'échelle du réseau")


@navette_router.get("/reglages", summary="Arrivée des transits")
def lire_reglages_navette(conn=Depends(get_db), _=Depends(get_current_user)):
    return navette.reglages_arrivee(conn)


@navette_router.put("/reglages", summary="Régler l'arrivée des transits")
def ecrire_reglages_navette(body: ReglagesNavetteIn, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    _reserve_au_reseau(conn, user)
    if body.delai_heures < 0 or body.delai_heures > 720:
        raise HTTPException(422, "Le délai se compte de 0 à 720 heures.")
    cur = conn.cursor()
    for cle, valeur in (("transit_arrivee_automatique", "1" if body.automatique else "0"),
                        ("transit_arrivee_delai_heures", str(body.delai_heures))):
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, valeur))
    conn.commit()
    cur.close()
    return navette.reglages_arrivee(conn)


@navette_router.post("/arrivees", summary="Clore maintenant les arrivées échues",
                     description="Le planificateur joue ce geste tous les quarts d'heure ; il ne fait rien si le réglage est coupé.")
def jouer_arrivees(conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    _reserve_au_reseau(conn, user)
    return {"recus": len(navette.arrivees_echues(conn))}


@navette_router.get("/retours-imposes", summary="Lieux de retour imposés")
def lister_retours_imposes(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT r.id, r.type_doc, r.site_id, r.hors_navette, r.actif, s.nom AS site_nom,
                          COALESCE(t.label, r.type_doc) AS type_libelle
                   FROM retours_imposes r LEFT JOIN sites s ON s.id=r.site_id
                   LEFT JOIN types_doc_exemplaire t ON t.code=r.type_doc ORDER BY type_libelle""")
    lignes = cur.fetchall()
    cur.close()
    for ligne in lignes:
        ligne["hors_navette"], ligne["actif"] = bool(ligne["hors_navette"]), bool(ligne["actif"])
    return lignes


def _ecrire_retour_impose(conn, body: RetourImposeIn, identifiant: Optional[int] = None) -> dict:
    if not body.type_doc.strip():
        raise HTTPException(422, "Choisissez un type de document.")
    if not _site_existe(conn, body.site_id):
        raise HTTPException(422, "Bibliothèque introuvable")
    cur = conn.cursor()
    cur.execute("SELECT id FROM retours_imposes WHERE type_doc=%s AND id<>%s", (body.type_doc, identifiant or 0))
    if cur.fetchone():
        cur.close()
        raise HTTPException(409, "Ce type de document porte déjà un lieu de retour.")
    valeurs = (body.type_doc, body.site_id, int(body.hors_navette), int(body.actif))
    if identifiant:
        cur.execute("UPDATE retours_imposes SET type_doc=%s, site_id=%s, hors_navette=%s, actif=%s WHERE id=%s", valeurs + (identifiant,))
    else:
        cur.execute("INSERT INTO retours_imposes (type_doc, site_id, hors_navette, actif) VALUES (%s,%s,%s,%s)", valeurs)
        identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@navette_router.post("/retours-imposes", status_code=201, summary="Imposer un lieu de retour à un type de document")
def creer_retour_impose(body: RetourImposeIn, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    _reserve_au_reseau(conn, user)
    return _ecrire_retour_impose(conn, body)


@navette_router.put("/retours-imposes/{identifiant}", summary="Modifier un lieu de retour imposé")
def modifier_retour_impose(identifiant: int, body: RetourImposeIn, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM retours_imposes WHERE id=%s", (identifiant,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Règle introuvable")
    cur.close()
    return _ecrire_retour_impose(conn, body, identifiant)


@navette_router.delete("/retours-imposes/{identifiant}", summary="Retirer un lieu de retour imposé")
def retirer_retour_impose(identifiant: int, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM retours_imposes WHERE id=%s", (identifiant,))
    conn.commit()
    cur.close()
    return {"ok": True}
