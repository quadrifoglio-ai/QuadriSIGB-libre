"""Routage des notices en lots de conversion d'après la localisation des exemplaires.

Le moteur de reprise ne doit connaître aucun plan de rangement particulier : les
préfixes de localisation et les lots qu'ils désignent vivent dans
`migration/config/routage_lots.json`. Ces tests vérifient le contrat qui compte
au moment d'une bascule : une notice finit toujours dans un lot nommé, jamais
dans un lot deviné, et une configuration manquante ne fait pas tomber la reprise.

Usage : docker exec quadrisigb-api python -m unittest test_routage_lots
"""
import json
import os
import tempfile
import unittest
from unittest import mock

from migration import config
from migration.pivot import NoticePivot, Zone, SousZone
from migration.sources import sierra_iso2709


def _notice_avec_localisations(*codes):
    """Notice portant un exemplaire par code de localisation, en 945 $l."""
    return NoticePivot(source_id="x", zones=[
        Zone(code="945", sous_zones=[SousZone(code="l", valeur=c)]) for c in codes
    ])


class ConfigurationTemporaire:
    """Substitue le répertoire de configuration le temps d'un test.

    Les accesseurs de `config` sont mémoïsés : le cache est vidé à l'entrée et à
    la sortie, sans quoi un test lirait la configuration d'un autre.
    """

    def __init__(self, contenu):
        self.contenu = contenu

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        if self.contenu is not None:
            chemin = os.path.join(self.tmp.name, "routage_lots.json")
            with open(chemin, "w", encoding="utf-8") as f:
                f.write(self.contenu)
        self.patch = mock.patch.object(config, "_DIR", self.tmp.name)
        self.patch.start()
        config.routage_lots.cache_clear()
        return self

    def __exit__(self, *exc):
        self.patch.stop()
        config.routage_lots.cache_clear()
        self.tmp.cleanup()
        return False


CONFIG_TYPE = json.dumps({
    "lot_par_defaut": 2,
    "libelle_lot_par_defaut": "lecture publique courante",
    "regles": [
        {"prefixe": "fb", "lot": 4, "libelle": "Fonds de conservation"},
        {"prefixe": "mg", "lot": 3, "libelle": "Magasins"},
    ],
}, ensure_ascii=False)


class TestRoutageDeclare(unittest.TestCase):
    """Ce que la configuration déclare est ce qui s'applique."""

    def test_un_prefixe_declare_route_vers_son_lot(self):
        with ConfigurationTemporaire(CONFIG_TYPE):
            self.assertEqual(config.lot_pour_localisations(["fbres"]), 4)
            self.assertEqual(config.lot_pour_localisations(["mgsm"]), 3)

    def test_la_casse_et_les_espaces_ne_changent_rien(self):
        with ConfigurationTemporaire(CONFIG_TYPE):
            self.assertEqual(config.lot_pour_localisations(["  FBres "]), 4)

    def test_la_premiere_regle_qui_correspond_gagne(self):
        # Une notice exemplarisée des deux côtés suit l'ordre du fichier.
        with ConfigurationTemporaire(CONFIG_TYPE):
            self.assertEqual(config.lot_pour_localisations(["mgsm", "fbres"]), 4)

    def test_l_ordre_du_fichier_est_bien_ce_qui_decide(self):
        inverse = json.dumps({
            "lot_par_defaut": 2,
            "regles": [{"prefixe": "mg", "lot": 3}, {"prefixe": "fb", "lot": 4}],
        })
        with ConfigurationTemporaire(inverse):
            self.assertEqual(config.lot_pour_localisations(["mgsm", "fbres"]), 3)

    def test_un_plan_de_rangement_tout_autre_est_respecte(self):
        # Le code ne connaît aucun préfixe en propre : un autre établissement,
        # d'autres codes, et le routage suit.
        autre = json.dumps({
            "lot_par_defaut": 7,
            "regles": [{"prefixe": "patri-", "lot": 1}, {"prefixe": "jeun", "lot": 5}],
        })
        with ConfigurationTemporaire(autre):
            self.assertEqual(config.lot_pour_localisations(["patri-res"]), 1)
            self.assertEqual(config.lot_pour_localisations(["jeunesse-bd"]), 5)
            self.assertEqual(config.lot_pour_localisations(["fbres"]), 7)


class TestLotDeRepli(unittest.TestCase):
    """Aucune notice ne se range au hasard, et rien ne lève."""

    def test_une_localisation_inconnue_part_dans_le_lot_de_repli(self):
        with ConfigurationTemporaire(CONFIG_TYPE):
            self.assertEqual(config.lot_pour_localisations(["zz-inconnu"]), 2)

    def test_une_notice_sans_localisation_part_dans_le_lot_de_repli(self):
        with ConfigurationTemporaire(CONFIG_TYPE):
            self.assertEqual(config.lot_pour_localisations([]), 2)
            self.assertEqual(config.lot_pour_localisations(None), 2)
            self.assertEqual(config.lot_pour_localisations(["", "   "]), 2)

    def test_configuration_absente_le_lot_de_repli_s_applique(self):
        # Cas normal : une source qui porte déjà son lot en 990 n'a pas de plan
        # de rangement à déclarer. Il ne doit rien se passer de spectaculaire.
        with ConfigurationTemporaire(None):
            self.assertEqual(config.routage_lots()["regles"], [])
            self.assertEqual(config.lot_pour_localisations(["fbres"]),
                             config.LOT_LECTURE_PUBLIQUE_COURANTE)

    def test_configuration_absente_le_lot_de_repli_est_nomme(self):
        with ConfigurationTemporaire(None):
            conf = config.routage_lots()
            self.assertEqual(conf["lot_par_defaut"], config.LOT_LECTURE_PUBLIQUE_COURANTE)
            self.assertEqual(conf["libelle_lot_par_defaut"], config.LIBELLE_LOT_PAR_DEFAUT)
            self.assertTrue(conf["libelle_lot_par_defaut"].strip())

    def test_configuration_illisible_signalee_mais_non_bloquante(self):
        with ConfigurationTemporaire("{ ceci n'est pas du JSON"):
            with self.assertLogs("migration.config", level="WARNING") as journal:
                lot = config.lot_pour_localisations(["fbres"])
            self.assertEqual(lot, config.LOT_LECTURE_PUBLIQUE_COURANTE)
            self.assertIn("routage_lots.json", "".join(journal.output))

    def test_une_regle_sans_prefixe_est_ignoree_sans_lever(self):
        bancale = json.dumps({"lot_par_defaut": 2,
                              "regles": [{"lot": 9}, {"prefixe": "  ", "lot": 8},
                                         {"prefixe": "mg", "lot": 3}]})
        with ConfigurationTemporaire(bancale):
            self.assertEqual(config.lot_pour_localisations(["mgsm"]), 3)
            self.assertEqual(config.lot_pour_localisations(["autre"]), 2)


class TestAdaptateurSierra(unittest.TestCase):
    """L'adaptateur lit bien la configuration, il ne décide de rien lui-même."""

    def test_la_notice_suit_la_configuration(self):
        with ConfigurationTemporaire(CONFIG_TYPE):
            self.assertEqual(
                sierra_iso2709._lot_from_localisations(_notice_avec_localisations("fbres")), 4)
            self.assertEqual(
                sierra_iso2709._lot_from_localisations(_notice_avec_localisations("mgl")), 3)
            self.assertEqual(
                sierra_iso2709._lot_from_localisations(_notice_avec_localisations("xy")), 2)

    def test_sans_configuration_la_notice_part_dans_le_lot_de_repli(self):
        with ConfigurationTemporaire(None):
            self.assertEqual(
                sierra_iso2709._lot_from_localisations(_notice_avec_localisations("fbres")),
                config.LOT_LECTURE_PUBLIQUE_COURANTE)

    def test_aucun_prefixe_n_est_ecrit_dans_l_adaptateur(self):
        # Garde-fou de non-régression : le plan de rangement ne doit jamais
        # revenir dans le code du moteur.
        import inspect
        source = inspect.getsource(sierra_iso2709._lot_from_localisations)
        for interdit in ('"fb"', "'fb'", '"mg"', "'mg'"):
            self.assertNotIn(interdit, source)


class TestConfigurationLivree(unittest.TestCase):
    """Le fichier livré avec le produit reste lisible et cohérent."""

    def test_le_fichier_livre_se_charge(self):
        config.routage_lots.cache_clear()
        try:
            conf = config.routage_lots()
            self.assertIsInstance(conf["lot_par_defaut"], int)
            self.assertTrue(conf["libelle_lot_par_defaut"].strip())
            for regle in conf["regles"]:
                self.assertTrue(str(regle["prefixe"]).strip())
                self.assertIsInstance(regle["lot"], int)
        finally:
            config.routage_lots.cache_clear()


if __name__ == "__main__":
    unittest.main()
