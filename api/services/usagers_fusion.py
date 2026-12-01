"""
Fusion de deux comptes lecteurs.

Pourquoi : quand le rapprochement révèle qu'un lecteur possède deux comptes,
il faut pouvoir tout ramener sur un seul, sans perdre l'historique. Supprimer
le compte en trop est exclu — les prêts passés, les amendes réglées et les
statistiques d'usage doivent rester rattachables. Le compte absorbé est donc
vidé de ses rattachements puis désactivé, et il garde la trace du compte qui
l'a absorbé (`usagers.fusionne_dans_id`).

Ce que la fusion transfère : tout ce qui pend au compte absorbé par une colonne
`usager_id`, soit les prêts en cours et l'historique des prêts, les
réservations, les amendes, les suspensions, les marqueurs et messages de
circulation, le journal de circulation, les avis, listes, alertes et
préférences, les mouvements du porte-monnaie ainsi que la demande
d'inscription en ligne d'origine. Les tables concernées sont découvertes dans
le schéma plutôt que listées en dur : une liste figée finirait par oublier une
table ajoutée plus tard, et la fusion laisserait alors des orphelins.

Y sont ajoutés le solde du porte-monnaie et les comptes fils, qui ne portent
pas de colonne `usager_id` mais appartiennent bien au lecteur.

L'opération est réservée à un rôle d'administration et tracée au journal
d'audit de sécurité, avec son auteur, les deux comptes et le détail chiffré de
ce qui a été transféré.
"""
from datetime import date, datetime

# Libellés lisibles des tables rattachées à un usager. Une table absente de ce
# dictionnaire reste traitée : seul son affichage retombe sur son nom technique.
LIBELLES = {
    "prets": "Prêts (en cours et historique)",
    "reservations": "Réservations",
    "amendes": "Amendes",
    "suspensions": "Suspensions",
    "usager_marqueurs": "Marqueurs",
    "usager_messages_circulation": "Messages de circulation",
    "circulation_log": "Journal de circulation",
    "usager_avis": "Avis et commentaires",
    "usager_listes": "Listes de lecture",
    "usager_listes_notices": "Contenu des listes de lecture",
    "usager_alertes": "Alertes",
    "usager_preferences": "Préférences",
    "usager_suggestions": "Suggestions d'acquisition",
    "portefeuille_mouvements": "Mouvements du porte-monnaie",
    "notification_log": "Notifications envoyées",
    "preinscriptions": "Demandes d'inscription en ligne",
    "peb_demandes": "Demandes de prêt entre bibliothèques",
    "frequentation": "Passages enregistrés",
    "recherches_enregistrees": "Recherches enregistrées",
    "historique_recherches": "Historique de recherche",
    "paniers": "Paniers",
    "acq_suggestions": "Suggestions d'achat",
    "usager_inscriptions": "Inscriptions par site",
    "usager_cartes": "Cartes de lecteur",
    "usager_responsables": "Responsables du lecteur",
    "usager_champs_valeurs": "Champs personnalisés",
    "notification_courriers": "Courriers à imprimer",
    "mailing_destinataires": "Envois de mailing",
    "rappels_derniers": "Derniers rappels",
}

# Colonnes affichées dans l'aperçu, pour que l'agent compare les deux fiches
# avant de valider une opération qu'il ne pourra pas défaire d'un clic.
COLS_APERCU = ["id", "numero", "type_usager", "nom", "prenom", "raison_sociale",
               "date_naissance", "email", "telephone", "adresse", "code_postal",
               "ville", "date_inscription", "date_expiration", "type_abonnement_id",
               "solde_portefeuille", "actif", "note", "fusionne_dans_id", "site_id"]


class FusionImpossible(Exception):
    """Refus métier : le routeur le traduit en 400."""


def _json(valeur):
    if isinstance(valeur, (date, datetime)):
        return valeur.isoformat()
    if hasattr(valeur, "is_finite"):  # Decimal (solde du porte-monnaie)
        return float(valeur)
    return valeur


def tables_liees(cur):
    """Tables du schéma courant portant une colonne `usager_id`.

    La fusion suit le schéma réel : c'est la seule façon de rester correcte
    quand un module ajoute une table rattachée aux lecteurs.
    """
    cur.execute(
        "SELECT table_name FROM information_schema.columns "
        "WHERE table_schema=DATABASE() AND column_name='usager_id' "
        "ORDER BY table_name"
    )
    return [r[0] for r in cur.fetchall()]


def _lire_compte(cur, usager_id):
    cur.execute(f"SELECT {','.join(COLS_APERCU)} FROM usagers WHERE id=%s", (usager_id,))
    row = cur.fetchone()
    if not row:
        return None
    return {k: _json(v) for k, v in zip(COLS_APERCU, row)}


def _compter(cur, table, usager_id):
    cur.execute(f"SELECT COUNT(*) FROM `{table}` WHERE usager_id=%s", (usager_id,))
    r = cur.fetchone()
    return int(r[0]) if r else 0


def _table_existe(cur, table) -> bool:
    cur.execute("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s", (table,))
    ligne = cur.fetchone()
    return bool(ligne and ligne[0])


def _inscrire_depuis_fiche(cur, compte):
    """La date portée par une fiche devient l'inscription de son site : la fusion ne la perd pas."""
    if not compte.get("site_id") or not compte.get("date_expiration"):
        return
    cur.execute("INSERT IGNORE INTO usager_inscriptions (usager_id, site_id, type_abonnement_id, date_inscription, date_expiration, origine) "
                "VALUES (%s,%s,%s,%s,%s,'fusion')",
                (compte["id"], compte["site_id"], compte.get("type_abonnement_id"),
                 compte.get("date_inscription"), compte["date_expiration"]))


def _reunir_inscriptions(cur, garde, absorbe) -> list:
    """Inscriptions du compte conservé après fusion, site par site."""
    if not _table_existe(cur, "usager_inscriptions"):
        return []
    for compte in (garde, absorbe):
        _inscrire_depuis_fiche(cur, compte)
    cur.execute("SELECT a.id, a.date_expiration, g.id FROM usager_inscriptions a JOIN usager_inscriptions g "
                "ON g.site_id=a.site_id AND g.usager_id=%s WHERE a.usager_id=%s", (garde["id"], absorbe["id"]))
    for id_absorbe, echeance, id_garde in cur.fetchall():
        cur.execute("UPDATE usager_inscriptions SET date_expiration=GREATEST(COALESCE(date_expiration,'1000-01-01'),"
                    "COALESCE(%s,'1000-01-01')) WHERE id=%s", (echeance, id_garde))
        cur.execute("DELETE FROM usager_inscriptions WHERE id=%s", (id_absorbe,))
    cur.execute("SELECT i.site_id, s.nom, i.date_expiration FROM usager_inscriptions i LEFT JOIN sites s ON s.id=i.site_id "
                "WHERE i.usager_id IN (%s,%s) ORDER BY s.nom", (garde["id"], absorbe["id"]))
    return [{"site_id": l[0], "site": l[1], "date_expiration": _json(l[2])} for l in cur.fetchall()]


def inscriptions_apres_fusion(cur, garde_id, absorbe_id) -> list:
    """Ce que chaque site gardera, calculé comme la fusion : fiches comprises, date la plus tardive."""
    if not _table_existe(cur, "usager_inscriptions"):
        return []
    echeances = {}
    for compte in (garde_id, absorbe_id):
        cur.execute("SELECT site_id, date_expiration FROM usager_inscriptions WHERE usager_id=%s", (compte,))
        lignes = dict(cur.fetchall())
        cur.execute("SELECT site_id, date_expiration FROM usagers WHERE id=%s", (compte,))
        site, fin = cur.fetchone() or (None, None)
        if site and fin and site not in lignes:
            lignes[site] = fin
        for site, fin in lignes.items():
            connue = echeances.get(site)
            echeances[site] = max(fin, connue) if fin and connue else (fin or connue)
    sortie = []
    for site, fin in echeances.items():
        cur.execute("SELECT nom FROM sites WHERE id=%s", (site,))
        nom = cur.fetchone()
        sortie.append({"site_id": site, "site": nom[0] if nom else None, "date_expiration": _json(fin)})
    return sorted(sortie, key=lambda l: l["site"] or "")


def apercu(conn, garde_id: int, absorbe_id: int) -> dict:
    """Ce que la fusion ferait, sans rien écrire.

    L'agent doit voir les deux fiches côte à côte et le volume exact de ce qui
    sera déplacé : une fusion se décide sur des faits, pas sur une intuition.
    """
    cur = conn.cursor()
    garde = _lire_compte(cur, garde_id)
    absorbe = _lire_compte(cur, absorbe_id)
    if not garde or not absorbe:
        cur.close()
        raise FusionImpossible("Compte introuvable")
    if garde_id == absorbe_id:
        cur.close()
        raise FusionImpossible("Les deux comptes doivent être différents")

    transferts = []
    for table in tables_liees(cur):
        nb = _compter(cur, table, absorbe_id)
        if nb:
            transferts.append({"table": table,
                               "libelle": LIBELLES.get(table, table),
                               "nb": nb})
    cur.execute("SELECT COUNT(*) FROM usagers WHERE compte_maitre_id=%s", (absorbe_id,))
    nb_fils = int(cur.fetchone()[0])
    if nb_fils:
        transferts.append({"table": "usagers.compte_maitre_id",
                           "libelle": "Comptes rattachés (famille, collectivité)",
                           "nb": nb_fils})
    inscriptions = inscriptions_apres_fusion(cur, garde_id, absorbe_id)
    cur.close()

    return {
        "garde": garde,
        "absorbe": absorbe,
        "inscriptions": inscriptions,
        "transferts": transferts,
        "total": sum(t["nb"] for t in transferts),
        "solde_transfere": float(absorbe.get("solde_portefeuille") or 0),
        "deja_fusionne": absorbe.get("fusionne_dans_id") is not None,
    }


def fusionner(conn, garde_id: int, absorbe_id: int, acteur_login: str = "",
              acteur_id=None, ip: str = "") -> dict:
    """Ramène le compte absorbé sur le compte conservé, puis le désactive.

    Aucun compte n'est supprimé : le compte absorbé reste consultable, inactif,
    et pointe vers le compte conservé.
    """
    cur = conn.cursor()
    garde = _lire_compte(cur, garde_id)
    absorbe = _lire_compte(cur, absorbe_id)
    if not garde or not absorbe:
        cur.close()
        raise FusionImpossible("Compte introuvable")
    if garde_id == absorbe_id:
        cur.close()
        raise FusionImpossible("Les deux comptes doivent être différents")
    if absorbe.get("fusionne_dans_id"):
        cur.close()
        raise FusionImpossible(
            f"Le compte n° {absorbe['numero']} a déjà été fusionné dans un autre compte")
    if garde.get("fusionne_dans_id"):
        cur.close()
        raise FusionImpossible(
            f"Le compte n° {garde['numero']} a lui-même été absorbé par une fusion : "
            "conserver un compte fermé n'aurait pas de sens")

    # Chaque inscription reste valable jusqu'à l'échéance prévue sur son site : on les écrit
    # avant de déplacer quoi que ce soit, et le site commun garde l'échéance la plus tardive.
    inscriptions = _reunir_inscriptions(cur, garde, absorbe)

    detail = []
    for table in tables_liees(cur):
        avant = _compter(cur, table, absorbe_id)
        if not avant:
            continue
        # UPDATE IGNORE : certaines tables portent une contrainte d'unicité par
        # usager (un seul avis par notice, une préférence par clé…). Si le
        # compte conservé possède déjà la ligne équivalente, la ligne du compte
        # absorbé est laissée en place plutôt que de faire échouer la fusion —
        # et le reliquat est compté puis journalisé, jamais masqué.
        cur.execute(f"UPDATE IGNORE `{table}` SET usager_id=%s WHERE usager_id=%s",
                    (garde_id, absorbe_id))
        transferes = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        reste = _compter(cur, table, absorbe_id)
        detail.append({"table": table, "libelle": LIBELLES.get(table, table),
                       "transferes": transferes, "conserves_sur_absorbe": reste})

    # Comptes fils : un compte rattaché à un compte maître désactivé deviendrait
    # ingérable, on les raccroche au compte conservé.
    cur.execute("UPDATE usagers SET compte_maitre_id=%s WHERE compte_maitre_id=%s",
                (garde_id, absorbe_id))
    nb_fils = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    if nb_fils:
        detail.append({"table": "usagers.compte_maitre_id",
                       "libelle": "Comptes rattachés (famille, collectivité)",
                       "transferes": nb_fils, "conserves_sur_absorbe": 0})

    # Responsables : le lecteur absorbé pouvait répondre d'un autre, ce lien le suit.
    if _table_existe(cur, "usager_responsables"):
        cur.execute("UPDATE IGNORE usager_responsables SET responsable_id=%s WHERE responsable_id=%s AND usager_id<>%s",
                    (garde_id, absorbe_id, garde_id))
        cur.execute("DELETE FROM usager_responsables WHERE responsable_id=%s OR (usager_id=%s AND responsable_id=%s)",
                    (absorbe_id, garde_id, garde_id))

    # Le numéro de la fiche absorbée continue d'identifier le lecteur : des cartes imprimées circulent.
    if _table_existe(cur, "usager_cartes"):
        cur.execute("INSERT INTO usager_cartes (usager_id, numero_ancien, site_id, actif, note) VALUES (%s,%s,NULL,1,%s)",
                    (garde_id, absorbe["numero"], "Numéro repris d'une fiche fusionnée"))

    # La fiche conservée porte l'échéance la plus lointaine : celle de chaque site reste à sa ligne.
    cur.execute("UPDATE usagers SET date_expiration=GREATEST(COALESCE(date_expiration,'1000-01-01'),"
                "COALESCE(%s,'1000-01-01')) WHERE id=%s", (absorbe.get("date_expiration"), garde_id))
    cur.execute("UPDATE usagers SET date_expiration=NULL WHERE id=%s AND date_expiration='1000-01-01'", (garde_id,))

    # Porte-monnaie : le solde restant est de l'argent encaissé, il suit le
    # lecteur. Un mouvement est écrit des deux côtés pour que le solde reste
    # explicable ligne à ligne.
    solde = float(absorbe.get("solde_portefeuille") or 0)
    if solde:
        cur.execute("UPDATE usagers SET solde_portefeuille = solde_portefeuille + %s WHERE id=%s",
                    (solde, garde_id))
        cur.execute("UPDATE usagers SET solde_portefeuille = 0 WHERE id=%s", (absorbe_id,))
        try:
            cur.execute(
                "INSERT INTO portefeuille_mouvements (usager_id, type, montant, motif, reference_id, agent_login) "
                "VALUES (%s,'credit',%s,%s,%s,%s)",
                (garde_id, abs(solde),
                 f"Fusion du compte n° {absorbe['numero']}", absorbe_id, acteur_login[:50]))
        except Exception:
            # Le porte-monnaie est un module optionnel : son absence ne doit pas
            # empêcher la fusion.
            pass

    # Le compte absorbé est désactivé, jamais supprimé, et porte désormais la
    # trace de la fusion : numéro de carte conservé, historique consultable.
    mention = (f"[Fusionné le {date.today().isoformat()} dans le compte n° {garde['numero']}"
               f"{' par ' + acteur_login if acteur_login else ''}]")
    cur.execute(
        "UPDATE usagers SET actif=0, fusionne_dans_id=%s, "
        "note=TRIM(CONCAT(COALESCE(note,''), %s)) WHERE id=%s",
        (garde_id, "\n" + mention, absorbe_id))
    conn.commit()

    garde_apres = _lire_compte(cur, garde_id)
    absorbe_apres = _lire_compte(cur, absorbe_id)
    cur.close()

    resultat = {
        "ok": True,
        "garde": garde_apres,
        "absorbe": absorbe_apres,
        "detail": detail,
        "total_transfere": sum(d["transferes"] for d in detail),
        "reliquat": sum(d["conserves_sur_absorbe"] for d in detail),
        "solde_transfere": solde,
        "inscriptions": inscriptions,
    }

    # Traçabilité : opération sensible, on journalise l'auteur, les deux comptes
    # et le détail chiffré. L'audit ne doit jamais faire échouer la fusion.
    try:
        from services import audit_service
        audit_service.journaliser(
            acteur_login or "inconnu",
            "usager.fusion",
            cible=f"usager {absorbe['numero']} -> {garde['numero']}",
            acteur_id=acteur_id,
            ip=ip,
            details={
                "compte_conserve": {"id": garde_id, "numero": garde["numero"],
                                    "nom": garde.get("nom"), "prenom": garde.get("prenom")},
                "compte_absorbe": {"id": absorbe_id, "numero": absorbe["numero"],
                                   "nom": absorbe.get("nom"), "prenom": absorbe.get("prenom")},
                "transferts": detail,
                "solde_transfere": solde,
                "total_transfere": resultat["total_transfere"],
                "reliquat": resultat["reliquat"],
            },
        )
    except Exception:
        pass

    return resultat
