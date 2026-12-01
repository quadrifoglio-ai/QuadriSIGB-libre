"""Profils nommés d'habilitation : composition, écart au profil, état d'un compte.

Le rôle dit ce qu'un compte est, le droit par module dit ce qu'il peut ouvrir. Le
profil nommé est le niveau intermédiaire qui manquait : il donne un nom à une
combinaison des deux, de sorte que la question « qu'est-ce qu'un moniteur
étudiant a le droit de faire ? » ait une réponse écrite à un seul endroit.

Tout ce qui est calculable sans base est ici, et pour une raison précise : la
revue annuelle des droits se prépare avec un état des comptes, de leurs rôles et
de la date de leur dernière action. Un état qui ne se vérifie pas hors base ne se
vérifie jamais, parce que personne ne monte une base pour relire une règle de
comparaison.
"""

from __future__ import annotations

from datetime import date, datetime

# États possibles d'un compte professionnel, dans l'ordre où ils se lisent sur la
# page de suivi. L'ordre est celui de la gravité décroissante : ce qui ferme
# l'accès passe avant ce qui le suspend.
STATUTS = {
    "inactif": "Compte désactivé",
    "acces_expire": "Date de fin d'accès dépassée",
    "verrouille": "Verrouillé après des échecs de connexion",
    "actif": "Compte ouvert",
}


def normaliser_permissions(brut, modules) -> dict:
    """Ramène un dictionnaire de droits à un booléen par module connu.

    Un profil enregistré avant l'ajout d'un module ne mentionne pas ce module.
    Sans normalisation, la comparaison avec un compte le déclarerait en écart
    alors que les deux côtés disent la même chose : rien n'est accordé.
    """
    valeurs = brut if isinstance(brut, dict) else {}
    return {m: bool(valeurs.get(m)) for m in modules}


def normaliser_sites(brut) -> list:
    """Liste des sites accessibles, la liste vide valant « tous les sites ».

    La convention vient de la colonne `sites_access` des comptes et n'est pas
    inversée ici : un profil sans site déclaré n'est pas un profil sans accès,
    c'est un profil qui n'introduit aucune restriction de site.
    """
    if not isinstance(brut, list):
        return []
    vus, propre = set(), []
    for v in brut:
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        if n not in vus:
            vus.add(n)
            propre.append(n)
    return sorted(propre)


def ecart_au_profil(profil: dict, compte: dict, modules) -> dict:
    """Différences entre ce qu'un profil accorde et ce qu'un compte porte réellement.

    L'écart n'est pas une anomalie à corriger d'office. Un administrateur ouvre
    parfois un module à une personne pour la durée d'un remplacement, et cette
    décision est légitime. Ce qui ne l'est pas, c'est qu'elle reste invisible :
    la fonction la rend lisible, ligne par ligne, avec ce qui était attendu et ce
    qui est constaté.
    """
    attendu_role = (profil or {}).get("role") or "user"
    constate_role = (compte or {}).get("role") or "user"
    attendu_mod = normaliser_permissions((profil or {}).get("permissions"), modules)
    constate_mod = normaliser_permissions((compte or {}).get("permissions"), modules)
    attendu_sites = normaliser_sites((profil or {}).get("sites_access"))
    constate_sites = normaliser_sites((compte or {}).get("sites_access"))

    differences = [{"module": m, "attendu": attendu_mod[m], "constate": constate_mod[m]}
                   for m in modules if attendu_mod[m] != constate_mod[m]]
    role_differe = attendu_role != constate_role
    sites_different = attendu_sites != constate_sites
    return {
        "conforme": not differences and not role_differe and not sites_different,
        "role": {"attendu": attendu_role, "constate": constate_role} if role_differe else None,
        "sites": {"attendu": attendu_sites, "constate": constate_sites} if sites_different else None,
        "modules": differences,
        "nb_ecarts": len(differences) + (1 if role_differe else 0) + (1 if sites_different else 0),
    }


def statut_compte(compte: dict, maintenant: datetime | None = None) -> str:
    """État lisible d'un compte, à partir des colonnes qui le déterminent.

    Trois colonnes distinctes ferment un accès : la désactivation, la date de fin
    d'accès et le verrou après échecs de connexion. Les afficher séparément
    obligerait le lecteur de la page de suivi à faire lui-même la synthèse, et
    c'est précisément là que se perdent les comptes qui auraient dû être fermés.
    """
    maintenant = maintenant or datetime.now()
    if not (compte or {}).get("actif"):
        return "inactif"
    expiration = (compte or {}).get("date_expiration_acces")
    if expiration:
        if isinstance(expiration, datetime):
            expiration = expiration.date()
        if isinstance(expiration, date) and expiration < maintenant.date():
            return "acces_expire"
    verrou = (compte or {}).get("verrou_jusqu_a")
    if isinstance(verrou, datetime) and verrou > maintenant:
        return "verrouille"
    return "actif"


def repartition_par_role(comptes: list, roles=("admin_general", "user", "demo")) -> list:
    """Nombre de comptes par rôle, et combien sont réellement ouverts.

    Le total brut ne dit rien : quinze comptes d'administration générale dont
    douze désactivés n'appellent pas la même conversation que quinze comptes
    ouverts. Les deux nombres sortent donc ensemble.
    """
    tableau = {r: {"role": r, "total": 0, "actifs": 0} for r in roles}
    for c in comptes or []:
        r = (c or {}).get("role") or "user"
        if r not in tableau:
            tableau[r] = {"role": r, "total": 0, "actifs": 0}
        tableau[r]["total"] += 1
        if statut_compte(c) == "actif":
            tableau[r]["actifs"] += 1
    return [tableau[r] for r in tableau]


def derniere_action(*horodatages):
    """Le plus récent de plusieurs horodatages, en ignorant les absents.

    La dernière action d'un agent ne se lit pas dans une seule table : la
    connexion et les changements de droits sont dans le journal de sécurité, le
    travail de catalogage dans l'historique des notices. Un compte qui catalogue
    tous les jours sans jamais rien administrer paraîtrait inactif si on ne
    regardait que le premier.
    """
    connus = [h for h in horodatages if h]
    if not connus:
        return None
    return max(connus)
