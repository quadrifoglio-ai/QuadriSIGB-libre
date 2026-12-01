# QuadriSIGB — Sauvegarde, restauration et plan de reprise d'activité (PRA)

> La chaîne complète, avec les fichiers déposés, la configuration, le code, la copie quotidienne
> chez le client et le chiffrement au repos, se trouve dans `exploitation/README.md`. Ce document
> décrit la sauvegarde de la seule base par `backup_chiffre.sh`.

Ce document décrit la politique de sauvegarde de la base de production
QuadriSIGB, la procédure de restauration vérifiée, et le plan de reprise
d'activité (PRA). Il accompagne les scripts d'exploitation du dossier
`scripts/` :

| Script | Rôle |
|---|---|
| `backup_chiffre.sh` | Sauvegarde quotidienne chiffrée, à rétention |
| `restaurer_verifier.sh` | Restauration + vérification d'intégrité sur base isolée |

## 1. Politique de sauvegarde

- **Fréquence** : quotidienne (cron, 02h30 par défaut).
- **Portée** : dump logique complet de la base MariaDB
  (`mysqldump --single-transaction --quick --routines --triggers --events`),
  cohérent transactionnellement, incluant procédures stockées, déclencheurs
  et événements planifiés.
- **Compression** : gzip.
- **Chiffrement applicatif** : chaque sauvegarde est chiffrée avant écriture
  sur disque, avec `age` (asymétrique, clé publique du destinataire) si
  disponible, sinon `gpg --symmetric --cipher-algo AES256` (passphrase).
  La clé/passphrase est lue depuis l'environnement et n'apparaît jamais en
  clair dans les scripts, la crontab ou les journaux.
- **Intégrité** : un condensé SHA-256 (`.sha256`) est écrit à côté de chaque
  sauvegarde et vérifié à la restauration.
- **Rétention** : 15 jours glissants (paramétrable via
  `BACKUP_RETENTION_DAYS`). Les sauvegardes plus anciennes sont supprimées
  automatiquement, condensé compris.
- **Journalisation** : chaque exécution produit un journal horodaté
  (début/fin, taille, empreinte, rotation).

### Double chiffrement

La cible « doublement chiffrée » est atteinte par deux couches
indépendantes :

1. **Chiffrement applicatif du dump** — assuré par `backup_chiffre.sh`
   (age ou gpg AES256). C'est la couche maîtrisée et testée ici.
2. **Chiffrement du volume de stockage** — chiffrement au repos du disque
   hébergeant `BACKUP_DIR` (LUKS/dm-crypt sur le serveur, ou chiffrement
   côté hébergeur). Cette couche relève de l'infrastructure et se configure
   au déploiement.

La première couche protège la sauvegarde même exfiltrée hors du serveur
(transfert, stockage tiers) ; la seconde protège l'ensemble du support.

### Emplacement et externalisation

- Répertoire local : `BACKUP_DIR` (défaut `/var/backups/quadrisigb`).
- Externalisation recommandée : réplication chiffrée vers un second site
  (rsync/rclone vers un stockage objet ou un serveur de secours). Le fichier
  étant déjà chiffré applicativement, il peut transiter et résider sur un
  stockage tiers sans exposition du contenu.

## 2. Procédure de restauration

La restauration s'effectue **toujours sur une base cible isolée**, jamais sur
la production. `restaurer_verifier.sh` refuse explicitement une cible égale à
la production.

```bash
TARGET_CONTAINER=quadrisigb-db-restore \
TARGET_DB=quadrisigb_restore_test \
TARGET_PASS='<mdp base cible>' \
BACKUP_PASSPHRASE='<passphrase>' \
  scripts/restaurer_verifier.sh /var/backups/quadrisigb/qsigb-AAAAMMJJ-HHMMSS.sql.gz.gpg
```

Le script :

1. vérifie l'empreinte SHA-256 du fichier chiffré ;
2. déchiffre puis décompresse le dump ;
3. crée la base cible isolée et y restaure le dump ;
4. dresse la liste des tables et le nombre de lignes par table ;
5. compare aux comptages de référence si `EXPECTED_COUNTS` est fourni ;
6. produit un rapport markdown horodaté dans `REPORT_DIR`.

## 3. Plan de reprise d'activité (PRA)

**Objectif de temps de reprise (RTO) : 4 heures**, mesuré par `exploitation/restaurer.sh`, qui compare chaque restauration à cet objectif.
**Objectif de point de reprise (RPO) : 24 heures** (dernière sauvegarde
quotidienne).

Procédure de bascule vers l'environnement de secours :

1. **Constat et décision** — déclaration de sinistre, décision de bascule.
2. **Provisionnement du socle** — instancier la pile QuadriSIGB sur le
   serveur de secours à partir de `docker-compose.yml` (base MariaDB,
   Meilisearch, API, frontend). L'infrastructure cible est un serveur dédié
   au client, conforme à l'hébergement contractuel.
3. **Récupération de la dernière sauvegarde valide** — rapatrier depuis le
   stockage externalisé la sauvegarde la plus récente et son `.sha256`.
4. **Restauration vérifiée** — exécuter `restaurer_verifier.sh` vers la base
   du serveur de secours ; contrôler le rapport (empreinte vérifiée,
   comptages conformes, verdict RÉUSSI).
5. **Réindexation** — reconstruire l'index Meilisearch depuis la base
   restaurée (les données sources font foi ; l'index est reconstructible).
6. **Restauration des fichiers** — restaurer le volume `uploads/`
   (numérisations, pièces jointes) depuis sa propre sauvegarde.
7. **Bascule réseau** — repointer le nom de domaine / le reverse-proxy vers
   le serveur de secours ; renouveler les certificats TLS si nécessaire.
8. **Recette de reprise** — contrôles fonctionnels : authentification,
   catalogue public, circulation (prêt/retour), édition d'une notice.
9. **Communication** — information des utilisateurs et de l'acheteur.

## 4. Tests de restauration et de PRA

- **Test de restauration** : cadence recommandée **mensuelle**. Exécuter
  `restaurer_verifier.sh` sur la dernière sauvegarde vers une base isolée et
  archiver le rapport produit. Un test de restauration réussi vaut preuve que
  la chaîne sauvegarde → chiffrement → déchiffrement → restauration est
  opérationnelle.
- **Test de PRA complet** : cadence recommandée **semestrielle**. Dérouler la
  procédure de bascule de bout en bout sur un environnement de secours et
  mesurer le temps de reprise réel par rapport au RTO de 4 h.
- **Procès-verbaux** : chaque test donne lieu à un procès-verbal horodaté
  (voir `PV_test_restauration.md`), archivé avec les rapports de restauration.
  Ces PV sont produits à partir de l'exécution réelle des scripts, jamais
  rédigés a priori.

## 5. Variables d'environnement (référence rapide)

Sauvegarde (`backup_chiffre.sh`) : `DB_PASS` (requis), `DB_CONTAINER`,
`DB_NAME`, `DB_USER`, `BACKUP_DIR`, `BACKUP_RETENTION_DAYS`,
`BACKUP_AGE_RECIPIENT` **ou** `BACKUP_PASSPHRASE`.

Restauration (`restaurer_verifier.sh`) : `TARGET_PASS` (requis),
`TARGET_CONTAINER`/`TARGET_HOST`/`TARGET_PORT`, `TARGET_DB`, `TARGET_USER`,
`BACKUP_PASSPHRASE` **ou** `BACKUP_AGE_IDENTITY`, `REPORT_DIR`,
`EXPECTED_COUNTS`.

Aucun secret ne doit être écrit en dur : utiliser un fichier
d'environnement à droits `600` chargé par le cron ou un `EnvironmentFile`
systemd.
