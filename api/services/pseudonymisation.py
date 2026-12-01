"""Pseudonymisation d'un clone de test : la recette et la formation ne voient aucun vrai lecteur.

Le clonage vers la préproduction appelle ce module juste après la restauration. Il remplace
les identités et les coordonnées, retire les textes libres et les traces techniques, et garde
ce que la recette doit vérifier : le nombre de lecteurs, leurs liens, leur année de naissance,
leur commune et leur catégorie. Le numéro de carte change, et la graine n'est écrite nulle part :
le remplacement ne se défait pas. Les comptes des agents restent : ils servent à la recette.

Le module refuse de tourner sur une instance qui n'est pas déclarée préproduction ou test.
Le recensement lit le schéma réel et échoue ferme : une colonne d'apparence personnelle qui
n'est ni traitée ni déclarée sans objet arrête le passage, et le clone reste sans API.

Usage, sur le serveur du clone : python -m services.pseudonymisation --confirmer
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sys

ENVIRONNEMENTS_ADMIS = ("preprod", "test", "dev", "local")

_RE_PERSONNELLE = re.compile(r"(?:^|_)(?:nom|prenom|email|mail|courriel|telephone|tel|adresse|emprunteur|contact|ip|carte)(?:_|$)", re.I)

# Colonnes à remplacer, table par table. « vide » efface, « nom » et « email » posent une valeur neutre.
TRAITEMENTS = {
    "circulation_log": {"usager_nom": "nom", "details": "vide"},
    "ac_inscriptions": {"nom": "nom", "prenom": "vide", "email": "email", "telephone": "vide", "numero_carte": "vide"},
    "preinscriptions": {"nom": "nom", "prenom": "vide", "email": "email", "telephone": "vide", "adresse": "vide", "message": "vide"},
    "veille_souscriptions": {"email": "email"},
    "veille_abonnements": {"email": "email", "nom": "nom"},
    "acq_suggestions": {"contact_nom": "nom", "contact_email": "email"},
    "index_central_veilles": {"courriel": "email"},
    "exports_programmes": {"email": "email"},
    "audit_securite": {"adresse_ip": "vide", "details": "vide"},
    "peb_demandes": {"partenaire_contact": "vide", "notes": "vide"},
    # Textes libres : le recensement ne lit que les noms de colonnes et ne peut pas les voir.
    "amendes": {"note": "vide"},
    "reservations": {"notes": "vide"},
    "suspensions": {"motif": "vide"},
    "portefeuille_mouvements": {"motif": "vide"},
    "kiosk_credits_mouvements": {"commentaire": "vide"},
    "materiel_reservations": {"reserveur_login": "vide", "motif": "vide"},
    "usager_marqueurs": {"message": "vide"},
    "reprise_taches": {"message": "vide"},
    "reprise_comptes_rendus": {"message": "vide"},
    "usager_listes": {"nom": "nom"},
    "exemplaires": {"message_circulation": "vide"},
    "exploitation_evolutions": {"description": "vide", "reponse": "vide"},
}

# Lignes retirées du clone : textes libres, messages et traces qui nomment un lecteur.
TABLES_VIDEES = ("notification_log", "usager_messages_circulation", "usager_push_abonnements", "cas_tickets",
                 "support_tickets", "usager_cartes", "usager_avis", "contributions", "ac_commentaires",
                 "esr_usagers_donnees", "kiosk_impressions", "kiosk_logs", "demandes_reinscription", "usager_suggestions",
                 "batch_operations", "batch_jobs", "usager_champs_valeurs", "usager_responsables", "envoi_boite_essai",
                 "notification_courriers", "rappels_tournee_lignes", "rappels_derniers", "mailing_destinataires",
                 "secours_rapports", "echanges_rapports", "reservation_alertes",
                 "formation_reponses", "reversibilite_archives")

# Colonnes de même apparence, sans donnée de lecteur : libellés, partenaires, agents, machines.
SANS_OBJET = {
    "usagers": {"nom", "prenom", "email", "telephone", "adresse", "accept_mail", "courriel_invalide_le", "ldap_dn", "ldap_uid"},  # traitées à part, ligne à ligne
    "utilisateurs": {"email", "nom", "prenom", "ldap_dn", "ldap_uid"},
    "sites": {"nom", "adresse", "telephone", "email", "livraison_adresse", "livraison_contact", "facturation_adresse", "facturation_email"},
    "site_contacts": {"nom", "email", "telephone"},
    "site_imprimantes": {"nom", "adresse_ip"},
    "acq_fournisseurs": {"nom", "contact", "email", "telephone", "adresse"},
    "import_profils": {"nom"},
    "import_rapports": {"profil_nom"},
    "depots_externes": {"nom"},
    "exemplaire_templates": {"nom"},
    "re_fournisseurs": {"nom", "contact"},
    "kiosk_postes": {"nom", "adresse_ip", "adresse_mac"},
    "cas_services": {"nom", "attr_nom", "attr_email"},
    "notification_config": {"canal_email"},
    "notification_config_site": {"canal_email", "expediteur_nom", "expediteur_courriel"},
    "notification_log": {"sujet"},
    "mailing_campagnes": {"expediteur_libelle"},
    "circulation_log": {"site_nom"},
    "ac_inscriptions": {"carte_a_verifier"},
    "poldoc_mouvements": {"source_nom", "cible_nom"},
    "exports_programmes": {"nom"},
    "reprise_bases": {"paquet_nom"},
}
_TABLES_LIBELLES = {"desherbage_profil", "api_keys", "veille_offres", "re_licences", "materiel_categories", "periodiques_patterns",
                    "grilles", "webhooks", "portail_habillages", "modeles_export", "connecteurs_numeriques", "oai_sources",
                    "dam_contrats", "poldoc_enveloppes", "recherches_enregistrees", "reseaux", "esr_sushi_comptes", "materiel_items",
                    "veille_dossiers", "paniers", "esr_bibliotheques", "periodiques_frequences", "veille_sous_thematiques",
                    "re_imports", "re_bouquets", "rss_externe_sources", "thesaurus", "profils_habilitation", "types_abonnement",
                    "fonds", "catalog_sources", "rules", "notification_sms_config", "notification_smtp_config"}


class Refus(Exception):
    pass


def colonnes_non_traitees(conn) -> list[str]:
    """Colonnes d'apparence personnelle sans traitement ni exemption : le garde-fou contre l'oubli."""
    cur = conn.cursor()
    cur.execute("SELECT c.TABLE_NAME, c.COLUMN_NAME FROM information_schema.COLUMNS c JOIN information_schema.TABLES t "
                "ON t.TABLE_SCHEMA=c.TABLE_SCHEMA AND t.TABLE_NAME=c.TABLE_NAME "
                "WHERE c.TABLE_SCHEMA=DATABASE() AND t.TABLE_TYPE='BASE TABLE'")
    restes = []
    for table, colonne in cur.fetchall():
        if not _RE_PERSONNELLE.search(colonne) or table in TABLES_VIDEES or table in _TABLES_LIBELLES:
            continue
        if colonne in TRAITEMENTS.get(table, {}) or colonne in SANS_OBJET.get(table, set()):
            continue
        restes.append(f"{table}.{colonne}")
    cur.close()
    return sorted(restes)


def instructions(conn) -> list[str]:
    """Instructions à jouer sur les tables présentes, hors fiches de lecteurs."""
    cur = conn.cursor()
    cur.execute("SELECT TABLE_NAME, COLUMN_NAME, IS_NULLABLE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()")
    colonnes = {(t, c): n == "YES" for t, c, n in cur.fetchall()}
    cur.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE'")
    tables = {r[0] for r in cur.fetchall()}
    cur.close()
    sql = []
    for table, traitement in TRAITEMENTS.items():
        if table not in tables:
            continue
        cle = "id" if (table, "id") in colonnes else None
        morceaux = []
        for colonne, genre in traitement.items():
            if (table, colonne) not in colonnes:
                continue
            if genre == "nom":
                valeur = f"CONCAT('Test ', {cle})" if cle else "'Test'"
            elif genre == "email":
                valeur = f"CONCAT('test-', {cle}, '@test.invalid')" if cle else "'test@test.invalid'"
            else:
                valeur = "NULL" if colonnes[(table, colonne)] else "''"
            morceaux.append(f"`{colonne}`=IF(`{colonne}` IS NULL, NULL, {valeur})")
        if morceaux:
            sql.append(f"UPDATE `{table}` SET {', '.join(morceaux)}")
    sql.extend(f"DELETE FROM `{t}`" for t in TABLES_VIDEES if t in tables)
    if "reprise_anomalies" in tables:
        sql.append("UPDATE reprise_anomalies SET motif=CONCAT('[pseudonymisé] ', motif_code), source_id=NULL "
                   "WHERE entite IN ('usagers','prets','reservations','historique','amendes')")
    if "reprise_collisions" in tables:
        sql.append("UPDATE reprise_collisions SET valeur=CONCAT('T', id), source_id=CONCAT('T', id), nouvelle_valeur=NULL "
                   "WHERE entite='numero_carte'")
    if "prets" in tables and ("prets", "note") in colonnes:
        sql.append("UPDATE prets SET note=NULL WHERE note IS NOT NULL")
    return sql


def pseudonymiser_usagers(conn) -> int:
    """Remplace les fiches ligne à ligne : l'année de naissance reste, pour les statistiques par âge."""
    graine = secrets.token_hex(16)
    cur = conn.cursor()
    cur.execute("SELECT id, date_naissance FROM usagers")
    lignes = cur.fetchall()
    for ident, naissance in lignes:
        pseudo = hashlib.sha256(f"{graine}|{ident}".encode("utf-8")).hexdigest()[:10].upper()
        cur.execute("UPDATE usagers SET numero=%s, nom=%s, prenom=%s, raison_sociale=NULL, email=%s, telephone=NULL, adresse=NULL, "
                    "complement=NULL, note=NULL, sip2_pin=NULL, courriel_invalide_le=NULL, sous_tutelle=0, date_naissance=%s WHERE id=%s",
                    (f"T{pseudo}", f"Lecteur {pseudo}", "Test", f"lecteur-{pseudo.lower()}@test.invalid",
                     naissance.replace(month=1, day=1) if naissance else None, ident))
    # L'entrée d'annuaire liée nomme souvent le lecteur et l'identifie : elle ne survit pas au clone.
    cur.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME='usagers' AND COLUMN_NAME='ldap_uid'")
    if cur.fetchone()[0]:
        cur.execute("UPDATE usagers SET ldap_dn=NULL, ldap_uid=NULL")
    cur.close()
    return len(lignes)


def pseudonymiser_clone(conn, environnement: str | None = None) -> dict:
    environnement = environnement if environnement is not None else os.getenv("QSIGB_ENV", "prod")
    if environnement not in ENVIRONNEMENTS_ADMIS:
        raise Refus(f"Instance déclarée « {environnement} » : la pseudonymisation ne tourne que sur un clone.")
    restes = colonnes_non_traitees(conn)
    if restes:
        raise Refus("Colonnes personnelles sans traitement ni exemption : " + ", ".join(restes))
    bilan = {"lecteurs": pseudonymiser_usagers(conn)}
    cur = conn.cursor()
    for instruction in instructions(conn):
        cur.execute(instruction)
    bilan["instructions"] = True
    conn.commit()
    cur.close()
    return bilan


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Pseudonymiser le clone de test")
    p.add_argument("--confirmer", action="store_true", help="Requis : remplace les données des lecteurs")
    a = p.parse_args(argv)
    if not a.confirmer:
        print("--confirmer est requis.", file=sys.stderr)
        return 2
    from db import get_db_connection
    conn = get_db_connection()
    try:
        print(json.dumps(pseudonymiser_clone(conn), ensure_ascii=False))
    except Refus as motif:
        print(str(motif), file=sys.stderr)
        return 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
