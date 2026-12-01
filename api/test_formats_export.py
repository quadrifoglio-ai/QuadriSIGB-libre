"""Formats d'export complémentaires : tableur (.xlsx) et XML (sans base).

Le classeur est relu par un analyseur zip et XML plutôt que par une
bibliothèque de tableur : le test vérifie la structure réellement produite, y
compris le point qui justifie le format — un nombre reste un nombre.

Usage : docker exec quadrisigb-api python -m unittest test_formats_export
"""
import io
import unittest
import zipfile
from decimal import Decimal

from defusedxml import ElementTree as ET

from services.formats_export import (construire_xlsx, construire_xml,
                                     TYPE_MIME_XLSX, _colonne, _nom_balise)

ESPACE = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

COLONNES = ["titre", "nb_prets", "montant", "zone_330"]
TITRES = ["Titre", "Nombre de prêts", "Montant (€)", "Zone 330"]
LIGNES = [
    {"titre": "L'été & l'hiver", "nb_prets": 12, "montant": Decimal("19.90"), "zone_330": "Résumé <ici>"},
    {"titre": None, "nb_prets": 0, "montant": 3.5, "zone_330": ""},
]


def _feuille(classeur: bytes):
    with zipfile.ZipFile(io.BytesIO(classeur)) as archive:
        return archive, ET.fromstring(archive.read("xl/worksheets/sheet1.xml").decode())


class TestColonnes(unittest.TestCase):
    def test_references_de_colonnes(self):
        self.assertEqual(_colonne(0), "A")
        self.assertEqual(_colonne(25), "Z")
        self.assertEqual(_colonne(26), "AA")
        self.assertEqual(_colonne(51), "AZ")


class TestClasseur(unittest.TestCase):
    def test_archive_complete(self):
        with zipfile.ZipFile(io.BytesIO(construire_xlsx(COLONNES, LIGNES, titres=TITRES))) as archive:
            noms = set(archive.namelist())
        for attendu in ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
                        "xl/_rels/workbook.xml.rels", "xl/styles.xml",
                        "xl/worksheets/sheet1.xml"):
            self.assertIn(attendu, noms)

    def test_ligne_de_titres_puis_donnees(self):
        _archive, feuille = _feuille(construire_xlsx(COLONNES, LIGNES, titres=TITRES))
        lignes = feuille.findall(f".//{ESPACE}row")
        self.assertEqual(len(lignes), 3)
        premiere = lignes[0].findall(f"{ESPACE}c")
        self.assertEqual(premiere[0].attrib.get("s"), "1")   # titres en gras
        self.assertEqual(premiere[0].find(f".//{ESPACE}t").text, "Titre")

    def test_un_nombre_reste_un_nombre(self):
        """Raison d'être du format à côté du CSV : les sommes marchent."""
        _archive, feuille = _feuille(construire_xlsx(COLONNES, LIGNES, titres=TITRES))
        seconde = feuille.findall(f".//{ESPACE}row")[1].findall(f"{ESPACE}c")
        cellule_nombre = seconde[1]
        self.assertNotIn("t", cellule_nombre.attrib)
        self.assertEqual(cellule_nombre.find(f"{ESPACE}v").text, "12")
        cellule_texte = seconde[0]
        self.assertEqual(cellule_texte.attrib.get("t"), "inlineStr")

    def test_valeur_zero_ecrite_et_non_omise(self):
        _archive, feuille = _feuille(construire_xlsx(COLONNES, LIGNES, titres=TITRES))
        troisieme = feuille.findall(f".//{ESPACE}row")[2].findall(f"{ESPACE}c")
        self.assertEqual(troisieme[1].find(f"{ESPACE}v").text, "0")

    def test_booleen_non_traite_comme_un_nombre(self):
        _archive, feuille = _feuille(construire_xlsx(["ok"], [{"ok": True}]))
        cellule = feuille.findall(f".//{ESPACE}row")[1].find(f"{ESPACE}c")
        self.assertEqual(cellule.attrib.get("t"), "inlineStr")
        self.assertEqual(cellule.find(f".//{ESPACE}t").text, "True")

    def test_caracteres_speciaux_echappes(self):
        _archive, feuille = _feuille(construire_xlsx(COLONNES, LIGNES, titres=TITRES))
        textes = [t.text for t in feuille.iter(f"{ESPACE}t")]
        self.assertIn("L'été & l'hiver", textes)
        self.assertIn("Résumé <ici>", textes)

    def test_caractere_de_controle_retire(self):
        classeur = construire_xlsx(["c"], [{"c": "avant\x00apres"}])
        _archive, feuille = _feuille(classeur)
        self.assertEqual([t.text for t in feuille.iter(f"{ESPACE}t")][-1], "avantapres")

    def test_nom_de_feuille_assaini(self):
        classeur = construire_xlsx(["c"], [], nom_feuille="Prêts / retours [2027] " + "x" * 40)
        with zipfile.ZipFile(io.BytesIO(classeur)) as archive:
            workbook = archive.read("xl/workbook.xml").decode()
        nom = workbook.split('name="')[1].split('"')[0]
        self.assertLessEqual(len(nom), 31)
        for interdit in "[]:*?/\\":
            self.assertNotIn(interdit, nom)

    def test_type_mime(self):
        self.assertTrue(TYPE_MIME_XLSX.endswith("spreadsheetml.sheet"))


class TestXml(unittest.TestCase):
    def test_document_bien_forme(self):
        contenu = construire_xml(COLONNES, LIGNES, racine="export_notices",
                                 element="notice", titres=TITRES,
                                 meta={"mesure": "prets", "nb_lignes": 2})
        racine = ET.fromstring(contenu.decode())
        self.assertEqual(racine.tag, "export_notices")
        self.assertEqual(racine.find("colonnes").attrib["mesure"], "prets")
        colonnes = racine.findall("colonnes/colonne")
        self.assertEqual([c.attrib["cle"] for c in colonnes], COLONNES)
        self.assertEqual(colonnes[1].attrib["libelle"], "Nombre de prêts")
        notices = racine.findall("lignes/notice")
        self.assertEqual(len(notices), 2)
        self.assertEqual(notices[0].find("titre").text, "L'été & l'hiver")
        self.assertEqual(notices[0].find("zone_330").text, "Résumé <ici>")
        self.assertIsNone(notices[1].find("titre").text)

    def test_nom_de_balise_derive_de_la_cle(self):
        self.assertEqual(_nom_balise("zone_330"), "zone_330")
        self.assertEqual(_nom_balise("Montant (€)"), "Montant____")
        self.assertEqual(_nom_balise("2024"), "c_2024")

    def test_le_libelle_ne_devient_jamais_un_nom_de_balise(self):
        contenu = construire_xml(["nb_prets"], [{"nb_prets": 3}], titres=["Nombre de prêts"])
        racine = ET.fromstring(contenu.decode())
        self.assertIsNotNone(racine.find("lignes/ligne/nb_prets"))


class TestRoutes(unittest.TestCase):
    def test_formats_servis_par_le_moteur_tabulaire(self):
        from routers.export_router import FORMATS_TABULAIRES
        self.assertEqual(set(FORMATS_TABULAIRES), {"csv", "xlsx", "xml", "pdf"})

    def test_routes_statistiques(self):
        from routers.stats_router import router
        chemins = {r.path for r in router.routes}
        self.assertIn("/api/stats/query/xlsx", chemins)
        self.assertIn("/api/stats/query/xml", chemins)
        self.assertIn("/api/stats/query/csv", chemins)

    def test_export_programme_suit_le_format_du_modele(self):
        import inspect
        from services import export_runner
        source = inspect.getsource(export_runner.construire_fichier)
        self.assertIn("xlsx", source)
        self.assertIn("xml", source)
        # La fonction historique reste appelable par les intégrations existantes.
        self.assertEqual(len(inspect.signature(export_runner.construire_csv).parameters), 2)


if __name__ == "__main__":
    unittest.main()
