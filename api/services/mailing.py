"""Outil unique de mailing et de lettre d'information.

Une requête enregistrée décrit un public ; une campagne l'interroge au lancement, fige la liste
de ses destinataires et l'envoie par lots, à la cadence réglée. Le traitement survit à un
redémarrage : ce qui reste à envoyer reste dans la table des destinataires.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
from datetime import date
from html import escape, unescape
from html.parser import HTMLParser

from services import notification_service as notif
from services import perimetre

# Chaque critère porte un nom stable : l'écran et les requêtes enregistrées s'y réfèrent.
CRITERES_LISTE = {"types_usager": "u.type_usager", "csp": "u.csp", "secteurs": "u.code_quartier",
                  "villes": "u.ville", "codes_postaux": "u.code_postal", "abonnements": "u.type_abonnement_id"}


def clause_criteres(criteres: dict, sites=None) -> tuple:
    """Traduit les critères en clause SQL. Le périmètre de l'agent s'ajoute toujours."""
    conditions = ["u.fusionne_dans_id IS NULL", "u.anonymise_le IS NULL"]
    valeurs: list = []
    filtre_site, complement = perimetre.clause_usagers(sites)
    conditions.append(filtre_site)
    valeurs += complement
    for cle, colonne in CRITERES_LISTE.items():
        liste = [v for v in (criteres.get(cle) or []) if str(v).strip()]
        if liste:
            conditions.append(f"{colonne} IN ({','.join(['%s'] * len(liste))})")
            valeurs += liste
    sites_voulus = [int(v) for v in (criteres.get("sites") or []) if str(v).strip()]
    if sites_voulus:
        marques = ",".join(["%s"] * len(sites_voulus))
        conditions.append(f"(u.site_id IN ({marques}) OR EXISTS (SELECT 1 FROM usager_cartes c_m WHERE c_m.usager_id=u.id "
                          f"AND c_m.actif=1 AND c_m.site_id IN ({marques})) OR EXISTS (SELECT 1 FROM usager_inscriptions i_m "
                          f"WHERE i_m.usager_id=u.id AND i_m.site_id IN ({marques})))")
        valeurs += sites_voulus * 3
    centres = [int(v) for v in (criteres.get("centres") or []) if str(v).strip()]
    if centres:
        conditions.append("EXISTS (SELECT 1 FROM usager_centres_interet c_i WHERE c_i.usager_id=u.id "
                          f"AND c_i.centre_id IN ({','.join(['%s'] * len(centres))}))")
        valeurs += centres
    if criteres.get("age_min") not in (None, ""):
        conditions.append("u.date_naissance <= DATE_SUB(CURDATE(), INTERVAL %s YEAR)")
        valeurs.append(int(criteres["age_min"]))
    if criteres.get("age_max") not in (None, ""):
        conditions.append("u.date_naissance > DATE_SUB(CURDATE(), INTERVAL %s YEAR)")
        valeurs.append(int(criteres["age_max"]) + 1)
    if criteres.get("actifs_seulement", True):
        conditions.append("u.actif=1")
    if criteres.get("abonnement_valide"):
        conditions.append("(u.date_expiration IS NULL OR u.date_expiration>=CURDATE())")
    if criteres.get("emprunteurs_depuis_mois") not in (None, ""):
        conditions.append("EXISTS (SELECT 1 FROM prets p_m WHERE p_m.usager_id=u.id AND p_m.date_pret >= DATE_SUB(CURDATE(), INTERVAL %s MONTH))")
        valeurs.append(int(criteres["emprunteurs_depuis_mois"]))
    if (criteres.get("champ_code") or "").strip() and str(criteres.get("champ_valeur") or "").strip():
        conditions.append("EXISTS (SELECT 1 FROM usager_champs_valeurs v_m JOIN usager_champs c_c ON c_c.id=v_m.champ_id "
                          "WHERE v_m.usager_id=u.id AND c_c.code=%s AND v_m.valeur=%s)")
        valeurs += [criteres["champ_code"], str(criteres["champ_valeur"])]
    return " AND ".join(conditions), valeurs


def _clause_joignables(lettre_information: bool) -> str:
    """Le courriel doit exister, être valable et accepté. La lettre demande un accord de plus."""
    condition = "u.email IS NOT NULL AND u.email<>'' AND u.accept_mail=1 AND u.courriel_invalide_le IS NULL"
    return condition + (" AND u.accept_newsletter=1" if lettre_information else "")


def selection(conn, criteres: dict, sites=None, lettre_information: bool = True, limite: int | None = None) -> list:
    """Destinataires joignables d'une requête, sans doublon d'adresse."""
    clause, valeurs = clause_criteres(criteres, sites)
    sql = (f"SELECT u.id, u.numero, u.nom, u.prenom, u.raison_sociale, u.email, u.telephone, u.adresse, u.complement, u.code_postal, "
           f"u.ville, u.csp, u.code_quartier, u.date_naissance, s.nom AS site_nom FROM usagers u LEFT JOIN sites s ON s.id=u.site_id "
           f"WHERE {clause} AND {_clause_joignables(lettre_information)} ORDER BY u.nom, u.prenom")
    if limite:
        sql += f" LIMIT {int(limite)}"
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, valeurs)
    vus, sortie = set(), []
    for ligne in cur.fetchall():
        adresse = ligne["email"].strip().lower()
        if adresse not in vus:
            vus.add(adresse)
            sortie.append(ligne)
    cur.close()
    return sortie


def compter(conn, criteres: dict, sites=None) -> dict:
    """Combien de lecteurs répondent à la requête, et combien sont joignables."""
    clause, valeurs = clause_criteres(criteres, sites)
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM usagers u WHERE {clause}", valeurs)
    total = cur.fetchone()[0]
    cur.execute(f"SELECT COUNT(DISTINCT u.email) FROM usagers u WHERE {clause} AND {_clause_joignables(False)}", valeurs)
    courriel = cur.fetchone()[0]
    cur.execute(f"SELECT COUNT(DISTINCT u.email) FROM usagers u WHERE {clause} AND {_clause_joignables(True)}", valeurs)
    lettre = cur.fetchone()[0]
    cur.close()
    return {"lecteurs": total, "joignables_courriel": courriel, "joignables_lettre": lettre}


def personnaliser(modele: str, fiche: dict, etablissement: str, en_html: bool = False) -> str:
    """Remplace les variables. Dans un message HTML, la valeur d'une fiche reste du texte."""
    valeurs = {"prenom": fiche.get("prenom") or "", "nom": fiche.get("nom") or "", "numero": fiche.get("numero") or "",
               "nom_bibliotheque": etablissement, "site_nom": fiche.get("site_nom") or ""}
    if en_html:
        valeurs = {k: escape(str(v), quote=True) for k, v in valeurs.items()}
    return notif.render(modele, valeurs)


def ligne_seule(texte: str) -> str:
    """Un objet ou un expéditeur tient sur une ligne : un saut de ligne fabriquerait un en-tête."""
    return re.sub(r"[\r\n]+", " ", texte or "").strip()


def texte_depuis_html(html: str) -> str:
    """Version en texte du message : le lecteur qui refuse le HTML reçoit quand même le contenu."""
    texte = re.sub(r"<a [^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", r"\2 (\1)", html, flags=re.I | re.S)
    texte = re.sub(r"<(?:br|/p|/div|/li|/h[1-6])[^>]*>", "\n", texte, flags=re.I)
    texte = re.sub(r"<img [^>]*alt=[\"']([^\"']*)[\"'][^>]*>", r"\1", texte, flags=re.I)
    texte = re.sub(r"<[^>]+>", "", texte)
    return re.sub(r"\n{3,}", "\n\n", unescape(texte)).strip()


BALISES_PERMISES = {"p", "br", "hr", "div", "span", "strong", "b", "em", "i", "u", "s", "h1", "h2", "h3", "h4", "ul", "ol", "li",
                    "blockquote", "a", "img", "table", "thead", "tbody", "tr", "th", "td"}
# Leur contenu n'a rien à faire dans un courriel : il disparaît avec elles.
BALISES_ELIMINEES = {"script", "style", "iframe", "object", "embed", "noscript", "template", "svg", "math", "form", "head", "title"}
ATTRIBUTS_COMMUNS = {"style", "title", "align"}
ATTRIBUTS_PERMIS = {"a": {"href", "target", "rel"}, "img": {"src", "alt", "width", "height"},
                    "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"}}
SCHEMAS_PERMIS = {"href": {"http", "https", "mailto", "tel"}, "src": {"http", "https", "cid"}}
STYLES_PERMIS = {"text-align", "color", "background-color", "font-weight", "font-style", "font-size", "text-decoration",
                 "margin", "padding", "width", "max-width", "border", "border-collapse"}
_VIDES = {"br", "hr", "img"}


def _adresse_permise(attribut: str, valeur: str) -> bool:
    """Un navigateur ignore espaces et caractères de contrôle dans un schéma : on les retire avant de juger."""
    nette = re.sub(r"[\x00-\x20\x7f-\x9f]", "", valeur or "").lower()
    if ":" not in nette.split("/")[0]:
        return False  # adresse relative : elle ne mènerait nulle part depuis une messagerie
    return nette.split(":", 1)[0] in SCHEMAS_PERMIS[attribut]


def _style_permis(valeur: str) -> str:
    gardes = []
    for declaration in (valeur or "").split(";"):
        nom, _, contenu = declaration.partition(":")
        nom, contenu = nom.strip().lower(), contenu.strip()
        if nom in STYLES_PERMIS and contenu and not re.search(r"url|expression|javascript|[\\<>@]", contenu, re.I):
            gardes.append(f"{nom}: {contenu}")
    return "; ".join(gardes)


class _Assainisseur(HTMLParser):
    """Reconstruit le message à partir de ce qui est permis : tout le reste n'atteint jamais la sortie."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sortie: list = []
        self.elimine = 0

    def _ouvrir(self, balise, attributs, ferme=False):
        balise = balise.lower()
        if balise in BALISES_ELIMINEES:
            if not ferme and balise not in _VIDES:
                self.elimine += 1
            return
        if self.elimine or balise not in BALISES_PERMISES:
            return
        permis = ATTRIBUTS_COMMUNS | ATTRIBUTS_PERMIS.get(balise, set())
        rendu = []
        for nom, valeur in attributs:
            nom = (nom or "").lower()
            if nom not in permis or valeur is None:
                continue
            if nom in SCHEMAS_PERMIS and not _adresse_permise(nom, valeur):
                continue
            if nom == "style":
                valeur = _style_permis(valeur)
                if not valeur:
                    continue
            rendu.append(f' {nom}="{escape(valeur, quote=True)}"')
        if balise == "img" and not any(r.startswith(" src=") for r in rendu):
            return  # une image sans source permise n'apporte rien
        if balise == "a":
            rendu.append(' rel="noopener noreferrer"') if not any(r.startswith(" rel=") for r in rendu) else None
        self.sortie.append(f"<{balise}{''.join(rendu)}>")

    def handle_starttag(self, tag, attrs):
        self._ouvrir(tag, attrs)

    def handle_startendtag(self, tag, attrs):
        self._ouvrir(tag, attrs, ferme=True)

    def handle_endtag(self, tag):
        balise = tag.lower()
        if balise in BALISES_ELIMINEES:
            self.elimine = max(0, self.elimine - 1)
        elif not self.elimine and balise in BALISES_PERMISES and balise not in _VIDES:
            self.sortie.append(f"</{balise}>")

    def handle_data(self, data):
        if not self.elimine:
            self.sortie.append(escape(data, quote=False))


def assainir(html: str) -> str:
    """Liste d'autorisation de balises, d'attributs et de schémas. Aucune dépendance : la bibliothèque standard suffit."""
    analyse = _Assainisseur()
    analyse.feed(html or "")
    analyse.close()
    return "".join(analyse.sortie)


def jeton_desinscription(usager_id: int) -> str:
    cle = os.environ.get("SECRET_KEY", "").encode()
    return hmac.new(cle, f"desinscription:{usager_id}".encode(), hashlib.sha256).hexdigest()


def lien_desinscription(usager_id: int) -> str:
    base = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    return f"{base}/api/public/mailing/desinscription?lecteur={usager_id}&jeton={jeton_desinscription(usager_id)}"


def lancer(conn, campagne_id: int, sites=None) -> dict:
    """Fige la liste des destinataires et ouvre l'envoi."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM mailing_campagnes WHERE id=%s", (campagne_id,))
    campagne = cur.fetchone()
    destinataires = selection(conn, json.loads(campagne["criteres"]), sites, bool(campagne["lettre_information"]))
    for d in destinataires:
        cur.execute("INSERT IGNORE INTO mailing_destinataires (campagne_id, usager_id, email) VALUES (%s,%s,%s)",
                    (campagne_id, d["id"], d["email"].strip()))
    cur.execute("UPDATE mailing_campagnes SET statut='en_cours', total=%s, lancee_le=NOW() WHERE id=%s",
                (len(destinataires), campagne_id))
    conn.commit()
    cur.close()
    return {"total": len(destinataires)}


def traiter(conn, campagne_id: int, lots_max: int | None = None) -> dict:
    """Envoie ce qui reste, lot après lot, à la cadence réglée."""
    taille = max(1, int(notif._reglage(conn, "mailing_taille_lot", "50") or 50))
    pause = max(0, int(notif._reglage(conn, "mailing_pause_secondes", "10") or 0))
    etablissement = notif._nom_etablissement(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM mailing_campagnes WHERE id=%s", (campagne_id,))
    campagne = cur.fetchone()
    if not campagne or campagne["statut"] != "en_cours":
        cur.close()
        return {"envoyes": 0, "erreurs": 0}
    cur.execute("SELECT id, fichier, type_mime, contenu, en_ligne FROM mailing_pieces WHERE campagne_id=%s", (campagne_id,))
    pieces = cur.fetchall()
    jointes = [(p["fichier"], bytes(p["contenu"]), p["type_mime"]) for p in pieces if not p["en_ligne"]]
    en_ligne = [(f"piece{p['id']}", bytes(p["contenu"]), p["type_mime"]) for p in pieces if p["en_ligne"]]
    envoyes = erreurs = lots = 0
    while True:
        cur.execute("SELECT d.id, d.usager_id, d.email, u.nom, u.prenom, u.numero, s.nom AS site_nom FROM mailing_destinataires d "
                    "LEFT JOIN usagers u ON u.id=d.usager_id LEFT JOIN sites s ON s.id=u.site_id "
                    "WHERE d.campagne_id=%s AND d.statut='attente' ORDER BY d.id LIMIT %s", (campagne_id, taille))
        lot = cur.fetchall()
        if not lot:
            break
        if not campagne["masquer_destinataires"]:
            # Destinataires visibles : un seul message par lot, sans personnalisation ni lien individuel.
            html = assainir(personnaliser(campagne["corps"], {}, etablissement, en_html=True))
            sujet = ligne_seule(personnaliser(campagne["sujet"], {}, etablissement))
            erreur = notif.send_email(", ".join(d["email"] for d in lot), sujet, texte_depuis_html(html), attachments=jointes,
                                      html=html, inline=en_ligne, expediteur=ligne_seule(campagne.get("expediteur_libelle")) or None)
            for d in lot:
                cur.execute("UPDATE mailing_destinataires SET statut=%s, erreur=%s, envoye_le=NOW() WHERE id=%s",
                            ("erreur" if erreur else "envoye", erreur, d["id"]))
            erreurs += len(lot) if erreur else 0
            envoyes += 0 if erreur else len(lot)
        for d in (lot if campagne["masquer_destinataires"] else []):
            # Le corps se contrôle encore à l'envoi : une ligne ancienne ne passe pas à côté de la règle.
            html = assainir(personnaliser(campagne["corps"], d, etablissement, en_html=True))
            if campagne["lettre_information"] and d["usager_id"]:
                html += (f'<p style="font-size:12px;color:#666">Vous recevez cette lettre en tant que lecteur de {escape(etablissement)}. '
                         f'<a href="{lien_desinscription(d["usager_id"])}">Ne plus la recevoir</a>.</p>')
            sujet = ligne_seule(personnaliser(campagne["sujet"], d, etablissement))
            erreur = notif.send_email(d["email"], sujet, texte_depuis_html(html), attachments=jointes, html=html,
                                      inline=en_ligne, expediteur=ligne_seule(campagne.get("expediteur_libelle")) or None)
            cur.execute("UPDATE mailing_destinataires SET statut=%s, erreur=%s, envoye_le=NOW() WHERE id=%s",
                        ("erreur" if erreur else "envoye", erreur, d["id"]))
            if d["usager_id"]:
                notif._log(conn, "mailing", "email", 1, d["usager_id"], "erreur" if erreur else "envoye", d["email"], erreur=erreur,
                           destinataire_id=d["usager_id"], sujet=sujet, campagne_id=campagne_id)
            erreurs += 1 if erreur else 0
            envoyes += 0 if erreur else 1
        cur.execute("UPDATE mailing_campagnes SET envoyes=(SELECT COUNT(*) FROM mailing_destinataires WHERE campagne_id=%s AND statut='envoye'), "
                    "erreurs=(SELECT COUNT(*) FROM mailing_destinataires WHERE campagne_id=%s AND statut='erreur') WHERE id=%s",
                    (campagne_id, campagne_id, campagne_id))
        conn.commit()
        lots += 1
        if lots_max and lots >= lots_max:
            cur.close()
            return {"envoyes": envoyes, "erreurs": erreurs, "reste": True}
        cur.execute("SELECT statut FROM mailing_campagnes WHERE id=%s", (campagne_id,))
        if cur.fetchone()["statut"] != "en_cours":
            cur.close()
            return {"envoyes": envoyes, "erreurs": erreurs, "interrompue": True}
        if pause:
            time.sleep(pause)
    cur.execute("UPDATE mailing_campagnes SET statut='terminee', terminee_le=NOW() WHERE id=%s AND statut='en_cours'", (campagne_id,))
    conn.commit()
    cur.close()
    return {"envoyes": envoyes, "erreurs": erreurs}


def reprendre_en_cours() -> None:
    """Tâche planifiée : termine les campagnes qu'un redémarrage aurait interrompues."""
    conn = notif.get_db_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM mailing_campagnes WHERE statut='en_cours' AND lancee_le < DATE_SUB(NOW(), INTERVAL 10 MINUTE)")
        for (identifiant,) in cur.fetchall():
            traiter(conn, identifiant, lots_max=20)
        cur.close()
    finally:
        conn.close()


def age_de(naissance) -> int | None:
    if not naissance:
        return None
    jour = date.today()
    return jour.year - naissance.year - ((jour.month, jour.day) < (naissance.month, naissance.day))
