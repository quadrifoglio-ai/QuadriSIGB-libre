"""Couche d'analyse des relevés d'usage des ressources électroniques.

Les relevés normalisés arrivent titre par titre et mois par mois. Les prêts
arrivent à la transaction, les engagements à la ligne de commande. **Trois
granularités différentes, qu'un croisement naïf multiplie l'une par l'autre** :
un relevé qui se rapproche de deux lignes de titres serait compté deux fois, et
la somme afficherait un chiffre net et faux. Ce module est écrit contre ce
défaut, et la façon dont il l'évite se lit dans sa structure.

**Le grain de référence est le relevé.** ``sql_usages_analyse`` produit une ligne
par enregistrement de ``esr_usages``, ni plus ni moins. Tout ce qui décrit ce
relevé — bouquet, fournisseur, plateforme, imputation budgétaire — y est ajouté
par des jointures dont la table de droite porte au plus une ligne par clé. Un
relevé ne peut donc pas se dédoubler, quelle que soit la richesse du
rapprochement.

**Le rattachement d'un relevé à un bouquet est une fonction, pas une relation.**
Un même identifiant de revue peut figurer dans plusieurs bouquets ; le
rapprochement en retient un seul, déterminé d'avance : le bouquet suivi — actif
ou en test — passe avant les autres, puis le plus ancien identifiant. Cette
décision est prise une fois pour toutes dans une table dérivée groupée par
identifiant, ce qui garantit l'unicité par construction et non par convention.

**Le coût par usage n'est calculé qu'ici.** Il est bâti sur les mêmes lignes que
la mesure des consultations, si bien que les deux écrans ne peuvent pas diverger.
Le module des ressources électroniques et l'écran d'analyse appellent le même
texte SQL, l'un avec une année et une métrique passées en paramètre, l'autre
pour toutes les années et toutes les métriques relevées.
"""

from __future__ import annotations

from services import sushi

# ── Vocabulaire affiché ──────────────────────────────────────────────────────

MENTION_SANS_BOUQUET = "(hors bouquet suivi)"
MENTION_SANS_IMPUTATION = "(sans imputation)"
MENTION_PLUSIEURS_IMPUTATIONS = "(plusieurs lignes de crédit)"

STATUTS_SUIVIS = ("actif", "en_test")

_LIBELLES_STATUT = {
    "actif": "Actif",
    "en_test": "En test",
    "non_actif": "Non actif",
}


def _case_statut(colonne: str) -> str:
    """Statut du bouquet en clair. Un rapport d'activité ne cite pas un code."""
    branches = " ".join(f"WHEN '{code}' THEN '{libelle}'"
                        for code, libelle in _LIBELLES_STATUT.items())
    return f"CASE {colonne} {branches} ELSE 'Hors périmètre' END"


def _case_rapport(colonne: str) -> str:
    """Libellé du rapport normalisé, repris de la définition du protocole."""
    branches = " ".join(f"WHEN '{r['code']}' THEN '{r['libelle']}'"
                        for r in sushi.RAPPORTS.values())
    return f"CASE {colonne} {branches} ELSE COALESCE({colonne}, '') END"


def _identifiant_nu(colonne: str) -> str:
    """Identifiant comparable : ni tiret, ni espace, ni point, en capitales.

    Le relevé range déjà ses identifiants sous cette forme ; les listes de titres
    arrivent ponctuées, telles que les éditeurs les publient. Sans cette mise au
    même format, aucun rapprochement ne se ferait.
    """
    return (f"UPPER(REPLACE(REPLACE(REPLACE(COALESCE({colonne}, ''), '-', ''), "
            f"' ', ''), '.', ''))")


# ── Rattachement d'un identifiant à un bouquet ───────────────────────────────

def sql_rattachement() -> str:
    """Table dérivée : un identifiant, un bouquet, un titre. Jamais davantage.

    Le regroupement par identifiant est ce qui interdit la multiplication des
    lignes : quel que soit le nombre de bouquets qui portent une revue, la table
    n'en renvoie qu'une ligne. Les deux listes ordonnées partagent le même tri,
    si bien que le bouquet retenu et le titre retenu proviennent de la même
    ligne de la liste de titres.
    """
    tri = "ids.priorite DESC, ids.bouquet_id, ids.titre_id"
    print_nu = _identifiant_nu("t.print_identifier")
    online_nu = _identifiant_nu("t.online_identifier")
    priorite = (f"CASE WHEN b.statut IN {tuple(STATUTS_SUIVIS)} THEN 1 ELSE 0 END")
    return f"""
        SELECT ids.identifiant,
               CAST(SUBSTRING_INDEX(
                    GROUP_CONCAT(ids.bouquet_id ORDER BY {tri}), ',', 1) AS UNSIGNED)
                                                        AS bouquet_id,
               CAST(SUBSTRING_INDEX(
                    GROUP_CONCAT(ids.titre_id ORDER BY {tri}), ',', 1) AS UNSIGNED)
                                                        AS titre_id,
               COUNT(DISTINCT ids.bouquet_id)           AS nb_bouquets
        FROM (
            SELECT {print_nu} AS identifiant, t.bouquet_id, t.id AS titre_id,
                   {priorite} AS priorite
            FROM re_titres t
            JOIN re_bouquets b ON b.id = t.bouquet_id
            WHERE t.retire = 0 AND {print_nu} <> ''
            UNION
            SELECT {online_nu} AS identifiant, t.bouquet_id, t.id AS titre_id,
                   {priorite} AS priorite
            FROM re_titres t
            JOIN re_bouquets b ON b.id = t.bouquet_id
            WHERE t.retire = 0 AND {online_nu} <> ''
        ) AS ids
        GROUP BY ids.identifiant
    """


def sql_imputation() -> str:
    """Table dérivée : un bouquet, un exercice, une imputation budgétaire.

    Un abonnement reconduit cinq ans produit cinq engagements, sur cinq
    exercices : la clé porte donc les deux. Quand plusieurs lignes de crédit
    financent le même bouquet sur le même exercice, la ligne le dit au lieu d'en
    choisir une — nommer l'une des deux serait plus faux que de reconnaître le
    partage.
    """
    return f"""
        SELECT an.re_bouquet_id                          AS bouquet_id,
               l.exercice                                AS exercice,
               CASE WHEN COUNT(DISTINCT l.enveloppe_id) > 1
                    THEN '{MENTION_PLUSIEURS_IMPUTATIONS}'
                    ELSE MAX(e.nom) END                  AS imputation
        FROM acq_lignes_commande l
        JOIN acq_notices an ON an.id = l.acq_notice_id
        JOIN poldoc_enveloppes e ON e.id = l.enveloppe_id
        WHERE an.re_bouquet_id IS NOT NULL AND l.exercice IS NOT NULL
          AND l.statut <> 'annulee'
        GROUP BY an.re_bouquet_id, l.exercice
    """


# ── Le grain de référence : une ligne par relevé ─────────────────────────────

def sql_usages_analyse(*, avec_imputation: bool = True) -> str:
    """Une ligne par relevé, enrichie de tout ce qui sert à la croiser.

    Chaque jointure de gauche vise une table qui porte au plus une ligne par
    clé : le point de collecte par son identifiant, le rattachement par son
    identifiant de revue, le bouquet par le sien, l'imputation par le couple
    bouquet et exercice. Le nombre de lignes renvoyées est donc exactement celui
    de ``esr_usages``, et la somme des valeurs y est la somme des relevés.

    L'imputation budgétaire n'est jointe que si le module des acquisitions et
    celui des crédits sont l'un et l'autre en place ; sinon la colonne existe
    quand même et porte la mention convenue, pour que la dimension reste
    proposée sans jamais mentir.
    """
    identifiant_releve = "COALESCE(NULLIF(u.issn, ''), NULLIF(u.isbn, ''), '')"
    annee = "CAST(LEFT(u.periode, 4) AS UNSIGNED)"

    if avec_imputation:
        jointure_imputation = f"""
        LEFT JOIN ({sql_imputation()}) AS imp
               ON imp.bouquet_id = r.bouquet_id AND imp.exercice = {annee}"""
        colonne_imputation = f"COALESCE(imp.imputation, '{MENTION_SANS_IMPUTATION}')"
    else:
        jointure_imputation = ""
        colonne_imputation = f"'{MENTION_SANS_IMPUTATION}'"

    return f"""
SELECT
  u.id                                              AS releve_id,
  u.periode                                         AS mois,
  DATE(CONCAT(u.periode, '-01'))                    AS date_periode,
  {annee}                                           AS annee,
  u.rapport                                         AS rapport_code,
  {_case_rapport('u.rapport')}                      AS rapport,
  u.metrique                                        AS metrique,
  u.valeur                                          AS valeur,
  COALESCE(NULLIF(u.titre, ''), '(titre non renseigné)')       AS titre,
  u.issn                                            AS issn,
  u.isbn                                            AS isbn,
  COALESCE(NULLIF(u.editeur, ''), '(éditeur non renseigné)')   AS editeur,
  COALESCE(NULLIF(u.plateforme, ''), NULLIF(c.plateforme, ''),
           '(plateforme non renseignée)')           AS plateforme,
  COALESCE(NULLIF(u.type_acces, ''), '(accès non précisé)')    AS type_acces,
  COALESCE(c.nom, '(point de collecte supprimé)')   AS point_collecte,
  COALESCE(f.nom, '(fournisseur non renseigné)')    AS fournisseur,
  r.bouquet_id                                      AS bouquet_id,
  r.titre_id                                        AS titre_rattache_id,
  COALESCE(NULLIF(b.nom_affiche, ''), b.nom, '{MENTION_SANS_BOUQUET}') AS bouquet,
  {_case_statut('b.statut')}                        AS statut_bouquet,
  {colonne_imputation}                              AS imputation
FROM esr_usages u
LEFT JOIN esr_sushi_comptes c ON c.id = u.compte_id
LEFT JOIN re_fournisseurs f   ON f.id = c.fournisseur_id
LEFT JOIN ({sql_rattachement()}) AS r
       ON r.identifiant = {identifiant_releve}
LEFT JOIN re_bouquets b       ON b.id = r.bouquet_id{jointure_imputation}
"""


# ── Le coût par usage, calculé une seule fois ────────────────────────────────

CALENDRIER_DES_RELEVES = ("SELECT DISTINCT CAST(LEFT(periode, 4) AS UNSIGNED) AS annee "
                          "FROM esr_usages "
                          "UNION SELECT YEAR(CURDATE())")

METRIQUES_DES_RELEVES = ("SELECT DISTINCT metrique FROM esr_usages "
                         f"UNION SELECT '{sushi.METRIQUE_DE_REFERENCE}'")


def sql_cout_par_usage(*, calendrier: str = CALENDRIER_DES_RELEVES,
                       metriques: str = METRIQUES_DES_RELEVES,
                       avec_imputation: bool = True) -> str:
    """Coût d'une consultation, par bouquet, par année et par métrique.

    Les consultations viennent des relevés déjà rattachés, agrégés avant d'être
    joints : la table de droite porte une ligne par bouquet, année et métrique,
    et ne peut donc pas dédoubler le coût annuel. Le nombre de titres du bouquet
    est agrégé de la même façon, pour la même raison.

    Le calendrier et la liste des métriques sont fournis par l'appelant. La vue
    les tire des relevés ; le module des ressources électroniques passe l'année
    et la métrique demandées. Le calcul, lui, est le même mot pour mot.

    Un bouquet sans consultation garde sa ligne, avec zéro consultation et un
    coût par usage vide : une division qui n'a pas de sens ne vaut pas zéro.
    """
    if avec_imputation:
        jointure_imputation = f"""
LEFT JOIN ({sql_imputation()}) AS imp
       ON imp.bouquet_id = b.id AND imp.exercice = cal.annee"""
        colonne_imputation = f"COALESCE(imp.imputation, '{MENTION_SANS_IMPUTATION}')"
    else:
        jointure_imputation = ""
        colonne_imputation = f"'{MENTION_SANS_IMPUTATION}'"

    usages = sql_usages_analyse(avec_imputation=False)
    statuts = tuple(STATUTS_SUIVIS)

    return f"""
SELECT
  cal.annee                                         AS annee,
  MAKEDATE(cal.annee, 1)                            AS date_periode,
  met.metrique                                      AS metrique,
  b.id                                              AS bouquet_id,
  COALESCE(NULLIF(b.nom_affiche, ''), b.nom)        AS bouquet,
  b.statut                                          AS statut_code,
  {_case_statut('b.statut')}                        AS statut_bouquet,
  COALESCE(f.nom, '(fournisseur non renseigné)')    AS fournisseur,
  {colonne_imputation}                              AS imputation,
  b.cout_annuel                                     AS cout_annuel,
  COALESCE(ti.nb_titres, 0)                         AS nb_titres,
  COALESCE(us.nb_titres_rapproches, 0)              AS nb_titres_rapproches,
  COALESCE(us.consultations, 0)                     AS consultations,
  CASE WHEN b.cout_annuel IS NOT NULL AND COALESCE(us.consultations, 0) > 0
       THEN ROUND(b.cout_annuel / us.consultations, 2)
       ELSE NULL END                                AS cout_par_usage
FROM ({calendrier}) AS cal
CROSS JOIN ({metriques}) AS met
CROSS JOIN re_bouquets b
LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id
LEFT JOIN (
    SELECT bouquet_id, COUNT(*) AS nb_titres
    FROM re_titres WHERE retire = 0 GROUP BY bouquet_id
) AS ti ON ti.bouquet_id = b.id
LEFT JOIN (
    SELECT ua.bouquet_id, ua.annee, ua.metrique,
           SUM(ua.valeur)                       AS consultations,
           COUNT(DISTINCT ua.titre_rattache_id) AS nb_titres_rapproches
    FROM ({usages}) AS ua
    WHERE ua.bouquet_id IS NOT NULL
    GROUP BY ua.bouquet_id, ua.annee, ua.metrique
) AS us ON us.bouquet_id = b.id AND us.annee = cal.annee
       AND us.metrique = met.metrique{jointure_imputation}
WHERE b.statut IN {statuts}
"""


# ── Création des vues ────────────────────────────────────────────────────────

VUE_USAGES = "v_esr_usages_analyse"
VUE_COUT = "v_esr_cout_usage_analyse"
VUES = (VUE_USAGES, VUE_COUT)

# Tables et colonnes sans lesquelles l'imputation budgétaire n'est pas joignable.
_EXIGENCES_IMPUTATION = (
    ("acq_lignes_commande", "exercice"),
    ("acq_lignes_commande", "enveloppe_id"),
    ("acq_notices", "re_bouquet_id"),
    ("poldoc_enveloppes", "nom"),
)


def imputation_joignable(conn) -> bool:
    """Le rattachement budgétaire n'existe que si les deux modules sont en place.

    Une base où le module des acquisitions n'a pas encore été créé doit obtenir
    ses vues quand même : la colonne d'imputation y porte alors la mention
    convenue. Sans cette vérification, la création des vues échouerait et
    emporterait avec elle toute la couche décisionnelle.
    """
    cur = conn.cursor()
    cur.execute("SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema = DATABASE()")
    presentes = {(t, c) for t, c in cur.fetchall()}
    cur.close()
    return all(exigence in presentes for exigence in _EXIGENCES_IMPUTATION)


def sql_des_vues(conn) -> list:
    """Couples (nom de vue, requête), adaptés à ce que la base porte."""
    avec = imputation_joignable(conn)
    return [
        (VUE_USAGES, sql_usages_analyse(avec_imputation=avec)),
        (VUE_COUT, sql_cout_par_usage(avec_imputation=avec)),
    ]
