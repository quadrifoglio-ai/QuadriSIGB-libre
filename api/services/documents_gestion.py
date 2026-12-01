"""Documents de gestion : mise en forme réglable, sortie PDF, Word et OpenDocument.

Un document se décrit une seule fois, par un titre et une suite de blocs : paragraphe,
tableau, image, saut de page. Les trois sorties lisent la même description et la même
mise en forme : police, taille, couleur, en-tête, pied de page et logo.

Word et OpenDocument sont des archives zip de quelques fichiers XML, écrites ici avec
la bibliothèque standard, à la manière du tableur de `formats_export`.
"""
from __future__ import annotations

import io
import re
import zipfile
from typing import Optional
from xml.sax.saxutils import escape

from fastapi import HTTPException

from services import acquisitions_suite as suite

# Types de document et leur libellé d'écran. La relance et le bon de commande gardent
# leur production propre dans le module des acquisitions, avec le même modèle.
TYPES_DOCUMENT = {
    "bon_commande": "Bon de commande",
    "relance": "Lettre de relance au fournisseur",
    "rappel": "Lettre de rappel au lecteur",
    "mise_a_disposition": "Avis de mise à disposition",
    "etiquette_cote": "Étiquette de cote",
    "statistiques": "Statistiques",
    "fermetures": "Fermetures",
    "invitation": "Invitation à une animation",
    "nouveautes": "Liste de nouveautés",
    "bibliographie": "Bibliographie",
}
TYPES_ACQUISITIONS = {"bon_commande", "relance"}
FORMATS = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "odt": "application/vnd.oasis.opendocument.text",
}
# Noms des polices dans une suite bureautique : ceux du PDF n'y existent pas tous.
_POLICE_BUREAUTIQUE = {"helvetica": "Arial", "times": "Times New Roman", "courier": "Courier New"}


class Paragraphe:
    def __init__(self, texte: str, gras: bool = False):
        self.texte, self.gras = str(texte if texte is not None else ""), gras


class Tableau:
    def __init__(self, titres: list, lignes: list):
        self.titres = [str(t) for t in titres]
        self.lignes = [["" if c is None else str(c) for c in l] for l in lignes]


class Image:
    def __init__(self, contenu: bytes, largeur_mm: float = 160, hauteur_mm: float = 70):
        self.contenu, self.largeur_mm, self.hauteur_mm = contenu, largeur_mm, hauteur_mm


class Saut:
    pass


def lire_modele(cur, type_document: str, site_id: Optional[int] = None) -> dict:
    """Modèle de la bibliothèque, à défaut celui du réseau.

    Les lettres aux lecteurs reprennent, tant qu'aucun modèle n'existe, la police, la
    taille et l'en-tête réglés dans l'écran des notifications.
    """
    modele = suite.lire_modele(cur, type_document, site_id)
    cur.execute("SELECT 1 FROM acq_modeles_document WHERE type_document=%s AND (site_id=%s OR site_id IS NULL) LIMIT 1",
                (type_document, site_id or 0))
    existe = cur.fetchone() is not None
    if not existe:
        modele["taille"] = 11
    if not existe and type_document in ("rappel", "mise_a_disposition"):
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('courrier_police','courrier_taille','courrier_entete')")
        reglages = dict(cur.fetchall())
        if reglages.get("courrier_police"):
            modele["police"] = reglages["courrier_police"].lower()
        if str(reglages.get("courrier_taille") or "").isdigit():
            modele["taille"] = int(reglages["courrier_taille"])
        modele["entete"] = reglages.get("courrier_entete") or ""
    if modele.get("police") not in suite.POLICES:
        modele["police"] = "helvetica"
    return modele


def graphique_barres(libelles: list, valeurs: list, couleur: str = "#0F2A3D") -> Optional[bytes]:
    """Histogramme en PNG, posé tel quel dans les trois sorties."""
    from PIL import Image as PILImage, ImageDraw
    paires = [(str(l), float(v or 0)) for l, v in zip(libelles, valeurs)][:20]
    if not paires or max(v for _, v in paires) <= 0:
        return None
    largeur, hauteur, marge = 1200, 520, 60
    image = PILImage.new("RGB", (largeur, hauteur), "white")
    dessin = ImageDraw.Draw(image)
    maximum = max(v for _, v in paires)
    pas = (largeur - 2 * marge) / len(paires)
    base = hauteur - marge
    teinte = suite._rvb(couleur)
    for rang, (libelle, valeur) in enumerate(paires):
        x0 = marge + rang * pas + pas * 0.12
        x1 = marge + (rang + 1) * pas - pas * 0.12
        y0 = base - (hauteur - 2 * marge - 20) * valeur / maximum
        dessin.rectangle([x0, y0, x1, base], fill=teinte)
        dessin.text((x0, y0 - 14), f"{valeur:g}", fill="black")
        dessin.text((x0, base + 8), libelle[:int(pas / 7) or 1], fill="black")
    dessin.line([marge, base, largeur - marge, base], fill="black", width=2)
    sortie = io.BytesIO()
    image.save(sortie, "PNG")
    return sortie.getvalue()


# ── PDF ──────────────────────────────────────────────────────────────────────

def _pdf(titre: str, blocs: list, modele: dict) -> bytes:
    from fpdf import FPDF
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    police = modele["police"]
    taille = max(6, min(int(modele.get("taille") or 11), 14))
    teinte = suite._rvb(modele.get("couleur"))
    utile = None

    def entete():
        if modele.get("logo"):
            try:
                pdf.image(io.BytesIO(modele["logo"]), x=10, y=8, h=16)
                pdf.set_y(26)
            except Exception:
                pass
        if modele.get("entete"):
            pdf.set_font(police, "", taille)
            pdf.multi_cell(0, taille * 0.5, suite._latin(modele["entete"]), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)

    pdf.add_page()
    entete()
    utile = pdf.w - pdf.l_margin - pdf.r_margin
    if titre:
        pdf.set_text_color(*teinte)
        pdf.set_font(police, "B", min(taille + 4, 18))
        pdf.multi_cell(0, 8, suite._latin(titre), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.ln(2)
    for bloc in blocs:
        if isinstance(bloc, Saut):
            pdf.add_page()
            entete()
        elif isinstance(bloc, Paragraphe):
            pdf.set_font(police, "B" if bloc.gras else "", taille)
            pdf.multi_cell(0, taille * 0.55, suite._latin(bloc.texte) or " ", new_x="LMARGIN", new_y="NEXT")
        elif isinstance(bloc, Image):
            pdf.ln(2)
            pdf.image(io.BytesIO(bloc.contenu), w=min(bloc.largeur_mm, utile), h=bloc.hauteur_mm)
            pdf.ln(2)
        elif isinstance(bloc, Tableau) and bloc.titres:
            largeur = utile / len(bloc.titres)
            pdf.set_font(police, "B", taille)
            pdf.set_fill_color(*teinte)
            pdf.set_text_color(255, 255, 255)
            for t in bloc.titres:
                pdf.cell(largeur, 7, _coupe(pdf, suite._latin(t), largeur), 1, fill=True)
            pdf.ln()
            pdf.set_text_color(0, 0, 0)
            pdf.set_font(police, "", max(taille - 1, 6))
            for ligne in bloc.lignes:
                for c in ligne:
                    pdf.cell(largeur, 6, _coupe(pdf, suite._latin(c), largeur), 1)
                pdf.ln()
            pdf.ln(2)
    if modele.get("pied"):
        pdf.ln(4)
        pdf.set_font(police, "", max(taille - 1, 6))
        pdf.multi_cell(0, taille * 0.5, suite._latin(modele["pied"]), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def _coupe(pdf, texte: str, largeur: float) -> str:
    while len(texte) > 1 and pdf.get_string_width(texte) > largeur - 2:
        texte = texte[:-1]
    return texte


# ── Images communes aux suites bureautiques ──────────────────────────────────

def _ext_image(contenu: bytes) -> tuple:
    return ("jpeg", "image/jpeg") if contenu[:3] == b"\xff\xd8\xff" else ("png", "image/png")


def _taille_logo(contenu: bytes, hauteur_mm: float = 16) -> tuple:
    from PIL import Image as PILImage
    try:
        with PILImage.open(io.BytesIO(contenu)) as i:
            return hauteur_mm * i.width / max(i.height, 1), hauteur_mm
    except Exception:
        return hauteur_mm * 2, hauteur_mm


def _xml(texte: str) -> str:
    # Les caractères de contrôle rendent un document XML illisible : un champ saisi ne doit pas le casser.
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", texte))


# ── Word ─────────────────────────────────────────────────────────────────────

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
_EMU = 36000


def _docx(titre: str, blocs: list, modele: dict) -> bytes:
    police = _POLICE_BUREAUTIQUE.get(modele["police"], "Arial")
    taille = int(modele.get("taille") or 11) * 2
    couleur = (modele.get("couleur") or "#0F2A3D").lstrip("#")
    medias: list = []

    def run(texte, gras=False, teinte=None, corps=None):
        props = f'<w:rFonts w:ascii="{police}" w:hAnsi="{police}" w:cs="{police}"/>' + ("<w:b/>" if gras else "") \
            + (f'<w:color w:val="{teinte}"/>' if teinte else "") + f'<w:sz w:val="{corps or taille}"/>'
        morceaux = _xml(texte).split("\n")
        contenu = '<w:br/>'.join(f'<w:t xml:space="preserve">{m}</w:t>' for m in morceaux)
        return f"<w:r><w:rPr>{props}</w:rPr>{contenu}</w:r>"

    def para(texte, **k):
        return f"<w:p>{run(texte, **k)}</w:p>"

    def image(contenu, l_mm, h_mm):
        medias.append(contenu)
        rang = len(medias)
        ext, _ = _ext_image(contenu)
        cx, cy = int(l_mm * _EMU), int(h_mm * _EMU)
        return (f'<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" distT="0" distB="0" distL="0" distR="0">'
                f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{rang}" name="Image {rang}"/>'
                f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="{rang}" name="image{rang}.{ext}"/><pic:cNvPicPr/></pic:nvPicPr>'
                f'<pic:blipFill><a:blip r:embed="rIdImg{rang}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
                f'</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')

    def tete():
        sortie = []
        if modele.get("logo"):
            sortie.append(image(modele["logo"], *_taille_logo(modele["logo"])))
        if modele.get("entete"):
            sortie.append(para(modele["entete"]))
        return sortie

    corps = tete()
    if titre:
        corps.append(para(titre, gras=True, teinte=couleur, corps=taille + 8))
    bordure = ''.join(f'<w:{c} w:val="single" w:sz="4" w:space="0" w:color="999999"/>' for c in ("top", "left", "bottom", "right", "insideH", "insideV"))
    for bloc in blocs:
        if isinstance(bloc, Saut):
            corps.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
            corps += tete()
        elif isinstance(bloc, Paragraphe):
            corps.append(para(bloc.texte, gras=bloc.gras))
        elif isinstance(bloc, Image):
            corps.append(image(bloc.contenu, bloc.largeur_mm, bloc.hauteur_mm))
        elif isinstance(bloc, Tableau) and bloc.titres:
            lignes = [f'<w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{bordure}</w:tblBorders></w:tblPr>']
            lignes.append("<w:tr>" + "".join(
                f'<w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="{couleur}"/></w:tcPr><w:p>{run(t, gras=True, teinte="FFFFFF")}</w:p></w:tc>'
                for t in bloc.titres) + "</w:tr>")
            for ligne in bloc.lignes:
                lignes.append("<w:tr>" + "".join(f"<w:tc><w:p>{run(c)}</w:p></w:tc>" for c in ligne) + "</w:tr>")
            corps.append("<w:tbl>" + "".join(lignes) + "</w:tbl><w:p/>")
    if modele.get("pied"):
        corps.append(para(modele["pied"]))
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {_W} {_R}><w:body>'
                + "".join(corps) + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>')
    types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/>'
             '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
    racine = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
              '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    liens = "".join(f'<Relationship Id="rIdImg{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
                    f'Target="media/image{i + 1}.{_ext_image(c)[0]}"/>' for i, c in enumerate(medias))
    rels = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{liens}</Relationships>'
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", racine)
        z.writestr("word/document.xml", document)
        z.writestr("word/_rels/document.xml.rels", rels)
        for i, c in enumerate(medias):
            z.writestr(f"word/media/image{i + 1}.{_ext_image(c)[0]}", c)
    return tampon.getvalue()


# ── OpenDocument ─────────────────────────────────────────────────────────────

_ODF_NS = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
           'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
           'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
           'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" xmlns:xlink="http://www.w3.org/1999/xlink" office:version="1.2"')


def _odt(titre: str, blocs: list, modele: dict) -> bytes:
    police = _POLICE_BUREAUTIQUE.get(modele["police"], "Arial")
    taille = int(modele.get("taille") or 11)
    couleur = modele.get("couleur") or "#0F2A3D"
    medias: list = []

    def texte_odf(t):
        return "<text:line-break/>".join(_xml(x) for x in t.split("\n"))

    def para(t, style="Corps"):
        return f'<text:p text:style-name="{style}">{texte_odf(t)}</text:p>'

    def image(contenu, l_mm, h_mm):
        medias.append(contenu)
        nom = f"Pictures/image{len(medias)}.{_ext_image(contenu)[0]}"
        return (f'<text:p text:style-name="Corps"><draw:frame draw:name="Image{len(medias)}" text:anchor-type="as-char" svg:width="{l_mm:.1f}mm" svg:height="{h_mm:.1f}mm">'
                f'<draw:image xlink:href="{nom}" xlink:type="simple" xlink:show="embed" xlink:actuate="onLoad"/></draw:frame></text:p>')

    def tete():
        sortie = []
        if modele.get("logo"):
            sortie.append(image(modele["logo"], *_taille_logo(modele["logo"])))
        if modele.get("entete"):
            sortie.append(para(modele["entete"]))
        return sortie

    corps = tete()
    if titre:
        corps.append(para(titre, "Titre"))
    rang_tableau = 0
    for bloc in blocs:
        if isinstance(bloc, Saut):
            corps.append('<text:p text:style-name="Saut"/>')
            corps += tete()
        elif isinstance(bloc, Paragraphe):
            corps.append(para(bloc.texte, "Gras" if bloc.gras else "Corps"))
        elif isinstance(bloc, Image):
            corps.append(image(bloc.contenu, bloc.largeur_mm, bloc.hauteur_mm))
        elif isinstance(bloc, Tableau) and bloc.titres:
            rang_tableau += 1
            lignes = [f'<table:table table:name="Tableau{rang_tableau}">',
                      f'<table:table-column table:number-columns-repeated="{len(bloc.titres)}"/>', "<table:table-row>"]
            lignes += [f'<table:table-cell table:style-name="CelluleTitre" office:value-type="string">{para(t, "TitreCellule")}</table:table-cell>' for t in bloc.titres]
            lignes.append("</table:table-row>")
            for ligne in bloc.lignes:
                lignes.append("<table:table-row>" + "".join(
                    f'<table:table-cell table:style-name="Cellule" office:value-type="string">{para(c)}</table:table-cell>' for c in ligne) + "</table:table-row>")
            lignes.append("</table:table>")
            corps.append("".join(lignes))
    if modele.get("pied"):
        corps.append(para(modele["pied"]))
    proprietes = f'fo:font-size="{taille}pt" style:font-name="{police}" fo:font-family="\'{police}\'"'
    styles = (
        f'<style:style style:name="Corps" style:family="paragraph"><style:text-properties {proprietes}/></style:style>'
        f'<style:style style:name="Gras" style:family="paragraph"><style:text-properties {proprietes} fo:font-weight="bold"/></style:style>'
        f'<style:style style:name="Titre" style:family="paragraph"><style:text-properties fo:font-size="{taille + 4}pt" style:font-name="{police}" fo:font-family="\'{police}\'" fo:font-weight="bold" fo:color="{couleur}"/></style:style>'
        f'<style:style style:name="TitreCellule" style:family="paragraph"><style:text-properties {proprietes} fo:font-weight="bold" fo:color="#ffffff"/></style:style>'
        '<style:style style:name="Saut" style:family="paragraph"><style:paragraph-properties fo:break-before="page"/></style:style>'
        f'<style:style style:name="CelluleTitre" style:family="table-cell"><style:table-cell-properties fo:background-color="{couleur}" fo:border="0.05pt solid #999999" fo:padding="1mm"/></style:style>'
        '<style:style style:name="Cellule" style:family="table-cell"><style:table-cell-properties fo:border="0.05pt solid #999999" fo:padding="1mm"/></style:style>')
    contenu = (f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {_ODF_NS}>'
               f'<office:font-face-decls><style:font-face style:name="{police}" svg:font-family="\'{police}\'"/></office:font-face-decls>'
               f'<office:automatic-styles>{styles}</office:automatic-styles>'
               f'<office:body><office:text>{"".join(corps)}</office:text></office:body></office:document-content>')
    entrees = "".join(f'<manifest:file-entry manifest:full-path="Pictures/image{i + 1}.{_ext_image(c)[0]}" manifest:media-type="{_ext_image(c)[1]}"/>' for i, c in enumerate(medias))
    manifeste = ('<?xml version="1.0" encoding="UTF-8"?><manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
                 f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{FORMATS["odt"]}"/>'
                 f'<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>{entrees}</manifest:manifest>')
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("mimetype"), FORMATS["odt"], zipfile.ZIP_STORED)
        z.writestr("content.xml", contenu)
        z.writestr("META-INF/manifest.xml", manifeste)
        for i, c in enumerate(medias):
            z.writestr(f"Pictures/image{i + 1}.{_ext_image(c)[0]}", c)
    return tampon.getvalue()


def produire(format_sortie: str, titre: str, blocs: list, modele: dict) -> bytes:
    if format_sortie not in FORMATS:
        raise HTTPException(400, f"Format inconnu : {format_sortie}")
    return {"pdf": _pdf, "docx": _docx, "odt": _odt}[format_sortie](titre, blocs, modele)


def lettres(lignes: list, modele: dict, format_sortie: str, nom_etablissement: str = "") -> bytes:
    """Une lettre par page : destinataire, puis corps. Le type de la première lettre fixe le modèle."""
    blocs: list = []
    for rang, l in enumerate(lignes):
        if rang:
            blocs.append(Saut())
        adresse = [(l.get("destinataire_nom") or "").strip(), l.get("adresse") or "",
                   f"{l.get('code_postal') or ''} {l.get('ville') or ''}".strip()]
        blocs += [Paragraphe(x) for x in adresse if x] + [Paragraphe("")]
        blocs += [Paragraphe(x) for x in (l.get("corps") or "").splitlines()]
    if not modele.get("entete"):
        modele = {**modele, "entete": nom_etablissement}
    return produire(format_sortie, "", blocs, modele)


def type_de_lettre(type_notification: str) -> str:
    """Type de modèle d'un courrier : l'avis de mise à disposition, sinon la lettre de rappel."""
    return "mise_a_disposition" if "reservation" in (type_notification or "") or "dispo" in (type_notification or "") else "rappel"
