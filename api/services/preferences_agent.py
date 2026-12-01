"""Préférences individuelles d'un agent sur les fonctions d'intelligence artificielle.

Deux niveaux se superposent et ne se confondent pas. L'établissement décide ce
qui est installé et ouvert : sans index vectoriel, sans modèle, la fonction
n'existe pour personne. L'agent décide ensuite, pour son seul compte, s'il veut
la voir. La préférence individuelle ne peut donc que restreindre : elle
n'ouvre jamais une fonction que l'établissement a fermée.

Pourquoi une garde côté serveur et pas seulement un affichage conditionnel : un
réglage qui se contenterait de masquer un bloc dans le navigateur laisserait la
route ouverte, et l'agent qui a demandé l'extinction continuerait à faire
travailler le modèle à chacune de ses frappes. La préférence est donc lue par
les routes concernées, qui répondent un résultat vide ou un refus.
"""

# Nom de la colonne dans `utilisateurs`, par clé de fonction.
PREFERENCES = {
    "suggestions": "pref_ia_suggestions",
    "assistant": "pref_ia_assistant",
}

LIBELLES = {
    "suggestions": "Suggestions sémantiques",
    "assistant": "Agent conversationnel",
}


def lire(conn, user_id: int) -> dict:
    """Préférences de l'agent, toutes actives par défaut.

    Un compte dont la ligne aurait disparu, ou une base sur laquelle la
    migration n'a pas encore tourné, renvoient le comportement d'origine :
    les fonctions ouvertes par l'établissement restent visibles.
    """
    colonnes = ", ".join(PREFERENCES.values())
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(f"SELECT {colonnes} FROM utilisateurs WHERE id=%s", (int(user_id),))
        ligne = cur.fetchone() or {}
        cur.close()
    except Exception:
        ligne = {}
    return {cle: bool(ligne.get(col, 1) if ligne.get(col) is not None else 1)
            for cle, col in PREFERENCES.items()}


def enregistrer(conn, user_id: int, valeurs: dict) -> dict:
    """Écrit les préférences fournies ; celles qui manquent restent en l'état."""
    champs, args = [], []
    for cle, colonne in PREFERENCES.items():
        if cle in valeurs and valeurs[cle] is not None:
            champs.append(f"{colonne}=%s")
            args.append(1 if valeurs[cle] else 0)
    if champs:
        args.append(int(user_id))
        cur = conn.cursor()
        cur.execute(f"UPDATE utilisateurs SET {', '.join(champs)} WHERE id=%s", args)
        conn.commit()
        cur.close()
    return lire(conn, user_id)


def autorise(conn, user, cle: str) -> bool:
    """L'agent connecté accepte-t-il encore cette fonction pour son compte ?"""
    identifiant = (user or {}).get("sub")
    if identifiant is None:
        return True
    return lire(conn, int(identifiant)).get(cle, True)
