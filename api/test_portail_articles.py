"""Articles du portail : circuit de validation par profils distincts, planification à l'heure,
filtres d'administration, documents hébergés, blocs programmés, habillage.

Le banc préfixe ses lignes BANCARTICLE et les retire.
Usage : python -m unittest test_portail_articles
"""
import io
import unittest
from datetime import timedelta

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from services.heure_locale import maintenant


def entete(login, role="user", **droits):
    return {"Authorization": "Bearer " + create_token(
        {"sub": "1", "login": login, "role": role, "permissions": droits})}


REDACTEUR = entete("bancarticle-redac", portail_redaction=True)
AUTRE_REDACTEUR = entete("bancarticle-redac2", portail_redaction=True)
VALIDEUR = entete("bancarticle-valid", portail_validation=True)
VALIDEUR2 = entete("bancarticle-valid2", portail_validation=True)
ADMIN_SITE = entete("bancarticle-site", site_public=True)
SANS_DROIT = entete("bancarticle-rien", catalogage=True)
A = "/api/admin/portail/articles"


class Articles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN "
                    "('articles_validation_active','articles_validation_nombre','articles_auteur_peut_valider','cms_documents_extensions','cms_documents_taille_max_mo')")
        cls.reglages = dict(cur.fetchall())
        cur.execute("INSERT INTO portail_article_categories (libelle) VALUES ('BANCARTICLE')")
        cls.categorie = cur.lastrowid
        cls.medias = []

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.reglages.items():
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        cur.execute("DELETE FROM portail_articles WHERE titre LIKE 'BANCARTICLE%'")
        cur.execute("DELETE FROM portail_article_categories WHERE libelle='BANCARTICLE'")
        cur.execute("DELETE FROM blocs_contenu WHERE slug='bancarticle'")
        cur.execute("DELETE FROM portail_habillages WHERE nom='BANCARTICLE'")
        for media in cls.medias:
            cur.execute("DELETE FROM media_library WHERE id=%s", (media,))
        cls.conn.close()

    def _regler(self, cle, valeur):
        self.conn.cursor().execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))

    def _creer(self, titre="BANCARTICLE essai", entetes=REDACTEUR, **champs):
        corps = {"titre": titre, "contenu": "<p>Texte</p>", "categorie_id": self.categorie,
                 "image_une_url": "/uploads/blocs/une.jpg", "image_une_alt": "Une image", **champs}
        reponse = self.client.post(A, headers=entetes, json=corps)
        self.assertEqual(reponse.status_code, 201, reponse.text)
        return reponse.json()

    def _statut_public(self, slug):
        return self.client.get(f"/api/public/articles/{slug}").status_code

    def test_1_circuit_par_profils_distincts(self):
        self._regler("articles_validation_active", "1")
        self._regler("articles_validation_nombre", "1")
        self._regler("articles_auteur_peut_valider", "0")
        self.assertEqual(self.client.post(A, headers=SANS_DROIT, json={"titre": "BANCARTICLE non"}).status_code, 403)
        article = self._creer()
        aid, slug = article["id"], article["slug"]
        self.assertEqual(self._statut_public(slug), 404, "un brouillon ne se lit pas")

        # Le rédacteur ne publie pas, l'administrateur du site non plus tant que le circuit est actif.
        self.assertEqual(self.client.post(f"{A}/{aid}/publier", headers=ADMIN_SITE, json={}).status_code, 403)
        self.assertEqual(self.client.post(f"{A}/{aid}/valider", headers=REDACTEUR, json={}).status_code, 403)
        self.assertEqual(self.client.post(f"{A}/{aid}/valider", headers=VALIDEUR, json={}).status_code, 400, "pas encore soumis")

        self.assertEqual(self.client.post(f"{A}/{aid}/soumettre", headers=REDACTEUR).status_code, 200)
        # En attente, seul le valideur corrige.
        corps = {"titre": "BANCARTICLE corrigé", "contenu": "<p>Corrigé</p>", "categorie_id": self.categorie,
                 "image_une_url": "/uploads/blocs/une.jpg", "image_une_alt": "Une image"}
        self.assertEqual(self.client.put(f"{A}/{aid}", headers=REDACTEUR, json=corps).status_code, 403)
        self.assertEqual(self.client.put(f"{A}/{aid}", headers=VALIDEUR, json=corps).status_code, 200)

        # Le refus exige un motif et rend la main à l'auteur.
        self.assertEqual(self.client.post(f"{A}/{aid}/refuser", headers=VALIDEUR, json={}).status_code, 400)
        refus = self.client.post(f"{A}/{aid}/refuser", headers=VALIDEUR, json={"commentaire": "À reprendre"})
        self.assertEqual(refus.json()["statut"], "refuse")
        self.assertEqual(self.client.put(f"{A}/{aid}", headers=REDACTEUR, json=corps).status_code, 200)
        self.assertEqual(self.client.put(f"{A}/{aid}", headers=AUTRE_REDACTEUR, json=corps).status_code, 403)
        self.client.post(f"{A}/{aid}/soumettre", headers=REDACTEUR)

        valide = self.client.post(f"{A}/{aid}/valider", headers=VALIDEUR, json={"commentaire": "Bon"})
        self.assertEqual(valide.json()["statut"], "publie", valide.text)
        lu = self.client.get(f"/api/public/articles/{slug}")
        self.assertEqual(lu.status_code, 200)
        self.assertEqual(lu.json()["contenu"], "<p>Corrigé</p>")
        self.assertEqual(lu.json()["image_une_url"], "/uploads/blocs/une.jpg")
        actions = [j["action"] for j in self.client.get(f"{A}/{aid}", headers=VALIDEUR).json()["journal"]]
        for attendue in ("creation", "soumission", "refus", "correction", "validation", "publication"):
            self.assertIn(attendue, actions)

    def test_2b_une_correction_annule_les_validations_deja_donnees(self):
        self._regler("articles_validation_nombre", "2")
        self.addCleanup(self._regler, "articles_validation_nombre", "1")
        article = self._creer(titre="BANCARTICLE corrigé")
        aid = article["id"]
        self.client.post(f"{A}/{aid}/soumettre", headers=REDACTEUR)
        self.assertEqual(self.client.post(f"{A}/{aid}/valider", headers=VALIDEUR, json={}).json()["statut"], "a_valider")
        corps = {"titre": "BANCARTICLE corrigé", "contenu": "<p>Autre texte</p>", "categorie_id": self.categorie,
                 "image_une_url": "/uploads/blocs/une.jpg", "image_une_alt": "Une image"}
        r = self.client.put(f"{A}/{aid}", headers=VALIDEUR2, json=corps)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.client.post(f"{A}/{aid}/valider", headers=VALIDEUR2, json={}).status_code, 403, "le correcteur ne se valide pas")
        self.assertEqual(self.client.post(f"{A}/{aid}/valider", headers=VALIDEUR, json={}).json()["statut"], "a_valider", "sa validation précédente ne compte plus")
        troisieme = entete("bancarticle-valid3", portail_validation=True)
        self.assertEqual(self.client.post(f"{A}/{aid}/valider", headers=troisieme, json={}).json()["statut"], "publie")

    def test_2_l_auteur_ne_valide_pas_lui_meme_et_plusieurs_valideurs(self):
        self._regler("articles_validation_nombre", "2")
        article = self._creer(titre="BANCARTICLE double", entetes=VALIDEUR)
        aid = article["id"]
        self.client.post(f"{A}/{aid}/soumettre", headers=VALIDEUR)
        self.assertEqual(self.client.post(f"{A}/{aid}/valider", headers=VALIDEUR, json={}).status_code, 403)
        premier = self.client.post(f"{A}/{aid}/valider", headers=VALIDEUR2, json={})
        self.assertEqual(premier.json()["statut"], "a_valider")
        self.assertEqual(self.client.post(f"{A}/{aid}/valider", headers=VALIDEUR2, json={}).status_code, 400)
        troisieme = entete("bancarticle-valid3", portail_validation=True)
        self.assertEqual(self.client.post(f"{A}/{aid}/valider", headers=troisieme, json={}).json()["statut"], "publie")
        self._regler("articles_validation_nombre", "1")

    def test_3_publication_planifiee_a_l_heure_pres_et_filtres(self):
        self._regler("articles_validation_active", "0")
        instant = maintenant(self.conn)
        futur = (instant + timedelta(minutes=50)).strftime("%Y-%m-%dT%H:%M")
        passe = (instant - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M")
        plan = self._creer(titre="BANCARTICLE planifié", entetes=ADMIN_SITE)
        self.client.post(f"{A}/{plan['id']}/publier", headers=ADMIN_SITE, json={"date_publication": futur})
        self.assertEqual(self._statut_public(plan["slug"]), 404, "paru avant son heure")
        parus = self.client.get("/api/public/articles", params={"categorie_id": self.categorie}).json()["articles"]
        self.assertNotIn(plan["id"], [a["id"] for a in parus])

        echu = self._creer(titre="BANCARTICLE échu", entetes=ADMIN_SITE)
        self.client.post(f"{A}/{echu['id']}/publier", headers=ADMIN_SITE, json={"date_publication": passe})
        self.assertEqual(self._statut_public(echu["slug"]), 200)

        brouillon = self._creer(titre="BANCARTICLE brouillon", entetes=ADMIN_SITE, page_slug="bancarticle-page")
        def ids(**params):
            reponse = self.client.get(A, headers=ADMIN_SITE, params=params)
            self.assertEqual(reponse.status_code, 200, reponse.text)
            return {a["id"] for a in reponse.json()["articles"]}
        self.assertIn(plan["id"], ids(statut="planifie"))
        self.assertNotIn(plan["id"], ids(statut="publie"))
        self.assertIn(echu["id"], ids(statut="publie"))
        self.assertIn(brouillon["id"], ids(statut="brouillon"))
        self.assertNotIn(brouillon["id"], ids(statut="publie"))
        self.assertEqual(ids(page_slug="bancarticle-page"), {brouillon["id"]})
        self.assertIn(plan["id"], ids(categorie_id=self.categorie))
        self.assertEqual(ids(categorie_id=999999), set())
        self._regler("articles_validation_active", "1")

    def test_4_documents_heberges(self):
        def depot(nom, contenu=b"donnees", entetes=ADMIN_SITE):
            return self.client.post("/api/admin/site-public/documents", headers=entetes,
                                    files={"file": (nom, io.BytesIO(contenu), "text/html")})
        accepte = depot("Compte rendu.pdf")
        self.assertEqual(accepte.status_code, 201, accepte.text)
        self.medias.append(accepte.json()["id"])
        self.assertEqual(accepte.json()["content_type"], "application/pdf", "le type déclaré par le client ne compte pas")
        self.assertEqual(self.client.get(accepte.json()["url"]).content, b"donnees")
        for interdit in ("piege.html", "piege.svg", "piege.js", "piege.xhtml", "piege.xml", "piege.php", "piege.rtf", "piege.PDF.exe", "piege.epub"):
            self.assertEqual(depot(interdit).status_code, 400, interdit)
        self.assertEqual(depot("sans_extension").status_code, 400)
        self.assertEqual(depot("a.pdf", entetes=SANS_DROIT).status_code, 403)
        self.assertEqual(self.client.post("/api/admin/site-public/documents",
                                          files={"file": ("a.pdf", io.BytesIO(b"x"))}).status_code, 401)
        # Un administrateur ne peut pas ouvrir un format actif par le réglage.
        self._regler("cms_documents_extensions", "pdf,html")
        self.assertEqual(depot("piege.html").status_code, 400)
        # Le réglage restreint aussi : un format sûr qu'il ne cite pas est refusé.
        self.assertEqual(depot("note.csv").status_code, 400)
        self._regler("cms_documents_extensions", self.reglages["cms_documents_extensions"])
        self._regler("cms_documents_taille_max_mo", "1")
        self.assertEqual(depot("gros.pdf", b"x" * (2 * 1024 * 1024)).status_code, 413)
        self._regler("cms_documents_taille_max_mo", self.reglages["cms_documents_taille_max_mo"])

    def test_41_documents_servis_sans_execution(self):
        def depot(nom):
            reponse = self.client.post("/api/admin/site-public/documents", headers=ADMIN_SITE,
                                       files={"file": (nom, io.BytesIO(b"<script>alert(1)</script>"), "text/html")})
            self.assertEqual(reponse.status_code, 201, reponse.text)
            self.medias.append(reponse.json()["id"])
            return reponse.json()["url"]
        for nom, attache in (("a.pdf", True), ("a.docx", True), ("a.txt", True), ("a.zip", True),
                             ("a.png", False), ("a.mp3", False), ("a.mp4", False)):
            lu = self.client.get(depot(nom))
            self.assertEqual(lu.status_code, 200, nom)
            self.assertEqual(lu.headers["x-content-type-options"], "nosniff", nom)
            self.assertEqual(lu.headers["content-security-policy"], "sandbox", nom)
            self.assertEqual("attachment" in lu.headers.get("content-disposition", ""), attache, nom)
            self.assertNotIn("text/html", lu.headers["content-type"], nom)
        # Une autre écriture de l'adresse ne contourne pas la protection.
        url = depot("b.pdf")
        for variante in (url.replace("/uploads/blocs/", "/uploads//blocs/"), url.replace("/uploads/blocs/", "/uploads/./blocs/")):
            lu = self.client.get(variante, follow_redirects=True)
            if lu.status_code == 200:
                self.assertEqual(lu.headers["content-security-policy"], "sandbox", variante)
                self.assertIn("attachment", lu.headers["content-disposition"], variante)

    def test_5_bloc_programme_a_l_heure(self):
        instant = maintenant(self.conn)
        admin = entete("bancarticle-admin", "admin_general")
        def bloc(**champs):
            corps = {"slug": "bancarticle", "type": "texte", "titre": "BANCARTICLE", "contenu": "x", "actif": True, "ordre": 0, **champs}
            reponse = self.client.post("/api/admin/site-public/blocs", headers=admin, json=corps)
            self.assertEqual(reponse.status_code, 201, reponse.text)
            return reponse.json()["id"]
        plus_tard, plus_tot = instant + timedelta(minutes=30), instant - timedelta(minutes=30)
        # La date du jour seule afficherait ce bloc : seule l'heure le retient.
        a_venir = bloc(date_debut=plus_tard.date().isoformat(), heure_debut=plus_tard.strftime("%H:%M"))
        ouvert = bloc(date_debut=plus_tot.date().isoformat(), heure_debut=plus_tot.strftime("%H:%M"))
        termine = bloc(date_fin=plus_tot.date().isoformat(), heure_fin=plus_tot.strftime("%H:%M"))
        toujours = bloc(masque_mobile=True)
        lus = {b["id"]: b for b in self.client.get("/api/public/blocs", params={"slug": "bancarticle"}).json()}
        self.assertIn(ouvert, lus)
        self.assertNotIn(a_venir, lus)
        self.assertNotIn(termine, lus)
        self.assertEqual(lus[toujours]["masque_mobile"], 1)

    def test_6_habillage_programme(self):
        instant = maintenant(self.conn)
        admin = entete("bancarticle-admin", "admin_general")
        adresse = "/api/admin/portail/referentiels/habillages"
        corps = {"nom": "BANCARTICLE", "couleur_primaire": "#123456", "banniere_url": "/uploads/blocs/noel.jpg", "actif": 1,
                 "date_debut": (instant + timedelta(days=1)).isoformat(), "date_fin": (instant + timedelta(days=2)).isoformat()}
        reponse = self.client.post(adresse, headers=admin, json=corps)
        self.assertEqual(reponse.status_code, 201, reponse.text)
        hid = reponse.json()["id"]
        self.assertNotEqual(self.client.get("/api/public/params").json().get("habillage_actif"), "BANCARTICLE")
        corps["date_debut"] = (instant - timedelta(hours=1)).isoformat()
        self.client.put(f"{adresse}/{hid}", headers=admin, json=corps)
        parametres = self.client.get("/api/public/params").json()
        self.assertEqual(parametres["habillage_actif"], "BANCARTICLE")
        self.assertEqual(parametres["couleur_primaire"], "#123456")
        self.assertEqual(parametres["banniere_url"], "/uploads/blocs/noel.jpg")
        self.assertEqual(self.client.delete(f"{adresse}/{hid}", headers=admin).status_code, 204)
        self.assertNotEqual(self.client.get("/api/public/params").json().get("habillage_actif"), "BANCARTICLE")

    def test_7_reglages_refusent_l_inconnu_et_chiffrent_les_secrets(self):
        admin = entete("bancarticle-admin", "admin_general")
        adresse = "/api/admin/portail/reglages"
        self.assertEqual(self.client.put(adresse, headers=admin, json={"secret_inconnu": "x"}).status_code, 400)
        self.assertEqual(self.client.get(adresse, headers=SANS_DROIT).status_code, 403)
        self.assertEqual(self.client.put(adresse, headers=admin, json={"css_personnalise": "</style><script>"}).status_code, 400)
        self.assertEqual(self.client.put(adresse, headers=admin, json={"apidae_cle_api": "BANCARTICLE-cle"}).status_code, 200)
        cur = self.conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='apidae_cle_api'")
        self.assertNotIn("BANCARTICLE-cle", cur.fetchone()[0], "le secret reste chiffré en base")
        self.assertNotIn("BANCARTICLE-cle", self.client.get(adresse, headers=admin).text)
        self.client.put(adresse, headers=admin, json={"apidae_cle_api": ""})


if __name__ == "__main__":
    unittest.main()
