"""Politique du second facteur des comptes professionnels, réglée par classe de compte.

Trois classes : l'administrateur général, l'administrateur de module (un compte qui porte au moins
un droit de module) et l'agent, bénévoles compris. Chaque classe porte son exigence : aucune,
code par courriel ou application d'authentification. L'administrateur règle ces exigences dans
Administration > Paramètres, sans livraison.

Un compte qui a activé le code applicatif le présente toujours, quelle que soit la politique.
Un compte soumis au code applicatif et encore sans appareil reçoit à la connexion une session
d'enrôlement : il n'obtient son jeton qu'après avoir confirmé son premier code.

Les comptes de démonstration, en lecture seule, restent hors politique : ils n'écrivent rien et
servent à présenter le produit.

Commande de dernier recours, pour un administrateur qui a perdu son appareil et ses codes :
    python -m services.second_facteur --retirer <identifiant>
"""
from __future__ import annotations

import argparse
import json

AUCUN, COURRIEL, TOTP = "aucun", "courriel", "totp"
EXIGENCES = (AUCUN, COURRIEL, TOTP)

CLES = {
    "admin_general": "mfa_exigence_admin_general",
    "admin_module": "mfa_exigence_admin_module",
    "agent": "mfa_exigence_agent",
}


def classe_du_compte(role, permissions) -> str:
    """Rend la classe du compte : le rôle d'abord, puis la présence d'un droit de module."""
    if role == "admin_general":
        return "admin_general"
    if isinstance(permissions, str):
        try:
            permissions = json.loads(permissions or "{}")
        except ValueError:
            permissions = {}
    return "admin_module" if any((permissions or {}).values()) else "agent"


def _parametres(conn, cles) -> dict:
    cur = conn.cursor()
    marques = ",".join(["%s"] * len(cles))
    cur.execute(f"SELECT cle, valeur FROM parametres_globaux WHERE cle IN ({marques})", list(cles))
    lignes = {cle: valeur for cle, valeur in cur.fetchall()}
    cur.close()
    return lignes


def exigence(conn, role, permissions) -> str:
    """Rend l'exigence applicable. Sans réglage pour la classe, l'interrupteur général décide.

    Une valeur inconnue en base vaut l'exigence la plus forte : une faute de saisie n'ouvre rien.
    """
    if role == "demo":
        return AUCUN
    cle = CLES[classe_du_compte(role, permissions)]
    reglages = _parametres(conn, (cle, "mfa_staff_actif"))
    valeur = (reglages.get(cle) or "").strip()
    if not valeur:
        return COURRIEL if str(reglages.get("mfa_staff_actif", "")).strip() in ("1", "true", "on") else AUCUN
    return valeur if valeur in EXIGENCES else TOTP


def politique(conn) -> dict:
    """Rend le réglage des trois classes, tel que l'écran d'exploitation le présente."""
    reglages = _parametres(conn, tuple(CLES.values()) + ("mfa_staff_actif",))
    defaut = COURRIEL if str(reglages.get("mfa_staff_actif", "")).strip() in ("1", "true", "on") else AUCUN
    return {classe: (reglages.get(cle) or "").strip() or defaut for classe, cle in CLES.items()}


def comptes_sans_totp(conn, classe: str) -> int:
    """Compte les comptes actifs d'une classe sans application d'authentification confirmée."""
    cur = conn.cursor()
    cur.execute("SELECT role, permissions FROM utilisateurs WHERE actif=1 AND COALESCE(totp_actif,0)=0 AND role<>'demo'")
    total = sum(1 for role, droits in cur.fetchall() if classe_du_compte(role, droits) == classe)
    cur.close()
    return total


def _main():
    analyse = argparse.ArgumentParser(description="Retire le second facteur d'un compte professionnel.")
    analyse.add_argument("--retirer", required=True, metavar="IDENTIFIANT")
    args = analyse.parse_args()
    from db import get_db_connection
    from services import audit_service, totp_service
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id FROM utilisateurs WHERE login=%s", (args.retirer,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise SystemExit(f"Compte introuvable : {args.retirer}")
    totp_service.desactiver(conn, int(ligne[0]))
    audit_service.journaliser("console", "mfa.totp.desactive", cible=args.retirer,
                              details={"origine": "commande de dernier recours"})
    conn.close()
    print(f"Second facteur retiré du compte {args.retirer}.")


if __name__ == "__main__":
    _main()
