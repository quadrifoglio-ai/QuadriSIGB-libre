"""
Connecteur PNB — Hub numérique Dilicom.

Client de l'API « hub numérique » Dilicom (prêt numérique en bibliothèque).
Spécification des endpoints confirmée d'après les implémentations open source
publiques (imjufu/php-dilicom, edas/dilicom_api) :

  Base      : production  https://hub-dilicom.centprod.com
              test        https://hub-test.centprod.com
  Préfixe   : /v1/hub-numerique-api/
  Auth      : HTTP Basic (utilisateur = GLN de la collectivité, mot de passe Dilicom)
  Enveloppe : returnStatus = OK | WARNING | ERROR  (+ returnMessage)

Endpoints utilisés :
  - json/getNotices            : flux ONIX des titres acquis (initial / incrémental)
                                 réponse { onixFileUrls: [ { httpLink } ], returnStatus }
  - onix/getNotice?ean13=…     : notice ONIX 3.0 d'un titre
  - json/checkAvailability     : disponibilité (licences) d'un ou plusieurs titres

Le prêt, le retour anticipé et la lecture des offres acquises sont tenus par
`services.pnb_prets`, qui emploie le client de ce module.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
import httpx

import secret_box

SERVERS = {
    "test": "https://hub-test.centprod.com",
    "production": "https://hub-dilicom.centprod.com",
}
API_PREFIX = "/v1/hub-numerique-api"
ONIX_NS = {"o": "http://www.editeur.org/onix/3.0/reference"}

# ONIX codelist 144 (EpubTechnicalProtection) → libellé DRM
DRM_LABELS = {
    "00": "aucun",
    "01": "drm",
    "02": "tatouage",
    "03": "adobe",
    "04": "apple",
    "05": "oma",
    "06": "lcp",
}


class PnbError(Exception):
    pass


class PnbNotConfigured(PnbError):
    pass


# Mot de passe du hub : chiffré au repos par `secret_box`, comme celui du compte de service de
# l'annuaire. Il n'est déchiffré qu'ici, pour le code serveur, et jamais renvoyé par l'API.
CLE_SECRETE = "pnb_password"


def dechiffrer(cfg: dict) -> dict:
    """Réglages lus en base, mot de passe du hub déchiffré : réservé au code serveur."""
    if CLE_SECRETE in cfg:
        cfg[CLE_SECRETE] = secret_box.dechiffrer_pour(CLE_SECRETE, cfg[CLE_SECRETE])
    return cfg


def lier_secret_stocke(cur, cle: str) -> bool:
    """Convertit sur place un secret de parametres_globaux au chiffrement lié à son usage.

    En clair ou chiffré à l'ancien format : rechiffré sans perte. Idempotent.
    """
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    valeur = (ligne[0] if ligne else "") or ""
    lie = secret_box.lier_a_son_usage(cle, valeur)
    if not valeur or lie is None or lie == valeur:
        return False
    cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s AND valeur=%s", (lie, cle, valeur))
    return cur.rowcount == 1


def chiffrer_mot_de_passe_existant(cur) -> bool:
    """Chiffre un mot de passe du hub resté en clair, ou à l'ancien format. Idempotent."""
    return lier_secret_stocke(cur, CLE_SECRETE)


def get_config(conn) -> dict:
    """Lit les paramètres pnb_* dans parametres_globaux, mot de passe du hub déchiffré."""
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'pnb_%%'")
    cfg = {r[0]: (r[1] or "") for r in cur.fetchall()}
    cur.close()
    return dechiffrer(cfg)


def _client(cfg: dict) -> tuple[str, httpx.BasicAuth]:
    gln = cfg.get("pnb_gln", "").strip()
    password = cfg.get("pnb_password", "").strip()
    if not gln or not password:
        raise PnbNotConfigured("GLN ou mot de passe PNB manquant")
    # URL explicite si fournie, sinon serveur de production
    base = (cfg.get("pnb_hub_url") or "").strip().rstrip("/") or SERVERS["production"]
    return base, httpx.BasicAuth(gln, password)


def _request(conn, api: str, params: dict | None = None, expect_json: bool = True):
    """Appel GET sur le Hub Dilicom, auth Basic GLN/mot de passe."""
    cfg = get_config(conn)
    base, auth = _client(cfg)
    url = f"{base}{API_PREFIX}/{api}"
    try:
        r = httpx.get(url, params=params or {}, auth=auth, timeout=60)
    except httpx.RequestError as e:
        raise PnbError(f"Hub Dilicom injoignable : {str(e)[:200]}")
    if r.status_code != 200:
        raise PnbError(f"Dilicom a renvoyé le statut HTTP {r.status_code} sur {api}")
    if not expect_json:
        return r.text
    data = r.json()
    status = data.get("returnStatus")
    if status and status not in ("OK", "WARNING"):
        raise PnbError(f"Dilicom : statut {status} — {data.get('returnMessage', '')}")
    return data


# ── Catalogue (flux ONIX) ─────────────────────────────────────────────────────

def get_notices(conn, since: str | None = None) -> list[str]:
    """Récupère la liste des URL de fichiers ONIX des titres acquis.

    `since` = date ISO (AAAA-MM-JJ) pour un flux incrémental ; None = flux complet.
    Renvoie la liste des liens HTTP des fichiers ONIX à télécharger.
    """
    params = {}
    if since:
        params["since"] = since
    data = _request(conn, "json/getNotices", params)
    if data.get("noNotice"):
        return []
    return [e["httpLink"] for e in data.get("onixFileUrls", []) if e.get("httpLink")]


def download_onix(conn, url: str) -> str:
    """Télécharge un fichier ONIX (lien renvoyé par getNotices), auth Basic."""
    cfg = get_config(conn)
    _, auth = _client(cfg)
    try:
        r = httpx.get(url, auth=auth, timeout=120)
    except httpx.RequestError as e:
        raise PnbError(f"Téléchargement ONIX impossible : {str(e)[:200]}")
    if r.status_code != 200:
        raise PnbError(f"ONIX : statut HTTP {r.status_code}")
    return r.text


def get_onix_notice(conn, ean13: str) -> str:
    """Notice ONIX 3.0 d'un titre (XML brut)."""
    return _request(conn, "onix/getNotice", {"ean13": ean13}, expect_json=False)


def check_availability(conn, lines: list[dict]) -> dict:
    """Disponibilité de titres. Chaque ligne = {ean13, glnDistributor, unitPrice}."""
    params = {}
    for i, line in enumerate(lines):
        params[f"checkAvailabilityLines[{i}].ean13"] = line["ean13"]
        params[f"checkAvailabilityLines[{i}].glnDistributor"] = line["glnDistributor"]
        params[f"checkAvailabilityLines[{i}].unitPrice"] = line.get("unitPrice", "")
    return _request(conn, "json/checkAvailability", params)


# ── Parsing ONIX 3.0 ──────────────────────────────────────────────────────────

def _text(node, path: str) -> str | None:
    el = node.find(path, ONIX_NS)
    return el.text.strip() if el is not None and el.text else None


def parse_onix(xml_text: str) -> list[dict]:
    """Extrait les produits d'un message ONIX 3.0.

    Renvoie une liste de dicts : ean13, titre, auteur, editeur, product_form,
    drm_type, nb_licences (nb de prêts simultanés si exprimé), gln_distributor.
    Best-effort : un champ absent vaut None, jamais d'erreur sur un produit isolé.
    """
    out: list[dict] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    for prod in root.findall(".//o:Product", ONIX_NS):
        try:
            out.append(_parse_product(prod))
        except Exception:
            continue
    return out


def _parse_product(prod) -> dict:
    # EAN13 / ISBN13 : ProductIDType 03 (EAN) ou 15 (ISBN-13)
    ean13 = None
    for pid in prod.findall("o:ProductIdentifier", ONIX_NS):
        idtype = _text(pid, "o:ProductIDType")
        if idtype in ("03", "15"):
            ean13 = _text(pid, "o:IDValue")
            if idtype == "03":
                break

    dd = prod.find("o:DescriptiveDetail", ONIX_NS)
    titre = auteur = product_form = drm_code = None
    nb_licences = None
    genres: list[str] = []
    if dd is not None:
        titre = _text(dd, "o:TitleDetail/o:TitleElement/o:TitleText")
        product_form = _text(dd, "o:ProductForm")
        drm_code = _text(dd, "o:EpubTechnicalProtection")
        # Premier contributeur (PersonName, ou KeyNames + NamesBeforeKey)
        contrib = dd.find("o:Contributor", ONIX_NS)
        if contrib is not None:
            auteur = _text(contrib, "o:PersonName")
            if not auteur:
                key = _text(contrib, "o:KeyNames")
                before = _text(contrib, "o:NamesBeforeKey")
                auteur = " ".join(p for p in (before, key) if p) or None
        # Genre : libellés des sujets, sinon code de classification du message
        for sujet in dd.findall("o:Subject", ONIX_NS):
            libelle = _text(sujet, "o:SubjectHeadingText") or _text(sujet, "o:SubjectCode")
            if libelle and libelle not in genres:
                genres.append(libelle)
        # Nb de prêts simultanés : EpubUsageType 02 (nb de lecteurs simultanés)
        for cons in dd.findall("o:EpubUsageConstraint", ONIX_NS):
            if _text(cons, "o:EpubUsageType") == "02":
                qty = _text(cons, "o:EpubUsageLimit/o:Quantity")
                if qty and qty.isdigit():
                    nb_licences = int(qty)

    editeur = _text(prod, "o:PublishingDetail/o:Publisher/o:PublisherName")
    # GLN du distributeur : SupplyDetail/Supplier/SupplierIdentifier (IDType 06 = GLN)
    gln_distributor = None
    for sup in prod.findall(".//o:Supplier/o:SupplierIdentifier", ONIX_NS):
        if _text(sup, "o:SupplierIDType") == "06":
            gln_distributor = _text(sup, "o:IDValue")
            break

    return {
        "ean13": ean13,
        "titre": titre,
        "auteur": auteur,
        "editeur": editeur,
        "product_form": product_form,
        "drm_type": DRM_LABELS.get(drm_code) if drm_code else None,
        "nb_licences": nb_licences,
        "gln_distributor": gln_distributor,
        "genres": genres,
    }
