# Plan de développement — Regroupement par œuvre (FRBRisation à l'affichage)

Objectif : regrouper au catalogue public les différentes éditions / manifestations d'une même œuvre sous une entrée « œuvre », dérivé des données UNIMARC existantes, **sans refonte du modèle de données en LRM** (UNIMARC reste le socle). Un lecteur qui cherche un roman veut le roman, pas quatorze lignes qui décrivent quatorze tirages du même texte.

## Approche retenue
La FRBRisation est faite **à l'indexation**, sur les données déjà présentes : les éléments qui caractérisent l'œuvre (titre uniforme, date, auteur, catégorie) sont injectés dans le document indexé quand ils sont disponibles, au service de la recherche, sans décrire exhaustivement le modèle œuvre/expression. C'est le compromis qui donne le bénéfice visible au lecteur sans imposer un rechantier de catalogage.

## Socle existant (réutilisable)
- Données UNIMARC éclatées : `notices` → `zones` → `sous_zones` (`api/init_db.py` l.20-54). Zone 500 (titre uniforme) parsée et exportable (`export_router.py:171`). Zones de lien 461/463/464 parsées. Points d'accès auteur 700/701.
- Autorités (`api/init_db.py` l.880-940) : type **'TU' (Titre Uniforme / Œuvre) déjà dans l'enum**, champs `idref`, `bnf_id`, `isni` ; table de liens `zone_autorite_links`.
- Indexation Meilisearch : `api/search_sync.py` (`build_document` l.52-135, `configure_index`).
- API publique : `api/routers/opac.py` (`/api/public/catalogue` l.101-202, détail notice l.255-365).
- Frontend : `frontend/src/pages/PublicCatalogue.tsx` (liste, rendu hits l.407-439), `PublicNoticeFiche.tsx` (détail).

## Trous à combler
1. Aucune clé d'œuvre (`work_key`) ni clustering.
2. Autorités TU jamais alimentées depuis les zones 500.
3. Meili : pas de champ de regroupement ni paramètre `distinct`.
4. Aucun affichage « autres éditions de cette œuvre ».

## Stratégie de clé d'œuvre (avec repli et prudence)
- **Niveau 1 (fiable)** : point d'accès auteur lié à une autorité avec `idref`/`bnf_id` **+** titre uniforme (zone 500) → `work_key = identifiant autorité + titre uniforme normalisé`.
- **Niveau 2 (repli)** : hash déterministe de `auteur principal (forme retenue) + titre uniforme (500) ou à défaut titre propre (200a)`, normalisé (minuscules, sans accents/diacritiques, articles initiaux retirés, ponctuation neutralisée).
- **Règle d'or : sous-regrouper plutôt que mal regrouper.** En cas de doute → notice laissée seule (pas de `work_key` partagée). Override manuel staff possible (fusion/séparation).

## Phases
| # | Lot | Fichiers | Effort |
|---|---|---|---|
| 1 | Colonne `work_key` sur `notices` + service de calcul + recalcul par lot | `init_db.py`, `api/services/work_key.py` (nouveau) | 2-3 j |
| 2 | `work_key` indexé Meili + `distinct` + facette | `search_sync.py` | 1 j |
| 3 | Regroupement dans la recherche publique + endpoint « éditions d'une œuvre » | `opac.py` | 2 j |
| 4 | Frontend : liste regroupée + bloc « autres éditions » sur la notice | `PublicCatalogue.tsx`, `PublicNoticeFiche.tsx` | 2-3 j |
| 5 | *(optionnel)* peupler les autorités TU depuis les 500 + alignement IdRef/BnF | importers + harvest | 3-4 j |
| — | Tuning qualité + tests sur données réelles + **doc in-app (Doc.tsx)** | | 2-3 j |

**v1 (phases 1-4 + tuning) : ~10-12 j.** Phase 5 : +3-4 j.

## Dépendance à la qualité des données
La qualité du regroupement dépend de la présence de titres uniformes et de liens d'autorité dans les données. Catalogue dérivé BnF : bon. Notices anciennes pauvres : le repli par hash fait l'essentiel, pas tout. Cette limite se dit telle quelle, elle ne se maquille pas.

## Garde-fous
- Branche `feat/regroupement-oeuvres` (jamais de nom d'établissement dans le code, les branches ou les commits).
- Doc in-app livrée avec la fonctionnalité (`Doc.tsx`).
- UNIMARC reste le socle ; compatibilité import/export garantie.
