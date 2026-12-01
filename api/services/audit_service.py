"""
Journal d'audit de sécurité (traçabilité ANSSI / marché Justice).

Ce service centralise l'écriture des événements de sécurité dans la table
`audit_securite`. Il est volontairement défensif : l'écriture d'un événement
d'audit ne doit JAMAIS faire échouer l'opération métier qui l'a déclenchée.
En cas d'erreur d'écriture, on journalise l'échec côté serveur (logging) mais
on ne propage pas l'exception.

Règle de confidentialité : on ne journalise jamais un mot de passe, un jeton,
un code OTP, une clé ou tout autre secret. Les appelants sont responsables de
ne pas placer de tels éléments dans `details`.
"""
import json
import logging
from datetime import datetime, timedelta

from db import get_db_connection
from services import rate_limit

logger = logging.getLogger("audit_securite")

# Rétention du journal (couvre « un an » avec marge). Modifiable par variable
# d'environnement pour un déploiement soumis à une exigence contractuelle
# différente (ex. Justice/ANSSI).
import os
RETENTION_JOURS = int(os.getenv("AUDIT_RETENTION_JOURS", "400"))

# Actions normalisées (référence pour l'appelant et pour la documentation).
# Codes courts, stables, exploitables par un SIEM.
ACTIONS = {
    "auth.login.ok",            # authentification réussie
    "auth.login.echec",        # échec d'authentification (mdp, compte inconnu…)
    "auth.login.verrou",       # tentative sur un compte verrouillé
    "auth.mfa.ok",             # vérification 2e facteur réussie (OTP mail ou TOTP)
    "auth.mfa.echec",          # vérification 2e facteur échouée
    "mfa.totp.enrole_demarre",  # démarrage d'un enrôlement TOTP (secret généré)
    "mfa.totp.enrole",         # TOTP confirmé et activé
    "mfa.totp.desactive",       # TOTP désactivé (utilisateur ou administrateur)
    "auth.verrou",             # déclenchement d'un verrouillage de compte
    "auth.ldap.ok",            # personne authentifiée par l'annuaire
    "auth.ldap.echec",         # refus de l'annuaire, ou aucun profil pour ses groupes
    "auth.ldap.injoignable",   # annuaire en panne ou mal réglé
    "auth.ldap.repli",         # connexion admise sur le dernier mot de passe accepté par l'annuaire
    "auth.ldap.creation",      # compte local créé à la première connexion par l'annuaire
    "auth.ldap.mise_a_jour",   # compte local mis à jour depuis l'annuaire
    "annuaire.reglages",       # modification des réglages de l'annuaire
    "annuaire.test",           # essai de connexion à l'annuaire
    "annuaire.correspondance", # correspondance d'un groupe vers un profil
    "annuaire.rattachement",   # rattachement ou détachement manuel d'une fiche
    "compte.creation",          # création d'un compte utilisateur
    "compte.modif",            # modification d'un compte
    "compte.suppression",       # suppression d'un compte
    "motdepasse.change",        # changement de mot de passe
    "profil.modif",            # modification de profil (nom, email…)
    "habilitation.modif",       # modification de rôle / permissions
    "export.donnees",          # export du journal d'audit
    "siem.alerte.traitement",   # traitement d'une alerte de supervision (statut)
    "siem.evaluation",         # évaluation manuelle du moteur de détection
    "pnb.rattachement",        # livre numérique PNB rattaché à une notice du catalogue
    "pnb.detachement",         # livre numérique PNB détaché de sa notice
    "usager.fusion",           # fusion de deux comptes de lecteurs (compte absorbé désactivé)
    # Crédits budgétaires : déplacer de l'argent entre deux lignes ou charger des
    # dotations depuis un fichier ne passe par aucune commande et ne laisserait
    # donc aucune trace ailleurs que dans ce journal.
    "budget.transfert",                 # transfert de crédits entre deux enveloppes
    "budget.transfert.contrepassation",  # annulation d'un mouvement de crédits
    "budget.chargement",                # chargement de dotations depuis un fichier tableur
    "budget.exercice.ouverture",        # ouverture d'un exercice budgétaire
    "budget.exercice.cloture",          # clôture d'un exercice
    "budget.exercice.reouverture",      # réouverture d'un exercice clos
    "budget.exercice.archivage",        # archivage d'un exercice clos
    "budget.exercice.desarchivage",     # retour d'un exercice archivé dans les listes
}


def client_ip(request) -> str:
    """Adresse IP de l'appelant, lue comme le limiteur de débit : le maillon posé par le dernier
    mandataire de confiance, à défaut l'adresse du client direct."""
    if request is None:
        return ""
    try:
        adresse = rate_limit._client_ip(request)
        return "" if adresse == "?" else adresse
    except Exception:
        return ""


def journaliser(acteur_login, action, cible="", acteur_id=None, ip=None, details=None):
    """Insère un événement dans le journal d'audit de sécurité.

    Ne lève jamais d'exception vers l'appelant : un échec d'écriture est
    journalisé côté serveur mais ne doit pas interrompre l'opération métier.

    - acteur_login : login de l'acteur (conservé même si le compte est supprimé) ;
    - action       : code court normalisé (voir ACTIONS) ;
    - cible        : objet visé (login/id d'un compte, libellé…) ;
    - acteur_id    : id de l'acteur si connu (nullable) ;
    - ip           : adresse IP source (texte) ;
    - details      : dict/texte contextuel SANS secret (avant/après d'une modif
                     sensible par exemple). Sérialisé en JSON si dict.
    """
    conn = None
    try:
        if isinstance(details, (dict, list)):
            details_txt = json.dumps(details, ensure_ascii=False)
        else:
            details_txt = details if details is None else str(details)

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO audit_securite "
            "(acteur_id, acteur_login, action, cible, adresse_ip, details) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (
                acteur_id,
                (acteur_login or "")[:100],
                (action or "")[:60],
                (cible or "")[:255],
                (ip or "")[:64],
                details_txt,
            ),
        )
        conn.commit()
        cur.close()
    except Exception as e:
        # On ne casse jamais la requête métier pour un échec d'audit.
        logger.error("Échec d'écriture du journal d'audit (action=%s) : %s", action, e)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def purger(retention_jours=None, conn=None):
    """Supprime les événements plus anciens que la rétention configurée.

    Appelable ponctuellement (cron quotidien) ou au démarrage. Renvoie le
    nombre de lignes supprimées. La purge n'est PAS déclenchée automatiquement
    de façon agressive : c'est à l'exploitant de l'appeler selon sa politique.
    """
    retention_jours = retention_jours or RETENTION_JOURS
    seuil = datetime.now() - timedelta(days=retention_jours)
    own = False
    try:
        if conn is None:
            conn = get_db_connection()
            own = True
        cur = conn.cursor()
        cur.execute("DELETE FROM audit_securite WHERE horodatage < %s", (seuil,))
        n = cur.rowcount
        conn.commit()
        cur.close()
        logger.info("Purge journal d'audit : %s ligne(s) supprimée(s) (> %s jours).", n, retention_jours)
        return n
    except Exception as e:
        logger.error("Échec de la purge du journal d'audit : %s", e)
        return 0
    finally:
        if own and conn is not None:
            try:
                conn.close()
            except Exception:
                pass
