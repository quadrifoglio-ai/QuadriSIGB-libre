"""Règles de gestion des crédits budgétaires : transferts, chargement depuis un
fichier tableur, exercices et devises.

Pourquoi un module séparé du routeur : les décisions prises ici — refuser un
transfert, rejeter une ligne de fichier, interdire l'ouverture d'un exercice —
sont celles qui engagent la comptabilité de l'établissement. Elles doivent être
lisibles et vérifiables sans base de données, donc écrites comme des fonctions
pures qui reçoivent des dictionnaires et rendent un motif de refus ou un plan
d'écriture. Le routeur ne fait plus que lire la base, appeler ces fonctions,
puis écrire ce qu'elles ont décidé.

Aucune fonction de ce module n'ouvre de connexion ni n'écrit quoi que ce soit.
"""

import csv
import io
import re
import unicodedata
from datetime import date, datetime, timedelta

# ── Devises ──────────────────────────────────────────────────────────────────
# Codes ISO 4217. La liste sert à peupler le sélecteur et à valider une saisie ;
# elle n'est pas exhaustive et n'a pas à l'être : un code de trois lettres
# majuscules absent de la liste est accepté, parce qu'un établissement qui paie
# un fournisseur dans une devise rare ne doit pas attendre une livraison de
# logiciel pour saisir son budget.
DEVISES = [
    ("EUR", "Euro", "€"),
    ("USD", "Dollar des États-Unis", "$"),
    ("GBP", "Livre sterling", "£"),
    ("CHF", "Franc suisse", "CHF"),
    ("CAD", "Dollar canadien", "$ CA"),
    ("JPY", "Yen", "¥"),
    ("SEK", "Couronne suédoise", "kr"),
    ("DKK", "Couronne danoise", "kr"),
    ("NOK", "Couronne norvégienne", "kr"),
    ("AUD", "Dollar australien", "$ AU"),
    ("MAD", "Dirham marocain", "DH"),
    ("XPF", "Franc Pacifique", "F"),
]
DEVISE_DEFAUT = "EUR"
_RE_DEVISE = re.compile(r"^[A-Z]{3}$")


def normaliser_devise(code, defaut=DEVISE_DEFAUT):
    """Rend un code devise en majuscules, ou le défaut si la saisie est vide.

    Lève ValueError sur un code manifestement faux plutôt que de le remplacer en
    silence par l'euro : un budget libellé dans la mauvaise devise ne se voit pas
    à l'écran, il se découvre à la clôture.
    """
    if code is None or str(code).strip() == "":
        return defaut
    code = str(code).strip().upper()
    if not _RE_DEVISE.match(code):
        raise ValueError(
            f"« {code} » n'est pas un code devise ISO 4217 (trois lettres, ex. EUR, USD, CHF)."
        )
    return code


def libelle_devise(code):
    for c, libelle, _symbole in DEVISES:
        if c == code:
            return libelle
    return code


# ── Montants ─────────────────────────────────────────────────────────────────

def lire_montant(valeur):
    """Convertit une saisie de tableur en montant.

    Accepte les écritures françaises et anglo-saxonnes : « 1 234,56 », « 1,234.56 »,
    « 1234.56 », « 12 500 € », l'espace insécable des exports de tableur et le
    signe moins. Lève ValueError si la valeur ne se lit pas — un montant illisible
    est un rejet, jamais un zéro.
    """
    if valeur is None:
        raise ValueError("montant vide")
    if isinstance(valeur, (int, float)):
        return round(float(valeur), 2)
    txt = str(valeur).strip()
    if not txt:
        raise ValueError("montant vide")
    # Retirer symboles monétaires, codes devise collés et espaces (y compris
    # l'espace insécable et l'espace fine que produisent les tableurs).
    txt = txt.replace(" ", "").replace(" ", "").replace(" ", "")
    txt = re.sub(r"[€$£¥]|[A-Za-z]{3}$", "", txt)
    negatif = txt.startswith("-")
    txt = txt.lstrip("+-")
    if not txt:
        raise ValueError("montant vide")
    # Quand les deux séparateurs sont présents, le dernier des deux est le
    # séparateur décimal ; l'autre groupe les milliers.
    if "," in txt and "." in txt:
        if txt.rfind(",") > txt.rfind("."):
            txt = txt.replace(".", "").replace(",", ".")
        else:
            txt = txt.replace(",", "")
    elif "," in txt:
        txt = txt.replace(",", ".")
    if not re.match(r"^\d+(\.\d+)?$", txt):
        raise ValueError(f"« {valeur} » ne se lit pas comme un montant")
    montant = round(float(txt), 2)
    return -montant if negatif else montant


# ── Transfert de crédits entre deux enveloppes ───────────────────────────────

def motif_de_refus_transfert(source, cible, montant, note, disponible_source,
                             statut_exercice="ouvert"):
    """Rend le motif de refus d'un transfert, ou None s'il peut être écrit.

    `source` et `cible` sont des dictionnaires d'enveloppe (id, nom, annee,
    devise, montant_cible). `disponible_source` est le crédit encore libre sur
    l'enveloppe de départ, c'est-à-dire sa dotation moins le réalisé et moins
    l'engagé — pas sa dotation brute : retirer des crédits déjà dépensés
    fabriquerait un dépassement invisible sur l'enveloppe de départ.
    """
    if source is None:
        return "Enveloppe de départ introuvable."
    if cible is None:
        return "Enveloppe d'arrivée introuvable."
    if source["id"] == cible["id"]:
        return "Le départ et l'arrivée désignent la même enveloppe."
    if montant is None or montant <= 0:
        return "Le montant d'un transfert doit être strictement positif."
    if not (note or "").strip():
        return ("Un transfert de crédits porte obligatoirement une note de "
                "transaction : elle est la seule pièce qui explique le mouvement "
                "à la clôture de l'exercice.")
    if int(source["annee"]) != int(cible["annee"]):
        return (f"Les deux enveloppes n'appartiennent pas au même exercice "
                f"({source['annee']} et {cible['annee']}). Un mouvement entre "
                f"exercices se fait par reconduction, pas par transfert.")
    if statut_exercice in ("clos", "archive"):
        etat = "clos" if statut_exercice == "clos" else "archivé"
        return (f"L'exercice {source['annee']} est {etat} : ses crédits ne bougent "
                f"plus. Rouvrez-le si le mouvement doit vraiment y être imputé.")
    dev_source = source.get("devise") or DEVISE_DEFAUT
    dev_cible = cible.get("devise") or DEVISE_DEFAUT
    if dev_source != dev_cible:
        return (f"Les deux enveloppes ne sont pas dans la même devise "
                f"({dev_source} et {dev_cible}). L'application n'applique aucun "
                f"taux de change de sa propre initiative : ouvrez une enveloppe "
                f"dans la devise d'arrivée et saisissez le montant converti.")
    if disponible_source is not None and montant > disponible_source + 0.001:
        return (f"L'enveloppe « {source['nom']} » ne dispose que de "
                f"{disponible_source:.2f} {dev_source} une fois le réalisé et "
                f"l'engagé déduits ; le transfert demandé porte sur "
                f"{montant:.2f} {dev_source}.")
    return None


def motif_de_refus_annulation(mouvement, statut_exercice="ouvert",
                              disponible_cible=None):
    """Rend le motif de refus de la contrepassation d'un mouvement, ou None.

    Un mouvement ne se supprime jamais : on écrit le mouvement inverse et on
    marque l'original comme contrepassé. L'historique reste donc complet, ce qui
    est précisément ce qu'un contrôle de gestion vient y chercher.
    """
    if mouvement is None:
        return "Mouvement introuvable."
    if mouvement.get("annule_le"):
        return "Ce mouvement a déjà été contrepassé."
    if statut_exercice in ("clos", "archive"):
        etat = "clos" if statut_exercice == "clos" else "archivé"
        return (f"L'exercice {mouvement['annee']} est {etat} : ses mouvements ne "
                f"se contrepassent plus.")
    montant = float(mouvement.get("montant") or 0)
    # Contrepasser rend les crédits à l'enveloppe de départ et les retire de
    # l'enveloppe d'arrivée. Le retrait doit rester compatible avec ce qui a
    # déjà été dépensé ou engagé sur l'arrivée depuis le transfert.
    if disponible_cible is not None and montant > disponible_cible + 0.001:
        devise = mouvement.get("devise") or DEVISE_DEFAUT
        return (f"L'enveloppe d'arrivée a déjà consommé ces crédits : il n'y reste "
                f"que {disponible_cible:.2f} {devise} disponibles alors que la "
                f"contrepassation en retirerait {montant:.2f} {devise}.")
    return None


# ── Lecture d'un fichier de crédits au format tableur ─────────────────────────

COLONNES_ATTENDUES = {
    "enveloppe": ("enveloppe", "libelle", "nom", "compte", "ligne", "ligne_budgetaire"),
    "annee": ("annee", "exercice"),
    "montant": ("montant", "credits", "credit", "dotation", "budget"),
    "devise": ("devise", "monnaie", "currency"),
    "note": ("note", "commentaire", "motif", "observation", "libelle_operation"),
    "mode": ("mode", "operation", "sens"),
}
MODES = ("remplacer", "ajouter")


def _sans_accents(txt):
    return "".join(c for c in unicodedata.normalize("NFD", txt)
                   if unicodedata.category(c) != "Mn")


def normaliser_entete(nom):
    """Ramène un intitulé de colonne à sa forme canonique.

    Les fichiers viennent d'un service financier et non de l'application : leurs
    en-têtes portent des accents, des majuscules, des espaces et parfois un
    astérisque. On les compare donc sur une forme réduite, pas à l'identique.
    """
    txt = _sans_accents(str(nom or "")).lower().strip()
    txt = re.sub(r"[^a-z0-9]+", "_", txt).strip("_")
    for canonique, variantes in COLONNES_ATTENDUES.items():
        if txt in variantes:
            return canonique
    return txt


def _lignes_depuis_csv(contenu):
    try:
        texte = contenu.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Les exports de tableur sous Windows sortent encore en cp1252 ; le
        # refuser rendrait la fonction inutilisable là où elle sert le plus.
        texte = contenu.decode("cp1252", errors="replace")
    premiere = texte.splitlines()[0] if texte.splitlines() else ""
    delimiteur = max((";", ",", "\t"), key=premiere.count)
    if premiere.count(delimiteur) == 0:
        delimiteur = ";"
    lecteur = csv.reader(io.StringIO(texte), delimiter=delimiteur)
    return [list(r) for r in lecteur]


def _lignes_depuis_xlsx(contenu):
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise ValueError(
            "La lecture des classeurs .xlsx demande la bibliothèque openpyxl, "
            "absente de cette installation. Enregistrez le fichier au format CSV "
            "(séparateur point-virgule) et rechargez-le."
        )
    classeur = load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
    feuille = classeur.worksheets[0]
    lignes = []
    for ligne in feuille.iter_rows(values_only=True):
        lignes.append(["" if c is None else c for c in ligne])
    classeur.close()
    return lignes


def lire_tableur(contenu, nom_fichier):
    """Rend la liste des lignes brutes d'un fichier tableur (liste de listes).

    Le format est déduit de l'extension. Le .xls binaire est refusé avec la
    marche à suivre plutôt qu'analysé au jugé : un fichier mal lu produirait des
    montants faux, ce qui est pire qu'un refus.
    """
    nom = (nom_fichier or "").lower()
    if nom.endswith(".xlsx") or nom.endswith(".xlsm"):
        return _lignes_depuis_xlsx(contenu)
    if nom.endswith(".xls"):
        raise ValueError(
            "Le format .xls (classeur Excel antérieur à 2007) n'est pas lu. "
            "Réenregistrez le fichier en .xlsx ou en CSV."
        )
    if nom.endswith((".csv", ".tsv", ".txt")) or not nom:
        return _lignes_depuis_csv(contenu)
    raise ValueError(
        f"Extension inattendue pour « {nom_fichier} ». Formats lus : .csv, .tsv, .xlsx."
    )


def analyser_tableur(contenu, nom_fichier):
    """Rend (entetes, lignes) où chaque ligne est un dict colonne → valeur.

    Le numéro de ligne du fichier est conservé dans la clé `_ligne` : c'est lui
    que le rapport de rejets affiche, pour que l'agent retrouve la ligne fautive
    dans son propre tableur sans la recompter.
    """
    brut = lire_tableur(contenu, nom_fichier)
    brut = [ligne for ligne in brut if any(str(c).strip() for c in ligne)]
    if not brut:
        raise ValueError("Le fichier ne contient aucune ligne.")
    entetes = [normaliser_entete(c) for c in brut[0]]
    if "enveloppe" not in entetes:
        raise ValueError(
            "Colonne « enveloppe » absente de la première ligne. Le fichier doit "
            "porter une ligne d'en-tête avec au minimum les colonnes "
            "« enveloppe » et « montant »."
        )
    if "montant" not in entetes:
        raise ValueError(
            "Colonne « montant » absente de la première ligne. Le fichier doit "
            "porter une ligne d'en-tête avec au minimum les colonnes "
            "« enveloppe » et « montant »."
        )
    lignes = []
    for numero, ligne in enumerate(brut[1:], start=2):
        enregistrement = {"_ligne": numero}
        for index, entete in enumerate(entetes):
            valeur = ligne[index] if index < len(ligne) else ""
            enregistrement[entete] = valeur if not isinstance(valeur, str) else valeur.strip()
        lignes.append(enregistrement)
    return entetes, lignes


def cle_enveloppe(nom):
    """Clé de rapprochement d'un nom d'enveloppe, insensible à la casse, aux
    accents et aux espaces multiples. Le fichier vient d'un autre système : il
    écrit « Sciences humaines » là où le catalogue écrit « SCIENCES HUMAINES »."""
    txt = _sans_accents(str(nom or "")).lower()
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def indexer_enveloppes(enveloppes):
    """Construit l'index de rapprochement nom → enveloppes.

    Une même arborescence peut porter deux enveloppes de même nom sous deux
    parents différents (« Monographies » sous Droit et sous Sciences). L'index
    garde donc la liste complète et le rapprochement rejette l'ambiguïté au lieu
    d'en choisir une : créditer la mauvaise ligne budgétaire ne se voit pas.
    Un chemin complet « Droit > Monographies » lève l'ambiguïté.
    """
    par_nom = {}
    par_chemin = {}
    par_id = {e["id"]: e for e in enveloppes}
    for env in enveloppes:
        par_nom.setdefault(cle_enveloppe(env["nom"]), []).append(env)
        segments, courant, garde = [], env, 0
        while courant is not None and garde < 50:
            segments.append(courant["nom"])
            courant = par_id.get(courant.get("parent_id")) if courant.get("parent_id") else None
            garde += 1
        chemin = " > ".join(reversed(segments))
        par_chemin[cle_enveloppe(chemin)] = env
    return {"par_nom": par_nom, "par_chemin": par_chemin}


def preparer_chargement(lignes, enveloppes, annee, mode_defaut="remplacer",
                        statuts_exercices=None):
    """Confronte les lignes du fichier aux enveloppes et rend (operations, rejets).

    Rien n'est écrit ici. Une opération décrit ce qu'il faudra écrire :
    l'enveloppe visée, le montant avant, le montant après et le mouvement à
    journaliser. Un rejet décrit une ligne écartée, avec son numéro dans le
    fichier et la raison en clair.

    Le mode « remplacer » fixe la dotation à la valeur du fichier — c'est le cas
    normal d'un chargement venu du système financier, qui fait autorité. Le mode
    « ajouter » cumule, pour les fichiers d'abondement en cours d'exercice.
    """
    statuts_exercices = statuts_exercices or {}
    index = indexer_enveloppes(enveloppes)
    operations, rejets = [], []
    vues = {}

    for ligne in lignes:
        numero = ligne.get("_ligne")
        nom = str(ligne.get("enveloppe") or "").strip()

        def rejeter(motif):
            rejets.append({"ligne": numero, "enveloppe": nom,
                           "montant": str(ligne.get("montant") or ""), "motif": motif})

        if not nom:
            rejeter("Nom d'enveloppe vide.")
            continue

        # Exercice de la ligne : celui du fichier s'il est donné, sinon celui du
        # chargement. Une ligne qui vise un autre exercice que celui demandé est
        # écartée : un chargement porte sur un exercice et un seul.
        annee_ligne = annee
        if ligne.get("annee") not in (None, ""):
            try:
                annee_ligne = int(str(ligne["annee"]).strip()[:4])
            except ValueError:
                rejeter(f"Exercice « {ligne['annee']} » illisible.")
                continue
        if annee_ligne != annee:
            rejeter(f"La ligne vise l'exercice {annee_ligne}, le chargement porte sur {annee}.")
            continue

        cle = cle_enveloppe(nom)
        env = index["par_chemin"].get(cle)
        if env is None:
            candidats = index["par_nom"].get(cle, [])
            if not candidats:
                rejeter(f"Aucune enveloppe nommée « {nom} » sur l'exercice {annee}.")
                continue
            if len(candidats) > 1:
                parents = ", ".join(str(c.get("parent_nom") or "racine") for c in candidats)
                rejeter(f"Le nom « {nom} » désigne {len(candidats)} enveloppes "
                        f"(sous : {parents}). Écrivez le chemin complet, "
                        f"par exemple « Droit > {nom} ».")
                continue
            env = candidats[0]

        if env["id"] in vues:
            rejeter(f"L'enveloppe « {nom} » est déjà servie par la ligne {vues[env['id']]} "
                    f"du fichier. Regroupez les montants sur une seule ligne.")
            continue

        statut = statuts_exercices.get(int(env["annee"]), "ouvert")
        if statut in ("clos", "archive"):
            rejeter(f"L'exercice {env['annee']} est {'clos' if statut == 'clos' else 'archivé'} : "
                    f"ses crédits ne bougent plus.")
            continue

        try:
            montant = lire_montant(ligne.get("montant"))
        except ValueError as e:
            rejeter(f"Montant illisible : {e}.")
            continue

        devise_env = env.get("devise") or DEVISE_DEFAUT
        if str(ligne.get("devise") or "").strip():
            try:
                devise_ligne = normaliser_devise(ligne["devise"])
            except ValueError as e:
                rejeter(str(e))
                continue
            if devise_ligne != devise_env:
                rejeter(f"Le fichier libelle la ligne en {devise_ligne} alors que "
                        f"l'enveloppe « {env['nom']} » tient ses crédits en {devise_env}.")
                continue

        mode = str(ligne.get("mode") or mode_defaut).strip().lower()
        mode = {"remplacement": "remplacer", "ajout": "ajouter",
                "abondement": "ajouter"}.get(mode, mode)
        if mode not in MODES:
            rejeter(f"Mode « {mode} » inconnu : attendu « remplacer » ou « ajouter ».")
            continue

        avant = round(float(env.get("montant_cible") or 0), 2)
        apres = round(montant if mode == "remplacer" else avant + montant, 2)
        if apres < 0:
            rejeter(f"La ligne ramènerait la dotation de « {env['nom']} » à "
                    f"{apres:.2f} {devise_env}, ce qui n'a pas de sens.")
            continue

        vues[env["id"]] = numero
        operations.append({
            "ligne": numero,
            "enveloppe_id": env["id"],
            "enveloppe_nom": env["nom"],
            "annee": int(env["annee"]),
            "devise": devise_env,
            "mode": mode,
            "avant": avant,
            "apres": apres,
            "delta": round(apres - avant, 2),
            "note": (str(ligne.get("note") or "").strip()
                     or f"Chargement de crédits, ligne {numero} du fichier"),
        })

    return operations, rejets


def rapport_csv(rejets):
    """Rend le rapport de rejets au format CSV, séparateur point-virgule et
    BOM UTF-8 : c'est ce qu'un tableur francophone ouvre sans boîte de dialogue
    d'import et sans casser les accents."""
    sortie = io.StringIO()
    graveur = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
    graveur.writerow(["Ligne du fichier", "Enveloppe", "Montant", "Motif du rejet"])
    for rejet in rejets:
        graveur.writerow([rejet.get("ligne"), rejet.get("enveloppe"),
                          rejet.get("montant"), rejet.get("motif")])
    return "﻿" + sortie.getvalue()


# ── Exercices budgétaires ────────────────────────────────────────────────────

STATUTS_EXERCICE = ("prepare", "ouvert", "clos", "archive")
OUVERTURE_ANTICIPEE_DEFAUT = 30


def periode_par_defaut(annee, debut_mois=1, debut_jour=1):
    """Période fiscale par défaut d'un exercice : douze mois à compter du jour
    d'ouverture réglé pour l'établissement. Le paramétrage du mois de départ
    existe parce que tous les budgets ne suivent pas l'année civile."""
    debut = date(annee, debut_mois, debut_jour)
    fin = date(annee + 1, debut_mois, debut_jour) - timedelta(days=1)
    return debut, fin


def date_ouverture_possible(date_debut, jours_anticipation):
    """Première date à laquelle l'exercice peut être ouvert."""
    return date_debut - timedelta(days=max(0, int(jours_anticipation or 0)))


def motif_de_refus_ouverture(exercice, aujourdhui=None,
                             jours_anticipation=OUVERTURE_ANTICIPEE_DEFAUT,
                             nb_enveloppes=None, force=False):
    """Rend le motif de refus de l'ouverture d'un exercice, ou None.

    La règle tient en une phrase : un exercice
    s'ouvre avant le début de sa période fiscale, mais pas n'importe quand. La
    fenêtre d'anticipation est réglée par l'établissement ; elle vaut trente
    jours à la livraison. Elle existe pour que la préparation du budget de
    l'année suivante n'ouvre pas par mégarde une deuxième caisse dans laquelle
    les commandes de l'année en cours iraient s'imputer.

    `force` lève la seule règle de calendrier, et seulement pour un
    administrateur général ; le reste des règles tient dans tous les cas.
    """
    if exercice is None:
        return "Exercice introuvable."
    statut = exercice.get("statut") or "prepare"
    if statut == "ouvert":
        return f"L'exercice {exercice['annee']} est déjà ouvert."
    if statut == "clos":
        return (f"L'exercice {exercice['annee']} est clos. Sa réouverture passe par "
                f"le bouton de réouverture, qui est journalisé.")
    if statut == "archive":
        return (f"L'exercice {exercice['annee']} est archivé. Désarchivez-le avant "
                f"toute autre opération.")
    if nb_enveloppes is not None and nb_enveloppes == 0:
        return (f"L'exercice {exercice['annee']} ne porte aucune enveloppe. "
                f"Reconduisez l'exercice précédent ou créez au moins une enveloppe "
                f"avant de l'ouvrir.")
    aujourdhui = aujourdhui or date.today()
    if isinstance(aujourdhui, datetime):
        aujourdhui = aujourdhui.date()
    debut = exercice.get("date_debut")
    if isinstance(debut, str):
        debut = date.fromisoformat(debut[:10])
    if isinstance(debut, datetime):
        debut = debut.date()
    if debut is None:
        debut, _ = periode_par_defaut(int(exercice["annee"]))
    anticipation = exercice.get("ouverture_anticipee_jours")
    if anticipation is None:
        anticipation = jours_anticipation
    if force:
        return None
    possible = date_ouverture_possible(debut, anticipation)
    if aujourdhui < possible:
        return (f"L'exercice {exercice['annee']} commence le "
                f"{debut.strftime('%d/%m/%Y')} et s'ouvre au plus tôt "
                f"{int(anticipation)} jours avant, soit à partir du "
                f"{possible.strftime('%d/%m/%Y')}.")
    return None


def motif_de_refus_cloture(exercice, engage=0.0, force=False):
    """Rend le motif de refus de la clôture d'un exercice, ou None.

    Un exercice qui porte encore des commandes envoyées et non reçues ne se
    clôture pas d'un clic : l'engagement retomberait sur un exercice fermé, et la
    facture arriverait sans ligne budgétaire pour la recevoir. La clôture forcée
    reste possible pour un administrateur général, et laisse une trace au journal.
    """
    if exercice is None:
        return "Exercice introuvable."
    statut = exercice.get("statut") or "prepare"
    if statut == "clos":
        return f"L'exercice {exercice['annee']} est déjà clos."
    if statut == "archive":
        return f"L'exercice {exercice['annee']} est archivé."
    if statut == "prepare":
        return (f"L'exercice {exercice['annee']} n'a jamais été ouvert : il n'y a "
                f"rien à clore. Supprimez ses enveloppes si la préparation est "
                f"abandonnée.")
    if not force and engage and engage > 0.009:
        devise = exercice.get("devise") or DEVISE_DEFAUT
        return (f"L'exercice {exercice['annee']} porte encore {engage:.2f} {devise} "
                f"de commandes envoyées et non reçues. Réceptionnez ou annulez ces "
                f"lignes, ou clôturez en forçant si l'établissement assume de "
                f"reporter ces engagements.")
    return None


def motif_de_refus_archivage(exercice):
    """Rend le motif de refus de l'archivage d'un exercice, ou None.

    L'archivage sort l'exercice des listes courantes sans rien effacer : ses
    enveloppes restent lisibles et restent une source de reconduction valable
    pour les exercices suivants. C'est la raison pour laquelle il ne demande
    aucune condition au-delà de la clôture préalable.
    """
    if exercice is None:
        return "Exercice introuvable."
    statut = exercice.get("statut") or "prepare"
    if statut == "archive":
        return f"L'exercice {exercice['annee']} est déjà archivé."
    if statut != "clos":
        return (f"Seul un exercice clos s'archive. L'exercice {exercice['annee']} "
                f"est actuellement à l'état « {statut} ».")
    return None


def motif_de_refus_ecriture(exercice):
    """Rend le motif de refus d'une écriture sur un exercice, ou None.

    Sert de garde commune à la création d'enveloppe, au transfert, au chargement
    et à la reconduction : une fois l'exercice clos, la seule opération qui reste
    est sa réouverture explicite.
    """
    if exercice is None:
        return None  # exercice non déclaré : traité comme ouvert, cf. routeur
    statut = exercice.get("statut") or "prepare"
    if statut == "clos":
        return (f"L'exercice {exercice['annee']} est clos : ses enveloppes ne se "
                f"modifient plus. Rouvrez-le d'abord si l'écriture doit vraiment "
                f"y être portée.")
    if statut == "archive":
        return (f"L'exercice {exercice['annee']} est archivé : ses enveloppes sont "
                f"consultables et reconductibles, mais plus modifiables.")
    return None
