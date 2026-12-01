"""Circuit avec le catalogue collectif : champs locaux protégés et qualité des identifiants.

Dans une bibliothèque universitaire, le catalogue collectif national fait
référence : les notices locales sont les siennes, enrichies d'une dizaine de
zones propres à l'établissement. Tout le circuit tient donc en une contrainte,
qui n'a rien d'accessoire — **une mise à jour venue du réseau ne doit jamais
emporter le travail local**. Sans elle, chaque synchronisation nocturne effacerait
des cotes, des notes de conservation et des marquages de fonds, et il faudrait
les ressaisir à la main.

Trois choses sont traitées ici, et elles sont écrites en fonctions pures parce
qu'une erreur y coûte des notices :

**La fusion protectrice.** Les zones locales déclarées par l'établissement — par
défaut la 391, les zones de la tranche 92X et la 940 — sont conservées telles
quelles ; tout le reste vient du réseau. Le choix des zones protégées est un
réglage, pas une constante : chaque établissement a les siennes.

**Le contrôle de l'identifiant du catalogue collectif.** Sa forme est stricte :
le sigle entre parenthèses, huit chiffres, puis un caractère de contrôle qui peut
être un chiffre ou la lettre X. Un identifiant mal formé se propage ensuite dans
tous les traitements qui s'appuient sur lui, et il vaut mieux le refuser à la
saisie que le poursuivre six mois plus tard.

**Le rangement des identifiants de la zone 035.** Cette zone accueille des
identifiants de toutes provenances. L'identifiant du catalogue collectif doit y
être distinct des autres et affiché en premier ; et lui seul est exporté dans les
traitements par lots qui comparent deux catalogues.
"""

from __future__ import annotations

import re

# Forme imposée : (PPN) + huit chiffres + un caractère de contrôle.
MOTIF_PPN = re.compile(r"^\(PPN\)\d{8}[0-9X]$")

# Zones locales protégées par défaut. C'est un point de départ administrable, et
# non une vérité : un autre établissement protège d'autres zones.
ZONES_LOCALES_DEFAUT = ("391", "92X", "940")


def ppn_valide(valeur: str) -> bool:
    """Vrai si l'identifiant respecte la forme attendue, sans tolérance."""
    return bool(MOTIF_PPN.match((valeur or "").strip()))


def normaliser_ppn(valeur: str) -> str | None:
    """Ramène un identifiant à sa forme canonique, ou rien s'il est inexploitable.

    Sont acceptés en entrée l'identifiant nu, la forme parenthésée et l'adresse
    de la notice dans le catalogue collectif : ce sont les trois façons dont il
    arrive réellement, selon qu'il vient d'une saisie, d'un import ou d'un
    copier-coller depuis le navigateur.
    """
    texte = (valeur or "").strip()
    if not texte:
        return None
    texte = re.sub(r"^https?://(www\.)?sudoc\.(abes\.)?fr/", "", texte, flags=re.I)
    texte = texte.rstrip("/").split("/")[-1]
    nu = texte.upper().replace("(PPN)", "").strip()
    if re.fullmatch(r"\d{8}[0-9X]", nu):
        return f"(PPN){nu}"
    return None


def zones_protegees(reglage: str | list | None = None) -> set:
    """Ensemble des codes de zones protégées, tranches comprises.

    Quatre notations sont admises, parce que ce sont celles que les
    bibliothécaires écrivent : le code exact (« 391 »), la dizaine (« 92X »
    couvre 920 à 929), la centaine (« 9XX » couvre 900 à 999) et le simple
    chiffre de tête (« 9 », équivalent de la centaine).

    Cette fonction est la seule à décider ce qui est protégé. Le circuit avec le
    catalogue collectif et l'import de fichiers s'y adressent tous les deux :
    deux implémentations de la même règle finiraient par diverger, et la
    divergence se paierait en zones locales effacées.
    """
    if isinstance(reglage, str):
        elements = [e.strip() for e in reglage.split(",") if e.strip()]
    else:
        elements = list(reglage or ZONES_LOCALES_DEFAUT)

    codes = set()
    for element in elements:
        motif = (element or "").strip().upper()
        if re.fullmatch(r"\d{3}", motif):
            codes.add(motif)
        elif re.fullmatch(r"\d{2}X", motif):
            codes.update(f"{motif[:2]}{chiffre}" for chiffre in "0123456789")
        elif re.fullmatch(r"\dXX", motif) or re.fullmatch(r"\d", motif):
            tete = motif[0]
            codes.update(f"{tete}{d}{u}" for d in "0123456789" for u in "0123456789")
    return codes


def est_protegee(code: str, codes_proteges: set) -> bool:
    """Vrai si cette zone est préservée lors d'une mise à jour venue de l'extérieur."""
    return (code or "").strip() in codes_proteges


def fusionner(locale: list, distante: list, reglage=None) -> dict:
    """Fusionne une notice du réseau avec la notice locale, en protégeant le local.

    Les zones sont données sous la forme employée par l'application : une liste de
    dictionnaires portant un code et des sous-zones. Le résultat rend les zones à
    écrire et le détail de ce qui a été préservé, parce qu'un circuit automatique
    doit pouvoir rendre compte de ce qu'il a fait.

    Une zone protégée absente en local ne se fabrique pas : si le réseau en porte
    une, elle est écartée plutôt qu'importée, faute de quoi la protection
    laisserait entrer par la porte ce qu'elle défend par la fenêtre.
    """
    protegees = zones_protegees(reglage)
    conservees = [z for z in locale if (z.get("code") or "") in protegees]
    ecartees = [z for z in distante if (z.get("code") or "") in protegees]
    reprises = [z for z in distante if (z.get("code") or "") not in protegees]

    return {
        "zones": reprises + conservees,
        "conservees": sorted({z.get("code") for z in conservees}),
        "ecartees": sorted({z.get("code") for z in ecartees}),
        "reprises": len(reprises),
    }


def _valeurs_035(zones: list) -> list:
    valeurs = []
    for zone in zones or []:
        if (zone.get("code") or "") != "035":
            continue
        for sz in zone.get("sous_zones") or []:
            if (sz.get("code") or "") == "a" and (sz.get("valeur") or "").strip():
                valeurs.append(sz["valeur"].strip())
    return valeurs


def ordonner_identifiants(valeurs: list) -> list:
    """Range les identifiants de la zone 035, celui du catalogue collectif en tête.

    L'ordre n'est pas cosmétique : plusieurs traitements prennent le premier
    identifiant rencontré, et un identifiant de fournisseur placé devant celui du
    catalogue collectif les enverrait au mauvais endroit.
    """
    collectif = [v for v in valeurs if ppn_valide(v)]
    autres = [v for v in valeurs if not ppn_valide(v)]
    return collectif + autres


def identifiant_exportable(valeur: str) -> bool:
    """Vrai si l'identifiant part dans les exports de comparaison entre catalogues.

    Seul l'identifiant du catalogue collectif, sous sa forme exacte, est exporté :
    comparer deux catalogues sur des identifiants de provenances mêlées produirait
    des rapprochements faux.
    """
    return ppn_valide(valeur)


def controler_notice(zones: list, reglage=None) -> dict:
    """Contrôle une notice avant enregistrement : identifiants et zones locales.

    Renvoie les anomalies plutôt qu'une exception : l'appelant décide s'il refuse
    la saisie ou s'il la range au rapport pour correction ultérieure.
    """
    valeurs = _valeurs_035(zones)
    collectifs = [v for v in valeurs if ppn_valide(v)]
    # Une valeur qui se présente comme un identifiant du catalogue collectif sans
    # en respecter la forme est une anomalie, qu'elle soit rattrapable ou non :
    # la laisser passer, c'est la retrouver six mois plus tard dans un traitement.
    suspects = [v for v in valeurs
                if not ppn_valide(v) and v.strip().upper().startswith("(PPN)")]

    anomalies = []
    if len(collectifs) > 1:
        anomalies.append({"code": "ppn_multiple",
                          "message": "Plusieurs identifiants du catalogue collectif "
                                     "sur la même notice.",
                          "valeurs": collectifs})
    for v in suspects:
        anomalies.append({"code": "ppn_mal_forme",
                          "message": "Identifiant du catalogue collectif mal formé : "
                                     "il faut (PPN), huit chiffres, puis un chiffre ou X.",
                          "valeurs": [v]})

    return {
        "ppn": collectifs[0] if collectifs else None,
        "identifiants": ordonner_identifiants(valeurs),
        "zones_locales": sorted({z.get("code") for z in zones or []
                                 if (z.get("code") or "") in zones_protegees(reglage)}),
        "anomalies": anomalies,
    }


def url_notice(ppn: str) -> str | None:
    """Adresse de la notice dans le catalogue collectif, pour le rapport d'import.

    Elle est portée sur les lignes en échec : elle évite au catalogueur de
    retaper l'identifiant pour aller voir la source.
    """
    normalise = normaliser_ppn(ppn)
    if not normalise:
        return None
    return f"https://www.sudoc.fr/{normalise.replace('(PPN)', '')}"


MOTIFS_ECHEC = {
    "ppn_absent": "Identifiant du catalogue collectif absent",
    "ppn_mal_forme": "Identifiant mal formé",
    "ppn_multiple": "Plusieurs identifiants sur la même notice",
    "notice_introuvable": "Notice absente du catalogue local",
    "doublon_ppn": "Même identifiant sur plusieurs notices locales",
    "format_illisible": "Notice illisible dans le fichier reçu",
    "reseau": "Transfert interrompu",
}


def regrouper_echecs(lignes: list) -> list:
    """Regroupe les lignes en échec par motif, comme le rapport quotidien l'exige.

    Le regroupement par cause est ce qui rend le rapport exploitable : dix notices
    rejetées pour la même raison se corrigent d'un geste, tandis qu'une liste à
    plat oblige à rouvrir chaque ligne pour comprendre.
    """
    par_motif: dict = {}
    for ligne in lignes or []:
        motif = ligne.get("motif") or "format_illisible"
        par_motif.setdefault(motif, []).append(ligne)

    return [{
        "motif": motif,
        "libelle": MOTIFS_ECHEC.get(motif, motif),
        "nombre": len(elements),
        "electroniques": sum(1 for e in elements if e.get("support") == "electronique"),
        "imprimes": sum(1 for e in elements if e.get("support") != "electronique"),
        "lignes": elements,
    } for motif, elements in sorted(par_motif.items(), key=lambda kv: -len(kv[1]))]
