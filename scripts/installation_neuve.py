#!/usr/bin/env python3
"""
Épreuve d'installation neuve : le chemin que suit un établissement le jour de
la bascule, joué de bout en bout sur une base de données vide.

Les instances en service ont accumulé leur schéma version après version. Elles
ne prouvent donc rien sur une base vierge : une colonne qu'aucune création de
table ne pose, une migration qui s'appuie sur une colonne pas encore créée, une
clé étrangère déclarée avant sa table de référence — rien de tout cela ne se
voit sur une base ancienne, et tout est fatal sur une base neuve.

Ce script exerce les opérations sans lesquelles le logiciel n'ouvre pas :

    1. le service répond ;
    2. un agent se connecte ;
    3. un lecteur est inscrit, avec son code d'accès ;
    4. ce lecteur se connecte à son compte ;
    5. une notice est cataloguée ;
    6. un exemplaire lui est rattaché ;
    7. l'exemplaire est prêté ;
    8. l'exemplaire est rendu ;
    9. la notice se retrouve dans le catalogue public.

Chaque étape échoue bruyamment, avec le message rendu par le serveur : un
défaut d'installation se lit alors directement dans le journal de la chaîne
d'intégration, sans avoir à rejouer la scène à la main.

Le parcours est rejouable : les identifiants créés portent un suffixe unique.
Le jouer une seconde fois après avoir relancé l'installation sur la même base
démontre que l'installation est idempotente.

Usage :
    python3 scripts/installation_neuve.py --url http://localhost:8561
    python3 scripts/installation_neuve.py --url http://localhost:8561 --site http://localhost:8560

Codes de sortie :
    0 — toutes les opérations fondatrices passent
    1 — au moins une échoue
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

ETAPES = []


def appel(methode, url, donnees=None, jeton=None, formulaire=False, delai=60):
    """Appel HTTP ; lève une erreur lisible reprenant le message du serveur."""
    entetes = {}
    corps = None
    if jeton:
        entetes["Authorization"] = "Bearer " + jeton
    if donnees is not None:
        if formulaire:
            corps = urllib.parse.urlencode(donnees).encode()
            entetes["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            corps = json.dumps(donnees).encode()
            entetes["Content-Type"] = "application/json"
    requete = urllib.request.Request(url, data=corps, headers=entetes, method=methode)
    try:
        with urllib.request.urlopen(requete, timeout=delai) as reponse:  # noqa: S310
            brut = reponse.read().decode()
            return json.loads(brut) if brut else None
    except urllib.error.HTTPError as souci:
        detail = souci.read().decode()[:400]
        raise RuntimeError("%s %s → %s %s" % (methode, url, souci.code, detail)) from None
    except Exception as souci:
        raise RuntimeError("%s %s → %s" % (methode, url, souci)) from None


def attendre(url, patience):
    """Attend que le service réponde après l'installation du schéma."""
    limite = time.time() + patience
    dernier = ""
    while time.time() < limite:
        try:
            with urllib.request.urlopen(url + "/api/public/params", timeout=5):  # noqa: S310
                return True, ""
        except Exception as souci:
            dernier = str(souci)
            time.sleep(2)
    return False, dernier


def etape(numero, intitule):
    """Déclare une opération fondatrice ; l'échec arrête le parcours."""
    def decorateur(fonction):
        ETAPES.append((numero, intitule, fonction))
        return fonction
    return decorateur


# ── Le parcours ─────────────────────────────────────────────────────────────

@etape(1, "Le service répond après l'installation du schéma")
def service_repond(ctx):
    params = appel("GET", ctx["url"] + "/api/public/params")
    if not isinstance(params, dict):
        raise RuntimeError("réponse inattendue du service : %r" % (params,))
    return "%d paramètres publics servis" % len(params)


@etape(2, "Un agent se connecte au poste professionnel")
def agent_se_connecte(ctx):
    reponse = appel("POST", ctx["url"] + "/api/auth/login",
                    {"username": ctx["agent"], "password": ctx["mot_de_passe"]},
                    formulaire=True)
    ctx["jeton_agent"] = reponse["access_token"]
    return "compte « %s » authentifié" % ctx["agent"]


@etape(3, "Un lecteur est inscrit avec son code d'accès")
def lecteur_inscrit(ctx):
    abonnements = appel("GET", ctx["url"] + "/api/admin/abonnements", jeton=ctx["jeton_agent"])
    if not abonnements:
        raise RuntimeError("aucun type d'abonnement n'a été posé par l'installation")
    abonnement = next((a for a in abonnements if a.get("type_usager") == "individuel"),
                      abonnements[0])
    usager = appel("POST", ctx["url"] + "/api/usagers", {
        "nom": "Épreuve", "prenom": "Installation",
        "numero": ctx["suffixe"],
        "type_abonnement_id": abonnement["id"],
        "date_inscription": date.today().isoformat(),
        "date_expiration": date(date.today().year + 1, date.today().month,
                                min(date.today().day, 28)).isoformat(),
        "sip2_pin": ctx["code_lecteur"],
        "email": "epreuve-%s@example.org" % ctx["suffixe"],
    }, jeton=ctx["jeton_agent"])
    ctx["usager_id"] = usager["id"]
    ctx["numero_lecteur"] = usager.get("numero") or ctx["suffixe"]
    return "lecteur n° %s inscrit sur l'abonnement « %s »" % (ctx["numero_lecteur"],
                                                              abonnement["nom"])


@etape(4, "Ce lecteur se connecte à son compte")
def lecteur_se_connecte(ctx):
    reponse = appel("POST", ctx["url"] + "/api/public/auth/login",
                    {"numero": ctx["numero_lecteur"], "pin": ctx["code_lecteur"]})
    if not reponse.get("access_token"):
        raise RuntimeError("aucun jeton rendu au lecteur : %r" % (reponse,))
    ctx["jeton_lecteur"] = reponse["access_token"]
    return "compte du lecteur ouvert"


@etape(5, "Une notice est cataloguée")
def notice_cataloguee(ctx):
    notice = appel("POST", ctx["url"] + "/api/notices", {
        "type_doc": "monographie",
        "statut": "valide",
        "zones": [
            {"code": "200", "ind1": "1", "sous_zones": [
                {"code": "a", "valeur": ctx["titre"]},
                {"code": "f", "valeur": "Épreuve d'installation"},
            ]},
            {"code": "210", "sous_zones": [{"code": "d", "valeur": str(date.today().year)}]},
        ],
    }, jeton=ctx["jeton_agent"])
    ctx["notice_id"] = notice["id"]
    return "notice n° %s créée avec ses zones UNIMARC" % ctx["notice_id"]


@etape(6, "Un exemplaire est rattaché à la notice")
def exemplaire_cree(ctx):
    exemplaire = appel("POST", ctx["url"] + "/api/exemplaires/notice/%d" % ctx["notice_id"], {
        "code_barres": ctx["code_barres"],
        "cote": "EPR " + ctx["suffixe"][-4:],
        "statut": "disponible",
        "pret_possible": True,
    }, jeton=ctx["jeton_agent"])
    ctx["exemplaire_id"] = exemplaire.get("id")
    return "exemplaire %s créé" % ctx["code_barres"]


@etape(7, "L'exemplaire est prêté au lecteur")
def pret_enregistre(ctx):
    pret = appel("POST", ctx["url"] + "/api/circulation/pret", {
        "code_barres": ctx["code_barres"],
        "usager_id": ctx["usager_id"],
    }, jeton=ctx["jeton_agent"])
    ctx["pret_id"] = pret.get("id") or pret.get("pret_id")
    echeance = pret.get("date_retour_prevue") or pret.get("date_prevue") or "?"
    return "prêt enregistré, retour attendu le %s" % echeance


@etape(8, "L'exemplaire est rendu")
def retour_enregistre(ctx):
    appel("POST", ctx["url"] + "/api/circulation/retour",
          {"code_barres": ctx["code_barres"]}, jeton=ctx["jeton_agent"])
    exemplaire = appel("GET", ctx["url"] + "/api/exemplaires/%s" % ctx["exemplaire_id"],
                       jeton=ctx["jeton_agent"])
    statut = exemplaire.get("statut")
    if statut not in ("disponible", "en_transit"):
        raise RuntimeError("l'exemplaire reste au statut « %s » après le retour" % statut)
    return "retour enregistré, exemplaire « %s »" % statut


@etape(9, "La notice se retrouve dans le catalogue public")
def catalogue_public(ctx):
    # L'indexation se fait à la volée à la création ; la relancer explicitement
    # évite de faire dépendre l'épreuve du moment où le moteur a rendu la main.
    appel("POST", ctx["url"] + "/api/search/reindex", {}, jeton=ctx["jeton_agent"], delai=180)
    limite = time.time() + 30
    while time.time() < limite:
        reponse = appel("GET", ctx["url"] + "/api/public/catalogue?q="
                        + urllib.parse.quote(ctx["titre"]))
        resultats = reponse.get("hits") or reponse.get("results") or reponse.get("items") or []
        if any(int(r.get("id", 0)) == ctx["notice_id"] for r in resultats):
            return "notice n° %s servie par le catalogue public" % ctx["notice_id"]
        time.sleep(2)
    raise RuntimeError("la notice n° %s ne ressort pas du catalogue public" % ctx["notice_id"])


@etape(10, "Le site public est servi")
def site_public(ctx):
    if not ctx["site"]:
        return "non demandé"
    with urllib.request.urlopen(ctx["site"], timeout=30) as reponse:  # noqa: S310
        page = reponse.read().decode(errors="replace")
    if reponse.status != 200 or 'id="root"' not in page:
        raise RuntimeError("le site public ne rend pas la page d'accueil attendue")
    return "page d'accueil servie par %s" % ctx["site"]


# ── Programme principal ─────────────────────────────────────────────────────

def main():
    analyseur = argparse.ArgumentParser(
        description="Épreuve d'installation neuve du SIGB sur une base vide.")
    analyseur.add_argument("--url", default=os.environ.get("URL_API", "http://localhost:8561"),
                           help="adresse de l'interface de programmation")
    analyseur.add_argument("--site", default=os.environ.get("URL_SITE", ""),
                           help="adresse du site public, si l'on veut aussi le vérifier")
    analyseur.add_argument("--agent", default=os.environ.get("AGENT_LOGIN", "admin"),
                           help="compte du personnel posé par l'installation")
    analyseur.add_argument("--mot-de-passe", default=os.environ.get("AGENT_MDP", "admin"),
                           help="mot de passe de ce compte")
    analyseur.add_argument("--patience", type=int, default=180,
                           help="attente maximale du service, en secondes")
    options = analyseur.parse_args()

    base = options.url.rstrip("/")
    suffixe = str(int(time.time()))[-6:]
    contexte = {
        "url": base,
        "site": options.site.rstrip("/"),
        "agent": options.agent,
        "mot_de_passe": options.mot_de_passe,
        "suffixe": suffixe,
        "code_lecteur": "4821",
        "titre": "Épreuve d'installation neuve %s" % suffixe,
        "code_barres": "EPR%s" % suffixe,
    }

    print("Épreuve d'installation neuve — %s" % base)
    joignable, souci = attendre(base, options.patience)
    if not joignable:
        print("\nÉCHEC — le service n'a pas répondu en %d s : %s" % (options.patience, souci))
        print("L'installation du schéma n'est pas allée à son terme ; le journal du "
              "conteneur de l'interface de programmation porte la cause.")
        return 1

    print()
    echecs = []
    for numero, intitule, fonction in ETAPES:
        try:
            precision = fonction(contexte)
            print("  %2d. OK      %-52s %s" % (numero, intitule, precision))
        except Exception as souci:
            print("  %2d. ÉCHEC   %s" % (numero, intitule))
            print("      %s" % souci)
            echecs.append((numero, intitule, str(souci)))
            break

    print()
    print("─" * 78)
    if echecs:
        numero, intitule, souci = echecs[0]
        print("ÉCHEC à l'étape %d — %s" % (numero, intitule))
        print("Une installation neuve ne peut pas ouvrir dans cet état.")
        return 1
    print("Les %d opérations fondatrices passent sur une base vierge." % len(ETAPES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
