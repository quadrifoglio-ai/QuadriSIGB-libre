"""Formats d'export complémentaires : tableur (.xlsx) et XML.

Pourquoi écrire le tableur à la main plutôt que d'ajouter une bibliothèque.
Un classeur Office est une archive zip contenant quelques documents XML, et
c'est tout ce dont un export tabulaire a besoin : une feuille, une ligne
d'en-tête en gras, des nombres écrits comme des nombres. Le format est produit
ici avec la bibliothèque standard, ce qui évite d'ajouter une dépendance à
l'image pour vingt lignes de balisage, et retire une pièce à surveiller dans la
veille de sécurité.

Le point qui compte pour l'usage : une valeur numérique sort en nombre et non
en texte. C'est la différence entre un fichier sur lequel le service peut faire
une somme immédiatement et un fichier qu'il faut d'abord reconvertir colonne
par colonne — le reproche le plus courant fait aux exports CSV ouverts dans un
tableur.

Le XML, lui, sert aux reprises et aux chaînes de traitement : une racine, un
élément par ligne, une balise par colonne dont le nom est dérivé de la clé
technique et non du libellé affiché, pour qu'il reste stable si le libellé
change.
"""

import io
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal
from xml.sax.saxutils import escape, quoteattr

# ══════════════════════════════════════════════════════════════════════════════
# Tableur (.xlsx)
# ══════════════════════════════════════════════════════════════════════════════

TYPE_MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TYPE_MIME_XML = "application/xml; charset=utf-8"

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""

_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

_WORKBOOK_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

# Deux polices, deux formats : le style 1 (gras) sert à la seule ligne de titres.
_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""

# Caractères que la norme XML 1.0 interdit dans un document : ils arrivent
# parfois d'un import ancien et rendraient le classeur illisible par Excel.
_CARACTERES_INTERDITS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _colonne(index: int) -> str:
    """Référence de colonne du tableur : 0 -> A, 26 -> AA."""
    lettres = ""
    index += 1
    while index:
        index, reste = divmod(index - 1, 26)
        lettres = chr(65 + reste) + lettres
    return lettres


def _texte(valeur) -> str:
    if valeur is None:
        return ""
    if isinstance(valeur, (date, datetime)):
        return valeur.isoformat()
    return _CARACTERES_INTERDITS.sub("", str(valeur))


def _est_nombre(valeur) -> bool:
    """Un booléen est un entier en Python : il ne doit pas sortir en 0/1."""
    return isinstance(valeur, (int, float, Decimal)) and not isinstance(valeur, bool)


def _cellule(reference: str, valeur, style: int = 0) -> str:
    attribut_style = f' s="{style}"' if style else ""
    if _est_nombre(valeur):
        return f'<c r="{reference}"{attribut_style}><v>{valeur}</v></c>'
    contenu = _texte(valeur)
    if not contenu:
        return f'<c r="{reference}"{attribut_style}/>'
    # Chaînes écrites en ligne : cela évite la table des chaînes partagées,
    # dont la tenue serait la seule complexité réelle du format.
    return (f'<c r="{reference}"{attribut_style} t="inlineStr">'
            f"<is><t xml:space=\"preserve\">{escape(contenu)}</t></is></c>")


def construire_xlsx(colonnes: list, lignes: list, titres=None, nom_feuille: str = "Export") -> bytes:
    """Classeur d'une feuille : une ligne de titres en gras, puis les données.

    colonnes : clés à lire dans chaque ligne, dans l'ordre voulu.
    lignes   : dictionnaires (ou séquences alignées sur `colonnes`).
    titres   : libellés affichés ; à défaut, les clés servent de titres.
    """
    titres = list(titres) if titres else list(colonnes)
    morceaux = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
        "<row r=\"1\">"
        + "".join(_cellule(f"{_colonne(i)}1", t, style=1) for i, t in enumerate(titres))
        + "</row>",
    ]
    for numero, ligne in enumerate(lignes, start=2):
        cellules = []
        for i, cle in enumerate(colonnes):
            valeur = ligne.get(cle) if isinstance(ligne, dict) else (
                ligne[i] if i < len(ligne) else None)
            cellules.append(_cellule(f"{_colonne(i)}{numero}", valeur))
        morceaux.append(f'<row r="{numero}">' + "".join(cellules) + "</row>")
    morceaux.append("</sheetData></worksheet>")
    feuille = "".join(morceaux)

    classeur = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets><sheet name={quoteattr(_nom_feuille_valide(nom_feuille))} sheetId=\"1\" r:id=\"rId1\"/></sheets>"
        "</workbook>"
    )

    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _RELS)
        archive.writestr("xl/workbook.xml", classeur)
        archive.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS)
        archive.writestr("xl/styles.xml", _STYLES)
        archive.writestr("xl/worksheets/sheet1.xml", feuille)
    return tampon.getvalue()


def _nom_feuille_valide(nom: str) -> str:
    """Le tableur refuse cinq caractères et plus de trente-et-un signes."""
    propre = re.sub(r"[\[\]:*?/\\]", " ", nom or "Export").strip() or "Export"
    return propre[:31]


# ══════════════════════════════════════════════════════════════════════════════
# XML
# ══════════════════════════════════════════════════════════════════════════════

def _nom_balise(cle: str) -> str:
    """Nom d'élément valide dérivé d'une clé technique.

    Les clés du logiciel sont déjà des identifiants simples ; la conversion
    couvre les cas venus des zones UNIMARC ajoutées à la main, du type
    « zone_330 », et les rares clés commençant par un chiffre.
    """
    propre = re.sub(r"[^0-9A-Za-z_.-]", "_", str(cle or "valeur"))
    if not propre or not (propre[0].isalpha() or propre[0] == "_"):
        propre = "c_" + propre
    return propre


def construire_xml(colonnes: list, lignes: list, racine: str = "export",
                   element: str = "ligne", titres=None, meta: dict = None) -> bytes:
    """Document XML : une racine, un élément par ligne, une balise par colonne.

    Le libellé affiché est porté en attribut sur la ligne de description, jamais
    comme nom de balise : renommer une colonne dans l'interface ne doit pas
    casser une chaîne de traitement qui lit ce fichier.
    """
    titres = list(titres) if titres else list(colonnes)
    morceaux = ['<?xml version="1.0" encoding="UTF-8"?>', f"<{_nom_balise(racine)}>"]

    entetes = "".join(
        f'<colonne cle={quoteattr(_nom_balise(cle))} libelle={quoteattr(str(titre))}/>'
        for cle, titre in zip(colonnes, titres)
    )
    attributs = "".join(f" {_nom_balise(k)}={quoteattr(str(v))}" for k, v in (meta or {}).items())
    morceaux.append(f"<colonnes{attributs}>{entetes}</colonnes>")

    nom_element = _nom_balise(element)
    morceaux.append("<lignes>")
    for ligne in lignes:
        champs = []
        for i, cle in enumerate(colonnes):
            valeur = ligne.get(cle) if isinstance(ligne, dict) else (
                ligne[i] if i < len(ligne) else None)
            balise = _nom_balise(cle)
            contenu = _texte(valeur)
            champs.append(f"<{balise}>{escape(contenu)}</{balise}>" if contenu
                          else f"<{balise}/>")
        morceaux.append(f"<{nom_element}>" + "".join(champs) + f"</{nom_element}>")
    morceaux.append("</lignes>")
    morceaux.append(f"</{_nom_balise(racine)}>")
    return "".join(morceaux).encode("utf-8")
