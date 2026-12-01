"""Premier chargement à 1 Mbit/s : Chromium sans tête, réseau bridé par le protocole DevTools.

Usage : python3 mesure.py <port> <étiquette>. Chaque page se charge sur un profil vierge, sans
cache ni service worker. On mesure la première peinture, la page utilisable (élément attendu
visible) et l'octet total reçu jusqu'à ce moment.
"""
import json, sys, time
from playwright.sync_api import sync_playwright

PORT, ETIQUETTE = sys.argv[1], sys.argv[2]
DEBIT = 1_000_000 / 8          # 1 Mbit/s descendant
PAGES = [("Portail, accueil", "/", "main, [role=main], footer"),
         ("Portail, catalogue", "/catalogue", "input"),
         ("Espace professionnel, connexion", "/login", "input[type=password]")]
resultats = []
with sync_playwright() as p:
    nav = p.chromium.launch()
    for nom, chemin, attendu in PAGES:
        mesures = []
        for _ in range(2):
            ctx = nav.new_context(service_workers="block")
            page = ctx.new_page()
            cdp = ctx.new_cdp_session(page)
            cdp.send("Network.enable")
            cdp.send("Network.setCacheDisabled", {"cacheDisabled": True})
            cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 80,
                     "downloadThroughput": DEBIT, "uploadThroughput": 512_000 / 8})
            recu = {"octets": 0}
            cdp.on("Network.loadingFinished", lambda e: recu.__setitem__("octets", recu["octets"] + e.get("encodedDataLength", 0)))
            debut = time.monotonic()
            page.goto(f"http://127.0.0.1:{PORT}{chemin}", wait_until="commit", timeout=120000)
            page.wait_for_selector(attendu, state="visible", timeout=120000)
            utilisable = time.monotonic() - debut
            octets_utilisable = recu["octets"]
            fcp = page.evaluate("() => (performance.getEntriesByName('first-contentful-paint')[0]||{}).startTime || null")
            page.wait_for_load_state("networkidle", timeout=180000)
            total = time.monotonic() - debut
            mesures.append({"utilisable_s": round(utilisable, 1), "premiere_peinture_s": round((fcp or 0) / 1000, 1),
                            "repos_reseau_s": round(total, 1), "ko_avant_utilisable": round(octets_utilisable / 1024),
                            "ko_total": round(recu["octets"] / 1024)})
            ctx.close()
        meilleure = min(mesures, key=lambda m: m["utilisable_s"])
        resultats.append({"page": nom, **meilleure})
    nav.close()
print(json.dumps({"version": ETIQUETTE, "debit": "1 Mbit/s, 80 ms", "pages": resultats}, ensure_ascii=False, indent=1))
