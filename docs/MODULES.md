# Modules optionnels — comment ça marche, comment en ajouter

Certaines fonctions de QuadriSIGB ne concernent qu'une partie des bibliothèques.
Elles sont regroupées en **modules optionnels, éteints par défaut**, qu'un
administrateur général active depuis *Administration → Modules optionnels*.

Ce document dit où sont les pièces et quoi toucher. La documentation destinée aux
bibliothécaires, elle, est dans l'aide en ligne du produit, chapitre
« Modules optionnels ».

## Les trois modules

| Clé | Nom affiché | Prérequis | Visible des lecteurs |
|---|---|---|---|
| `ressources_electroniques` | Ressources électroniques | — | oui |
| `index_central` | Index central de découverte | `ressources_electroniques` | oui |
| `enseignement_superieur` | Enseignement supérieur | `ressources_electroniques` | non |

Le découpage suit une règle simple : **ce qui sert à toute bibliothèque ayant des
abonnements numériques va dans `ressources_electroniques`**, ce qui ne sert qu'à
l'enseignement supérieur va dans `enseignement_superieur`. La base de
connaissance des bouquets et le résolveur de liens sont utiles à une médiathèque
abonnée à des ressources en ligne ; l'écriture vers le catalogue collectif
universitaire ne l'est pas.

## Les pièces

| Fichier | Rôle |
|---|---|
| `api/services/modules.py` | **Source de vérité.** Registre `MODULES`, état effectif, garde `exige_module`. |
| `api/routers/modules_router.py` | Trois routes : liste détaillée, état seul, bascule. |
| `api/init_db.py` | Amorce les clés `module_*` à `false` dans `parametres_globaux`. |
| `frontend/src/pages/AdminModules.tsx` | Écran d'activation. N'écrit aucun libellé : tout vient de l'API. |
| `frontend/src/components/Layout.tsx` | `useModulesActifs()` et le champ `module` des entrées de menu. |
| `frontend/src/pages/Doc.tsx` | Chapitre d'aide en ligne, à tenir à jour avec le registre. |

## Comment l'état est stocké

Une ligne de `parametres_globaux` par module, clé préfixée `module_` :

```sql
SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'module_%';
```

Une clé absente vaut « éteint ». Une base antérieure à l'introduction des modules
ne voit donc rien apparaître au premier démarrage.

L'état **effectif** n'est pas la valeur brute : `module_actif()` exige en plus que
tous les prérequis soient actifs, en cascade. Sans cette règle, éteindre
`ressources_electroniques` laisserait l'index central branché sur une base de
connaissance devenue inaccessible, et le catalogue public afficherait des liens
d'accès sans objet.

## Rattacher du code à un module

### Côté API — fermer le routeur, pas la route

```python
from fastapi import APIRouter, Depends
from services.modules import exige_module

router = APIRouter(
    prefix="/api/bouquets",
    tags=["ressources-electroniques"],
    dependencies=[Depends(exige_module("ressources_electroniques"))],
)
```

La garde est posée **sur le routeur entier**, pour qu'une route ajoutée plus tard
soit protégée sans qu'on ait à y penser. Elle répond **404 et non 403** : un
module éteint n'existe pas et n'a pas à révéler son existence.

Pour un point d'entrée isolé dans un routeur non modulaire, la même dépendance
s'ajoute route par route :

```python
@router.get("/notices/{ident}/acces-electronique",
            dependencies=[Depends(exige_module("ressources_electroniques"))])
```

### Côté interface — le champ `module`

Dans `GROUPS` de `Layout.tsx` :

```ts
{ to: '/bouquets', icon: Library, label: 'Bouquets',
  key: 'catalogue.bouquets', module: 'ressources_electroniques' },
```

Ne pas confondre les deux champs :

- **`key`** sert au masquage volontaire par l'établissement, depuis
  *Administration → Menu navigation*. L'écran reste accessible par son adresse.
- **`module`** conditionne l'existence de la fonction. Les routes répondent 404
  quand il est éteint, donc afficher l'entrée produirait un écran mort.

Un groupe entier peut porter `module`, ce qui masque le groupe et toutes ses
entrées d'un coup.

### Le piège des écrans partagés

C'est la fuite la plus facile à laisser passer. Quand un écran existant doit
afficher une donnée venue d'un module — par exemple un lien d'accès électronique
dans la disponibilité d'une notice — **la requête et la colonne doivent être
conditionnées à l'état du module**. Sinon le module éteint laisse une colonne
vide, ou une jointure sur des tables vides, dans un écran par ailleurs normal.

Côté serveur :

```python
if module_actif(conn, "ressources_electroniques"):
    notice["acces_electronique"] = _acces_depuis_bouquets(conn, notice["id"])
```

Côté interface, n'afficher la colonne que si la donnée est présente, jamais
« au cas où ».

## Ajouter un module

1. Déclarer une entrée dans `MODULES` (`api/services/modules.py`) : clé, nom,
   résumé d'une phrase, liste de ce que le module ouvre telle qu'un
   bibliothécaire la nomme, prérequis éventuels, `public=True` si le catalogue
   public change.
2. Ajouter la clé `module_<clé>` avec la valeur `false` dans `params_seed`
   (`api/init_db.py`). Le seed utilise `INSERT IGNORE` : il est idempotent.
3. Poser `exige_module("<clé>")` sur les routeurs concernés.
4. Renseigner `module: '<clé>'` sur les entrées de menu correspondantes.
5. Compléter le chapitre « Modules optionnels » de l'aide en ligne.

L'écran d'administration n'a **pas** à être modifié : il affiche ce que l'API
renvoie. C'est le sens du registre unique — un module se décrit une fois.

## Vérifications utiles

```bash
# état en base
docker exec quadrisigb-db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" quadrisigb_db \
  -e "SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE \"module_%\""'

# un module éteint doit répondre 404, pas 403 ni 500
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $JETON" \
  http://localhost:8000/api/bouquets

# état effectif tel que le voit l'interface
curl -s -H "Authorization: Bearer $JETON" http://localhost:8000/api/modules/actifs
```

## Traces

Toute bascule est journalisée par `audit_service` sous les actions
`modules.activation` et `modules.extinction`, avec l'auteur, l'adresse d'appel et
l'indication de visibilité publique. Un changement d'affichage du catalogue
public reste ainsi explicable après coup.

## Ce que l'extinction ne fait pas

Elle ne supprime rien. Les données saisies sous un module restent en base et
réapparaissent à la réactivation. Une extinction n'est donc jamais une opération
risquée, et c'est le bon réflexe quand une fonction a été activée par erreur.
