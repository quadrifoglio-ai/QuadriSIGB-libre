"""Règle de prêt applicable et contrôle des quotas de la bibliothèque et du réseau.

Une règle croise le site, la catégorie d'emprunteur (type d'usager, type d'abonnement)
et la partie de collection (type de document, section, fonds). Chaque axe laissé vide
vaut « tous », et la règle qui en précise le plus l'emporte.

Trois plafonds peuvent s'appliquer à un même prêt :
- celui de la règle, compté sur les prêts qui répondent à ses propres critères ;
- celui de la bibliothèque, compté sur les prêts qu'elle a consentis ;
- celui du réseau, compté sur tous les prêts du lecteur.
"""
from __future__ import annotations

from typing import Optional

COLONNES_REGLE = ("id", "site_id", "type_doc", "type_usager", "type_abonnement_id", "section",
                  "fonds_id", "duree_pret_jours", "duree_prolongation_jours",
                  "nb_prolongations_max", "quota_pret", "quota_reseau", "pret_possible", "reservable")


def resoudre(cur, site_id, type_doc, type_usager, section=None, fonds_id=None,
             type_abonnement_id=None) -> Optional[dict]:
    """La règle la plus précise : site, puis fonds, section, type de document, abonnement, usager."""
    cur.execute(
        f"""SELECT {','.join(COLONNES_REGLE)}
            FROM regles_circulation
            WHERE (site_id = %s OR site_id IS NULL)
              AND (type_doc = %s OR type_doc IS NULL)
              AND (type_usager = %s OR type_usager IS NULL)
              AND (type_abonnement_id = %s OR type_abonnement_id IS NULL)
              AND (section = %s OR section IS NULL OR section = '')
              AND (fonds_id = %s OR fonds_id IS NULL)
            ORDER BY (site_id IS NOT NULL) DESC,
                     (fonds_id IS NOT NULL) DESC,
                     (section IS NOT NULL AND section <> '') DESC,
                     (type_doc IS NOT NULL) DESC,
                     (type_abonnement_id IS NOT NULL) DESC,
                     (type_usager IS NOT NULL) DESC
            LIMIT 1""",
        (site_id, type_doc, type_usager, type_abonnement_id, section, fonds_id),
    )
    ligne = cur.fetchone()
    if not ligne:
        return None
    if isinstance(ligne, dict):
        return ligne
    return dict(zip(COLONNES_REGLE, ligne))


def decompter(cur, usager_id, site_id=None, type_doc=None, section=None, fonds_id=None) -> int:
    """Prêts en cours du lecteur, restreints aux critères fournis."""
    conditions = ["p.usager_id=%s", "p.statut='en_cours'"]
    valeurs = [usager_id]
    for condition, valeur in (("p.site_pret_id=%s", site_id), ("e.type_doc=%s", type_doc),
                              ("e.section=%s", section), ("e.fonds_id=%s", fonds_id)):
        if valeur not in (None, ""):
            conditions.append(condition)
            valeurs.append(valeur)
    cur.execute("SELECT COUNT(*) AS n FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id "
                f"WHERE {' AND '.join(conditions)}", valeurs)
    ligne = cur.fetchone()
    return int(ligne["n"] if isinstance(ligne, dict) else ligne[0])


def _lire(cur, requete, valeurs):
    cur.execute(requete, valeurs)
    ligne = cur.fetchone()
    if not ligne:
        return None
    return next(iter(ligne.values())) if isinstance(ligne, dict) else ligne[0]


def plafond_reseau(cur, regle: Optional[dict], quota_reseau_abonnement) -> int:
    """Le plafond le plus précis l'emporte : règle, abonnement, puis réglage du réseau."""
    if regle and regle.get("quota_reseau"):
        return int(regle["quota_reseau"])
    if quota_reseau_abonnement:
        return int(quota_reseau_abonnement)
    valeur = _lire(cur, "SELECT valeur FROM parametres_globaux WHERE cle='reseau_quota_pret'", ())
    try:
        return max(int(valeur or 0), 0)
    except (TypeError, ValueError):
        return 0


def motif_de_refus(cur, usager_id, site_pret_id, regle: Optional[dict], quota_abonnement,
                   quota_reseau_abonnement=None, compte_au_site=False) -> Optional[str]:
    """Rend le motif du refus, ou None si le prêt tient dans les trois plafonds.

    `compte_au_site` s'applique au quota d'une carte propre à la bibliothèque : il se
    compte sur les prêts de cette bibliothèque. Le quota d'un abonnement valable sur
    tout le réseau se compte sur tous les prêts du lecteur, comme il l'a toujours fait.
    """
    if regle and regle.get("quota_pret") is not None:
        criteres = {"site_id": regle.get("site_id"), "type_doc": regle.get("type_doc"),
                    "section": regle.get("section"), "fonds_id": regle.get("fonds_id")}
        nb = decompter(cur, usager_id, **criteres)
        if nb >= int(regle["quota_pret"]):
            return f"Quota de prêts atteint ({nb}/{regle['quota_pret']})"
    elif quota_abonnement:
        nb = decompter(cur, usager_id, site_id=site_pret_id if compte_au_site else None)
        if nb >= int(quota_abonnement):
            return f"Quota de prêts atteint ({nb}/{quota_abonnement})"

    quota_site = _lire(cur, "SELECT quota_pret_max FROM sites WHERE id=%s", (site_pret_id,))
    if quota_site:
        nb = decompter(cur, usager_id, site_id=site_pret_id)
        if nb >= int(quota_site):
            return f"Quota de cette bibliothèque atteint ({nb}/{quota_site})"

    plafond = plafond_reseau(cur, regle, quota_reseau_abonnement)
    if plafond:
        nb = decompter(cur, usager_id)
        if nb >= plafond:
            return f"Quota du réseau atteint ({nb}/{plafond})"
    return None
