#!/usr/bin/env python3
"""Parcours au navigateur des restes de lots : catalogue, circulation, documents de gestion.

Le banc sert le code de la branche : QSIGB_BANC=http://127.0.0.1:18760, QSIGB_JETON=<jeton d'administrateur>.
Les lignes portent le préfixe BREL ; `nettoyer_parcours.sql` les retire. Aucun courriel ne part (SMTP vide).
Usage : python3 tests/parcours/parcours_reliquats.py [section ...]
"""
import functools
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile
from datetime import date, timedelta

import requests
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get("QSIGB_BANC", "http://127.0.0.1:18760")
JETON = os.environ["QSIGB_JETON"]
SORTIE = os.environ.get("QSIGB_SORTIE") or tempfile.mkdtemp(prefix="parcours")
ENTETE = {"Authorization": f"Bearer {JETON}"}
GRAINE = str(int(time.time()))[-7:]
SITE_A, SITE_B = 1, 2

etapes, fenetres, erreurs_500 = [], [], []


def api(methode, chemin, **k):
    r = requests.request(methode, BASE + chemin, headers=ENTETE, timeout=90, **k)
    if r.status_code >= 300:
        raise RuntimeError(f"{methode} {chemin} : {r.status_code} {r.text[:300]}")
    return r.json() if r.headers.get("content-type", "").startswith("application/json") else r


def sql(requete):
    """Une ligne qu'aucun écran ne crée seul : la lettre vient normalement de la tâche des rappels."""
    subprocess.run(["docker", "exec", "-e", f"MYSQL_PWD={os.environ['DB_PASS']}", "quadrisigb-db", "mariadb",
                    f"-u{os.environ['DB_USER']}", os.environ["DB_NAME"], "-e", requete], check=True, timeout=20)


def notice(titre, type_doc="monographie", statut="valide", isbn=""):
    zones = [{"code": "200", "ind1": "1", "ind2": " ", "position": 0, "sous_zones": [{"code": "a", "valeur": titre, "position": 0}]}]
    if isbn:
        zones.append({"code": "010", "ind1": " ", "ind2": " ", "position": 1, "sous_zones": [{"code": "a", "valeur": isbn, "position": 0}]})
    return api("POST", "/api/notices", json={"type_doc": type_doc, "statut": statut, "zones": zones})["id"]


def exemplaire(nid, code, site=SITE_A, **k):
    return api("POST", f"/api/exemplaires/notice/{nid}", json={"code_barres": code, "statut": "disponible", "site_id": site, "pret_possible": True, "reservable": True, **k})["id"]


def lecteur(suffixe):
    return api("POST", "/api/usagers", json={
        "nom": f"BREL{suffixe}{GRAINE}", "prenom": "Parcours", "numero": f"BREL{GRAINE}{suffixe}", "email": f"brel{suffixe}@example.invalid",
        "date_expiration": (date.today() + timedelta(days=300)).isoformat(), "site_id": SITE_A, "actif": True})


def etape(nom):
    def deco(f):
        @functools.wraps(f)
        def g(*a, **k):
            try:
                f(*a, **k)
                etapes.append((nom, "réussie", ""))
                print(f"OK   {nom}", flush=True)
            except Exception as e:
                etapes.append((nom, "ÉCHEC", str(e)[:400]))
                print(f"ÉCHEC {nom}\n     {str(e)[:600]}", flush=True)
                try:
                    a[0].screenshot(path=f"{SORTIE}/echec_{re.sub(r'[^a-z0-9]+', '_', nom.lower())[:50]}.png", full_page=True)
                except Exception:
                    pass
        return g
    return deco


def ouvrir(page, chemin):
    page.goto(BASE + chemin)
    page.wait_for_load_state("networkidle")


def attendu(page, texte, delai=12000):
    expect(page.get_by_text(texte, exact=False).first).to_be_visible(timeout=delai)


# ── Catalogue ────────────────────────────────────────────────────────────────

@etape("L81 formulaire de l'exemplaire : fournisseur et budget, puis export 995")
def l81(page):
    fournisseur = api("POST", "/api/acquisitions/fournisseurs", json={"nom": f"BREL Librairie {GRAINE}"})
    enveloppe = api("POST", "/api/poldoc/enveloppes", json={"nom": f"BREL Budget {GRAINE}", "annee": date.today().year, "montant_cible": 100, "criteres": {}})
    nid = notice(f"BREL Parcours 995 {GRAINE}")
    ouvrir(page, f"/notices/{nid}")
    page.get_by_role("button", name=re.compile("Exemplaires")).first.click()
    page.get_by_role("button", name="Ajouter un exemplaire").click()
    code = f"BREL{GRAINE}81"
    page.get_by_label("Bibliothèque *").select_option(value=str(SITE_A))
    page.get_by_label("Code-barres").first.fill(code)
    page.get_by_label("Fournisseur").select_option(label=fournisseur["nom"] if "nom" in fournisseur else f"BREL Librairie {GRAINE}")
    page.get_by_label("Ligne budgétaire").select_option(label=f"BREL Budget {GRAINE}")
    page.get_by_role("button", name="Enregistrer", exact=True).last.click()
    attendu(page, code)
    r = api("POST", "/api/notices/export", json={"notice_ids": [nid], "format": "unimarc"})
    contenu = r.content.decode("utf-8", "replace")
    assert f"BREL Librairie {GRAINE}" in contenu and f"BREL Budget {GRAINE}" in contenu, contenu[:500]


@etape("L81 réglage des sous-zones à l'écran")
def l81_reglage(page):
    ouvrir(page, "/admin/catalogue-reglages")
    zone = page.get_by_test_id("reglage-995")
    champ = zone.get_by_label("Sous-zone : Ligne budgétaire")
    champ.fill("8")
    zone.get_by_role("button", name="Enregistrer").click()
    attendu(page, "Réglages enregistrés")
    assert "8" in api("GET", "/api/catalogue/reglages")["export_995_correspondance"]
    api("PUT", "/api/catalogue/reglages", json={"reglages": {"export_995_correspondance": ""}})


@etape("L137 suggestion saisie : badge Suggéré en liste et à la fiche, absente du portail")
def l137(page):
    titre = f"BREL Suggestion {GRAINE}"
    ouvrir(page, "/acquisitions/suggestions")
    page.get_by_role("button", name="Nouvelle suggestion").click()
    dialogue = page.locator("div.fixed").last
    dialogue.locator("input").first.fill(titre)
    dialogue.get_by_role("button", name=re.compile("Enregistrer|Ajouter|Créer|Valider")).click()
    attendu(page, titre)
    nid = None
    for _ in range(20):
        hits = api("GET", "/api/search", params={"q": titre, "limit": 5}).get("hits", [])
        if hits:
            nid = int(hits[0]["id"])
            break
        time.sleep(1)
    assert nid, "la notice née de la suggestion n'entre pas dans la recherche professionnelle"
    ouvrir(page, "/notices")
    page.get_by_placeholder(re.compile("Rechercher titres")).fill(titre)
    attendu(page, "Suggéré")
    ouvrir(page, f"/notices/{nid}")
    expect(page.get_by_test_id("badge-suggere")).to_be_visible(timeout=10000)
    ouvrir(page, f"/catalogue/{nid}")
    page.wait_for_timeout(1000)
    assert titre not in page.inner_text("body"), "le titre suggéré paraît au portail"
    assert requests.get(BASE + "/api/opac/search", params={"q": titre}, timeout=30).text.count(titre) == 0


@etape("L70 bouton RDA de la notice : zones visibles sans recharger")
def l70(page):
    nid = notice(f"BREL Parcours RDA {GRAINE}", "dvd")
    ouvrir(page, f"/notices/{nid}")
    page.get_by_role("button", name="RDA", exact=True).click()
    attendu(page, "Zones RDA ajoutées")
    fiche = api("GET", f"/api/notices/{nid}")
    valeurs = {z["code"]: [s["valeur"] for s in z["sous_zones"]] for z in fiche["zones"]}
    assert valeurs.get("181") == ["tdi", "rdacontent"] and valeurs.get("182") == ["v", "rdamedia"] and valeurs.get("183") == ["vcc", "RDAfrCarrier"], valeurs
    page.wait_for_timeout(800)
    corps = page.inner_text("body")
    assert "181" in corps and "183" in corps, "zones absentes de l'écran"


@etape("L70 correspondance RDA réglée à l'écran")
def l70_reglage(page):
    ouvrir(page, "/admin/catalogue-reglages")
    zone = page.get_by_test_id("reglage-rda")
    champ = zone.get_by_label("support : Objet ou jeu")
    avant = champ.input_value()
    assert avant == "nez", avant
    champ.fill("neb")
    zone.get_by_role("button", name="Enregistrer la correspondance").click()
    attendu(page, "Correspondance RDA enregistrée")
    assert api("GET", "/api/catalogue/rda")["objet"]["support"] == "neb"
    champ.fill(avant)
    zone.get_by_role("button", name="Enregistrer la correspondance").click()
    page.wait_for_timeout(500)


@etape("L182 formulaire de récupération : saisie de l'ISBN et refus lisible")
def l182(page):
    api("POST", "/api/import/profils", json={"code": f"brel{GRAINE}", "nom": f"BREL Fournisseur {GRAINE}", "format": "unimarc", "url_notice": "https://localhost/notice/{isbn}.mrc"})
    ouvrir(page, "/import")
    page.get_by_label("Profil de la source").select_option(label=f"BREL Fournisseur {GRAINE}")
    zone = page.get_by_test_id("recuperation-fournisseur")
    zone.get_by_placeholder("ISBN ou EAN").fill("9782070000000")
    zone.get_by_role("button", name="Récupérer").click()
    attendu(page, "Adresse du fournisseur refusée")


@etape("L127 dérivation sur toutes les sources : BnF et SUDOC réelles")
def l127(page):
    ouvrir(page, "/notices")
    page.get_by_role("button", name=re.compile("Dériver")).first.click()
    dialogue = page.locator("div.fixed").filter(has_text="Dériver depuis un catalogue externe")
    dialogue.get_by_label("Source").select_option(label="Toutes les sources")
    dialogue.get_by_label("Champ").select_option(value="titre")
    dialogue.get_by_placeholder(re.compile(".")).first.fill("Les misérables")
    with page.expect_response(lambda r: "/api/catalog/search" in r.url, timeout=60000):
        dialogue.get_by_role("button", name="Chercher").click()
    page.wait_for_timeout(1000)
    expect(dialogue.get_by_role("button", name="Chercher")).to_be_enabled(timeout=70000)
    texte = dialogue.inner_text()
    page.screenshot(path=f"{SORTIE}/derivation_toutes_sources.png")
    bnf, sudoc = "BnF" in texte, "SUDOC" in texte
    with open(f"{SORTIE}/derivation.txt", "w") as f:
        f.write(texte)
    assert bnf and sudoc, f"sources dans les résultats : BnF={bnf} SUDOC={sudoc} ; {texte[:500]}"


@etape("Dérivation : import d'une notice depuis la seconde source")
def derivation_import(page):
    dialogue = page.locator("div.fixed").filter(has_text="Dériver depuis un catalogue externe")
    carte = dialogue.locator("div.border.rounded-xl").filter(has_text="SUDOC").first
    carte.get_by_role("button").first.click()
    page.wait_for_url(re.compile(r"/notices/\d+"), timeout=60000)
    nid = int(re.search(r"/notices/(\d+)", page.url).group(1))
    fiche = api("GET", f"/api/notices/{nid}")
    assert any(z["code"] == "200" for z in fiche["zones"]), "notice dérivée sans titre"
    api("DELETE", f"/api/notices/{nid}")


@etape("L127 filtrage : zones écartées réglées sur la source, absentes de la notice dérivée")
def l127_filtre(page):
    sources = api("GET", "/api/admin/catalog-sources")
    source = [s for s in sources if s["nom"].startswith("BnF") and s["actif"]][0]
    def regler(valeur):
        ouvrir(page, "/admin/catalog-sources")
        page.get_by_role("button", name=f"Modifier {source['nom']}").click()
        page.get_by_label("Zones à écarter à l'import").fill(valeur)
        page.get_by_role("button", name="Enregistrer").click()
        page.wait_for_timeout(800)
    try:
        regler("3xx, 6xx")
        assert [s for s in api("GET", "/api/admin/catalog-sources") if s["id"] == source["id"]][0]["zones_ecartees"] == "3xx,6xx"
        r = api("POST", "/api/catalog/derive", params={"source_id": source["id"], "query_type": "titre", "q": "Germinal", "record_index": 0})
        fiche = api("GET", f"/api/notices/{r['notice_id']}")
        codes = [z["code"] for z in fiche["zones"]]
        assert "200" in codes and not [c for c in codes if c[0] in "36"], codes
        api("DELETE", f"/api/notices/{r['notice_id']}")
    finally:
        regler("")


@etape("Autorité : modification depuis la notice")
def autorite(page):
    forme = f"BREL Autorité {GRAINE}"
    a = api("POST", "/api/autorites", json={"type_autorite": "NP", "statut": "provisoire", "zones": [
        {"code": "200", "ind1": " ", "ind2": "1", "position": 0, "sous_zones": [{"code": "a", "valeur": forme, "position": 0}]}]})
    nid = notice(f"BREL Notice autorité {GRAINE}")
    fiche = api("GET", f"/api/notices/{nid}")
    fiche["zones"].append({"code": "700", "ind1": " ", "ind2": "1", "position": 5, "sous_zones": [{"code": "a", "valeur": forme, "position": 0}]})
    api("PUT", f"/api/notices/{nid}", json=fiche)
    fiche = api("GET", f"/api/notices/{nid}")
    zone = [z for z in fiche["zones"] if z["code"] == "700"][0]
    api("POST", f"/api/autorites/{a['id']}/link", params={"zone_id": zone["id"]})
    ouvrir(page, f"/notices/{nid}")
    page.get_by_role("button", name=re.compile(r"^7xx")).click()
    page.get_by_role("button", name=f"Modifier {forme}").click()
    dialogue = page.get_by_role("dialog").last
    nouvelle = forme + " corrigée"
    dialogue.locator("input,textarea").first.fill(nouvelle)
    dialogue.get_by_role("button", name="Valider").click()
    attendu(page, nouvelle)
    relue = api("GET", f"/api/autorites/{a['id']}")
    assert relue.get("forme_retenue") == nouvelle, relue.get("forme_retenue")


@etape("Récolement : liste, scan, rapport, campagne, absents")
def recolement(page):
    section = f"BREL{GRAINE}"
    nid = notice(f"BREL Récolement {GRAINE}")
    vu, manquant = f"BREL{GRAINE}RV", f"BREL{GRAINE}RM"
    exemplaire(nid, vu, cote=section + "A")
    ex_manquant = exemplaire(nid, manquant, cote=section + "B")
    ouvrir(page, "/recolement")
    page.get_by_placeholder("ex. A").first.fill(section)
    page.get_by_label("Cote : à").fill(section + "Z")
    page.get_by_role("button", name="Générer la liste de rayon").click()
    champ = page.get_by_placeholder("Scanner ou taper un code-barres, puis Entrée")
    expect(champ).to_be_visible(timeout=20000)
    champ.fill(vu)
    champ.press("Enter")
    attendu(page, "1 scanné")
    page.get_by_role("button", name="Produire le rapport").click()
    attendu(page, manquant, 30000)
    page.get_by_role("button", name=re.compile("Ouvrir")).first.wait_for(timeout=5000) if False else None
    libelle = f"BREL Campagne {GRAINE}"
    page.get_by_text("Nouvelle campagne", exact=True).click()
    page.get_by_placeholder(re.compile("Absent du récolement")).fill(libelle)
    page.get_by_role("button", name=re.compile("^Ouvrir")).click()
    page.wait_for_timeout(1000)
    bouton = page.get_by_role("button", name=re.compile(r"Déclarer absents les \d+ manquants"))
    expect(bouton).to_be_visible(timeout=8000)
    bouton.click()
    page.get_by_role("dialog").last.get_by_role("button", name="Déclarer absents").click()
    page.wait_for_timeout(1500)
    statut = api("GET", f"/api/exemplaires/{ex_manquant}")["statut"]
    assert statut == "absent_recolement", statut
    page.get_by_role("button", name="Voir les absents").click()
    attendu(page, manquant)


@etape("Réservation : bouton de la recherche, sur un exemplaire précis")
def reservation(page):
    titre = f"BREL Réservation {GRAINE}"
    nid = notice(titre)
    code1, code2 = f"BREL{GRAINE}Q1", f"BREL{GRAINE}Q2"
    exemplaire(nid, code1)
    ex2 = exemplaire(nid, code2)
    u = lecteur("R")
    for _ in range(25):
        if api("GET", "/api/search", params={"q": titre, "limit": 3}).get("hits"):
            break
        time.sleep(1)
    ouvrir(page, "/notices")
    page.get_by_placeholder(re.compile("Rechercher titres")).fill(titre)
    expect(page.get_by_role("link", name=titre).first).to_be_visible(timeout=15000)
    bouton = page.locator("tr").filter(has=page.get_by_role("link", name=titre)).get_by_test_id("reserver-notice").first
    expect(bouton).to_be_visible(timeout=15000)
    page.wait_for_timeout(800)
    bouton.click()
    dialogue = page.get_by_role("dialog", name="Réserver un document")
    dialogue.get_by_label("Lecteur").fill(f"BRELR{GRAINE}")
    dialogue.get_by_role("button", name=re.compile(f"BRELR{GRAINE}")).first.click()
    dialogue.get_by_label("Portée").select_option(label=code2)
    with page.expect_request(lambda q: q.url.endswith("/api/reservations") and q.method == "POST") as demande:
        dialogue.get_by_role("button", name=re.compile("^Réserver")).click()
    assert demande.value.post_data_json["exemplaire_id"] == ex2, demande.value.post_data
    attendu(page, "Réservation enregistrée")
    resas = api("GET", "/api/reservations", params={"usager_id": u["id"]})
    resas = resas.get("items", resas) if isinstance(resas, dict) else resas
    ligne = [r for r in resas if r.get("notice_id") == nid]
    assert ligne and ligne[0].get("exemplaire_demande_id") == ex2, ligne


@etape("Import : motif de refus affiché pour un exemplaire écarté")
def import_refus(page):
    import pymarc
    code = f"BREL{GRAINE}D"
    nid = notice(f"BREL Déjà porté {GRAINE}")
    exemplaire(nid, code)
    profil = api("POST", "/api/import/profils", json={
        "code": f"brel{GRAINE}x", "nom": f"BREL Refus {GRAINE}", "format": "unimarc", "creer_exemplaires": True, "site_id": SITE_A,
        "correspondance_995": {"f": "code_barres", "k": "cote"}})
    r = pymarc.Record(force_utf8=True)
    r.add_field(pymarc.Field(tag="200", indicators=["1", " "], subfields=[pymarc.Subfield("a", f"BREL Importé {GRAINE}")]))
    r.add_field(pymarc.Field(tag="995", indicators=[" ", " "], subfields=[pymarc.Subfield("f", code), pymarc.Subfield("k", "BREL")]))
    chemin = f"{SORTIE}/BREL_refus.mrc"
    with open(chemin, "wb") as f:
        f.write(r.as_marc())
    ouvrir(page, "/import")
    page.get_by_label("Profil de la source").select_option(label=f"BREL Refus {GRAINE}")
    page.set_input_files('input[type="file"]', chemin)
    page.get_by_role("button", name=re.compile(r"^Importer \d+ notice")).click(timeout=20000)
    attendu(page, "ce code-barres existe déjà", 30000)
    attendu(page, code)


@etape("L112 montant et ligne budgétaire de l'abonnement, relus dans l'enveloppe")
def l112(page):
    annee = date.today().year
    nom = f"BREL Enveloppe revues {GRAINE}"
    enveloppe = api("POST", "/api/poldoc/enveloppes", json={"nom": nom, "annee": annee, "montant_cible": 500, "criteres": {"section": "BREL-aucune"}})["id"]
    nid = notice(f"BREL Revue {GRAINE}", "periodique")
    abo = api("POST", "/api/periodiques", json={"notice_id": nid, "site_id": SITE_A, "fournisseur": "BREL", "date_debut": f"{annee}-01-01"})["id"]
    ouvrir(page, f"/periodiques/{abo}")
    page.get_by_role("button", name=re.compile("Périodes de non-parution et budget|Budget|Réglages", re.I)).first.click()
    page.get_by_label("Montant annuel").fill("80,50")
    page.get_by_label("Ligne budgétaire").select_option(label=nom)
    page.locator("section").filter(has=page.get_by_label("Montant annuel")).get_by_role("button", name="Enregistrer").click()
    attendu(page, "Budget de l'abonnement enregistré")
    execution = api("GET", f"/api/poldoc/enveloppes/{enveloppe}")["execution"]
    assert execution["abonnements"] == {"nombre": 1, "montant": 80.5}, execution
    ouvrir(page, "/acquisitions/politique-documentaire")
    attendu(page, nom)
    attendu(page, "dont 1 abonnement")


# ── Circulation ──────────────────────────────────────────────────────────────

@etape("L245 prêt hors site : statut affiché sur la notice, réglage à l'écran")
def l245(page):
    nid = notice(f"BREL Hors site {GRAINE}")
    code = f"BREL{GRAINE}H"
    exemplaire(nid, code, site=SITE_A)
    u = lecteur("H")
    pret = api("POST", "/api/circulation/pret", json={"code_barres": code, "usager_id": u["id"], "site_pret_id": SITE_B})
    assert pret["statut_exemplaire"] == "pretee_hors_site"
    ouvrir(page, f"/notices/{nid}")
    page.get_by_role("button", name=re.compile("Exemplaires")).first.click()
    attendu(page, "Prêtée hors de sa bibliothèque")
    expect(page.get_by_test_id("pret-hors-site")).to_be_visible()
    ouvrir(page, "/admin/reseau")
    select = page.get_by_label("Statut affiché")
    select.scroll_into_view_if_needed()
    assert select.input_value() == "pretee_hors_site", select.input_value()
    select.select_option(value="")
    attendu(page, "Statut du prêt hors site enregistré")
    assert api("GET", "/api/catalogue/reglages")["statut_pret_hors_site"] == ""
    api("PUT", "/api/catalogue/reglages", json={"reglages": {"statut_pret_hors_site": "pretee_hors_site"}})
    api("POST", "/api/circulation/retour", json={"code_barres": code, "site_retour_id": SITE_A})


@etape("L266 bouton Inscrire de la fiche du lecteur, sur une animation à venir")
def l266_fiche(page):
    titre = f"BREL Animation fiche {GRAINE}"
    api("POST", "/api/action-culturelle/evenements", json={
        "titre": titre, "date_debut": (date.today() + timedelta(days=12)).isoformat() + "T15:00:00", "statut": "publie",
        "publier_site": True, "inscription_active": True, "capacite": 5})
    u = lecteur("F")
    ouvrir(page, f"/usagers/{u['id']}")
    page.get_by_role("button", name="Animations", exact=True).click()
    zone = page.get_by_test_id("animations-lecteur")
    ligne = zone.locator("div.flex").filter(has_text=titre).first
    ligne.get_by_role("button", name="Inscrire").click()
    attendu(page, "Lecteur inscrit")
    expect(ligne.get_by_text("Inscrit", exact=True)).to_be_visible(timeout=8000)


@etape("L266 inscription depuis l'agenda public, sans compte")
def l266_public(navigateur):
    titre = f"BREL Animation publique {GRAINE}"
    eid = api("POST", "/api/action-culturelle/evenements", json={
        "titre": titre, "date_debut": (date.today() + timedelta(days=13)).isoformat() + "T15:00:00", "statut": "publie",
        "publier_site": True, "inscription_active": True, "capacite": 5})["id"]
    contexte = navigateur.new_context()
    page = contexte.new_page()
    page.on("dialog", lambda d: (fenetres.append(d.message), d.dismiss()))
    try:
        ouvrir(page, "/agenda")
        attendu(page, titre)
        page.get_by_text(titre).first.click()
        page.wait_for_url(re.compile(r"/agenda/"), timeout=10000)
        page.get_by_role("radio", name=re.compile("courriel", re.I)).check()
        page.get_by_label(re.compile("^Courriel")).fill("brel.visiteur@example.invalid")
        nom = page.get_by_label(re.compile("^Nom"))
        if nom.count():
            nom.first.fill("BREL Visiteur")
        page.get_by_role("button", name=re.compile("inscri", re.I)).last.click()
        attendu(page, "La bibliothèque vous attend")
        detail = api("GET", f"/api/action-culturelle/evenements/{eid}")
        assert any(i.get("email") == "brel.visiteur@example.invalid" for i in detail["inscriptions"]), detail["inscriptions"]
    finally:
        contexte.close()


@etape("Report collectif : simulation puis application")
def report_collectif(page):
    nid = notice(f"BREL Report {GRAINE}")
    code = f"BREL{GRAINE}C"
    exemplaire(nid, code)
    u = lecteur("C")
    pret = api("POST", "/api/circulation/pret", json={"code_barres": code, "usager_id": u["id"], "site_pret_id": SITE_A})
    echeance = date.fromisoformat(pret["date_retour_prevue"])
    # Une période de sept jours autour de l'échéance, loin des prêts de la base partagée.
    nouvelle = echeance + timedelta(days=40)
    ouvrir(page, "/circulation-outils")
    page.get_by_role("button", name="Report des retours").click() if page.get_by_role("button", name="Report des retours").count() else page.get_by_role("tab", name="Report des retours").click()
    zone = page.get_by_test_id("report-collectif")
    zone.get_by_label("Échéances du").fill(echeance.isoformat())
    zone.get_by_label("au", exact=True).fill(echeance.isoformat())
    zone.get_by_label("Nouvelle date").fill(nouvelle.isoformat())
    zone.get_by_label("Bibliothèque").select_option(value=str(SITE_A))
    zone.get_by_role("button", name="Simuler").click()
    attendu(page, "lecteurs")
    zone.get_by_role("button", name=re.compile("Appliquer|Reporter")).click()
    page.get_by_role("dialog").last.get_by_role("button", name=re.compile("Confirmer|Valider|Oui|Reporter|OK")).click()
    attendu(page, "prêts reportés")
    prets = api("GET", f"/api/circulation/prets/usager/{u['id']}")
    prets = prets.get("items", prets) if isinstance(prets, dict) else prets
    ligne = [p for p in prets if p["id"] == pret["id"]]
    assert ligne and ligne[0]["date_retour_prevue"][:10] == nouvelle.isoformat(), ligne
    api("POST", "/api/circulation/retour", json={"code_barres": code, "site_retour_id": SITE_A})


@etape("Mode de secours : passage manuel, prêt, retour au service, restitution")
def secours(page):
    nid = notice(f"BREL Secours {GRAINE}")
    code = f"BREL{GRAINE}S"
    ex = exemplaire(nid, code)
    numero = f"BREL{GRAINE}S"
    u = lecteur("S")
    ouvrir(page, "/pret")
    page.get_by_role("button", name=re.compile("secours", re.I)).first.click()
    zone = page.get_by_test_id("mode-secours")
    expect(zone).to_be_visible(timeout=8000)
    zone.get_by_placeholder("Scanner ou saisir le numéro de carte").fill(numero)
    zone.get_by_placeholder("Scanner ou saisir le code-barres").fill(code)
    zone.get_by_role("button", name="Enregistrer le prêt").click()
    page.wait_for_timeout(800)
    assert api("GET", f"/api/exemplaires/{ex}")["statut"] == "disponible", "le secours a écrit sur le serveur avant la restitution"
    zone.get_by_role("button", name=re.compile("Quitter|Revenir|Sortir|Fin", re.I)).first.click()
    page.wait_for_timeout(1000)
    bouton = page.get_by_role("button", name="Restituer maintenant")
    if bouton.count():
        bouton.first.click()
    attendu(page, "Service rétabli", 30000)
    page.wait_for_timeout(1000)
    assert api("GET", f"/api/exemplaires/{ex}")["statut"] == "pretee"
    rapports = api("GET", "/api/circulation/secours/rapports")
    assert rapports, "aucun rapport de secours"
    ouvrir(page, "/circulation-outils")
    page.get_by_role("button", name="Rapports du mode de secours").click() if page.get_by_role("button", name="Rapports du mode de secours").count() else page.get_by_role("tab", name="Rapports du mode de secours").click()
    expect(page.get_by_test_id("rapports-secours")).to_be_visible()
    api("POST", "/api/circulation/retour", json={"code_barres": code, "site_retour_id": SITE_A})


# ── Documents de gestion ─────────────────────────────────────────────────────

def _png():
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (120, 60), (170, 0, 17)).save(b, "PNG")
    chemin = f"{SORTIE}/logo.png"
    with open(chemin, "wb") as f:
        f.write(b.getvalue())
    return chemin


@etape("L192-193 réglage du modèle à l'écran : police, taille, en-tête, logo")
def documents_modele(page):
    ouvrir(page, "/admin/documents-gestion")
    page.get_by_label("Document", exact=True).select_option(value="nouveautes")
    page.wait_for_timeout(800)
    page.get_by_label("Police").select_option(value="times")
    page.get_by_label("Taille (points)").fill("13")
    page.get_by_label("En-tête").fill(f"BREL En-tête parcours {GRAINE}")
    page.get_by_label("Pied de page").fill(f"BREL Pied parcours {GRAINE}")
    page.get_by_role("button", name="Enregistrer").click()
    attendu(page, "Mise en forme enregistrée")
    page.get_by_label("Logo").set_input_files(_png())
    attendu(page, "Logo enregistré")
    attendu(page, "(déposé)")


def _telecharger(page, action):
    with page.expect_download(timeout=30000) as d:
        action()
    chemin = f"{SORTIE}/{d.value.suggested_filename}"
    d.value.save_as(chemin)
    return chemin


@etape("L191 éditions : nouveautés en Word et en OpenDocument, ouverts par LibreOffice")
def documents_editions(page):
    nid = notice(f"BREL Nouveauté {GRAINE}")
    exemplaire(nid, f"BREL{GRAINE}N", nouveaute=True, cote="BREL N")
    ouvrir(page, "/admin/documents-gestion")
    zone = page.get_by_test_id("editions")
    for fmt in ("docx", "odt"):
        zone.get_by_label("Format").select_option(value=fmt)
        chemin = _telecharger(page, lambda: zone.get_by_role("button", name="Liste de nouveautés").click())
        z = zipfile.ZipFile(chemin)
        interne = z.read("word/document.xml" if fmt == "docx" else "content.xml").decode()
        assert f"BREL Nouveauté {GRAINE}" in interne and f"BREL En-tête parcours {GRAINE}" in interne
        assert any("image" in n for n in z.namelist()), "logo absent"
        assert "Times New Roman" in interne
        final = f"{SORTIE}/nouveautes_parcours.{fmt}"
        os.rename(chemin, final)
        # LibreOffice doit ouvrir le fichier et le rendre : c'est la preuve de sa validité, Word n'étant pas au banc.
        pdf_dir = f"{SORTIE}/pdf_{fmt}"
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", pdf_dir, final], check=True, timeout=120, capture_output=True)
        rendu = subprocess.run(["pdftotext", f"{pdf_dir}/nouveautes_parcours.pdf", "-"], check=True, capture_output=True, text=True).stdout
        assert f"BREL Nouveauté {GRAINE}".split()[1] in rendu, rendu[:300]


@etape("L191 statistiques en Word depuis le constructeur")
def documents_stats(page):
    ouvrir(page, "/stats")
    page.get_by_label("Que mesurer ?").select_option(index=1)
    page.wait_for_timeout(500)
    page.locator("select").filter(has_text="Ajouter une dimension").first.select_option(index=1)
    page.get_by_role("button", name="Exécuter").click()
    page.wait_for_timeout(2500)
    bouton = page.get_by_role("button", name="Word", exact=True)
    expect(bouton).to_be_visible(timeout=15000)
    chemin = _telecharger(page, bouton.click)
    assert zipfile.ZipFile(chemin).read("word/document.xml")
    os.rename(chemin, f"{SORTIE}/stats_parcours.docx")


@etape("L191 bibliographie Word depuis un panier de notices")
def documents_bibliographie(page):
    nid = notice(f"BREL Biblio {GRAINE}")
    panier = api("POST", "/api/paniers", json={"nom": f"BREL Panier {GRAINE}", "type_entite": "notice"})["id"]
    api("POST", f"/api/paniers/{panier}/items", json={"item_ids": [nid]})
    ouvrir(page, f"/paniers/{panier}")
    zone = page.get_by_test_id("bibliographie")
    chemin = _telecharger(page, lambda: zone.get_by_role("button", name="Bibliographie Word").click())
    assert f"BREL Biblio {GRAINE}" in zipfile.ZipFile(chemin).read("word/document.xml").decode()


@etape("L191 lettres à imprimer en OpenDocument depuis l'écran des courriers")
def documents_lettres(page):
    nom = f"BREL Lecteur {GRAINE}"
    sql(f"INSERT INTO notification_courriers (type, niveau, destinataire_nom, adresse, code_postal, ville, corps) "
        f"VALUES ('retard',1,'{nom}','1 rue du Banc','07200','Banc','BREL lettre de rappel')")
    ouvrir(page, "/admin/notifications")
    page.get_by_role("button", name="Courriers à imprimer").click()
    zone = page.get_by_test_id("courriers")
    attendu(page, nom)
    # Seule la lettre de l'épreuve sort : la base partagée peut en porter d'autres.
    for case in zone.locator("label").filter(has_not_text=nom).locator("input[type=checkbox]").all():
        case.uncheck()
    zone.get_by_label("Format des lettres").select_option(value="odt")
    chemin = _telecharger(page, lambda: zone.get_by_role("button", name=re.compile("Imprimer")).click())
    assert "BREL lettre de rappel" in zipfile.ZipFile(chemin).read("content.xml").decode()


SECTIONS = {
    "catalogue": [l81, l81_reglage, l137, l70, l70_reglage, l182, l112, l127, derivation_import, l127_filtre, autorite, recolement, reservation, import_refus],
    "circulation": [l245, l266_fiche, report_collectif, secours],
    "documents": [documents_modele, documents_editions, documents_stats, documents_bibliographie, documents_lettres],
}


def main():
    choisies = sys.argv[1:] or list(SECTIONS)
    with sync_playwright() as p:
        navigateur = p.chromium.launch()
        contexte = navigateur.new_context(viewport={"width": 1400, "height": 1000}, accept_downloads=True)
        contexte.add_init_script(f"localStorage.setItem('sigb_token', {json.dumps(JETON)}); localStorage.setItem('sigb_site_actif', '{SITE_A}');")
        page = contexte.new_page()
        page.on("dialog", lambda d: (fenetres.append(d.message), d.dismiss()))
        page.on("response", lambda r: erreurs_500.append(f"{r.status} {r.url}") if r.status >= 500 else None)
        tout = {f.__name__: f for l in SECTIONS.values() for f in l}
        for section in choisies:
            print(f"== {section}", flush=True)
            if section == "l266_public":
                l266_public(navigateur)
                continue
            for f in ([tout[section]] if section in tout else SECTIONS[section]):
                f(page)
        if "circulation" in choisies:
            l266_public(navigateur)
        navigateur.close()
    ok = sum(1 for e in etapes if e[1] == "réussie")
    print(f"\n{ok} étapes réussies sur {len(etapes)} ; {len(fenetres)} fenêtre(s) native(s) ; {len(erreurs_500)} erreur(s) 500")
    for e in erreurs_500[:10]:
        print("  ", e)
    for m in fenetres[:10]:
        print("   fenêtre :", m)
    with open(f"{SORTIE}/resultat.json", "w") as f:
        json.dump({"etapes": etapes, "fenetres": fenetres, "erreurs_500": erreurs_500}, f, ensure_ascii=False, indent=1)
    return 0 if ok == len(etapes) and not fenetres and not erreurs_500 else 1


if __name__ == "__main__":
    sys.exit(main())
