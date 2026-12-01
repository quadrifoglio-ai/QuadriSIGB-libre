"""Tests des quatre sources ajoutées à l'index central : Crossref, HAL, PubMed, DOAJ.

Sans réseau ni base. Les notices employées reproduisent la forme réelle des
réponses de chaque interface, avec leurs pièges : le résumé balisé en JATS chez
Crossref, les champs multivalués de Solr chez HAL, le résumé structuré et les
identifiants rangés en deux endroits chez PubMed, le bibjson imbriqué chez DOAJ.

Trois choses sont vérifiées, ce sont les trois endroits où une erreur se voit
chez le lecteur : la normalisation vers le document indexé, le rapprochement
entre deux sources qui décrivent la même publication, la reprise d'un chantier
interrompu.

Usage :
    python -m unittest test_index_central_sources.py
"""

import sys
import types
import unittest
from unittest import mock

# Le service d'ingestion ouvre une connexion à la base dès son chargement. On
# substitue cette dépendance avant l'import, pour que le test porte sur la règle
# et non sur l'infrastructure.
sys.modules.setdefault("db", types.SimpleNamespace(get_db_connection=lambda: None,
                                                   get_db=lambda: None))

from services import index_central as I           # noqa: E402
from services import index_central_moissons as M  # noqa: E402
from services import index_central_moteur as T    # noqa: E402


# ── Réponses enregistrées ─────────────────────────────────────────────────────

CROSSREF = {
    "DOI": "10.1016/J.CHB.2015.03.011",
    "title": ["Les usages numériques en bibliothèque universitaire"],
    "subtitle": ["une enquête de terrain"],
    "abstract": "<jats:p>Abstract Cette &#233;tude porte sur les usages</jats:p>",
    "author": [{"given": "Claire", "family": "Dubois"},
               {"given": "Marc", "family": "Lefèvre"},
               {"name": "Collectif des bibliothèques de l'Ouest"}],
    "container-title": ["Revue française des bibliothèques"],
    "short-container-title": ["RFB"],
    "ISSN": ["0035-2985", "2118-4755"],
    "issn-type": [{"value": "2118-4755", "type": "electronic"},
                  {"value": "0035-2985", "type": "print"}],
    "publisher": "Presses universitaires",
    "issued": {"date-parts": [[2019, 5, 12]]},
    "created": {"date-parts": [[2021, 1, 4]]},
    "type": "journal-article",
    "language": "fr",
    "volume": "64", "issue": "3", "page": "112-128",
    "is-referenced-by-count": 17,
    "subject": ["Sciences de l'information", "Éducation"],
    "license": [{"URL": "https://creativecommons.org/licenses/by/4.0/",
                 "content-version": "vor"}],
}

HAL = {
    "docid": 1234567,
    "halId_s": "hal-01234567",
    "doiId_s": "10.1016/j.chb.2015.03.011",
    "title_s": ["Les usages numériques en bibliothèque universitaire"],
    "subTitle_s": ["une enquête de terrain"],
    "abstract_s": ["<p>Cette &eacute;tude porte sur les usages</p>"],
    "authFullName_s": ["Claire Dubois", "Marc Lefèvre"],
    "journalTitle_s": "Revue française des bibliothèques",
    "journalIssn_s": "0035-2985",
    "journalEissn_s": "2118-4755",
    "publisher_s": "Presses universitaires",
    "publicationDateY_i": 2019,
    "docType_s": "ART",
    "language_s": ["fr"],
    "openAccess_bool": True,
    "fileMain_s": "https://hal.science/hal-01234567/document",
    "uri_s": "https://hal.science/hal-01234567",
    "keyword_s": ["bibliothèque universitaire", "usages numériques"],
    "volume_s": "64", "issue_s": "3", "page_s": "112-128",
}

PUBMED_XML = """<?xml version="1.0" ?>
<PubmedArticleSet>
 <PubmedArticle>
  <MedlineCitation Status="MEDLINE" Owner="NLM">
   <PMID Version="1">25998030</PMID>
   <Article PubModel="Print-Electronic">
    <Journal>
     <ISSN IssnType="Electronic">1873-7692</ISSN>
     <JournalIssue CitedMedium="Internet">
      <Volume>64</Volume>
      <Issue>3</Issue>
      <PubDate><Year>2019</Year><Month>May</Month></PubDate>
     </JournalIssue>
     <Title>Computers in human behavior</Title>
     <ISOAbbreviation>Comput Human Behav</ISOAbbreviation>
    </Journal>
    <ArticleTitle>Reading habits of students in the <i>digital</i> library</ArticleTitle>
    <Pagination><MedlinePgn>112-28</MedlinePgn></Pagination>
    <ELocationID EIdType="doi" ValidYN="Y">10.1016/j.chb.2015.03.011</ELocationID>
    <Abstract>
     <AbstractText Label="OBJECTIVE">Mesurer les usages.</AbstractText>
     <AbstractText Label="METHODS">Enquête sur 400 étudiants.</AbstractText>
    </Abstract>
    <AuthorList CompleteYN="Y">
     <Author ValidYN="Y"><LastName>Dubois</LastName><ForeName>Claire</ForeName>
      <Initials>C</Initials></Author>
     <Author ValidYN="Y"><CollectiveName>Reading Study Group</CollectiveName></Author>
    </AuthorList>
    <Language>eng</Language>
    <PublicationTypeList>
     <PublicationType UI="D016428">Journal Article</PublicationType>
     <PublicationType UI="D016448">Multicenter Study</PublicationType>
    </PublicationTypeList>
   </Article>
   <MedlineJournalInfo>
    <MedlineTA>Comput Human Behav</MedlineTA>
    <ISSNLinking>0747-5632</ISSNLinking>
   </MedlineJournalInfo>
   <MeshHeadingList>
    <MeshHeading><DescriptorName UI="D000068" MajorTopicYN="N">Libraries, Digital</DescriptorName></MeshHeading>
    <MeshHeading><DescriptorName UI="D000069" MajorTopicYN="Y">Reading</DescriptorName></MeshHeading>
   </MeshHeadingList>
  </MedlineCitation>
  <PubmedData>
   <ArticleIdList>
    <ArticleId IdType="pubmed">25998030</ArticleId>
    <ArticleId IdType="doi">10.1016/j.chb.2015.03.011</ArticleId>
    <ArticleId IdType="pmc">PMC4512345</ArticleId>
   </ArticleIdList>
  </PubmedData>
 </PubmedArticle>
</PubmedArticleSet>
"""

DOAJ = {
    "id": "4d1f2c8e9b7a4d3f8c1e2b3a4d5e6f70",
    "created_date": "2019-06-01T00:00:00Z",
    "bibjson": {
        "title": "Les usages numériques en bibliothèque universitaire",
        "abstract": "<p>Cette étude porte sur les usages</p>",
        "author": [{"name": "Claire Dubois", "affiliation": "Université de Rennes"},
                   {"name": "Marc Lefèvre"}],
        "identifier": [{"type": "doi", "id": "10.1016/j.chb.2015.03.011"},
                       {"type": "pissn", "id": "0035-2985"},
                       {"type": "eissn", "id": "2118-4755"}],
        "journal": {"title": "Revue française des bibliothèques",
                    "publisher": "Presses universitaires",
                    "issns": ["0035-2985", "2118-4755"],
                    "language": ["French"], "country": "FR",
                    "volume": "64", "number": "3"},
        "keywords": ["bibliothèque universitaire", "usages numériques"],
        "subject": [{"scheme": "LCC", "term": "Bibliography. Library science"}],
        "link": [{"type": "fulltext", "url": "https://revue.exemple.fr/article/112",
                  "content_type": "HTML"}],
        "start_page": "112", "end_page": "128",
        "year": "2019", "month": "5",
    },
}


# ── Normalisation, source par source ──────────────────────────────────────────

class TestNormalisationCrossref(unittest.TestCase):
    def setUp(self):
        self.d = I.normaliser_crossref(CROSSREF)

    def test_titre_et_sous_titre_recolles(self):
        self.assertEqual(self.d["titre"],
                         "Les usages numériques en bibliothèque universitaire. "
                         "Une enquête de terrain")

    def test_resume_debarrasse_du_balisage_et_du_mot_abstract(self):
        self.assertEqual(self.d["resume"], "Cette étude porte sur les usages")

    def test_auteurs_personnes_et_collectivites(self):
        self.assertEqual(self.d["auteurs"],
                         ["Claire Dubois", "Marc Lefèvre",
                          "Collectif des bibliothèques de l'Ouest"])

    def test_annee_de_publication_et_non_de_depot(self):
        # « created » est la date d'enregistrement chez Crossref : la retenir
        # daterait de 2021 un article paru en 2019.
        self.assertEqual(self.d["annee"], 2019)

    def test_identifiant_imprime_prefere_pour_le_rattachement(self):
        self.assertEqual(self.d["issn"], "00352985")
        self.assertEqual(sorted(self.d["issn_tous"]), ["00352985", "21184755"])

    def test_licence_creative_commons_vaut_libre_acces(self):
        self.assertTrue(self.d["libre_acces"])

    def test_licence_absente_laisse_le_champ_vide(self):
        # Crossref ne sait pas dire qu'un article est fermé : le champ reste vide
        # pour qu'une source qui sait le renseigne à la fusion.
        d = I.normaliser_crossref({k: v for k, v in CROSSREF.items() if k != "license"})
        self.assertIsNone(d["libre_acces"])

    def test_objet_numerique_normalise_et_pivot_de_l_adresse(self):
        self.assertEqual(self.d["doi"], "10.1016/j.chb.2015.03.011")
        self.assertEqual(self.d["cle"], "doi:10.1016/j.chb.2015.03.011")

    def test_notice_sans_titre_ecartee(self):
        self.assertIsNone(I.normaliser_crossref({"DOI": "10.1/a", "title": []}))


class TestNormalisationHal(unittest.TestCase):
    def setUp(self):
        self.d = I.normaliser_hal(HAL)

    def test_champs_multivalues_ramenes_a_une_valeur(self):
        self.assertEqual(self.d["titre"],
                         "Les usages numériques en bibliothèque universitaire. "
                         "Une enquête de terrain")
        self.assertEqual(self.d["langue"], "fr")

    def test_resume_debarrasse_du_html_et_des_entites(self):
        self.assertEqual(self.d["resume"], "Cette étude porte sur les usages")

    def test_code_de_type_traduit(self):
        self.assertEqual(self.d["type"], "Article")
        self.assertEqual(I.normaliser_hal({**HAL, "docType_s": "COUV"})["type"], "Chapitre")
        self.assertEqual(I.normaliser_hal({**HAL, "docType_s": "THESE"})["type"], "Thèse")

    def test_texte_integral_du_depot(self):
        self.assertTrue(self.d["libre_acces"])
        self.assertEqual(self.d["url_libre_acces"],
                         "https://hal.science/hal-01234567/document")

    def test_depot_sans_fichier_laisse_l_acces_indetermine(self):
        d = I.normaliser_hal({**HAL, "openAccess_bool": False})
        self.assertIsNone(d["libre_acces"])
        self.assertIsNone(d["url_libre_acces"])

    def test_identifiant_de_source_et_adresse_perenne(self):
        self.assertEqual(self.d["id_source"], "hal-01234567")
        self.assertEqual(self.d["cle"], "doi:10.1016/j.chb.2015.03.011")

    def test_notice_sans_titre_ecartee(self):
        self.assertIsNone(I.normaliser_hal({"halId_s": "hal-1", "title_s": []}))


class TestNormalisationPubmed(unittest.TestCase):
    def setUp(self):
        self.notices = I.notices_pubmed(PUBMED_XML)
        self.d = I.normaliser_pubmed(self.notices[0])

    def test_une_notice_par_article(self):
        self.assertEqual(len(self.notices), 1)

    def test_titre_avec_son_balisage_interne(self):
        # Lire le seul texte direct amputerait le titre à la première balise.
        self.assertEqual(self.d["titre"],
                         "Reading habits of students in the digital library")

    def test_resume_structure_recolle_avec_ses_etiquettes(self):
        self.assertEqual(self.d["resume"],
                         "Objective : Mesurer les usages. Methods : Enquête sur 400 étudiants.")

    def test_auteurs_personnes_et_collectivites(self):
        self.assertEqual(self.d["auteurs"], ["Claire Dubois", "Reading Study Group"])

    def test_identifiants_lus_dans_les_deux_endroits(self):
        self.assertEqual(self.d["doi"], "10.1016/j.chb.2015.03.011")
        self.assertEqual(self.d["pmid"], "25998030")

    def test_langue_ramenee_au_code_a_deux_lettres(self):
        self.assertEqual(self.d["langue"], "en")

    def test_depot_dans_pubmed_central_vaut_texte_integral(self):
        self.assertTrue(self.d["libre_acces"])
        self.assertIn("PMC4512345", self.d["url_libre_acces"])

    def test_vedettes_matiere_reprises_en_sujets(self):
        self.assertEqual(self.d["sujets"], ["Libraries, Digital", "Reading"])

    def test_identifiant_de_revue_de_liaison_prefere(self):
        self.assertEqual(self.d["issn"], "07475632")
        self.assertIn("18737692", self.d["issn_tous"])

    def test_annee_en_texte_libre(self):
        xml = PUBMED_XML.replace("<PubDate><Year>2019</Year><Month>May</Month></PubDate>",
                                 "<PubDate><MedlineDate>2019 Jan-Feb</MedlineDate></PubDate>")
        d = I.normaliser_pubmed(I.notices_pubmed(xml)[0])
        self.assertEqual(d["annee"], 2019)

    def test_document_illisible_signale(self):
        with self.assertRaises(ValueError):
            I.notices_pubmed("<PubmedArticleSet><PubmedArticle>")

    def test_notice_sans_titre_ecartee(self):
        xml = PUBMED_XML.replace(
            "<ArticleTitle>Reading habits of students in the <i>digital</i> library</ArticleTitle>",
            "<ArticleTitle/>")
        self.assertIsNone(I.normaliser_pubmed(I.notices_pubmed(xml)[0]))


class TestNormalisationDoaj(unittest.TestCase):
    def setUp(self):
        self.d = I.normaliser_doaj(DOAJ)

    def test_champs_principaux_tires_du_bibjson(self):
        self.assertEqual(self.d["titre"], "Les usages numériques en bibliothèque universitaire")
        self.assertEqual(self.d["revue"], "Revue française des bibliothèques")
        self.assertEqual(self.d["annee"], 2019)
        self.assertEqual(self.d["type"], "Article")

    def test_langue_en_toutes_lettres_ramenee_au_code(self):
        self.assertEqual(self.d["langue"], "fr")

    def test_libre_acces_atteste_par_construction(self):
        self.assertTrue(self.d["libre_acces"])
        self.assertEqual(self.d["url_libre_acces"], "https://revue.exemple.fr/article/112")

    def test_identifiants_de_revue_dedoublonnes(self):
        self.assertEqual(self.d["issn_tous"], ["00352985", "21184755"])
        self.assertEqual(self.d["issn"], "00352985")

    def test_pagination_recomposee(self):
        self.assertEqual(self.d["pages"], "112-128")

    def test_mots_cles_et_vedettes_de_classement(self):
        self.assertEqual(self.d["sujets"], ["bibliothèque universitaire", "usages numériques",
                                            "Bibliography. Library science"])

    def test_notice_sans_titre_ecartee(self):
        self.assertIsNone(I.normaliser_doaj({"id": "x", "bibjson": {"title": "  "}}))


class TestFormeCommuneDuDocument(unittest.TestCase):
    """Les cinq sources rendent le même document, sinon l'index serait bancal."""

    def test_memes_champs_pour_les_cinq_sources(self):
        openalex = I.normaliser_openalex({
            "id": "https://openalex.org/W2741809807", "title": "T",
            "publication_year": 2019, "type": "journal-article"})
        pubmed = I.normaliser_pubmed(I.notices_pubmed(PUBMED_XML)[0])
        attendus = set(openalex)
        for nom, doc in (("crossref", I.normaliser_crossref(CROSSREF)),
                         ("hal", I.normaliser_hal(HAL)),
                         ("pubmed", pubmed),
                         ("doaj", I.normaliser_doaj(DOAJ))):
            self.assertEqual(set(doc), attendus, nom)

    def test_chaque_source_se_nomme(self):
        self.assertEqual(I.normaliser_crossref(CROSSREF)["source"], "crossref")
        self.assertEqual(I.normaliser_hal(HAL)["source"], "hal")
        self.assertEqual(I.normaliser_doaj(DOAJ)["source"], "doaj")
        self.assertEqual(
            I.normaliser_pubmed(I.notices_pubmed(PUBMED_XML)[0])["source"], "pubmed")


# ── Rapprochement entre sources ───────────────────────────────────────────────

class TestCleDeRapprochement(unittest.TestCase):

    def test_quatre_sources_une_seule_cle(self):
        cles = {I.normaliser_crossref(CROSSREF)["cle"],
                I.normaliser_hal(HAL)["cle"],
                I.normaliser_doaj(DOAJ)["cle"],
                I.normaliser_pubmed(I.notices_pubmed(PUBMED_XML)[0])["cle"]}
        self.assertEqual(cles, {"doi:10.1016/j.chb.2015.03.011"})

    def test_identifiant_pubmed_prend_le_relais_sans_objet_numerique(self):
        xml = PUBMED_XML.replace('<ArticleId IdType="doi">10.1016/j.chb.2015.03.011</ArticleId>', "")
        xml = xml.replace('<ELocationID EIdType="doi" ValidYN="Y">10.1016/j.chb.2015.03.011</ELocationID>', "")
        depuis_pubmed = I.normaliser_pubmed(I.notices_pubmed(xml)[0])
        depuis_openalex = I.normaliser_openalex({
            "id": "https://openalex.org/W1", "title": "Reading habits",
            "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/25998030"}})
        self.assertEqual(depuis_pubmed["cle"], "pmid:25998030")
        self.assertEqual(depuis_openalex["cle"], depuis_pubmed["cle"])

    def test_adresse_perenne_identique_entre_sources_a_objet_numerique(self):
        self.assertEqual(I.normaliser_crossref(CROSSREF)["id"], I.normaliser_hal(HAL)["id"])


class FauxMoteur:
    """Moteur d'indexation en mémoire, du strict contrat attendu par l'ingestion."""

    def __init__(self, documents=None):
        self.documents = {d["id"]: d for d in (documents or [])}
        self.reglages = 0

    def configurer(self):
        self.reglages += 1
        return {"moteur": "faux"}

    def indexer(self, documents):
        for d in documents:
            self.documents[d["id"]] = d
        return len(documents)

    def retrouver_par_cles(self, cles):
        voulues = set(cles or [])
        return {d["cle"]: dict(d) for d in self.documents.values()
                if d.get("cle") in voulues}


class MoteurEnRetard(FauxMoteur):
    """Moteur qui applique ses écritures en tâche de fond, comme les deux vrais.

    Meilisearch et OpenSearch acceptent une écriture puis l'appliquent plus tard :
    une lecture immédiate ne voit rien. Ce moteur reproduit ce retard, faute de
    quoi l'essai passerait pendant que la deuxième source écraserait en production
    ce que la première venait d'écrire.
    """

    def retrouver_par_cles(self, cles):
        return {}


class TestEcritureAppliqueePlusTard(unittest.TestCase):
    """Le rapprochement ne doit rien devoir à la vitesse du moteur."""

    def setUp(self):
        self.moteur = MoteurEnRetard()
        patch = mock.patch.object(T.moteurs, "moteur", lambda nom=None: self.moteur)
        patch.start()
        self.addCleanup(patch.stop)

    def test_deux_lots_successifs_fusionnent_malgre_le_retard_du_moteur(self):
        memoire = {}
        premier, _ = T.rapprocher([I.normaliser_crossref(CROSSREF)], memoire)
        second, rapprochees = T.rapprocher([I.normaliser_hal(HAL)], memoire)
        self.assertEqual(rapprochees, 1)
        self.assertEqual(second[0]["id"], premier[0]["id"])
        self.assertEqual(sorted(second[0]["sources"]), ["crossref", "hal"])
        self.assertEqual(second[0]["cite_par"], 17)

    def test_sans_memoire_de_passage_le_rapprochement_retombe_sur_l_index(self):
        # Deux lancements distincts, séparés dans le temps : c'est alors l'index
        # qui répond, et le moteur a eu le temps d'appliquer ses écritures.
        T.rapprocher([I.normaliser_crossref(CROSSREF)], {})
        _, rapprochees = T.rapprocher([I.normaliser_hal(HAL)], {})
        self.assertEqual(rapprochees, 0)

    def test_la_memoire_du_passage_reste_bornee(self):
        # Un passage de deux cents lots ne doit pas retenir tout le corpus dans
        # une instance qui tourne sous plafond de mémoire.
        memoire = {f"doi:10.1/{i}": {"id": str(i)} for i in range(T.PLAFOND_MEMOIRE_PASSAGE)}
        T.rapprocher([I.normaliser_crossref(CROSSREF)], memoire)
        self.assertEqual(len(memoire), T.PLAFOND_MEMOIRE_PASSAGE)


class TestRapprochementEntreSources(unittest.TestCase):
    """Une même publication moissonnée deux fois donne un seul document."""

    def setUp(self):
        self.depuis_hal = I.normaliser_hal(HAL)
        self.depuis_hal["indexe_le"] = 20240101
        self.moteur = FauxMoteur([self.depuis_hal])
        self.patch = mock.patch.object(T.moteurs, "moteur", lambda nom=None: self.moteur)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_la_deuxieme_source_enrichit_au_lieu_de_dupliquer(self):
        depuis_crossref = I.normaliser_crossref(CROSSREF)
        depuis_crossref["indexe_le"] = 20260814
        ecrits, rapprochees = T.rapprocher([depuis_crossref])
        self.assertEqual(rapprochees, 1)
        self.assertEqual(len(ecrits), 1)
        self.assertEqual(ecrits[0]["id"], self.depuis_hal["id"])
        self.assertEqual(sorted(ecrits[0]["sources"]), ["crossref", "hal"])

    def test_la_source_de_poids_egal_comble_les_vides(self):
        # HAL ne porte pas le nombre de citations ; Crossref le porte.
        depuis_crossref = I.normaliser_crossref(CROSSREF)
        ecrits, _ = T.rapprocher([depuis_crossref])
        self.assertEqual(ecrits[0]["cite_par"], 17)
        self.assertEqual(ecrits[0]["editeur"], "Presses universitaires")

    def test_le_texte_integral_atteste_survit_a_une_source_muette(self):
        muette = {k: v for k, v in CROSSREF.items() if k != "license"}
        ecrits, _ = T.rapprocher([I.normaliser_crossref(muette)])
        self.assertTrue(ecrits[0]["libre_acces"])
        self.assertEqual(ecrits[0]["url_libre_acces"],
                         "https://hal.science/hal-01234567/document")

    def test_la_date_d_entree_reste_celle_de_la_premiere_venue(self):
        # Sinon la veille du lecteur lui signalerait le fonds entier à chaque
        # moisson d'une source supplémentaire. Le cas qui compte est celui d'une
        # source plus lourde, qui écrase par ailleurs tout ce qu'elle touche.
        depuis_openalex = I.normaliser_openalex({
            "id": "https://openalex.org/W2741809807",
            "doi": "10.1016/j.chb.2015.03.011",
            "title": "Les usages numériques en bibliothèque universitaire",
            "publication_year": 2019, "type": "journal-article"})
        depuis_openalex["indexe_le"] = 20260814
        ecrits, _ = T.rapprocher([depuis_openalex])
        self.assertEqual(ecrits[0]["source"], "openalex")
        self.assertEqual(ecrits[0]["indexe_le"], 20240101)

    def test_deux_notices_du_meme_lot_fusionnees_avant_ecriture(self):
        self.moteur.documents.clear()
        ecrits, rapprochees = T.rapprocher([I.normaliser_crossref(CROSSREF),
                                            I.normaliser_doaj(DOAJ)])
        self.assertEqual(len(ecrits), 1)
        self.assertEqual(rapprochees, 0)
        self.assertEqual(sorted(ecrits[0]["sources"]), ["crossref", "doaj"])

    def test_deux_publications_distinctes_restent_deux_documents(self):
        autre = {**CROSSREF, "DOI": "10.1016/j.chb.2015.03.099"}
        ecrits, _ = T.rapprocher([I.normaliser_crossref(CROSSREF),
                                  I.normaliser_crossref(autre)])
        self.assertEqual(len(ecrits), 2)


# ── Pagination et reprise, interface par interface ────────────────────────────

class TestPaginationDesSources(unittest.TestCase):
    """Chaque interface pagine à sa façon ; le point de reprise, lui, est commun."""

    def _reponse(self, charge):
        return mock.patch.object(M, "_lire_json", lambda url, entetes=None: charge)

    def test_crossref_avance_par_curseur_profond(self):
        charge = {"message": {"items": [CROSSREF], "next-cursor": "AoJ8vaVh",
                              "total-results": 4200}}
        with self._reponse(charge):
            lot = M.moissonner_crossref(curseur="*", par_lot=100, courriel="bib@exemple.fr")
        self.assertEqual(lot["curseur"], "AoJ8vaVh")
        self.assertEqual(lot["total"], 4200)

    def test_crossref_epuise_quand_le_lot_revient_vide(self):
        with self._reponse({"message": {"items": [], "next-cursor": "AoJ8vaVh"}}):
            self.assertEqual(M.moissonner_crossref(curseur="AoJ8vaVh")["curseur"], "")

    def test_hal_avance_par_marque_de_curseur(self):
        charge = {"response": {"numFound": 900, "docs": [HAL]},
                  "nextCursorMark": "AoEpMTIzNDU2Nw=="}
        with self._reponse(charge):
            lot = M.moissonner_hal(curseur="*")
        self.assertEqual(lot["curseur"], "AoEpMTIzNDU2Nw==")

    def test_hal_signale_la_fin_en_renvoyant_la_marque_recue(self):
        marque = "AoEpMTIzNDU2Nw=="
        charge = {"response": {"numFound": 900, "docs": [HAL]}, "nextCursorMark": marque}
        with self._reponse(charge):
            self.assertEqual(M.moissonner_hal(curseur=marque)["curseur"], "")

    def test_doaj_avance_par_numero_de_page(self):
        charge = {"total": 250, "page": 1, "pageSize": 100, "results": [DOAJ]}
        with self._reponse(charge):
            self.assertEqual(M.moissonner_doaj(curseur="1", par_lot=100)["curseur"], "2")

    def test_doaj_arrete_le_chantier_a_sa_borne_de_profondeur(self):
        charge = {"total": 50000, "results": [DOAJ]}
        with self._reponse(charge):
            lot = M.moissonner_doaj(curseur="100", par_lot=100)
        self.assertEqual(lot["curseur"], "")
        self.assertIn("10 000", lot["note"])

    def test_pubmed_avance_par_decalage_apres_la_recherche(self):
        recherche = {"esearchresult": {"count": "1000", "webenv": "MCID_1",
                                       "querykey": "1"}}
        with mock.patch.object(M, "_lire_json", lambda url, entetes=None: recherche), \
             mock.patch.object(M, "_lire", lambda url, entetes=None: PUBMED_XML.encode()):
            lot = M.moissonner_pubmed(curseur="200", par_lot=200)
        self.assertEqual(lot["curseur"], "201")
        self.assertEqual(lot["total"], 1000)

    def test_pubmed_termine_quand_le_decalage_atteint_le_total(self):
        recherche = {"esearchresult": {"count": "150", "webenv": "MCID_1", "querykey": "1"}}
        with mock.patch.object(M, "_lire_json", lambda url, entetes=None: recherche):
            lot = M.moissonner_pubmed(curseur="150")
        self.assertEqual((lot["curseur"], lot["notices"]), ("", []))

    def test_pubmed_remonte_le_refus_de_la_recherche(self):
        recherche = {"esearchresult": {"ERROR": "Invalid db name"}}
        with mock.patch.object(M, "_lire_json", lambda url, entetes=None: recherche):
            with self.assertRaises(M.ErreurMoisson):
                M.moissonner_pubmed(curseur="0")

    def test_chaque_source_a_son_moissonneur_et_sa_lecture(self):
        self.assertEqual(set(M.MOISSONNEURS), set(M.SOURCES_MOISSONNABLES))
        for cle in M.SOURCES_MOISSONNABLES:
            self.assertIn(cle, I.SOURCES, cle)
            self.assertIn(cle, M.EXEMPLES_FILTRE, cle)


# ── Tolérance aux pannes de l'interface distante ──────────────────────────────

class TestToleranceAuxPannes(unittest.TestCase):

    def _echec(self, code):
        import urllib.error
        return urllib.error.HTTPError("https://exemple.fr", code, "Trop de demandes",
                                      {}, None)

    def test_un_refus_momentane_donne_lieu_a_un_deuxieme_essai(self):
        reponse = mock.MagicMock()
        reponse.__enter__.return_value.read.return_value = b'{"ok": true}'
        appels = [self._echec(429), reponse]
        with mock.patch("urllib.request.urlopen", side_effect=appels), \
             mock.patch.object(M.time, "sleep") as attente:
            self.assertEqual(M._lire_json("https://exemple.fr"), {"ok": True})
        attente.assert_called_once()

    def test_un_refus_de_fond_arrete_tout_de_suite(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._echec(404)), \
             mock.patch.object(M.time, "sleep") as attente:
            with self.assertRaises(M.ErreurMoisson) as leve:
                M._lire("https://exemple.fr")
        self.assertIn("404", str(leve.exception))
        attente.assert_not_called()

    def test_une_panne_qui_dure_devient_une_erreur_de_moisson(self):
        with mock.patch("urllib.request.urlopen", side_effect=self._echec(503)), \
             mock.patch.object(M.time, "sleep"):
            with self.assertRaises(M.ErreurMoisson) as leve:
                M._lire("https://exemple.fr", essais=3)
        self.assertIn("3 essais", str(leve.exception))

    def test_reponse_illisible_signalee_et_non_avalee(self):
        reponse = mock.MagicMock()
        reponse.__enter__.return_value.read.return_value = b"<html>maintenance</html>"
        with mock.patch("urllib.request.urlopen", return_value=reponse):
            with self.assertRaises(M.ErreurMoisson):
                M._lire_json("https://exemple.fr")


# ── Chantiers : un point de reprise par périmètre et par source ───────────────

class FausseBase:
    """Table des paramètres globaux en mémoire, pour les deux ordres employés."""

    def __init__(self, valeurs=None):
        self.valeurs = dict(valeurs or {})

    def cursor(self, dictionary=False):
        return _FauxCurseur(self, dictionary)

    def commit(self):
        pass

    def close(self):
        pass


class _FauxCurseur:
    def __init__(self, base, dictionary=False):
        self.base, self.dictionary, self.lignes = base, dictionary, []

    def execute(self, sql, params=()):
        ordre = " ".join(sql.split()).upper()
        if ordre.startswith("SELECT VALEUR"):
            valeur = self.base.valeurs.get(params[0])
            self.lignes = [(valeur,)] if valeur is not None else []
        elif ordre.startswith("SELECT CLE"):
            self.lignes = [{"cle": c, "valeur": v} for c, v in self.base.valeurs.items()]
        elif ordre.startswith("INSERT INTO PARAMETRES_GLOBAUX"):
            self.base.valeurs[params[0]] = params[1]
        else:
            raise AssertionError(f"Ordre inattendu : {sql}")

    def fetchone(self):
        return self.lignes[0] if self.lignes else None

    def fetchall(self):
        return list(self.lignes)

    def close(self):
        pass


class TestNomDesChantiers(unittest.TestCase):
    """Les chantiers OpenAlex en cours ne doivent pas repartir de zéro."""

    def test_openalex_garde_le_nom_d_origine(self):
        self.assertEqual(T._cle_chantier("general", "openalex"), "general")

    def test_les_autres_sources_portent_leur_nom_en_suffixe(self):
        self.assertEqual(T._cle_chantier("general", "hal"), "general__hal")

    def test_lecture_inverse(self):
        self.assertEqual(T._lire_cle_chantier("general"), ("general", "openalex"))
        self.assertEqual(T._lire_cle_chantier("general__hal"), ("general", "hal"))

    def test_un_perimetre_qui_contient_le_separateur_reste_lisible(self):
        self.assertEqual(T._lire_cle_chantier("droit__prive"), ("droit__prive", "openalex"))
        self.assertEqual(T._lire_cle_chantier("droit__prive__doaj"), ("droit__prive", "doaj"))


class TestReprisePapresInterruption(unittest.TestCase):
    """Une interruption ne fait perdre que le lot en cours."""

    def setUp(self):
        self.moteur = FauxMoteur()
        self.patch_moteur = mock.patch.object(T.moteurs, "moteur",
                                              lambda nom=None: self.moteur)
        self.patch_moteur.start()
        self.addCleanup(self.patch_moteur.stop)

    def _ingerer(self, base, lots, moissonner):
        """Lance une ingestion Crossref dont la moisson est jouée depuis un scénario."""
        with mock.patch.dict(M.MOISSONNEURS,
                             {"crossref": (moissonner, I.normaliser_crossref)}), \
             mock.patch.object(T, "get_db_connection", lambda: base):
            return T.ingerer(chantier="general", source="crossref", lots=lots)

    def test_le_point_de_reprise_avance_lot_par_lot(self):
        base = FausseBase()
        pages = {"*": ("p2", [CROSSREF]), "p2": ("p3", [{**CROSSREF, "DOI": "10.1/b"}])}

        def moissonner(*, curseur, par_lot, filtre, courriel):
            suivant, notices = pages[curseur]
            return {"notices": notices, "curseur": suivant, "total": 3}

        rapport = self._ingerer(base, 2, moissonner)
        self.assertEqual(rapport["ingerees"], 2)
        self.assertFalse(rapport["termine"])
        self.assertEqual(base.valeurs["index_central_curseur_general__crossref"], "p3")
        self.assertEqual(base.valeurs["index_central_ingerees_general__crossref"], "2")

    def test_une_panne_durable_conserve_le_point_de_reprise_atteint(self):
        base = FausseBase()
        vus = []

        def moissonner(*, curseur, par_lot, filtre, courriel):
            vus.append(curseur)
            if curseur == "p2":
                raise M.ErreurMoisson("La source reste injoignable après 4 essais (503).")
            return {"notices": [CROSSREF], "curseur": "p2", "total": 3}

        rapport = self._ingerer(base, 5, moissonner)
        self.assertEqual(vus, ["*", "p2"])
        self.assertEqual(rapport["ingerees"], 1)
        self.assertIn("injoignable", rapport["erreur"])
        self.assertFalse(rapport["termine"])
        self.assertEqual(base.valeurs["index_central_curseur_general__crossref"], "p2")

    def test_le_passage_suivant_repart_du_point_conserve(self):
        base = FausseBase({"index_central_curseur_general__crossref": "p2",
                           "index_central_ingerees_general__crossref": "1"})
        vus = []

        def moissonner(*, curseur, par_lot, filtre, courriel):
            vus.append(curseur)
            return {"notices": [CROSSREF], "curseur": "", "total": 3}

        rapport = self._ingerer(base, 5, moissonner)
        self.assertEqual(vus, ["p2"])
        self.assertTrue(rapport["termine"])
        self.assertEqual(rapport["cumul"], 2)

    def test_une_source_epuisee_clot_le_chantier_sans_boucler(self):
        base = FausseBase()
        appels = []

        def vide(*, curseur, par_lot, filtre, courriel):
            appels.append(curseur)
            return {"notices": [], "curseur": "", "total": 0}

        rapport = self._ingerer(base, 5, vide)
        # Cinq lots étaient demandés : le lot vide arrête la boucle au premier,
        # au lieu de marteler une source qui n'a plus rien à donner.
        self.assertEqual(len(appels), 1)
        self.assertTrue(rapport["termine"])
        self.assertEqual(rapport["ingerees"], 0)

    def test_le_chantier_openalex_garde_sa_cle_historique(self):
        base = FausseBase({"index_central_curseur_general": "curseur-openalex-en-cours",
                           "index_central_ingerees_general": "120000"})
        vus = []

        def moissonner(*, curseur, par_lot, filtre, courriel):
            vus.append(curseur)
            return {"notices": [], "curseur": curseur, "total": 300}

        with mock.patch.dict(M.MOISSONNEURS,
                             {"openalex": (moissonner, I.normaliser_openalex)}), \
             mock.patch.object(T, "get_db_connection", lambda: base):
            rapport = T.ingerer(chantier="general", source="openalex", lots=1)
        self.assertEqual(vus, ["curseur-openalex-en-cours"])
        self.assertEqual(rapport["cumul"], 120000)
        self.assertNotIn("index_central_curseur_general__openalex", base.valeurs)


class TestIngestionMultisource(unittest.TestCase):

    def setUp(self):
        self.moteur = FauxMoteur()
        patch = mock.patch.object(T.moteurs, "moteur", lambda nom=None: self.moteur)
        patch.start()
        self.addCleanup(patch.stop)

    def test_les_cinq_sources_avancent_chacune_de_son_cote(self):
        base = FausseBase()
        appels = {}

        def fabriquer(nom, notice, normaliser):
            def moissonner(*, curseur, par_lot, filtre, courriel):
                appels[nom] = (curseur, filtre)
                return {"notices": [notice], "curseur": f"{nom}-2", "total": 10}
            return (moissonner, normaliser)

        faux = {
            "openalex": fabriquer("openalex", {"id": "https://openalex.org/W1",
                                               "title": "Un article", "doi": "10.1/oa"},
                                  I.normaliser_openalex),
            "crossref": fabriquer("crossref", CROSSREF, I.normaliser_crossref),
            "hal": fabriquer("hal", HAL, I.normaliser_hal),
            "pubmed": fabriquer("pubmed", I.notices_pubmed(PUBMED_XML)[0],
                                I.normaliser_pubmed),
            "doaj": fabriquer("doaj", DOAJ, I.normaliser_doaj),
        }
        with mock.patch.dict(M.MOISSONNEURS, faux), \
             mock.patch.object(T, "get_db_connection", lambda: base):
            rapport = T.ingerer(chantier="general", source="toutes", lots=1,
                                filtres={"hal": "docType_s:ART"})

        self.assertEqual(rapport["source"], "toutes")
        self.assertEqual(len(rapport["par_source"]), 5)
        self.assertEqual({c for c, _ in appels.values()}, {"*"})
        self.assertEqual(appels["hal"][1], "docType_s:ART")
        # Le filtre d'une source ne part pas aux quatre autres : leurs syntaxes
        # n'ont rien de commun.
        self.assertEqual(appels["pubmed"][1], "")
        self.assertEqual(base.valeurs["index_central_curseur_general"], "openalex-2")
        self.assertEqual(base.valeurs["index_central_curseur_general__hal"], "hal-2")

    def test_les_quatre_notices_de_la_meme_publication_donnent_un_document(self):
        base = FausseBase()
        faux = {
            "crossref": (lambda **kw: {"notices": [CROSSREF], "curseur": "", "total": 1},
                         I.normaliser_crossref),
            "hal": (lambda **kw: {"notices": [HAL], "curseur": "", "total": 1},
                    I.normaliser_hal),
            "doaj": (lambda **kw: {"notices": [DOAJ], "curseur": "", "total": 1},
                     I.normaliser_doaj),
            "pubmed": (lambda **kw: {"notices": I.notices_pubmed(PUBMED_XML),
                                     "curseur": "", "total": 1}, I.normaliser_pubmed),
            "openalex": (lambda **kw: {"notices": [], "curseur": "", "total": 0},
                         I.normaliser_openalex),
        }
        with mock.patch.dict(M.MOISSONNEURS, faux), \
             mock.patch.object(T, "get_db_connection", lambda: base):
            rapport = T.ingerer(chantier="general", source="toutes", lots=1)

        self.assertEqual(len(self.moteur.documents), 1)
        unique = next(iter(self.moteur.documents.values()))
        self.assertEqual(sorted(unique["sources"]), ["crossref", "doaj", "hal", "pubmed"])
        self.assertEqual(rapport["rapprochees"], 3)
        # PubMed apporte le résumé structuré, Crossref le nombre de citations, HAL
        # le texte intégral : c'est tout l'intérêt de croiser les corpus.
        self.assertEqual(unique["cite_par"], 17)
        self.assertTrue(unique["libre_acces"])
        self.assertEqual(unique["sources"], sorted(unique["sources"]))

    def test_source_inconnue_refusee_avec_un_message_utile(self):
        with self.assertRaises(ValueError) as leve:
            T._sources_visees("scopus")
        self.assertIn("openalex", str(leve.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
