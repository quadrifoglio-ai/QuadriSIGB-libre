"""Plages d'adresses réseau d'une bibliothèque : validation et reconnaissance.

Une bibliothèque se reconnaît à l'adresse réseau du poste qui appelle. C'est ce
qui permet d'ouvrir une ressource sous licence à un lecteur assis dans la salle
sans lui demander de s'authentifier, et c'est ce qui permet à un poste
professionnel de savoir sur quelle imprimante sortir une étiquette sans être
configuré un par un.

Le module est pur et ne connaît ni la base ni le cadre web : la règle de
recouvrement des plages est exactement le genre de calcul qu'on ne veut pas
avoir à vérifier en montant une base, parce qu'une erreur y ouvre un accès à qui
ne devrait pas l'avoir.
"""

from __future__ import annotations

import ipaddress

# Usages déclarables sur une plage. Ils ne changent pas le calcul mais orientent
# la lecture : une plage « automate » n'a pas la même conséquence qu'une plage
# « publique » lorsqu'un accès est refusé et qu'il faut comprendre pourquoi.
USAGES = {
    "publique": "Postes en accès libre et réseau sans fil des salles",
    "professionnelle": "Postes des agents",
    "automate": "Automates de prêt et platines de banque",
    "impression": "Imprimantes et serveurs d'impression",
    "autre": "Autre usage",
}


def plage_canonique(cidr: str) -> str:
    """Forme canonique d'une plage, ou ValueError si elle n'en est pas une.

    L'adresse d'un poste est acceptée à la place de celle du sous-réseau et
    ramenée à ce dernier : un administrateur qui recopie « 193.51.24.17/24 »
    décrit bien le réseau « 193.51.24.0/24 », et lui renvoyer une erreur pour
    cela ne protégerait personne.
    """
    return str(ipaddress.ip_network(str(cidr).strip(), strict=False))


def plage_valide(cidr: str) -> bool:
    try:
        plage_canonique(cidr)
        return True
    except ValueError:
        return False


def site_pour_adresse(plages, adresse: str):
    """Plage déclarée qui contient cette adresse, la plus étroite l'emportant.

    La règle du préfixe le plus long est celle du routage, et elle est ici pour
    la même raison : une salle de lecture déclarée à l'intérieur d'une plage de
    campus doit désigner la bibliothèque et non le campus. À longueur égale, la
    première déclarée gagne, ce qui rend le résultat stable d'un appel à l'autre.

    Les plages illisibles sont ignorées plutôt que fatales : une ligne corrompue
    ne doit pas empêcher les autres de reconnaître leurs postes.
    """
    try:
        cible = ipaddress.ip_address(str(adresse).strip())
    except ValueError:
        return None
    meilleure, meilleur_prefixe = None, -1
    for p in plages or []:
        if not p.get("actif", 1):
            continue
        try:
            reseau = ipaddress.ip_network(str(p.get("cidr") or "").strip(), strict=False)
        except ValueError:
            continue
        if cible.version != reseau.version or cible not in reseau:
            continue
        if reseau.prefixlen > meilleur_prefixe:
            meilleure, meilleur_prefixe = p, reseau.prefixlen
    return meilleure
