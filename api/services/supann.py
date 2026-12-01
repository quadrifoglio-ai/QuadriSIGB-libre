"""Données d'identité universitaires : correspondance des attributs et champs de statistique.

Une bibliothèque universitaire ne saisit pas ses lecteurs : elle les reçoit. Les
comptes viennent de l'annuaire de l'établissement, et le rôle du système est de
traduire des attributs d'annuaire en comptes de lecteurs exploitables, sans
perdre en route ce qui sert ensuite aux statistiques — la composante
d'inscription, le niveau d'étude, la structure de recherche.

**La correspondance est un réglage, pas une constante.** Le référentiel commun de
l'enseignement supérieur normalise les noms d'attributs, mais chaque
établissement en peuple une partie seulement, et parfois autrement. Les valeurs
livrées ici sont un point de départ que l'établissement corrige depuis l'écran ;
aucune n'est câblée dans le code.

**Un compte n'est jamais dégradé par un attribut absent.** Une population qui ne
porte pas de niveau d'étude ne doit pas voir son compte refusé, ni son niveau
rempli d'une valeur inventée : le champ reste vide, et les statistiques comptent
ce qu'elles ont.

**La date d'expiration est traitée à part.** C'est le seul attribut dont l'absence
a une conséquence de gestion : sans elle, un compte resterait ouvert
indéfiniment. Quand l'annuaire ne la fournit pas, le système applique la durée
propre au type de lecteur plutôt que de laisser le compte sans terme.
"""

from __future__ import annotations

import re
from datetime import date, datetime

# Champs de compte alimentés depuis l'annuaire, avec l'attribut qui les remplit
# le plus souvent. Ce sont des valeurs par défaut, corrigeables par écran.
CORRESPONDANCES_DEFAUT = {
    "numero": "supannAliasLogin",
    "nom": "sn",
    "prenom": "givenName",
    "email": "mail",
    "email_personnel": "supannMailPerso",
    "telephone": "telephoneNumber",
    "adresse": "postalAddress",
    "date_naissance": "schacDateOfBirth",
    "date_expiration": "supannEtuAnneeInscription",
}

# Champs locaux à fin statistique, demandés par les bibliothèques universitaires.
# Ils ne remplacent pas les champs du compte : ils s'y ajoutent.
CHAMPS_LOCAUX = {
    "categorie_population": {
        "libelle": "Catégorie de population",
        "attribut": "eduPersonPrimaryAffiliation",
        "aide": "Code et libellé de la population : étudiant, enseignant-chercheur, "
                "personnel administratif, personne hébergée.",
    },
    "niveau_etude": {
        "libelle": "Niveau d'étude",
        "attribut": "supannEtuCursusAnnee",
        "aide": "Année de cursus, pour les étudiants et les doctorants.",
    },
    "composante": {
        "libelle": "Composante d'inscription ou de rattachement",
        "attribut": "supannEntiteAffectationPrincipale",
        "aide": "Unité de formation pour les étudiants, service de rattachement "
                "pour les personnels administratifs.",
    },
    "diplome": {
        "libelle": "Diplôme préparé",
        "attribut": "supannEtuDiplome",
        "aide": "Pour les étudiants et les doctorants.",
    },
    "etape": {
        "libelle": "Étape de formation",
        "attribut": "supannEtuEtape",
        "aide": "Étape du cursus au sens de la scolarité.",
    },
    "structure_recherche": {
        "libelle": "Structure de recherche",
        "attribut": "supannEntiteAffectation",
        "aide": "Pour les enseignants-chercheurs et les doctorants.",
    },
    "identifiant_etablissement": {
        "libelle": "Identifiant à l'établissement",
        "attribut": "supannEtuId",
        "aide": "Numéro d'étudiant ou de personnel, selon la population.",
    },
}

# Populations normalisées du référentiel commun. La traduction sert à l'affichage
# et aux statistiques ; la valeur d'origine est conservée à côté.
POPULATIONS = {
    "student": "Étudiant",
    "faculty": "Enseignant-chercheur",
    "teacher": "Enseignant",
    "researcher": "Chercheur",
    "staff": "Personnel administratif ou technique",
    "employee": "Personnel",
    "member": "Membre de l'établissement",
    "affiliate": "Personne hébergée",
    "alum": "Ancien étudiant",
    "retired": "Retraité",
    "emeritus": "Professeur émérite",
    "library-walk-in": "Lecteur autorisé",
    "registered-reader": "Lecteur inscrit",
}


def _premiere(valeur) -> str:
    """Première valeur d'un attribut, qu'il soit simple ou multivalué.

    Un annuaire rend presque tout en liste. Prendre la liste entière pour un
    champ qui n'en attend qu'un donnerait des comptes avec « ['Dupont'] » comme
    nom de famille, ce qui se voit ensuite sur les courriers.
    """
    if isinstance(valeur, (list, tuple)):
        for v in valeur:
            if v not in (None, ""):
                return str(v).strip()
        return ""
    return str(valeur or "").strip()


def _toutes(valeur) -> list:
    if isinstance(valeur, (list, tuple)):
        return [str(v).strip() for v in valeur if str(v or "").strip()]
    texte = str(valeur or "").strip()
    return [texte] if texte else []


def libelle_population(code: str) -> str:
    """Nom lisible d'une population, ou le code tel quel s'il est propre à l'établissement."""
    return POPULATIONS.get((code or "").strip().lower(), (code or "").strip())


def normaliser_date(valeur) -> str | None:
    """Date d'annuaire vers une date exploitable.

    Trois écritures circulent : la date complète du référentiel commun, la forme
    condensée sans séparateur, et la forme française. Les trois sont lues ; le
    reste est ignoré plutôt que deviné, une date fausse valant moins que pas de
    date du tout.
    """
    texte = _premiere(valeur)
    if not texte:
        return None
    for motif, ordre in ((r"^(\d{4})-(\d{2})-(\d{2})", (1, 2, 3)),
                         (r"^(\d{4})(\d{2})(\d{2})$", (1, 2, 3)),
                         (r"^(\d{2})/(\d{2})/(\d{4})$", (3, 2, 1))):
        trouve = re.match(motif, texte)
        if trouve:
            a, m, j = (trouve.group(i) for i in ordre)
            try:
                return date(int(a), int(m), int(j)).isoformat()
            except ValueError:
                return None
    return None


def _cursus(valeur) -> str:
    """Année de cursus, extraite d'un attribut souvent composé.

    L'attribut porte parfois la seule année, parfois une chaîne structurée dont
    l'année n'est qu'une partie. On prend ce qui est exploitable et on laisse le
    reste.
    """
    texte = _premiere(valeur)
    trouve = re.search(r"(?:\{[^}]*\})?(\d{1,2})\b", texte)
    return trouve.group(1) if trouve else texte


def depuis_attributs(attributs: dict, correspondances: dict | None = None,
                     champs_locaux: dict | None = None) -> dict:
    """Traduit les attributs d'annuaire en compte de lecteur et champs de statistique.

    Rend trois choses distinctes : les champs du compte, les champs locaux, et la
    liste des attributs attendus mais absents. La troisième n'est pas un détail :
    c'est elle qui permet à l'écran de dire pourquoi un compte arrive incomplet,
    au lieu de laisser croire à une erreur de saisie.
    """
    # Un réglage vide veut dire « aucun », pas « les valeurs par défaut ». Sans
    # cette distinction, un établissement qui retire tous ses champs locaux les
    # verrait revenir au passage suivant.
    correspondances = CORRESPONDANCES_DEFAUT if correspondances is None else correspondances
    definitions = CHAMPS_LOCAUX if champs_locaux is None else champs_locaux

    compte, absents = {}, []
    for champ, attribut in correspondances.items():
        valeur = _premiere(attributs.get(attribut))
        if not valeur:
            absents.append(attribut)
            continue
        if champ in ("date_naissance", "date_expiration"):
            normalisee = normaliser_date(valeur)
            if normalisee:
                compte[champ] = normalisee
            else:
                absents.append(attribut)
        else:
            compte[champ] = valeur

    locaux = {}
    for cle, definition in definitions.items():
        brut = attributs.get(definition["attribut"])
        if brut in (None, "", [], {}):
            continue
        if cle == "categorie_population":
            code = _premiere(brut)
            locaux[cle] = {"code": code, "libelle": libelle_population(code)}
        elif cle == "niveau_etude":
            locaux[cle] = {"code": _cursus(brut), "libelle": _cursus(brut)}
        elif cle == "structure_recherche":
            valeurs = _toutes(brut)
            locaux[cle] = {"code": valeurs[0] if valeurs else "",
                           "libelle": ", ".join(valeurs)}
        else:
            valeur = _premiere(brut)
            locaux[cle] = {"code": valeur, "libelle": valeur}

    return {"compte": compte, "locaux": locaux, "absents": sorted(set(absents))}


def expiration(compte: dict, *, duree_jours: int | None = None,
               aujourdhui: date | None = None) -> str | None:
    """Date de fin du compte, ou celle que la durée du type de lecteur impose.

    C'est le seul champ dont l'absence a une conséquence de gestion : un compte
    sans terme reste ouvert après le départ de son titulaire. Quand l'annuaire ne
    dit rien, la durée propre au type de lecteur prend le relais ; si elle non
    plus n'est pas réglée, l'appelant reçoit une absence et doit trancher.
    """
    if compte.get("date_expiration"):
        return compte["date_expiration"]
    if not duree_jours:
        return None
    from datetime import timedelta
    return ((aujourdhui or date.today()) + timedelta(days=int(duree_jours))).isoformat()


def compte_est_actif(compte: dict, aujourdhui: date | None = None) -> bool:
    """Un compte échu ne prête plus, même si l'annuaire le porte encore."""
    terme = compte.get("date_expiration")
    if not terme:
        return True
    try:
        limite = datetime.fromisoformat(str(terme)[:10]).date()
    except ValueError:
        return True
    return limite >= (aujourdhui or date.today())


def attributs_attendus(correspondances: dict | None = None,
                       champs_locaux: dict | None = None) -> list:
    """Liste des attributs que le système demande à l'annuaire.

    Elle sert à deux choses : documenter la demande auprès de la direction des
    systèmes d'information, et vérifier qu'un jeu d'essai les porte tous.
    """
    correspondances = CORRESPONDANCES_DEFAUT if correspondances is None else correspondances
    definitions = CHAMPS_LOCAUX if champs_locaux is None else champs_locaux
    return sorted(set(list(correspondances.values())
                      + [d["attribut"] for d in definitions.values()]))
