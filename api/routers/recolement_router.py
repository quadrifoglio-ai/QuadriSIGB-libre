from fastapi import APIRouter, Depends, UploadFile, File, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List
from datetime import date, datetime
import io, csv, json
from db import get_db
from auth import get_current_user, require_module_admin
from fastapi import HTTPException
from services import perimetre, statuts_exemplaire
from services.recolement_absences import lever_absence

router = APIRouter(prefix="/api/recolement", tags=["recolement"])


def _statuts_valides(conn) -> list:
    """Les statuts du référentiel : un statut propre à l'établissement se récole aussi."""
    cur = conn.cursor()
    cur.execute("SELECT code FROM exemplaire_statuts WHERE famille='statut'")
    codes = [l[0] for l in cur.fetchall()]
    cur.close()
    return codes


class FiltresRecolement(BaseModel):
    section: Optional[str] = None
    localisation: Optional[str] = None
    cote_debut: Optional[str] = None
    cote_fin: Optional[str] = None
    statuts: List[str] = ['disponible']
    ignorer_prets: bool = True
    ignorer_vu_apres: Optional[date] = None
    date_recolement: Optional[date] = None
    site_id: Optional[int] = None


# ---------------------------------------------------------------------------
# GET /api/recolement/liste
# ---------------------------------------------------------------------------
def _build_where(section, localisation, cote_debut, cote_fin, statuts_list, ignorer_prets, ignorer_vu_apres, site_id=None):
    conditions = []
    params = []
    if site_id:
        conditions.append("e.site_id = %s")
        params.append(site_id)
    if section:
        conditions.append("e.section = %s")
        params.append(section)
    if localisation:
        conditions.append("e.localisation = %s")
        params.append(localisation)
    if cote_debut:
        conditions.append("e.cote >= %s")
        params.append(cote_debut)
    if cote_fin:
        conditions.append("e.cote <= %s")
        params.append(cote_fin)
    ph = ", ".join(["%s"] * len(statuts_list))
    conditions.append("e.statut IN (" + ph + ")")
    params.extend(statuts_list)
    if ignorer_prets:
        conditions.append("e.statut != 'pretee'")
    if ignorer_vu_apres:
        conditions.append("(e.date_dernier_vu IS NULL OR e.date_dernier_vu < %s)")
        params.append(ignorer_vu_apres)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    return where, params


@router.get("/liste")
def get_liste(
    section: Optional[str] = None,
    localisation: Optional[str] = None,
    cote_debut: Optional[str] = None,
    cote_fin: Optional[str] = None,
    statuts: str = "disponible",
    ignorer_prets: bool = True,
    ignorer_vu_apres: Optional[date] = None,
    page: int = 1,
    limit: int = 100,
    site_id: Optional[int] = None,
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    valides = _statuts_valides(conn)
    statuts_list = [s.strip() for s in statuts.split(",") if s.strip() in valides] or ['disponible']
    where, params = _build_where(section, localisation, cote_debut, cote_fin, statuts_list, ignorer_prets, ignorer_vu_apres, site_id)

    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT e.id, e.code_barres, e.cote, e.section, e.localisation, e.statut,"
        " e.date_dernier_vu, e.date_acquisition, sz.valeur AS titre"
        " FROM exemplaires e"
        " LEFT JOIN zones z ON z.notice_id = e.notice_id AND z.code = '200'"
        " LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'"
        " " + where +
        " ORDER BY e.cote, e.code_barres LIMIT %s OFFSET %s",
        params + [limit, (page - 1) * limit]
    )
    items = cur.fetchall()
    for item in items:
        if item.get('date_dernier_vu'):
            item['date_dernier_vu'] = str(item['date_dernier_vu'])
        if item.get('date_acquisition'):
            item['date_acquisition'] = str(item['date_acquisition'])

    cur.execute("SELECT COUNT(DISTINCT e.id) AS total FROM exemplaires e " + where, params)
    total = cur.fetchone()["total"]
    cur.close()
    return {"items": items, "total": total, "page": page, "limit": limit}


# ---------------------------------------------------------------------------
# POST /api/recolement/rapport
# ---------------------------------------------------------------------------
class RapportRequest(BaseModel):
    codes_scannes: List[str]
    filtres: FiltresRecolement
    marquer_vus: bool = True


@router.post("/rapport")
def produire_rapport(req: RapportRequest, conn=Depends(get_db), _=Depends(get_current_user)):
    filtres = req.filtres
    valides = _statuts_valides(conn)
    statuts_list = [s for s in filtres.statuts if s in valides] or ['disponible']
    where, params = _build_where(
        filtres.section, filtres.localisation,
        filtres.cote_debut, filtres.cote_fin,
        statuts_list, filtres.ignorer_prets, filtres.ignorer_vu_apres, filtres.site_id
    )

    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT e.id, e.code_barres, e.cote, e.section, e.localisation, e.statut,"
        " e.date_dernier_vu, sz.valeur AS titre"
        " FROM exemplaires e"
        " LEFT JOIN zones z ON z.notice_id = e.notice_id AND z.code = '200'"
        " LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'"
        " " + where +
        " ORDER BY e.cote, e.code_barres",
        params
    )
    attendus = cur.fetchall()
    for ex in attendus:
        if ex.get('date_dernier_vu'):
            ex['date_dernier_vu'] = str(ex['date_dernier_vu'])

    attendus_map = {ex['code_barres']: ex for ex in attendus if ex['code_barres']}
    scannes_set = set(c.strip() for c in req.codes_scannes if c.strip())

    trouves, manquants, inattendus, inconnus = [], [], [], []

    for cb, ex in attendus_map.items():
        (trouves if cb in scannes_set else manquants).append(ex)

    for cb in scannes_set:
        if cb not in attendus_map:
            cur.execute(
                "SELECT e.id, e.code_barres, e.cote, e.section, e.localisation, e.statut,"
                " sz.valeur AS titre"
                " FROM exemplaires e"
                " LEFT JOIN zones z ON z.notice_id = e.notice_id AND z.code = '200'"
                " LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'"
                " WHERE e.code_barres = %s",
                (cb,)
            )
            row = cur.fetchone()
            (inattendus if row else inconnus).append(row if row else {"code_barres": cb})

    if req.marquer_vus and trouves:
        date_vu = filtres.date_recolement or date.today()
        ids = [ex['id'] for ex in trouves]
        ph_ids = ", ".join(["%s"] * len(ids))
        cur.execute("UPDATE exemplaires SET date_dernier_vu = %s WHERE id IN (" + ph_ids + ")", [date_vu] + ids)
        conn.commit()

    # Un document retrouvé en rayon perd la mention d'absence d'une campagne précédente.
    absences_levees = 0
    for cb in scannes_set:
        cur.execute("SELECT id FROM exemplaires WHERE code_barres=%s", (cb,))
        ex_scanne = cur.fetchone()
        if ex_scanne and lever_absence(conn, ex_scanne["id"], "recolement"):
            absences_levees += 1

    cur.close()
    return {
        "absences_levees": absences_levees,
        "trouves": trouves,
        "manquants": manquants,
        "inattendus": inattendus,
        "inconnus": inconnus,
        "stats": {
            "attendus": len(attendus_map),
            "scannes": len(scannes_set),
            "trouves": len(trouves),
            "manquants": len(manquants),
            "inattendus": len(inattendus),
            "inconnus": len(inconnus),
        }
    }


# ---------------------------------------------------------------------------
# POST /api/recolement/marquer
# ---------------------------------------------------------------------------
class MarquerRequest(BaseModel):
    codes_barres: List[str]
    date_recolement: Optional[date] = None


@router.post("/marquer")
def marquer_vus(req: MarquerRequest, conn=Depends(get_db), _=Depends(get_current_user)):
    if not req.codes_barres:
        return {"marked": 0}
    date_vu = req.date_recolement or date.today()
    cur = conn.cursor()
    ph = ", ".join(["%s"] * len(req.codes_barres))
    cur.execute("UPDATE exemplaires SET date_dernier_vu = %s WHERE code_barres IN (" + ph + ")", [date_vu] + req.codes_barres)
    conn.commit()
    marked = cur.rowcount
    cur.close()
    return {"marked": marked, "date": str(date_vu)}


# ---------------------------------------------------------------------------
# POST /api/recolement/import-fichier
# ---------------------------------------------------------------------------
@router.post("/import-fichier")
async def import_fichier(
    file: UploadFile = File(...),
    separateur: str = Query("newline"),
    _=Depends(get_current_user),
):
    content = await file.read()
    text = content.decode("utf-8", errors="replace")
    sep = "\n" if separateur == "newline" else separateur
    codes = [c.strip() for c in text.split(sep) if c.strip()]
    return {"codes": codes, "total": len(codes)}


# ---------------------------------------------------------------------------
# POST /api/recolement/export-csv
# ---------------------------------------------------------------------------
class ExportRequest(BaseModel):
    trouves: list = []
    manquants: list = []
    inattendus: list = []
    inconnus: list = []


@router.post("/export-csv")
def export_csv(req: ExportRequest, _=Depends(get_current_user)):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Résultat", "Code-barres", "Cote", "Titre", "Section", "Localisation", "Statut"])
    for label, items in [("Trouvé", req.trouves), ("Manquant", req.manquants),
                          ("Inattendu", req.inattendus), ("Inconnu", req.inconnus)]:
        for ex in items:
            writer.writerow([label, ex.get("code_barres",""), ex.get("cote",""), ex.get("titre",""),
                              ex.get("section",""), ex.get("localisation",""), ex.get("statut","")])
    output.seek(0)
    now = datetime.now().strftime("%Y%m%d_%H%M")
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=recolement_" + now + ".csv"}
    )


# ---------------------------------------------------------------------------
# Campagnes : statut paramétrable des documents non retrouvés
# ---------------------------------------------------------------------------
class CampagneIn(BaseModel):
    libelle: str
    site_id: Optional[int] = None
    statut_absent: str = "absent_recolement"
    genre: str = "physique"
    criteres: dict = {}


@router.get("/campagnes", summary="Campagnes de récolement")
def lister_campagnes(conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "c.site_id", avec_nul=True)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT c.id, c.libelle, c.site_id, s.nom AS site_nom, c.statut_absent, c.genre, c.created_at,
                           (SELECT COUNT(*) FROM recolement_absences a WHERE a.campagne_id=c.id) AS nb_absents,
                           (SELECT COUNT(*) FROM recolement_absences a WHERE a.campagne_id=c.id AND a.date_levee IS NOT NULL) AS nb_retrouves
                    FROM recolement_campagnes c LEFT JOIN sites s ON s.id=c.site_id
                    WHERE {filtre} ORDER BY c.created_at DESC""", valeurs)
    lignes = cur.fetchall()
    cur.close()
    for l in lignes:
        l["created_at"] = str(l["created_at"])
    return lignes


@router.post("/campagnes", status_code=201, summary="Ouvrir une campagne de récolement")
def creer_campagne(body: CampagneIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if not body.libelle.strip():
        raise HTTPException(400, "Nommez la campagne, par exemple « Absent du récolement 2026, bibliothèque de Lussas »")
    if body.genre not in ("physique", "numerique"):
        raise HTTPException(400, "Genre de campagne inconnu")
    site_id = perimetre.site_pour_creation(conn, user, body.site_id)
    cur = conn.cursor()
    statuts_exemplaire.exiger(cur, "statut", body.statut_absent)
    cur.execute("INSERT INTO recolement_campagnes (libelle, site_id, statut_absent, genre, criteres, created_by) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (body.libelle.strip(), site_id, body.statut_absent, body.genre, json.dumps(body.criteres), user.get("login", "")))
    cid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": cid}


class AbsentsIn(BaseModel):
    exemplaire_ids: List[int]


def _poser_absences(conn, campagne_id: int, statut: str, ids: list) -> int:
    cur = conn.cursor()
    poses = 0
    for ex_id in ids:
        cur.execute("SELECT statut FROM exemplaires WHERE id=%s", (ex_id,))
        ligne = cur.fetchone()
        if not ligne or ligne[0] in (statut, "pretee", "desherbee"):
            continue
        cur.execute("INSERT IGNORE INTO recolement_absences (campagne_id, exemplaire_id, statut_precedent, date_absence) "
                    "VALUES (%s,%s,%s,CURDATE())", (campagne_id, ex_id, ligne[0]))
        if cur.rowcount:
            cur.execute("UPDATE exemplaires SET statut=%s WHERE id=%s", (statut, ex_id))
            poses += 1
    conn.commit(); cur.close()
    return poses


@router.post("/campagnes/{campagne_id}/absents", summary="Déclarer absents les documents non retrouvés",
             description="Pose le statut de la campagne et retient le statut d'avant, restitué dès que le document réapparaît.")
def declarer_absents(campagne_id: int, body: AbsentsIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT statut_absent FROM recolement_campagnes WHERE id=%s", (campagne_id,))
    c = cur.fetchone()
    cur.close()
    if not c:
        raise HTTPException(404, "Campagne introuvable")
    perimetre.refuser_lot_hors_perimetre(conn, user, "exemplaire", body.exemplaire_ids)
    return {"absents": _poser_absences(conn, campagne_id, c[0], body.exemplaire_ids)}


@router.get("/campagnes/{campagne_id}", summary="Documents absents d'une campagne")
def lire_campagne(campagne_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM recolement_campagnes WHERE id=%s", (campagne_id,))
    c = cur.fetchone()
    if not c:
        cur.close(); raise HTTPException(404, "Campagne introuvable")
    cur.execute("""SELECT a.exemplaire_id, e.code_barres, e.cote, e.section, e.statut, a.statut_precedent, a.date_absence,
                          a.date_levee, a.levee_par, sz.valeur AS titre
                   FROM recolement_absences a JOIN exemplaires e ON e.id=a.exemplaire_id
                   LEFT JOIN zones z ON z.notice_id=e.notice_id AND z.code='200'
                   LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'
                   WHERE a.campagne_id=%s ORDER BY a.date_levee IS NULL DESC, e.cote LIMIT 5000""", (campagne_id,))
    lignes = cur.fetchall()
    cur.close()
    for l in lignes:
        for k in ("date_absence", "date_levee"):
            l[k] = str(l[k]) if l[k] else None
    return {"id": c["id"], "libelle": c["libelle"], "statut_absent": c["statut_absent"], "genre": c["genre"], "absences": lignes}


class RecolementNumeriqueIn(BaseModel):
    type_doc: Optional[str] = None
    section: Optional[str] = None
    marquer_absents: bool = False
    limite: int = 2000


@router.post("/campagnes/{campagne_id}/numerique", summary="Récoler les documents numériques",
             description="Vérifie, dans le périmètre choisi, le lien de chaque exemplaire numérique et les zones 856 de sa notice, "
                         "rend le rapport et peut déclarer absents les documents injoignables.")
def recoler_numerique(campagne_id: int, body: RecolementNumeriqueIn, conn=Depends(get_db), user=Depends(require_module_admin("catalogage"))):
    from services.liens_dam import _lien_ok
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM recolement_campagnes WHERE id=%s", (campagne_id,))
    c = cur.fetchone()
    if not c:
        cur.close(); raise HTTPException(404, "Campagne introuvable")
    where, vals = ["e.format_exemplaire='numerique'", "e.statut<>'desherbee'"], []
    if c["site_id"]:
        where.append("e.site_id=%s"); vals.append(c["site_id"])
    if body.type_doc:
        where.append("e.type_doc=%s"); vals.append(body.type_doc)
    if body.section:
        where.append("e.section=%s"); vals.append(body.section)
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "e.site_id")
    where.append(filtre); vals += valeurs
    cur.execute(f"""SELECT e.id, e.code_barres, e.notice_id, e.url_acces,
                           (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                            WHERE z.notice_id=e.notice_id AND z.code='856' AND sz.code='u' LIMIT 1) AS url_856,
                           (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                            WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
                    FROM exemplaires e WHERE {' AND '.join(where)} LIMIT %s""", vals + [min(body.limite, 5000)])
    lignes = cur.fetchall()
    cur.close()
    accessibles, injoignables, sans_lien = [], [], []
    for l in lignes:
        url = l["url_acces"] or l["url_856"]
        entree = {"exemplaire_id": l["id"], "titre": l["titre"], "code_barres": l["code_barres"], "url": url}
        if not url:
            sans_lien.append(entree)
            continue
        ok, code = _lien_ok(url)
        if ok:
            accessibles.append(entree)
            lever_absence(conn, l["id"], "recolement_numerique")
        else:
            injoignables.append({**entree, "code_http": code})
    absents = 0
    if body.marquer_absents:
        absents = _poser_absences(conn, campagne_id, c["statut_absent"], [x["exemplaire_id"] for x in injoignables + sans_lien])
    return {"verifies": len(lignes), "accessibles": len(accessibles), "injoignables": injoignables,
            "sans_lien": sans_lien, "absents_poses": absents}
