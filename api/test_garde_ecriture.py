"""Garde centrale des écritures : chaque route d'écriture refuse l'anonyme, sauf la liste.

Usage : docker exec quadrisigb-api python -m unittest test_garde_ecriture
"""
import re
import time
import unittest

from fastapi.testclient import TestClient

from jose import jwt

from auth import ALGORITHM, SECRET_KEY, TYPE_PONT_MODULE, create_token, creer_jeton_pont, est_jeton_agent
from garde_ecriture import ANONYMES, DROITS_ECRITURE, IDENTITE_SEULE, METHODES_ECRITURE, droit_ecriture_requis, droit_suffisant
from main import app

ECRITURES = {"post", "put", "patch", "delete"}


def routes_ecriture():
    for chemin, operations in app.openapi()["paths"].items():
        for methode in operations:
            if methode in ECRITURES:
                yield methode, re.sub(r"\{[^}]+\}", "1", chemin)


def routes_a_plat(routes=None):
    """Toutes les routes de l'application : `app.routes` garde les routeurs inclus en un seul bloc."""
    for route in (app.routes if routes is None else routes):
        if hasattr(route, "dependant") and hasattr(route, "methods"):
            yield route
        else:
            yield from routes_a_plat(getattr(getattr(route, "original_router", None), "routes", None) or [])


def _dependances(dependant):
    for sous in dependant.dependencies:
        yield getattr(sous.call, "__qualname__", "")
        yield from _dependances(sous)


def _identifie_un_agent(route) -> bool:
    return "get_current_user" in set(_dependances(route.dependant))


def _simple_identite(route) -> bool:
    noms = set(_dependances(route.dependant))
    return "get_current_user" in noms and not any("_check" in n or "require_" in n or "exiger" in n or "admin" in n.lower() for n in noms)


def _concret(chemin):
    return re.sub(r"\{[^}]+\}", "1", chemin)


def entete_de(**profil):
    return {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc", **profil})}


class GardeEcriture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)

    def test_recensement_non_vide(self):
        self.assertGreater(sum(1 for _ in routes_ecriture()), 400)

    def test_anonyme_refuse_partout_hors_liste(self):
        ouvertes = []
        for methode, chemin in routes_ecriture():
            if ANONYMES.match(chemin):
                continue
            if getattr(self.client, methode)(chemin).status_code != 401:
                ouvertes.append(f"{methode} {chemin}")
        self.assertEqual(ouvertes, [])

    def test_jeton_de_lecteur_refuse_sur_les_routes_d_agent(self):
        jeton = create_token({"sub": "1", "type": "patron"})
        entete = {"Authorization": f"Bearer {jeton}"}
        for appel in (self.client.post("/api/notices", headers=entete, json={}),
                      self.client.patch("/api/exemplaires/1/statut?statut=x", headers=entete),
                      self.client.get("/api/usagers", headers=entete)):
            self.assertEqual(appel.status_code, 401)

    def test_jeton_d_agent_franchit_la_garde_sans_rien_ecrire(self):
        jeton = create_token({"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})
        reponse = self.client.patch("/api/exemplaires/1/statut?statut=__invalide__",
                                    headers={"Authorization": f"Bearer {jeton}"})
        self.assertEqual(reponse.status_code, 400)

    def test_droits_de_module(self):
        agent = {"role": "agent", "permissions": {"circulation": True}}
        self.assertFalse(droit_suffisant("/api/notices/1", agent))
        self.assertFalse(droit_suffisant("/api/search/reindex", agent))
        self.assertTrue(droit_suffisant("/api/prets", agent))
        self.assertTrue(droit_suffisant("/api/notices/1",
                                        {"role": "agent", "permissions": {"catalogage": True}}))
        self.assertFalse(droit_suffisant("/api/search/reindex",
                                         {"role": "agent", "permissions": {"catalogage": True}}))


class DroitsDeModule(unittest.TestCase):
    """Une écriture à simple identité passe sous un droit, ou figure à la liste motivée."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)

    def test_toute_ecriture_est_classee(self):
        libres = []
        for route in routes_a_plat():
            if not route.path.startswith("/api/") or not _simple_identite(route) or not route.methods & METHODES_ECRITURE:
                continue
            chemin = _concret(route.path)
            if not droit_ecriture_requis(chemin)[0] and not any(m.match(chemin) for m, _ in IDENTITE_SEULE):
                libres.append(route.path)
        self.assertEqual(libres, [])

    def test_le_droit_ne_coupe_pas_une_route_qui_en_exige_un_autre(self):
        """Une route qui contrôle déjà un autre module ne doit pas exiger, en plus, celui de la table."""
        conflits = []
        for route in routes_a_plat():
            if not route.path.startswith("/api/") or not route.methods & METHODES_ECRITURE:
                continue
            trouve, droit = droit_ecriture_requis(_concret(route.path))
            if not trouve:
                continue
            modules = _modules_exiges(route.dependant)
            attendus = droit if isinstance(droit, tuple) else (droit,)
            if modules and droit is not None and not modules & set(attendus):
                conflits.append(f"{route.path} : {modules} contre {attendus}")
        self.assertEqual(conflits, [])

    def test_un_compte_sans_le_droit_est_refuse_famille_par_famille(self):
        for methode, chemin, module in (
            ("post", "/api/circulation/pret", "circulation"),
            ("post", "/api/transits/1/recevoir", "circulation"),
            ("post", "/api/reservations", "circulation"),
            ("post", "/api/acquisitions/commandes", "acquisitions"),
            ("post", "/api/poldoc/transferts", "acquisitions"),
            ("post", "/api/periodiques", "periodiques"),
            ("post", "/api/autorites", "catalogage"),
            ("put", "/api/exemplaires/1", "catalogage"),
            ("post", "/api/recolement/marquer", "catalogage"),
            ("post", "/api/materiel/items", "materiel"),
            ("post", "/api/planning/sync-agents", "planning"),
            ("post", "/api/exports-programmes", "parametres"),
        ):
            sans = getattr(self.client, methode)(chemin, headers=entete_de(role="user", permissions={"site_public": True}), json={})
            self.assertEqual(sans.status_code, 403, f"{chemin} sans droit : {sans.text}")
            avec = getattr(self.client, methode)(chemin, headers=entete_de(role="user", permissions={module: True}), json={})
            self.assertNotEqual(avec.status_code, 403, f"{chemin} avec {module} : {avec.text}")

    def test_les_paniers_servent_plusieurs_modules(self):
        for droits, attendu in (({"circulation": True}, True), ({"catalogage": True}, True), ({"site_public": True}, False)):
            self.assertEqual(droit_suffisant("/api/paniers", {"role": "user", "permissions": droits}, "POST"), attendu)
        self.assertFalse(droit_suffisant("/api/paniers/1/actions", {"role": "user", "permissions": {"circulation": True}}, "POST"))

    def test_la_lecture_reste_a_l_identite(self):
        self.assertTrue(droit_suffisant("/api/transits", {"role": "user", "permissions": {}}, "GET"))

    def test_liste_motivee_sans_doublon(self):
        for motif, raison in IDENTITE_SEULE:
            self.assertTrue(raison.strip(), motif.pattern)
        self.assertTrue(DROITS_ECRITURE)


class PontVersUnModule(unittest.TestCase):
    """Le cadre reçoit un jeton d'une minute : il ne vaut que pour le module qui le décode."""

    ROUTES = (("/api/action-culturelle/pont-gac", "action_culturelle"), ("/api/planning/pont", "planning"))

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)

    def test_le_droit_du_module_est_exige(self):
        for route, module in self.ROUTES:
            self.assertEqual(self.client.post(route).status_code, 401)
            self.assertEqual(self.client.post(route, headers=entete_de(role="user", permissions={"catalogage": True})).status_code, 403)
            self.assertEqual(self.client.post(route, headers=entete_de(role="user", permissions={module: True})).status_code, 200)

    def test_le_compte_de_demonstration_passe_le_pont(self):
        for route, _ in self.ROUTES:
            self.assertEqual(self.client.post(route, headers=entete_de(role="demo", permissions={})).status_code, 200)

    def test_charge_du_jeton(self):
        for route, _ in self.ROUTES:
            reponse = self.client.post(route, headers=entete_de(role="admin_general", permissions={}))
            self.assertEqual(reponse.status_code, 200, reponse.text)
            # Le module décode ainsi le jeton, avec la clé partagée.
            charge = jwt.decode(reponse.json()["jeton"], SECRET_KEY, algorithms=[ALGORITHM])
            self.assertEqual(set(charge), {"type", "login", "role", "nom", "prenom", "exp"})
            self.assertEqual(charge["type"], TYPE_PONT_MODULE)
            self.assertFalse(est_jeton_agent(charge))
            self.assertLessEqual(charge["exp"] - time.time(), 61)

    def test_le_jeton_expire_est_refuse_par_le_module(self):
        perime = jwt.encode({"type": TYPE_PONT_MODULE, "login": "banc", "exp": int(time.time()) - 1}, SECRET_KEY, algorithm=ALGORITHM)
        with self.assertRaises(Exception):
            jwt.decode(perime, SECRET_KEY, algorithms=[ALGORITHM])

    def test_le_jeton_court_n_ouvre_aucune_route_du_sigb(self):
        """Toutes les routes d'agent, une à une : la réponse attendue est 401, sans exception."""
        entete = {"Authorization": "Bearer " + creer_jeton_pont("banc", "admin_general", "Banc", "Essai")}
        ouvertes, jouees = [], 0
        for route in routes_a_plat():
            if not route.path.startswith("/api/") or not _identifie_un_agent(route):
                continue
            for methode in route.methods - {"HEAD", "OPTIONS"}:
                jouees += 1
                code = getattr(self.client, methode.lower())(_concret(route.path), headers=entete).status_code
                if code != 401:
                    ouvertes.append(f"{methode} {route.path} : {code}")
        self.assertGreater(jouees, 500)
        self.assertEqual(ouvertes, [])

    def test_le_jeton_court_n_ouvre_pas_le_compte_d_un_lecteur(self):
        entete = {"Authorization": "Bearer " + creer_jeton_pont("banc", "admin_general", "Banc", "Essai")}
        self.assertEqual(self.client.get("/api/public/mon-compte/historique", headers=entete).status_code, 401)


def _modules_exiges(dependant) -> set:
    modules = set()
    for sous in dependant.dependencies:
        fermeture = getattr(sous.call, "__closure__", None) or ()
        if "require_module_admin" in getattr(sous.call, "__qualname__", ""):
            modules |= {c.cell_contents for c in fermeture if isinstance(c.cell_contents, str)}
        modules |= _modules_exiges(sous)
    return modules


if __name__ == "__main__":
    unittest.main()
