"""
Orchestration de la conversion (dry-run) : pour chaque notice locale, route le lot,
aligne sur la BnF (perfect match par ISBN), applique les règles d'écrasement, et
collecte un rapport (notices converties + liste d'anomalies).

La simulation n'écrit rien ; `run` charge les notices converties et leurs
exemplaires. La fonction `fetcher` est injectable (tests sur fixtures sans
appeler la BnF).

Les autres catégories de la reprise ont chacune leur orchestration, en bas de
module : fournisseurs, commandes d'acquisition et lignes, réservations en cours,
historique de circulation. Elles rendent toutes le même rapport et se rejouent
sans doublon.
"""
from __future__ import annotations
from typing import Callable, Optional
from .pivot import NoticePivot
from .lots import lot_from_notice
from . import bnf, conversion, config


def process_notices(
    notices: list[NoticePivot],
    fetcher: Callable[[str], Optional[NoticePivot]] = bnf.fetch_by_isbn,
    lot_defaut: Optional[int] = None,
) -> dict:
    """Traite une liste de NoticePivot. Renvoie un rapport :
    { convertis: [...], anomalies: [{source_id, lot, raison}], stats: {...} }."""
    convertis, anomalies = [], []
    par_lot: dict[int, int] = {}
    for n in notices:
        lot = n.lot or lot_from_notice(n) or lot_defaut
        if lot is not None:
            par_lot[lot] = par_lot.get(lot, 0) + 1

        # Lot patrimonial : importé intact, sans alignement ni écrasement
        if lot == config.LOT_PASSE_PLAT:
            convertis.append(n)
            continue
        # Pas d'ISBN → pas d'alignement possible : on garde la notice locale + anomalie
        if not n.ean:
            convertis.append(n)
            anomalies.append({"source_id": n.source_id, "lot": lot, "raison": "sans ISBN — non aligné"})
            continue
        bnf_notice = fetcher(n.ean)
        if not bnf_notice:
            convertis.append(n)
            anomalies.append({"source_id": n.source_id, "lot": lot, "raison": "aucune notice BnF (ISBN)"})
            continue
        if not conversion.perfect_match(n, bnf_notice):
            convertis.append(n)
            anomalies.append({"source_id": n.source_id, "lot": lot, "raison": "aucune correspondance exacte (titre, auteur, date)"})
            continue
        # Match : application des règles d'écrasement BnF par lot
        convertis.append(conversion.apply_rules(n, bnf_notice, lot if lot is not None else 0))

    return {
        "convertis": convertis,
        "anomalies": anomalies,
        "stats": {
            "total": len(notices),
            "alignes": len(notices) - len(anomalies),
            "anomalies": len(anomalies),
            "par_lot": par_lot,
        },
    }


def dry_run(
    notices: list[NoticePivot],
    fetcher: Callable[[str], Optional[NoticePivot]] = bnf.fetch_by_isbn,
    lot_defaut: Optional[int] = None,
) -> dict:
    """Simulation détaillée pour affichage (console) : par notice, le statut et,
    pour les notices alignées, la liste des zones qui seraient écrasées par la BnF.
    N'écrit rien en base."""
    lignes = []
    par_lot: dict[int, int] = {}
    n_anom = n_conv = n_passe = 0
    for n in notices:
        lot = n.lot or lot_from_notice(n) or lot_defaut
        titre = n.valeur("200", "a") or "[sans titre]"
        if lot is not None:
            par_lot[lot] = par_lot.get(lot, 0) + 1
        base = {"source_id": n.source_id, "titre": titre, "ean": n.ean, "lot": lot}

        if lot == config.LOT_PASSE_PLAT:
            n_passe += 1
            lignes.append({**base, "statut": "passe_plat", "zones_ecrasees": []})
            continue
        if not n.ean:
            n_anom += 1
            lignes.append({**base, "statut": "anomalie", "raison": "sans ISBN"})
            continue
        bnf_n = fetcher(n.ean)
        if not bnf_n:
            n_anom += 1
            lignes.append({**base, "statut": "anomalie", "raison": "aucune notice BnF"})
            continue
        if not conversion.perfect_match(n, bnf_n):
            n_anom += 1
            lignes.append({**base, "statut": "anomalie", "raison": "aucune correspondance exacte (titre, auteur, date)"})
            continue
        ecrasees = sorted({z.code for z in bnf_n.zones
                           if config.action_for(z.code, lot) == "ecraser_bnf"})
        n_conv += 1
        lignes.append({**base, "statut": "converti", "zones_ecrasees": ecrasees})

    return {
        "lignes": lignes,
        "stats": {"total": len(notices), "convertis": n_conv, "passe_plat": n_passe,
                  "anomalies": n_anom, "par_lot": par_lot},
    }


def run(
    notices: list[NoticePivot],
    conn,
    fetcher: Callable[[str], Optional[NoticePivot]] = bnf.fetch_by_isbn,
    lot_defaut: Optional[int] = None,
    site_id: int = 1,
    exemplaires: Optional[list] = None,
) -> dict:
    """Chargement RÉEL en base : convertit (process_notices) puis écrit via les
    chargeurs idempotents. Rejouable sans doublon grâce à `migration_map`.

    Renvoie un rapport : notices chargées / déjà présentes (idempotence),
    exemplaires chargés / orphelins, et la liste des anomalies de conversion.
    """
    from . import loaders
    loaders.ensure_map_table(conn)

    conv = process_notices(notices, fetcher=fetcher, lot_defaut=lot_defaut)
    id_par_source: dict[str, int] = {}
    notices_chargees = notices_existantes = 0
    for n in conv["convertis"]:
        deja = loaders._mapped(conn, "notice", n.source_id) if n.source_id else None
        nid = loaders.load_notice(conn, n)
        if n.source_id:
            id_par_source[n.source_id] = nid
        if deja:
            notices_existantes += 1
        else:
            notices_chargees += 1

    # loc_map (code localisation Sierra → nœud d'arbre), chargé depuis l'Annexe 1
    # si les localisations ont été reprises au préalable ; sinon vide (code brut conservé).
    loc_map: dict[str, int] = {}
    if exemplaires:
        c = conn.cursor()
        c.execute("SELECT code, id FROM localisations_hier WHERE site_id=%s", (site_id,))
        loc_map = {code: nid for code, nid in c.fetchall()}
        c.close()

    ex_charges = ex_existants = ex_orphelins = 0
    orphelins: list[str] = []
    for ex in (exemplaires or []):
        nid = id_par_source.get(ex.notice_source_id)
        if nid is None and ex.notice_source_id:
            nid = loaders._mapped(conn, "notice", ex.notice_source_id)
        if nid is None:
            ex_orphelins += 1
            orphelins.append(ex.code_barres or "(sans code-barres)")
            continue
        deja = loaders._mapped(conn, "exemplaire", ex.code_barres) if ex.code_barres else None
        loaders.load_exemplaire(conn, ex, nid, loc_map=loc_map, site_id=site_id)
        if deja:
            ex_existants += 1
        else:
            ex_charges += 1

    return {
        "anomalies": conv["anomalies"],
        "stats": {
            "notices_total": len(notices),
            "notices_chargees": notices_chargees,
            "notices_existantes": notices_existantes,
            "anomalies": len(conv["anomalies"]),
            "exemplaires_total": len(exemplaires or []),
            "exemplaires_charges": ex_charges,
            "exemplaires_existants": ex_existants,
            "exemplaires_orphelins": ex_orphelins,
            "par_lot": conv["stats"]["par_lot"],
        },
        "orphelins": orphelins[:50],
    }


# ── Données de gestion : fournisseurs, commandes, réservations, historique ─────
#
# Ces quatre reprises arrivent après le catalogue, les exemplaires et les
# usagers : chacune rattache ses lignes à ce qui a déjà été chargé, par la table
# de correspondance. Toutes rendent le même rapport (chargées / déjà présentes /
# écartées avec leur motif) et se rejouent sans doublon.


def _reprendre(conn, entite: str, elements: list, cle_de, ecrire, nom_de) -> dict:
    """Boucle de reprise commune à une catégorie de données de gestion.

    `cle_de` donne la clé de correspondance de la ligne, `ecrire` la charge et
    `nom_de` la désigne au rapport. Une ligne que le chargeur refuse part aux
    anomalies avec son motif, et la reprise continue : un export de plusieurs
    milliers de lignes ne doit pas s'arrêter sur la centième.
    """
    from . import loaders
    loaders.ensure_map_table(conn)
    charges = existants = 0
    anomalies: list[dict] = []
    for element in elements:
        try:
            cle = cle_de(element)
            deja = loaders._mapped(conn, entite, cle) if cle else None
            ecrire(element)
            if deja:
                existants += 1
            else:
                charges += 1
        except loaders.DonneeSourceIncomplete as motif:
            anomalies.append({"source_id": nom_de(element), "raison": str(motif)})
    return {
        "anomalies": anomalies,
        "stats": {"total": len(elements), "charges": charges,
                  "existants": existants, "anomalies": len(anomalies)},
    }


def run_fournisseurs(fournisseurs: list, conn) -> dict:
    """Reprise des comptes fournisseurs du module des acquisitions.

    À lancer avant les commandes : un bon de commande sans destinataire connu
    part aux anomalies.
    """
    from . import loaders
    rapport = _reprendre(
        conn, "fournisseur", fournisseurs,
        cle_de=loaders.cle_fournisseur,
        ecrire=lambda f: loaders.load_fournisseur(conn, f),
        nom_de=lambda f: f.source_id or f.nom or "(sans nom)")
    stats = rapport["stats"]
    return {"anomalies": rapport["anomalies"],
            "stats": {"fournisseurs_total": stats["total"],
                      "fournisseurs_charges": stats["charges"],
                      "fournisseurs_existants": stats["existants"],
                      "anomalies": stats["anomalies"]}}


def run_commandes(commandes: list, conn, site_id: int = 1) -> dict:
    """Reprise des commandes d'acquisition et de leurs lignes.

    L'en-tête et ses lignes sont comptés séparément : une ligne sans prix ou sans
    titre part aux anomalies, le bon garde les autres. L'acquéreur retrouve ainsi
    ses engagements en cours, ligne à ligne, et voit ce qui manque à l'export.
    """
    from . import loaders
    loaders.ensure_map_table(conn)
    cmd_charges = cmd_existantes = lig_chargees = lig_existantes = 0
    anomalies: list[dict] = []
    for cmd in commandes:
        try:
            cle = loaders.cle_commande(cmd)
            deja = loaders._mapped(conn, "commande", cle) if cle else None
            commande_id = loaders.load_commande(conn, cmd, site_id=site_id)
        except loaders.DonneeSourceIncomplete as motif:
            anomalies.append({"source_id": cmd.source_id or cmd.numero or "(sans numéro)",
                              "raison": str(motif)})
            continue
        if deja:
            cmd_existantes += 1
        else:
            cmd_charges += 1
        for ligne in (cmd.lignes or []):
            try:
                cle_l = loaders.cle_ligne_commande(ligne)
                deja_l = loaders._mapped(conn, "ligne_commande", cle_l) if cle_l else None
                loaders.load_ligne_commande(conn, ligne, commande_id)
            except loaders.DonneeSourceIncomplete as motif:
                anomalies.append({"source_id": ligne.source_id or "(ligne sans identifiant)",
                                  "raison": str(motif)})
                continue
            if deja_l:
                lig_existantes += 1
            else:
                lig_chargees += 1
    return {
        "anomalies": anomalies,
        "stats": {
            "commandes_total": len(commandes),
            "commandes_chargees": cmd_charges,
            "commandes_existantes": cmd_existantes,
            "lignes_total": sum(len(c.lignes or []) for c in commandes),
            "lignes_chargees": lig_chargees,
            "lignes_existantes": lig_existantes,
            "anomalies": len(anomalies),
        },
    }


def run_reservations(reservations: list, conn, site_id: int = 1) -> dict:
    """Reprise des réservations en cours, dans l'ordre de la file d'attente.

    À lancer après les usagers et le catalogue : la demande d'un lecteur inconnu,
    ou sur un document non repris, part aux anomalies avec le n° manquant.
    """
    from . import loaders
    rapport = _reprendre(
        conn, "reservation", reservations,
        cle_de=loaders.cle_reservation,
        ecrire=lambda r: loaders.load_reservation(conn, r, site_id=site_id),
        nom_de=lambda r: r.source_id or r.usager_source_id or "(sans lecteur)")
    stats = rapport["stats"]
    return {"anomalies": rapport["anomalies"],
            "stats": {"reservations_total": stats["total"],
                      "reservations_chargees": stats["charges"],
                      "reservations_existantes": stats["existants"],
                      "anomalies": stats["anomalies"]}}


def run_circulation(evenements: list, conn, site_id: int = 1) -> dict:
    """Reprise de l'historique de circulation, mouvement par mouvement.

    À lancer après les exemplaires et les usagers. Les mouvements dont le lecteur
    a déjà été effacé par le système sortant sont repris marqués anonymisés : ils
    comptent dans l'activité sans rien dire de personne.
    """
    from . import loaders
    rapport = _reprendre(
        conn, "circulation", evenements,
        cle_de=loaders.cle_evenement_circulation,
        ecrire=lambda e: loaders.load_evenement_circulation(conn, e, site_id=site_id),
        nom_de=lambda e: e.source_id or e.exemplaire_source_id or "(sans exemplaire)")
    stats = rapport["stats"]
    return {"anomalies": rapport["anomalies"],
            "stats": {"evenements_total": stats["total"],
                      "evenements_charges": stats["charges"],
                      "evenements_existants": stats["existants"],
                      "anomalies": stats["anomalies"]}}
