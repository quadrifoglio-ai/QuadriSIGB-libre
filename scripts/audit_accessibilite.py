#!/usr/bin/env python3
"""
Audit d'accessibilité outillé du SIGB (règles WCAG 2.1 niveaux A et AA).

Un navigateur sans interface parcourt un échantillon de pages représentatif des
cinq domaines de l'application — catalogue public, compte lecteur, catalogage,
circulation, administration — y injecte le moteur d'analyse axe-core et relève
les violations détectables automatiquement.

Le script rend un rapport lisible (par page : règle, gravité, sélecteur fautif)
puis un total, et sort en code d'erreur non nul dès qu'une violation apparaît.
Il sert aussi bien à la main, pendant le développement, que dans la chaîne
d'intégration, où il tient lieu de porte de qualité.

axe-core est lu depuis le paquet installé dans frontend/node_modules : aucune
requête vers un domaine tiers n'est faite pendant la mesure.

Prérequis :
    pip install playwright && python -m playwright install chromium
    cd frontend && npm ci

Exemples :
    python3 scripts/audit_accessibilite.py
    python3 scripts/audit_accessibilite.py --url http://localhost:5173
    python3 scripts/audit_accessibilite.py --domaines catalogue,circulation
    python3 scripts/audit_accessibilite.py --json rapport_accessibilite.json

Codes de sortie :
    0 — aucune violation sur l'échantillon
    1 — au moins une violation
    2 — l'audit n'a pas pu être mené (application injoignable, page en échec…)
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHEMIN_AXE = os.path.join(RACINE, "frontend", "node_modules", "axe-core", "axe.min.js")

# Étiquettes axe-core correspondant aux critères de niveaux A et AA, seuls
# niveaux exigibles. Les règles « best-practice » sont écartées : elles ne
# correspondent à aucun critère opposable et transformeraient la porte de
# qualité en source de bruit.
ETIQUETTES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]

# Échantillon de pages. Chaque entrée porte le domaine fonctionnel, le chemin
# (le routage se fait par chemin, pas par ancre), le profil d'authentification
# et un sélecteur d'attente : le rendu est asynchrone, mesurer avant que la page
# soit peinte reviendrait à mesurer une page vide.
#
# Les jetons {notice_publique}, {notice_agent} et {usager} sont remplacés par des
# identifiants découverts dans la base au démarrage de l'audit.
PAGES = [
    # ── Catalogue public ────────────────────────────────────────────────────
    {"domaine": "catalogue", "titre": "Accueil du site public",
     "chemin": "/", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "catalogue", "titre": "Résultats de recherche et facettes",
     "chemin": "/catalogue?q=roman", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "catalogue", "titre": "Recherche avancée publique",
     "chemin": "/catalogue/recherche-avancee", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "catalogue", "titre": "Fiche détaillée d'un document",
     "chemin": "/catalogue/{notice_publique}", "profil": "anonyme", "attente": "main#main-content"},

    # ── Portail ─────────────────────────────────────────────────────────────
    {"domaine": "portail", "titre": "Réseau des bibliothèques",
     "chemin": "/bibliotheque", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "portail", "titre": "Page d'une bibliothèque",
     "chemin": "/bibliotheques/{bibliotheque}", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "portail", "titre": "Agenda",
     "chemin": "/agenda", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "portail", "titre": "Fiche d'un événement",
     "chemin": "/agenda/{evenement}", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "portail", "titre": "Actualités",
     "chemin": "/actualites", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "portail", "titre": "Ressources en ligne",
     "chemin": "/ressources-en-ligne", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "portail", "titre": "Application mobile",
     "chemin": "/application", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "portail", "titre": "Accessibilité",
     "chemin": "/accessibilite", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "administration-portail", "titre": "Articles du portail",
     "chemin": "/admin/portail/articles", "profil": "agent", "attente": "main"},
    {"domaine": "administration-portail", "titre": "Agenda du portail",
     "chemin": "/admin/portail/agenda", "profil": "agent", "attente": "main"},
    {"domaine": "administration-portail", "titre": "Réglages du portail",
     "chemin": "/admin/portail/reglages", "profil": "agent", "attente": "main"},
    {"domaine": "administration-portail", "titre": "Personnalisation",
     "chemin": "/admin/personnalisation", "profil": "agent", "attente": "main"},

    # ── Compte lecteur ──────────────────────────────────────────────────────
    {"domaine": "compte-lecteur", "titre": "Connexion au compte lecteur",
     "chemin": "/mon-compte/login", "profil": "anonyme", "attente": "main#main-content"},
    {"domaine": "compte-lecteur", "titre": "Tableau de bord du lecteur connecté",
     "chemin": "/mon-compte", "profil": "lecteur", "attente": "main#main-content"},
    {"domaine": "compte-lecteur", "titre": "Préinscription en ligne",
     "chemin": "/preinscription", "profil": "anonyme", "attente": "main#main-content"},

    # ── Catalogage ──────────────────────────────────────────────────────────
    {"domaine": "catalogage", "titre": "Liste des notices",
     "chemin": "/notices", "profil": "agent", "attente": "main"},
    {"domaine": "catalogage", "titre": "Éditeur de notice UNIMARC",
     "chemin": "/notices/{notice_agent}", "profil": "agent", "attente": "main"},
    {"domaine": "catalogage", "titre": "Fichier d'autorités",
     "chemin": "/autorites", "profil": "agent", "attente": "main"},
    {"domaine": "catalogage", "titre": "Recherche avancée professionnelle",
     "chemin": "/recherche-avancee", "profil": "agent", "attente": "main"},

    # ── Circulation ─────────────────────────────────────────────────────────
    {"domaine": "circulation", "titre": "Poste de prêt",
     "chemin": "/pret", "profil": "agent", "attente": "main"},
    {"domaine": "circulation", "titre": "Poste de retour",
     "chemin": "/retour", "profil": "agent", "attente": "main"},
    {"domaine": "circulation", "titre": "Réservations",
     "chemin": "/reservations", "profil": "agent", "attente": "main"},
    {"domaine": "circulation", "titre": "Amendes et régularisations",
     "chemin": "/amendes", "profil": "agent", "attente": "main"},
    {"domaine": "circulation", "titre": "Fiche d'un lecteur",
     "chemin": "/usagers/{usager}", "profil": "agent", "attente": "main"},

    # ── Administration ──────────────────────────────────────────────────────
    {"domaine": "administration", "titre": "Tableau de bord de pilotage",
     "chemin": "/dashboard", "profil": "agent", "attente": "main"},
    {"domaine": "administration", "titre": "Paramètres généraux",
     "chemin": "/admin/parametres", "profil": "agent", "attente": "main"},
    {"domaine": "administration", "titre": "Comptes du personnel",
     "chemin": "/admin/utilisateurs", "profil": "agent", "attente": "main"},
    {"domaine": "administration", "titre": "Règles de circulation",
     "chemin": "/admin/regles-circulation", "profil": "agent", "attente": "main"},
]

GRAVITES = {"critical": "critique", "serious": "sérieuse",
            "moderate": "modérée", "minor": "mineure"}


# ── Accès à l'API ───────────────────────────────────────────────────────────

def _appel(url, donnees=None, entetes=None, formulaire=False, delai=30):
    """Appel HTTP minimal (bibliothèque standard, aucune dépendance ajoutée)."""
    entetes = dict(entetes or {})
    corps = None
    if donnees is not None:
        if formulaire:
            corps = urllib.parse.urlencode(donnees).encode()
            entetes["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            corps = json.dumps(donnees).encode()
            entetes["Content-Type"] = "application/json"
    requete = urllib.request.Request(url, data=corps, headers=entetes)
    with urllib.request.urlopen(requete, timeout=delai) as reponse:  # noqa: S310
        return json.loads(reponse.read().decode() or "null")


def attendre_application(base, patience):
    """Attend que l'application réponde ; renvoie False si elle reste muette."""
    limite = time.time() + patience
    while time.time() < limite:
        try:
            with urllib.request.urlopen(base + "/api/public/params", timeout=5):  # noqa: S310
                return True
        except Exception:
            time.sleep(2)
    return False


def jeton_agent(base, identifiant, mot_de_passe):
    reponse = _appel(base + "/api/auth/login",
                     {"username": identifiant, "password": mot_de_passe},
                     formulaire=True)
    return reponse["access_token"]


def jeton_lecteur(base, carte, code):
    reponse = _appel(base + "/api/public/auth/login", {"numero": carte, "pin": code})
    return reponse.get("access_token")


def identifiants_de_travail(base, jeton):
    """Découvre dans la base les identifiants cités par l'échantillon."""
    trouves = {}
    entetes = {"Authorization": "Bearer " + jeton}

    catalogue = _appel(base + "/api/public/catalogue?q=&limit=1")
    resultats = catalogue.get("hits") or catalogue.get("results") or catalogue.get("items") or []
    if resultats:
        trouves["notice_publique"] = resultats[0].get("id") or resultats[0].get("notice_id")

    notices = _appel(base + "/api/notices?limit=1", entetes=entetes)
    lignes = notices.get("items") if isinstance(notices, dict) else notices
    if lignes:
        trouves["notice_agent"] = lignes[0]["id"]

    reseau = _appel(base + "/api/public/reseau")
    page = next((s["slug"] for s in reseau.get("sites", []) if s.get("slug")), None)
    if page:
        trouves["bibliotheque"] = page

    agenda = _appel(base + "/api/public/agenda?size=1")
    if agenda.get("events"):
        trouves["evenement"] = agenda["events"][0]["uid"]

    usagers = _appel(base + "/api/usagers?limit=1", entetes=entetes)
    lignes = usagers.get("items") if isinstance(usagers, dict) else usagers
    if lignes:
        trouves["usager"] = lignes[0]["id"]

    return trouves


# ── Mesure ──────────────────────────────────────────────────────────────────

def source_axe():
    if not os.path.exists(CHEMIN_AXE):
        raise SystemExit(
            "axe-core est introuvable dans frontend/node_modules.\n"
            "Installez les dépendances du front (cd frontend && npm ci) avant l'audit."
        )
    with open(CHEMIN_AXE, encoding="utf-8") as fichier:
        return fichier.read()


SCRIPT_MESURE = """
async (etiquettes) => {
  const resultat = await window.axe.run(document, {
    runOnly: { type: 'tag', values: etiquettes },
    resultTypes: ['violations'],
  })
  return resultat.violations.map(v => ({
    regle: v.id,
    gravite: v.impact,
    description: v.help,
    aide: v.helpUrl,
    cibles: v.nodes.map(n => ({
      selecteur: Array.isArray(n.target) ? n.target.join(' ') : String(n.target),
      resume: (n.failureSummary || '').replace(/\\s+/g, ' ').trim().slice(0, 300),
    })),
  }))
}
"""


def auditer(navigateur, base, page_decrite, axe, etiquettes, delai_rendu, patience,
            essais=2):
    """Mesure une page, avec une seconde tentative en cas d'échec.

    Le premier affichage d'un écran peut demander plusieurs secondes lorsque le
    serveur de développement compile ses modules à la demande. Une tentative
    unique confondrait cette lenteur de premier passage avec une page cassée.
    """
    for essai in range(essais):
        violations, erreur = _mesurer(navigateur, base, page_decrite, axe,
                                      etiquettes, delai_rendu, patience)
        if erreur is None:
            return violations, None
    return violations, erreur


def _mesurer(navigateur, base, page_decrite, axe, etiquettes, delai_rendu, patience):
    """Une tentative de mesure ; renvoie (violations, erreur éventuelle)."""
    contexte = navigateur.new_context(
        locale="fr-FR",
        viewport={"width": 1440, "height": 900},
        service_workers="block",
    )
    # Le jeton est posé avant l'exécution de tout script de la page : une
    # connexion par formulaire ne survivrait pas à l'enchaînement des pages.
    contexte.add_init_script(page_decrite["injection"])
    page = contexte.new_page()
    erreur = None
    violations = []
    try:
        page.goto(base + page_decrite["chemin"], wait_until="domcontentloaded",
                  timeout=patience * 1000)
        page.wait_for_selector(page_decrite["attente"], state="attached",
                               timeout=patience * 1000)
        # Laisser le temps aux données de revenir et au rendu de se stabiliser.
        page.wait_for_timeout(delai_rendu)
        page.add_script_tag(content=axe)
        violations = page.evaluate(SCRIPT_MESURE, etiquettes)
    except Exception as souci:
        erreur = str(souci).splitlines()[0]
    finally:
        contexte.close()
    return violations, erreur


# ── Rapport ─────────────────────────────────────────────────────────────────

def imprimer_rapport(mesures, duree):
    domaine_courant = None
    total = 0
    for mesure in mesures:
        if mesure["domaine"] != domaine_courant:
            domaine_courant = mesure["domaine"]
            print()
            print("── " + domaine_courant.upper() + " " + "─" * (60 - len(domaine_courant)))
        nombre = sum(len(v["cibles"]) for v in mesure["violations"])
        total += nombre
        etat = "OK " if not nombre and not mesure["erreur"] else ("%3d" % nombre)
        print("%s  %-46s %s" % (etat, mesure["titre"], mesure["chemin"]))
        if mesure["erreur"]:
            print("     page non mesurée : " + mesure["erreur"])
        for violation in mesure["violations"]:
            gravite = GRAVITES.get(violation["gravite"], violation["gravite"] or "?")
            print("     • %s [%s] — %s (%d occurrence%s)"
                  % (violation["regle"], gravite, violation["description"],
                     len(violation["cibles"]), "s" if len(violation["cibles"]) > 1 else ""))
            for cible in violation["cibles"][:6]:
                print("         %s" % cible["selecteur"])
            if len(violation["cibles"]) > 6:
                print("         … et %d autre(s) occurrence(s)" % (len(violation["cibles"]) - 6))

    pages_en_echec = [m for m in mesures if m["erreur"]]
    print()
    print("─" * 64)
    print("Pages mesurées : %d sur %d" % (len(mesures) - len(pages_en_echec), len(mesures)))
    print("Violations détectées automatiquement (niveaux A et AA) : %d" % total)
    print("Durée de la mesure : %d s" % duree)
    if pages_en_echec:
        print("Pages non mesurées : " + ", ".join(m["chemin"] for m in pages_en_echec))
    return total, pages_en_echec


# ── Programme principal ─────────────────────────────────────────────────────

def main():
    analyseur = argparse.ArgumentParser(
        description="Audit d'accessibilité outillé (WCAG 2.1 A et AA) du SIGB.")
    analyseur.add_argument("--url", default=os.environ.get("URL_AUDIT", "http://localhost:8560"),
                           help="adresse de l'application à mesurer")
    analyseur.add_argument("--identifiant", default=os.environ.get("AUDIT_LOGIN", "admin"),
                           help="compte du personnel utilisé pour les pages internes")
    analyseur.add_argument("--mot-de-passe", default=os.environ.get("AUDIT_MDP", "admin"),
                           help="mot de passe du compte du personnel")
    analyseur.add_argument("--carte", default=os.environ.get("AUDIT_CARTE", "100000"),
                           help="numéro de carte du lecteur de démonstration")
    analyseur.add_argument("--code", default=os.environ.get("AUDIT_PIN", "1234"),
                           help="code d'accès du lecteur de démonstration")
    analyseur.add_argument("--jeton-agent", default=os.environ.get("AUDIT_JETON_AGENT", ""),
                           help="jeton déjà émis pour les pages internes, à la place du compte et du mot de passe")
    analyseur.add_argument("--jeton-lecteur", default=os.environ.get("AUDIT_JETON_LECTEUR", ""),
                           help="jeton déjà émis pour le compte lecteur, à la place de la carte et du code")
    analyseur.add_argument("--domaines", default="",
                           help="restreint la mesure à une liste de domaines séparés par des virgules")
    analyseur.add_argument("--json", dest="fichier_json", default="",
                           help="écrit le rapport détaillé au format JSON dans ce fichier")
    analyseur.add_argument("--delai-rendu", type=int, default=1800,
                           help="temps laissé au rendu après chargement, en millisecondes")
    analyseur.add_argument("--patience", type=int, default=45,
                           help="délai maximal d'attente de l'application et des pages, en secondes")
    options = analyseur.parse_args()

    base = options.url.rstrip("/")
    axe = source_axe()

    if not attendre_application(base, options.patience):
        print("L'application ne répond pas sur %s : audit impossible." % base, file=sys.stderr)
        return 2

    try:
        jeton_interne = options.jeton_agent or jeton_agent(base, options.identifiant, options.mot_de_passe)
    except Exception as souci:
        print("Connexion du compte du personnel impossible : %s" % souci, file=sys.stderr)
        return 2

    jeton_public = None
    try:
        jeton_public = options.jeton_lecteur or jeton_lecteur(base, options.carte, options.code)
    except Exception as souci:
        print("Avertissement : connexion du lecteur de démonstration impossible (%s)." % souci,
              file=sys.stderr)
        print("Les pages du compte lecteur connecté seront mesurées déconnectées.", file=sys.stderr)

    try:
        identifiants = identifiants_de_travail(base, jeton_interne)
    except Exception as souci:
        print("Découverte des identifiants de travail impossible : %s" % souci, file=sys.stderr)
        return 2

    domaines_retenus = [d.strip() for d in options.domaines.split(",") if d.strip()]

    # Préparation de l'échantillon : substitution des identifiants et choix du
    # jeton posé dans le stockage local avant chaque navigation.
    echantillon = []
    for page_decrite in PAGES:
        if domaines_retenus and page_decrite["domaine"] not in domaines_retenus:
            continue
        chemin = page_decrite["chemin"]
        manquant = False
        for cle, valeur in identifiants.items():
            chemin = chemin.replace("{%s}" % cle, str(valeur))
        if "{" in chemin:
            manquant = True
        if manquant:
            print("Avertissement : %s ignorée, identifiant absent de la base."
                  % page_decrite["titre"], file=sys.stderr)
            continue

        poses = []
        if page_decrite["profil"] == "agent":
            poses.append(("sigb_token", jeton_interne))
        elif page_decrite["profil"] == "lecteur" and jeton_public:
            poses.append(("sigb_patron_token", jeton_public))
        injection = "try {" + "".join(
            "localStorage.setItem(%s, %s);" % (json.dumps(cle), json.dumps(valeur))
            for cle, valeur in poses) + "} catch (e) {}"

        copie = dict(page_decrite)
        copie["chemin"] = chemin
        copie["injection"] = injection
        echantillon.append(copie)

    if not echantillon:
        print("Aucune page à mesurer avec ces options.", file=sys.stderr)
        return 2

    from playwright.sync_api import sync_playwright

    depart = time.time()
    mesures = []
    with sync_playwright() as pilote:
        navigateur = pilote.chromium.launch(args=["--no-sandbox"])
        for page_decrite in echantillon:
            violations, erreur = auditer(navigateur, base, page_decrite, axe,
                                         ETIQUETTES, options.delai_rendu, options.patience)
            mesures.append({
                "domaine": page_decrite["domaine"],
                "titre": page_decrite["titre"],
                "chemin": page_decrite["chemin"],
                "violations": violations,
                "erreur": erreur,
            })
        navigateur.close()
    duree = time.time() - depart

    total, pages_en_echec = imprimer_rapport(mesures, duree)

    if options.fichier_json:
        with open(options.fichier_json, "w", encoding="utf-8") as fichier:
            json.dump({"url": base, "total": total, "pages": mesures},
                      fichier, ensure_ascii=False, indent=2)
        print("Rapport détaillé écrit dans %s" % options.fichier_json)

    if pages_en_echec:
        return 2
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
