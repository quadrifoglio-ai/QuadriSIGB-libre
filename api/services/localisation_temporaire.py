"""Localisation temporaire : où le document se trouve aujourd'hui, sans oublier d'où il vient.

Un exemplaire quitte son rayon pour six semaines d'exposition, un semestre en
salle de lecture surveillée ou le temps d'un chantier en réserve. Écraser sa
localisation le ferait disparaître de son rayon d'origine : au retour, personne
ne saurait plus où le ranger, sinon en rouvrant l'historique. La localisation
temporaire se pose donc à côté de la permanente, avec la date à laquelle elle
cesse.

Deux conséquences tiennent dans ce module. D'abord, le lecteur qui consulte le
catalogue doit lire la localisation utile aujourd'hui, pas celle de la fiche de
gestion : c'est le rôle de `sql_localisation_effective`, employée par le
catalogue public et par la recherche professionnelle pour que les deux disent la
même chose. Ensuite, l'exemplaire revient seul à sa place le jour où l'échéance
tombe, sans qu'un agent ait à tenir un pense-bête : c'est le rôle de
`liberer_echues`, appelée chaque nuit.

L'expression SQL ne se contente pas de lire la colonne temporaire : elle vérifie
aussi l'échéance. Entre le passage de minuit et celui de la tâche de nuit,
plusieurs heures s'écoulent, pendant lesquelles le catalogue annoncerait sinon
une vitrine déjà démontée.
"""


def sql_localisation_effective(alias: str = "e") -> str:
    """Expression SQL rendant la localisation où le document se trouve aujourd'hui."""
    return (
        f"CASE WHEN {alias}.localisation_temporaire IS NOT NULL "
        f"AND {alias}.localisation_temporaire <> '' "
        f"AND ({alias}.localisation_temporaire_fin IS NULL "
        f"OR {alias}.localisation_temporaire_fin >= CURDATE()) "
        f"THEN {alias}.localisation_temporaire ELSE {alias}.localisation END"
    )


def est_en_cours(localisation_temporaire, date_fin, aujourdhui) -> bool:
    """Vrai si le déplacement provisoire vaut encore à la date `aujourdhui`.

    Une localisation temporaire sans date de fin vaut jusqu'à ce qu'un agent la
    retire : c'est le cas d'un chantier dont personne ne connaît le terme.
    """
    if not localisation_temporaire:
        return False
    if date_fin is None:
        return True
    return date_fin >= aujourdhui


def liberer_echues(conn) -> int:
    """Ramène à leur localisation permanente les exemplaires dont l'échéance est passée.

    Le retour est journalisé dans `exemplaire_localisation_hist` avant d'être
    écrit, faute de quoi l'ancienne localisation temporaire serait perdue et le
    déplacement deviendrait invisible dans l'historique de l'exemplaire.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, site_id, localisation, section, localisation_temporaire, "
        "       localisation_temporaire_fin "
        "FROM exemplaires "
        "WHERE localisation_temporaire IS NOT NULL AND localisation_temporaire <> '' "
        "  AND localisation_temporaire_fin IS NOT NULL "
        "  AND localisation_temporaire_fin < CURDATE()"
    )
    echus = cur.fetchall()
    if not echus:
        cur.close()
        return 0

    for exemplaire in echus:
        cur.execute(
            "INSERT INTO exemplaire_localisation_hist "
            "(exemplaire_id, ancien_site_id, ancienne_localisation, ancienne_section, "
            " nouveau_site_id, nouvelle_localisation, nouvelle_section, origine, motif) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,'temporaire',%s)",
            (exemplaire["id"], exemplaire["site_id"], exemplaire["localisation_temporaire"],
             exemplaire["section"], exemplaire["site_id"], exemplaire["localisation"],
             exemplaire["section"],
             f"Fin de localisation temporaire au {exemplaire['localisation_temporaire_fin']}"),
        )
    identifiants = [e["id"] for e in echus]
    marques = ",".join(["%s"] * len(identifiants))
    cur.execute(
        f"UPDATE exemplaires SET localisation_temporaire=NULL, localisation_temporaire_fin=NULL "
        f"WHERE id IN ({marques})",
        identifiants,
    )
    conn.commit()
    cur.close()
    return len(identifiants)
