"""Règles du circuit d'acquisition, partagées hors du routeur.

Ce qui vit ici est appelé par plusieurs entrées : l'écran des commandes, mais
aussi l'ouverture d'une ligne depuis un bouquet de ressources électroniques. Une
règle recopiée à deux endroits finit par diverger, et un numéro de bon qui
diverge est un numéro qui se retrouve en double dans la comptabilité.
"""

from __future__ import annotations


def prochain_numero_commande(cur) -> str:
    """Numéro du prochain bon de commande, à la suite du dernier attribué.

    Le calcul se fait sur le curseur de l'appelant, donc dans sa transaction :
    le numéro et la ligne qu'il porte sont écrits ensemble ou pas du tout.
    """
    cur.execute("SELECT MAX(CAST(SUBSTRING(numero, 5) AS UNSIGNED)) "
                "FROM acq_commandes WHERE numero LIKE 'CMD-%'")
    row = cur.fetchone()
    return f"CMD-{(row[0] or 0) + 1:05d}"
