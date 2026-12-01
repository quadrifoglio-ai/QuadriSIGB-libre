#!/usr/bin/env python3
"""Parcours au navigateur des compléments : navette, médias, grille, aide, versions, feuille de route, reprise, ponts.

Le banc sert le code de la branche : QSIGB_BANC=http://127.0.0.1:18761, QSIGB_JETON=<jeton d'administrateur>,
QSIGB_CONTENEUR=<conteneur de l'API du banc>. Les lignes portent le préfixe BCPL et le parcours les retire.
Aucun courriel ne part (SMTP vide). Une source tierce n'est jamais appelée : le parcours en déclare une sans la lancer.
Usage : python3 tests/parcours/parcours_complements.py
"""
import json
import os
import subprocess
import tempfile
import time
import traceback

import requests
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("QSIGB_BANC", "http://127.0.0.1:18761")
JETON = os.environ["QSIGB_JETON"]
CONTENEUR = os.environ.get("QSIGB_CONTENEUR", "qsigb-lot11-api")
SORTIE = os.environ.get("QSIGB_SORTIE") or tempfile.mkdtemp(prefix="parcours")
ENTETE = {"Authorization": f"Bearer {JETON}"}
SITE_A, SITE_B = 1, 2
TYPE_JEU = "bcpljeu"
TYPE_LIVRE = "bcpllivre"
TYPE_NOTICE = "objet"  # type de notice sans grille par défaut sur la base du banc

etapes, fenetres, erreurs_500, erreurs_console = [], [], [], []


def api(methode, chemin, **k):
    r = requests.request(methode, BASE + chemin, headers=ENTETE, timeout=90, **k)
    if r.status_code >= 300:
        raise RuntimeError(f"{methode} {chemin} : {r.status_code} {r.text[:300]}")
    return r.json() if r.headers.get("content-type", "").startswith("application/json") else r


def sql(*instructions):
    """Joue des instructions sur la base du banc et rend le dernier identifiant de chacune."""
    programme = (
        "import json,sys\nfrom db import pool\nc=pool.get_connection();c._cnx.autocommit=True;k=c.cursor();r=[]\n"
        "for s,p in json.loads(sys.argv[1]):\n    k.execute(s,p);r.append(k.lastrowid)\nc.close();print('RESULTAT'+json.dumps(r))"
    )
    charge = json.dumps([list(i) if isinstance(i, tuple) else [i, []] for i in instructions])
    sortie = subprocess.run(["timeout", "60", "docker", "exec", CONTENEUR, "python", "-c", programme, charge],
                            capture_output=True, text=True, check=True).stdout
    return json.loads(sortie.split("RESULTAT")[-1])


def etape(nom):
    def decorer(fonction):
        def jouer(*a):
            try:
                fonction(*a)
                etapes.append((nom, True, ""))
                print("OK   ", nom)
            except Exception as e:
                etapes.append((nom, False, str(e)[:400]))
                print("ECHEC", nom, str(e)[:400])
                traceback.print_exc(limit=2)
        return jouer
    return decorer


class Donnees:
    notice = None
    code_jeu = code_livre = code_panier = None
    modele = grille = panier = base = None
    grille_type_avant = None


def preparer():
    graine = str(int(time.time()))[-7:]
    d = Donnees
    d.code_jeu, d.code_livre, d.code_panier = f"BCPLJ{graine}", f"BCPLL{graine}", f"BCPLP{graine}"
    r = sql(
        ("INSERT IGNORE INTO types_doc_exemplaire (code, label) VALUES (%s,'BCPL jeu'),(%s,'BCPL livre')", [TYPE_JEU, TYPE_LIVRE]),
        ("INSERT INTO notices (statut, type_doc) VALUES ('valide',%s)", [TYPE_NOTICE]),
    )
    d.notice = r[1]
    zone = sql(("INSERT INTO zones (notice_id, code) VALUES (%s,'200')", [d.notice]))[0]
    sql(("INSERT INTO sous_zones (zone_id, code, valeur) VALUES (%s,'a','BCPL Le Phare fictif')", [zone]))
    sql(*[("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id, type_doc) VALUES (%s,%s,'disponible',1,1,%s,%s)",
           [d.notice, code, SITE_A, typ]) for code, typ in ((d.code_jeu, TYPE_JEU), (d.code_livre, TYPE_LIVRE), (d.code_panier, TYPE_LIVRE))])
    d.panier = sql(("INSERT INTO paniers (nom, type_entite, user_id) VALUES ('BCPL panier','exemplaire',1)", []))[0]
    sql(("INSERT INTO panier_items (panier_id, item_id) SELECT %s, id FROM exemplaires WHERE code_barres=%s", [d.panier, d.code_panier]))
    d.base = api("POST", "/api/migration/reprise/bases", json={"code": f"BCPL{graine}", "libelle": "BCPL fictive", "prefixe": f"BCPL{graine}", "logiciel": "Syrtis"})["id"]


def nettoyer():
    d = Donnees
    instructions = [
        ("DELETE FROM retours_imposes WHERE type_doc IN (%s,%s)", [TYPE_JEU, TYPE_LIVRE]),
        ("DELETE FROM notice_media_sources WHERE libelle LIKE 'BCPL%'", []),
        ("DELETE FROM feuille_route_entrees WHERE titre LIKE 'BCPL%'", []),
        ("UPDATE parametres_globaux SET valeur='0' WHERE cle='transit_arrivee_automatique'", []),
        ("UPDATE parametres_globaux SET valeur='24' WHERE cle='transit_arrivee_delai_heures'", []),
    ]
    if d.notice:
        instructions += [
            ("DELETE FROM notice_medias WHERE notice_id=%s", [d.notice]),
            ("DELETE FROM circulation_log WHERE notice_id=%s", [d.notice]),
            ("DELETE FROM transits WHERE notice_id=%s", [d.notice]),
            ("DELETE FROM exemplaires WHERE notice_id=%s", [d.notice]),
            ("DELETE sz FROM sous_zones sz JOIN zones z ON z.id=sz.zone_id WHERE z.notice_id=%s", [d.notice]),
            ("DELETE FROM zones WHERE notice_id=%s", [d.notice]),
            ("DELETE FROM notices WHERE id=%s", [d.notice]),
        ]
    if d.panier:
        instructions += [("DELETE FROM panier_items WHERE panier_id=%s", [d.panier]), ("DELETE FROM paniers WHERE id=%s", [d.panier])]
    if d.grille:
        instructions.append(("DELETE FROM grilles WHERE id=%s", [d.grille]))
    if d.modele:
        instructions.append(("DELETE FROM exemplaire_templates WHERE id=%s", [d.modele]))
    instructions.append(("DELETE FROM types_doc_exemplaire WHERE code IN (%s,%s)", [TYPE_JEU, TYPE_LIVRE]))
    sql(*instructions)
    requests.delete(f"{BASE}/api/migration/reprise/connecteurs/syrtis/correspondance", headers=ENTETE, timeout=30)
    if d.base:
        requests.delete(f"{BASE}/api/migration/reprise/bases/{d.base}/paquet", headers=ENTETE, timeout=30)
        requests.delete(f"{BASE}/api/migration/reprise/bases/{d.base}", headers=ENTETE, timeout=30)


def capture(page, nom):
    page.screenshot(path=os.path.join(SORTIE, f"{nom}.png"), full_page=True)


def aller(page, chemin):
    page.goto(BASE + chemin, wait_until="domcontentloaded")
    page.wait_for_load_state("networkidle", timeout=20000)


@etape("Réglages de la navette et lieu de retour imposé")
def reglages_navette(page):
    aller(page, "/admin/regles-circulation")
    bloc = page.get_by_test_id("reglages-navette")
    expect(bloc).to_be_visible()
    bloc.locator("#retour-type").select_option(TYPE_JEU)
    bloc.locator("#retour-site").select_option(str(SITE_B))
    bloc.get_by_label("Ne circule pas par la navette").check()
    bloc.get_by_role("button", name="Ajouter").click()
    expect(bloc.get_by_role("cell", name="BCPL jeu", exact=True)).to_be_visible()
    bloc.get_by_label("Clore l'arrivée sans validation manuelle").check()
    bloc.locator("#navette-delai").fill("12")
    bloc.get_by_role("button", name="Enregistrer").click()
    expect(bloc.get_by_role("status")).to_contain_text("Réglage enregistré")
    assert api("GET", "/api/navette/reglages") == {"automatique": True, "delai_heures": 12}
    capture(page, "01_reglages_navette")
    bloc.get_by_label("Clore l'arrivée sans validation manuelle").uncheck()
    bloc.get_by_role("button", name="Enregistrer").click()
    page.wait_for_timeout(300)


@etape("Mise à la navette à l'unité, refus hors navette, puis panier")
def mise_a_la_navette(page):
    d = Donnees
    aller(page, "/transits")
    forme = page.get_by_test_id("mise-a-la-navette")
    expect(forme).to_be_visible()
    forme.locator("#navette-code").fill(d.code_jeu)
    forme.locator("#navette-destination").select_option(str(SITE_B))
    forme.get_by_role("button", name="Mettre à la navette").click()
    expect(page.get_by_text("ne circule pas par la navette").first).to_be_visible()
    capture(page, "02_navette_refus_hors_navette")
    forme.locator("#navette-code").fill(d.code_livre)
    forme.get_by_role("button", name="Mettre à la navette").click()
    expect(page.get_by_text("Document à la navette vers").first).to_be_visible()
    forme.locator("#navette-panier").select_option(str(d.panier))
    expect(forme.locator("#navette-code")).to_be_disabled()
    forme.get_by_role("button", name="Mettre à la navette").click()
    expect(page.get_by_text("1 document(s) à la navette").first).to_be_visible()
    page.get_by_role("button", name="À expédier").click()
    expect(page.get_by_text(d.code_livre)).to_be_visible()
    capture(page, "03_navette_a_expedier")


@etape("État du transfert visible au portail et sur la notice")
def etat_du_transfert(page):
    d = Donnees
    aller(page, f"/catalogue/{d.notice}")
    expect(page.get_by_text("En cours de transfert vers").first).to_be_visible()
    capture(page, "04_portail_transfert")
    aller(page, f"/notices/{d.notice}")
    page.get_by_role("button", name="Exemplaires").first.click()
    expect(page.get_by_test_id("transit-vers").first).to_be_visible()
    capture(page, "05_notice_transfert")


@etape("Médias : saisie sur la notice, affichage au portail")
def medias(page):
    d = Donnees
    aller(page, f"/notices/{d.notice}")
    page.get_by_role("button", name="Mise en valeur").first.click()
    bloc = page.get_by_test_id("medias-notice")
    expect(bloc).to_be_visible()
    bloc.locator("#media-nature").select_option("bande_annonce")
    bloc.locator("#media-url").fill("https://www.youtube.com/watch?v=abcdefghijk")
    bloc.locator("#media-titre").fill("BCPL fictive")
    bloc.get_by_role("button", name="Ajouter ce média").click()
    expect(bloc.get_by_text("BCPL fictive")).to_be_visible()
    bloc.locator("#media-nature").select_option("extrait")
    bloc.locator("#media-url").fill("https://exemple.invalid/fiche")
    bloc.locator("#media-titre").fill("")
    bloc.get_by_role("button", name="Ajouter ce média").click()
    expect(bloc.get_by_text("https://exemple.invalid/fiche")).to_be_visible()
    bloc.get_by_role("button", name="Rapatrier des sources").click()
    expect(bloc.get_by_role("alert")).to_contain_text("Aucune source active")
    capture(page, "06_medias_notice")
    aller(page, f"/catalogue/{d.notice}")
    public = page.get_by_test_id("medias-public")
    expect(public).to_be_visible()
    expect(public.locator("iframe")).to_have_attribute("src", "https://www.youtube.com/embed/abcdefghijk")
    expect(public.get_by_role("link", name="Ouvrir le média")).to_be_visible()
    public.scroll_into_view_if_needed()
    capture(page, "07_medias_portail")


@etape("Source de médias réglée à l'écran, clé masquée")
def sources(page):
    aller(page, "/admin/portail/reglages")
    page.get_by_role("tab", name="Raccordements").click()
    bloc = page.get_by_test_id("sources-medias")
    expect(bloc).to_be_visible()
    bloc.get_by_role("button", name="Ajouter").click()
    bloc.get_by_label("Libellé").fill("BCPL source")
    bloc.get_by_label("Clé d'accès").fill("clé-fictive")
    bloc.get_by_label("Modèle d'adresse").fill("https://service.invalid/v?isbn={isbn}&cle={cle}")
    bloc.get_by_label("Chemin de la liste").fill("data.videos")
    bloc.get_by_role("button", name="Enregistrer").click()
    expect(bloc.get_by_text("clé enregistrée")).to_be_visible()
    capture(page, "08_sources_medias")
    bloc.get_by_role("button", name="Modifier").first.click()
    assert "clé-fictive" not in bloc.get_by_label("Clé d'accès").input_value()
    bloc.get_by_role("button", name="Annuler").click()
    page.get_by_role("tab", name="Listes").click()
    expect(page.get_by_text("Natures de média")).to_be_visible()


@etape("Modèle d'exemplaire lié à la grille, appliqué à l'ajout")
def grille_et_modele(page):
    d = Donnees
    d.modele = api("POST", "/api/exemplaire-templates", json={"nom": "BCPL modèle", "cote": "BCPL COTE", "section": "Jeunesse"})["id"]
    d.grille = api("POST", "/api/grilles", json={"nom": "BCPL grille", "type_doc": TYPE_NOTICE, "is_default": True, "zones": []})["id"]
    aller(page, f"/admin/grilles/{d.grille}")
    choix = page.get_by_label("Modèle d'exemplaire de cette grille")
    choix.select_option(str(d.modele))
    page.get_by_role("button", name="Enregistrer").first.click()
    page.wait_for_timeout(500)
    assert api("GET", f"/api/grilles/{d.grille}")["exemplaire_template_id"] == d.modele
    capture(page, "09_grille_modele")
    aller(page, f"/notices/{d.notice}")
    page.get_by_role("button", name="Exemplaires").first.click()
    page.get_by_role("button", name="Ajouter un exemplaire").click()
    expect(page.get_by_text("BCPL modèle")).to_be_visible()
    capture(page, "10_exemplaire_modele_applique")


@etape("Export de la documentation depuis l'écran d'aide")
def export_aide(page):
    aller(page, "/doc/fonctionnel")
    capture_haut = page.get_by_test_id("doc-telecharger")
    expect(capture_haut).to_be_visible()
    with page.expect_download(timeout=60000) as attente:
        capture_haut.click()
    chemin = os.path.join(SORTIE, attente.value.suggested_filename)
    attente.value.save_as(chemin)
    texte = open(chemin, encoding="utf-8").read()
    assert len(texte) > 200000, f"documentation trop courte : {len(texte)}"
    assert "Lieu de retour imposé selon le type de document" in texte, "le fichier ne porte pas l'aide récente"
    assert "1.2.0" in texte
    capture(page, "11_aide_export")


@etape("Version et journal à l'écran, entrée du menu replié")
def versions(page):
    aller(page, "/versions")
    expect(page.get_by_test_id("version-en-service")).to_contain_text("1.2.0")
    expect(page.get_by_test_id("journal-versions")).to_contain_text("1.1.0")
    capture(page, "12_versions")
    aller(page, "/dashboard")
    assert page.get_by_role("link", name="Feuille de route").count() == 0, "le menu doit arriver replié"
    page.get_by_role("button", name="Support").first.click()
    expect(page.get_by_role("link", name="Feuille de route")).to_be_visible()
    expect(page.get_by_role("link", name="Versions du produit")).to_be_visible()


@etape("Feuille de route : rédaction, brouillon, publication, retrait")
def feuille_de_route(page):
    aller(page, "/feuille-de-route")
    capture(page, "13_feuille_vide")
    forme = page.get_by_test_id("feuille-formulaire")
    forme.locator("#fr-titre").fill("BCPL entrée d'essai")
    forme.locator("#fr-horizon").fill("2099")
    forme.locator("#fr-desc").fill("Description d'essai")
    forme.get_by_role("button", name="Enregistrer").click()
    liste = page.get_by_test_id("feuille-entrees")
    expect(liste.get_by_text("BCPL entrée d'essai")).to_be_visible()
    expect(liste.get_by_text("Non publiée")).to_be_visible()
    liste.get_by_role("button", name="Modifier").click()
    forme.get_by_label("Publier").check()
    forme.get_by_role("button", name="Enregistrer").click()
    expect(liste.get_by_text("Non publiée")).to_have_count(0)
    capture(page, "14_feuille_publiee")
    liste.get_by_role("button", name="Retirer BCPL entrée d'essai").click()
    page.get_by_role("alertdialog").get_by_role("button", name="Retirer").click()
    expect(liste.get_by_text("BCPL entrée d'essai")).to_have_count(0)


@etape("Reprise : correspondance réglée à l'écran, conversion d'un export")
def reprise(page):
    d = Donnees
    aller(page, "/admin/reprise")
    bloc = page.get_by_test_id("connecteurs-exports")
    expect(bloc).to_be_visible()
    expect(page.get_by_test_id("correspondance-colonnes")).to_be_visible()
    capture(page, "15_reprise_correspondance")
    with tempfile.TemporaryDirectory() as dossier:
        fichier = os.path.join(dossier, "notices.csv")
        with open(fichier, "w", encoding="utf-8") as f:
            f.write("Numéro notice;Titre;Intitulé fictif\nS1;Titre fictif;x\n")
        bloc.locator("label", has_text="Lire les colonnes d'un export").locator("input").set_input_files(fichier)
        expect(bloc.get_by_text("Intitulé fictif : sans cible")).to_be_visible()
        bloc.get_by_role("button", name="Ajouter les colonnes sans cible").click()
        page.get_by_label("Cible de Intitulé fictif").fill("200$e")
        bloc.get_by_role("button", name="Enregistrer la correspondance").click()
        expect(page.get_by_text("Correspondance enregistrée").first).to_be_visible()
        bloc.get_by_label("Base à alimenter").select_option(str(d.base))
        bloc.get_by_label("Notices, export tabulaire").set_input_files(fichier)
        bloc.get_by_role("button", name="Convertir et déposer le paquet").click()
        expect(page.get_by_text("Paquet produit et déposé").first).to_be_visible(timeout=30000)
    capture(page, "16_reprise_conversion")


@etape("Ponts : jeton court dans le cadre, jamais le jeton de session")
def ponts(page):
    aller(page, "/action-culturelle")
    cadre = page.locator('iframe[title="Action culturelle"]')
    expect(cadre).to_be_visible()
    adresse = cadre.get_attribute("src")
    assert JETON not in adresse, "le jeton de session figure dans l'adresse"
    assert adresse.startswith("https://gac.quadrifoglio.ai/bridge?token=")
    assert cadre.get_attribute("referrerpolicy") == "no-referrer"
    capture(page, "17_pont_action_culturelle")


@etape("Pont : sans le droit du module, aucun cadre")
def pont_sans_droit(navigateur):
    jeton = subprocess.run(["timeout", "60", "docker", "exec", CONTENEUR, "python", "-c",
                            "from auth import create_token;print('J'+create_token({'sub':'1','login':'banc','role':'user','permissions':{'catalogage':True},'nom':'Banc','prenom':'Essai'}))"],
                           capture_output=True, text=True, check=True).stdout.split("\nJ")[-1].strip().lstrip("J")
    contexte = navigateur.new_context(viewport={"width": 1280, "height": 800})
    contexte.add_init_script(f"localStorage.setItem('sigb_token', {json.dumps(jeton)})")
    page = contexte.new_page()
    aller(page, "/action-culturelle")
    expect(page.get_by_role("alert").first).to_contain_text("droit d'accès")
    assert page.locator("iframe").count() == 0
    capture(page, "18_pont_sans_droit")
    contexte.close()


def surveiller(page):
    page.on("dialog", lambda d: (fenetres.append(d.message), d.dismiss()))
    page.on("response", lambda r: erreurs_500.append(f"{r.status} {r.url}") if r.status >= 500 else None)
    page.on("pageerror", lambda e: erreurs_console.append(str(e)[:200]))


def main():
    print("Captures :", SORTIE)
    preparer()
    try:
        with sync_playwright() as p:
            navigateur = p.chromium.launch()
            contexte = navigateur.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
            contexte.add_init_script(f"localStorage.setItem('sigb_token', {json.dumps(JETON)}); localStorage.setItem('sigb_site_actif', '{SITE_A}')")
            page = contexte.new_page()
            surveiller(page)
            for fonction in (reglages_navette, mise_a_la_navette, etat_du_transfert, medias, sources, grille_et_modele,
                             export_aide, versions, feuille_de_route, reprise, ponts):
                fonction(page)
            pont_sans_droit(navigateur)
            navigateur.close()
    finally:
        nettoyer()
    reussies = sum(1 for e in etapes if e[1])
    print(f"\n{reussies}/{len(etapes)} étapes ; fenêtres natives : {len(fenetres)} ; erreurs 500 : {len(erreurs_500)} ; erreurs de page : {len(erreurs_console)}")
    for ligne in fenetres + erreurs_500 + erreurs_console:
        print("  ", ligne)
    return 0 if reussies == len(etapes) and not fenetres and not erreurs_500 else 1


if __name__ == "__main__":
    raise SystemExit(main())
