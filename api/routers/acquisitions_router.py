"""
Module Acquisitions — fournisseurs, notices d'acquisition, commandes, réception, facturation.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional, List
from datetime import date, datetime
from db import get_db
from auth import get_current_user, require_admin_general
from services.acquisitions import prochain_numero_commande
from services import acquisitions_suite as suite, code_barres, perimetre, statuts_exemplaire

router = APIRouter(prefix="/api/acquisitions", tags=["acquisitions"])


def _dict(row, cols):
    d = dict(zip(cols, row))
    for k, v in d.items():
        if isinstance(v, (date, datetime)):
            d[k] = v.isoformat()
    return d


# ══════════════════════════════════════════════════════════════════════════════
# FOURNISSEURS
# ══════════════════════════════════════════════════════════════════════════════

class FournisseurIn(BaseModel):
    nom: str
    contact: str = ""
    email: str = ""
    telephone: str = ""
    adresse: Optional[str] = None
    remise_defaut: float = 0
    notes: Optional[str] = None
    actif: bool = True
    # Vide : fournisseur commun au réseau, visible de toutes les bibliothèques.
    site_id: Optional[int] = None
    type_fournisseur: Optional[str] = None

FOUR_COLS = ["id","nom","contact","email","telephone","adresse","remise_defaut","notes","actif","created_at","site_id","type_fournisseur"]

@router.get("/fournisseurs")
def list_fournisseurs(conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs = perimetre.clause(perimetre.sites_acquisitions(conn, user), "site_id", avec_nul=True)
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(FOUR_COLS)} FROM acq_fournisseurs WHERE actif=1 AND {filtre} ORDER BY nom", valeurs)
    rows = [_dict(r, FOUR_COLS) for r in cur.fetchall()]
    cur.close()
    return rows

@router.post("/fournisseurs", status_code=201)
def create_fournisseur(body: FournisseurIn, conn=Depends(get_db), user=Depends(get_current_user)):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, perimetre.sites_acquisitions(conn, user))
    cur = conn.cursor()
    cur.execute("INSERT INTO acq_fournisseurs (nom,contact,email,telephone,adresse,remise_defaut,notes,site_id,type_fournisseur) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (body.nom, body.contact, body.email, body.telephone, body.adresse, body.remise_defaut, body.notes, site_id, body.type_fournisseur or None))
    fid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": fid, "nom": body.nom}

@router.put("/fournisseurs/{fid}")
def update_fournisseur(fid: int, body: FournisseurIn, conn=Depends(get_db), user=Depends(get_current_user)):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, perimetre.sites_acquisitions(conn, user))
    cur = conn.cursor()
    cur.execute("UPDATE acq_fournisseurs SET nom=%s,contact=%s,email=%s,telephone=%s,adresse=%s,remise_defaut=%s,notes=%s,actif=%s,site_id=%s,type_fournisseur=%s WHERE id=%s",
                (body.nom, body.contact, body.email, body.telephone, body.adresse, body.remise_defaut, body.notes, int(body.actif), site_id, body.type_fournisseur or None, fid))
    conn.commit(); cur.close()
    return {"ok": True}

@router.delete("/fournisseurs/{fid}")
def delete_fournisseur(fid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("UPDATE acq_fournisseurs SET actif=0 WHERE id=%s", (fid,))
    conn.commit(); cur.close()
    return {"ok": True}


# ══════════════════════════════════════════════════════════════════════════════
# NOTICES D'ACQUISITION
# ══════════════════════════════════════════════════════════════════════════════

class AcqNoticeIn(BaseModel):
    titre: str
    auteur: str = ""
    isbn: str = ""
    editeur: str = ""
    date_publication: str = ""
    prix_public: Optional[float] = None
    type_doc: str = "monographie"
    couverture_url: Optional[str] = None
    notes: Optional[str] = None
    site_id: Optional[int] = None
    genre: Optional[str] = None
    section: Optional[str] = None
    notice_id: Optional[int] = None  # notice du catalogue déjà connue : la commande s'y rattache

AN_COLS = ["id","titre","auteur","isbn","editeur","date_publication","prix_public","type_doc","couverture_url","notes","notice_id","created_by","created_at","site_id","genre","section"]

@router.get("/notices")
def list_acq_notices(q: str = Query(""), type_doc: str = Query(""), limit: int = Query(100),
                     conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs_site = perimetre.clause(perimetre.sites_acquisitions(conn, user), "site_id", avec_nul=True)
    cur = conn.cursor()
    where, vals = [filtre], list(valeurs_site)
    if q:
        where.append("(titre LIKE %s OR auteur LIKE %s OR isbn LIKE %s)")
        like = f"%{q}%"
        vals += [like, like, like]
    if type_doc:
        where.append("type_doc=%s"); vals.append(type_doc)
    cur.execute(f"SELECT {','.join(AN_COLS)} FROM acq_notices WHERE {' AND '.join(where)} ORDER BY created_at DESC LIMIT %s", vals + [limit])
    rows = [_dict(r, AN_COLS) for r in cur.fetchall()]
    cur.close()
    return rows

@router.post("/notices", status_code=201)
def create_acq_notice(body: AcqNoticeIn, conn=Depends(get_db), user=Depends(get_current_user)):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, perimetre.sites_acquisitions(conn, user))
    cur = conn.cursor()
    # Un titre déjà au catalogue ne crée pas de seconde notice : la commande s'y rattache.
    notice_id = body.notice_id or suite.notice_par_code(cur, body.isbn)
    cur.execute("""INSERT INTO acq_notices (titre,auteur,isbn,editeur,date_publication,prix_public,type_doc,couverture_url,notes,created_by,site_id,genre,section,notice_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (body.titre, body.auteur, body.isbn, body.editeur, body.date_publication,
                 body.prix_public, body.type_doc, body.couverture_url, body.notes, user.get("login", ""), site_id,
                 body.genre, body.section, notice_id))
    nid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": nid, "titre": body.titre, "notice_id": notice_id}

@router.put("/notices/{nid}")
def update_acq_notice(nid: int, body: AcqNoticeIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("""UPDATE acq_notices SET titre=%s,auteur=%s,isbn=%s,editeur=%s,date_publication=%s,
                   prix_public=%s,type_doc=%s,couverture_url=%s,notes=%s,genre=%s,section=%s WHERE id=%s""",
                (body.titre, body.auteur, body.isbn, body.editeur, body.date_publication,
                 body.prix_public, body.type_doc, body.couverture_url, body.notes, body.genre, body.section, nid))
    conn.commit(); cur.close()
    return {"ok": True}

@router.post("/notices/{nid}/convertir")
def convertir_notice(nid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Convertit une notice d'acquisition en notice catalogue complète."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM acq_notices WHERE id=%s", (nid,))
    an = cur.fetchone()
    if not an:
        cur.close(); raise HTTPException(404, "Notice d'acquisition introuvable")
    if an["notice_id"]:
        cur.close(); return {"notice_id": an["notice_id"], "already": True}

    # L'ISBN retrouve le titre au catalogue : on s'y rattache au lieu d'en créer un second.
    cur_code = conn.cursor()
    existante = suite.notice_par_code(cur_code, an["isbn"])
    # Le portail ne montre que les notices validées : celle d'un titre en commande
    # n'y paraît que si l'établissement a choisi de signaler ses commandes.
    statut_notice = "valide" if suite.reglage(cur_code, "catalogue_affiche_commandes") == "1" else "en_cours"
    cur_code.close()
    if existante:
        cur.execute("UPDATE acq_notices SET notice_id=%s WHERE id=%s", (existante, nid))
        conn.commit(); cur.close()
        return {"notice_id": existante, "rattachee": True}

    # Créer la notice catalogue
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s, %s)", (an["type_doc"], statut_notice))
    notice_id = cur.lastrowid

    # Zone 200 — Titre + mention de responsabilité
    cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'200',' ',' ',0)", (notice_id,))
    zid = cur.lastrowid
    cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)", (zid, an["titre"]))
    if an["auteur"]:
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'f',%s,1)", (zid, an["auteur"]))

    # Zone 700 — Auteur
    if an["auteur"]:
        parts = an["auteur"].split(",", 1) if "," in an["auteur"] else an["auteur"].rsplit(" ", 1)
        nom_a = parts[0].strip()
        prenom_a = parts[1].strip() if len(parts) > 1 else ""
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'700',' ',' ',1)", (notice_id,))
        zid = cur.lastrowid
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)", (zid, nom_a))
        if prenom_a:
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'b',%s,1)", (zid, prenom_a))

    # Zone 010 — ISBN
    if an["isbn"]:
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'010',' ',' ',2)", (notice_id,))
        zid = cur.lastrowid
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)", (zid, an["isbn"]))

    # Zone 210 — Éditeur / Date
    if an["editeur"] or an["date_publication"]:
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'210',' ',' ',3)", (notice_id,))
        zid = cur.lastrowid
        if an["editeur"]:
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'c',%s,0)", (zid, an["editeur"]))
        if an["date_publication"]:
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'d',%s,1)", (zid, an["date_publication"]))

    # Lier
    cur.execute("UPDATE acq_notices SET notice_id=%s WHERE id=%s", (notice_id, nid))
    conn.commit()

    # Indexer
    try:
        import search_sync
        cur2 = conn.cursor(dictionary=True)
        cur2.execute("SELECT id,type_doc,statut FROM notices WHERE id=%s", (notice_id,))
        n = cur2.fetchone()
        cur2.execute("SELECT id,code,ind1,ind2,position FROM zones WHERE notice_id=%s ORDER BY position", (notice_id,))
        zrows = cur2.fetchall()
        nf = {"id": n["id"], "type_doc": n["type_doc"], "statut": n["statut"], "zones": []}
        for zr in zrows:
            cur2.execute("SELECT code,valeur,position FROM sous_zones WHERE zone_id=%s ORDER BY position", (zr["id"],))
            nf["zones"].append({**zr, "sous_zones": cur2.fetchall()})
        search_sync.index_notice(nf, [])
        cur2.close()
    except Exception:
        pass

    cur.close()
    return {"notice_id": notice_id}


# ══════════════════════════════════════════════════════════════════════════════
# COMMANDES
# ══════════════════════════════════════════════════════════════════════════════

class CommandeIn(BaseModel):
    fournisseur_id: int
    site_id: Optional[int] = None
    notes: Optional[str] = None
    engagement: Optional[str] = None
    exercice: Optional[int] = None
    enveloppe_id: Optional[int] = None

CMD_COLS = ["id","fournisseur_id","numero","date_commande","site_id","statut","notes","created_by","created_at"]

def _next_numero_cmd(cur):
    # La règle de numérotation vit dans le service : elle sert aussi à l'ouverture
    # d'un bon depuis un bouquet de ressources électroniques, et deux copies de la
    # même règle finiraient par attribuer deux fois le même numéro.
    return prochain_numero_commande(cur)

def _exiger_fournisseur_accessible(conn, fournisseur_id, sites):
    """Une commande ne vise qu'un fournisseur commun au réseau ou propre à la bibliothèque."""
    if sites is None:
        return
    filtre, valeurs = perimetre.clause(sites, "site_id", avec_nul=True)
    cur = conn.cursor()
    cur.execute(f"SELECT id FROM acq_fournisseurs WHERE id=%s AND {filtre}", [fournisseur_id] + valeurs)
    trouve = cur.fetchone()
    cur.close()
    if not trouve:
        raise HTTPException(403, "Ce fournisseur relève d'une autre bibliothèque")


@router.get("/commandes")
def list_commandes(statut: str = Query(""), fournisseur_id: int = Query(None),
                   archivees: bool = Query(False), site_id: int = Query(None),
                   numero: str = Query(""), engagement: str = Query(""), exercice: int = Query(None),
                   enveloppe_id: int = Query(None), auteur: str = Query(""), titre: str = Query(""),
                   conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs_site = perimetre.clause(perimetre.sites_acquisitions(conn, user), "c.site_id")
    cur = conn.cursor()
    where, vals = ["c.archivee=%s", filtre], [1 if archivees else 0] + valeurs_site
    if site_id:
        where.append("c.site_id=%s"); vals.append(site_id)
    if statut:
        where.append("c.statut=%s"); vals.append(statut)
    if fournisseur_id:
        where.append("c.fournisseur_id=%s"); vals.append(fournisseur_id)
    if numero:
        where.append("c.numero LIKE %s"); vals.append(f"%{numero}%")
    if engagement:
        where.append("c.engagement LIKE %s"); vals.append(f"%{engagement}%")
    if exercice:
        where.append("COALESCE(c.exercice, YEAR(c.date_commande), YEAR(c.created_at))=%s"); vals.append(exercice)
    if enveloppe_id:
        where.append("(c.enveloppe_id=%s OR EXISTS (SELECT 1 FROM acq_lignes_commande le "
                     "WHERE le.commande_id=c.id AND le.enveloppe_id=%s))")
        vals += [enveloppe_id, enveloppe_id]
    if auteur or titre:
        where.append("EXISTS (SELECT 1 FROM acq_lignes_commande la JOIN acq_notices na ON na.id=la.acq_notice_id "
                     "WHERE la.commande_id=c.id AND na.auteur LIKE %s AND na.titre LIKE %s)")
        vals += [f"%{auteur}%", f"%{titre}%"]
    cur.execute(f"""
        SELECT c.id, c.fournisseur_id, c.numero, c.date_commande, c.site_id, c.statut, c.notes, c.created_by, c.created_at,
               c.archivee, c.engagement, c.exercice, c.enveloppe_id,
               f.nom AS fournisseur_nom,
               s.nom AS site_nom,
               (SELECT COUNT(*) FROM acq_lignes_commande WHERE commande_id=c.id) AS nb_lignes,
               (SELECT COALESCE(SUM(montant_net), 0) FROM acq_lignes_commande WHERE commande_id=c.id) AS montant_total
        FROM acq_commandes c JOIN acq_fournisseurs f ON f.id=c.fournisseur_id
        LEFT JOIN sites s ON s.id=c.site_id
        WHERE {' AND '.join(where)}
        ORDER BY c.created_at DESC
    """, vals)
    cols = CMD_COLS + ["archivee", "engagement", "exercice", "enveloppe_id", "fournisseur_nom", "site_nom", "nb_lignes", "montant_total"]
    rows = [_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows

@router.get("/commandes/{cid}")
def get_commande(cid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(f"""
        SELECT c.id, c.fournisseur_id, c.numero, c.date_commande, c.site_id, c.statut, c.notes, c.created_by, c.created_at,
               c.archivee, c.engagement, c.exercice, c.enveloppe_id, f.nom AS fournisseur_nom, f.email AS fournisseur_email,
               s.nom AS site_nom
        FROM acq_commandes c JOIN acq_fournisseurs f ON f.id=c.fournisseur_id
        LEFT JOIN sites s ON s.id=c.site_id WHERE c.id=%s
    """, (cid,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Commande introuvable")
    cmd = _dict(row, CMD_COLS + ["archivee", "engagement", "exercice", "enveloppe_id", "fournisseur_nom", "fournisseur_email", "site_nom"])

    # Lignes. Une ligne née d'un bouquet de ressources électroniques porte son
    # identifiant et l'exercice engagé : la commande dit ce qu'elle finance, et
    # l'écran renvoie à la fiche de la ressource sans rapprochement de libellés.
    cur.execute("""
        SELECT l.id, l.acq_notice_id, l.quantite, l.prix_unitaire, l.remise_pct, l.montant_net, l.statut, l.exemplaire_id,
               n.titre, n.auteur, n.isbn, n.re_bouquet_id, l.exercice,
               COALESCE(l.quantite_recue,0), l.quantite_en_sus, l.etat_fournisseur, l.motif_annulation, l.nb_relances,
               l.date_relance, COALESCE(l.section, n.section), n.editeur, n.notice_id, l.enveloppe_id,
               (SELECT COUNT(*) FROM acq_anomalies a WHERE a.ligne_id=l.id AND a.statut='ouverte')
        FROM acq_lignes_commande l JOIN acq_notices n ON n.id=l.acq_notice_id
        WHERE l.commande_id=%s ORDER BY l.id
    """, (cid,))
    lcols = ["id","acq_notice_id","quantite","prix_unitaire","remise_pct","montant_net","statut","exemplaire_id","titre","auteur","isbn","re_bouquet_id","exercice",
             "quantite_recue","quantite_en_sus","etat_fournisseur","motif_annulation","nb_relances",
             "date_relance","section","editeur","notice_id","enveloppe_id","nb_anomalies"]
    cmd["lignes"] = [_dict(r, lcols) for r in cur.fetchall()]
    cmd["montant_total"] = sum(l["montant_net"] or 0 for l in cmd["lignes"])
    cur.close()
    return cmd

@router.post("/commandes", status_code=201)
def create_commande(body: CommandeIn, conn=Depends(get_db), user=Depends(get_current_user)):
    sites = perimetre.sites_acquisitions(conn, user)
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, sites)
    _exiger_fournisseur_accessible(conn, body.fournisseur_id, sites)
    cur = conn.cursor()
    numero = _next_numero_cmd(cur)
    cur.execute("INSERT INTO acq_commandes (fournisseur_id, numero, site_id, notes, created_by, engagement, exercice, enveloppe_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (body.fournisseur_id, numero, site_id, body.notes, user.get("login", ""),
                 body.engagement or None, body.exercice, body.enveloppe_id))
    cid = cur.lastrowid
    conn.commit(); cur.close()
    return get_commande(cid, conn)

@router.put("/commandes/{cid}")
def update_commande(cid: int, body: CommandeIn, conn=Depends(get_db), user=Depends(get_current_user)):
    sites = perimetre.sites_acquisitions(conn, user)
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, sites)
    _exiger_fournisseur_accessible(conn, body.fournisseur_id, sites)
    cur = conn.cursor()
    cur.execute("UPDATE acq_commandes SET fournisseur_id=%s, site_id=%s, notes=%s, engagement=%s, exercice=%s, enveloppe_id=%s WHERE id=%s",
                (body.fournisseur_id, site_id, body.notes, body.engagement or None, body.exercice, body.enveloppe_id, cid))
    conn.commit(); cur.close()
    return get_commande(cid, conn)

@router.post("/commandes/{cid}/envoyer")
def envoyer_commande(cid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("UPDATE acq_commandes SET statut='envoyee', date_commande=CURDATE() WHERE id=%s AND statut='brouillon'", (cid,))
    if cur.rowcount == 0:
        cur.close(); raise HTTPException(400, "Seules les commandes en brouillon peuvent être envoyées")
    conn.commit()
    # Dès l'envoi, le titre commandé rejoint le catalogue : le badge « En commande » et la
    # réservation anticipée lisent ce lien. Un abonnement électronique n'a pas de notice.
    if suite.reglage(cur, "acq_notice_au_catalogue") == "commande":
        cur.execute("SELECT DISTINCT n.id FROM acq_lignes_commande l JOIN acq_notices n ON n.id=l.acq_notice_id "
                    "WHERE l.commande_id=%s AND n.notice_id IS NULL AND n.re_bouquet_id IS NULL", (cid,))
        for (an_id,) in cur.fetchall():
            convertir_notice(an_id, conn)
    cur.close()
    return {"ok": True}

@router.post("/commandes/{cid}/pdf")
def commande_pdf(cid: int, ordre: str = Query(""), conn=Depends(get_db), _=Depends(get_current_user)):
    """Bon de commande en PDF, selon le modèle de la bibliothèque."""
    cmd = get_commande(cid, conn)
    cur = conn.cursor()
    modele = suite.lire_modele(cur, "bon_commande", cmd.get("site_id"))
    cur.close()
    return Response(content=suite.bon_pdf(cmd, modele, ordre or None), media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename={cmd['numero']}.pdf"})


# ── Lignes de commande ───────────────────────────────────────────────────────

class LigneIn(BaseModel):
    acq_notice_id: int
    quantite: int = 1
    prix_unitaire: float
    # Vide : la ligne reprend la remise par défaut du fournisseur de la commande.
    remise_pct: Optional[float] = None
    section: Optional[str] = None
    enveloppe_id: Optional[int] = None

def _remise_fournisseur(cur, cid: int) -> float:
    cur.execute("SELECT f.remise_defaut FROM acq_commandes c JOIN acq_fournisseurs f ON f.id=c.fournisseur_id WHERE c.id=%s", (cid,))
    ligne = cur.fetchone()
    return float(ligne[0] or 0) if ligne else 0.0

@router.post("/commandes/{cid}/lignes", status_code=201)
def add_ligne(cid: int, body: LigneIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    remise = body.remise_pct if body.remise_pct is not None else _remise_fournisseur(cur, cid)
    cur.execute("INSERT INTO acq_lignes_commande (commande_id, acq_notice_id, quantite, prix_unitaire, remise_pct, section, enveloppe_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (cid, body.acq_notice_id, body.quantite, body.prix_unitaire, remise, body.section or None, body.enveloppe_id))
    conn.commit(); cur.close()
    return get_commande(cid, conn)

@router.put("/lignes/{lid}")
def update_ligne(lid: int, body: LigneIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("UPDATE acq_lignes_commande SET acq_notice_id=%s, quantite=%s, prix_unitaire=%s, remise_pct=%s, section=%s, enveloppe_id=%s WHERE id=%s",
                (body.acq_notice_id, body.quantite, body.prix_unitaire, body.remise_pct or 0, body.section or None, body.enveloppe_id, lid))
    conn.commit(); cur.close()
    return {"ok": True}

@router.delete("/lignes/{lid}")
def delete_ligne(lid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM acq_lignes_commande WHERE id=%s", (lid,))
    conn.commit(); cur.close()
    return {"ok": True}


# ══════════════════════════════════════════════════════════════════════════════
# RÉCEPTION
# ══════════════════════════════════════════════════════════════════════════════

class ReceptionIn(BaseModel):
    quantite: Optional[int] = None  # par défaut, tout ce qui reste à recevoir
    cote: Optional[str] = None
    section: Optional[str] = None
    localisation: Optional[str] = None
    site_id: Optional[int] = None
    # Un code par exemplaire ; un site à préfixe numérote lui-même les exemplaires sans code.
    codes_barres: List[str] = []
    statut: Optional[str] = None
    # Exemplaires livrés au-delà de la commande : ils restent rattachés à la ligne.
    quantite_en_sus: int = 0
    # Code lu sur le document : un ISBN différent de celui commandé signale une non-conformité.
    isbn_lu: Optional[str] = None
    forcer: bool = False

def _majstatut_commande(cur, commande_id: int):
    """Fait suivre l'état de la commande à celui de ses lignes.

    Une commande dont plus aucune ligne n'attend est reçue ; sinon elle devient
    partielle, mais seulement si elle avait été envoyée : un brouillon reste un
    brouillon.
    """
    cur.execute("SELECT COUNT(*) FROM acq_lignes_commande WHERE commande_id=%s AND statut='en_attente'", (commande_id,))
    if cur.fetchone()[0] == 0:
        cur.execute("UPDATE acq_commandes SET statut='recue' WHERE id=%s", (commande_id,))
    else:
        cur.execute("UPDATE acq_commandes SET statut='partielle' WHERE id=%s AND statut='envoyee'", (commande_id,))


def _inscrire_reservations_suggerees(conn, acq_notice_id, notice_id):
    """Pose dans la file les réservations demandées au dépôt d'une suggestion."""
    cur = conn.cursor()
    cur.execute("SELECT id, usager_id, created_at FROM acq_suggestions WHERE acq_notice_id=%s AND reservation_demandee=1 "
                "AND usager_id IS NOT NULL", (acq_notice_id,))
    for suggestion_id, usager_id, depose in cur.fetchall():
        cur.execute("SELECT 1 FROM reservations WHERE notice_id=%s AND usager_id=%s AND statut IN ('en_attente','disponible','en_transit','suspendue')",
                    (notice_id, usager_id))
        if cur.fetchone():
            continue
        cur.execute("SELECT site_id FROM usagers WHERE id=%s", (usager_id,))
        site = (cur.fetchone() or (None,))[0] or 1
        cur.execute("INSERT INTO reservations (usager_id, notice_id, site_id, statut, date_resa, suggestion_id) VALUES (%s,%s,%s,'en_attente',%s,%s)",
                    (usager_id, notice_id, site, depose, suggestion_id))
    conn.commit()
    cur.close()


@router.post("/lignes/{lid}/recevoir")
def recevoir_ligne(lid: int, body: ReceptionIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Réceptionne une ligne de commande : crée l'exemplaire et convertit la notice si nécessaire."""
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT l.*, n.titre, n.auteur, n.isbn, n.type_doc, n.notice_id, n.prix_public,
               n.re_bouquet_id, n.section AS notice_section, c.site_id AS cmd_site_id, c.fournisseur_id,
               c.enveloppe_id AS cmd_enveloppe_id
        FROM acq_lignes_commande l
        JOIN acq_notices n ON n.id = l.acq_notice_id
        JOIN acq_commandes c ON c.id = l.commande_id
        WHERE l.id=%s
    """, (lid,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close(); raise HTTPException(404, "Ligne introuvable")
    if ligne["statut"] == "recue" and body.quantite_en_sus < 1:
        cur.close(); raise HTTPException(400, "Déjà réceptionnée")
    if ligne["statut"] == "annulee":
        cur.close(); raise HTTPException(400, "Cette ligne est annulée")

    # Contrôle de conformité : le code lu doit désigner le titre commandé.
    if body.isbn_lu and ligne["isbn"] and not body.forcer \
            and not set(suite.formes_code(body.isbn_lu)) & set(suite.formes_code(ligne["isbn"])):
        cur.close()
        cur_a = conn.cursor()
        cur_a.execute("INSERT INTO acq_anomalies (ligne_id, nature, quantite, commentaire, created_by) "
                      "VALUES (%s,'non_conforme',1,%s,%s)",
                      (lid, f"Code lu {body.isbn_lu}, commandé {ligne['isbn']}", user.get("login", "")))
        conn.commit(); cur_a.close()
        raise HTTPException(409, f"Document non conforme : le code lu ({body.isbn_lu}) diffère de celui commandé ({ligne['isbn']}). "
                                 "L'anomalie est consignée sur la ligne.")

    # Un abonnement électronique ne s'exemplarise pas : rien n'arrive dans un
    # colis, et fabriquer un exemplaire pour un bouquet fausserait autant les
    # collections que les statistiques. La ligne est acquittée telle quelle,
    # l'accès des lecteurs s'ouvrant sur la fiche du bouquet.
    if ligne["re_bouquet_id"]:
        cur.close()
        cur2 = conn.cursor()
        cur2.execute("UPDATE acq_lignes_commande SET statut='recue' WHERE id=%s", (lid,))
        _majstatut_commande(cur2, ligne["commande_id"])
        conn.commit(); cur2.close()
        return {"exemplaire_id": None, "notice_id": None,
                "re_bouquet_id": ligne["re_bouquet_id"]}

    # Convertir la notice d'acquisition en notice catalogue si pas encore fait
    notice_id = ligne["notice_id"]
    if not notice_id:
        result = convertir_notice(ligne["acq_notice_id"], conn)
        notice_id = result["notice_id"]

    # Le lecteur qui a demandé à réserver dès sa suggestion prend place dans la file, à la date
    # de sa demande : le document qu'il a suggéré lui revient d'abord s'il était le premier.
    _inscrire_reservations_suggerees(conn, ligne["acq_notice_id"], notice_id)

    # Créer un exemplaire par unité reçue : la ligne reste ouverte tant que la
    # quantité commandée n'est pas atteinte.
    commandee = ligne["quantite"] or 1
    deja_recue = ligne["quantite_recue"] or 0
    reste = max(commandee - deja_recue, 0)
    en_sus = max(body.quantite_en_sus or 0, 0)
    recue = body.quantite if body.quantite is not None else (reste if not en_sus else 0)
    if (recue < 1 and not en_sus) or recue < 0 or recue > reste:
        cur.close(); raise HTTPException(400, f"Quantité à recevoir invalide : il reste {reste} exemplaire(s)")

    cur2 = conn.cursor()
    statut = body.statut or suite.reglage(cur2, "acq_statut_apres_reception") or "en_traitement"
    statuts_exemplaire.exiger(cur2, "statut", statut)
    site_id = body.site_id or ligne["cmd_site_id"]
    section = body.section or ligne.get("section") or ligne.get("notice_section")
    enveloppe = ligne.get("enveloppe_id") or ligne.get("cmd_enveloppe_id")
    codes = [c.strip() for c in body.codes_barres if c and c.strip()]
    if len(codes) > recue + en_sus:
        cur.close(); cur2.close()
        raise HTTPException(400, "Plus de codes-barres que d'exemplaires reçus")
    cur2.execute("SELECT valeur FROM parametres_globaux WHERE cle='duree_expiration_resa'")
    r_delai = cur2.fetchone()
    delai = int(r_delai[0]) if r_delai and str(r_delai[0] or "").isdigit() else 7

    exemplaires = []
    for rang in range(recue + en_sus):
        code = codes[rang] if rang < len(codes) else (code_barres.prochain(cur2, site_id) if site_id else None)
        if code:
            code_barres.controler(cur2, code, site_id)
            cur2.execute("SELECT 1 FROM exemplaires WHERE code_barres=%s", (code,))
            if cur2.fetchone():
                conn.rollback(); cur.close(); cur2.close()
                raise HTTPException(409, f"Le code-barres {code} existe déjà")
        cur2.execute("""
            INSERT INTO exemplaires (notice_id, code_barres, cote, section, localisation, type_doc, statut, pret_possible,
                                     date_acquisition, prix, site_id, fournisseur_id, enveloppe_id, acq_ligne_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,1,CURDATE(),%s,%s,%s,%s,%s)
        """, (notice_id, code, body.cote, section, body.localisation, ligne["type_doc"], statut,
              ligne["prix_unitaire"], site_id, ligne["fournisseur_id"], enveloppe, lid))
        ex_id = cur2.lastrowid
        exemplaires.append(ex_id)

        # Réservation anticipée : si un usager a réservé ce titre alors
        # qu'il était en commande, l'exemplaire reçu lui est mis de côté (1er de la file).
        # L'avis de disponibilité part à la tournée des notifications.
        cur2.execute(
            "SELECT id FROM reservations WHERE notice_id=%s AND statut='en_attente' "
            "ORDER BY priorite, date_resa LIMIT 1", (notice_id,))
        resa = cur2.fetchone()
        if resa:
            cur2.execute(
                "UPDATE reservations SET statut='disponible', exemplaire_id=%s, date_disponible=NOW(), "
                "date_expiration=DATE_ADD(NOW(), INTERVAL %s DAY) WHERE id=%s", (ex_id, delai, resa[0]))
            cur2.execute("UPDATE exemplaires SET statut='reservee' WHERE id=%s", (ex_id,))

    # Mettre à jour la ligne
    cur2.execute(
        "UPDATE acq_lignes_commande SET statut=%s, quantite_recue=%s, quantite_en_sus=quantite_en_sus+%s, "
        "exemplaire_id=COALESCE(exemplaire_id, %s) WHERE id=%s",
        ("recue" if deja_recue + recue >= commandee else "en_attente",
         deja_recue + recue, en_sus, exemplaires[0], lid))

    # Mettre à jour le statut de la commande
    _majstatut_commande(cur2, ligne["commande_id"])

    conn.commit()
    cur.close(); cur2.close()
    return {"exemplaire_id": exemplaires[0], "exemplaires": exemplaires, "notice_id": notice_id,
            "statut": statut, "reste": max(reste - recue, 0), "en_sus": en_sus}


# ══════════════════════════════════════════════════════════════════════════════
# FACTURES
# ══════════════════════════════════════════════════════════════════════════════

class FactureIn(BaseModel):
    fournisseur_id: int
    numero_facture: str
    date_facture: Optional[str] = None
    montant_total: float
    commande_ids: List[int] = []
    notes: Optional[str] = None
    site_id: Optional[int] = None

@router.get("/factures")
def list_factures(site_id: int = Query(None), conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs = perimetre.clause(perimetre.sites_acquisitions(conn, user), "f.site_id")
    if site_id:
        filtre += " AND f.site_id=%s"; valeurs = valeurs + [site_id]
    cur = conn.cursor()
    cur.execute(f"""
        SELECT f.id, f.fournisseur_id, fo.nom AS fournisseur_nom, f.numero_facture, f.date_facture, f.montant_total, f.notes, f.created_at,
               f.site_id, s.nom AS site_nom
        FROM acq_factures f JOIN acq_fournisseurs fo ON fo.id=f.fournisseur_id
        LEFT JOIN sites s ON s.id=f.site_id
        WHERE {filtre}
        ORDER BY f.created_at DESC
    """, valeurs)
    cols = ["id","fournisseur_id","fournisseur_nom","numero_facture","date_facture","montant_total","notes","created_at","site_id","site_nom"]
    rows = [_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows

@router.post("/factures", status_code=201)
def create_facture(body: FactureIn, conn=Depends(get_db), user=Depends(get_current_user)):
    sites = perimetre.sites_acquisitions(conn, user)
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, sites)
    _exiger_fournisseur_accessible(conn, body.fournisseur_id, sites)
    cur = conn.cursor()
    if sites is not None and body.commande_ids:
        filtre, valeurs = perimetre.clause(sites, "site_id")
        marques = ",".join(["%s"] * len(body.commande_ids))
        cur.execute(f"SELECT COUNT(*) FROM acq_commandes WHERE id IN ({marques}) AND NOT ({filtre} AND site_id IS NOT NULL)",
                    list(body.commande_ids) + valeurs)
        if cur.fetchone()[0]:
            cur.close(); raise HTTPException(403, "Une de ces commandes relève d'une autre bibliothèque")
    cur.execute("INSERT INTO acq_factures (fournisseur_id, numero_facture, date_facture, montant_total, notes, site_id) VALUES (%s,%s,%s,%s,%s,%s)",
                (body.fournisseur_id, body.numero_facture, body.date_facture, body.montant_total, body.notes, site_id))
    fid = cur.lastrowid
    # Rattacher les commandes
    for cid in body.commande_ids:
        cur.execute("INSERT INTO acq_facture_lignes (facture_id, commande_id, montant) VALUES (%s,%s,%s)",
                    (fid, cid, body.montant_total / max(len(body.commande_ids), 1)))
        cur.execute("UPDATE acq_commandes SET statut='cloturee' WHERE id=%s", (cid,))
    conn.commit(); cur.close()
    return {"id": fid}


# ══════════════════════════════════════════════════════════════════════════════
# STATS
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/stats")
def stats_acquisitions(site_id: int = Query(None), conn=Depends(get_db), user=Depends(get_current_user)):
    sites = perimetre.sites_acquisitions(conn, user)
    if site_id:
        perimetre.exiger_site(conn, user, site_id, sites)
        sites = [site_id]
    f_c, v_c = perimetre.clause(sites, "c.site_id")
    f_s, v_s = perimetre.clause(sites, "site_id")
    f_n, v_n = perimetre.clause(sites, "site_id", avec_nul=True)
    cur = conn.cursor()
    annee = date.today().year

    cur.execute(f"SELECT COALESCE(SUM(montant_net), 0) FROM acq_lignes_commande l JOIN acq_commandes c ON c.id=l.commande_id WHERE c.statut IN ('envoyee','partielle') AND YEAR(c.date_commande)=%s AND {f_c}", [annee] + v_c)
    engage = cur.fetchone()[0]

    cur.execute(f"SELECT COALESCE(SUM(montant_total), 0) FROM acq_factures WHERE YEAR(date_facture)=%s AND {f_s}", [annee] + v_s)
    depense = cur.fetchone()[0]

    cur.execute(f"SELECT COUNT(*) FROM acq_commandes WHERE YEAR(date_commande)=%s AND {f_s}", [annee] + v_s)
    nb_commandes = cur.fetchone()[0]

    cur.execute(f"SELECT COUNT(*) FROM acq_fournisseurs WHERE actif=1 AND {f_n}", v_n)
    nb_fournisseurs = cur.fetchone()[0]

    cur.execute(f"SELECT COUNT(*) FROM acq_lignes_commande l JOIN acq_commandes c ON c.id=l.commande_id WHERE l.statut='en_attente' AND {f_c}", v_c)
    en_attente_reception = cur.fetchone()[0]

    cur.close()
    return {
        "engage": float(engage),
        "depense": float(depense),
        "nb_commandes": nb_commandes,
        "nb_fournisseurs": nb_fournisseurs,
        "en_attente_reception": en_attente_reception,
        "annee": annee,
    }


# ══════════════════════════════════════════════════════════════════════════════
# SUGGESTIONS D'ACHAT
# ══════════════════════════════════════════════════════════════════════════════

class SuggestionIn(BaseModel):
    titre: str
    auteur: str = ""
    isbn: str = ""
    editeur: str = ""
    notes: Optional[str] = None
    usager_id: Optional[int] = None
    site_id: Optional[int] = None

SUG_COLS = ["id","titre","auteur","isbn","editeur","notes","usager_id","agent_login","statut","motif_rejet","acq_notice_id","created_at","lien_externe"]

@router.get("/suggestions")
def list_suggestions(statut: str = Query(""), limit: int = Query(100),
                     conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs_site = perimetre.clause(perimetre.sites_acquisitions(conn, user), "s.site_id", avec_nul=True)
    cur = conn.cursor()
    where, vals = [filtre], list(valeurs_site)
    if statut:
        where.append("s.statut=%s"); vals.append(statut)
    cur.execute(f"""
        SELECT s.id, s.titre, s.auteur, s.isbn, s.editeur, s.notes, s.usager_id,
               s.agent_login, s.statut, s.motif_rejet, s.acq_notice_id, s.created_at, s.lien_externe,
               COALESCE(CONCAT(u.prenom, ' ', u.nom), '') AS usager_nom
        FROM acq_suggestions s LEFT JOIN usagers u ON u.id = s.usager_id
        WHERE {' AND '.join(where)}
        ORDER BY s.created_at DESC LIMIT %s
    """, vals + [limit])
    cols = SUG_COLS + ["usager_nom"]
    rows = [_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows

@router.post("/suggestions", status_code=201)
def create_suggestion(body: SuggestionIn, conn=Depends(get_db), user=Depends(get_current_user)):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, perimetre.sites_acquisitions(conn, user))
    cur = conn.cursor()
    cur.execute("""INSERT INTO acq_suggestions (titre, auteur, isbn, editeur, notes, usager_id, agent_login, site_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (body.titre, body.auteur, body.isbn, body.editeur, body.notes,
                 body.usager_id, user.get("login", ""), site_id))
    sid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": sid, "notice_id": suite.rattacher_suggestion(conn, sid)}

def _notifier_suggestion_usager(conn, sug, decision, motif=""):
    """Notifie par courriel l'usager auteur d'une suggestion d'achat de la décision (silencieux si pas d'usager/email/SMTP)."""
    uid = sug.get("usager_id")
    email = None
    try:
        if uid:
            c = conn.cursor(dictionary=True)
            c.execute("SELECT email FROM usagers WHERE id=%s", (uid,))
            u = c.fetchone(); c.close()
            email = (u or {}).get("email")
        if not email:
            email = sug.get("contact_email")
        if not email:
            return
        from services.notification_service import send_email
        u = {"email": email}
        titre = sug.get("titre", "")
        if decision == "acceptee":
            send_email(u["email"], "Votre suggestion d'achat est acceptée",
                       f"Bonjour,\n\nVotre suggestion d'achat « {titre} » a été retenue par la médiathèque "
                       f"et entre dans le circuit d'acquisition.\n\nCordialement.")
        else:
            m = f"\n\nMotif : {motif}" if motif else ""
            send_email(u["email"], "Suite donnée à votre suggestion d'achat",
                       f"Bonjour,\n\nVotre suggestion d'achat « {titre} » n'a pas été retenue par la médiathèque.{m}\n\n"
                       f"Nous vous remercions de votre proposition.\n\nCordialement.")
    except Exception:
        pass


def _exiger_decision_suggestion(conn, user) -> None:
    """Quand l'établissement le demande, seul un agent doté du droit Acquisitions décide."""
    cur = conn.cursor()
    restreinte = suite.reglage(cur, "acq_suggestions_validation_restreinte") == "1"
    cur.close()
    if restreinte and user.get("role") not in ("admin_general", "demo") \
            and not (user.get("permissions") or {}).get("acquisitions"):
        raise HTTPException(403, "Le droit Acquisitions est requis pour décider d'une suggestion")


def _reserver_depuis_suggestion(conn, acq_notice_id: int, usager_id: int, site_id) -> Optional[int]:
    """Réservation du titre suggéré : elle attend la réception du document."""
    res = convertir_notice(acq_notice_id, conn)
    notice_id = res["notice_id"]
    cur = conn.cursor()
    cur.execute("SELECT id FROM reservations WHERE usager_id=%s AND notice_id=%s "
                "AND statut IN ('en_attente','disponible','en_transit','suspendue')", (usager_id, notice_id))
    existante = cur.fetchone()
    if existante:
        cur.close()
        return existante[0]
    cur.execute("SELECT site_id FROM usagers WHERE id=%s", (usager_id,))
    u = cur.fetchone()
    cur.execute("SELECT id FROM sites WHERE id=COALESCE(%s,%s,1)", (site_id, (u[0] if u else None)))
    s = cur.fetchone()
    cur.execute("INSERT INTO reservations (usager_id, notice_id, site_id, statut, date_resa) "
                "VALUES (%s,%s,%s,'en_attente',NOW())", (usager_id, notice_id, s[0] if s else None))
    rid = cur.lastrowid
    conn.commit(); cur.close()
    return rid


@router.post("/suggestions/{sid}/accepter")
def accepter_suggestion(sid: int, forcer: bool = Query(False), conn=Depends(get_db), user=Depends(get_current_user)):
    """Accepte la suggestion et crée une notice d'acquisition, après contrôle des doublons."""
    _exiger_decision_suggestion(conn, user)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM acq_suggestions WHERE id=%s", (sid,))
    sug = cur.fetchone()
    if not sug:
        cur.close(); raise HTTPException(404, "Suggestion introuvable")
    if sug["statut"] != "proposee":
        cur.close(); raise HTTPException(400, f"Statut actuel : {sug['statut']}")

    # Le titre existe peut-être déjà : l'agent décide en connaissance de cause.
    cur_v = conn.cursor()
    controle = suite.verifier_titre(cur_v, sug["titre"], sug["auteur"], sug["isbn"], perimetre.sites_acquisitions(conn, user))
    controle["suggestions"] = [s for s in controle["suggestions"] if s["id"] != sid]
    # La notice née de cette suggestion n'en est pas le doublon.
    if sug.get("notice_creee"):
        controle["catalogue"] = [c for c in controle["catalogue"] if c["notice_id"] != sug.get("notice_id")]
    controle["doublon"] = bool(controle["catalogue"] or controle["commandes"] or controle["suggestions"])
    if controle["doublon"] and not forcer:
        cur_v.close(); cur.close()
        raise HTTPException(409, {"message": "Ce titre existe déjà au catalogue, en commande ou en suggestion", **controle})
    notice_existante = sug.get("notice_id") or suite.notice_par_code(cur_v, sug["isbn"])
    if not notice_existante and controle["catalogue"]:
        notice_existante = controle["catalogue"][0]["notice_id"]
    reserver_pour = sug.get("usager_id") if suite.reglage(cur_v, "acq_reservation_depuis_suggestion") == "1" else None
    cur_v.close()

    # Créer notice d'acquisition
    cur.execute("""INSERT INTO acq_notices (titre, auteur, isbn, editeur, notes, created_by, site_id, notice_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (sug["titre"], sug["auteur"], sug["isbn"], sug["editeur"],
                 f"Suggestion #{sid}" + (f" — {sug['notes']}" if sug["notes"] else ""),
                 user.get("login", ""), sug.get("site_id"), notice_existante))
    an_id = cur.lastrowid
    cur.execute("UPDATE acq_suggestions SET statut='acceptee', acq_notice_id=%s WHERE id=%s", (an_id, sid))
    conn.commit(); cur.close()
    _notifier_suggestion_usager(conn, sug, "acceptee")
    reservation_id = _reserver_depuis_suggestion(conn, an_id, reserver_pour, sug.get("site_id")) if reserver_pour else None
    return {"ok": True, "acq_notice_id": an_id, "reservation_id": reservation_id}

@router.post("/suggestions/{sid}/rejeter")
def rejeter_suggestion(sid: int, motif: str = Query(""), conn=Depends(get_db), user=Depends(get_current_user)):
    _exiger_decision_suggestion(conn, user)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM acq_suggestions WHERE id=%s", (sid,))
    sug = cur.fetchone()
    if not sug or sug["statut"] != "proposee":
        cur.close(); raise HTTPException(400, "Impossible de rejeter")
    cur.execute("UPDATE acq_suggestions SET statut='rejetee', motif_rejet=%s WHERE id=%s", (motif, sid))
    conn.commit(); cur.close()
    suite.retirer_notice_de_suggestion(conn, sug)
    _notifier_suggestion_usager(conn, sug, "rejetee", motif)
    return {"ok": True}

@router.delete("/suggestions/{sid}")
def delete_suggestion(sid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM acq_suggestions WHERE id=%s AND statut IN ('proposee','rejetee')", (sid,))
    sug = cur.fetchone()
    cur.execute("DELETE FROM acq_suggestions WHERE id=%s AND statut IN ('proposee','rejetee')", (sid,))
    conn.commit(); cur.close()
    if sug:
        suite.retirer_notice_de_suggestion(conn, sug)
    return {"ok": True}


# ══════════════════════════════════════════════════════════════════════════════
# RÉCLAMATIONS / COMMANDES EN RETARD
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/reclamations")
def list_reclamations(jours_retard: int = Query(30, description="Seuil de retard en jours"),
                      conn=Depends(get_db), user=Depends(get_current_user)):
    """Liste les lignes de commande non reçues dont la commande a été envoyée depuis plus de N jours."""
    filtre, valeurs = perimetre.clause(perimetre.sites_acquisitions(conn, user), "c.site_id")
    cur = conn.cursor()
    cur.execute(f"""
        SELECT l.id AS ligne_id, c.id AS commande_id, c.numero, c.date_commande,
               f.nom AS fournisseur_nom, f.email AS fournisseur_email,
               n.titre, n.auteur, n.isbn, l.quantite, l.prix_unitaire,
               DATEDIFF(CURDATE(), c.date_commande) AS jours_depuis_commande
        FROM acq_lignes_commande l
        JOIN acq_commandes c ON c.id = l.commande_id
        JOIN acq_fournisseurs f ON f.id = c.fournisseur_id
        JOIN acq_notices n ON n.id = l.acq_notice_id
        WHERE l.statut = 'en_attente' AND c.statut = 'envoyee'
          AND DATEDIFF(CURDATE(), c.date_commande) >= %s
          AND {filtre}
        ORDER BY jours_depuis_commande DESC
    """, [jours_retard] + valeurs)
    cols = ["ligne_id","commande_id","numero","date_commande","fournisseur_nom","fournisseur_email",
            "titre","auteur","isbn","quantite","prix_unitaire","jours_depuis_commande"]
    rows = [_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows


# ══════════════════════════════════════════════════════════════════════════════
# ANNULATION DE COMMANDE
# ══════════════════════════════════════════════════════════════════════════════

class AnnulationIn(BaseModel):
    motif: str = ""

@router.post("/commandes/{cid}/annuler")
def annuler_commande(cid: int, body: AnnulationIn, conn=Depends(get_db), _=Depends(get_current_user)):
    """Annule une commande et toutes ses lignes en attente."""
    cur = conn.cursor()
    cur.execute("SELECT statut FROM acq_commandes WHERE id=%s", (cid,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Commande introuvable")
    if row[0] == "cloturee":
        cur.close(); raise HTTPException(400, "Impossible d'annuler une commande clôturée")

    # Annuler les lignes non reçues
    cur.execute("UPDATE acq_lignes_commande SET statut='annulee' WHERE commande_id=%s AND statut='en_attente'", (cid,))
    annulees = cur.rowcount

    # Vérifier s'il reste des lignes reçues
    cur.execute("SELECT COUNT(*) FROM acq_lignes_commande WHERE commande_id=%s AND statut='recue'", (cid,))
    recues = cur.fetchone()[0]

    # Mettre à jour le statut de la commande
    new_statut = "cloturee" if recues > 0 else "cloturee"
    cur.execute("UPDATE acq_commandes SET statut=%s, notes=CONCAT(COALESCE(notes,''), %s) WHERE id=%s",
                (new_statut, f"\n[Annulée] {body.motif}" if body.motif else "\n[Annulée]", cid))

    conn.commit(); cur.close()
    return {"ok": True, "lignes_annulees": annulees, "lignes_recues": recues}

@router.post("/lignes/{lid}/annuler")
def annuler_ligne(lid: int, body: Optional[AnnulationIn] = None, conn=Depends(get_db), _=Depends(get_current_user)):
    """Annule une ligne de commande, avec son explication. La commande suit l'état de ses lignes."""
    cur = conn.cursor()
    cur.execute("SELECT commande_id FROM acq_lignes_commande WHERE id=%s", (lid,))
    ligne = cur.fetchone()
    cur.execute("UPDATE acq_lignes_commande SET statut='annulee', motif_annulation=%s WHERE id=%s AND statut='en_attente'",
                ((body.motif if body else "") or None, lid))
    if cur.rowcount == 0 or not ligne:
        cur.close(); raise HTTPException(400, "Seules les lignes en attente peuvent être annulées")
    cur.execute("SELECT COUNT(*) FROM acq_lignes_commande WHERE commande_id=%s AND statut='en_attente'", (ligne[0],))
    if cur.fetchone()[0] == 0:
        _majstatut_commande(cur, ligne[0])
    conn.commit(); cur.close()
    return {"ok": True}


# ── Archivage des commandes ───────────────────────────────────────────────────

@router.post("/commandes/{cid}/archiver")
def archiver_commande(cid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Archive une commande traitée (reçue ou clôturée) : elle sort des listes
    courantes tout en restant consultable via le filtre « archivées »."""
    cur = conn.cursor()
    cur.execute("SELECT statut, archivee FROM acq_commandes WHERE id=%s", (cid,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Commande introuvable")
    if row[0] not in ("recue", "cloturee"):
        cur.close(); raise HTTPException(400, "Seule une commande reçue ou clôturée peut être archivée")
    cur.execute("UPDATE acq_commandes SET archivee=1, archived_at=NOW() WHERE id=%s", (cid,))
    conn.commit(); cur.close()
    return {"ok": True, "archivee": True}


@router.post("/commandes/{cid}/desarchiver")
def desarchiver_commande(cid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("UPDATE acq_commandes SET archivee=0, archived_at=NULL WHERE id=%s", (cid,))
    if cur.rowcount == 0:
        cur.close(); raise HTTPException(404, "Commande introuvable")
    conn.commit(); cur.close()
    return {"ok": True, "archivee": False}


@router.delete("/commandes/{cid}")
def supprimer_commande(cid: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    """Élimination définitive d'une commande ancienne. N'est permise que sur une
    commande **archivée** ; supprime au préalable, de façon transparente, toutes
    ses lignes et ses rattachements de facture (intégrité référentielle)."""
    cur = conn.cursor()
    cur.execute("SELECT archivee FROM acq_commandes WHERE id=%s", (cid,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Commande introuvable")
    if not row[0]:
        cur.close(); raise HTTPException(400, "Seule une commande archivée peut être supprimée définitivement")
    cur.execute("DELETE FROM acq_facture_lignes WHERE commande_id=%s", (cid,))
    cur.execute("DELETE FROM acq_lignes_commande WHERE commande_id=%s", (cid,))
    cur.execute("DELETE FROM acq_commandes WHERE id=%s", (cid,))
    conn.commit(); cur.close()
    return {"ok": True}
