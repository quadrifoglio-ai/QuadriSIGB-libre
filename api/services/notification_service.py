"""Service de notifications : retards, réservations disponibles, abonnements expirés.
Canaux : email, SMS (OVH ou custom), courrier papier (manuel PDF ou La Poste API).
"""
import os, hashlib, time, json, smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
import httpx
import sys
sys.path.insert(0, "/app")
from secret_box import decrypt as _dec
import mysql.connector, os as _os
def get_db_conn():
    return mysql.connector.connect(
        host=_os.getenv("DB_HOST","db"), database=_os.getenv("DB_NAME","quadrisigb_db"),
        user=_os.getenv("DB_USER","root"), password=_os.getenv("DB_PASS","changeme"),
    )


def render(template: str, ctx: dict) -> str:
    for k, v in ctx.items():
        template = template.replace("{{" + k + "}}", str(v) if v is not None else "")
    return template


def corps_html(subject: str, body: str) -> Optional[str]:
    """Version habillée du corps, ou None si l'établissement n'en veut pas.

    La charte vit dans les paramètres de personnalisation, donc en base : cette
    fonction ouvre sa propre connexion parce que `send_email` est appelé depuis
    des contextes qui n'en ont pas (ordonnanceur, service de sécurité). Le coût
    est amorti par le cache de `courriel_html`. Toute erreur ramène à None, et
    le message part en texte simple : l'habillage ne doit jamais bloquer un
    rappel de retard.
    """
    try:
        from services import courriel_html as habillage
        charte = habillage.charte_en_cache()
        if charte is None:
            conn = get_db_conn()
            try:
                charte = habillage.charte_courante(conn)
            finally:
                conn.close()
        if not charte.get("actif"):
            return None
        return habillage.habiller(subject, body, charte)
    except Exception:
        return None


def envoi_en_essai(conn=None) -> bool:
    """Vrai quand aucun message ne doit quitter l'instance : banc, recette, formation.

    Le connecteur « journal » garde chaque message dans la boîte d'essai, lisible à l'écran.
    La variable d'environnement l'impose quelle que soit la configuration en base.
    """
    if os.getenv("QSIGB_ENVOI_ESSAI", "") in ("1", "true"):
        return True
    return _config_smtp(conn).get("connecteur") == "journal"


def _config_smtp(conn=None) -> dict:
    """Configuration du connecteur de courriel. L'absence de ligne ramène à l'environnement."""
    propre = conn is None
    try:
        conn = conn or get_db_conn()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM notification_smtp_config ORDER BY id LIMIT 1")
        ligne = cur.fetchone() or {}
        cur.close()
        return ligne
    except Exception:
        return {}
    finally:
        if propre and conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _journal_essai(canal, destinataire, expediteur, sujet, corps, pieces=0):
    """Garde le message dans la boîte d'essai. Rend None, ou le motif d'échec."""
    conn = None
    try:
        conn = get_db_conn()
        cur = conn.cursor()
        cur.execute("INSERT INTO envoi_boite_essai (canal, destinataire, expediteur, sujet, corps, pieces) "
                    "VALUES (%s,%s,%s,%s,%s,%s)",
                    (canal, destinataire, expediteur, (sujet or "")[:255], corps, pieces))
        conn.commit()
        cur.close()
        return None
    except Exception as e:
        return str(e)
    finally:
        if conn is not None:
            conn.close()


def send_email(to_email: str, subject: str, body: str, attachments: Optional[list] = None,
               habiller: bool = True, html: Optional[str] = None, inline: Optional[list] = None,
               expediteur: Optional[str] = None) -> Optional[str]:
    """Envoie un courriel par le connecteur configuré. Rend None, ou le motif d'échec.

    attachments : liste de (nom de fichier, octets, type MIME). inline : liste de
    (identifiant, octets, type MIME) pour les images citées par `cid:` dans `html`.
    `html` remplace l'habillage automatique. Le corps en texte part toujours dans le
    même message, si bien qu'un client qui n'affiche que le texte reçoit le contenu.
    `habiller=False` sert aux messages techniques, qui n'ont rien à faire dans une charte.
    """
    config = _config_smtp()
    smtp_host = config.get("hote") or os.getenv("SMTP_HOST", "")
    smtp_port = int(config.get("port") or os.getenv("SMTP_PORT", "587"))
    smtp_user = config.get("identifiant") or os.getenv("SMTP_USER", "")
    smtp_pass = _dec(config["secret"]) if config.get("secret") else os.getenv("SMTP_PASS", "")
    smtp_from = expediteur or config.get("expediteur") or os.getenv("SMTP_FROM", smtp_user)
    if os.getenv("QSIGB_ENVOI_ESSAI", "") in ("1", "true") or config.get("connecteur") == "journal":
        return _journal_essai("email", to_email, smtp_from, subject, html or body, len(attachments or []))
    if not smtp_host:
        return "SMTP non configuré"
    try:
        html_body = html or (corps_html(subject, body) if habiller else None)
        msg = MIMEMultipart("mixed") if (attachments or inline) else MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = smtp_from
        msg["To"]      = to_email
        if (attachments or inline) and html_body:
            # Avec pièces jointes, les deux versions du corps sont regroupées
            # dans une partie « alternative » propre, sinon le client afficherait
            # le texte et le HTML l'un après l'autre.
            alternative = MIMEMultipart("alternative")
            alternative.attach(MIMEText(body, "plain", "utf-8"))
            alternative.attach(MIMEText(html_body, "html", "utf-8"))
            msg.attach(alternative)
        else:
            msg.attach(MIMEText(body, "plain", "utf-8"))
            if html_body:
                msg.attach(MIMEText(html_body, "html", "utf-8"))
        from email.mime.base import MIMEBase
        from email import encoders
        for att in (attachments or []):
            fname, content, mime = att
            maintype, _, subtype = (mime or "application/octet-stream").partition("/")
            part = MIMEBase(maintype or "application", subtype or "octet-stream")
            part.set_payload(content)
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", "attachment", filename=fname)
            msg.attach(part)
        for identifiant, content, mime in (inline or []):
            maintype, _, subtype = (mime or "image/png").partition("/")
            part = MIMEBase(maintype, subtype)
            part.set_payload(content)
            encoders.encode_base64(part)
            part.add_header("Content-ID", f"<{identifiant}>")
            part.add_header("Content-Disposition", "inline", filename=identifiant)
            msg.attach(part)
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as s:
            s.ehlo()
            if smtp_port != 465:
                s.starttls()
            if smtp_user:
                s.login(smtp_user, smtp_pass)
            s.sendmail(smtp_from, [a.strip() for a in to_email.split(",") if a.strip()], msg.as_string())
        return None
    except Exception as e:
        return str(e)


def _ovh_signature(app_secret, consumer_key, method, url, body, ts):
    raw = "+".join([app_secret, consumer_key, method.upper(), url, body, str(ts)])
    # SHA-1 imposé par le protocole de signature de l'API OVH (format "$1$" + sha1).
    # Ce n'est pas un usage cryptographique sensible de notre fait.
    return "$1$" + hashlib.sha1(raw.encode()).hexdigest()  # nosec B324


def send_sms(telephone: str, message: str, sms_cfg: dict) -> Optional[str]:
    # Le connecteur « journal » et le mode d'essai précèdent l'interrupteur : ils ne quittent pas l'instance.
    if os.getenv("QSIGB_ENVOI_ESSAI", "") in ("1", "true") or (sms_cfg or {}).get("fournisseur") == "journal":
        return _journal_essai("sms", telephone, (sms_cfg or {}).get("ovh_expediteur"), None, message)
    if not sms_cfg or not sms_cfg.get("actif"):
        return "SMS non activé"
    try:
        if sms_cfg.get("fournisseur") == "ovh":
            app_key = sms_cfg["ovh_app_key"]
            app_secret = sms_cfg["ovh_app_secret"]
            consumer_key = sms_cfg["ovh_consumer_key"]
            service = sms_cfg["ovh_service_sms"]
            expediteur = sms_cfg.get("ovh_expediteur", "Biblio")
            ts = int(time.time())
            url = f"https://eu.api.ovh.com/1.0/sms/{service}/jobs"
            payload = json.dumps({"message": message, "receivers": [telephone],
                                  "sender": expediteur, "senderForResponse": False,
                                  "noStopClause": False})
            sig = _ovh_signature(app_secret, consumer_key, "POST", url, payload, ts)
            headers = {
                "X-Ovh-Application": app_key, "X-Ovh-Timestamp": str(ts),
                "X-Ovh-Signature": sig, "X-Ovh-Consumer": consumer_key,
                "Content-Type": "application/json",
            }
            r = httpx.post(url, content=payload, headers=headers, timeout=10)
            r.raise_for_status()
        elif sms_cfg.get("fournisseur") == "custom":
            url = sms_cfg["custom_url"]
            method = sms_cfg.get("custom_method", "POST").upper()
            # La page d'administration enregistre les en-têtes en JSON : httpx
            # attend un dictionnaire, et la chaîne brute faisait échouer l'envoi.
            headers = sms_cfg.get("custom_headers") or {}
            if isinstance(headers, str):
                try:
                    headers = json.loads(headers) or {}
                except ValueError:
                    return "En-têtes de la passerelle SMS illisibles (JSON attendu)"
            if not isinstance(headers, dict):
                headers = {}
            headers = {str(k): str(v) for k, v in headers.items()}
            body_tpl = sms_cfg.get("custom_body_template", '{"to":"{{telephone}}","text":"{{message}}"}')
            body = body_tpl.replace("{{telephone}}", telephone).replace("{{message}}", message)
            # Passerelle réglée à l'écran : jamais vers une machine interne.
            from services import sortie_http
            r = sortie_http.demander(method, url, schemas=("http", "https"), delai=10, plafond=1024 * 1024,
                                     redirections=0, contenu=body.encode(), entetes=headers)
            if r.statut >= 400:
                return f"La passerelle SMS répond {r.statut}"
        else:
            return f"Fournisseur SMS inconnu"
        return None
    except Exception as e:
        return str(e)


def _latin1(texte) -> str:
    """Les polices intégrées du PDF ne couvrent que le latin-1 : on remplace la typographie étendue."""
    remplacements = {"\u2014": "-", "\u2013": "-", "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"',
                     "\u2026": "...", "\u0153": "oe", "\u0152": "OE", "\u20ac": "EUR", "\u202f": " ", "\u00a0": " "}
    sortie = str(texte or "")
    for origine, cible in remplacements.items():
        sortie = sortie.replace(origine, cible)
    return sortie.encode("latin-1", "replace").decode("latin-1")


def _page_lettre(pdf, body_text: str, usager: dict, mise_en_page: Optional[dict] = None):
    from fpdf import FPDF  # noqa: F401
    reglage = mise_en_page or {}
    police = reglage.get("police") or "Helvetica"
    taille = int(reglage.get("taille") or 11)
    nom_bib = reglage.get("entete") or os.getenv("NOM_BIBLIOTHEQUE", "La bibliothèque")
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.set_margins(25, 25, 25)
    pdf.set_x(25)
    pdf.set_font(police, "B", taille)
    pdf.cell(0, 8, _latin1(nom_bib), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    pdf.set_font(police, "", max(taille - 1, 8))
    lines = [
        f"{usager.get('prenom') or ''} {usager.get('nom') or ''}",
        usager.get("adresse") or "",
        f"{usager.get('code_postal') or ''} {usager.get('ville') or ''}".strip(),
    ]
    for line in lines:
        if line.strip():
            pdf.cell(0, 6, _latin1(line), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)
    pdf.set_font(police, "", taille)
    for line in body_text.splitlines():
        pdf.multi_cell(0, 6, _latin1(line), new_x="LMARGIN", new_y="NEXT")


def generate_pdf(body_text: str, usager: dict, mise_en_page: Optional[dict] = None) -> bytes:
    from fpdf import FPDF
    pdf = FPDF()
    _page_lettre(pdf, body_text, usager, mise_en_page)
    return bytes(pdf.output())


def planche_courriers(lignes: list, mise_en_page: Optional[dict] = None) -> bytes:
    """Un seul PDF, une lettre par page : l'agent imprime la pile d'un geste."""
    from fpdf import FPDF
    pdf = FPDF()
    for ligne in lignes:
        nom = (ligne.get("destinataire_nom") or "").strip()
        _page_lettre(pdf, ligne["corps"], {"nom": nom, "adresse": ligne.get("adresse"),
                                            "code_postal": ligne.get("code_postal"), "ville": ligne.get("ville")},
                     mise_en_page)
    return bytes(pdf.output())


def send_laposte(pdf_bytes: bytes, usager: dict, courrier_cfg: dict) -> Optional[str]:
    api_key = courrier_cfg.get("laposte_api_key", "")
    mode = courrier_cfg.get("laposte_mode", "NORMAL")
    if not api_key:
        return "Clé API La Poste manquante"
    try:
        import base64
        payload = {
            "sender": {"address": {"line1": os.getenv("NOM_BIBLIOTHEQUE","Bibliothèque")}},
            "recipient": {"address": {
                "line1": f"{usager.get('prenom','')} {usager.get('nom','')}",
                "line2": usager.get("adresse",""),
                "city": usager.get("ville",""),
                "zipCode": usager.get("code_postal",""),
                "countryCode": "FR",
            }},
            "letter": {
                "content": base64.b64encode(pdf_bytes).decode(),
                "paperFormat": "A4", "printingColor": "MONOCHROME", "mailType": mode,
            }
        }
        r = httpx.post(
            "https://api.laposte.fr/media/v1/media",
            json=payload,
            headers={"X-Okapi-Key": api_key, "Content-Type": "application/json"},
            timeout=30,
        )
        r.raise_for_status()
        return None
    except Exception as e:
        return str(e)


def _log(conn, type_, canal, niveau, usager_id, statut, destinataire, pret_id=None, erreur=None,
         site_id=None, destinataire_id=None, sujet=None, campagne_id=None):
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO notification_log
            (type, canal, niveau, usager_id, pret_id, statut, destinataire, message_erreur,
             site_id, destinataire_id, sujet, campagne_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (type_, canal, niveau, usager_id, pret_id, statut, destinataire, erreur,
          site_id, destinataire_id, (sujet or "")[:255] or None, campagne_id))
    conn.commit()
    cur.close()


def _deja_envoye(conn, type_, canal, niveau, usager_id, pret_id=None, depuis=None, simulate=False,
                 destinataire_id=None) -> bool:
    """Dit si ce message est déjà parti depuis la date donnée, aujourd'hui par défaut.

    Une simulation ne compte que pour une autre simulation : elle n'empêche jamais
    l'envoi réel. Un envoi en erreur ne compte pas et sera retenté.
    """
    etats = ("envoye", "simule", "a_imprimer", "non_distribue") if simulate else ("envoye", "a_imprimer", "non_distribue")
    marques = ",".join(["%s"] * len(etats))
    cible = "pret_id=%s" if pret_id else "pret_id IS NULL"
    params = [type_, canal, niveau, usager_id] + ([pret_id] if pret_id else []) + list(etats)
    borne = "CURDATE()"
    if depuis:
        borne = "%s"
        params.append(depuis)
    filtre_dest = ""
    if destinataire_id:
        filtre_dest = " AND (destinataire_id=%s OR destinataire_id IS NULL)"
        params.append(destinataire_id)
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) FROM notification_log "
        f"WHERE type=%s AND canal=%s AND niveau=%s AND usager_id=%s AND {cible} "
        f"AND statut IN ({marques}) AND DATE(date_envoi)>={borne}{filtre_dest}", params)
    n = cur.fetchone()[0]; cur.close()
    return n > 0


def _already_sent_period(conn, type_, usager_id, jours=30) -> bool:
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*) FROM notification_log
        WHERE type=%s AND usager_id=%s AND statut IN ('envoye','simule','a_imprimer')
          AND date_envoi >= DATE_SUB(NOW(), INTERVAL %s DAY)
    """, (type_, usager_id, jours))
    n = cur.fetchone()[0]; cur.close()
    return n > 0


def _get_config(conn, type_):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM notification_config WHERE type=%s", (type_,))
    row = cur.fetchone(); cur.close()
    if row and isinstance(row.get("niveaux_relance"), str):
        row["niveaux_relance"] = json.loads(row["niveaux_relance"])
    return row


def _get_template(conn, type_, canal, niveau):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT * FROM notification_templates
        WHERE type=%s AND canal=%s AND niveau=%s AND actif=1
    """, (type_, canal, niveau))
    row = cur.fetchone(); cur.close()
    return row


def _get_sms_config(conn):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM notification_sms_config ORDER BY id LIMIT 1")
    row = cur.fetchone() or {}; cur.close()
    # Secrets chiffrés au repos : on les déchiffre pour l'usage (envoi).
    for f in ("ovh_app_secret", "ovh_consumer_key"):
        if row.get(f):
            row[f] = _dec(row[f])
    return row


def _get_courrier_config(conn):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM notification_courrier_config ORDER BY id LIMIT 1")
    row = cur.fetchone() or {}; cur.close()
    if row.get("laposte_api_key"):
        row["laposte_api_key"] = _dec(row["laposte_api_key"])
    return row


def _ctx_base(usager, nom_bib):
    return {"prenom": usager.get("prenom",""), "nom": usager.get("nom",""),
            "nom_bibliotheque": nom_bib,
            "email": usager.get("email",""), "telephone": usager.get("telephone","")}


def _reglage(conn, cle, defaut=""):
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    cur.close()
    return ligne[0] if ligne and ligne[0] not in (None, "") else defaut


def _vrai(valeur) -> bool:
    return str(valeur).strip().lower() in ("1", "true", "oui")


def _nom_etablissement(conn) -> str:
    return _reglage(conn, "nom_bibliotheque", "") or os.getenv("NOM_BIBLIOTHEQUE", "la bibliothèque")


def _lettre_au_modele(conn, type_notification, site_id, corps, nom, usager) -> bytes:
    """Le courrier confié à La Poste porte la même mise en forme que la lettre imprimée."""
    from services import documents_gestion as documents
    cur = conn.cursor()
    modele = documents.lire_modele(cur, documents.type_de_lettre(type_notification), site_id)
    cur.close()
    ligne = {"destinataire_nom": nom, "adresse": usager.get("adresse"), "code_postal": usager.get("code_postal"),
             "ville": usager.get("ville"), "corps": corps}
    return documents.lettres([ligne], modele, "pdf", _nom_etablissement(conn))


def mise_en_page_courrier(conn) -> dict:
    return {"police": _reglage(conn, "courrier_police", "Helvetica"),
            "taille": _reglage(conn, "courrier_taille", "11"),
            "entete": _reglage(conn, "courrier_entete", "") or _nom_etablissement(conn)}


# ── Destinataires : préférences, responsables, famille ───────────────────────

def _fiche(conn, usager_id) -> Optional[dict]:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM usagers WHERE id=%s", (usager_id,))
    ligne = cur.fetchone()
    cur.close()
    return ligne


def _est_mineur(conn, usager) -> bool:
    naissance = usager.get("date_naissance")
    if not naissance:
        return False
    from datetime import date
    majorite = int(_reglage(conn, "age_majorite", "18") or 18)
    jour = date.today()
    age = jour.year - naissance.year - ((jour.month, jour.day) < (naissance.month, naissance.day))
    return age < majorite


def destinataires_de(conn, usager: dict) -> list:
    """À qui écrire pour ce lecteur : lui-même, ou ses responsables s'il est mineur ou protégé.

    Une famille recomposée déclare plusieurs responsables : chacun reçoit l'avis. Sans
    responsable déclaré, le compte maître tient ce rôle pour un mineur. Faute de quoi, le
    lecteur reste son propre destinataire : le silence coûterait plus cher qu'un avis mal adressé.
    """
    if not (usager.get("sous_tutelle") or _est_mineur(conn, usager)):
        return [usager]
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT u.* FROM usager_responsables r JOIN usagers u ON u.id=r.responsable_id "
                "WHERE r.usager_id=%s AND r.destinataire_avis=1 AND u.actif=1 ORDER BY r.id", (usager["id"],))
    responsables = cur.fetchall()
    cur.close()
    if responsables:
        return responsables
    if usager.get("compte_maitre_id"):
        maitre = _fiche(conn, usager["compte_maitre_id"])
        if maitre and maitre.get("actif"):
            return [maitre]
    return [usager]


def canaux_retenus(cfg: dict, usager: dict, niveau_def: Optional[dict] = None) -> dict:
    """Canaux par lesquels joindre ce destinataire, selon le réglage et ses préférences.

    Rend {"email": bool, "sms": bool, "papier": bool, "motif": texte}. Un niveau de rappel
    peut fixer ses propres canaux. Le courrier prend le relais quand le courriel était
    demandé mais qu'aucune adresse valable n'existe : c'est l'ordre attendu d'un rappel.
    """
    source = (niveau_def or {}).get("canaux") or {}
    voulu = {c: bool(source[c]) if c in source else bool(cfg.get(f"canal_{c}")) for c in ("email", "sms", "papier")}
    joignable_mail = bool(usager.get("email")) and usager.get("accept_mail", 1) in (1, True) and not usager.get("courriel_invalide_le")
    joignable_sms = bool(usager.get("telephone")) and usager.get("accept_sms", 1) in (1, True)
    accepte_courrier = usager.get("accept_courrier", 1) in (1, True)
    a_une_adresse = bool(usager.get("adresse"))
    retenus = {"email": voulu["email"] and joignable_mail, "sms": voulu["sms"] and joignable_sms,
               "papier": voulu["papier"] and accepte_courrier, "motif": None}
    if voulu["email"] and not retenus["email"] and cfg.get("bascule_courrier", 1) and a_une_adresse and accepte_courrier:
        retenus["papier"] = True
        retenus["motif"] = "Courrier à la place du courriel"
    return retenus


def _config_du_site(conn, cfg: dict, type_: str, site_id) -> dict:
    """En gestion par bibliothèque, le réglage du site l'emporte sur le réglage du réseau."""
    if not site_id or _reglage(conn, "rappels_gestion", "centralisee") != "par_site":
        return cfg
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM notification_config_site WHERE site_id=%s AND type=%s", (site_id, type_))
    propre = cur.fetchone()
    cur.close()
    if not propre:
        return cfg
    fusion = {**cfg, **{k: v for k, v in propre.items() if v is not None}}
    if isinstance(fusion.get("niveaux_relance"), str):
        fusion["niveaux_relance"] = json.loads(fusion["niveaux_relance"])
    return fusion


def _expediteur(cfg: dict) -> Optional[str]:
    courriel = cfg.get("expediteur_courriel")
    if not courriel:
        return None
    return f'{cfg.get("expediteur_nom")} <{courriel}>' if cfg.get("expediteur_nom") else courriel


def _gabarit_canal(conn, type_, canal, niveau):
    return _get_template(conn, type_, canal, niveau) or _get_template(conn, type_, canal, 1)


def _canaux_refuses(conn, usager_id, type_) -> set:
    """Canaux que le lecteur a coupés pour ce type d'alerte."""
    cur = conn.cursor()
    cur.execute("SELECT canal FROM usager_alertes_reglage WHERE usager_id=%s AND type_alerte=%s AND actif=0",
                (usager_id, type_))
    refus = {r[0] for r in cur.fetchall()}
    cur.close()
    return refus


def _envoyer_push(conn, type_, niveau, usager_id, subject, body, pret_id, simulate):
    """Notification sur les appareils où le lecteur s'est abonné ; rien s'il n'en a aucun."""
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM usager_push_abonnements WHERE usager_id=%s", (usager_id,))
    nombre = cur.fetchone()[0]
    cur.close()
    if not nombre:
        return
    if simulate:
        _log(conn, type_, "push", niveau, usager_id, "simule", f"{nombre} appareil(s)", pret_id, None)
        return
    from services import web_push
    bilan = web_push.envoyer(conn, usager_id, subject, (body or "")[:180])
    erreur = None if bilan["envoyes"] else f"{bilan['echecs']} échec(s)"
    _log(conn, type_, "push", niveau, usager_id, "erreur" if erreur else "envoye",
         f"{bilan['envoyes']} appareil(s)", pret_id, erreur)


def _dispatch(conn, type_, niveau, cfg, usager, subject, body, pret_id=None, simulate=False, depuis=None,
              lecteurs=None, site_id=None, ctx=None, niveau_def=None):
    """Adresse un message à un destinataire par les canaux que son profil permet.

    `lecteurs` nomme les comptes concernés quand le destinataire écrit pour eux (responsable,
    famille) : le journal garde une ligne par lecteur et l'anti-doublon regarde chacun d'eux.
    Rend le nombre de canaux réellement employés.
    """
    sms_cfg = _get_sms_config(conn)
    courrier_cfg = _get_courrier_config(conn)
    dest_id = usager["id"]
    concernes = lecteurs or [dest_id]
    contexte = ctx or _ctx_base(usager, _nom_etablissement(conn))
    retenus = canaux_retenus(cfg, usager, niveau_def)
    statut_ok = lambda err, normal="envoye": "simule" if simulate else ("erreur" if err else normal)

    # Le lecteur règle lui-même ses alertes depuis son compte, canal par canal.
    refus = _canaux_refuses(conn, dest_id, type_)
    for canal in refus:
        if canal in retenus:
            retenus[canal] = False

    def nouveau(canal):
        return any(not _deja_envoye(conn, type_, canal, niveau, l, pret_id, depuis, simulate, destinataire_id=dest_id)
                   for l in concernes)

    def tracer(canal, statut, destinataire, err=None):
        for lecteur in concernes:
            _log(conn, type_, canal, niveau, lecteur, statut, destinataire, pret_id, err,
                 site_id=site_id, destinataire_id=dest_id, sujet=subject)

    if "push" not in refus and nouveau("push"):
        _envoyer_push(conn, type_, niveau, dest_id, subject, body, pret_id, simulate)

    employes = 0
    if retenus["email"] and nouveau("email"):
        err = None if simulate else send_email(usager["email"], subject, body, expediteur=_expediteur(cfg))
        tracer("email", statut_ok(err), usager["email"], err)
        employes += 1

    if retenus["sms"] and nouveau("sms"):
        tpl = _gabarit_canal(conn, type_, "sms", niveau)
        if tpl:
            sms_body = render(tpl["corps"], contexte)
            err = None if simulate else send_sms(usager["telephone"], sms_body, sms_cfg)
            tracer("sms", statut_ok(err), usager["telephone"], err)
            employes += 1

    if retenus["papier"] and nouveau("papier"):
        tpl = _gabarit_canal(conn, type_, "papier", niveau)
        corps = render(tpl["corps"], contexte) if tpl else body
        nom = f"{usager.get('prenom') or ''} {usager.get('nom') or ''}".strip()
        err, statut = None, "simule"
        if not simulate:
            if courrier_cfg.get("fournisseur", "manuel") == "manuel" or envoi_en_essai(conn):
                # Le courrier manuel attend l'impression : il reste à l'écran jusqu'à ce qu'on le sorte.
                cur = conn.cursor()
                cur.execute("INSERT INTO notification_courriers (type, niveau, usager_id, site_id, destinataire_nom, "
                            "adresse, code_postal, ville, corps) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                            (type_, niveau, dest_id, site_id, nom, usager.get("adresse"), usager.get("code_postal"),
                             usager.get("ville"), corps))
                conn.commit()
                cur.close()
                statut = "a_imprimer"
            else:
                err = send_laposte(_lettre_au_modele(conn, type_, site_id, corps, nom, usager), usager, courrier_cfg)
                statut = "erreur" if err else "envoye"
        tracer("papier", statut, nom, err)
        employes += 1

    if not employes and not any(retenus[c] for c in ("email", "sms", "papier")):
        # Personne n'a été joint : l'agent doit le lire au journal, une fois par échéance.
        if not simulate and not _deja_ecarte(conn, type_, niveau, concernes[0], pret_id, depuis):
            tracer("email", "ecarte", usager.get("email") or "", "Aucun canal permis par la fiche du lecteur")
    return employes


def _deja_ecarte(conn, type_, niveau, usager_id, pret_id, depuis):
    cur = conn.cursor()
    cible = "pret_id=%s" if pret_id else "pret_id IS NULL"
    valeurs = [type_, niveau, usager_id] + ([pret_id] if pret_id else [])
    borne = "CURDATE()"
    if depuis:
        borne = "%s"
        valeurs.append(depuis)
    cur.execute(f"SELECT COUNT(*) FROM notification_log WHERE type=%s AND niveau=%s AND usager_id=%s AND {cible} "
                f"AND statut='ecarte' AND DATE(date_envoi)>={borne}", valeurs)
    n = cur.fetchone()[0]
    cur.close()
    return n > 0


# ── Rappels de retard ────────────────────────────────────────────────────────

_SELECT_PRETS = """
    SELECT p.id AS pret_id, p.usager_id, p.exemplaire_id, p.date_retour_prevue,
           DATEDIFF(CURDATE(), p.date_retour_prevue) AS jours_retard,
           e.type_doc, e.localisation, e.cote, e.site_id AS site_exemplaire,
           s.nom AS site_nom, u.site_id AS site_lecteur,
           n_sz.valeur AS titre, a_sz.valeur AS auteur,
           u.nom AS lecteur_nom, u.prenom AS lecteur_prenom
    FROM prets p
    JOIN usagers u ON p.usager_id = u.id
    JOIN exemplaires e ON p.exemplaire_id = e.id
    LEFT JOIN sites s ON e.site_id = s.id
    LEFT JOIN zones z ON (z.notice_id = e.notice_id AND z.code = '200')
    LEFT JOIN sous_zones n_sz ON (n_sz.zone_id = z.id AND n_sz.code = 'a')
    LEFT JOIN sous_zones a_sz ON (a_sz.zone_id = z.id AND a_sz.code = 'f')
"""


def _ligne_document(p: dict, avec_lecteur: bool = False) -> str:
    titre = p.get("titre") or "Document"
    ligne = f"  - {titre}"
    if p.get("auteur"):
        ligne += f" / {p['auteur']}"
    if p.get("type_doc"):
        ligne += f" [{p['type_doc']}]"
    if p.get("localisation"):
        ligne += f" : {p['localisation']}"
    if p.get("site_nom") and p.get("site_nom") != p.get("localisation"):
        ligne += f" ({p['site_nom']})"
    jours = p.get("jours_retard") or 0
    if jours > 0:
        ligne += f" · retard : {jours} j, prévu le {p['date_retour_prevue']}"
    else:
        ligne += f" · à rendre le {p['date_retour_prevue']}"
    if avec_lecteur:
        ligne += f" · emprunté par {(p.get('lecteur_prenom') or '')} {(p.get('lecteur_nom') or '')}".rstrip()
    return ligne


def _portee(site_id, usager_ids) -> tuple:
    """Clause qui borne un traitement à une bibliothèque ou à des lecteurs."""
    filtres, valeurs = [], []
    if site_id:
        filtres.append("u.site_id=%s")
        valeurs.append(site_id)
    if usager_ids:
        filtres.append("p.usager_id IN (" + ",".join(["%s"] * len(usager_ids)) + ")")
        valeurs.extend(usager_ids)
    return ("".join(f" AND {f}" for f in filtres), valeurs)


def plan_retards(conn, site_id=None, usager_ids=None) -> list:
    """Calcule les rappels à faire, sans rien envoyer : destinataire, lecteurs, niveau, documents.

    Le plan vaut pour l'envoi direct et pour la sélection par un agent : ce qu'on lui
    présente est exactement ce qui partira.
    """
    cfg_reseau = _get_config(conn, "retard") or {}
    clause, valeurs = _portee(site_id, usager_ids)
    cur = conn.cursor(dictionary=True)
    cur.execute(_SELECT_PRETS + " WHERE p.statut='en_cours' AND p.date_retour_prevue < CURDATE() AND u.actif=1"
                + clause + " ORDER BY p.usager_id, jours_retard DESC", valeurs)
    prets = cur.fetchall()
    cur.close()
    regrouper = _vrai(_reglage(conn, "rappels_regroupement_famille", "false"))

    par_lecteur = {}
    for p in prets:
        par_lecteur.setdefault(p["usager_id"], []).append(p)

    envois = {}
    for lecteur_id, prets_l in par_lecteur.items():
        lecteur = _fiche(conn, lecteur_id)
        if not lecteur:
            continue
        cfg = _config_du_site(conn, cfg_reseau, "retard", lecteur.get("site_id"))
        if not cfg.get("actif"):
            continue
        niveaux = cfg.get("niveaux_relance") or [{"jours": 7, "niveau": 1}, {"jours": 14, "niveau": 2}]
        retard_max = max(p["jours_retard"] for p in prets_l)
        niveau_def = None
        for nv in sorted(niveaux, key=lambda x: x["jours"], reverse=True):
            if retard_max >= nv["jours"]:
                niveau_def = nv
                break
        if not niveau_def:
            continue
        destinataires = destinataires_de(conn, lecteur)
        if regrouper and destinataires == [lecteur] and lecteur.get("compte_maitre_id"):
            maitre = _fiche(conn, lecteur["compte_maitre_id"])
            if maitre and maitre.get("actif"):
                destinataires = [maitre]
        for dest in destinataires:
            cle = (dest["id"],) if regrouper else (dest["id"], lecteur_id)
            envoi = envois.setdefault(cle, {"destinataire": dest, "lecteurs": [], "prets": [], "cfg": cfg,
                                            "niveau_def": niveau_def, "site_id": lecteur.get("site_id")})
            envoi["lecteurs"].append(lecteur_id)
            envoi["prets"].extend(prets_l)
            if niveau_def["niveau"] > envoi["niveau_def"]["niveau"]:
                envoi["niveau_def"] = niveau_def
    return list(envois.values())


def _est_dernier_niveau(cfg: dict, niveau_def: dict) -> bool:
    if niveau_def.get("dernier"):
        return True
    niveaux = cfg.get("niveaux_relance") or []
    declare = any(n.get("dernier") for n in niveaux)
    return not declare and bool(niveaux) and niveau_def["niveau"] == max(n["niveau"] for n in niveaux)


def _noter_dernier_rappel(conn, envoi: dict) -> None:
    """Un dernier rappel suit ses documents : liste à éditer, plus de réservation, suggestion d'achat."""
    bloquer = _vrai(_reglage(conn, "dernier_rappel_non_reservable", "true"))
    cur = conn.cursor()
    for p in envoi["prets"]:
        cur.execute("SELECT reservable FROM exemplaires WHERE id=%s", (p["exemplaire_id"],))
        ligne = cur.fetchone()
        cur.execute("INSERT IGNORE INTO rappels_derniers (pret_id, exemplaire_id, usager_id, site_id, date_rappel, reservable_avant) "
                    "VALUES (%s,%s,%s,%s,CURDATE(),%s)",
                    (p["pret_id"], p["exemplaire_id"], p["usager_id"], p.get("site_exemplaire"), ligne[0] if ligne else None))
        if cur.rowcount and bloquer:
            cur.execute("UPDATE exemplaires SET reservable=0 WHERE id=%s", (p["exemplaire_id"],))
    conn.commit()
    cur.close()


def clore_dernier_rappel(conn, pret_id) -> None:
    """Le document est revenu : il redevient réservable comme il l'était."""
    cur = conn.cursor()
    cur.execute("SELECT id, exemplaire_id, reservable_avant FROM rappels_derniers WHERE pret_id=%s AND statut='ouvert'", (pret_id,))
    ligne = cur.fetchone()
    if ligne:
        cur.execute("UPDATE rappels_derniers SET statut='rendu' WHERE id=%s", (ligne[0],))
        if ligne[2] is not None:
            cur.execute("UPDATE exemplaires SET reservable=%s WHERE id=%s", (ligne[2], ligne[1]))
        conn.commit()
    cur.close()


def traiter_derniers_rappels(conn=None) -> dict:
    """Propose à l'achat les documents restés sans retour après le délai réglé."""
    propre = conn is None
    conn = conn or get_db_conn()
    jours = int(_reglage(conn, "dernier_rappel_suggestion_jours", "0") or 0)
    crees = 0
    if jours > 0:
        cur = conn.cursor(dictionary=True)
        cur.execute("""
            SELECT d.id, e.notice_id,
                   (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                    WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre,
                   (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                    WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='f' LIMIT 1) AS auteur
            FROM rappels_derniers d JOIN exemplaires e ON e.id=d.exemplaire_id
            WHERE d.statut='ouvert' AND d.suggestion_id IS NULL
              AND d.date_rappel <= DATE_SUB(CURDATE(), INTERVAL %s DAY)
        """, (jours,))
        lignes = cur.fetchall()
        for ligne in lignes:
            cur.execute("INSERT INTO acq_suggestions (titre, auteur, notes, agent_login, origine) VALUES (%s,%s,%s,%s,%s)",
                        (ligne["titre"] or "Document sans titre", ligne["auteur"] or "",
                         f"Document non rendu après un dernier rappel (notice {ligne['notice_id']}).",
                         "rappel automatique", "dernier_rappel"))
            cur.execute("UPDATE rappels_derniers SET suggestion_id=%s WHERE id=%s", (cur.lastrowid, ligne["id"]))
            crees += 1
        conn.commit()
        cur.close()
    if propre:
        conn.close()
    return {"suggestions": crees}


def envoyer_envoi(conn, envoi: dict, simulate=False) -> int:
    """Rédige et adresse un rappel du plan. Rend le nombre de canaux employés."""
    dest, niveau_def, cfg = envoi["destinataire"], envoi["niveau_def"], envoi["cfg"]
    niveau = niveau_def["niveau"]
    tpl = _get_template(conn, "retard", "email", niveau)
    if not tpl:
        return 0
    plusieurs = len(set(envoi["lecteurs"])) > 1 or envoi["lecteurs"] != [dest["id"]]
    nom_bib = cfg.get("expediteur_nom") or _nom_etablissement(conn)
    ctx = {**_ctx_base(dest, nom_bib),
           "liste_documents": "\n".join(_ligne_document(p, plusieurs) for p in envoi["prets"]),
           "nb_documents": len(envoi["prets"]),
           "montant_penalites": _penalites(conn, envoi["lecteurs"])}
    body = render(tpl["corps"], ctx)
    subject = render(tpl.get("sujet") or "Documents en retard", ctx)
    # Un niveau de rappel part une fois ; un nouveau retard le fait repartir.
    depuis = max(p["date_retour_prevue"] for p in envoi["prets"])
    employes = _dispatch(conn, "retard", niveau, cfg, dest, subject, body, simulate=simulate, depuis=depuis,
                         lecteurs=sorted(set(envoi["lecteurs"])), site_id=envoi.get("site_id"), ctx=ctx,
                         niveau_def=niveau_def)
    if employes and not simulate and _est_dernier_niveau(cfg, niveau_def):
        _noter_dernier_rappel(conn, envoi)
    return employes


def _penalites(conn, lecteurs) -> str:
    """Pénalités de retard dues par les lecteurs, pour le texte des rappels."""
    marques = ",".join(["%s"] * len(lecteurs))
    cur = conn.cursor()
    cur.execute(f"SELECT COALESCE(SUM(montant),0) FROM amendes WHERE usager_id IN ({marques}) AND statut='en_cours'", list(lecteurs))
    total = float(cur.fetchone()[0] or 0)
    cur.close()
    return f"{total:.2f} €".replace(".", ",") if total else "aucune"


def preparer_tournee(conn, site_id=None, origine="agent", cree_par=None, usager_ids=None) -> dict:
    """Fige le plan du jour pour qu'un agent choisisse les relances à envoyer."""
    plan = [e for e in plan_retards(conn, site_id, usager_ids)]
    cur = conn.cursor()
    cur.execute("INSERT INTO rappels_tournees (site_id, origine, cree_par) VALUES (%s,%s,%s)", (site_id, origine, cree_par))
    tournee = cur.lastrowid
    for envoi in plan:
        cur.execute("INSERT INTO rappels_tournee_lignes (tournee_id, destinataire_id, lecteurs, prets, niveau, site_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s)",
                    (tournee, envoi["destinataire"]["id"], json.dumps(sorted(set(envoi["lecteurs"]))),
                     json.dumps([p["pret_id"] for p in envoi["prets"]]), envoi["niveau_def"]["niveau"], envoi.get("site_id")))
    conn.commit()
    cur.close()
    return {"id": tournee, "lignes": len(plan)}


def envoyer_tournee(conn, tournee_id: int) -> dict:
    """Envoie les lignes retenues et écarte les autres : elles reviendront à la prochaine tournée."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM rappels_tournee_lignes WHERE tournee_id=%s AND statut='attente'", (tournee_id,))
    lignes = cur.fetchall()
    cur.close()
    envoyes, ecartes = 0, 0
    for ligne in lignes:
        statut = "ecartee"
        if ligne["retenue"]:
            lecteurs = json.loads(ligne["lecteurs"])
            pret_ids = json.loads(ligne["prets"])
            plan = plan_retards(conn, usager_ids=lecteurs)
            envoi = next((e for e in plan if e["destinataire"]["id"] == ligne["destinataire_id"]), None)
            if envoi:
                # Un document rendu depuis la préparation ne figure plus au message.
                envoi["prets"] = [p for p in envoi["prets"] if p["pret_id"] in pret_ids]
            if envoi and envoi["prets"]:
                envoyer_envoi(conn, envoi)
                statut = "envoyee"
                envoyes += 1
            else:
                statut = "caduque"
        else:
            ecartes += 1
        c2 = conn.cursor()
        c2.execute("UPDATE rappels_tournee_lignes SET statut=%s WHERE id=%s", (statut, ligne["id"]))
        conn.commit()
        c2.close()
    c3 = conn.cursor()
    c3.execute("UPDATE rappels_tournees SET statut='envoyee', envoyee_le=NOW() WHERE id=%s", (tournee_id,))
    conn.commit()
    c3.close()
    return {"envoyes": envoyes, "ecartes": ecartes}


def process_retards(simulate=False, site_id=None, usager_ids=None, forcer=False):
    conn = get_db_conn()
    cfg = _get_config(conn, "retard")
    gestion_site = _reglage(conn, "rappels_gestion", "centralisee") == "par_site"
    if not gestion_site and (not cfg or not cfg.get("actif")):
        conn.close()
        return {"skipped": True, "reason": "retard désactivé"}
    if not simulate and not forcer and _vrai(_reglage(conn, "rappels_validation", "false")):
        # L'agent choisit : la procédure prépare la tournée et n'envoie rien.
        resultat = preparer_tournee(conn, site_id, "automatique", usager_ids=usager_ids)
        conn.close()
        return {"processed": 0, "simulate": False, "tournee": resultat}
    sent = 0
    for envoi in plan_retards(conn, site_id, usager_ids):
        if envoyer_envoi(conn, envoi, simulate):
            sent += 1
    conn.close()
    return {"processed": sent, "simulate": simulate}


def process_echeances(simulate=False, site_id=None, usager_ids=None):
    """Rappel avant la date de retour, SMS par défaut, une fois pour chaque échéance."""
    conn = get_db_conn()
    cfg_reseau = _get_config(conn, "echeance_proche")
    if not cfg_reseau or not cfg_reseau.get("actif"):
        conn.close()
        return {"skipped": True, "reason": "rappel d'échéance désactivé"}
    clause, valeurs = _portee(site_id, usager_ids)
    jours = int(cfg_reseau.get("jours_avant_expiration") or 3)
    cur = conn.cursor(dictionary=True)
    cur.execute(_SELECT_PRETS + " WHERE p.statut='en_cours' AND u.actif=1 AND p.date_retour_prevue >= CURDATE() "
                "AND p.date_retour_prevue <= DATE_ADD(CURDATE(), INTERVAL %s DAY)" + clause + " ORDER BY p.usager_id",
                [jours] + valeurs)
    prets = cur.fetchall()
    cur.close()
    par_lecteur = {}
    for p in prets:
        par_lecteur.setdefault(p["usager_id"], []).append(p)
    sent = 0
    for lecteur_id, prets_l in par_lecteur.items():
        lecteur = _fiche(conn, lecteur_id)
        cfg = _config_du_site(conn, cfg_reseau, "echeance_proche", lecteur.get("site_id"))
        if not cfg.get("actif"):
            continue
        tpl = _gabarit_canal(conn, "echeance_proche", "email", 1)
        prochaine = min(p["date_retour_prevue"] for p in prets_l)
        depuis = prochaine - __import__("datetime").timedelta(days=jours)
        for dest in destinataires_de(conn, lecteur):
            ctx = {**_ctx_base(dest, _nom_etablissement(conn)),
                   "liste_documents": "\n".join(_ligne_document(p, dest["id"] != lecteur_id) for p in prets_l),
                   "nb_documents": len(prets_l), "date_retour": prochaine.strftime("%d/%m/%Y")}
            body = render(tpl["corps"], ctx) if tpl else ""
            subject = render((tpl or {}).get("sujet") or "Vos documents arrivent à échéance", ctx)
            if _dispatch(conn, "echeance_proche", 1, cfg, dest, subject, body, simulate=simulate, depuis=depuis,
                         lecteurs=[lecteur_id], site_id=lecteur.get("site_id"), ctx=ctx):
                sent += 1
    conn.close()
    return {"processed": sent, "simulate": simulate}


def process_abonnements_expires(simulate=False, site_id=None, usager_ids=None):
    """Avis avant échéance : une inscription par site garde sa date, la fiche vaut pour les autres."""
    conn = get_db_conn()
    cfg_reseau = _get_config(conn, "abonnement_expire")
    if not cfg_reseau or not cfg_reseau.get("actif"):
        conn.close()
        return {"skipped": True, "reason": "abonnement_expire désactivé"}

    jours = int(cfg_reseau.get("jours_avant_expiration") or 30)
    nom_bib = _nom_etablissement(conn)
    filtres, valeurs = "", []
    if site_id:
        filtres += " AND u.site_id=%s"
        valeurs.append(site_id)
    if usager_ids:
        filtres += " AND u.id IN (" + ",".join(["%s"] * len(usager_ids)) + ")"
        valeurs.extend(usager_ids)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT u.*, ta.nom AS type_abonnement
        FROM usagers u
        LEFT JOIN types_abonnement ta ON u.type_abonnement_id = ta.id
        WHERE u.actif=1 AND u.date_expiration IS NOT NULL
          AND u.date_expiration BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL %s DAY)
          AND NOT EXISTS (SELECT 1 FROM usager_inscriptions i WHERE i.usager_id=u.id){filtres}
    """, [jours] + valeurs)
    usagers = cur.fetchall()
    cur.execute(f"""
        SELECT u.*, i.id AS inscription_id, i.date_expiration AS echeance_site, s.nom AS site_inscription,
               i.site_id AS site_echeance, ta.nom AS type_abonnement
        FROM usager_inscriptions i
        JOIN usagers u ON u.id=i.usager_id
        LEFT JOIN sites s ON s.id=i.site_id
        LEFT JOIN types_abonnement ta ON ta.id=i.type_abonnement_id
        WHERE u.actif=1 AND i.date_expiration BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL %s DAY){filtres}
    """, [jours] + valeurs)
    par_site = cur.fetchall()
    cur.close()

    tpl = _get_template(conn, "abonnement_expire", "email", 1)
    sent = 0
    if tpl:
        for u in usagers:
            if _already_sent_period(conn, "abonnement_expire", u["id"], jours):
                continue
            cfg = _config_du_site(conn, cfg_reseau, "abonnement_expire", u.get("site_id"))
            ctx = {**_ctx_base(u, nom_bib), "date_expiration": str(u.get("date_expiration", "")),
                   "type_abonnement": u.get("type_abonnement") or "", "site_nom": ""}
            for dest in destinataires_de(conn, u):
                _dispatch(conn, "abonnement_expire", 1, cfg, dest, render(tpl.get("sujet") or "Votre abonnement expire bientôt", ctx),
                          render(tpl["corps"], ctx), simulate=simulate, lecteurs=[u["id"]], site_id=u.get("site_id"), ctx=ctx)
            sent += 1
        for u in par_site:
            depuis = u["echeance_site"] - __import__("datetime").timedelta(days=jours)
            if _deja_envoye(conn, "abonnement_expire", "email", 1, u["id"], u["inscription_id"], depuis, simulate) or \
               _deja_envoye(conn, "abonnement_expire", "sms", 1, u["id"], u["inscription_id"], depuis, simulate):
                continue
            cfg = _config_du_site(conn, cfg_reseau, "abonnement_expire", u["site_echeance"])
            ctx = {**_ctx_base(u, nom_bib), "date_expiration": str(u["echeance_site"]),
                   "type_abonnement": u.get("type_abonnement") or "", "site_nom": u.get("site_inscription") or ""}
            for dest in destinataires_de(conn, u):
                _dispatch(conn, "abonnement_expire", 1, cfg, dest, render(tpl.get("sujet") or "Votre abonnement expire bientôt", ctx),
                          render(tpl["corps"], ctx), pret_id=u["inscription_id"], simulate=simulate, depuis=depuis,
                          lecteurs=[u["id"]], site_id=u["site_echeance"], ctx=ctx)
            sent += 1

    conn.close()
    return {"processed": sent, "simulate": simulate}


def process_resas_disponibles(simulate=False, site_id=None, usager_ids=None):
    """Notifie les usagers dont une réservation vient de passer au statut 'disponible' et qui n'ont pas encore été notifiés."""
    conn = get_db_conn()
    cfg_reseau = _get_config(conn, "resa_disponible")
    if not cfg_reseau or not cfg_reseau.get("actif"):
        conn.close()
        return {"skipped": True, "reason": "resa_disponible désactivé"}

    filtres, valeurs = "", []
    if site_id:
        filtres += " AND r.site_id=%s"
        valeurs.append(site_id)
    if usager_ids:
        filtres += " AND r.usager_id IN (" + ",".join(["%s"] * len(usager_ids)) + ")"
        valeurs.extend(usager_ids)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT r.id AS resa_id, r.usager_id, r.notice_id, r.site_id,
               r.date_disponible, r.date_expiration,
               COALESCE(sz.valeur, '[sans titre]') AS titre,
               COALESCE(sf.valeur, '') AS auteur,
               s.nom AS site_nom
        FROM reservations r
        JOIN usagers u ON r.usager_id = u.id
        LEFT JOIN zones z ON z.notice_id = r.notice_id AND z.code = '200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
        LEFT JOIN sous_zones sf ON sf.zone_id = z.id AND sf.code = 'f'
        LEFT JOIN sites s ON s.id = r.site_id
        WHERE r.statut = 'disponible' AND u.actif = 1{filtres}
    """, valeurs)
    resas = cur.fetchall()
    cur.close()

    tpl_email = _get_template(conn, "resa_disponible", "email", 1)
    sent = 0
    nom_bib = _nom_etablissement(conn)
    for r in resas:
        lecteur = _fiche(conn, r["usager_id"])
        if not tpl_email or not lecteur:
            continue
        cfg = _config_du_site(conn, cfg_reseau, "resa_disponible", r.get("site_id"))
        employes = 0
        for dest in destinataires_de(conn, lecteur):
            ctx = {**_ctx_base(dest, nom_bib), "titre": r.get("titre", ""), "auteur": r.get("auteur", ""),
                   "site_nom": r.get("site_nom", ""),
                   "date_expiration_resa": str(r.get("date_expiration", "")) if r.get("date_expiration") else ""}
            # L'avis part une fois par mise à disposition, le contrôle se fait canal par canal.
            employes += _dispatch(conn, "resa_disponible", 1, cfg, dest, render(tpl_email.get("sujet") or "Votre réservation est disponible", ctx),
                                  render(tpl_email["corps"], ctx), pret_id=r["resa_id"], simulate=simulate,
                                  depuis=r["date_disponible"], lecteurs=[r["usager_id"]], site_id=r.get("site_id"), ctx=ctx)
        if employes:
            sent += 1

    conn.close()
    return {"processed": sent, "simulate": simulate}


def process_all(simulate=False, site_id=None):
    resultat = {
        "retard":            process_retards(simulate, site_id),
        "resa_disponible":   process_resas_disponibles(simulate, site_id),
        "abonnement_expire": process_abonnements_expires(simulate, site_id),
        "echeance_proche":   process_echeances(simulate, site_id),
    }
    if not simulate:
        resultat["derniers_rappels"] = traiter_derniers_rappels()
    return resultat


# ── Courriels non distribués ─────────────────────────────────────────────────

def extraire_retour(brut: bytes) -> Optional[dict]:
    """Lit un avis de non-distribution (RFC 3464). Rend l'adresse en échec et le motif, ou None."""
    import email as _email
    from email import policy
    message = _email.message_from_bytes(brut, policy=policy.default)
    destinataire, motif = None, None
    for partie in message.walk():
        if partie.get_content_type() == "message/delivery-status":
            charge = partie.get_payload()
            blocs = charge if isinstance(charge, list) else []
            for bloc in blocs:
                for cle, valeur in bloc.items():
                    nom = cle.lower()
                    if nom in ("final-recipient", "original-recipient") and not destinataire:
                        destinataire = str(valeur).split(";")[-1].strip()
                    elif nom == "diagnostic-code":
                        motif = str(valeur).split(";")[-1].strip()
                    elif nom == "status" and not motif:
                        motif = f"Statut {valeur}"
    return {"email": destinataire, "motif": motif or "Non distribué"} if destinataire else None


def marquer_non_distribue(conn, courriel: str, motif: str = "Non distribué") -> int:
    """Consigne un retour : le dernier envoi à cette adresse et la fiche des lecteurs qui la portent.

    Le courrier prend ensuite le relais pour ces lecteurs, jusqu'à ce qu'un agent corrige l'adresse.
    """
    cur = conn.cursor()
    cur.execute("UPDATE notification_log SET statut='non_distribue', non_distribue_le=NOW(), message_erreur=%s "
                "WHERE destinataire=%s AND canal='email' AND statut='envoye' "
                "AND date_envoi >= DATE_SUB(NOW(), INTERVAL 30 DAY)", (motif[:500], courriel))
    touches = cur.rowcount
    cur.execute("UPDATE usagers SET courriel_invalide_le=NOW() WHERE email=%s", (courriel,))
    conn.commit()
    cur.close()
    return touches


def relever_boite_retours(conn=None) -> dict:
    """Relève la boîte des retours (IMAP sur TLS) si elle est configurée."""
    propre = conn is None
    conn = conn or get_db_conn()
    config = _config_smtp(conn)
    bilan = {"lus": 0, "reconnus": 0, "configuree": bool(config.get("boite_retours_hote"))}
    try:
        if not bilan["configuree"] or envoi_en_essai(conn):
            return bilan
        import imaplib
        boite = imaplib.IMAP4_SSL(config["boite_retours_hote"], timeout=20)
        try:
            boite.login(config.get("boite_retours_identifiant") or "", _dec(config.get("boite_retours_secret") or ""))
            boite.select("INBOX")
            _, numeros = boite.search(None, "UNSEEN")
            for numero in (numeros[0] or b"").split():
                _, donnees = boite.fetch(numero, "(RFC822)")
                bilan["lus"] += 1
                retour = extraire_retour(donnees[0][1])
                if retour:
                    marquer_non_distribue(conn, retour["email"], retour["motif"])
                    bilan["reconnus"] += 1
        finally:
            boite.logout()
        return bilan
    finally:
        if propre:
            conn.close()
