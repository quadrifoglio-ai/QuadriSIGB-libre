# Dictionnaire de données — vues analytiques (couche décisionnelle ouverte)

Ces vues SQL aplatissent les données du SIGB, **y compris l'UNIMARC** (normalement stocké en `zones`/`sous_zones`), en colonnes étiquetées en clair. Elles sont conçues pour être interrogées par un outil de BI tiers (Metabase, Apache Superset) **en lecture seule**, sans connaître les codes UNIMARC.

- Compte de lecture seule dédié : `bi_readonly` (SELECT sur les seules vues, aucun accès aux tables sources, aucune écriture).
- (Re)génération : `POST /api/search/vues-analyse` ou `python3 -m services.analytics_views`.
- Connexion BI : hôte de la base, base `quadrisigb_db`, utilisateur `bi_readonly`.

## Vues disponibles

### `v_prets_analyse`
Un enregistrement par prêt. Croise catalogue, exemplaire, usager, temps et réseau.

| Colonne | Type |
|---|---|
| `date_pret` | date |
| `statut_pret` | enum |
| `nb_prolongations` | int |
| `mois` | int |
| `annee` | int |
| `trimestre` | varchar |
| `jour_semaine` | varchar |
| `heure_pret` | int |
| `en_retard` | varchar |
| `duree_pret_jours` | int |
| `section` | varchar |
| `type_doc` | varchar |
| `mode_acquisition` | enum |
| `cote` | varchar |
| `localisation` | varchar |
| `debut_cote` | varchar |
| `fonds` | varchar |
| `prix` | decimal |
| `annee_acquisition` | int |
| `titre` | mediumtext |
| `auteur` | text |
| `editeur` | text |
| `date_publication` | text |
| `collection_editoriale` | text |
| `sujet_principal` | text |
| `langue` | text |
| `type_usager` | enum |
| `tranche_age` | varchar |
| `public_cible` | varchar |
| `ville_usager` | varchar |
| `cp_usager` | varchar |
| `type_abonnement` | varchar |
| `site_pret` | varchar |
| `site_exemplaire` | varchar |

### `v_retours_analyse`
Un enregistrement par retour effectif (durée de prêt, retard).

| Colonne | Type |
|---|---|
| `date_retour` | date |
| `mois` | int |
| `annee` | int |
| `trimestre` | varchar |
| `jour_semaine` | varchar |
| `duree_pret_jours` | int |
| `en_retard` | varchar |
| `nb_prolongations` | int |
| `section` | varchar |
| `type_doc` | varchar |
| `mode_acquisition` | enum |
| `cote` | varchar |
| `localisation` | varchar |
| `debut_cote` | varchar |
| `fonds` | varchar |
| `titre` | mediumtext |
| `auteur` | text |
| `editeur` | text |
| `date_publication` | text |
| `collection_editoriale` | text |
| `sujet_principal` | text |
| `langue` | text |
| `type_usager` | enum |
| `tranche_age` | varchar |
| `public_cible` | varchar |
| `ville_usager` | varchar |
| `cp_usager` | varchar |
| `type_abonnement` | varchar |
| `site_pret` | varchar |
| `site_exemplaire` | varchar |

### `v_exemplaires_analyse`
État du fonds : un enregistrement par exemplaire vivant, avec ses axes bibliographiques.

| Colonne | Type |
|---|---|
| `section` | varchar |
| `type_doc` | varchar |
| `mode_acquisition` | enum |
| `cote` | varchar |
| `localisation` | varchar |
| `debut_cote` | varchar |
| `fonds` | varchar |
| `statut_exemplaire` | enum |
| `pretable` | varchar |
| `reservable` | varchar |
| `prix` | decimal |
| `date_acquisition` | date |
| `annee_acquisition` | int |
| `titre` | mediumtext |
| `auteur` | text |
| `editeur` | text |
| `date_publication` | text |
| `collection_editoriale` | text |
| `sujet_principal` | text |
| `langue` | text |
| `type_notice` | enum |
| `site` | varchar |

### `v_notices_analyse`
Un enregistrement par notice valide, avec nombre d'exemplaires.

| Colonne | Type |
|---|---|
| `type_doc` | enum |
| `annee_creation` | int |
| `mois_creation` | int |
| `titre` | mediumtext |
| `auteur` | text |
| `editeur` | text |
| `date_publication` | text |
| `collection_editoriale` | text |
| `sujet_principal` | text |
| `langue` | text |
| `nb_exemplaires` | bigint |

### `v_reservations_analyse`
Un enregistrement par réservation.

| Colonne | Type |
|---|---|
| `statut_resa` | enum |
| `date_resa` | date |
| `mois` | int |
| `annee` | int |
| `jour_semaine` | varchar |
| `section` | varchar |
| `type_doc` | varchar |
| `mode_acquisition` | enum |
| `localisation` | varchar |
| `debut_cote` | varchar |
| `fonds` | varchar |
| `titre` | mediumtext |
| `auteur` | text |
| `editeur` | text |
| `date_publication` | text |
| `collection_editoriale` | text |
| `sujet_principal` | text |
| `langue` | text |
| `type_usager` | enum |
| `tranche_age` | varchar |
| `public_cible` | varchar |
| `ville_usager` | varchar |
| `cp_usager` | varchar |
| `type_abonnement` | varchar |
| `site_resa` | varchar |

### `v_usagers_analyse`
Un enregistrement par usager inscrit.

| Colonne | Type |
|---|---|
| `type_usager` | enum |
| `ville` | varchar |
| `code_postal` | varchar |
| `date_inscription` | date |
| `annee_inscription` | int |
| `mois_inscription` | int |
| `statut_abo` | varchar |
| `tranche_age` | varchar |
| `public_cible` | varchar |
| `type_abonnement` | varchar |
| `actif` | tinyint |
| `site_inscription` | varchar |
