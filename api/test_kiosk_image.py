"""Scripts de l'image des postes : syntaxe, service local du poste, assistant du proxy.

Cette épreuve ne construit pas l'image et ne démarre aucun poste. Elle contrôle ce qui se contrôle
sans machine : la lecture des scripts par l'interpréteur et le comportement des deux services Python.
Le dossier kiosk se monte sur /kiosk : docker run -v .../kiosk:/kiosk:ro
Usage : python -m unittest test_kiosk_image
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

RACINE = os.environ.get("KIOSK_RACINE", "/kiosk")
ORIGINE = "https://sigb.exemple.invalid"


def charger(chemin, nom):
    chargeur = importlib.machinery.SourceFileLoader(nom, os.path.join(RACINE, chemin))
    spec = importlib.util.spec_from_loader(nom, chargeur)
    module = importlib.util.module_from_spec(spec)
    chargeur.exec_module(module)
    return module


@unittest.skipUnless(os.path.isdir(RACINE), "dossier kiosk non monté")
class Scripts(unittest.TestCase):
    def test_syntaxe_des_scripts_shell(self):
        for chemin in ("image/build-image.sh", "image/fichiers/usr/local/bin/kiosk-session",
                       "image/fichiers/usr/local/bin/kiosk-partition",
                       "pxe/installer-serveur-pxe.sh", "proxy/maj-listes.sh", "test-vm.sh"):
            resultat = subprocess.run(["bash", "-n", os.path.join(RACINE, chemin)], capture_output=True, text=True)
            self.assertEqual(resultat.returncode, 0, f"{chemin} : {resultat.stderr}")

    def test_garde_fous_du_constructeur(self):
        script = os.path.join(RACINE, "image/build-image.sh")
        self.assertEqual(subprocess.run(["bash", script], capture_output=True).returncode, 2)
        self.assertEqual(subprocess.run(["bash", script, "--serveur", "ftp://x"], capture_output=True).returncode, 2)
        self.assertEqual(subprocess.run(["bash", os.path.join(RACINE, "proxy/maj-listes.sh"), "../x"],
                                        capture_output=True, env={**os.environ, "DOSSIER": tempfile.mkdtemp()}).returncode, 2)

    def test_l_image_commune_ne_porte_aucun_secret(self):
        with open(os.path.join(RACINE, "image/build-image.sh"), encoding="utf-8") as f:
            contenu = f.read()
        self.assertNotIn("KIOSK_CLE", contenu)
        self.assertNotIn("--cle", contenu)
        self.assertEqual(subprocess.run(["bash", os.path.join(RACINE, "image/build-image.sh"), "--serveur", "https://x", "--cle", "y"],
                                        capture_output=True).returncode, 2)

    def test_politique_chromium_lisible(self):
        with open(os.path.join(RACINE, "image/fichiers/etc/chromium/policies/managed/quadrikiosk.json"), encoding="utf-8") as f:
            politique = json.load(f)
        self.assertEqual(politique["ProxyMode"], "direct")   # build-image.sh remplace cette valeur exacte
        self.assertIn("file://*", politique["URLBlocklist"])

    def test_modele_du_demarrage_reseau(self):
        with open(os.path.join(RACINE, "pxe/pxelinux.modele"), encoding="utf-8") as f:
            contenu = f.read()
        self.assertIn("boot=live fetch=http://@IP@/kiosk/filesystem.squashfs", contenu)


@unittest.skipUnless(os.path.isdir(RACINE), "dossier kiosk non monté")
class ServiceLocal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = charger("image/fichiers/usr/local/bin/kiosk-launcher", "kiosk_launcher")
        cls.appels = []
        cls.module.Service.actions = {
            "lancer_bureautique": lambda application: cls.appels.append(application),
            "lancer_internet": lambda accueil: cls.appels.append(accueil),
            "fin_de_session": lambda: cls.appels.append("fin"),
        }
        cls.dossier = tempfile.mkdtemp()
        cls.module.Service.chemin_secret = os.path.join(cls.dossier, "poste.secret")
        cls.module.ecrire_secret("cle-du-banc", cls.module.Service.chemin_secret)
        cls.serveur = cls.module.fabriquer_serveur({"KIOSK_SERVER": ORIGINE + "/"}, port=0)
        cls.port = cls.serveur.server_address[1]
        threading.Thread(target=cls.serveur.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.serveur.shutdown()
        shutil.rmtree(cls.dossier)

    def _appel(self, chemin, methode="GET", origine=ORIGINE, corps=None):
        en_tetes = {"Origin": origine} if origine else {}
        requete = urllib.request.Request(f"http://127.0.0.1:{self.port}{chemin}", method=methode, headers=en_tetes, data=corps)
        try:
            with urllib.request.urlopen(requete, timeout=5) as reponse:
                return reponse.status, reponse.read(), reponse.headers
        except urllib.error.HTTPError as erreur:
            return erreur.code, erreur.read(), erreur.headers

    def test_une_page_tierce_ne_lit_pas_la_cle(self):
        for origine in ("https://site-malveillant.invalid", None, "null", ORIGINE + ".invalid"):
            code, corps, en_tetes = self._appel("/config", origine=origine)
            self.assertEqual(code, 403, origine)
            self.assertNotIn(b"cle-du-banc", corps)
            self.assertIsNone(en_tetes.get("Access-Control-Allow-Origin"))

    def test_une_page_tierce_ne_lance_rien(self):
        avant = list(self.appels)
        self.assertEqual(self._appel("/lancer/writer", "POST", "https://site-malveillant.invalid")[0], 403)
        self.assertEqual(self._appel("/fin-session", "POST", None)[0], 403)
        self.assertEqual(self.appels, avant)

    def test_l_ecran_de_session_obtient_ce_qu_il_lui_faut(self):
        code, corps, en_tetes = self._appel("/config")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(corps), {"cle": "cle-du-banc"})
        self.assertEqual(en_tetes["Access-Control-Allow-Origin"], ORIGINE)
        self.assertEqual(self._appel("/config", "OPTIONS")[2]["Access-Control-Allow-Private-Network"], "true")
        for chemin, attendu in (("/lancer/writer", "writer"), ("/lancer/calc", "calc"), ("/lancer/impress", "impress"),
                                ("/lancer/internet", ORIGINE + "//"), ("/fin-session", "fin")):
            self.assertEqual(self._appel(chemin, "POST")[0], 200, chemin)
            self.assertEqual(self.appels[-1], attendu)
        self.assertEqual(self._appel("/lancer/rm", "POST")[0], 404)

    def test_le_poste_garde_le_secret_recu_a_l_enrolement(self):
        chemin = self.module.Service.chemin_secret
        try:
            self.assertEqual(self._appel("/secret", "POST", "https://site-malveillant.invalid", json.dumps({"cle": "volee"}).encode())[0], 403)
            self.assertEqual(self.module.lire_secret(chemin), "cle-du-banc")
            for mauvais in (b"pas du json", b'{"autre": 1}', b'{"cle": 12}', b'{"cle": "  "}', b"x" * 600):
                self.assertEqual(self._appel("/secret", "POST", corps=mauvais)[0], 400, mauvais)
            code, corps, _ = self._appel("/secret", "POST", corps=json.dumps({"cle": "secret-neuf"}).encode())
            self.assertEqual(code, 200)
            self.assertFalse(json.loads(corps)["conserve"])   # le dossier du banc n'est pas la partition du poste
            self.assertEqual(json.loads(self._appel("/config")[1]), {"cle": "secret-neuf"})
            self.assertEqual(os.stat(chemin).st_mode & 0o777, 0o600)
            os.remove(chemin)
            self.assertEqual(json.loads(self._appel("/config")[1]), {"cle": ""})   # poste à enrôler
        finally:
            self.module.ecrire_secret("cle-du-banc", chemin)


@unittest.skipUnless(os.path.isdir(RACINE), "dossier kiosk non monté")
class FiltreDuProxy(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.mkdtemp()
        os.makedirs(f"{self.dossier}/adult")
        with open(f"{self.dossier}/adult/domains", "w", encoding="utf-8") as f:
            f.write("interdit.example\n")
        self.module = charger("proxy/kiosk-acl-profil", "kiosk_acl")
        self.postes = [
            {"adresse_ip": "10.0.0.1", "categories": ["adult"], "catalogue_seul": False},
            {"adresse_ip": "10.0.0.2", "categories": [], "catalogue_seul": False},
            {"adresse_ip": "10.0.0.3", "categories": [], "catalogue_seul": True},
            {"adresse_ip": "10.0.0.4", "categories": ["absente"], "catalogue_seul": False},
        ]
        self.filtre = self.module.Filtre(lambda: self.postes, self.dossier, "sigb.exemple.invalid")

    def tearDown(self):
        shutil.rmtree(self.dossier)

    def test_decisions(self):
        f = self.filtre
        self.assertFalse(f.autorise("10.0.0.1", "interdit.example"))
        self.assertFalse(f.autorise("10.0.0.1", "www.INTERDIT.example."))
        self.assertTrue(f.autorise("10.0.0.1", "pasinterdit.example"))
        self.assertTrue(f.autorise("10.0.0.2", "interdit.example"))
        self.assertTrue(f.autorise("10.0.0.3", "sigb.exemple.invalid"))
        self.assertFalse(f.autorise("10.0.0.3", "autre.example"))
        self.assertFalse(f.autorise("10.9.9.9", "autre.example"))   # poste non déclaré
        self.assertTrue(f.autorise("10.0.0.4", "autre.example"))

    def test_sigb_muet_la_derniere_configuration_tient(self):
        self.assertFalse(self.filtre.autorise("10.0.0.1", "interdit.example"))
        def panne():
            raise OSError("injoignable")
        self.filtre.charger_postes = panne
        self.filtre.lu_a = 0
        self.assertFalse(self.filtre.autorise("10.0.0.1", "interdit.example"))
        self.assertTrue(self.filtre.autorise("10.0.0.1", "autre.example"))


if __name__ == "__main__":
    unittest.main()
