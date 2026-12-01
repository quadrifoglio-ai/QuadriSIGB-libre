import React, { Suspense } from "react"
import { Routes, Route, Navigate } from 'react-router-dom'
const Layout = React.lazy(() => import('./components/Layout'))
const AdminLayout = React.lazy(() => import('./components/AdminLayout'))
const NoticeList = React.lazy(() => import('./pages/NoticeList'))
const NoticeEditor = React.lazy(() => import('./pages/NoticeEditor'))
const GrilleList = React.lazy(() => import('./pages/GrilleList'))
const GrilleEditor = React.lazy(() => import('./pages/GrilleEditor'))
const Recherche = React.lazy(() => import('./pages/Recherche'))
const AdminFacettes = React.lazy(() => import('./pages/AdminFacettes'))
const AdminRegroupementOeuvres = React.lazy(() => import('./pages/AdminRegroupementOeuvres'))
const Import = React.lazy(() => import('./pages/Import'))
const Convertisseur = React.lazy(() => import('./pages/Convertisseur'))
const AdminUtilisateurs = React.lazy(() => import('./pages/AdminUtilisateurs'))
const AdminHabilitations = React.lazy(() => import('./pages/AdminHabilitations'))
const AdminAnnuaire = React.lazy(() => import('./pages/AdminAnnuaire'))
const AdminPreinscriptions = React.lazy(() => import('./pages/AdminPreinscriptions'))
const AdminReinscriptions = React.lazy(() => import('./pages/AdminReinscriptions'))
const AdminFusionUsagers = React.lazy(() => import('./pages/AdminFusionUsagers'))
const PublicPreinscription = React.lazy(() => import('./pages/PublicPreinscription'))
const AdminControleIntegrite = React.lazy(() => import('./pages/AdminControleIntegrite'))
const AdminSupervisionSecurite = React.lazy(() => import('./pages/AdminSupervisionSecurite'))
const AdminRapportsPlanifies = React.lazy(() => import('./pages/AdminRapportsPlanifies'))
const AdminSynonymes = React.lazy(() => import('./pages/AdminSynonymes'))
const AdminCasSso = React.lazy(() => import('./pages/AdminCasSso'))
const AdminEad = React.lazy(() => import('./pages/AdminEad'))
const PublicPatrimoine = React.lazy(() => import('./pages/PublicPatrimoine'))
const CasLogin = React.lazy(() => import('./pages/CasLogin'))
const AdminCartoStats = React.lazy(() => import('./pages/AdminCartoStats'))
const AdminRameau = React.lazy(() => import('./pages/AdminRameau'))
const AdminIndexMatieres = React.lazy(() => import('./pages/AdminIndexMatieres'))
const AdminApiKeys = React.lazy(() => import('./pages/AdminApiKeys'))
const AdminAbonnements = React.lazy(() => import('./pages/AdminAbonnements'))
const AdminReseau = React.lazy(() => import('./pages/AdminReseau'))
const UsagerList = React.lazy(() => import('./pages/UsagerList'))
const UsagerEditor = React.lazy(() => import('./pages/UsagerEditor'))
const Login = React.lazy(() => import('./pages/Login'))
const Dashboard = React.lazy(() => import('./pages/Dashboard'))
const AdminSites = React.lazy(() => import('./pages/AdminSites'))
const AdminParametres = React.lazy(() => import('./pages/AdminParametres'))
const AdminCatalogSources = React.lazy(() => import('./pages/AdminCatalogSources'))
const AdminOaiSources = React.lazy(() => import('./pages/AdminOaiSources'))
const AdminRssExternes = React.lazy(() => import('./pages/AdminRssExternes'))
const AdminLiensCasses = React.lazy(() => import('./pages/AdminLiensCasses'))
const AdminDamContrats = React.lazy(() => import('./pages/AdminDamContrats'))
const PeriodiquesListe = React.lazy(() => import('./pages/PeriodiquesListe'))
const PeriodiqueFiche = React.lazy(() => import('./pages/PeriodiqueFiche'))
const PeriodiquesNouvel = React.lazy(() => import('./pages/PeriodiquesNouvel'))
const Amendes = React.lazy(() => import('./pages/Amendes'))
const PeriodiquesEdit = React.lazy(() => import('./pages/PeriodiquesEdit'))
const Circulation = React.lazy(() => import('./pages/Circulation'))
const Bibliobus = React.lazy(() => import('./pages/Bibliobus'))
const AutoriteList = React.lazy(() => import('./pages/AutoriteList'))
const HistoriqueCatalogue = React.lazy(() => import('./pages/HistoriqueCatalogue'))
const AutoriteEditor = React.lazy(() => import('./pages/AutoriteEditor'))
const PanierList = React.lazy(() => import('./pages/PanierList'))
const PanierDetail = React.lazy(() => import('./pages/PanierDetail'))
const CoteEditor = React.lazy(() => import('./pages/CoteEditor'))
const Reservations = React.lazy(() => import('./pages/Reservations'))
const Peb = React.lazy(() => import('./pages/Peb'))
const RechercheExemplaire = React.lazy(() => import('./pages/RechercheExemplaire'))
const RechercheAvancee = React.lazy(() => import('./pages/RechercheAvancee'))
const AdminLocalisations = React.lazy(() => import('./pages/AdminLocalisations'))
const AdminMigration = React.lazy(() => import('./pages/AdminMigration'))
const AdminCotes = React.lazy(() => import('./pages/AdminCotes'))
const AdminRfid = React.lazy(() => import('./pages/AdminRfid'))
const AdminSip2 = React.lazy(() => import('./pages/AdminSip2'))
const AdminPublicSite = React.lazy(() => import('./pages/AdminPublicSite'))
const AdminPersonnalisation = React.lazy(() => import('./pages/AdminPersonnalisation'))
const AdminPilotageFonds = React.lazy(() => import('./pages/AdminPilotageFonds'))
const AdminRapports = React.lazy(() => import('./pages/AdminRapports'))
const AdminFrequentation = React.lazy(() => import('./pages/AdminFrequentation'))
const AdminNoticeFields = React.lazy(() => import('./pages/AdminNoticeFields'))
const AdminPnb = React.lazy(() => import('./pages/AdminPnb'))
const RfidPlatine = React.lazy(() => import('./pages/RfidPlatine'))
import PublicLayout from './components/PublicLayout'
const Desherbage = React.lazy(() => import('./pages/Desherbage'))
const AdminFonds = React.lazy(() => import('./pages/AdminFonds'))
const PublicCatalogue = React.lazy(() => import('./pages/PublicCatalogue'))
const PublicRechercheAvancee = React.lazy(() => import('./pages/PublicRechercheAvancee'))
const PublicRessourcesEnLigne = React.lazy(() => import('./pages/PublicRessourcesEnLigne'))
const PublicIndexCentral = React.lazy(() => import('./pages/PublicIndexCentral'))
const PublicIndexCentralReference = React.lazy(() => import('./pages/PublicIndexCentralReference'))
const PublicIndexCentralVeilleArret = React.lazy(() => import('./pages/PublicIndexCentralVeilleArret'))
const PublicNoticeFiche = React.lazy(() => import('./pages/PublicNoticeFiche'))
const PublicLogin = React.lazy(() => import('./pages/PublicLogin'))
const PublicMonCompte = React.lazy(() => import('./pages/PublicMonCompte'))
const PublicForgotPin = React.lazy(() => import('./pages/PublicForgotPin'))
const PublicResetPin = React.lazy(() => import('./pages/PublicResetPin'))
const PublicBibliotheque = React.lazy(() => import('./pages/PublicBibliotheque'))
const PublicRechercheVisuelle = React.lazy(() => import('./pages/PublicRechercheVisuelle'))
const PublicHome = React.lazy(() => import('./pages/PublicHome'))
const PublicAgenda = React.lazy(() => import('./pages/PublicAgenda'))
const PublicExpositions = React.lazy(() => import('./pages/PublicExpositions'))
const PublicCarte = React.lazy(() => import('./pages/PublicCarte'))
const PublicExposition = React.lazy(() => import('./pages/PublicExposition'))
const AdminExpositions = React.lazy(() => import('./pages/AdminExpositions'))
const AdminExpositionEditor = React.lazy(() => import('./pages/AdminExpositionEditor'))
const AdminHoraires = React.lazy(() => import('./pages/AdminHoraires'))
const AdminBlocsCms = React.lazy(() => import('./pages/AdminBlocsCms'))
const AdminMedia = React.lazy(() => import('./pages/AdminMedia'))
const AdminContributions = React.lazy(() => import('./pages/AdminContributions'))
const AdminNotifications = React.lazy(() => import('./pages/AdminNotifications'))
const AdminFicheLecteur = React.lazy(() => import('./pages/AdminFicheLecteur'))
const Mailing = React.lazy(() => import('./pages/Mailing'))
const CirculationOutils = React.lazy(() => import('./pages/CirculationOutils'))
const Recolement = React.lazy(() => import('./pages/Recolement'))
const AdminReglesCirculation = React.lazy(() => import('./pages/AdminReglesCirculation'))
const AdminRules = React.lazy(() => import('./pages/AdminRules'))
const AdminWebhooks = React.lazy(() => import('./pages/AdminWebhooks'))
const AdminMaterielCategories = React.lazy(() => import('./pages/AdminMaterielCategories'))
const AdminTypesDoc = React.lazy(() => import('./pages/AdminTypesDoc'))
const AdminZonesLocales = React.lazy(() => import('./pages/AdminZonesLocales'))
const AdminDiagnostic = React.lazy(() => import('./pages/AdminDiagnostic'))
const AdminPreprod = React.lazy(() => import('./pages/AdminPreprod'))
const AdminExploitation = React.lazy(() => import('./pages/AdminExploitation'))
const SecuriteCompte = React.lazy(() => import('./pages/SecuriteCompte'))
const Evolutions = React.lazy(() => import('./pages/Evolutions'))
const FeuilleDeRoute = React.lazy(() => import('./pages/FeuilleDeRoute'))
const VersionsProduit = React.lazy(() => import('./pages/VersionsProduit'))
const Formation = React.lazy(() => import('./pages/Formation'))
const AdminVeille = React.lazy(() => import('./pages/AdminVeille'))
const PublicVeille = React.lazy(() => import('./pages/PublicVeille'))
const PublicVeilleArticle = React.lazy(() => import('./pages/PublicVeilleArticle'))
const PublicVeilleAbonnement = React.lazy(() => import('./pages/PublicVeilleAbonnement'))
const PublicVeilleConfirme = React.lazy(() => import('./pages/PublicVeilleConfirme'))
const PublicVeilleDesinscription = React.lazy(() => import('./pages/PublicVeilleDesinscription'))
const PublicVeilleTarifs = React.lazy(() => import('./pages/PublicVeilleTarifs'))
const PublicVeilleMonAbonnement = React.lazy(() => import('./pages/PublicVeilleMonAbonnement'))
const PublicVeilleCheckoutSuccess = React.lazy(() => import('./pages/PublicVeilleCheckoutSuccess'))
const AdminMenu = React.lazy(() => import('./pages/AdminMenu'))
const AdminModules = React.lazy(() => import('./pages/AdminModules'))
const RessourcesElectroniques = React.lazy(() => import('./pages/RessourcesElectroniques'))
const IndexCentral = React.lazy(() => import('./pages/IndexCentral'))
const EsrUsages = React.lazy(() => import('./pages/EsrUsages'))
const EsrCatalogueCollectif = React.lazy(() => import('./pages/EsrCatalogueCollectif'))
const EsrCircuits = React.lazy(() => import('./pages/EsrCircuits'))
const RessourceElectronique = React.lazy(() => import('./pages/RessourceElectronique'))
const AdminSru = React.lazy(() => import('./pages/AdminSru'))
const AdminThesaurus = React.lazy(() => import('./pages/AdminThesaurus'))
const MaterielInventaire = React.lazy(() => import('./pages/MaterielInventaire'))
const MaterielCalendrier = React.lazy(() => import('./pages/MaterielCalendrier'))
const MaterielDashboard = React.lazy(() => import('./pages/MaterielDashboard'))
const RapportSLL = React.lazy(() => import('./pages/RapportSLL'))
const StatsBuilder = React.lazy(() => import('./pages/StatsBuilder'))
const RapportMensuel = React.lazy(() => import('./pages/RapportMensuel'))
const Analyse = React.lazy(() => import('./pages/Analyse'))
// Pages lourdes chargées à la demande : le fichier principal reste sous le plafond du service worker.
const Doc = React.lazy(() => import('./pages/Doc'))
const Kiosk = React.lazy(() => import('./pages/Kiosk'))
const PostePublic = React.lazy(() => import('./pages/PostePublic'))
const AdminReprise = React.lazy(() => import('./pages/AdminReprise'))
const AcquisitionsSuivi = React.lazy(() => import('./pages/AcquisitionsSuivi'))
const AcquisitionsSignet = React.lazy(() => import('./pages/AcquisitionsSignet'))
const AdminAcquisitions = React.lazy(() => import('./pages/AdminAcquisitions'))
const AdminImportProfils = React.lazy(() => import('./pages/AdminImportProfils'))
const AdminCatalogueReglages = React.lazy(() => import('./pages/AdminCatalogueReglages'))
const AdminDocumentsGestion = React.lazy(() => import('./pages/AdminDocumentsGestion'))
const Depots = React.lazy(() => import('./pages/Depots'))
const SeriesManquants = React.lazy(() => import('./pages/SeriesManquants'))
const StatsHistorique = React.lazy(() => import('./pages/StatsHistorique'))
const AdminArticles = React.lazy(() => import('./pages/AdminArticles'))
const AdminAgendaPortail = React.lazy(() => import('./pages/AdminAgendaPortail'))
const AdminReglagesPortail = React.lazy(() => import('./pages/AdminReglagesPortail'))
const ATTENTE_PAGE = <div className="p-8 text-gray-500">Chargement…</div>
const AcquisitionsCommandes = React.lazy(() => import('./pages/AcquisitionsCommandes'))
const AcquisitionsFournisseurs = React.lazy(() => import('./pages/AcquisitionsFournisseurs'))
const AcquisitionsFactures = React.lazy(() => import('./pages/AcquisitionsFactures'))
const AcquisitionsSuggestions = React.lazy(() => import('./pages/AcquisitionsSuggestions'))
const SupportPage = React.lazy(() => import('./pages/Support'))
const PublicContact = React.lazy(() => import('./pages/PublicContact'))
const PublicAccessibilite = React.lazy(() => import('./pages/PublicAccessibilite'))
const PublicMentionsLegales = React.lazy(() => import('./pages/PublicMentionsLegales'))
const ActionCulturelle = React.lazy(() => import('./pages/ActionCulturelle'))
const PolitiqueDocumentaire = React.lazy(() => import('./pages/PolitiqueDocumentaire'))
const PlanningBridge = React.lazy(() => import('./pages/PlanningBridge'))
const Borne = React.lazy(() => import('./pages/Borne'))
const PublicApplication = React.lazy(() => import('./pages/PublicApplication'))
const Frequentation = React.lazy(() => import('./pages/Frequentation'))
const Exports = React.lazy(() => import('./pages/Exports'))
const Preferences = React.lazy(() => import('./pages/Preferences'))
const AvisModeration = React.lazy(() => import('./pages/AvisModeration'))
const RecherchePrets = React.lazy(() => import('./pages/RecherchePrets'))
const RechercheReservations = React.lazy(() => import('./pages/RechercheReservations'))
const PublicPage = React.lazy(() => import('./pages/PublicPage'))
const PublicActualites = React.lazy(() => import('./pages/PublicActualites'))
const PublicActualite = React.lazy(() => import('./pages/PublicActualites').then(m => ({ default: m.PublicActualite })))
const PublicBibliothequeFiche = React.lazy(() => import('./pages/PublicBibliothequeFiche'))
const PublicEvenement = React.lazy(() => import('./pages/PublicEvenement'))
import { PatronAuthProvider } from './contexts/PublicAuthContext'
import { useAuth } from './contexts/AuthContext'
import { SelectionProvider } from './contexts/SelectionContext'
import { ContextMenuProvider } from './components/ContextMenu'

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <PatronAuthProvider>
    <SelectionProvider>
    <ContextMenuProvider />
    <Suspense fallback={ATTENTE_PAGE}>
    <Routes>
      <Route path="/admin/fonds" element={<Layout><AdminFonds /></Layout>} />
      <Route path="/desherbage" element={<Layout><Desherbage /></Layout>} />
      <Route path="/login" element={<Login />} />
      <Route path="/borne" element={<Borne />} />
      <Route path="/poste-public" element={<Suspense fallback={ATTENTE_PAGE}><PostePublic /></Suspense>} />

      {/* Routes publiques : pas d'auth staff */}
      <Route path="/catalogue" element={<PublicLayout><PublicCatalogue /></PublicLayout>} />
      {/* Déclarée avant /catalogue/:id : le segment fixe doit l'emporter sur l'identifiant de notice */}
      <Route path="/catalogue/recherche-avancee" element={<PublicLayout><PublicRechercheAvancee /></PublicLayout>} />
      <Route path="/catalogue/:id" element={<PublicLayout><PublicNoticeFiche /></PublicLayout>} />
      <Route path="/ressources-en-ligne" element={<PublicLayout><PublicRessourcesEnLigne /></PublicLayout>} />
      <Route path="/articles" element={<PublicLayout><PublicIndexCentral /></PublicLayout>} />
      <Route path="/articles/veille/arret/:jeton" element={<PublicLayout><PublicIndexCentralVeilleArret /></PublicLayout>} />
      <Route path="/articles/:id" element={<PublicLayout><PublicIndexCentralReference /></PublicLayout>} />
      <Route path="/bibliotheque" element={<PublicLayout><PublicBibliotheque /></PublicLayout>} />
      <Route path="/expositions" element={<PublicLayout><PublicExpositions /></PublicLayout>} />
      <Route path="/carte" element={<PublicLayout><PublicCarte /></PublicLayout>} />
      <Route path="/expositions/:slug" element={<PublicLayout><PublicExposition /></PublicLayout>} />
      <Route path="/recherche-visuelle" element={<PublicLayout><PublicRechercheVisuelle /></PublicLayout>} />
      <Route path="/agenda" element={<PublicLayout><PublicAgenda /></PublicLayout>} />
      <Route path="/agenda/:id" element={<PublicLayout><PublicEvenement /></PublicLayout>} />
      <Route path="/actualites" element={<PublicLayout><PublicActualites /></PublicLayout>} />
      <Route path="/actualites/:slug" element={<PublicLayout><PublicActualite /></PublicLayout>} />
      <Route path="/bibliotheques/:slug" element={<PublicLayout><PublicBibliothequeFiche /></PublicLayout>} />
      <Route path="/mon-compte/login" element={<PublicLayout><PublicLogin /></PublicLayout>} />
      <Route path="/preinscription" element={<PublicLayout><PublicPreinscription /></PublicLayout>} />
      <Route path="/cas-login" element={<PublicLayout><CasLogin /></PublicLayout>} />
      <Route path="/patrimoine" element={<PublicLayout><PublicPatrimoine /></PublicLayout>} />
      <Route path="/mon-compte/mdp-oublie" element={<PublicLayout><PublicForgotPin /></PublicLayout>} />
      <Route path="/mon-compte/reset-mdp" element={<PublicLayout><PublicResetPin /></PublicLayout>} />
      <Route path="/mon-compte" element={<PublicLayout><PublicMonCompte /></PublicLayout>} />
      <Route path="/application" element={<PublicLayout><PublicApplication /></PublicLayout>} />
      <Route path="/contact" element={<PublicLayout><PublicContact /></PublicLayout>} />
      <Route path="/accessibilite" element={<PublicLayout><PublicAccessibilite /></PublicLayout>} />
      <Route path="/mentions-legales" element={<PublicLayout><PublicMentionsLegales /></PublicLayout>} />
      <Route path="/veille" element={<PublicLayout><PublicVeille /></PublicLayout>} />
      <Route path="/veille/abonnement" element={<PublicLayout><PublicVeilleAbonnement /></PublicLayout>} />
      <Route path="/veille/abonnement/confirmer/:token" element={<PublicLayout><PublicVeilleConfirme /></PublicLayout>} />
      <Route path="/veille/desinscription/:token" element={<PublicLayout><PublicVeilleDesinscription /></PublicLayout>} />
      <Route path="/veille/tarifs" element={<PublicLayout><PublicVeilleTarifs /></PublicLayout>} />
      <Route path="/veille/mon-abonnement" element={<PublicLayout><PublicVeilleMonAbonnement /></PublicLayout>} />
      <Route path="/veille/checkout/success" element={<PublicLayout><PublicVeilleCheckoutSuccess /></PublicLayout>} />
      <Route path="/veille/:id" element={<PublicLayout><PublicVeilleArticle /></PublicLayout>} />
      <Route path="/" element={<PublicLayout><PublicHome /></PublicLayout>} />
      {/* Pages CMS custom : préfixe /page/ pour éviter tout conflit avec les routes staff */}
      <Route path="/page/:slug" element={<PublicLayout><PublicPage /></PublicLayout>} />

      <Route path="/admin/*" element={
        <RequireAuth>
          <Layout>
            <AdminLayout>
              <Suspense fallback={ATTENTE_PAGE}>
              <Routes>
                <Route index element={<Navigate to="grilles" replace />} />
                <Route path="grilles" element={<GrilleList />} />
                <Route path="grilles/:id" element={<GrilleEditor />} />
                <Route path="facettes" element={<AdminFacettes />} />
                <Route path="regroupement-oeuvres" element={<AdminRegroupementOeuvres />} />
                <Route path="controle-integrite" element={<AdminControleIntegrite />} />
                <Route path="synonymes" element={<AdminSynonymes />} />
                <Route path="sso-cas" element={<AdminCasSso />} />
                <Route path="ead" element={<AdminEad />} />
                <Route path="rameau" element={<AdminRameau />} />
                <Route path="index-matieres" element={<AdminIndexMatieres />} />
                <Route path="rapports-programmes" element={<AdminRapportsPlanifies />} />
                <Route path="carto-stats" element={<AdminCartoStats />} />
                <Route path="utilisateurs" element={<AdminUtilisateurs />} />
                <Route path="habilitations" element={<AdminHabilitations />} />
                <Route path="annuaire" element={<AdminAnnuaire />} />
                <Route path="preinscriptions" element={<AdminPreinscriptions />} />
                <Route path="reinscriptions" element={<AdminReinscriptions />} />
                <Route path="fusion-usagers" element={<AdminFusionUsagers />} />
                <Route path="abonnements" element={<AdminAbonnements />} />
                <Route path="reseau" element={<AdminReseau />} />
                <Route path="parametres" element={<AdminParametres />} />
                <Route path="expositions" element={<AdminExpositions />} />
                <Route path="expositions/:id" element={<AdminExpositionEditor />} />
                <Route path="sites" element={<AdminSites />} />
                <Route path="catalog-sources" element={<AdminCatalogSources />} />
                <Route path="oai-sources" element={<AdminOaiSources />} />
                <Route path="rss-externes" element={<AdminRssExternes />} />
                <Route path="liens-casses" element={<AdminLiensCasses />} />
                <Route path="dam-contrats" element={<AdminDamContrats />} />
                <Route path="localisations" element={<AdminLocalisations />} />
                <Route path="migration" element={<AdminMigration />} />
                <Route path="reprise" element={<Suspense fallback={<div className="p-8 text-gray-300">Chargement…</div>}><AdminReprise /></Suspense>} />
                <Route path="cotes" element={<AdminCotes />} />
                <Route path="rfid" element={<AdminRfid />} />
                <Route path="sip2" element={<AdminSip2 />} />
                <Route path="site-public" element={<AdminPublicSite />} />
                <Route path="personnalisation" element={<AdminPersonnalisation />} />
                <Route path="portail/articles" element={<Suspense fallback={ATTENTE_PAGE}><AdminArticles /></Suspense>} />
                <Route path="portail/agenda" element={<Suspense fallback={ATTENTE_PAGE}><AdminAgendaPortail /></Suspense>} />
                <Route path="portail/reglages" element={<Suspense fallback={ATTENTE_PAGE}><AdminReglagesPortail /></Suspense>} />
                <Route path="pilotage-fonds" element={<AdminPilotageFonds />} />
                <Route path="rapports" element={<AdminRapports />} />
                <Route path="comptage-entrees" element={<AdminFrequentation />} />
                <Route path="frequentation" element={<Navigate to="/admin/comptage-entrees" replace />} />
                <Route path="compteur-entrees" element={<Navigate to="/admin/comptage-entrees" replace />} />
                <Route path="entrees" element={<Navigate to="/admin/comptage-entrees" replace />} />
                <Route path="notice-fields" element={<AdminNoticeFields />} />
                <Route path="pnb" element={<AdminPnb />} />
                <Route path="horaires" element={<AdminHoraires />} />
                <Route path="blocs-cms" element={<AdminBlocsCms />} />
                <Route path="media" element={<AdminMedia />} />
                <Route path="contributions" element={<AdminContributions />} />
                <Route path="notifications" element={<AdminNotifications />} />
                <Route path="fiche-lecteur" element={<AdminFicheLecteur />} />
                <Route path="regles-circulation" element={<AdminReglesCirculation />} />
                <Route path="rules" element={<AdminRules />} />
                <Route path="webhooks" element={<AdminWebhooks />} />
                <Route path="api-keys" element={<AdminApiKeys />} />
                <Route path="materiel" element={<AdminMaterielCategories />} />
                <Route path="types-doc" element={<AdminTypesDoc />} />
                <Route path="acquisitions" element={<AdminAcquisitions />} />
                <Route path="import-profils" element={<AdminImportProfils />} />
                <Route path="catalogue-reglages" element={<AdminCatalogueReglages />} />
                <Route path="documents-gestion" element={<AdminDocumentsGestion />} />
                <Route path="zones-locales-exemplaire" element={<AdminZonesLocales />} />
                <Route path="diagnostic" element={<AdminDiagnostic />} />
                <Route path="supervision-securite" element={<AdminSupervisionSecurite />} />
                <Route path="preprod" element={<AdminPreprod />} />
                <Route path="exploitation" element={<AdminExploitation />} />
                <Route path="veille" element={<AdminVeille />} />
                <Route path="menu" element={<AdminMenu />} />
                <Route path="modules" element={<AdminModules />} />
                <Route path="sru" element={<AdminSru />} />
                <Route path="thesaurus" element={<AdminThesaurus />} />
              </Routes>
              </Suspense>
            </AdminLayout>
          </Layout>
        </RequireAuth>
      } />

      <Route path="/*" element={
        <RequireAuth>
          <Layout>
            <Suspense fallback={ATTENTE_PAGE}>
            <Routes>
              <Route index element={<Dashboard />} />
              <Route path="dashboard" element={<Dashboard />} />
              <Route path="notices" element={<NoticeList />} />
              <Route path="notices/:id" element={<NoticeEditor />} />
              <Route path="recherche" element={<Navigate to="/notices" replace />} />
              <Route path="import" element={<Import />} />
              <Route path="convertisseur" element={<Convertisseur />} />
              <Route path="usagers" element={<UsagerList />} />
              <Route path="usagers/nouveau" element={<UsagerEditor />} />
              <Route path="usagers/:id" element={<UsagerEditor />} />
              <Route path="pret" element={<Circulation />} />
              <Route path="retour" element={<Circulation />} />
              <Route path="transits" element={<Circulation />} />
              <Route path="bibliobus" element={<Bibliobus />} />
              <Route path="doc" element={<Navigate to="/doc/fonctionnel" replace />} />
              <Route path="doc/fonctionnel" element={<Suspense fallback={ATTENTE_PAGE}><Doc tab="func" /></Suspense>} />
              <Route path="doc/technique" element={<Suspense fallback={ATTENTE_PAGE}><Doc tab="tech" /></Suspense>} />
              <Route path="doc/licence" element={<Suspense fallback={ATTENTE_PAGE}><Doc tab="licence" /></Suspense>} />
              <Route path="periodiques" element={<PeriodiquesListe />} />
              <Route path="periodiques/nouveau" element={<PeriodiquesNouvel />} />
              <Route path="periodiques/:id" element={<PeriodiqueFiche />} />
              <Route path="periodiques/:id/edit" element={<PeriodiquesEdit />} />
              <Route path="amendes" element={<Amendes />} />
              <Route path="autorites" element={<AutoriteList />} />
              <Route path="historique-catalogue" element={<HistoriqueCatalogue />} />
              <Route path="paniers" element={<PanierList />} />
              <Route path="paniers/:id" element={<PanierDetail />} />
              <Route path="paniers/:id/cotes" element={<CoteEditor />} />
              <Route path="reservations" element={<Reservations />} />
              <Route path="peb" element={<Peb />} />
              <Route path="recherche-prets" element={<RecherchePrets />} />
              <Route path="mailing" element={<Mailing />} />
              <Route path="circulation-outils" element={<CirculationOutils />} />
              <Route path="recherche-reservations" element={<RechercheReservations />} />
              <Route path="autorites/:id" element={<AutoriteEditor />} />
              <Route path="exemplaires" element={<RechercheExemplaire />} />
              <Route path="recherche-avancee" element={<RechercheAvancee />} />
              <Route path="recolement" element={<Recolement />} />
              <Route path="ressources-electroniques" element={<RessourcesElectroniques />} />
              <Route path="ressources-electroniques/:id" element={<RessourceElectronique />} />
              <Route path="index-central" element={<IndexCentral />} />
              <Route path="usages-electroniques" element={<EsrUsages />} />
              <Route path="catalogue-collectif" element={<EsrCatalogueCollectif />} />
              <Route path="circuits-universitaires" element={<EsrCircuits />} />
              <Route path="materiel" element={<MaterielInventaire />} />
              <Route path="materiel/calendrier" element={<MaterielCalendrier />} />
              <Route path="materiel/dashboard" element={<MaterielDashboard />} />
              <Route path="rapport-sll" element={<RapportSLL />} />
              <Route path="stats" element={<StatsBuilder />} />
              <Route path="analyse" element={<Suspense fallback={<div className="p-8 text-gray-300">Chargement…</div>}><Analyse /></Suspense>} />
              <Route path="rapport-mensuel" element={<RapportMensuel />} />
              <Route path="acquisitions" element={<AcquisitionsCommandes />} />
              <Route path="acquisitions/fournisseurs" element={<AcquisitionsFournisseurs />} />
              <Route path="acquisitions/factures" element={<AcquisitionsFactures />} />
              <Route path="acquisitions/suggestions" element={<AcquisitionsSuggestions />} />
              <Route path="acquisitions/suivi" element={<AcquisitionsSuivi />} />
              <Route path="acquisitions/signet" element={<AcquisitionsSignet />} />
              <Route path="depots" element={<Depots />} />
              <Route path="series-manquants" element={<SeriesManquants />} />
              <Route path="stats/historique" element={<StatsHistorique />} />
              <Route path="acquisitions/politique-documentaire" element={<PolitiqueDocumentaire />} />
              <Route path="support" element={<SupportPage />} />
              <Route path="action-culturelle" element={<ActionCulturelle />} />
              <Route path="planning" element={<PlanningBridge />} />
              <Route path="frequentation" element={<Frequentation />} />
              <Route path="exports" element={<Exports />} />
              <Route path="preferences" element={<Preferences />} />
              <Route path="securite-compte" element={<SecuriteCompte />} />
              <Route path="evolutions" element={<Evolutions />} />
              <Route path="feuille-de-route" element={<FeuilleDeRoute />} />
              <Route path="versions" element={<VersionsProduit />} />
              <Route path="formation" element={<Suspense fallback={null}><Formation /></Suspense>} />
              <Route path="avis-moderation" element={<AvisModeration />} />
              <Route path="rfid" element={<RfidPlatine />} />
              <Route path="kiosk" element={<Suspense fallback={ATTENTE_PAGE}><Kiosk /></Suspense>} />
              <Route path="pages" element={<AdminBlocsCms />} />
              <Route path="media" element={<AdminMedia />} />
              <Route path="parametres" element={<Navigate to="/admin" replace />} />
            </Routes>
            </Suspense>
          </Layout>
        </RequireAuth>
      } />
    </Routes>
    </Suspense>
  </SelectionProvider>
    </PatronAuthProvider>
  )
}
