"""Lecture d'un fichier ONIX-PL : les termes d'une licence, tels qu'ils sont écrits.

Un contrat d'abonnement électronique dit ce que la bibliothèque et ses lecteurs
ont le droit de faire : imprimer un article, en déposer une copie dans un espace
de cours, le fournir à une autre bibliothèque, fouiller le texte, conserver
l'accès après la fin de l'abonnement. ONIX-PL est le format d'échange dans lequel
ces termes circulent, et le lire évite de retaper un contrat de quarante pages
dans un champ de notes où personne n'ira le chercher.

Ce module ne fait que lire. Il ne touche à aucune table, n'ouvre aucune
connexion, et rend un dictionnaire : la licence, ses termes, et un rapport
d'import. Les décisions d'écriture appartiennent à ``services.re_licences``.

Trois partis pris gouvernent la lecture, et chacun répond à un cas réel.

**Un terme dont l'usage n'est pas reconnu remonte tel quel.** Le vocabulaire
ONIX-PL compte plusieurs centaines de codes et s'enrichit à chaque révision.
Traduire au hasard un code inconnu, ou l'écarter en silence, reviendrait à faire
disparaître du contrat une clause que l'éditeur y a mise. Le code d'origine est
donc conservé comme libellé, et le terme est marqué comme non reconnu pour que
l'écran le signale au bibliothécaire.

**Un fichier partiellement conforme produit un rapport, jamais une exception.**
Les fichiers reçus des éditeurs sont souvent incomplets : une clause sans type,
un statut hors vocabulaire, un bloc vide. Chacun de ces défauts devient une ligne
de rapport, et le reste du fichier est importé.

**La lecture ignore les espaces de noms et la profondeur exacte.** ONIX-PL a
connu plusieurs révisions, et les fichiers réels placent les mêmes informations à
des niveaux différents. Les éléments sont donc reconnus sur leur nom local, où
qu'ils se trouvent dans l'arbre : un fichier valide d'une révision voisine reste
lisible au lieu d'être rejeté sur un détail de structure.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

# ── Vocabulaire ───────────────────────────────────────────────────────────────

# Types de termes traduits : usages, mais aussi conditions de fourniture, accès
# après résiliation et clauses générales, qui partagent le même vocabulaire de
# codes. La liste couvre ce qu'on rencontre dans les licences d'éditeurs et les
# modèles de licence nationaux ; elle n'a pas à être exhaustive, un code absent
# gardant son libellé d'origine.
USAGES = {
    "access": "Accéder à la ressource",
    "use": "Utiliser la ressource",
    "display": "Afficher à l'écran",
    "print": "Imprimer",
    "printcopy": "Imprimer une copie",
    "save": "Enregistrer un fichier",
    "download": "Télécharger",
    "copy": "Copier",
    "makedigitalcopy": "Faire une copie numérique",
    "makeprintcopy": "Faire une copie imprimée",
    "distribute": "Diffuser",
    "email": "Envoyer par courriel",
    "excerpt": "Extraire une partie du texte",
    "quote": "Citer",
    "includeincoursepack": "Inclure dans un recueil de cours",
    "includeincoursepage": "Inclure dans une page de cours",
    "includeinvirtuallearningenvironment": "Déposer dans l'espace numérique de travail",
    "includeinlearningmanagementsystem": "Déposer dans la plateforme pédagogique",
    "useforcoursereserve": "Mettre en réserve de cours",
    "interlibraryloan": "Fournir au titre du prêt entre bibliothèques",
    "supplycopyforinterlibraryloan":
        "Fournir une copie au titre du prêt entre bibliothèques",
    "supplycopy": "Fournir une copie",
    "index": "Indexer",
    "textmine": "Fouiller le texte",
    "datamine": "Fouiller les données",
    "textanddatamine": "Fouiller le texte et les données",
    "createderivativework": "Produire une œuvre dérivée",
    "adapt": "Adapter",
    "translate": "Traduire",
    "archive": "Archiver",
    "preserve": "Conserver à long terme",
    "useforpreservation": "Utiliser à des fins de conservation",
    "remoteaccess": "Accéder à distance",
    "walkinaccess": "Accéder sur place",
    "useforscholarlysharing": "Partager entre chercheurs",
    "depositinrepository": "Déposer dans une archive ouverte",
    "sell": "Vendre",
    "modify": "Modifier",
    "removecopyrightnotice": "Retirer la mention de droits",
    "concurrentaccess": "Accéder simultanément",
    # Conditions de fourniture
    "concurrentusers": "Nombre d'accès simultanés",
    "numberofconcurrentusers": "Nombre d'accès simultanés",
    "authenticateduser": "Authentification des utilisateurs",
    "ipaddressauthentication": "Reconnaissance par adresse",
    "athensauthentication": "Authentification fédérée",
    "shibbolethauthentication": "Authentification par fédération d'identité",
    "usagestatistics": "Fourniture des relevés d'usage",
    "counterstatistics": "Relevés d'usage conformes à la norme COUNTER",
    "servicelevelagreement": "Engagement de qualité de service",
    "metadatasupply": "Fourniture des métadonnées",
    "perpetualaccess": "Accès pérenne aux années souscrites",
    "postcancellationaccess": "Accès après résiliation",
    "archivalcopy": "Copie d'archivage",
    "hostingofarchivalcopy": "Hébergement de la copie d'archivage",
    # Clauses générales et financières
    "governinglaw": "Droit applicable",
    "jurisdiction": "Juridiction compétente",
    "confidentialityofagreement": "Confidentialité du contrat",
    "terminationnotice": "Préavis de résiliation",
    "renewalterms": "Conditions de reconduction",
    "paymentschedule": "Échéancier de paiement",
    "pricecap": "Plafond d'évolution tarifaire",
    "currency": "Devise du contrat",
    "invoicing": "Facturation",
}

# Statuts d'un terme. Le vocabulaire ONIX-PL distingue le silence du contrat de
# l'interprétation qu'en fait le rédacteur de la licence : cette distinction est
# conservée, parce qu'un silence se négocie alors qu'une interdiction s'applique.
STATUTS = {
    "permitted": ("permis", "Permis"),
    "prohibited": ("interdit", "Interdit"),
    "notapplicable": ("sans_objet", "Sans objet"),
    "silent": ("silence", "Le contrat est muet"),
    "silentuninterpreted": ("silence", "Le contrat est muet"),
    "interpretedaspermitted": ("permis", "Permis par interprétation"),
    "interpretedasprohibited": ("interdit", "Interdit par interprétation"),
    "interpreted": ("a_verifier", "Interprétation du rédacteur"),
    "permittedsubjecttoconditions": ("permis", "Permis sous conditions"),
}
STATUT_INCONNU = "a_verifier"

# Blocs de termes du message, et le nom français de la section. La clé est le nom
# local de l'élément qui porte UN terme ; sa valeur donne la section affichée et
# le suffixe du type à chercher dans ses enfants.
BLOCS = {
    "Usage": ("usage", "Usages autorisés"),
    "SupplyTerm": ("fourniture", "Conditions de fourniture"),
    "ContinuingAccessTerm": ("acces_perenne", "Accès après la fin du contrat"),
    "PaymentTerm": ("paiement", "Conditions financières"),
    "GeneralTerm": ("general", "Clauses générales"),
}

# Quantité qui exprime le nombre d'accès simultanés autorisés. Les fichiers
# écrivent tantôt le type de quantité, tantôt le type de terme ; les deux sont
# examinés, et le premier nombre trouvé fait foi.
_ACCES_SIMULTANES = ("concurrentuser", "concurrentaccess", "simultaneoususer",
                     "numberofconcurrentusers", "maximumnumberofconcurrentusers")
_ILLIMITE = ("unlimited", "nolimit", "unlimitedusers", "illimite", "illimité")


# ── Utilitaires de lecture ────────────────────────────────────────────────────

def _nom(element) -> str:
    """Nom local d'un élément, espace de noms retiré."""
    balise = element.tag
    if isinstance(balise, str) and "}" in balise:
        return balise.rsplit("}", 1)[1]
    return balise if isinstance(balise, str) else ""


def _code(texte) -> str:
    """Code ONIX-PL débarrassé de son préfixe : « onixPL:Print » donne « Print »."""
    valeur = (texte or "").strip()
    if ":" in valeur:
        valeur = valeur.rsplit(":", 1)[1]
    return valeur.strip()


def _cle(texte) -> str:
    """Forme comparable d'un code : sans préfixe, sans séparateur, en minuscules."""
    return re.sub(r"[^a-z0-9]", "", _code(texte).lower())


def _texte(element) -> str:
    return " ".join((element.text or "").split()) if element is not None else ""


def _enfants_nommes(element, noms) -> list:
    return [e for e in element if _nom(e) in noms]


def _premier_texte(element, noms) -> str:
    """Texte du premier descendant portant l'un de ces noms locaux."""
    for e in element.iter():
        if e is not element and _nom(e) in noms:
            valeur = _texte(e)
            if valeur:
                return valeur
    return ""


def _textes_reunis(element, noms, limite: int = 4) -> str:
    """Textes des descendants portant ces noms, réunis en une phrase."""
    morceaux = []
    for e in element.iter():
        if e is not element and _nom(e) in noms:
            valeur = _texte(e)
            if valeur and valeur not in morceaux:
                morceaux.append(valeur)
        if len(morceaux) >= limite:
            break
    return " ; ".join(morceaux)


def _alerter(alertes: dict, message: str) -> None:
    """Compte une alerte. Les mêmes défauts sont réunis sous un seul message :
    un fichier de deux cents clauses ne doit pas produire deux cents lignes de
    rapport identiques."""
    alertes[message] = alertes.get(message, 0) + 1


def _entier(texte):
    """Premier entier d'un texte, ou None. « 25 » et « 25 users » donnent 25."""
    m = re.search(r"\d+", texte or "")
    return int(m.group(0)) if m else None


# ── Lecture d'un terme ────────────────────────────────────────────────────────

def _quantite(element) -> tuple:
    """Type et valeur de la quantité portée par un terme, s'il y en a une.

    Les fichiers réels écrivent la quantité de deux façons : un bloc de quantité
    à l'intérieur du terme, ou une simple valeur à côté du type de terme. Les
    deux sont acceptées.
    """
    for bloc in element.iter():
        if bloc is element or "quantity" not in _nom(bloc).lower():
            continue
        type_ = _premier_texte(bloc, {"QuantityType", "UsageQuantityType",
                                      "SupplyTermQuantityType", "QuantityUnit"})
        valeur = _premier_texte(bloc, {"Value", "QuantityValue", "Number"}) or _texte(bloc)
        if type_ or valeur:
            return _code(type_), valeur.strip()
    valeur = _premier_texte(element, {"Value", "Quantity", "Number"})
    return "", valeur.strip()


def _lire_terme(element, section: str, position: int) -> dict:
    """Traduit un élément de terme en ligne exploitable, sans rien perdre.

    Le code d'origine est toujours conservé à côté du libellé : c'est lui qui
    permet de retrouver la clause dans le contrat signé, et lui seul qui reste
    juste quand le vocabulaire évolue.
    """
    nom_element = _nom(element)
    types = {f"{nom_element}Type", "UsageType", "SupplyTermType",
             "ContinuingAccessTermType", "PaymentTermType", "GeneralTermType",
             "TermType"}
    statuts = {f"{nom_element}Status", "UsageStatus", "SupplyTermStatus",
               "ContinuingAccessTermStatus", "PaymentTermStatus",
               "GeneralTermStatus", "TermStatus"}

    code_brut = _premier_texte(element, types)
    code = _code(code_brut)
    reconnu = _cle(code) in USAGES
    # Un code inconnu garde son libellé d'origine : le bibliothécaire lit ce que
    # l'éditeur a écrit, et non une traduction inventée.
    libelle = USAGES.get(_cle(code), code)

    statut_brut = _premier_texte(element, statuts)
    statut_code = _code(statut_brut)
    statut, statut_libelle = STATUTS.get(
        _cle(statut_code), (STATUT_INCONNU, statut_code or "Non précisé"))

    utilisateur = _textes_reunis(
        element, {"UserRelatedAgentRole", "RelatedAgent", "UserAgent", "User",
                  "AgentName", "AuthorizedUser"}, limite=3)
    condition = _textes_reunis(
        element, {"ConditionText", "UsageConditionType", "ConditionType",
                  "Note", "Description", "TermText", "AnnotationText",
                  "LicenseTextLink", "RelatedTimePoint"}, limite=4)
    quantite_type, quantite_valeur = _quantite(element)

    return {
        "section": section,
        "usage_code": code,
        "usage_libelle": libelle,
        "reconnu": reconnu,
        "statut": statut,
        "statut_code": statut_code,
        "statut_libelle": statut_libelle,
        "utilisateur": utilisateur[:200],
        "condition_texte": condition,
        "quantite_type": quantite_type[:120],
        "quantite_valeur": quantite_valeur[:60],
        "position": position,
    }


# ── Accès simultanés ──────────────────────────────────────────────────────────

def acces_simultanes(termes: list):
    """Nombre d'accès simultanés autorisé par le contrat, lu dans les termes.

    Rend None quand le contrat ne le dit pas, et 0 quand il déclare un accès
    illimité. Les deux cas sont différents : un contrat muet appelle une question
    au fournisseur, un accès illimité est une réponse.
    """
    for terme in termes:
        cles = (_cle(terme.get("quantite_type")), _cle(terme.get("usage_code")))
        if not any(c and any(c.startswith(a) or a in c for a in _ACCES_SIMULTANES)
                   for c in cles):
            continue
        valeur = (terme.get("quantite_valeur") or "").strip()
        if _cle(valeur) in _ILLIMITE:
            return 0
        nombre = _entier(valeur)
        if nombre is not None:
            return nombre
    return None


# ── Lecture du message ────────────────────────────────────────────────────────

def _identite(racine) -> dict:
    """Ce que le message dit de la licence elle-même."""
    nom = ""
    reference = ""
    for e in racine.iter():
        local = _nom(e)
        if local in ("LicenseIdentifier", "PublicationsLicenseExpressionIdentifier"):
            valeur = _premier_texte(e, {"IDValue"})
            if valeur and not reference:
                reference = valeur
        elif local in ("Description", "LicenseTitle", "PublicationsLicenseTitle") and not nom:
            nom = _texte(e)
    dates = {"date_debut": "", "date_fin": ""}
    for e in racine.iter():
        if _nom(e) != "TimePoint":
            continue
        role = _cle(_premier_texte(e, {"TimePointRole", "TimePointType"}))
        date = _premier_texte(e, {"Date", "DateTime"})
        if not date:
            continue
        if "start" in role or "commencement" in role:
            dates["date_debut"] = dates["date_debut"] or _date_iso(date)
        elif "end" in role or "expiry" in role or "termination" in role:
            dates["date_fin"] = dates["date_fin"] or _date_iso(date)
    return {"nom": nom, "reference": reference, **dates}


def _date_iso(texte: str) -> str:
    """Date ONIX (AAAAMMJJ) ou déjà datée, rendue au format des bases de données."""
    brut = (texte or "").strip()
    if re.fullmatch(r"\d{8}", brut):
        return f"{brut[:4]}-{brut[4:6]}-{brut[6:]}"
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", brut)
    return m.group(0) if m else ""


def lire(contenu, nom_fichier: str = "") -> dict:
    """Lit un message ONIX-PL et rend la licence, ses termes et le rapport.

    Ne lève jamais : un fichier illisible produit un rapport qui dit pourquoi,
    parce qu'une trace d'exception affichée à un bibliothécaire ne lui apprend
    rien de ce qu'il doit corriger.
    """
    if isinstance(contenu, bytes):
        try:
            texte = contenu.decode("utf-8")
        except UnicodeDecodeError:
            texte = contenu.decode("latin-1", errors="replace")
    else:
        texte = contenu or ""

    vide = {"licence": {"nom": "", "reference": "", "date_debut": "", "date_fin": "",
                        "acces_simultanes": None},
            "termes": [],
            "rapport": {"fichier": nom_fichier, "termes_lus": 0, "termes_retenus": 0,
                        "reconnus": 0, "non_reconnus": 0, "rejets": [], "alertes": []}}

    if not texte.strip():
        return {**vide, "lisible": False, "message": "Le fichier déposé est vide."}
    try:
        racine = ET.fromstring(texte)
    except ET.ParseError as e:
        return {**vide, "lisible": False,
                "message": f"Ce fichier n'est pas un XML lisible : {e}. "
                           f"Vérifiez qu'il s'agit bien de l'export ONIX-PL du "
                           f"fournisseur et non d'un contrat bureautique."}

    termes, rejets, alertes = [], [], {}
    lus = 0
    for element in racine.iter():
        bloc = BLOCS.get(_nom(element))
        if not bloc:
            continue
        section, _libelle_section = bloc
        lus += 1
        terme = _lire_terme(element, section, len(termes) + 1)
        if not terme["usage_code"]:
            # Une clause sans type ne dit rien : elle est rejetée nommément
            # plutôt qu'importée sous un libellé vide.
            rejets.append({"terme": lus,
                           "motif": f"clause « {_nom(element)} » sans type d'usage : "
                                    f"rien à enregistrer"})
            continue
        if terme["statut"] == STATUT_INCONNU and terme["statut_code"]:
            _alerter(alertes, f"statut « {terme['statut_code']} » hors vocabulaire : "
                              f"le terme est à vérifier")
        if not terme["reconnu"]:
            _alerter(alertes, f"usage « {terme['usage_code']} » inconnu du vocabulaire "
                              f"traduit : conservé tel quel")
        termes.append(terme)

    if not termes:
        return {**vide, "lisible": False,
                "message": "Aucun terme de licence n'a été trouvé dans ce fichier. "
                           "Un message ONIX-PL porte ses clauses dans des blocs "
                           "« UsageTerms », « SupplyTerms » ou « GeneralTerms »."}

    identite = _identite(racine)
    licence = {**identite, "acces_simultanes": acces_simultanes(termes)}
    reconnus = sum(1 for t in termes if t["reconnu"])
    return {
        "lisible": True,
        "message": "",
        "licence": licence,
        "termes": termes,
        "rapport": {
            "fichier": nom_fichier,
            "termes_lus": lus,
            "termes_retenus": len(termes),
            "reconnus": reconnus,
            "non_reconnus": len(termes) - reconnus,
            "rejets": rejets,
            "alertes": [{"message": m, "occurrences": n}
                        for m, n in sorted(alertes.items())],
        },
    }
