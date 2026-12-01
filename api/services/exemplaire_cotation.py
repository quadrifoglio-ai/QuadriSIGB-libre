"""Type de cote : selon quel système la cote d'un exemplaire se lit.

Une cote n'a de sens que rapportée au système qui l'a construite. « 616.9 »
range un ouvrage de médecine en décimale de Dewey, « WC 195 » range le même
ouvrage à la National Library of Medicine, et les deux chaînes se ressemblent
assez pour qu'un agent les confonde. Un réseau universitaire qui réunit une
bibliothèque de santé et des bibliothèques de lettres fait donc cohabiter deux
systèmes, parfois trois, et l'exemplaire doit dire lequel le concerne.

La liste est fermée et ne se paramètre pas : ces systèmes sont normalisés hors
de l'établissement, qui n'en invente pas un quatrième. Ce que l'établissement
règle, c'est le système attendu par défaut dans chacune de ses bibliothèques,
porté par la colonne `sites.cote_type_defaut` : la bibliothèque de santé
propose NLM d'entrée, ses voisines proposent Dewey, et le catalogueur n'a rien
à choisir dans le cas ordinaire.
"""

# (code, libellé, abrégé) — l'ordre est celui de la liste déroulante. L'abrégé
# sert aux colonnes de tableau et aux facettes, où le libellé entier prendrait
# trois lignes et chasserait le reste de la ligne hors de l'écran.
TYPES_COTE = [
    ("dewey", "Classification décimale de Dewey", "Dewey"),
    ("pcdm4", "Principes de classement des documents musicaux (PCDM4)", "PCDM4"),
    ("cdu", "Classification décimale universelle", "CDU"),
    ("nlm", "Classification de la National Library of Medicine", "NLM"),
    ("maison", "Système propre à l'établissement", "Maison"),
]

CODES_COTE = [code for code, _libelle, _abrege in TYPES_COTE]

TYPE_COTE_DEFAUT = "dewey"


def libelle(code) -> str:
    """Libellé lisible d'un code, ou chaîne vide si le code est absent."""
    for c, lib, _abrege in TYPES_COTE:
        if c == code:
            return lib
    return ""


def valide(code) -> bool:
    """Un type de cote vide reste acceptable : tous les fonds ne cotent pas."""
    return code in (None, "") or code in CODES_COTE


def type_par_defaut(cur, site_id) -> str:
    """Type de cote attendu dans la bibliothèque `site_id`.

    Rendre le réglage de l'établissement plutôt que rien évite au catalogueur de
    laisser le champ vide sur la totalité de ses saisies courantes.
    """
    if not site_id:
        return TYPE_COTE_DEFAUT
    cur.execute("SELECT cote_type_defaut FROM sites WHERE id=%s", (site_id,))
    ligne = cur.fetchone()
    if not ligne:
        return TYPE_COTE_DEFAUT
    valeur = ligne["cote_type_defaut"] if isinstance(ligne, dict) else ligne[0]
    return valeur if valeur in CODES_COTE else TYPE_COTE_DEFAUT
