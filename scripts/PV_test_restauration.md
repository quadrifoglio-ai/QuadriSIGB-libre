# Procès-verbal de test de restauration de sauvegarde — QuadriSIGB

Ce procès-verbal atteste d'un test de restauration de sauvegarde réalisé de
bout en bout, à partir de l'exécution réelle des scripts d'exploitation
`scripts/backup_chiffre.sh` et `scripts/restaurer_verifier.sh`. Les valeurs
consignées ci-dessous sont celles relevées lors de l'exécution.

## 1. Identification

| Élément | Valeur |
|---|---|
| Objet | Test de restauration + vérification d'intégrité d'une sauvegarde chiffrée |
| Date et heure d'exécution (UTC) | 2026-07-21, sauvegarde à 10:40:12Z, restauration vérifiée à 10:40:57Z |
| Logiciel | QuadriSIGB (SIGB) |
| Scripts exercés | `scripts/backup_chiffre.sh`, `scripts/restaurer_verifier.sh` |

## 2. Environnement

Le test porte sur **la base réelle de la plateforme de démonstration de
QuadriSIGB** : un jeu de données réel et multi-modules (notices, exemplaires,
prêts, usagers, autorités, périodiques, réservations, action culturelle,
désherbage, matériel, etc.), représentatif du fonctionnement du logiciel en
service. Cette base de démonstration est distincte de toute base de production ;
elle en constitue un support de test réaliste et représentatif. La restauration vise une base cible distincte de la base
source ; par conception, une base en service n'est jamais la cible d'une
restauration (garde-fou du script).

- **Base source** : conteneur MariaDB 10.6 éphémère, dédié au test, chargé
  à partir du dump de la base `quadrisigb_db` de la plateforme de
  démonstration.
- **Base cible de restauration** : second conteneur MariaDB 10.6 éphémère,
  strictement isolé de la source (aucun risque d'écrasement de la source ni
  d'une production).
- **Schéma et données** : schéma complet de QuadriSIGB, soit **139 tables de
  base** et 6 vues analytiques, portant **541 985 lignes** réparties sur
  l'ensemble des modules. 70 tables sont porteuses de données ; les 69 tables
  restantes sont vides côté source.
- Les deux conteneurs éphémères ont été **détruits** à l'issue du test.

## 3. Sauvegarde produite

| Élément | Valeur |
|---|---|
| Fichier | `qsigb-20260721-104012.sql.gz.gpg` |
| Méthode | `mysqldump --single-transaction --quick --routines --triggers --events`, puis gzip, puis chiffrement |
| Chiffrement applicatif | `gpg --symmetric --cipher-algo AES256` (passphrase lue depuis l'environnement, jamais en dur) |
| Taille du fichier chiffré | 12 942 674 octets |
| Empreinte SHA-256 | `6826c10d116f80bc1eac9af050c8ca89d59ca0a849b88d80118cf1eaaab168ff` |
| Durée de la sauvegarde | 2 s |
| Rétention appliquée | 15 jours (rotation automatique) |

L'empreinte SHA-256 a été écrite dans un fichier `.sha256` accompagnant la
sauvegarde, conformément à la politique de sauvegarde.

## 4. Restauration et vérification

| Élément | Valeur |
|---|---|
| Empreinte SHA-256 recalculée avant restauration | `6826c10d116f80bc1eac9af050c8ca89d59ca0a849b88d80118cf1eaaab168ff` |
| Empreinte vérifiée | **OUI** (identique à l'empreinte de référence) |
| Déchiffrement | gpg AES256 — réussi |
| Taille du dump SQL déchiffré | 33 425 023 octets |
| Base cible | `quadrisigb_restore_test` (isolée) |
| Durée de restauration | 6 s |
| Tables restaurées | 139 |
| Total de lignes restaurées | 541 985 |
| Écarts de comptage source ↔ restauration | 0 |

## 5. Contrôle des comptages avant / après

Le nombre de lignes de **chacune des 139 tables** de la base source a été
comparé au nombre de lignes de la base restaurée. **Tous les comptages
coïncident** (0 écart). Les 69 tables vides côté source sont également
restaurées vides (0 = 0). Le tableau ci-dessous détaille les tables porteuses
de données.

| Table | Avant (source) | Après (restauration) | Concordance |
|---|---:|---:|:--:|
| sous_zones | 348 736 | 348 736 | OK |
| zones | 145 571 | 145 571 | OK |
| prets | 15 193 | 15 193 | OK |
| exemplaires | 7 138 | 7 138 | OK |
| desherbage_scores | 7 138 | 7 138 | OK |
| notices | 6 100 | 6 100 | OK |
| notice_embeddings | 6 100 | 6 100 | OK |
| notice_oeuvre | 2 753 | 2 753 | OK |
| autorites | 1 332 | 1 332 | OK |
| periodiques_numeros | 471 | 471 | OK |
| usagers | 204 | 204 | OK |
| liens_856_verif | 204 | 204 | OK |
| reservations | 150 | 150 | OK |
| parametres_globaux | 134 | 134 | OK |
| localisations_hier | 110 | 110 | OK |
| amendes | 80 | 80 | OK |
| refs_localisation | 77 | 77 | OK |
| grille_sous_zones | 63 | 63 | OK |
| horaires | 61 | 61 | OK |
| materiel_reservations | 60 | 60 | OK |
| materiel_items | 41 | 41 | OK |
| grille_zones | 32 | 32 | OK |
| autorite_sous_zones | 18 | 18 | OK |
| zone_autorite_links | 16 | 16 | OK |
| types_doc_exemplaire | 13 | 13 | OK |
| opac_champs_notice | 12 | 12 | OK |
| ac_evenements | 11 | 11 | OK |
| search_facets | 10 | 10 | OK |
| notification_templates | 10 | 10 | OK |
| periodiques_frequences | 9 | 9 | OK |

## 6. Verdict

**RÉUSSI.**

La sauvegarde chiffrée a été restaurée à l'identique sur une base isolée :
l'empreinte SHA-256 est vérifiée, le déchiffrement et la restauration ont
abouti, et l'intégralité des comptages de lignes coïncide entre la source et
la base restaurée (139 tables, 541 985 lignes, 0 écart).

## 7. Portée et limites

- Ce procès-verbal porte sur la chaîne de sauvegarde et de restauration de la
  base. Le test de reprise d'activité (PRA) complet — provisionnement du socle
  sur serveur de secours, réindexation Meilisearch, restauration des fichiers
  `uploads/`, bascule réseau — se déroule selon la procédure décrite dans
  `README_sauvegarde_pra.md`, avec un objectif de temps de reprise de 72 h.
- Le « double chiffrement » recouvre deux couches indépendantes : le
  chiffrement applicatif du dump (couche exercée et vérifiée ici, gpg AES256)
  et le chiffrement au repos du support de stockage des sauvegardes, qui
  relève de l'infrastructure d'hébergement.
- Test reproductible : réexécuter `backup_chiffre.sh` puis
  `restaurer_verifier.sh` régénère une sauvegarde, son empreinte et un rapport
  de restauration horodaté.
