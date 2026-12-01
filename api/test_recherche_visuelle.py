"""La recherche visuelle retrouve-t-elle vraiment une image ?

Ce test existe parce que la fonction a été livrée hors service sans que rien ne
le signale : le module encodait les images avec la tour texte de CLIP, qui les
refuse. La réindexation annonçait zéro image traitée, la recherche rendait zéro
résultat, et aucune erreur ne remontait.

Le test exerce les deux tours et l'index qui les relie, sur un jeu dessiné ici
même — aucune ressource extérieure, aucune base de données. Il vérifie que les
deux tours partagent un même espace : sinon les scores garderaient une allure
normale et le classement serait faux, ce qui ne se verrait pas.
"""
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw


def _carre(couleur, chemin):
    Image.new("RGB", (320, 320), couleur).save(chemin)
    return chemin


def _damier(chemin, pas=40):
    img = Image.new("RGB", (320, 320), "white")
    dessin = ImageDraw.Draw(img)
    for i in range(320 // pas):
        for j in range(320 // pas):
            if (i + j) % 2 == 0:
                dessin.rectangle([i * pas, j * pas, (i + 1) * pas, (j + 1) * pas],
                                 fill="black")
    img.save(chemin)
    return chemin


class TestRechercheVisuelle(unittest.TestCase):

    def test_une_image_se_retrouve_par_une_phrase_et_par_une_autre_image(self):
        from services import clip_search

        if not clip_search.is_available():
            self.skipTest("sentence-transformers absent de cet environnement")

        # Les deux tours sont distinctes : c'est la confusion entre elles qui
        # avait mis la fonction hors service.
        self.assertNotEqual(clip_search.IMAGE_MODEL_NAME,
                            clip_search.TEXT_MODEL_NAME)

        repertoire = Path(tempfile.mkdtemp(prefix="visuelle_"))
        index_origine = (clip_search.INDEX_DIR, clip_search.INDEX_PATH,
                         clip_search.ID_MAP_PATH)
        etat_origine = (clip_search._index, clip_search._id_map)
        try:
            clip_search.INDEX_DIR = repertoire / "index"
            clip_search.INDEX_PATH = clip_search.INDEX_DIR / "faiss.index"
            clip_search.ID_MAP_PATH = clip_search.INDEX_DIR / "id_map.json"
            clip_search.INDEX_DIR.mkdir(parents=True, exist_ok=True)
            clip_search._index = None
            clip_search._id_map = []

            rouge = _carre((220, 20, 20), repertoire / "rouge.png")
            damier = _damier(repertoire / "damier.png")

            clip_search.index_image(1, Path(rouge))
            clip_search.index_image(2, Path(damier))
            self.assertEqual(clip_search._index.ntotal, 2,
                             "les images n'ont pas été encodées")

            # Une phrase en français doit désigner la bonne image : c'est ce qui
            # exige que les deux tours visent le même espace.
            resultats = clip_search.search_by_text("une image entièrement rouge", k=2)
            self.assertTrue(resultats, "la recherche par le texte ne rend rien")
            self.assertEqual(resultats[0][0], 1)

            resultats = clip_search.search_by_text("un damier noir et blanc", k=2)
            self.assertEqual(resultats[0][0], 2)

            # Une image jamais indexée, proche de l'une des deux, doit retrouver
            # celle-ci et non l'autre.
            sonde = _damier(repertoire / "sonde.png", pas=20)
            resultats = clip_search.search_by_image(Path(sonde), k=2)
            self.assertTrue(resultats, "la recherche par l'image ne rend rien")
            self.assertEqual(resultats[0][0], 2)
            self.assertGreater(resultats[0][1], resultats[1][1])

            # Une réindexation complète repart d'un index vide : les images
            # retirées du catalogue ne doivent pas y survivre.
            class _CurseurVide:
                def execute(self, *_a, **_k): pass
                def fetchall(self): return []
                def close(self): pass

            class _ConnexionVide:
                def cursor(self, **_k): return _CurseurVide()

            bilan = clip_search.reindex_all(_ConnexionVide())
            self.assertEqual(bilan["indexed"], 0)
            self.assertEqual(clip_search._index.ntotal, 0,
                             "la réindexation complète a laissé des orphelins")
        finally:
            (clip_search.INDEX_DIR, clip_search.INDEX_PATH,
             clip_search.ID_MAP_PATH) = index_origine
            clip_search._index, clip_search._id_map = etat_origine
            shutil.rmtree(repertoire, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
