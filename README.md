# QuadriSIGB

QuadriSIGB est un système intégré de gestion de bibliothèque, édité par Quadrifoglio.ai et publié sous licence libre AGPL 3. Une seule application réunit l'outil des bibliothécaires, le catalogue public et le site de la bibliothèque. L'interface est écrite en React et TypeScript, l'API en Python avec FastAPI ; MariaDB conserve les données et Meilisearch sert la recherche.

Une instance de démonstration est en ligne : https://quadrisigb.quadrifoglio.ai.

## Fonctions

- Catalogage UNIMARC complet : grilles paramétrables, autorités, dérivation par Z39.50 et SRU depuis la BnF, notices analytiques, étiquettes, récolement.
- Circulation : prêt, retour, prolongation, réservation, transit entre sites, pertes et réclamations.
- Lecteurs : familles, abonnements, porte-monnaie, amendes, marqueurs, carte au format PDF.
- Périodiques, avec un bulletinage à plusieurs modèles de parution.
- Acquisitions : fournisseurs, commandes, factures, budgets, suggestions des lecteurs, échanges EDI.
- Action culturelle, prêt de matériel, politique documentaire.
- Statistiques à la demande, rapport mensuel et rapport annuel au Service du livre et de la lecture.
- Import et export UNIMARC en ISO 2709 et MarcXML, avec dédoublonnage par ISBN, et une chaîne de reprise de données depuis Sierra.
- Serveur SIP2 pour les automates de prêt et encodage RFID.
- Catalogue public avec compte lecteur et réservation en ligne, site public administrable, application installable sur téléphone.
- Postes publics d'accès à Internet, démarrés par le réseau.
- Administration : utilisateurs, sites, authentification unique OIDC, annuaire LDAP, clés d'API, second facteur.

L'aide en ligne de l'application décrit chaque écran. Le dossier `docs/` rassemble les notes destinées aux développeurs.

## Installation

### Prérequis

- Un serveur Linux 64 bits avec Docker 24 ou plus récent et son module `compose`. Le script `install.sh` installe Docker lui-même sur un serveur Debian ou Ubuntu vierge.
- Deux processeurs et 4 Go de mémoire au moins. L'API charge un modèle de recherche sémantique au démarrage.
- 25 Go d'espace disque libre. L'image de l'API pèse environ 6 Go une fois construite, et sa construction en demande nettement plus. Il faut ajouter la place de la base et de l'index de recherche, qui grandissent avec le catalogue.
- Pour une installation publique, un nom de domaine qui pointe vers le serveur et les ports 80 et 443 ouverts : `install.sh` obtient alors le certificat TLS auprès de Let's Encrypt.

### Installation automatique

Le script `install.sh` peut installer QuadriSIGB sur un serveur Debian ou Ubuntu vierge, certificat TLS compris :

```bash
curl -sSL https://raw.githubusercontent.com/quadrifoglio-ai/QuadriSIGB-libre/main/install.sh \
  | bash -s -- --domain sigb.mabibliotheque.fr --email admin@mabibliotheque.fr --nom "Bibliothèque municipale"
```

### Installation à la main

Copiez `.env.example` en `.env`, remplacez chaque valeur `changeme` par un secret de votre choix, puis lancez la pile :

```bash
docker compose up -d
```

L'API crée et met à jour le schéma de la base à chaque démarrage. Les fichiers `docker-compose.*.yml` ajoutent des services facultatifs : serveur Z39.50, index OpenSearch, tableaux de bord Metabase, chiffrement de la base sur le disque.

## Licence

QuadriSIGB est distribué sous la licence publique générale GNU Affero, version 3, dont le fichier `LICENSE` donne le texte intégral. Le fichier `NOTICE` énumère les mentions que toute redistribution doit conserver, ainsi que les composants tiers et leurs licences.

## Contact

Quadrifoglio.ai assure l'hébergement, la reprise des données, la formation et la maintenance de QuadriSIGB pour les bibliothèques qui le souhaitent : olivier@quadrifoglio.ai.
