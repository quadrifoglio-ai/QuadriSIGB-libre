"""Suite du circuit d'acquisition : contrôle des titres, documents de gestion, relances.

Les règles vivent ici pour servir à la fois l'écran des commandes, le signet posé sur un
site de fournisseur et le suivi des lignes en attente.
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import date
from typing import Optional
from xml.sax.saxutils import escape

REGLAGES = {
    "acq_statut_apres_reception": "en_traitement",
    "acq_notice_au_catalogue": "commande",
    "acq_suggestions_validation_restreinte": "0",
    "acq_reservation_depuis_suggestion": "0",
    "acq_relance_delai": "30",
    "acq_relance_texte": "",
    "catalogue_affiche_commandes": "0",
    "reservation_anticipee_active": "0",
}

COLONNES_BON = [("titre", "Titre", 62), ("auteur", "Auteur", 30), ("editeur", "Éditeur", 24),
                ("isbn", "ISBN", 24), ("section", "Section", 18), ("quantite", "Qté", 9),
                ("prix_unitaire", "P.U.", 14), ("remise_pct", "Rem. %", 11), ("montant_net", "Net", 16)]
COLONNES_DEFAUT = ["titre", "auteur", "quantite", "prix_unitaire", "remise_pct", "montant_net"]
TRIS_BON = {"titre", "auteur", "editeur", "section", "prix_unitaire"}
POLICES = {"helvetica", "times", "courier"}


def lire_reglages(cur) -> dict:
    marques = ",".join(["%s"] * len(REGLAGES))
    cur.execute(f"SELECT cle, valeur FROM parametres_globaux WHERE cle IN ({marques})", list(REGLAGES))
    lus = {l[0]: l[1] for l in cur.fetchall()}
    return {cle: lus.get(cle, defaut) if lus.get(cle) is not None else defaut for cle, defaut in REGLAGES.items()}


def reglage(cur, cle: str) -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    return ligne[0] if ligne and ligne[0] is not None else REGLAGES.get(cle, "")


# ── ISBN et EAN ──────────────────────────────────────────────────────────────

def chiffres_code(valeur: Optional[str]) -> str:
    return re.sub(r"[^0-9Xx]", "", valeur or "").upper()


def formes_code(valeur: Optional[str]) -> list:
    """Formes sous lesquelles un ISBN peut figurer : avec ou sans tirets, à 10 ou à 13 chiffres."""
    brut = chiffres_code(valeur)
    if not brut:
        return []
    formes = {brut}
    if len(brut) == 10:
        base = "978" + brut[:9]
        cle = (10 - sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(base)) % 10) % 10
        formes.add(base + str(cle))
    elif len(brut) == 13 and brut.startswith("978") and brut.isdigit():
        base = brut[3:12]
        somme = sum(int(c) * (10 - i) for i, c in enumerate(base))
        reste = (11 - somme % 11) % 11
        formes.add(base + ("X" if reste == 10 else str(reste)))
    return sorted(formes)


def _sql_code(colonne: str) -> str:
    return f"UPPER(REPLACE(REPLACE(TRIM({colonne}),'-',''),' ',''))"


def notice_par_code(cur, code: Optional[str]) -> Optional[int]:
    """Notice du catalogue qui porte cet ISBN (010) ou cet EAN (073)."""
    formes = formes_code(code)
    if not formes:
        return None
    marques = ",".join(["%s"] * len(formes))
    cur.execute(f"SELECT n.id FROM notices n JOIN zones z ON z.notice_id=n.id AND z.code IN ('010','073') "
                f"JOIN sous_zones s ON s.zone_id=z.id AND s.code='a' "
                f"WHERE n.statut<>'supprime' AND {_sql_code('s.valeur')} IN ({marques}) ORDER BY n.id LIMIT 1", formes)
    ligne = cur.fetchone()
    return ligne[0] if ligne else None


def _titre_notice(cur, notice_id: int) -> dict:
    cur.execute("SELECT z.code, s.code, s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id "
                "WHERE z.notice_id=%s AND z.code IN ('200','700','010') AND s.code IN ('a','b')", (notice_id,))
    d = {"titre": "", "auteur": "", "isbn": ""}
    for zone, sz, valeur in cur.fetchall():
        if zone == "200" and sz == "a":
            d["titre"] = valeur
        elif zone == "700" and sz == "a":
            d["auteur"] = valeur
        elif zone == "010" and sz == "a":
            d["isbn"] = valeur
    return d


def verifier_titre(cur, titre: str = "", auteur: str = "", isbn: str = "", sites=None) -> dict:
    """Où ce titre existe déjà : au catalogue, en commande, en suggestion.

    L'ISBN tranche quand il est connu ; à défaut, le titre, restreint à l'auteur s'il est donné.
    Le catalogue est commun au réseau ; commandes et suggestions suivent le périmètre `sites`.
    """
    from services import perimetre
    titre, auteur = (titre or "").strip(), (auteur or "").strip()
    notices: list = []
    formes = formes_code(isbn)
    par_code = notice_par_code(cur, isbn)
    if par_code:
        notices.append(par_code)
    if titre and not par_code:
        valeurs = [titre]
        jointure = ""
        if auteur:
            jointure = ("JOIN zones za ON za.notice_id=n.id AND za.code IN ('700','701','710') "
                        "JOIN sous_zones sa ON sa.zone_id=za.id AND sa.code='a' AND %s LIKE CONCAT('%%',sa.valeur,'%%')")
            valeurs = [auteur, titre]
        cur.execute(f"SELECT DISTINCT n.id FROM notices n {jointure} "
                    "JOIN zones zt ON zt.notice_id=n.id AND zt.code='200' "
                    "JOIN sous_zones st ON st.zone_id=zt.id AND st.code='a' "
                    "WHERE n.statut<>'supprime' AND TRIM(st.valeur)=%s LIMIT 10", valeurs)
        notices += [l[0] for l in cur.fetchall()]

    catalogue = []
    for nid in notices:
        d = _titre_notice(cur, nid)
        cur.execute("SELECT COUNT(*), COALESCE(SUM(statut='disponible'),0) FROM exemplaires WHERE notice_id=%s", (nid,))
        nb, dispo = cur.fetchone()
        catalogue.append({"notice_id": nid, **d, "nb_exemplaires": int(nb), "nb_disponibles": int(dispo)})

    conditions, valeurs = [], []
    if formes:
        conditions.append(f"{_sql_code('an.isbn')} IN ({','.join(['%s'] * len(formes))})")
        valeurs += formes
    if notices:
        conditions.append(f"an.notice_id IN ({','.join(['%s'] * len(notices))})")
        valeurs += notices
    if titre and not formes:
        conditions.append("TRIM(an.titre)=%s")
        valeurs.append(titre)
    commandes = []
    if conditions:
        filtre, v_site = perimetre.clause(sites, "c.site_id")
        cur.execute(f"""SELECT c.id, c.numero, c.statut, l.id, l.quantite, l.statut, f.nom, an.titre
                        FROM acq_lignes_commande l JOIN acq_commandes c ON c.id=l.commande_id
                        JOIN acq_notices an ON an.id=l.acq_notice_id JOIN acq_fournisseurs f ON f.id=c.fournisseur_id
                        WHERE l.statut='en_attente' AND c.statut IN ('brouillon','envoyee','partielle') AND {filtre}
                          AND ({' OR '.join(conditions)}) ORDER BY c.id DESC LIMIT 10""", v_site + valeurs)
        commandes = [dict(zip(("commande_id", "numero", "statut_commande", "ligne_id", "quantite", "statut_ligne",
                               "fournisseur_nom", "titre"), l)) for l in cur.fetchall()]

    conditions_s, valeurs_s = [], []
    if formes:
        conditions_s.append(f"{_sql_code('s.isbn')} IN ({','.join(['%s'] * len(formes))})")
        valeurs_s += formes
    if titre:
        conditions_s.append("TRIM(s.titre)=%s")
        valeurs_s.append(titre)
    suggestions = []
    if conditions_s:
        filtre, v_site = perimetre.clause(sites, "s.site_id", avec_nul=True)
        cur.execute(f"SELECT s.id, s.titre, s.auteur, s.statut, s.created_at FROM acq_suggestions s "
                    f"WHERE s.statut IN ('proposee','acceptee','commandee') AND {filtre} "
                    f"AND ({' OR '.join(conditions_s)}) ORDER BY s.id DESC LIMIT 10", v_site + valeurs_s)
        suggestions = [{"id": l[0], "titre": l[1], "auteur": l[2], "statut": l[3], "created_at": str(l[4])}
                       for l in cur.fetchall()]
    return {"catalogue": catalogue, "commandes": commandes, "suggestions": suggestions,
            "doublon": bool(catalogue or commandes or suggestions)}


def etats_notices(cur, ids: list, sites=None) -> dict:
    """État des titres vus depuis le catalogue professionnel : en commande, en suggestion."""
    from services import perimetre
    if not ids:
        return {}
    marques = ",".join(["%s"] * len(ids))
    etats = {i: {"en_commande": 0, "suggestions": 0, "commandes": []} for i in ids}
    filtre, v_site = perimetre.clause(sites, "c.site_id")
    cur.execute(f"""SELECT an.notice_id, c.id, c.numero, GREATEST(l.quantite-COALESCE(l.quantite_recue,0),0),
                           l.etat_fournisseur
                    FROM acq_lignes_commande l JOIN acq_commandes c ON c.id=l.commande_id
                    JOIN acq_notices an ON an.id=l.acq_notice_id
                    WHERE an.notice_id IN ({marques}) AND l.statut='en_attente'
                      AND c.statut IN ('envoyee','partielle') AND {filtre}""", list(ids) + v_site)
    for nid, cid, numero, reste, etat in cur.fetchall():
        etats[nid]["en_commande"] += int(reste or 0)
        etats[nid]["commandes"].append({"commande_id": cid, "numero": numero, "reste": int(reste or 0),
                                        "etat_fournisseur": etat})
    filtre, v_site = perimetre.clause(sites, "s.site_id", avec_nul=True)
    cur.execute(f"""SELECT COALESCE(s.notice_id, an.notice_id) AS nid, COUNT(*)
                    FROM acq_suggestions s LEFT JOIN acq_notices an ON an.id=s.acq_notice_id
                    WHERE COALESCE(s.notice_id, an.notice_id) IN ({marques})
                      AND s.statut IN ('proposee','acceptee','commandee') AND {filtre}
                    GROUP BY nid""", list(ids) + v_site)
    for nid, nb in cur.fetchall():
        etats[nid]["suggestions"] = int(nb)
    return etats


def rattacher_suggestion(conn, suggestion_id: int) -> Optional[int]:
    """Porte la suggestion au catalogue professionnel dès son dépôt.

    Le titre déjà au catalogue reçoit le signalement sur sa notice. Sinon, une notice
    en cours de catalogage naît de la suggestion : le portail ne montre que les notices
    validées, si bien que le lecteur ne la voit pas.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, titre, auteur, isbn, editeur FROM acq_suggestions WHERE id=%s", (suggestion_id,))
    s = cur.fetchone()
    if not s or not (s.get("titre") or "").strip():
        cur.close()
        return None
    c = conn.cursor()
    controle = verifier_titre(c, s["titre"], s["auteur"], s["isbn"])
    notice_id = notice_par_code(c, s["isbn"]) or (controle["catalogue"][0]["notice_id"] if controle["catalogue"] else None)
    creee = 0
    if not notice_id:
        c.execute("INSERT INTO notices (type_doc, statut) VALUES ('monographie','en_cours')")
        notice_id, creee, rang = c.lastrowid, 1, 0
        zones = [("200", [("a", s["titre"].strip()), ("f", s["auteur"])]), ("010", [("a", s["isbn"])]), ("210", [("c", s["editeur"])])]
        for code, sous in zones:
            sous = [(k, v.strip()) for k, v in sous if v and v.strip()]
            if not sous:
                continue
            c.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,' ',' ',%s)", (notice_id, code, rang))
            zone_id, rang = c.lastrowid, rang + 1
            for position, (k, v) in enumerate(sous):
                c.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)", (zone_id, k, v, position))
    c.execute("UPDATE acq_suggestions SET notice_id=%s, notice_creee=%s WHERE id=%s", (notice_id, creee, suggestion_id))
    conn.commit()
    c.close(); cur.close()
    if creee:
        _indexer_notice(conn, notice_id)
    return notice_id


def _indexer_notice(conn, notice_id: int) -> None:
    """La recherche professionnelle passe par l'index : la notice neuve doit y entrer."""
    try:
        import search_sync
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT id, type_doc, statut FROM notices WHERE id=%s", (notice_id,))
        n = cur.fetchone()
        cur.execute("SELECT id, code, ind1, ind2, position FROM zones WHERE notice_id=%s ORDER BY position", (notice_id,))
        fiche = {"id": n["id"], "type_doc": n["type_doc"], "statut": n["statut"], "zones": []}
        for z in cur.fetchall():
            c2 = conn.cursor(dictionary=True)
            c2.execute("SELECT code, valeur, position FROM sous_zones WHERE zone_id=%s ORDER BY position", (z["id"],))
            fiche["zones"].append({**z, "sous_zones": c2.fetchall()})
            c2.close()
        search_sync.index_notice(fiche, [])
        cur.close()
    except Exception:
        pass


def retirer_notice_de_suggestion(conn, suggestion: dict) -> None:
    """Une suggestion écartée ne laisse pas au catalogue la notice née d'elle, si rien d'autre ne s'y rattache."""
    notice_id = suggestion.get("notice_id")
    if not notice_id or not suggestion.get("notice_creee"):
        return
    cur = conn.cursor()
    cur.execute("SELECT (SELECT COUNT(*) FROM exemplaires WHERE notice_id=%s) "
                "+ (SELECT COUNT(*) FROM acq_notices WHERE notice_id=%s) "
                "+ (SELECT COUNT(*) FROM acq_suggestions WHERE notice_id=%s AND id<>%s AND statut IN ('proposee','acceptee','commandee'))",
                (notice_id, notice_id, notice_id, suggestion["id"]))
    if not cur.fetchone()[0]:
        cur.execute("UPDATE notices SET statut='supprime' WHERE id=%s AND statut='en_cours'", (notice_id,))
        conn.commit()
        try:
            import search_sync
            search_sync.delete_notice(notice_id)
        except Exception:
            pass
    cur.close()


def permet_reservation_anticipee(cur, notice_id: int) -> bool:
    """Le paramètre est actif et une ligne envoyée attend encore ce titre."""
    if reglage(cur, "reservation_anticipee_active") != "1":
        return False
    cur.execute("SELECT 1 FROM acq_lignes_commande l JOIN acq_commandes c ON c.id=l.commande_id "
                "JOIN acq_notices an ON an.id=l.acq_notice_id "
                "WHERE an.notice_id=%s AND l.statut='en_attente' AND c.statut IN ('envoyee','partielle') LIMIT 1",
                (notice_id,))
    return cur.fetchone() is not None


# ── Documents de gestion ─────────────────────────────────────────────────────

def lire_modele(cur, type_document: str, site_id: Optional[int] = None) -> dict:
    """Modèle de la bibliothèque, à défaut celui du réseau, à défaut la présentation d'origine."""
    cur.execute("SELECT police, taille, couleur, entete, pied, colonnes, tri, logo, logo_mime, site_id "
                "FROM acq_modeles_document WHERE type_document=%s AND (site_id=%s OR site_id IS NULL) "
                "ORDER BY site_id IS NULL LIMIT 1", (type_document, site_id or 0))
    ligne = cur.fetchone()
    cles = ("police", "taille", "couleur", "entete", "pied", "colonnes", "tri", "logo", "logo_mime", "site_id")
    if not ligne:
        return {"police": "helvetica", "taille": 9, "couleur": "#0F2A3D", "entete": "", "pied": "",
                "colonnes": list(COLONNES_DEFAUT), "tri": "titre", "logo": None, "logo_mime": None, "site_id": None}
    m = dict(zip(cles, ligne))
    try:
        m["colonnes"] = [c for c in json.loads(m["colonnes"] or "[]") if c in {x[0] for x in COLONNES_BON}] or list(COLONNES_DEFAUT)
    except ValueError:
        m["colonnes"] = list(COLONNES_DEFAUT)
    m["entete"], m["pied"] = m["entete"] or "", m["pied"] or ""
    return m


def trier_lignes(lignes: list, ordre: Optional[str]) -> list:
    ordre = ordre if ordre in TRIS_BON else "titre"
    if ordre == "prix_unitaire":
        return sorted(lignes, key=lambda l: float(l.get("prix_unitaire") or 0))
    return sorted(lignes, key=lambda l: str(l.get(ordre) or "").casefold())


def _latin(texte) -> str:
    """Les polices de base du PDF s'arrêtent au latin-1 : l'apostrophe courbe et l'œ se transcrivent."""
    t = str(texte if texte is not None else "")
    for a, b in (("’", "'"), ("œ", "oe"), ("Œ", "OE"), ("«", '"'), ("»", '"'), ("–", "-"), ("—", "-"), ("…", "...")):
        t = t.replace(a, b)
    return t.encode("latin-1", "replace").decode("latin-1")


def _rvb(couleur: str) -> tuple:
    c = (couleur or "#0F2A3D").lstrip("#")
    try:
        return int(c[:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except ValueError:
        return 15, 42, 61


def _cellule(ligne: dict, cle: str) -> str:
    v = ligne.get(cle)
    if cle in ("prix_unitaire", "montant_net"):
        return f"{float(v or 0):.2f}".replace(".", ",")
    if cle == "remise_pct":
        return f"{float(v or 0):g}".replace(".", ",")
    return str(v if v is not None else "")


def _date_fr(valeur) -> str:
    if not valeur:
        return "non envoyée"
    try:
        return date.fromisoformat(str(valeur)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(valeur)


def champs_bon(cmd: dict) -> list:
    return [("Fournisseur", cmd.get("fournisseur_nom")), ("Bibliothèque", cmd.get("site_nom") or "Réseau"),
            ("Date d'envoi", _date_fr(cmd.get("date_commande"))), ("Engagement", cmd.get("engagement") or "")]


def bon_pdf(cmd: dict, modele: dict, ordre: Optional[str] = None) -> bytes:
    from fpdf import FPDF
    pdf = FPDF()
    pdf.add_page()
    police = modele["police"] if modele["police"] in POLICES else "helvetica"
    taille = max(6, min(int(modele.get("taille") or 9), 14))
    r, v, b = _rvb(modele.get("couleur"))
    if modele.get("logo"):
        try:
            pdf.image(io.BytesIO(modele["logo"]), x=10, y=8, h=16)
            pdf.ln(18)
        except Exception:
            pass
    pdf.set_text_color(r, v, b)
    pdf.set_font(police, "B", taille + 5)
    pdf.cell(0, 10, _latin(f"Bon de commande {cmd['numero']}"), new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_text_color(0, 0, 0)
    pdf.set_font(police, "", taille)
    if modele.get("entete"):
        pdf.multi_cell(0, taille * 0.5, _latin(modele["entete"]), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
    for libelle, valeur in champs_bon(cmd):
        if valeur:
            pdf.cell(0, taille * 0.6, _latin(f"{libelle} : {valeur}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    definitions = {c[0]: c for c in COLONNES_BON}
    colonnes = [definitions[c] for c in modele["colonnes"] if c in definitions]
    largeur_totale = sum(c[2] for c in colonnes) or 1
    utile = pdf.w - pdf.l_margin - pdf.r_margin
    largeurs = [c[2] * utile / largeur_totale for c in colonnes]
    pdf.set_font(police, "B", taille)
    pdf.set_fill_color(r, v, b)
    pdf.set_text_color(255, 255, 255)
    for c, l in zip(colonnes, largeurs):
        pdf.cell(l, 7, _latin(c[1]), 1, fill=True)
    pdf.ln()
    pdf.set_text_color(0, 0, 0)
    pdf.set_font(police, "", max(taille - 1, 6))
    for ligne in trier_lignes(cmd["lignes"], ordre or modele.get("tri")):
        for c, l in zip(colonnes, largeurs):
            texte = _latin(_cellule(ligne, c[0]))
            while len(texte) > 1 and pdf.get_string_width(texte) > l - 2:
                texte = texte[:-1]
            pdf.cell(l, 6, texte, 1, align="R" if c[0] in ("prix_unitaire", "montant_net", "quantite", "remise_pct") else "L")
        pdf.ln()
    pdf.set_font(police, "B", taille)
    pdf.cell(utile * 0.8, 8, "TOTAL", 1)
    pdf.cell(utile * 0.2, 8, f"{float(cmd['montant_total'] or 0):.2f} EUR".replace(".", ","), 1, align="R")
    pdf.ln(10)
    if modele.get("pied"):
        pdf.set_font(police, "", taille)
        pdf.multi_cell(0, taille * 0.5, _latin(modele["pied"]))
    return bytes(pdf.output())


def bon_xlsx(cmd: dict, modele: dict, ordre: Optional[str] = None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = str(cmd["numero"])[:30]
    ws.append([f"Bon de commande {cmd['numero']}"])
    ws["A1"].font = Font(bold=True, size=14)
    for libelle, valeur in champs_bon(cmd):
        ws.append([libelle, valeur])
    ws.append([])
    definitions = {c[0]: c for c in COLONNES_BON}
    colonnes = [definitions[c] for c in modele["colonnes"] if c in definitions]
    ws.append([c[1] for c in colonnes])
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)
    for ligne in trier_lignes(cmd["lignes"], ordre or modele.get("tri")):
        ws.append([float(ligne.get(c[0]) or 0) if c[0] in ("prix_unitaire", "montant_net", "remise_pct", "quantite")
                   else str(ligne.get(c[0]) or "") for c in colonnes])
    ws.append(["Total", float(cmd["montant_total"] or 0)])
    tampon = io.BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


def docx_simple(titre: str, paragraphes: list, tableau: Optional[list] = None) -> bytes:
    """Fichier Word minimal, ouvert aussi par LibreOffice : un titre, des paragraphes, un tableau."""
    def para(texte, gras=False):
        rpr = "<w:rPr><w:b/></w:rPr>" if gras else ""
        return f'<w:p><w:r>{rpr}<w:t xml:space="preserve">{escape(str(texte))}</w:t></w:r></w:p>'
    corps = [para(titre, True)] + [para(p) for p in paragraphes]
    if tableau:
        lignes = []
        for rang, rangee in enumerate(tableau):
            cellules = "".join(f"<w:tc><w:tcPr><w:tcW w:w=\"0\" w:type=\"auto\"/></w:tcPr>{para(c, rang == 0)}</w:tc>" for c in rangee)
            lignes.append(f"<w:tr>{cellules}</w:tr>")
        bordure = "".join(f'<w:{c} w:val="single" w:sz="4" w:space="0" w:color="888888"/>'
                          for c in ("top", "left", "bottom", "right", "insideH", "insideV"))
        corps.append(f"<w:tbl><w:tblPr><w:tblW w:w=\"5000\" w:type=\"pct\"/><w:tblBorders>{bordure}</w:tblBorders></w:tblPr>"
                     + "".join(lignes) + "</w:tbl>")
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                + "".join(corps) + "<w:p/></w:body></w:document>")
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                   'wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                   'officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", document)
    return tampon.getvalue()


def bon_docx(cmd: dict, modele: dict, ordre: Optional[str] = None) -> bytes:
    definitions = {c[0]: c for c in COLONNES_BON}
    colonnes = [definitions[c] for c in modele["colonnes"] if c in definitions]
    tableau = [[c[1] for c in colonnes]]
    for ligne in trier_lignes(cmd["lignes"], ordre or modele.get("tri")):
        tableau.append([_cellule(ligne, c[0]) for c in colonnes])
    avant = ([modele["entete"]] if modele.get("entete") else []) + [f"{a} : {b}" for a, b in champs_bon(cmd) if b]
    docx = docx_simple(f"Bon de commande {cmd['numero']}", avant, tableau)
    return docx


def courrier_relance(cur, fournisseur: str, lignes: list, message: str = "") -> tuple:
    """Objet et corps de la lettre : le texte vient des réglages, les titres de la commande."""
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='nom_bibliotheque'")
    r = cur.fetchone()
    nom_bib = r[0] if r and r[0] else "La bibliothèque"
    corps = ["Madame, Monsieur,", "", message.strip() if message.strip() else reglage(cur, "acq_relance_texte"), ""]
    par_commande: dict = {}
    for l in lignes:
        par_commande.setdefault(l["numero"], []).append(l)
    for numero, contenu in par_commande.items():
        corps.append(f"Commande {numero} du {_date_fr(contenu[0].get('date_commande'))} :")
        for l in contenu:
            auteur = f", {l['auteur']}" if l.get("auteur") else ""
            isbn = f", ISBN {l['isbn']}" if l.get("isbn") else ""
            corps.append(f"- {l['titre']}{auteur}{isbn} : {l['reste']} exemplaire(s) attendu(s)")
        corps.append("")
    corps += ["Avec nos remerciements,", nom_bib]
    return f"[{nom_bib}] Relance de commande", "\n".join(corps)


def texte_pdf(titre: str, corps: str, modele: dict) -> bytes:
    from fpdf import FPDF
    pdf = FPDF()
    pdf.add_page()
    police = modele["police"] if modele["police"] in POLICES else "helvetica"
    taille = max(8, min(int(modele.get("taille") or 10), 14))
    if modele.get("logo"):
        try:
            pdf.image(io.BytesIO(modele["logo"]), x=10, y=8, h=16)
            pdf.ln(18)
        except Exception:
            pass
    r, v, b = _rvb(modele.get("couleur"))
    pdf.set_text_color(r, v, b)
    pdf.set_font(police, "B", taille + 3)
    pdf.multi_cell(0, 8, _latin(titre), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.set_font(police, "", taille)
    pdf.ln(2)
    if modele.get("entete"):
        pdf.multi_cell(0, 5, _latin(modele["entete"]), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
    pdf.multi_cell(0, 5.5, _latin(corps), new_x="LMARGIN", new_y="NEXT")
    if modele.get("pied"):
        pdf.ln(4)
        pdf.multi_cell(0, 5, _latin(modele["pied"]), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
