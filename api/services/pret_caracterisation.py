"""Caractérisation de l'emprunteur, relevée sur la ligne de prêt.

Une ligne de prêt perd son emprunteur au terme de la durée de rétention : le
lien vers le compte est effacé et le prêt cesse d'être une donnée personnelle.
La statistique, elle, porte sur l'année écoulée, donc sur des prêts déjà
anonymisés. Sans autre disposition, la bibliothèque ne peut plus dire combien
d'étudiants de licence ont emprunté, ni comment ses collections se répartissent
entre composantes : les chiffres du rapport d'activité disparaissent avec le
lien vers le compte.

**Ce qui est recopié décrit un groupe, jamais une personne.** Au moment où le
prêt est enregistré, le système relève sur la ligne les codes qui rangent
l'emprunteur dans une population : sa catégorie, sa composante d'inscription,
son niveau d'étude, son diplôme préparé, son type d'abonnement, sa tranche
d'âge. Chacun de ces codes est partagé par des dizaines ou des centaines de
lecteurs. Aucun ne permet de revenir à une personne une fois le lien vers le
compte effacé, et c'est la condition pour les conserver au-delà de la durée de
rétention.

**Deux champs sont écartés pour cette raison même.** L'identifiant à
l'établissement désigne une personne et une seule : le recopier reviendrait à
ne pas anonymiser. La structure de recherche compte souvent moins de dix
membres, et croisée avec le diplôme elle désigne parfois un doctorant unique ;
elle reste donc sur le compte, où elle sert aux effectifs, et n'entre pas dans
l'historique conservé. La date de naissance, la ville et le code postal ne sont
pas davantage recopiés : seule la tranche d'âge l'est, calculée à la date du
prêt.

**Le relevé se fait à l'écriture, jamais après coup.** Un étudiant passe de
licence en master, change de composante, quitte l'établissement. Recalculer la
statistique de l'an dernier avec les codes d'aujourd'hui donnerait des chiffres
faux ; les codes sont donc figés au moment de la transaction, et la date de ce
relevé est conservée à côté.
"""

from __future__ import annotations

from datetime import date, datetime

# Colonnes portées par la ligne de prêt, avec ce que chacune reçoit. L'ordre est
# celui de la migration et des insertions ; il n'a pas d'autre portée.
COLONNES = (
    "usager_type_usager",
    "usager_type_abonnement",
    "usager_tranche_age",
    "usager_public_cible",
    "usager_categorie_population",
    "usager_composante",
    "usager_niveau_etude",
    "usager_diplome",
)

# Champs de statistique de l'enseignement supérieur repris sur la ligne de prêt,
# et la clé sous laquelle ``esr_usagers_donnees`` les range.
CHAMPS_ESR = {
    "usager_categorie_population": "categorie_population",
    "usager_composante": "composante",
    "usager_niveau_etude": "niveau_etude",
    "usager_diplome": "diplome",
}

# Champs de statistique délibérément laissés sur le compte : trop précis pour
# survivre à l'effacement du lien vers l'emprunteur.
CHAMPS_ECARTES = {
    "identifiant_etablissement": "désigne une personne et une seule",
    "structure_recherche": "les unités de recherche comptent souvent moins de dix membres",
    "etape": "redondant avec le diplôme et le niveau, sans usage de statistique propre",
}

# Bornes des tranches d'âge, en années révolues, et libellé de chaque tranche.
# Elles reprennent celles du module d'analyse : une même population doit tomber
# dans la même tranche, que le calcul vienne de la ligne de prêt ou du compte.
TRANCHES = (
    (4, "0-3 ans"),
    (12, "4-11 ans"),
    (18, "12-17 ans"),
    (26, "18-25 ans"),
    (40, "26-39 ans"),
    (60, "40-59 ans"),
    (75, "60-74 ans"),
)
TRANCHE_DERNIERE = "75 ans et +"
TRANCHE_INCONNUE = "Inconnu"
TRANCHES_JEUNESSE = ("0-3 ans", "4-11 ans", "12-17 ans")

# Expression SQL des mêmes tranches, pour le remplissage rétroactif : reprendre
# les prêts un par un en Python coûterait une requête par ligne sur un
# historique qui en compte des centaines de milliers.
SQL_TRANCHE_AGE = """
  CASE WHEN u.date_naissance IS NULL THEN 'Inconnu' ELSE
    CASE
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, p.date_pret) < 4  THEN '0-3 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, p.date_pret) < 12 THEN '4-11 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, p.date_pret) < 18 THEN '12-17 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, p.date_pret) < 26 THEN '18-25 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, p.date_pret) < 40 THEN '26-39 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, p.date_pret) < 60 THEN '40-59 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, p.date_pret) < 75 THEN '60-74 ans'
      ELSE '75 ans et +'
    END
  END
"""

SQL_PUBLIC_CIBLE = """
  CASE WHEN u.date_naissance IS NULL THEN 'Inconnu'
       WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, p.date_pret) < 18 THEN 'Jeunesse'
       ELSE 'Adulte'
  END
"""


def _en_date(valeur) -> date | None:
    if valeur is None or valeur == "":
        return None
    if isinstance(valeur, datetime):
        return valeur.date()
    if isinstance(valeur, date):
        return valeur
    try:
        return date.fromisoformat(str(valeur)[:10])
    except ValueError:
        return None


def age_revolu(naissance, reference) -> int | None:
    """Âge en années révolues, comme le calcule la base sur les mêmes dates."""
    naissance, reference = _en_date(naissance), _en_date(reference)
    if not naissance or not reference:
        return None
    ans = reference.year - naissance.year
    if (reference.month, reference.day) < (naissance.month, naissance.day):
        ans -= 1
    return ans


def tranche_age(naissance, reference) -> str:
    """Tranche d'âge de l'emprunteur à la date du prêt."""
    ans = age_revolu(naissance, reference)
    if ans is None:
        return TRANCHE_INCONNUE
    for borne, libelle in TRANCHES:
        if ans < borne:
            return libelle
    return TRANCHE_DERNIERE


def public_cible(tranche: str) -> str:
    """Grande catégorie de public, telle que le rapport d'activité la demande."""
    if tranche == TRANCHE_INCONNUE:
        return TRANCHE_INCONNUE
    return "Jeunesse" if tranche in TRANCHES_JEUNESSE else "Adulte"


def _champs_esr(conn, usager_id: int) -> dict:
    """Champs de statistique de l'enseignement supérieur portés par le compte.

    Un prêt ne doit jamais échouer parce qu'une table de statistique manque :
    l'absence rend un relevé vide, pas une erreur d'enregistrement.
    """
    try:
        cur = conn.cursor()
        cur.execute("SELECT cle, code, libelle FROM esr_usagers_donnees WHERE usager_id = %s",
                    (usager_id,))
        lignes = {cle: (libelle or code or "") for cle, code, libelle in cur.fetchall()}
        cur.close()
        return lignes
    except Exception:
        return {}


def caracteristiques(conn, usager_id, date_reference=None) -> dict:
    """Codes décrivant l'emprunteur à la date du prêt, prêts à être écrits.

    Rend un dictionnaire colonne vers valeur, vide si l'emprunteur est inconnu :
    un prêt d'un lecteur supprimé entre-temps s'enregistre sans caractérisation
    plutôt que de refuser la transaction.
    """
    valeurs = {colonne: None for colonne in COLONNES}
    if not usager_id:
        return valeurs

    cur = conn.cursor()
    cur.execute("SELECT u.type_usager, u.date_naissance, ta.nom "
                "FROM usagers u "
                "LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id "
                "WHERE u.id = %s", (usager_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        return valeurs

    type_usager, naissance, type_abonnement = ligne
    reference = _en_date(date_reference) or date.today()
    tranche = tranche_age(naissance, reference)

    valeurs["usager_type_usager"] = type_usager
    valeurs["usager_type_abonnement"] = type_abonnement
    valeurs["usager_tranche_age"] = tranche
    valeurs["usager_public_cible"] = public_cible(tranche)

    esr = _champs_esr(conn, usager_id)
    for colonne, cle in CHAMPS_ESR.items():
        valeurs[colonne] = (esr.get(cle) or "").strip() or None
    return valeurs


def complement_insert(conn, usager_id, date_reference=None) -> tuple:
    """Fragments à concaténer à une insertion de prêt : colonnes, marques, valeurs.

    Les points d'entrée d'un prêt sont plusieurs — la banque de prêt, la reprise
    de données, la synchronisation d'une borne hors ligne. Ils partagent ce
    fragment plutôt que chacun sa requête, faute de quoi l'un d'eux finirait par
    écrire des prêts sans caractérisation.
    """
    valeurs = caracteristiques(conn, usager_id, date_reference)
    colonnes = list(COLONNES)
    fragment_colonnes = "".join(f", {c}" for c in colonnes) + ", caracterisation_le"
    fragment_marques = ", %s" * len(colonnes) + ", NOW()"
    return fragment_colonnes, fragment_marques, [valeurs[c] for c in colonnes]


def _table_presente(conn, nom: str) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema = DATABASE() AND table_name = %s", (nom,))
    presente = cur.fetchone()[0] > 0
    cur.close()
    return presente


def remplir_retroactivement(conn) -> int:
    """Caractérise les prêts déjà enregistrés dont l'emprunteur est encore connu.

    Se relance sans dommage : la date de relevé marque les lignes déjà traitées,
    et les prêts déjà anonymisés restent tels quels, faute de compte à interroger.
    """
    sets = [
        "p.usager_type_usager = u.type_usager",
        "p.usager_type_abonnement = ta.nom",
        f"p.usager_tranche_age = ({SQL_TRANCHE_AGE})",
        f"p.usager_public_cible = ({SQL_PUBLIC_CIBLE})",
    ]
    jointures = [
        "JOIN usagers u ON u.id = p.usager_id",
        "LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id",
    ]
    if _table_presente(conn, "esr_usagers_donnees"):
        for colonne, cle in CHAMPS_ESR.items():
            alias = "d_" + cle
            jointures.append(
                f"LEFT JOIN esr_usagers_donnees {alias} "
                f"ON {alias}.usager_id = u.id AND {alias}.cle = '{cle}'")
            sets.append(f"p.{colonne} = NULLIF(COALESCE(NULLIF({alias}.libelle, ''), "
                        f"{alias}.code, ''), '')")
    sets.append("p.caracterisation_le = NOW()")

    sql = ("UPDATE prets p " + " ".join(jointures)
           + " SET " + ", ".join(sets)
           + " WHERE p.usager_id IS NOT NULL AND p.caracterisation_le IS NULL")
    cur = conn.cursor()
    cur.execute(sql)
    traites = cur.rowcount
    conn.commit()
    cur.close()
    return traites
