"""Cartes de lecteur : plusieurs cartes en réseau partiel, évolution vers la carte unique.

Une carte relie un lecteur à une bibliothèque, avec son numéro, son abonnement, sa
validité et sa cotisation. La fiche du lecteur garde son numéro principal et son
abonnement, qui valent partout tant que le réseau reste en carte unique.

Le passage à la carte unique retire les numéros secondaires sans toucher au reste :
chaque ligne demeure avec son site, son abonnement et sa cotisation, ce qui conserve
les droits de prêt et la cotisation différenciés par bibliothèque. L'ancien numéro
continue d'identifier le lecteur, car des cartes imprimées circulent encore.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

# Reconnaît un lecteur par sa carte principale, une carte secondaire ou une carte retirée.
# Trois paramètres : le même numéro trois fois.
SQL_PAR_NUMERO = ("(({a}.numero = %s AND {a}.fusionne_dans_id IS NULL) OR {a}.id IN (SELECT uc.usager_id FROM usager_cartes uc "
                  "WHERE uc.actif=1 AND (uc.numero = %s OR uc.numero_ancien = %s)))")


def condition_numero(alias: str = "u") -> str:
    return SQL_PAR_NUMERO.format(a=alias)


def _dict(cur):
    colonnes = [d[0] for d in cur.description]
    return [dict(zip(colonnes, l)) if not isinstance(l, dict) else l for l in cur.fetchall()]


def carte_du_site(cur, usager_id, site_id) -> Optional[dict]:
    """Carte active du lecteur pour cette bibliothèque, abonnement joint."""
    cur.execute(
        """SELECT c.id, c.numero, c.site_id, c.type_abonnement_id, c.date_expiration,
                  ta.quota_pret, ta.quota_reseau,
                  COALESCE(ta.duree_pret_jours, 21) AS duree_pret_jours,
                  COALESCE(ta.duree_prolongation_jours, 14) AS duree_prolongation_jours
           FROM usager_cartes c
           LEFT JOIN types_abonnement ta ON ta.id = c.type_abonnement_id
           WHERE c.usager_id=%s AND c.site_id=%s AND c.actif=1
           ORDER BY c.id LIMIT 1""",
        (usager_id, site_id))
    lignes = _dict(cur)
    return lignes[0] if lignes else None


def abonnement_applicable(cur, usager_id, site_id):
    """Abonnement qui régit un prêt de cette bibliothèque : celui de sa carte, sinon celui de la fiche."""
    for requete, valeurs in (
            ("SELECT type_abonnement_id AS a FROM usager_cartes WHERE usager_id=%s AND site_id=%s AND actif=1 "
             "ORDER BY id LIMIT 1", (usager_id, site_id)),
            ("SELECT type_abonnement_id AS a FROM usagers WHERE id=%s", (usager_id,))):
        cur.execute(requete, valeurs)
        ligne = cur.fetchone()
        abonnement = (ligne["a"] if isinstance(ligne, dict) else ligne[0]) if ligne else None
        if abonnement:
            return abonnement
    return None


def motif_de_refus(mode: str, carte: Optional[dict], site_du_lecteur, site_pret,
                   aujourd_hui: Optional[date] = None) -> Optional[str]:
    """Le lecteur peut-il emprunter ici ? Fonction pure, sans base."""
    aujourd_hui = aujourd_hui or date.today()
    if carte:
        fin = carte.get("date_expiration")
        if fin and fin < aujourd_hui:
            return f"Carte de cette bibliothèque expirée depuis le {fin}"
        return None
    if mode == "multiple" and site_du_lecteur and site_du_lecteur != site_pret:
        return "Ce lecteur n'a pas de carte valable dans cette bibliothèque"
    return None


def numero_libre(cur, numero: str, sauf_carte: Optional[int] = None) -> bool:
    cur.execute("SELECT 1 FROM usagers WHERE numero=%s LIMIT 1", (numero,))
    if cur.fetchone():
        return False
    cur.execute("SELECT id FROM usager_cartes WHERE numero=%s", (numero,))
    ligne = cur.fetchone()
    if not ligne:
        return True
    identifiant = ligne["id"] if isinstance(ligne, dict) else ligne[0]
    return identifiant == sauf_carte


def prochain_numero(cur) -> str:
    """Suite numérique commune aux fiches et aux cartes : un numéro ne sert qu'une fois."""
    cur.execute("SELECT GREATEST("
                "COALESCE((SELECT MAX(CAST(numero AS UNSIGNED)) FROM usagers WHERE numero REGEXP '^[0-9]+$'),0),"
                "COALESCE((SELECT MAX(CAST(numero AS UNSIGNED)) FROM usager_cartes WHERE numero REGEXP '^[0-9]+$'),0),"
                "COALESCE((SELECT MAX(CAST(numero_ancien AS UNSIGNED)) FROM usager_cartes WHERE numero_ancien REGEXP '^[0-9]+$'),0)"
                ") AS n")
    ligne = cur.fetchone()
    dernier = ligne["n"] if isinstance(ligne, dict) else ligne[0]
    return str(int(dernier or 0) + 1).zfill(6)


def apercu_unification(cur) -> dict:
    """Ce que le passage à la carte unique changerait, sans rien écrire."""
    cur.execute("SELECT COUNT(*) AS nb, COUNT(DISTINCT usager_id) AS lecteurs FROM usager_cartes "
                "WHERE actif=1 AND numero IS NOT NULL")
    lignes = _dict(cur)[0]
    cur.execute("SELECT COUNT(*) AS nb FROM usager_cartes WHERE actif=1")
    droits = _dict(cur)[0]["nb"]
    return {"numeros_retires": int(lignes["nb"] or 0), "lecteurs": int(lignes["lecteurs"] or 0),
            "droits_conserves": int(droits or 0)}


def unifier(cur) -> int:
    """Retire les numéros secondaires. Les droits par bibliothèque demeurent."""
    cur.execute("UPDATE usager_cartes SET numero_ancien=numero, numero=NULL "
                "WHERE actif=1 AND numero IS NOT NULL")
    return cur.rowcount


def retablir(cur) -> int:
    """Revient aux numéros secondaires, si le réseau renonce à la carte unique."""
    cur.execute("UPDATE usager_cartes SET numero=numero_ancien, numero_ancien=NULL "
                "WHERE numero IS NULL AND numero_ancien IS NOT NULL")
    return cur.rowcount
