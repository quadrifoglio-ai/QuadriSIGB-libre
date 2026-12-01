"""
Module Gestion du matériel — inventaire, réservation calendaire, prêt/retour matériel.
Séparé de la circulation documents.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional, List
from datetime import date, datetime
from db import get_db
from auth import get_current_user, require_module_admin
import io, csv

router = APIRouter(prefix="/api/materiel", tags=["materiel"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class CategorieIn(BaseModel):
    nom: str
    description: Optional[str] = None
    duree_pret_defaut: int = 7
    icone: str = "package"

class ItemIn(BaseModel):
    categorie_id: int
    nom: str
    numero_serie: Optional[str] = None
    code_barres: Optional[str] = None
    etat: str = "fonctionnel"
    date_achat: Optional[date] = None
    date_fin_garantie: Optional[date] = None
    prix: Optional[float] = None
    marque: Optional[str] = None
    modele: Optional[str] = None
    note: Optional[str] = None
    site_id: Optional[int] = None
    notice_id: Optional[int] = None  # notice chapeau de la malle

class ReservationIn(BaseModel):
    item_id: int
    usager_id: Optional[int] = None
    reserveur_login: Optional[str] = None  # Si fourni, remplace le login de l'utilisateur connecté
    date_debut: date
    date_fin: date
    motif: str = ""
    site_destinataire_id: Optional[int] = None  # bibliothèque qui recevra la malle


# ── Helpers ──────────────────────────────────────────────────────────────────

def _dict(row, cols):
    d = dict(zip(cols, row))
    for k, v in d.items():
        if isinstance(v, (date, datetime)):
            d[k] = v.isoformat()
    return d


# ── Catégories ───────────────────────────────────────────────────────────────

@router.get("/categories")
def list_categories(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("""
        SELECT c.id, c.nom, c.description, c.duree_pret_defaut, c.icone,
               (SELECT COUNT(*) FROM materiel_items WHERE categorie_id=c.id) AS nb_items
        FROM materiel_categories c ORDER BY c.nom
    """)
    cols = ["id","nom","description","duree_pret_defaut","icone","nb_items"]
    rows = [_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows

@router.post("/categories", status_code=201)
def create_categorie(body: CategorieIn, conn=Depends(get_db), _=Depends(require_module_admin("materiel"))):
    cur = conn.cursor()
    cur.execute("INSERT INTO materiel_categories (nom, description, duree_pret_defaut, icone) VALUES (%s,%s,%s,%s)",
                (body.nom, body.description, body.duree_pret_defaut, body.icone))
    cid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": cid, "nom": body.nom}

@router.put("/categories/{cid}")
def update_categorie(cid: int, body: CategorieIn, conn=Depends(get_db), _=Depends(require_module_admin("materiel"))):
    cur = conn.cursor()
    cur.execute("UPDATE materiel_categories SET nom=%s, description=%s, duree_pret_defaut=%s, icone=%s WHERE id=%s",
                (body.nom, body.description, body.duree_pret_defaut, body.icone, cid))
    conn.commit(); cur.close()
    return {"ok": True}

@router.delete("/categories/{cid}")
def delete_categorie(cid: int, conn=Depends(get_db), _=Depends(require_module_admin("materiel"))):
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM materiel_items WHERE categorie_id=%s", (cid,))
    if cur.fetchone()[0] > 0:
        cur.close(); raise HTTPException(400, "Impossible de supprimer une catégorie qui contient des items")
    cur.execute("DELETE FROM materiel_categories WHERE id=%s", (cid,))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Items ────────────────────────────────────────────────────────────────────

ITEM_COLS = ["id","categorie_id","nom","numero_serie","code_barres","etat",
             "date_achat","date_fin_garantie","prix","marque","modele","note","site_id","created_at","notice_id"]

@router.get("/items")
def list_items(
    q: str = Query(""),
    categorie_id: Optional[int] = Query(None),
    etat: Optional[str] = Query(None),
    site_id: Optional[int] = Query(None),
    limit: int = Query(100),
    offset: int = Query(0),
    conn=Depends(get_db), _=Depends(get_current_user),
):
    cur = conn.cursor()
    where, vals = ["1=1"], []
    if q:
        where.append("(i.nom LIKE %s OR i.numero_serie LIKE %s OR i.code_barres LIKE %s OR i.marque LIKE %s)")
        like = f"%{q}%"
        vals += [like, like, like, like]
    if categorie_id:
        where.append("i.categorie_id=%s"); vals.append(categorie_id)
    if etat:
        where.append("i.etat=%s"); vals.append(etat)
    if site_id:
        where.append("i.site_id=%s"); vals.append(site_id)

    sql = f"""SELECT i.id, i.categorie_id, i.nom, i.numero_serie, i.code_barres, i.etat,
                     i.date_achat, i.date_fin_garantie, i.prix, i.marque, i.modele, i.note, i.site_id, i.created_at, i.notice_id,
                     c.nom AS categorie_nom
              FROM materiel_items i
              JOIN materiel_categories c ON c.id = i.categorie_id
              WHERE {' AND '.join(where)}
              ORDER BY c.nom, i.nom
              LIMIT %s OFFSET %s"""
    cur.execute(sql, vals + [limit, offset])
    cols = ITEM_COLS + ["categorie_nom"]
    rows = [_dict(r, cols) for r in cur.fetchall()]

    cur.execute(f"SELECT COUNT(*) FROM materiel_items i WHERE {' AND '.join(where)}", vals)
    total = cur.fetchone()[0]
    cur.close()
    return {"total": total, "items": rows}

@router.get("/items/{item_id}")
def get_item(item_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(f"""SELECT i.id, i.categorie_id, i.nom, i.numero_serie, i.code_barres, i.etat,
                           i.date_achat, i.date_fin_garantie, i.prix, i.marque, i.modele, i.note, i.site_id, i.created_at,
                           c.nom AS categorie_nom
                    FROM materiel_items i JOIN materiel_categories c ON c.id=i.categorie_id
                    WHERE i.id=%s""", (item_id,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Item introuvable")
    item = _dict(row, ITEM_COLS + ["categorie_nom"])

    # Réservations à venir ou en cours
    cur.execute("""SELECT id, usager_id, reserveur_login, date_debut, date_fin, motif, statut, created_at
                   FROM materiel_reservations
                   WHERE item_id=%s AND statut IN ('reservee','en_cours') AND date_fin >= CURDATE()
                   ORDER BY date_debut""", (item_id,))
    resa_cols = ["id","usager_id","reserveur_login","date_debut","date_fin","motif","statut","created_at"]
    item["reservations"] = [_dict(r, resa_cols) for r in cur.fetchall()]
    cur.close()
    return item

@router.post("/items", status_code=201)
def create_item(body: ItemIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    if body.code_barres:
        cur.execute("SELECT id FROM materiel_items WHERE code_barres=%s", (body.code_barres,))
        if cur.fetchone():
            cur.close(); raise HTTPException(400, f"Code-barres '{body.code_barres}' déjà utilisé")
    cur.execute(
        """INSERT INTO materiel_items (categorie_id, nom, numero_serie, code_barres, etat,
           date_achat, date_fin_garantie, prix, marque, modele, note, site_id, notice_id)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (body.categorie_id, body.nom, body.numero_serie, body.code_barres, body.etat,
         body.date_achat, body.date_fin_garantie, body.prix, body.marque, body.modele, body.note, body.site_id, body.notice_id)
    )
    iid = cur.lastrowid
    conn.commit(); cur.close()
    return get_item(iid, conn)

@router.put("/items/{item_id}")
def update_item(item_id: int, body: ItemIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM materiel_items WHERE id=%s", (item_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Item introuvable")
    cur.execute(
        """UPDATE materiel_items SET categorie_id=%s, nom=%s, numero_serie=%s, code_barres=%s, etat=%s,
           date_achat=%s, date_fin_garantie=%s, prix=%s, marque=%s, modele=%s, note=%s, site_id=%s, notice_id=%s
           WHERE id=%s""",
        (body.categorie_id, body.nom, body.numero_serie, body.code_barres, body.etat,
         body.date_achat, body.date_fin_garantie, body.prix, body.marque, body.modele, body.note, body.site_id, body.notice_id, item_id)
    )
    conn.commit(); cur.close()
    return get_item(item_id, conn)

@router.delete("/items/{item_id}")
def delete_item(item_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM materiel_reservations WHERE item_id=%s AND statut IN ('reservee','en_cours')", (item_id,))
    if cur.fetchone()[0] > 0:
        cur.close(); raise HTTPException(400, "Impossible de supprimer un item avec des réservations actives")
    cur.execute("DELETE FROM materiel_items WHERE id=%s", (item_id,))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Réservations ─────────────────────────────────────────────────────────────

RESA_COLS = ["id","item_id","usager_id","reserveur_login","date_debut","date_fin","motif","statut","created_at"]

@router.get("/reservations")
def list_reservations(
    item_id: Optional[int] = Query(None),
    statut: Optional[str] = Query(None),
    date_debut: Optional[str] = Query(None),
    date_fin: Optional[str] = Query(None),
    limit: int = Query(200),
    conn=Depends(get_db), _=Depends(get_current_user),
):
    cur = conn.cursor()
    where, vals = ["1=1"], []
    if item_id:
        where.append("r.item_id=%s"); vals.append(item_id)
    if statut:
        where.append("r.statut=%s"); vals.append(statut)
    if date_debut:
        where.append("r.date_fin >= %s"); vals.append(date_debut)
    if date_fin:
        where.append("r.date_debut <= %s"); vals.append(date_fin)

    cur.execute(f"""
        SELECT r.id, r.item_id, r.usager_id, r.reserveur_login, r.date_debut, r.date_fin,
               r.motif, r.statut, r.created_at,
               i.nom AS item_nom, c.nom AS categorie_nom
        FROM materiel_reservations r
        JOIN materiel_items i ON i.id = r.item_id
        JOIN materiel_categories c ON c.id = i.categorie_id
        WHERE {' AND '.join(where)}
        ORDER BY r.date_debut
        LIMIT %s
    """, vals + [limit])
    cols = RESA_COLS + ["item_nom", "categorie_nom"]
    rows = [_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows

@router.get("/items/{item_id}/disponibilite")
def check_disponibilite(item_id: int, date_debut: str, date_fin: str,
                        conn=Depends(get_db), _=Depends(get_current_user)):
    """Vérifie si un item est disponible sur un créneau donné."""
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*) FROM materiel_reservations
        WHERE item_id=%s AND statut IN ('reservee','en_cours')
          AND date_debut <= %s AND date_fin >= %s
    """, (item_id, date_fin, date_debut))
    conflits = cur.fetchone()[0]
    cur.close()
    return {"disponible": conflits == 0, "conflits": conflits}

@router.post("/reservations", status_code=201)
def create_reservation(body: ReservationIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if body.date_fin < body.date_debut:
        raise HTTPException(400, "La date de fin doit être après la date de début")

    cur = conn.cursor()
    # Vérifier que l'item existe et est fonctionnel
    cur.execute("SELECT etat FROM materiel_items WHERE id=%s", (body.item_id,))
    item = cur.fetchone()
    if not item:
        cur.close(); raise HTTPException(404, "Item introuvable")
    if item[0] != "fonctionnel":
        cur.close(); raise HTTPException(400, f"Item non disponible (état : {item[0]})")

    # Vérifier les conflits de dates
    cur.execute("""
        SELECT id, date_debut, date_fin FROM materiel_reservations
        WHERE item_id=%s AND statut IN ('reservee','en_cours')
          AND date_debut <= %s AND date_fin >= %s
    """, (body.item_id, body.date_fin.isoformat(), body.date_debut.isoformat()))
    conflit = cur.fetchone()
    if conflit:
        cur.close()
        raise HTTPException(409, f"Conflit avec la réservation #{conflit[0]} ({conflit[1]} → {conflit[2]})")

    login = body.reserveur_login or user.get("login", "")
    cur.execute(
        """INSERT INTO materiel_reservations (item_id, usager_id, reserveur_login, date_debut, date_fin, motif, site_destinataire_id)
           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (body.item_id, body.usager_id, login, body.date_debut, body.date_fin, body.motif, body.site_destinataire_id)
    )
    rid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": rid}


# ── Contenu d'une malle : les documents que sa notice chapeau rassemble ──────

class ContenuIn(BaseModel):
    notice_id: int
    quantite: int = 1


def _titre_de(cur, notice_id) -> str:
    cur.execute("SELECT s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id "
                "WHERE z.notice_id=%s AND z.code='200' AND s.code='a' LIMIT 1", (notice_id,))
    ligne = cur.fetchone()
    return ligne[0] if ligne else ""


@router.get("/items/{item_id}/contenus", summary="Documents contenus dans une malle")
def lister_contenus(item_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT notice_id FROM materiel_items WHERE id=%s", (item_id,))
    item = cur.fetchone()
    if not item:
        cur.close(); raise HTTPException(404, "Item introuvable")
    cur.execute("SELECT id, notice_id, quantite FROM materiel_contenus WHERE item_id=%s ORDER BY position, id", (item_id,))
    contenus = [{"id": l[0], "notice_id": l[1], "quantite": l[2]} for l in cur.fetchall()]
    for c in contenus:
        c["titre"] = _titre_de(cur, c["notice_id"])
    chapeau = {"notice_id": item[0], "titre": _titre_de(cur, item[0])} if item[0] else None
    cur.close()
    return {"chapeau": chapeau, "contenus": contenus}


@router.post("/items/{item_id}/contenus", status_code=201, summary="Ajouter un document à une malle")
def ajouter_contenu(item_id: int, body: ContenuIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM materiel_items WHERE id=%s", (item_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Item introuvable")
    cur.execute("SELECT 1 FROM notices WHERE id=%s AND statut<>'supprime'", (body.notice_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Notice introuvable")
    cur.execute("INSERT INTO materiel_contenus (item_id, notice_id, quantite) VALUES (%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE quantite=VALUES(quantite)", (item_id, body.notice_id, max(body.quantite, 1)))
    conn.commit(); cur.close()
    return {"ok": True}


@router.delete("/items/{item_id}/contenus/{contenu_id}", summary="Retirer un document d'une malle")
def retirer_contenu(item_id: int, contenu_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM materiel_contenus WHERE id=%s AND item_id=%s", (contenu_id, item_id))
    conn.commit(); cur.close()
    return {"ok": True}

class ReservationLotIn(BaseModel):
    item_ids: List[int]
    usager_id: Optional[int] = None
    reserveur_login: Optional[str] = None
    date_debut: date
    date_fin: date
    motif: str = ""

@router.post("/reservations/lot", status_code=201)
def create_reservations_lot(body: ReservationLotIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Réserve plusieurs items d'un coup sur le même créneau."""
    if body.date_fin < body.date_debut:
        raise HTTPException(400, "La date de fin doit être après la date de début")
    if not body.item_ids:
        raise HTTPException(400, "Aucun item sélectionné")

    login = body.reserveur_login or user.get("login", "")
    cur = conn.cursor()
    created = []
    conflits = []

    for item_id in body.item_ids:
        # Vérifier état
        cur.execute("SELECT nom, etat FROM materiel_items WHERE id=%s", (item_id,))
        item = cur.fetchone()
        if not item or item[1] != "fonctionnel":
            conflits.append({"item_id": item_id, "nom": item[0] if item else "?", "raison": f"non disponible ({item[1]})" if item else "introuvable"})
            continue
        # Vérifier conflit dates
        cur.execute("""
            SELECT id FROM materiel_reservations
            WHERE item_id=%s AND statut IN ('reservee','en_cours')
              AND date_debut <= %s AND date_fin >= %s
        """, (item_id, body.date_fin.isoformat(), body.date_debut.isoformat()))
        if cur.fetchone():
            conflits.append({"item_id": item_id, "nom": item[0], "raison": "conflit de dates"})
            continue
        cur.execute(
            """INSERT INTO materiel_reservations (item_id, usager_id, reserveur_login, date_debut, date_fin, motif)
               VALUES (%s,%s,%s,%s,%s,%s)""",
            (item_id, body.usager_id, login, body.date_debut, body.date_fin, body.motif)
        )
        created.append({"item_id": item_id, "nom": item[0], "id": cur.lastrowid})

    conn.commit(); cur.close()
    return {"created": created, "conflits": conflits, "total": len(created)}


@router.patch("/reservations/{resa_id}")
def update_reservation_statut(resa_id: int, statut: str = Query(...), conn=Depends(get_db), _=Depends(get_current_user)):
    if statut not in ("en_cours", "rendue", "annulee"):
        raise HTTPException(400, "Statut invalide")
    cur = conn.cursor()
    cur.execute("UPDATE materiel_reservations SET statut=%s WHERE id=%s", (statut, resa_id))
    if cur.rowcount == 0:
        cur.close(); raise HTTPException(404, "Réservation introuvable")
    conn.commit(); cur.close()
    return {"ok": True}

@router.delete("/reservations/{resa_id}")
def cancel_reservation(resa_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("UPDATE materiel_reservations SET statut='annulee' WHERE id=%s AND statut='reservee'", (resa_id,))
    if cur.rowcount == 0:
        cur.close(); raise HTTPException(400, "Seules les réservations au statut 'reservee' peuvent être annulées")
    conn.commit(); cur.close()
    return {"ok": True}


# ── Export CSV ────────────────────────────────────────────────────────────────

@router.get("/items/export-csv")
def export_csv(
    categorie_id: Optional[int] = Query(None),
    etat: Optional[str] = Query(None),
    conn=Depends(get_db), _=Depends(get_current_user),
):
    """Export CSV de l'inventaire matériel."""
    cur = conn.cursor()
    where, vals = ["1=1"], []
    if categorie_id:
        where.append("i.categorie_id=%s"); vals.append(categorie_id)
    if etat:
        where.append("i.etat=%s"); vals.append(etat)
    cur.execute(f"""
        SELECT i.nom, c.nom, i.marque, i.modele, i.numero_serie, i.code_barres,
               i.etat, i.date_achat, i.date_fin_garantie, i.prix, i.note
        FROM materiel_items i JOIN materiel_categories c ON c.id=i.categorie_id
        WHERE {' AND '.join(where)} ORDER BY c.nom, i.nom
    """, vals)
    rows = cur.fetchall()
    cur.close()

    buf = io.StringIO()
    buf.write('\ufeff')  # BOM UTF-8 pour Excel
    w = csv.writer(buf, delimiter=';')
    w.writerow(["Nom", "Catégorie", "Marque", "Modèle", "N° série", "Code-barres",
                "État", "Date achat", "Fin garantie", "Prix", "Note"])
    for r in rows:
        w.writerow([v if v is not None else '' for v in r])

    return Response(
        content=buf.getvalue().encode('utf-8'),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=inventaire_materiel_{date.today().isoformat()}.csv"}
    )


# ── Historique maintenance ───────────────────────────────────────────────────

class MaintenanceIn(BaseModel):
    type_intervention: str = "panne"  # panne, reparation, maintenance_preventive, autre
    description: str
    cout: Optional[float] = None
    prestataire: Optional[str] = None

@router.get("/items/{item_id}/maintenance")
def get_maintenance(item_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("""
        SELECT id, type_intervention, description, cout, prestataire, created_by, created_at
        FROM materiel_maintenance
        WHERE item_id=%s ORDER BY created_at DESC
    """, (item_id,))
    cols = ["id", "type_intervention", "description", "cout", "prestataire", "created_by", "created_at"]
    rows = [_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows

@router.post("/items/{item_id}/maintenance", status_code=201)
def add_maintenance(item_id: int, body: MaintenanceIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO materiel_maintenance (item_id, type_intervention, description, cout, prestataire, created_by) VALUES (%s,%s,%s,%s,%s,%s)",
        (item_id, body.type_intervention, body.description, body.cout, body.prestataire, user.get("login", ""))
    )
    mid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": mid}

@router.delete("/items/{item_id}/maintenance/{maintenance_id}")
def delete_maintenance(item_id: int, maintenance_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM materiel_maintenance WHERE id=%s AND item_id=%s", (maintenance_id, item_id))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Scan code-barres (prêt/retour rapide matériel) ───────────────────────────

@router.post("/scan")
def scan_materiel(code_barres: str = Query(...), conn=Depends(get_db), _=Depends(get_current_user)):
    """Scan un code-barres matériel : retourne l'item + réservation en cours si existante."""
    cur = conn.cursor()
    cur.execute("""
        SELECT i.id, i.nom, i.etat, c.nom AS categorie_nom, i.code_barres
        FROM materiel_items i JOIN materiel_categories c ON c.id=i.categorie_id
        WHERE i.code_barres=%s
    """, (code_barres,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(404, f"Code-barres '{code_barres}' non trouvé dans l'inventaire matériel")
    item = {"id": row[0], "nom": row[1], "etat": row[2], "categorie_nom": row[3], "code_barres": row[4]}

    # Réservation en cours ?
    cur.execute("""
        SELECT id, reserveur_login, date_debut, date_fin, motif, statut
        FROM materiel_reservations
        WHERE item_id=%s AND statut IN ('reservee','en_cours') AND date_fin >= CURDATE()
        ORDER BY date_debut LIMIT 1
    """, (item["id"],))
    resa_row = cur.fetchone()
    item["reservation"] = _dict(resa_row, ["id","reserveur_login","date_debut","date_fin","motif","statut"]) if resa_row else None
    cur.close()
    return item


# ── Alertes ──────────────────────────────────────────────────────────────────

@router.get("/alertes")
def alertes_materiel(conn=Depends(get_db), _=Depends(get_current_user)):
    """Retourne les alertes : retards retour, garanties expirées/bientôt, items en panne."""
    cur = conn.cursor()
    today = date.today().isoformat()

    # Retards retour matériel
    cur.execute("""
        SELECT r.id, r.item_id, i.nom AS item_nom, r.reserveur_login, r.date_fin,
               DATEDIFF(CURDATE(), r.date_fin) AS jours_retard
        FROM materiel_reservations r
        JOIN materiel_items i ON i.id=r.item_id
        WHERE r.statut='en_cours' AND r.date_fin < %s
        ORDER BY jours_retard DESC
    """, (today,))
    retards = [_dict(r, ["id","item_id","item_nom","reserveur_login","date_fin","jours_retard"]) for r in cur.fetchall()]

    # Garanties expirées
    cur.execute("""
        SELECT id, nom, date_fin_garantie, marque, modele
        FROM materiel_items
        WHERE date_fin_garantie IS NOT NULL AND date_fin_garantie < %s AND etat='fonctionnel'
        ORDER BY date_fin_garantie
    """, (today,))
    garanties_expirees = [_dict(r, ["id","nom","date_fin_garantie","marque","modele"]) for r in cur.fetchall()]

    # Garanties bientôt expirées (< 30j)
    from datetime import timedelta
    seuil = (date.today() + timedelta(days=30)).isoformat()
    cur.execute("""
        SELECT id, nom, date_fin_garantie, marque, modele
        FROM materiel_items
        WHERE date_fin_garantie IS NOT NULL AND date_fin_garantie >= %s AND date_fin_garantie <= %s AND etat='fonctionnel'
        ORDER BY date_fin_garantie
    """, (today, seuil))
    garanties_bientot = [_dict(r, ["id","nom","date_fin_garantie","marque","modele"]) for r in cur.fetchall()]

    # Items en panne
    cur.execute("""
        SELECT id, nom, marque, modele FROM materiel_items WHERE etat='en_panne' ORDER BY nom
    """)
    en_panne = [_dict(r, ["id","nom","marque","modele"]) for r in cur.fetchall()]

    cur.close()
    return {
        "retards": retards,
        "garanties_expirees": garanties_expirees,
        "garanties_bientot": garanties_bientot,
        "en_panne": en_panne,
    }


# ── Agents (utilisateurs pro pour le sélecteur de réservation) ────────────────

@router.get("/agents")
def list_agents(conn=Depends(get_db), _=Depends(get_current_user)):
    """Liste simplifiée des utilisateurs pro actifs (pour le sélecteur de réservation)."""
    cur = conn.cursor()
    cur.execute("SELECT id, login, nom, prenom FROM utilisateurs WHERE actif=1 ORDER BY nom, prenom")
    rows = [{"id": r[0], "login": r[1], "nom": r[2], "prenom": r[3]} for r in cur.fetchall()]
    cur.close()
    return rows


# ── Stats ────────────────────────────────────────────────────────────────────

@router.get("/stats")
def stats_materiel(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT etat, COUNT(*) FROM materiel_items GROUP BY etat")
    etats = {r[0]: r[1] for r in cur.fetchall()}

    today = date.today().isoformat()
    cur.execute("SELECT COUNT(*) FROM materiel_reservations WHERE statut='en_cours'")
    en_cours = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM materiel_reservations WHERE statut='reservee' AND date_debut > %s", (today,))
    a_venir = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM materiel_reservations WHERE statut='en_cours' AND date_fin < %s", (today,))
    en_retard = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM materiel_items WHERE date_fin_garantie IS NOT NULL AND date_fin_garantie < %s AND etat='fonctionnel'", (today,))
    garanties_expirees = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM materiel_categories")
    nb_categories = cur.fetchone()[0]

    cur.close()
    return {
        "items_par_etat": etats,
        "total_items": sum(etats.values()),
        "nb_categories": nb_categories,
        "reservations_en_cours": en_cours,
        "reservations_a_venir": a_venir,
        "retards": en_retard,
        "garanties_expirees": garanties_expirees,
    }
