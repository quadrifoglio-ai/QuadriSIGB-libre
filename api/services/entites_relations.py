"""Export des notices au modèle entités-relations, pour la transition bibliographique.

Le catalogage est en train de passer d'une notice unique décrivant un livre à un
ensemble d'entités reliées : l'œuvre, ses réalisations, ses éditions matérielles
et les exemplaires détenus. L'échéance annoncée pour la transition
bibliographique française est 2028 ; ce module est le premier jalon, celui qui permet de *sortir* du catalogue
existant des données déjà structurées en entités, sans attendre que la saisie
elle-même ait changé.

**L'éclatement se fait à la lecture, pas dans la base.** Les notices restent
décrites comme elles le sont, et l'export les projette en entités. C'est ce qui
permet de produire dès aujourd'hui des données au nouveau modèle sans imposer une
refonte du catalogage, et de faire évoluer la projection à mesure que les règles
se précisent.

**Ce qui n'est pas dans la notice n'est pas inventé.** Une notice qui ne distingue
pas la traduction de l'original ne produit qu'une réalisation, et non deux : un
export qui devinerait des entités absentes serait pire qu'un export incomplet,
parce qu'il se propagerait ensuite dans le web de données.

Le vocabulaire employé est celui du modèle de description bibliographique de la
Bibliothèque du Congrès, complété par les termes de métadonnées communs pour la
langue et les dates. Il a l'avantage d'être publié et stable.
"""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata

ESPACES = {
    "bf": "http://id.loc.gov/ontologies/bibframe/",
    "dcterms": "http://purl.org/dc/terms/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
}

# Racine employée tant que l'établissement n'a pas déclaré l'adresse publique de
# son portail. Une adresse d'exemple ne doit jamais partir dans le web de
# données : c'est pour cela que le paramètre existe.
BASE_EXEMPLE = "https://catalogue.exemple.fr/entites"


def base_reglee(conn, defaut: str = "") -> str:
    """Racine des adresses des entités, tirée de l'adresse publique du portail.

    L'identifiant d'une œuvre est destiné à être cité et suivi : il porte donc le
    domaine de l'établissement, déclaré une fois pour toutes dans les paramètres
    généraux, et non une valeur écrite dans le code.
    """
    racine = ""
    try:
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='url_publique'")
        ligne = cur.fetchone()
        cur.close()
        racine = (ligne[0] or "").strip() if ligne else ""
    except Exception:
        racine = ""
    if racine:
        return f"{racine.rstrip('/')}/entites"
    return defaut or BASE_EXEMPLE


def _sous_zones(zones: list, code_zone: str) -> list:
    return [z for z in zones or [] if (z.get("code") or "") == code_zone]


def _valeur(zones: list, code_zone: str, code_sz: str) -> str:
    for zone in _sous_zones(zones, code_zone):
        for sz in zone.get("sous_zones") or []:
            if (sz.get("code") or "") == code_sz and (sz.get("valeur") or "").strip():
                return sz["valeur"].strip()
    return ""


def _valeurs(zones: list, code_zone: str, code_sz: str) -> list:
    trouvees = []
    for zone in _sous_zones(zones, code_zone):
        for sz in zone.get("sous_zones") or []:
            if (sz.get("code") or "") == code_sz and (sz.get("valeur") or "").strip():
                trouvees.append(sz["valeur"].strip())
    return trouvees


def _sans_accent(valeur: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", valeur or "")
                   if not unicodedata.combining(c))


def cle_oeuvre(titre: str, auteur: str = "") -> str:
    """Clé d'une œuvre, stable d'une notice à l'autre.

    Deux éditions du même texte doivent produire la même œuvre, faute de quoi le
    modèle perdrait tout son intérêt : c'est le regroupement qui fait la valeur.
    La clé est donc calculée sur le titre et l'auteur normalisés, ponctuation et
    accents retirés.
    """
    base = _sans_accent(f"{titre}|{auteur}".lower())
    base = re.sub(r"[^a-z0-9|]+", "", base)
    return "w" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


def _auteur_principal(zones: list) -> dict:
    """Auteur principal et son identifiant d'autorité, s'il est lié."""
    for code in ("700", "710", "701", "711"):
        for zone in _sous_zones(zones, code):
            nom, prenom, identifiant = "", "", ""
            for sz in zone.get("sous_zones") or []:
                if sz.get("code") == "a":
                    nom = (sz.get("valeur") or "").strip()
                elif sz.get("code") == "b":
                    prenom = (sz.get("valeur") or "").strip()
                elif sz.get("code") == "3":
                    identifiant = (sz.get("valeur") or "").strip()
            if nom:
                complet = f"{nom}, {prenom}".strip(", ")
                return {"nom": complet, "identifiant": identifiant,
                        "collectivite": code in ("710", "711")}
    return {}


def entites_depuis_notice(notice: dict) -> dict:
    """Projette une notice en œuvre, réalisation, édition matérielle et exemplaires.

    Le résultat est indépendant de tout format de sortie : c'est lui qui est
    ensuite écrit en données liées, et c'est lui qui se teste.
    """
    zones = notice.get("zones") or []
    identifiant = notice.get("id")

    titre = _valeur(zones, "200", "a") or "Sans titre"
    titre_uniforme = _valeur(zones, "500", "a")
    complement = _valeur(zones, "200", "e")
    auteur = _auteur_principal(zones)
    langue = _valeur(zones, "101", "a")
    langue_originale = _valeur(zones, "101", "c")

    oeuvre = {
        "cle": cle_oeuvre(titre_uniforme or titre, auteur.get("nom", "")),
        "titre": titre_uniforme or titre,
        "auteur": auteur or None,
        "sujets": _valeurs(zones, "606", "a") + _valeurs(zones, "607", "a"),
        "langue_originale": langue_originale or None,
    }

    realisation = {
        "cle": f"e{oeuvre['cle'][1:]}-{langue or 'zxx'}",
        "langue": langue or None,
        # Une notice qui ne dit pas qu'il s'agit d'une traduction ne permet pas de
        # l'affirmer : le lien à l'original n'est posé que s'il est écrit.
        "traduction": bool(langue_originale and langue and langue_originale != langue),
    }

    edition = {
        "cle": f"m{identifiant}" if identifiant else f"m{oeuvre['cle'][1:]}",
        "titre": titre,
        "complement": complement or None,
        "mention_edition": _valeur(zones, "205", "a") or None,
        "lieu": _valeur(zones, "210", "a") or None,
        "editeur": _valeur(zones, "210", "c") or None,
        "date": _valeur(zones, "210", "d") or None,
        "etendue": _valeur(zones, "215", "a") or None,
        "isbn": [re.sub(r"[^0-9Xx]", "", v) for v in _valeurs(zones, "010", "a")],
        "issn": [re.sub(r"[^0-9Xx]", "", v) for v in _valeurs(zones, "011", "a")],
        "identifiants_reseau": _valeurs(zones, "035", "a"),
        "type_doc": notice.get("type_doc") or None,
    }

    exemplaires = [{
        "cle": f"i{e.get('id')}",
        "cote": e.get("cote") or None,
        "code_barre": e.get("code_barre") or None,
        "site": e.get("site_nom") or None,
    } for e in notice.get("exemplaires") or []]

    return {"oeuvre": oeuvre, "realisation": realisation, "edition": edition,
            "exemplaires": exemplaires}


# ── Écriture en données liées ─────────────────────────────────────────────────

def _uri(base: str, genre: str, cle: str) -> str:
    return f"{base.rstrip('/')}/{genre}/{cle}"


def _texte(valeur: str) -> str:
    return html.escape(str(valeur or ""), quote=True)


def en_rdf_xml(entites: dict, base: str = BASE_EXEMPLE,
               declaration: bool = True) -> str:
    """Écrit les entités en données liées, sous la forme d'échange la plus répandue.

    La déclaration XML se retire quand le résultat est enchâssé dans un autre
    document, ce qu'exige l'entrepôt de moissonnage.
    """
    o, r, m = entites["oeuvre"], entites["realisation"], entites["edition"]
    uri_o = _uri(base, "oeuvre", o["cle"])
    uri_r = _uri(base, "realisation", r["cle"])
    uri_m = _uri(base, "edition", m["cle"])

    lignes = ['<?xml version="1.0" encoding="UTF-8"?>'] if declaration else []
    lignes.append("<rdf:RDF " + " ".join(f'xmlns:{p}="{u}"' for p, u in ESPACES.items()) + ">")

    lignes.append(f'  <bf:Work rdf:about="{_texte(uri_o)}">')
    lignes.append(f"    <bf:title><bf:Title><bf:mainTitle>{_texte(o['titre'])}"
                  "</bf:mainTitle></bf:Title></bf:title>")
    if o.get("auteur"):
        auteur = o["auteur"]
        genre = "bf:Organization" if auteur.get("collectivite") else "bf:Person"
        lignes.append("    <bf:contribution><bf:Contribution><bf:agent>")
        lignes.append(f"      <{genre}><rdfs:label>{_texte(auteur['nom'])}</rdfs:label></{genre}>")
        lignes.append("    </bf:agent></bf:Contribution></bf:contribution>")
    for sujet in o.get("sujets") or []:
        lignes.append(f"    <bf:subject><bf:Topic><rdfs:label>{_texte(sujet)}"
                      "</rdfs:label></bf:Topic></bf:subject>")
    lignes.append(f'    <bf:hasExpression rdf:resource="{_texte(uri_r)}"/>')
    lignes.append("  </bf:Work>")

    lignes.append(f'  <bf:Work rdf:about="{_texte(uri_r)}">')
    lignes.append(f'    <bf:expressionOf rdf:resource="{_texte(uri_o)}"/>')
    if r.get("langue"):
        lignes.append(f"    <dcterms:language>{_texte(r['langue'])}</dcterms:language>")
    lignes.append(f'    <bf:hasInstance rdf:resource="{_texte(uri_m)}"/>')
    lignes.append("  </bf:Work>")

    lignes.append(f'  <bf:Instance rdf:about="{_texte(uri_m)}">')
    lignes.append(f'    <bf:instanceOf rdf:resource="{_texte(uri_r)}"/>')
    lignes.append(f"    <bf:title><bf:Title><bf:mainTitle>{_texte(m['titre'])}"
                  "</bf:mainTitle>"
                  + (f"<bf:subtitle>{_texte(m['complement'])}</bf:subtitle>"
                     if m.get("complement") else "")
                  + "</bf:Title></bf:title>")
    if m.get("mention_edition"):
        lignes.append(f"    <bf:editionStatement>{_texte(m['mention_edition'])}"
                      "</bf:editionStatement>")
    if m.get("editeur") or m.get("lieu") or m.get("date"):
        lignes.append("    <bf:provisionActivity><bf:Publication>")
        if m.get("lieu"):
            lignes.append(f"      <bf:place><bf:Place><rdfs:label>{_texte(m['lieu'])}"
                          "</rdfs:label></bf:Place></bf:place>")
        if m.get("editeur"):
            lignes.append(f"      <bf:agent><bf:Agent><rdfs:label>{_texte(m['editeur'])}"
                          "</rdfs:label></bf:Agent></bf:agent>")
        if m.get("date"):
            lignes.append(f"      <bf:date>{_texte(m['date'])}</bf:date>")
        lignes.append("    </bf:Publication></bf:provisionActivity>")
    for isbn in m.get("isbn") or []:
        lignes.append(f"    <bf:identifiedBy><bf:Isbn><rdf:value>{_texte(isbn)}"
                      "</rdf:value></bf:Isbn></bf:identifiedBy>")
    for issn in m.get("issn") or []:
        lignes.append(f"    <bf:identifiedBy><bf:Issn><rdf:value>{_texte(issn)}"
                      "</rdf:value></bf:Issn></bf:identifiedBy>")
    if m.get("etendue"):
        lignes.append(f"    <bf:extent><bf:Extent><rdfs:label>{_texte(m['etendue'])}"
                      "</rdfs:label></bf:Extent></bf:extent>")
    for exemplaire in entites.get("exemplaires") or []:
        lignes.append(f'    <bf:hasItem rdf:resource="'
                      f'{_texte(_uri(base, "exemplaire", exemplaire["cle"]))}"/>')
    lignes.append("  </bf:Instance>")

    for exemplaire in entites.get("exemplaires") or []:
        uri_i = _uri(base, "exemplaire", exemplaire["cle"])
        lignes.append(f'  <bf:Item rdf:about="{_texte(uri_i)}">')
        lignes.append(f'    <bf:itemOf rdf:resource="{_texte(uri_m)}"/>')
        if exemplaire.get("cote"):
            lignes.append(f"    <bf:shelfMark>{_texte(exemplaire['cote'])}</bf:shelfMark>")
        if exemplaire.get("site"):
            lignes.append(f"    <bf:heldBy><bf:Agent><rdfs:label>{_texte(exemplaire['site'])}"
                          "</rdfs:label></bf:Agent></bf:heldBy>")
        lignes.append("  </bf:Item>")

    lignes.append("</rdf:RDF>")
    return "\n".join(lignes)


def en_json_ld(entites: dict, base: str = BASE_EXEMPLE) -> dict:
    """Les mêmes entités en objets liés, forme attendue par les usages du web."""
    o, r, m = entites["oeuvre"], entites["realisation"], entites["edition"]
    uri_o = _uri(base, "oeuvre", o["cle"])
    uri_r = _uri(base, "realisation", r["cle"])
    uri_m = _uri(base, "edition", m["cle"])

    graphe = [
        {"@id": uri_o, "@type": "bf:Work",
         "bf:title": {"@type": "bf:Title", "bf:mainTitle": o["titre"]},
         **({"bf:contribution": {
             "@type": "bf:Contribution",
             "bf:agent": {
                 "@type": "bf:Organization" if o["auteur"].get("collectivite") else "bf:Person",
                 "rdfs:label": o["auteur"]["nom"]}}} if o.get("auteur") else {}),
         **({"bf:subject": [{"@type": "bf:Topic", "rdfs:label": s} for s in o["sujets"]]}
            if o.get("sujets") else {}),
         "bf:hasExpression": {"@id": uri_r}},
        {"@id": uri_r, "@type": "bf:Work", "bf:expressionOf": {"@id": uri_o},
         **({"dcterms:language": r["langue"]} if r.get("langue") else {}),
         "bf:hasInstance": {"@id": uri_m}},
        {"@id": uri_m, "@type": "bf:Instance", "bf:instanceOf": {"@id": uri_r},
         "bf:title": {"@type": "bf:Title", "bf:mainTitle": m["titre"],
                      **({"bf:subtitle": m["complement"]} if m.get("complement") else {})},
         **({"bf:editionStatement": m["mention_edition"]} if m.get("mention_edition") else {}),
         **({"bf:identifiedBy": [{"@type": "bf:Isbn", "rdf:value": i} for i in m["isbn"]]}
            if m.get("isbn") else {}),
         **({"bf:extent": {"@type": "bf:Extent", "rdfs:label": m["etendue"]}}
            if m.get("etendue") else {}),
         **({"bf:hasItem": [{"@id": _uri(base, "exemplaire", e["cle"])}
                            for e in entites.get("exemplaires") or []]}
            if entites.get("exemplaires") else {})},
    ]
    for exemplaire in entites.get("exemplaires") or []:
        graphe.append({
            "@id": _uri(base, "exemplaire", exemplaire["cle"]), "@type": "bf:Item",
            "bf:itemOf": {"@id": uri_m},
            **({"bf:shelfMark": exemplaire["cote"]} if exemplaire.get("cote") else {}),
        })

    return {"@context": ESPACES, "@graph": graphe}


def regrouper_par_oeuvre(entites_multiples: list) -> dict:
    """Regroupe des projections par œuvre.

    C'est ici que se voit l'intérêt du modèle : trois éditions d'un même texte
    entrent comme trois notices et ressortent sous une seule œuvre, avec ses
    réalisations et ses éditions. Le compte des regroupements est renvoyé, parce
    que c'est la mesure qui dit si le catalogue s'y prête.
    """
    par_oeuvre: dict = {}
    for entites in entites_multiples or []:
        cle = entites["oeuvre"]["cle"]
        groupe = par_oeuvre.setdefault(cle, {"oeuvre": entites["oeuvre"],
                                             "realisations": {}, "editions": []})
        groupe["realisations"][entites["realisation"]["cle"]] = entites["realisation"]
        groupe["editions"].append(entites["edition"])

    for groupe in par_oeuvre.values():
        groupe["realisations"] = list(groupe["realisations"].values())

    return {
        "oeuvres": list(par_oeuvre.values()),
        "nb_oeuvres": len(par_oeuvre),
        "nb_editions": sum(len(g["editions"]) for g in par_oeuvre.values()),
        "regroupees": sum(1 for g in par_oeuvre.values() if len(g["editions"]) > 1),
    }
