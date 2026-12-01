"""Tests des profils nommés d'habilitation.

Sans base. Ce qui est vérifié ici est ce qu'on regarde en revue annuelle des
droits : l'écart entre ce qu'un profil accorde et ce qu'un compte porte, et
l'état réel d'un compte lorsque trois colonnes différentes peuvent le fermer.

Usage :
    python -m unittest test_habilitations.py
"""

import unittest
from datetime import date, datetime, timedelta

from services import habilitations as H

MODULES = ["catalogage", "circulation", "usagers", "periodiques", "parametres"]

MAINTENANT = datetime(2027, 3, 15, 10, 0)


def profil(role="user", **modules):
    return {"role": role, "permissions": {m: True for m in modules if modules[m]},
            "sites_access": []}


def compte(role="user", actif=1, permissions=None, sites=None,
           expiration=None, verrou=None):
    return {"role": role, "actif": actif, "permissions": permissions or {},
            "sites_access": sites if sites is not None else [],
            "date_expiration_acces": expiration, "verrou_jusqu_a": verrou}


class TestNormalisation(unittest.TestCase):

    def test_tous_les_modules_connus_sont_presents(self):
        self.assertEqual(set(H.normaliser_permissions({}, MODULES)), set(MODULES))

    def test_un_module_absent_vaut_droit_refuse(self):
        self.assertFalse(H.normaliser_permissions({"catalogage": True}, MODULES)["usagers"])

    def test_un_module_inconnu_est_ignore(self):
        r = H.normaliser_permissions({"module_disparu": True}, MODULES)
        self.assertNotIn("module_disparu", r)

    def test_une_valeur_non_dictionnaire_ne_fait_pas_echouer(self):
        self.assertEqual(set(H.normaliser_permissions(None, MODULES)), set(MODULES))
        self.assertEqual(set(H.normaliser_permissions("cassé", MODULES)), set(MODULES))

    def test_les_sites_sont_tries_et_dedoublonnes(self):
        self.assertEqual(H.normaliser_sites([3, 1, 3, "2"]), [1, 2, 3])

    def test_une_liste_vide_vaut_tous_les_sites(self):
        self.assertEqual(H.normaliser_sites([]), [])
        self.assertEqual(H.normaliser_sites(None), [])


class TestEcartAuProfil(unittest.TestCase):

    PROFIL = profil(role="user", catalogage=True, circulation=True)

    def test_un_compte_aligne_est_conforme(self):
        c = compte(permissions={"catalogage": True, "circulation": True})
        e = H.ecart_au_profil(self.PROFIL, c, MODULES)
        self.assertTrue(e["conforme"])
        self.assertEqual(e["nb_ecarts"], 0)

    def test_un_module_ouvert_en_plus_est_un_ecart(self):
        c = compte(permissions={"catalogage": True, "circulation": True, "parametres": True})
        e = H.ecart_au_profil(self.PROFIL, c, MODULES)
        self.assertFalse(e["conforme"])
        self.assertEqual(e["modules"],
                         [{"module": "parametres", "attendu": False, "constate": True}])

    def test_un_module_retire_est_un_ecart(self):
        c = compte(permissions={"catalogage": True})
        e = H.ecart_au_profil(self.PROFIL, c, MODULES)
        self.assertEqual(e["modules"],
                         [{"module": "circulation", "attendu": True, "constate": False}])

    def test_un_role_different_est_un_ecart(self):
        c = compte(role="admin_general",
                   permissions={"catalogage": True, "circulation": True})
        e = H.ecart_au_profil(self.PROFIL, c, MODULES)
        self.assertEqual(e["role"], {"attendu": "user", "constate": "admin_general"})
        self.assertEqual(e["nb_ecarts"], 1)

    def test_un_perimetre_de_sites_different_est_un_ecart(self):
        c = compte(permissions={"catalogage": True, "circulation": True}, sites=[2, 5])
        e = H.ecart_au_profil(self.PROFIL, c, MODULES)
        self.assertEqual(e["sites"], {"attendu": [], "constate": [2, 5]})

    def test_l_ordre_des_sites_ne_cree_pas_d_ecart(self):
        p = {**self.PROFIL, "sites_access": [5, 2]}
        c = compte(permissions={"catalogage": True, "circulation": True}, sites=[2, 5])
        self.assertTrue(H.ecart_au_profil(p, c, MODULES)["conforme"])

    def test_les_ecarts_se_comptent_tous_ensemble(self):
        c = compte(role="demo", permissions={"parametres": True}, sites=[1])
        e = H.ecart_au_profil(self.PROFIL, c, MODULES)
        self.assertEqual(e["nb_ecarts"], 5)  # rôle, sites, 3 modules

    def test_un_profil_absent_ne_fait_pas_echouer(self):
        e = H.ecart_au_profil(None, compte(), MODULES)
        self.assertTrue(e["conforme"])


class TestStatutDuCompte(unittest.TestCase):

    def test_un_compte_ordinaire_est_actif(self):
        self.assertEqual(H.statut_compte(compte(), MAINTENANT), "actif")

    def test_un_compte_desactive_passe_avant_tout_le_reste(self):
        c = compte(actif=0, expiration=date(2020, 1, 1),
                   verrou=MAINTENANT + timedelta(hours=1))
        self.assertEqual(H.statut_compte(c, MAINTENANT), "inactif")

    def test_une_date_de_fin_d_acces_depassee_ferme_le_compte(self):
        self.assertEqual(H.statut_compte(compte(expiration=date(2027, 3, 14)), MAINTENANT),
                         "acces_expire")

    def test_une_date_de_fin_d_acces_du_jour_laisse_le_compte_ouvert(self):
        self.assertEqual(H.statut_compte(compte(expiration=date(2027, 3, 15)), MAINTENANT),
                         "actif")

    def test_un_verrou_en_cours_est_signale(self):
        c = compte(verrou=MAINTENANT + timedelta(minutes=5))
        self.assertEqual(H.statut_compte(c, MAINTENANT), "verrouille")

    def test_un_verrou_expire_ne_compte_plus(self):
        c = compte(verrou=MAINTENANT - timedelta(minutes=5))
        self.assertEqual(H.statut_compte(c, MAINTENANT), "actif")

    def test_les_quatre_etats_sont_documentes(self):
        self.assertEqual(set(H.STATUTS),
                         {"inactif", "acces_expire", "verrouille", "actif"})


class TestRepartitionParRole(unittest.TestCase):

    def test_le_total_et_les_comptes_ouverts_sortent_ensemble(self):
        comptes = [compte(role="user"), compte(role="user", actif=0),
                   compte(role="admin_general")]
        r = {l["role"]: l for l in H.repartition_par_role(comptes)}
        self.assertEqual(r["user"], {"role": "user", "total": 2, "actifs": 1})
        self.assertEqual(r["admin_general"]["actifs"], 1)

    def test_un_role_sans_titulaire_reste_dans_le_tableau(self):
        r = {l["role"]: l for l in H.repartition_par_role([])}
        self.assertEqual(r["demo"], {"role": "demo", "total": 0, "actifs": 0})

    def test_un_role_inattendu_apparait_quand_meme(self):
        r = {l["role"]: l for l in H.repartition_par_role([compte(role="ancien_role")])}
        self.assertEqual(r["ancien_role"]["total"], 1)


class TestDerniereAction(unittest.TestCase):

    def test_le_plus_recent_l_emporte(self):
        a, b = datetime(2027, 1, 1), datetime(2027, 2, 1)
        self.assertEqual(H.derniere_action(a, b), b)

    def test_les_absences_sont_ignorees(self):
        a = datetime(2027, 1, 1)
        self.assertEqual(H.derniere_action(None, a, None), a)

    def test_aucune_trace_ne_rend_rien(self):
        self.assertIsNone(H.derniere_action(None, None))


if __name__ == "__main__":
    unittest.main()
