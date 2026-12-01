"""Tests de la lecture ONIX-PL — vocabulaire, cas partiels, accès simultanés.

Sans base : la lecture d'un fichier de licence est une fonction pure, et c'est
là que se prennent les décisions qui comptent. Un usage inconnu doit remonter
avec son libellé d'origine, un fichier abîmé doit produire un rapport, et le
nombre d'accès simultanés doit se lire quelle que soit la façon dont le
fournisseur l'a écrit.

Usage :
    python -m unittest test_onixpl.py
"""

import unittest

from services import onixpl


ENTETE = ('<?xml version="1.0" encoding="UTF-8"?>\n'
          '<ONIXPublicationsLicenseMessage xmlns="http://www.editeur.org/onix-pl/1.0">')
PIED = "</ONIXPublicationsLicenseMessage>"


def message(corps: str) -> str:
    return f"{ENTETE}<PublicationsLicenseExpression><LicenseDetail>" \
           f"{corps}</LicenseDetail></PublicationsLicenseExpression>{PIED}"


LICENCE_COMPLETE = message("""
  <Description>Abonnement revues de sciences humaines</Description>
  <LicenseIdentifier>
    <LicenseIDType>onixPL:Proprietary</LicenseIDType>
    <IDValue>CTR-2027-114</IDValue>
  </LicenseIdentifier>
  <TimePoint>
    <TimePointRole>onixPL:LicenseStartDate</TimePointRole>
    <Date>20270101</Date>
  </TimePoint>
  <TimePoint>
    <TimePointRole>onixPL:LicenseEndDate</TimePointRole>
    <Date>20271231</Date>
  </TimePoint>
  <UsageTerms>
    <Usage>
      <UsageType>onixPL:Print</UsageType>
      <UsageStatus>onixPL:Permitted</UsageStatus>
      <User><UserRelatedAgentRole>onixPL:AuthorizedUser</UserRelatedAgentRole></User>
    </Usage>
    <Usage>
      <UsageType>onixPL:IncludeInCoursePack</UsageType>
      <UsageStatus>onixPL:Prohibited</UsageStatus>
    </Usage>
    <Usage>
      <UsageType>onixPL:TextAndDataMine</UsageType>
      <UsageStatus>onixPL:SilentUninterpreted</UsageStatus>
      <UsageCondition><ConditionText>À négocier avec l'éditeur</ConditionText></UsageCondition>
    </Usage>
  </UsageTerms>
  <SupplyTerms>
    <SupplyTerm>
      <SupplyTermType>onixPL:ConcurrentUsers</SupplyTermType>
      <SupplyTermStatus>onixPL:Permitted</SupplyTermStatus>
      <Quantity>
        <QuantityType>onixPL:NumberOfConcurrentUsers</QuantityType>
        <Value>25</Value>
      </Quantity>
    </SupplyTerm>
  </SupplyTerms>
""")


class TestLectureNominale(unittest.TestCase):

    def setUp(self):
        self.lu = onixpl.lire(LICENCE_COMPLETE, nom_fichier="licence.xml")

    def test_le_fichier_est_lisible(self):
        self.assertTrue(self.lu["lisible"])
        self.assertEqual(self.lu["message"], "")

    def test_l_identite_de_la_licence_est_reprise(self):
        licence = self.lu["licence"]
        self.assertEqual(licence["nom"], "Abonnement revues de sciences humaines")
        self.assertEqual(licence["reference"], "CTR-2027-114")
        self.assertEqual(licence["date_debut"], "2027-01-01")
        self.assertEqual(licence["date_fin"], "2027-12-31")

    def test_les_usages_sont_traduits(self):
        libelles = {t["usage_code"]: t["usage_libelle"] for t in self.lu["termes"]}
        self.assertEqual(libelles["Print"], "Imprimer")
        self.assertEqual(libelles["IncludeInCoursePack"], "Inclure dans un recueil de cours")

    def test_les_statuts_sont_normalises(self):
        statuts = {t["usage_code"]: t["statut"] for t in self.lu["termes"]}
        self.assertEqual(statuts["Print"], "permis")
        self.assertEqual(statuts["IncludeInCoursePack"], "interdit")
        # Le silence du contrat n'est ni une permission ni une interdiction.
        self.assertEqual(statuts["TextAndDataMine"], "silence")

    def test_les_sections_distinguent_usages_et_fourniture(self):
        sections = {t["usage_code"]: t["section"] for t in self.lu["termes"]}
        self.assertEqual(sections["Print"], "usage")
        self.assertEqual(sections["ConcurrentUsers"], "fourniture")

    def test_la_condition_du_contrat_est_conservee(self):
        terme = [t for t in self.lu["termes"] if t["usage_code"] == "TextAndDataMine"][0]
        self.assertIn("négocier", terme["condition_texte"])

    def test_l_utilisateur_vise_est_conserve(self):
        terme = [t for t in self.lu["termes"] if t["usage_code"] == "Print"][0]
        self.assertIn("AuthorizedUser", terme["utilisateur"])


class TestAccesSimultanes(unittest.TestCase):

    def test_lu_dans_un_bloc_de_fourniture(self):
        lu = onixpl.lire(LICENCE_COMPLETE)
        self.assertEqual(lu["licence"]["acces_simultanes"], 25)

    def test_lu_dans_une_quantite_d_usage(self):
        xml = message("""
          <UsageTerms><Usage>
            <UsageType>onixPL:Access</UsageType>
            <UsageStatus>onixPL:Permitted</UsageStatus>
            <UsageQuantity>
              <QuantityType>onixPL:ConcurrentUsers</QuantityType>
              <Value>8</Value>
            </UsageQuantity>
          </Usage></UsageTerms>""")
        self.assertEqual(onixpl.lire(xml)["licence"]["acces_simultanes"], 8)

    def test_un_acces_illimite_vaut_zero_et_non_une_absence(self):
        xml = message("""
          <SupplyTerms><SupplyTerm>
            <SupplyTermType>onixPL:ConcurrentUsers</SupplyTermType>
            <Quantity><QuantityType>onixPL:ConcurrentUsers</QuantityType>
              <Value>Unlimited</Value></Quantity>
          </SupplyTerm></SupplyTerms>""")
        self.assertEqual(onixpl.lire(xml)["licence"]["acces_simultanes"], 0)

    def test_un_contrat_muet_ne_dit_rien_plutot_que_zero(self):
        xml = message("""
          <UsageTerms><Usage>
            <UsageType>onixPL:Print</UsageType>
            <UsageStatus>onixPL:Permitted</UsageStatus>
          </Usage></UsageTerms>""")
        self.assertIsNone(onixpl.lire(xml)["licence"]["acces_simultanes"])

    def test_un_nombre_ecrit_avec_son_unite_se_lit(self):
        xml = message("""
          <SupplyTerms><SupplyTerm>
            <SupplyTermType>onixPL:ConcurrentUsers</SupplyTermType>
            <Quantity><QuantityType>onixPL:ConcurrentUsers</QuantityType>
              <Value>12 utilisateurs</Value></Quantity>
          </SupplyTerm></SupplyTerms>""")
        self.assertEqual(onixpl.lire(xml)["licence"]["acces_simultanes"], 12)


class TestCasReels(unittest.TestCase):

    def test_un_usage_inconnu_garde_son_libelle_d_origine(self):
        xml = message("""
          <UsageTerms><Usage>
            <UsageType>onixPL:BroadcastToPublicSpaces</UsageType>
            <UsageStatus>onixPL:Prohibited</UsageStatus>
          </Usage></UsageTerms>""")
        lu = onixpl.lire(xml)
        terme = lu["termes"][0]
        self.assertFalse(terme["reconnu"])
        self.assertEqual(terme["usage_code"], "BroadcastToPublicSpaces")
        # Ni perdu, ni traduit au hasard : le libellé est celui du fichier.
        self.assertEqual(terme["usage_libelle"], "BroadcastToPublicSpaces")
        self.assertEqual(lu["rapport"]["non_reconnus"], 1)
        self.assertTrue(any("inconnu" in a["message"] for a in lu["rapport"]["alertes"]))

    def test_un_statut_inconnu_rend_le_terme_a_verifier(self):
        xml = message("""
          <UsageTerms><Usage>
            <UsageType>onixPL:Print</UsageType>
            <UsageStatus>onixPL:UnderNegotiation</UsageStatus>
          </Usage></UsageTerms>""")
        terme = onixpl.lire(xml)["termes"][0]
        self.assertEqual(terme["statut"], "a_verifier")
        self.assertEqual(terme["statut_libelle"], "UnderNegotiation")

    def test_une_clause_sans_type_est_rejetee_nommement(self):
        xml = message("""
          <UsageTerms>
            <Usage><UsageStatus>onixPL:Permitted</UsageStatus></Usage>
            <Usage><UsageType>onixPL:Print</UsageType>
                   <UsageStatus>onixPL:Permitted</UsageStatus></Usage>
          </UsageTerms>""")
        lu = onixpl.lire(xml)
        self.assertTrue(lu["lisible"])
        # Le reste du fichier passe : un défaut ne fait pas tomber l'import.
        self.assertEqual(len(lu["termes"]), 1)
        self.assertEqual(len(lu["rapport"]["rejets"]), 1)
        self.assertIn("sans type", lu["rapport"]["rejets"][0]["motif"])

    def test_un_xml_casse_produit_un_rapport_et_non_une_exception(self):
        lu = onixpl.lire("<ONIXPublicationsLicenseMessage><UsageTerms>")
        self.assertFalse(lu["lisible"])
        self.assertIn("XML", lu["message"])
        self.assertEqual(lu["termes"], [])

    def test_un_fichier_vide_le_dit(self):
        lu = onixpl.lire(b"")
        self.assertFalse(lu["lisible"])
        self.assertIn("vide", lu["message"])

    def test_un_xml_sans_terme_de_licence_le_dit(self):
        lu = onixpl.lire("<catalogue><notice>Un titre</notice></catalogue>")
        self.assertFalse(lu["lisible"])
        self.assertIn("Aucun terme", lu["message"])

    def test_un_fichier_sans_espace_de_noms_reste_lisible(self):
        xml = ("<ONIXPublicationsLicenseMessage><LicenseDetail><UsageTerms>"
               "<Usage><UsageType>onixPL:Display</UsageType>"
               "<UsageStatus>onixPL:Permitted</UsageStatus></Usage>"
               "</UsageTerms></LicenseDetail></ONIXPublicationsLicenseMessage>")
        lu = onixpl.lire(xml)
        self.assertTrue(lu["lisible"])
        self.assertEqual(lu["termes"][0]["usage_libelle"], "Afficher à l'écran")

    def test_un_code_sans_prefixe_est_reconnu(self):
        xml = message("""
          <UsageTerms><Usage>
            <UsageType>Print</UsageType><UsageStatus>Permitted</UsageStatus>
          </Usage></UsageTerms>""")
        terme = onixpl.lire(xml)["termes"][0]
        self.assertTrue(terme["reconnu"])
        self.assertEqual(terme["statut"], "permis")

    def test_le_fichier_en_octets_est_accepte(self):
        lu = onixpl.lire(LICENCE_COMPLETE.encode("utf-8"), nom_fichier="l.xml")
        self.assertTrue(lu["lisible"])
        self.assertEqual(lu["rapport"]["fichier"], "l.xml")

    def test_les_clauses_generales_et_l_acces_perenne_sont_lus(self):
        xml = message("""
          <ContinuingAccessTerms><ContinuingAccessTerm>
            <ContinuingAccessTermType>onixPL:Archive</ContinuingAccessTermType>
            <ContinuingAccessTermStatus>onixPL:Permitted</ContinuingAccessTermStatus>
          </ContinuingAccessTerm></ContinuingAccessTerms>
          <GeneralTerms><GeneralTerm>
            <GeneralTermType>onixPL:GoverningLaw</GeneralTermType>
            <GeneralTermStatus>onixPL:NotApplicable</GeneralTermStatus>
          </GeneralTerm></GeneralTerms>""")
        lu = onixpl.lire(xml)
        sections = {t["section"] for t in lu["termes"]}
        self.assertEqual(sections, {"acces_perenne", "general"})


if __name__ == "__main__":
    unittest.main()
