# Journal des versions

Chaque version porte une balise de même numéro dans le dépôt. L'écran « Versions du produit » lit ce fichier.

## 1.3.0 (2026-11-18)

- Annuaires : connexion des agents par un annuaire LDAP ou Active Directory, et sur option celle des lecteurs, avec rattachement sur l'identifiant immuable de l'entrée.
- Annuaires : correspondance des groupes vers les profils d'habilitation ; le mot de passe du compte de service, chiffré au repos, ne part jamais vers un serveur saisi à l'écran.
- Prêt numérique : emprunt depuis le portail, retour anticipé, quotas, licences et échéances, avec le hub Dilicom ou un hub de démonstration.
- Prêt numérique : emprunts et retours sûrs face aux appels simultanés ; une licence que le hub a pu délivrer lui revient quand le prêt échoue.
- Prêt numérique : rattachement d'un livre numérique acquis chez Dilicom à une notice du catalogue, par exemple une notice dérivée de la BnF, et détachement ; la synchronisation met ensuite à jour cet exemplaire sans créer d'autre notice.
- Transition bibliographique : onglet Œuvre au catalogage, œuvres et expressions selon le modèle LRM, points d'accès RDA-FR en UNIMARC.
- Reprise : œuvres et expressions de PMB versées dans le regroupement par œuvre.
- Faible débit : pages chargées à la demande, préchargement borné au socle de l'application.
- Accessibilité du portail : titres de page, boutons nommés et agrandis, focus visible, lecture sur petit écran.
- Poste public sous Windows : installation sur les postes existants, service local sous le compte système, session verrouillée, réglages et secret hors de portée du public.
- Catalogue public : routes anonymes bornées, total et pagination au-delà de 500 notices, panne du moteur de recherche signalée.
- Circulation : l'action attribuée au document au retour est nommée et affichée.

## 1.2.0 (2026-11-06)

- Navette : lieu de retour imposé selon le type de document, avec ou sans circulation par la navette.
- Navette : mise en route d'un document sans réservation, à l'unité ou depuis un panier.
- Navette : arrivée d'un transit sans validation manuelle, selon un réglage et une durée de route.
- Circulation : lieu actuel et transfert en cours visibles au guichet et au portail.
- Notices : vidéos, bandes-annonces et extraits saisis ou rapatriés d'une source réglable, affichés au portail.
- Reprise : connecteur à partir d'exports tabulaires et ISO 2709, avec correspondance réglable à l'écran.
- Produit : écran des versions et de leur journal, feuille de route éditable et publiée.
- Droits : les écritures à simple identité passent sous un droit de module, par une table centrale.
- Droits : la date de retour d'une carte fermée ne change plus, sauf au report général d'une fermeture.
- Sécurité : les modules ouverts dans un cadre reçoivent un jeton d'une minute à la place du jeton de session.
- Sécurité : jeton d'agent en liste d'autorisation, sorties réseau contrôlées, fiches d'exemplaire fermées aux visiteurs.
- Interface : retrait des fenêtres natives du navigateur dans le back-office.
- Réseau : bibliothèques, périmètre des agents et cartes de lecteur par site.
- Reprise : console de reprise et de fusion de plusieurs bases, avec compte rendu conservé.
- Catalogue et acquisitions : réception complète, relances, bons de commande réglables, profils d'import, dépôts.
- Circulation et communication : responsables, regroupement par famille, sélection des relances, mode de secours.
- Portail : articles avec circuit de validation, agenda, connecteurs de ressources numériques, application installable.
- Espace public numérique : ouverture de session, réservation par le lecteur, profils, impression et crédits.

## 1.1.0 (2026-11-05)

- Exploitation : second facteur par classe de compte, plages du guichet, rapport de suivi, archive de réversibilité.
- Exploitation : le numéro de version vient d'une source unique, reprise par l'API et par l'interface.
