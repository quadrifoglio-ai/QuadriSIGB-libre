# Reprise depuis Sierra : mode opératoire (rejouable)

Mode opératoire complet d'une reprise de données depuis un système Sierra/Innovative, pour la
**rejouer** (nouvel échantillon, montée à l'échelle, ou bascule de production). La chaîne
est **idempotente** : chaque étape peut être relancée sans créer de doublon (table
`migration_map`).

## 0. Contexte & spécificités de l'export (pièges connus)

- Catalogue **UNIMARC** (titre 200, ISBN 010), mais exporté d'un système **Sierra/Innovative**
  (anglo-saxon) → traits MARC21 normalisés par le moteur :
  - **encodage MARC-8** déclaré à tort UTF-8 (accent flottant `0xE2`+lettre) → transcodé Unicode ;
  - **ISBN parfois en zone 020** (en plus de 010) → pris en compte ;
  - **exemplaires embarqués en zone 945** (pas de fichier CSV à lien bib) → extraits vers le 995 ;
  - longueur de notice du leader en **caractères** (pas octets) → parseur tolérant (segmentation `0x1D`).
- **Périodiques** : l'export des états de collection (CSV, colonne `LIB HAS`) n'a **pas de lien
  bib** → rattachement à la notice de série par **corrélation de cote** (`CALL# = PER xxxx` =
  cote des exemplaires 945).
- **Autorités** : l'identifiant `$3` des zones 6XX/7XX est un **PPN IdRef** → aspiration via
  `idref.fr/<ppn>.rdf` (forme retenue + variantes + ARK BnF + ISNI).
- **Tables de codes locaux** (type d'exemplaire, type de lecteur, écoles, bibliothèque
  d'inscription) : les inventaires de champs fournis donnent souvent les **libellés sans les
  codes** → correspondance à établir avec l'établissement.
- **Usagers** : sur un échantillon de test, les données nominatives sont normalement
  **pseudonymisées** (ni nom, ni adresse, ni courriel).

Les fichiers d'un échantillon type : lots de notices `.out` (UNIMARC ISO 2709), un CSV
d'exemplaires, un CSV usagers, un export de transactions (prêts), un export de périodiques.
Les inventaires de champs et le plan de rangement fournis par l'établissement alimentent
`config/references.json` (localisations, tables de codes) et `config/conversion_rules.json`
(lots et règles de conversion).

## 1. Instance dédiée (démonstration / test)

Pile QuadriSIGB isolée, ports internes (non exposés), base neuve initialisée depuis le schéma
de la base de production (les migrations `init_db` tournent en idempotent par-dessus). Compte
admin par défaut `admin/admin` sur base fraîche, à changer dès que l'instance est exposée.

## 2. Chaîne, étape par étape

Toutes les routes sous `/api/migration` (admin catalogage) sauf mention. Format notices = `iso2709`.

1. **Localisations** (avant les exemplaires) — `POST /run-localisations` (CSV `code,libellé`
   issu du plan de rangement). Construit l'arbre `localisations_hier`.
   L'arbre parent/enfant est reconstruit depuis le **préfixe des codes** Sierra, les plans de
   rangement ne fournissant pas de hiérarchie explicite.
2. **Notices + exemplaires** — `POST /run` par lots ≤ 500, `format=iso2709`,
   `exemplaires_945=true`. Sans `lot_defaut`, le **routage en lot** se fait par localisation,
   selon les préfixes déclarés dans `config/routage_lots.json` : première règle qui correspond,
   sinon le lot de repli nommé dans ce même fichier. **Ce fichier est à réécrire au début de
   chaque reprise** — le moteur ne connaît aucun plan de rangement. S'il est absent, tout part
   dans le lot de repli, ce qui est le bon comportement quand la source porte déjà son lot en
   zone 990. L'alignement BnF + l'écrasement par zone suivent `conversion_rules.json` (champs
   protégés préservés). Avec `lot_defaut=1` (passe-plat), chargement rapide sans alignement.
   Les exemplaires sont extraits du 945, localisations résolues via `loc_map`.
3. **Enrichissement exemplaires** depuis le CSV d'exemplaires (jointure par n° d'exemplaire
   `.i…`) : total prêts, dernier retour, code de gestion. ⚠️ **Doit aller dans les champs dédiés**
   `nb_prets_total` / `date_derniere_circulation` / `code_gestion`, PAS dans `note_interne`.
4. **Usagers** — `POST /run-usagers` (CSV). + CSP (PCODE2) et statistiques en note.
5. **Prêts en cours** — `POST /run-prets` (CSV transactions). Lien lecteur `p…` ↔ exemplaire
   par n° Sierra `.i…` (table `exemplaire_item`).
6. **Périodiques** — charger d'abord les **notices de série** (leader pos.7 = `s`) via `/run`
   (+945), puis `POST /run-periodiques` (CSV) : rattachement par **cote PER**.
7. **Fournisseurs** — `POST /run-fournisseurs` (CSV). Idempotent par code source, à défaut par
   nom. À charger **avant les commandes**, qui s'y rattachent.
8. **Commandes d'acquisition** — `POST /run-commandes` (CSV, une ligne du fichier par ligne de
   commande, regroupée sur `commande_source_id`). L'en-tête et les lignes sont comptés
   séparément : une ligne sans prix ni titre part au rapport, le bon garde les autres. Chaque
   ligne engage une **notice d'acquisition** (`acq_notices`), reliée à la notice du catalogue
   quand l'export porte `notice_source_id`.
9. **Réservations en cours** — `POST /run-reservations` (CSV). Après les usagers et le
   catalogue. Le **rang de la file** vient de la source ; sans rang, la demande prend la fin de
   la file, dans l'ordre des lignes du fichier. Une demande déjà présente pour le même couple
   lecteur + document est retrouvée plutôt que doublée.
10. **Historique de circulation** — `POST /run-circulation` (CSV). Après les exemplaires et les
    usagers. Les natures de mouvement de la source sont traduites vers celles du journal ; une
    nature inconnue arrête la ligne, avec le libellé reçu en motif. Les mouvements dont le
    lecteur a déjà été effacé par Sierra sont repris **marqués anonymisés** : ils comptent dans
    l'activité sans rien dire de personne.
11. **Autorités** — `POST /api/autorites/backfill` (crée NP/NCA/NG depuis 6XX/7XX, dédup par
   identifiant) ; puis `POST /api/autorites/aspirer-idref?limit=N` (aspire IdRef : forme
   retenue, variantes/renvois, ARK BnF, ISNI). **IdRef limite le débit des rafales** → throttler
   (delay ≥ 0.4 s) et relancer par lots (idempotent : ne reprend que `idref IS NULL`).
   Disponible aussi en back-office : bouton *MAJ depuis IdRef/BnF*.
12. **Œuvres / Titres uniformes** — `POST /api/search/reindex-oeuvres` (crée les autorités TU
    et les liens `notice_oeuvre` — socle de la transition bibliographique).
13. **Réindexation Meili** — `POST /api/search/reindex` (configure les attributs filtrables +
    réindexe). Après un wipe+reload, **purger l'index** d'abord (documents fantômes des anciens
    identifiants) : `index.delete_all_documents()` puis reindex.

## 3. Réversibilité (export)

`POST /api/notices/export` `{notice_ids, format}` avec `format ∈ {unimarc, marc21, marcxml}`
→ UNIMARC ISO 2709 / MARC21 ISO 2709 / MARCXML. **Fonds compris** : les exemplaires (table
relationnelle) sont re-sérialisés en zones **995** (UNIMARC : `$e` localisation, `$d` section,
`$k` cote, `$f` code-barres, `$r` type, `$o` statut) et **852** (MARC21). Le stockage interne
reste relationnel (circulation/disponibilité) ; les 995/852 sont synthétisés à l'export.

## 4. Montée à l'échelle

- Notices+945 : lots de 500 (`MAX_RUN`). Passe-plat rapide ; **alignement BnF synchrone**
  ~100 s / 500 notices → sur un catalogue de plusieurs centaines de milliers de notices, la
  reprise alignée complète se planifie en phase projet.
- Aspiration IdRef : throttlée, étalée dans le temps (limite de débit de la source).

## 5. Correctifs moteur apportés

Lecteur ISO 2709 tolérant + MARC-8 ; extraction 945 → exemplaires ; routage en lots ;
`type_doc` fidèle UNIMARC (leader 6/7) + ENUM étendu ; chargeurs usagers/prêts/périodiques ;
backfill + aspiration IdRef des autorités ; renommage statut `desherbee` ; correctif
installation neuve `add_exemplaire_reservable` ; **export MARC réparé** (compatibilité pymarc 5).

## 6. À compléter avec l'établissement

Tables de codes locaux (type exemplaire/lecteur, écoles, bibliothèque) ; données nominatives
usagers ; réservations et leur rang, paniers, prêts secourus, historique complet (exportés à la
bascule) ; sources tierces éventuelles (autre logiciel métier, PNB-Dilicom).

## 7. Ajustements faits en scripts ponctuels — à industrialiser dans le moteur

⚠️ Plusieurs raffinements ont été obtenus par **scripts ponctuels sur la base**, **pas encore
dans les chargeurs `migration/`**. À porter dans le moteur **avant une reprise de production**,
sinon ils manqueront :

1. **Décomposition hiérarchique des localisations** (bibliothèque / section / localisation).
   `config/references.json` → `localisations` est un **arbre** (`code, libelle, parent` ;
   les racines sont les bibliothèques ; profondeur 1-5). Le chargeur actuel met la localisation
   **à plat** dans `exemplaires.localisation`. Bon comportement : peupler `sites` (racines),
   `refs_localisation` (triplets site/section/localisation — alimente les **listes déroulantes**
   du formulaire exemplaire) et renseigner `exemplaires.site_id / section / localisation` en
   remontant la chaîne `parent` (avec nettoyage du préfixe ancêtre pour des libellés courts).
   **Sans `refs_localisation` peuplé, le formulaire exemplaire retombe en texte libre.**
2. **Données de gestion exemplaire en champs dédiés** : l'enrichissement issu du CSV
   d'exemplaires (total prêts, dernier retour, code gestion) doit alimenter
   **`exemplaires.nb_prets_total`, `date_derniere_circulation`, `code_gestion`** (colonnes
   ajoutées à `init_db`), **PAS une note**. Le désherbage (`desherbage_predictor`) lit
   `nb_prets_total` + `date_derniere_circulation` (cumul source ajouté au comptage des prêts
   vivants).
3. **Type d'abonnement usager depuis `P TYPE`** (i-type lecteur Sierra) : le chargeur range le
   P TYPE dans une note ; bon comportement = créer un `types_abonnement` par code + assigner via
   `migration_map` (clé lecteur `p…`). La correspondance **code ↔ libellé** est le point à
   arrêter avec l'établissement. **Idem pour les types d'exemplaire** : ils confondent souvent
   **support / public / politique de prêt** → décomposer dans les champs dédiés QuadriSIGB
   (`pret_possible` / `reservable`, section, type court), plutôt que recopier l'héritage.
4. **Lien prêt ↔ usager** : `load_pret` ne relie qu'une fraction des prêts à l'usager quand la
   clé lecteur n'est pas résolue. À fiabiliser : résoudre l'usager via la clé lecteur `p…` +
   `migration_map`.
   ⚠️ **Format de clé exemplaire** : le CSV transactions porte `i16571836` (sans point) alors que
   `migration_map` stocke `.i…` (avec point) → normaliser (`lstrip('.')`). Sur un échantillon,
   usagers / exemplaires / transactions sont souvent des **sous-ensembles qui ne se recouvrent
   pas** → liens partiels même après normalisation.
5. **Identifiants source conservés** (déjà dans le moteur) : n° de notice Sierra en **001** +
   table `migration_map` (notice `.b`, exemplaire `.i`, usager, localisation) = correspondance
   pour le rapprochement. Recherche : `GET /api/notices/by-source/{id}`. Nouvelles notices :
   **001 auto** = n° QuadriSIGB.

**Limites propres à un échantillon de test** : noms et adresses des usagers **pseudonymisés** ;
prêts **courants uniquement** (pas d'historique → pas de date ni de lieu de retour ; la vue
« 3 derniers prêts » ne montre que le prêt en cours). Scripts ponctuels de référence, à
transformer en code moteur, dans `oneoff_reprise/` : `fix_localisations.py`, `fix_abo.py`
(ptype → abonnement), `reextract.py` (note → champs de gestion), `relink.py` (prêt ↔ usager).
