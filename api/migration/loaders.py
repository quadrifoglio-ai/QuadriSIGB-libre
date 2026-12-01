"""
Chargeurs (côté cible) : écrivent le pivot dans la base QuadriSIGB.

Idempotents via une table de correspondance `migration_map` (source_id → id cible),
pour pouvoir rejouer une migration sans doublon : une reprise se répète plusieurs
fois à blanc avant la bascule définitive.

Couvre la chaîne bibliographique, les exemplaires, les usagers, les prêts et les
périodiques, puis les fournisseurs, les commandes d'acquisition et leurs lignes,
les réservations et le journal de circulation. Ces fonctions prennent une
connexion DB et ne décident pas du périmètre (le quoi/quel site est piloté par
l'orchestrateur).

Une ligne source que la base refuserait, ou qui exige de deviner une valeur,
lève `DonneeSourceIncomplete` avec son motif : l'orchestrateur la range au
rapport d'erreurs et la reprise continue. Aucune ligne ne disparaît en silence.
"""
from __future__ import annotations
import contextvars
import datetime
import hashlib
import json
import re
import unicodedata

from .pivot import NoticePivot, ExemplairePivot
from services import pret_caracterisation


class DonneeSourceIncomplete(Exception):
    """Ligne source inexploitable en l'état, avec le motif destiné au rapport.

    Le chargeur refuse d'écrire une ligne approximative. L'établissement lit le
    motif, corrige son export et rejoue le lot : la reprise étant idempotente,
    les lignes déjà passées ne bougent pas.
    """


# Base source de la reprise en cours. Une fusion charge plusieurs bases dont les
# numéros se recouvrent : l'identifiant écrit dans `source_id` porte le préfixe de sa
# base, et cette colonne dit de quelle base vient la ligne. Une reprise d'une seule
# base ne pose pas ce contexte et écrit comme auparavant.
base_courante: contextvars.ContextVar = contextvars.ContextVar("reprise_base", default=None)


def ensure_map_table(conn) -> None:
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS migration_map (
            entite VARCHAR(20) NOT NULL,
            source_id VARCHAR(64) NOT NULL,
            target_id INT NOT NULL,
            created_at DATETIME DEFAULT NOW(),
            PRIMARY KEY (entite, source_id),
            INDEX idx_target (entite, target_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Bases anciennes : la colonne de la base source et la largeur du préfixe
    # s'ajoutent sans toucher aux lignes déjà écrites.
    cur.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME='migration_map' AND COLUMN_NAME='base'")
    ligne = cur.fetchone()
    if ligne and not ligne[0]:
        cur.execute("ALTER TABLE migration_map ADD COLUMN base VARCHAR(32) NULL AFTER source_id, "
                    "ADD INDEX idx_base (base, entite), MODIFY source_id VARCHAR(128) NOT NULL")
    conn.commit()
    cur.close()


def _mapped(conn, entite: str, source_id: str):
    cur = conn.cursor()
    cur.execute("SELECT target_id FROM migration_map WHERE entite=%s AND source_id=%s", (entite, source_id))
    row = cur.fetchone()
    cur.close()
    return row[0] if row else None


def _map(conn, entite: str, source_id: str, target_id: int) -> None:
    cur = conn.cursor()
    base = base_courante.get()
    if base:
        cur.execute(
            "INSERT INTO migration_map (entite, source_id, target_id, base) VALUES (%s,%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE target_id=VALUES(target_id), base=VALUES(base)",
            (entite, source_id, target_id, base),
        )
    else:
        cur.execute(
            "INSERT INTO migration_map (entite, source_id, target_id) VALUES (%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE target_id=VALUES(target_id)",
            (entite, source_id, target_id),
        )
    conn.commit()
    cur.close()


# ── Notices ───────────────────────────────────────────────────────────────────

def load_notice(conn, notice: NoticePivot, indexer: bool = True) -> int:
    """Crée la notice (notices + zones + sous_zones). Idempotent : si la notice
    source est déjà chargée, renvoie l'id existant sans recréer. Une reprise de masse
    passe `indexer=False` et réindexe le catalogue à la fin."""
    if notice.source_id:
        existing = _mapped(conn, "notice", notice.source_id)
        if existing:
            return existing
    cur = conn.cursor()
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s, 'valide')", (notice.type_doc,))
    notice_id = cur.lastrowid
    for pos, z in enumerate(notice.zones):
        cur.execute(
            "INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,%s,%s,%s)",
            (notice_id, z.code, z.ind1 or " ", z.ind2 or " ", pos),
        )
        zid = cur.lastrowid
        for spos, sz in enumerate(z.sous_zones):
            cur.execute(
                "INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)",
                (zid, sz.code, sz.valeur, spos),
            )
    # Une seule ligne d'historique par notice reprise, dans la transaction de la
    # notice. Le détail zone par zone n'aurait pas de sens ici : à la reprise,
    # tout est nouveau. L'identifiant d'origine est conservé, c'est lui qu'on
    # cherche quand on veut savoir d'où vient une notice.
    from services.historique_catalogage import journal_notice_lignes
    journal_notice_lignes(cur, [(notice_id, "import", "source_id", None,
                                 notice.source_id, "reprise", None,
                                 "Reprise de données")])
    conn.commit()
    cur.close()
    if notice.source_id:
        _map(conn, "notice", notice.source_id, notice_id)
    if not indexer:
        return notice_id
    # indexation best-effort
    try:
        import search_sync
        search_sync.index_notice({
            "id": notice_id, "type_doc": notice.type_doc, "statut": "valide",
            "zones": [{"code": z.code, "ind1": z.ind1, "ind2": z.ind2, "position": i,
                       "sous_zones": [{"code": s.code, "valeur": s.valeur} for s in z.sous_zones]}
                      for i, z in enumerate(notice.zones)],
        }, [])
    except Exception:
        pass
    return notice_id


# ── Localisations (arbre) ─────────────────────────────────────────────────────

def load_localisation_tree(conn, site_id: int, localisations: list[dict]) -> dict[str, int]:
    """Crée l'arbre des localisations d'un site à partir de la liste
    (code, libelle, parent) de la source. Renvoie code → id de nœud.
    Idempotent : un code déjà présent (mémorisé) n'est pas recréé."""
    cur = conn.cursor(dictionary=True)
    code_to_id: dict[str, int] = {}
    # ordonner parents avant enfants (codes courts d'abord)
    for loc in sorted(localisations, key=lambda l: len(l.get("code", ""))):
        code = loc.get("code")
        if not code:
            continue
        src_key = f"{site_id}:{code}"
        existing = _mapped(conn, "localisation", src_key)
        if existing:
            code_to_id[code] = existing
            continue
        parent_code = loc.get("parent") or ""
        parent_id = code_to_id.get(parent_code) if parent_code else None
        if parent_id:
            cur.execute("SELECT path, profondeur FROM localisations_hier WHERE id=%s", (parent_id,))
            p = cur.fetchone()
            parent_path, prof = (p["path"], p["profondeur"] + 1) if p else ("/", 1)
        else:
            parent_path, prof = "/", 1
        w = conn.cursor()
        w.execute(
            "INSERT INTO localisations_hier (site_id, parent_id, code, libelle, profondeur) "
            "VALUES (%s,%s,%s,%s,%s)",
            (site_id, parent_id, code, loc.get("libelle", "") or code, prof),
        )
        nid = w.lastrowid
        w.execute("UPDATE localisations_hier SET path=%s WHERE id=%s", (f"{parent_path}{nid}/", nid))
        conn.commit()
        w.close()
        code_to_id[code] = nid
        _map(conn, "localisation", src_key, nid)
    cur.close()
    return code_to_id


def _loc_path(conn, node_id: int) -> str | None:
    cur = conn.cursor()
    cur.execute("SELECT path FROM localisations_hier WHERE id=%s", (node_id,))
    row = cur.fetchone()
    cur.close()
    return row[0] if row else None


# ── Exemplaires ───────────────────────────────────────────────────────────────

# Colonnes facultatives de l'exemplaire : écrites seulement quand la source les porte,
# pour qu'une reprise qui ne les connaît pas laisse les valeurs par défaut de la base.
_COLONNES_EXEMPLAIRE = ("pret_possible", "reservable", "code_statistique", "origine_acquisition",
                        "code_gestion", "numero_inventaire", "tomaison")


def _prix(valeur):
    """Prix de la source vers un nombre ; ce qui n'en est pas un rend None."""
    if valeur in (None, ""):
        return None
    if isinstance(valeur, (int, float)):
        return float(valeur)
    m = re.search(r"\d+(?:[.,]\d+)?", str(valeur).replace(" ", ""))
    if not m:
        return None
    try:
        return round(float(m.group(0).replace(",", ".")), 2)
    except ValueError:
        return None


def load_exemplaire(conn, ex: ExemplairePivot, notice_id: int,
                    loc_map: dict[str, int] | None = None, site_id: int = 1,
                    cle: str | None = None, numero_periodique_id: int | None = None) -> int:
    """Crée un exemplaire rattaché à `notice_id`, en résolvant la localisation
    via `loc_map` (code source → nœud). Idempotent par `cle`, à défaut par code-barres
    source. Tous les champs de gestion passent : ceux qui n'ont pas de colonne sont
    conservés dans la note interne, où l'agent les retrouve."""
    item_src = ((ex.champs_locaux or {}).get("y") or "").lstrip(".") or None
    cle = cle or ex.code_barres
    if cle:
        existing = _mapped(conn, "exemplaire", cle)
        if existing:
            if item_src:
                _map(conn, "exemplaire_item", item_src, existing)
            return existing
    loc_id = (loc_map or {}).get(ex.localisation_code) if ex.localisation_code else None
    loc_path = _loc_path(conn, loc_id) if loc_id else None
    # Le type de cote de la source prime, sinon celui réglé sur la bibliothèque
    # d'accueil : une reprise ne doit pas laisser une collection entière sans
    # système de cotation déclaré.
    from services import exemplaire_cotation
    cote_type = ex.cote_type if exemplaire_cotation.valide(ex.cote_type) and ex.cote_type else None
    cur = conn.cursor()
    if not cote_type:
        cote_type = exemplaire_cotation.type_par_defaut(cur, site_id)
    colonnes = ("notice_id, site_id, code_barres, cote, cote_type, section, localisation, localisation_id, "
                "localisation_path, type_doc, statut, zone_locale_1, zone_locale_2, zone_locale_3")
    valeurs = [notice_id, site_id, ex.code_barres, ex.cote, cote_type, ex.section, ex.localisation_code,
               loc_id, loc_path, ex.type_exemplaire, ex.statut or "disponible",
               ex.zone_locale_1, ex.zone_locale_2, ex.zone_locale_3]
    for colonne in _COLONNES_EXEMPLAIRE:
        valeur = getattr(ex, colonne, None)
        if valeur is not None:
            colonnes += f", {colonne}"
            valeurs.append(valeur)
    for colonne, valeur in (("date_acquisition", _date(ex.date_acquisition)),
                            ("date_derniere_circulation", _date(ex.date_derniere_circulation)),
                            ("prix", _prix(ex.prix)),
                            ("note", ex.note or None),
                            ("numero_periodique_id", numero_periodique_id)):
        if valeur is not None:
            colonnes += f", {colonne}"
            valeurs.append(valeur)
    # Le prix illisible et les champs sans colonne restent lisibles par l'agent.
    locaux = {k: v for k, v in (ex.champs_locaux or {}).items() if k != "y"}
    if ex.prix not in (None, "") and _prix(ex.prix) is None:
        locaux["Prix d'origine"] = ex.prix
    note_interne = _notes(ex.note_interne, locaux)
    if note_interne:
        colonnes += ", note_interne"
        valeurs.append(note_interne)
    cur.execute(f"INSERT INTO exemplaires ({colonnes}) VALUES ({','.join(['%s'] * len(valeurs))})", valeurs)
    ex_id = cur.lastrowid
    # Les valeurs reprises entrent au référentiel des zones locales. Sans cela,
    # une fiche migrée deviendrait inéditable : la liste fermée refuserait la
    # valeur que l'exemplaire porte déjà.
    for numero in (1, 2, 3):
        valeur = getattr(ex, f"zone_locale_{numero}")
        if valeur:
            cur.execute("INSERT IGNORE INTO exemplaire_zones_locales_valeurs "
                        "(zone_numero, valeur) VALUES (%s,%s)", (numero, valeur))
    conn.commit()
    cur.close()
    if cle:
        _map(conn, "exemplaire", cle, ex_id)
    if item_src:
        _map(conn, "exemplaire_item", item_src, ex_id)
    return ex_id


# ── Usagers / prêts / périodiques ───────────────────────────────────────────────

# Date de référence de la reprise (les prêts en cours de l'export Sierra ne portent
# pas la date de prêt d'origine, seulement l'échéance) : date d'extraction de l'échantillon.
DATE_REPRISE = "2025-10-22"


def _date(s):
    """Date de la source vers AAAA-MM-JJ ; vide ou illisible rend None.

    Sierra écrit JJ-MM-AAAA, les exports d'acquisitions et de réservations
    écrivent souvent AAAA-MM-JJ, parfois avec des barres obliques. Le millésime
    à quatre chiffres désigne l'année, quel que soit son rang.
    """
    if not s:
        return None
    texte = str(s).strip().replace("/", "-").replace("T", " ").split(" ")[0]
    parts = [p.strip() for p in texte.split("-")]
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        a, b, c = parts
        if len(a) == 4:
            jour = f"{a}-{b.zfill(2)}-{c.zfill(2)}"
        elif len(c) == 4:
            jour = f"{c}-{b.zfill(2)}-{a.zfill(2)}"
        else:
            return None
        # Un 30 février ou une date nulle de MySQL n'est pas une date : la base la refuserait.
        try:
            datetime.date.fromisoformat(jour)
        except ValueError:
            return None
        return jour
    return None


def _horodatage(s):
    """Date et heure de la source vers AAAA-MM-JJ HH:MM:SS.

    Le journal de circulation et la file d'attente se lisent dans l'ordre : une
    heure absente vaut minuit, ce qui range le mouvement au bon jour sans
    prétendre en connaître l'heure.
    """
    jour = _date(s)
    if not jour:
        return None
    morceaux = str(s).strip().replace("T", " ").split(" ")
    if len(morceaux) > 1:
        chiffres = [m for m in morceaux[1].split(":") if m.strip().isdigit()]
        if len(chiffres) >= 2:
            secondes = chiffres[2] if len(chiffres) > 2 else "0"
            return (f"{jour} {chiffres[0].zfill(2)}:{chiffres[1].zfill(2)}"
                    f":{secondes.zfill(2)}")
    return f"{jour} 00:00:00"


def load_usager(conn, u, site_id: int = 1, cle: str | None = None) -> int:
    """Crée un usager, idempotent par `cle`, à défaut par n° de notice lecteur. Tous les
    champs de la fiche sont écrits ; un échantillon pseudonymisé qui ne donne pas le nom
    reçoit un nom de remplacement, et le type de lecteur d'origine passe en note."""
    cle = cle or u.source_id
    if cle:
        existing = _mapped(conn, "usager", cle)
        if existing:
            return existing
    cl = u.champs_locaux or {}
    numero = (u.numero_carte or cl.get("numero") or u.source_id or "")[:50]
    nom = u.nom or u.raison_sociale or "(nom non communiqué)"
    try:
        solde = float(cl.get("solde")) if cl.get("solde") else 0
    except ValueError:
        solde = 0
    reserves = [f"type de lecteur d'origine : {u.type_lecteur}"] if u.type_lecteur else []
    locaux = {k: v for k, v in cl.items()
              if k not in ("numero", "solde", "date_naissance", "date_inscription", "date_expiration")}
    # Un téléphone ou un code postal trop long pour sa colonne reste en note, entier.
    telephone = u.telephone
    if telephone and len(telephone) > 20:
        reserves.append(f"téléphone d'origine : {telephone}")
        telephone = None
    code_postal = u.code_postal
    if code_postal and len(code_postal) > 10:
        reserves.append(f"code postal d'origine : {code_postal}")
        code_postal = None
    note = _notes(u.note, locaux, reserves)
    colonnes = ("numero, nom, prenom, email, date_naissance, date_inscription, date_expiration, "
                "solde_portefeuille, site_id, actif, note")
    valeurs = [numero, nom[:100], (u.prenom or None), u.email,
               _date(u.date_naissance or cl.get("date_naissance")),
               _date(u.date_inscription or cl.get("date_inscription")),
               _date(u.date_expiration or cl.get("date_expiration")), solde, site_id,
               1 if u.actif is None else int(u.actif), note]
    for colonne, valeur in (("type_usager", u.type_usager), ("raison_sociale", u.raison_sociale),
                            ("sexe", u.sexe), ("telephone", telephone), ("adresse", u.adresse),
                            ("complement", u.complement), ("code_postal", code_postal), ("ville", u.ville),
                            ("pays", u.pays), ("csp", u.csp), ("code_quartier", u.code_quartier),
                            ("etablissement", u.etablissement), ("classe", u.classe),
                            ("type_abonnement_id", u.type_abonnement_id), ("accept_mail", u.accept_mail),
                            ("accept_sms", u.accept_sms)):
        if valeur not in (None, ""):
            colonnes += f", {colonne}"
            valeurs.append(valeur)
    cur = conn.cursor()
    cur.execute(f"INSERT INTO usagers ({colonnes}) VALUES ({','.join(['%s'] * len(valeurs))})", valeurs)
    uid = cur.lastrowid
    conn.commit()
    cur.close()
    if cle:
        _map(conn, "usager", cle, uid)
    return uid


def load_pret(conn, p, site_id: int = 1) -> int | None:
    """Crée un prêt en cours. Résout l'exemplaire par n° Sierra (.i…) puis par
    code-barres, et l'usager par n° de notice lecteur. Idempotent : un seul prêt en
    cours par exemplaire. Renvoie None si l'exemplaire est introuvable."""
    key = (p.exemplaire_code_barres or "").lstrip(".")
    ex_id = _mapped(conn, "exemplaire_item", key) or _mapped(conn, "exemplaire", key)
    if not ex_id:
        return None
    cur = conn.cursor()
    cur.execute("SELECT id FROM prets WHERE exemplaire_id=%s AND date_retour_effective IS NULL", (ex_id,))
    if cur.fetchone():
        cur.close()
        return None
    usager_id = _mapped(conn, "usager", p.usager_source_id)
    date_pret = _date(p.date_pret) or DATE_REPRISE
    # La caractérisation de l'emprunteur est relevée à la reprise comme elle le
    # serait à la banque de prêt : sans elle, les prêts repris ne compteraient
    # plus dans aucune statistique une fois anonymisés.
    colonnes, marques, valeurs = pret_caracterisation.complement_insert(
        conn, usager_id, date_pret)
    cur.execute(
        "INSERT INTO prets (exemplaire_id, usager_id, site_pret_id, date_pret, "
        f" date_retour_prevue, statut, nb_prolongations, retour_reclame, sur_place{colonnes}) "
        f"VALUES (%s,%s,%s,%s,%s,'en_cours',0,0,0{marques})",
        [ex_id, usager_id, site_id, date_pret, _date(p.date_retour_prevue)] + valeurs,
    )
    pid = cur.lastrowid
    conn.commit()
    cur.close()
    return pid


def load_periodique(conn, p, notice_id: int, site_id: int = 1) -> int | None:
    """Crée l'abonnement et l'état de collection d'un périodique, rattachés à la
    notice de série `notice_id`. Idempotent : un seul abonnement par (notice, site)."""
    cur = conn.cursor()
    cur.execute("SELECT id FROM periodiques_abonnements WHERE notice_id=%s AND site_id=%s",
                (notice_id, site_id))
    row = cur.fetchone()
    if row:
        cur.close()
        return row[0]
    ab = p.abonnement or {}
    cur.execute(
        "INSERT INTO periodiques_abonnements (notice_id, site_id, fournisseur, cote, localisation, actif) "
        "VALUES (%s,%s,%s,%s,%s,1)",
        (notice_id, site_id, ab.get("fournisseur"), ab.get("cote"), ab.get("localisation")))
    ab_id = cur.lastrowid
    for etat in (p.etat_collection or []):
        cur.execute(
            "INSERT INTO periodiques_etat_collection (notice_id, site_id, texte_brut_import, auto_genere) "
            "VALUES (%s,%s,%s,1)",
            (notice_id, site_id, etat))
    conn.commit()
    cur.close()
    return ab_id


def load_pret_complet(conn, cle: str, exemplaire_id: int, usager_id: int, p, site_id: int) -> int:
    """Crée un prêt en cours avec ce que la source en dit : date, échéance, site et
    prolongations. Toute lacune arrête la ligne : le rapport nomme le prêt à corriger,
    jamais une date inventée. L'exemplaire passe à l'état prêté, sans quoi la banque de
    prêt le croirait en rayon."""
    existant = _mapped(conn, "pret", cle)
    if existant:
        return existant
    date_pret = _date(p.date_pret)
    if not date_pret:
        raise DonneeSourceIncomplete(f"prêt sans date d'emprunt exploitable : {p.date_pret or '—'}")
    echeance = _date(p.date_retour_prevue)
    if not echeance:
        raise DonneeSourceIncomplete(f"prêt sans date de retour prévu exploitable : {p.date_retour_prevue or '—'}")
    cur = conn.cursor()
    cur.execute("SELECT id FROM prets WHERE exemplaire_id=%s AND date_retour_effective IS NULL", (exemplaire_id,))
    if cur.fetchone():
        cur.close()
        raise DonneeSourceIncomplete("exemplaire déjà en prêt dans une autre ligne de la source")
    colonnes, marques, valeurs = pret_caracterisation.complement_insert(conn, usager_id, date_pret)
    cur.execute(
        "INSERT INTO prets (exemplaire_id, usager_id, site_pret_id, date_pret, "
        f" date_retour_prevue, statut, nb_prolongations, retour_reclame, sur_place{colonnes}) "
        f"VALUES (%s,%s,%s,%s,%s,'en_cours',%s,0,0{marques})",
        [exemplaire_id, usager_id, site_id, date_pret, echeance, int(p.nb_prolongations or 0)] + valeurs)
    pid = cur.lastrowid
    cur.execute("UPDATE exemplaires SET statut='pretee' WHERE id=%s", (exemplaire_id,))
    conn.commit()
    cur.close()
    _map(conn, "pret", cle, pid)
    return pid


# ── Outils communs aux chargeurs de gestion ───────────────────────────────────

def _cle(*parties) -> str:
    """Clé de correspondance formée des parties fournies.

    La colonne `source_id` accepte 64 caractères ; au-delà, une empreinte tient
    lieu de clé. Elle reste calculée sur les mêmes parties, donc stable d'un
    rejeu à l'autre.
    """
    brut = "|".join(str(p or "").strip() for p in parties)
    if len(brut) <= 64:
        return brut
    return "h:" + hashlib.sha1(brut.encode("utf-8")).hexdigest()


def _code(valeur) -> str:
    """Code de la source replié : sans accent, en minuscules, ponctuation devenue
    trait bas. Un même statut arrive écrit « Reçue », « RECUE » ou « recue »."""
    texte = unicodedata.normalize("NFKD", str(valeur or ""))
    texte = "".join(c for c in texte if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "_", texte).strip("_")


def _valeur_controlee(valeur, table: dict, quoi: str, defaut: str) -> str:
    """Traduit un code de la source vers la valeur attendue par la base.

    Une valeur absente prend le défaut ; une valeur présente mais inconnue arrête
    la ligne. Deviner un statut fausserait l'ordre de la file d'attente ou le
    sens d'un mouvement du journal, et le faux passerait ensuite pour un acquis.
    """
    code = _code(valeur)
    if not code:
        return defaut
    cible = table.get(code)
    if not cible:
        raise DonneeSourceIncomplete(f"{quoi} inconnu : « {valeur} »")
    return cible


def _notes(texte, champs_locaux=None, reserves=None) -> str | None:
    """Note de reprise : le commentaire de la source, les colonnes que le mapping
    n'a pas placées, puis les réserves du chargeur.

    Une colonne sans cible reste ainsi lisible par l'agent qui reprendra la
    fiche, au lieu de disparaître à la bascule.
    """
    morceaux = []
    if (texte or "").strip():
        morceaux.append(texte.strip())
    for cle, valeur in sorted((champs_locaux or {}).items()):
        if valeur not in (None, ""):
            morceaux.append(f"{cle} : {valeur}")
    morceaux.extend(reserves or [])
    return " ; ".join(morceaux) or None


def _site(conn, code, site_defaut: int):
    """Site désigné par son code source, et son nom. Le site de repli est celui
    que l'orchestrateur a reçu, un export ne nommant pas toujours son site."""
    if code:
        cur = conn.cursor()
        cur.execute("SELECT id, nom FROM sites WHERE code=%s", (str(code).strip(),))
        row = cur.fetchone()
        cur.close()
        if row:
            return row[0], row[1]
    cur = conn.cursor()
    cur.execute("SELECT nom FROM sites WHERE id=%s", (site_defaut,))
    row = cur.fetchone()
    cur.close()
    return site_defaut, row[0] if row else None


def _exemplaire_cible(conn, source_id):
    """Exemplaire repris, cherché par n° d'exemplaire source (.i…) puis par
    code-barres, comme le fait la reprise des prêts."""
    cle = str(source_id or "").strip().lstrip(".")
    if not cle:
        return None
    return _mapped(conn, "exemplaire_item", cle) or _mapped(conn, "exemplaire", cle)


def _notice_de_exemplaire(conn, exemplaire_id: int):
    cur = conn.cursor()
    cur.execute("SELECT notice_id, code_barres FROM exemplaires WHERE id=%s", (exemplaire_id,))
    row = cur.fetchone()
    cur.close()
    return (row[0], row[1]) if row else (None, None)


def _titre_catalogue(conn, notice_id: int):
    """Titre propre de la notice reprise (200 $a), pour nommer une ligne de
    commande dont l'export ne porte que l'identifiant du document."""
    cur = conn.cursor()
    cur.execute("SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id "
                "WHERE z.notice_id=%s AND z.code='200' AND sz.code='a' LIMIT 1", (notice_id,))
    row = cur.fetchone()
    cur.close()
    return row[0] if row else None


# ── Fournisseurs ──────────────────────────────────────────────────────────────

def cle_fournisseur(f) -> str:
    """Clé de correspondance d'un fournisseur. Beaucoup d'exports d'acquisitions
    ne numérotent pas leurs fournisseurs : le nom sert alors de clé, deux comptes
    du même nom désignant le même libraire."""
    if (f.source_id or "").strip():
        return _cle(f.source_id)
    return _cle("nom", (f.nom or "").strip().lower())


def load_fournisseur(conn, f) -> int:
    """Crée un compte fournisseur du module des acquisitions.

    Idempotent par clé source. Le nom est obligatoire : un bon de commande
    adressé à un fournisseur sans nom ne part nulle part.
    """
    nom = (f.nom or "").strip()
    if not nom:
        raise DonneeSourceIncomplete("fournisseur sans nom")
    cle = cle_fournisseur(f)
    existant = _mapped(conn, "fournisseur", cle)
    if existant:
        return existant
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO acq_fournisseurs (nom, contact, email, telephone, adresse, "
        " remise_defaut, notes, actif) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (nom[:255], (f.contact or "")[:255], (f.email or "")[:255],
         (f.telephone or "")[:50], f.adresse, f.remise_defaut or 0,
         _notes(f.notes, f.champs_locaux), 1 if f.actif else 0))
    fid = cur.lastrowid
    conn.commit()
    cur.close()
    _map(conn, "fournisseur", cle, fid)
    return fid


# ── Commandes d'acquisition ───────────────────────────────────────────────────

# Statuts de bon de commande admis par la base, et les libellés qui y mènent.
STATUTS_COMMANDE = {
    "brouillon": "brouillon", "en_preparation": "brouillon", "saisie": "brouillon",
    "envoyee": "envoyee", "commandee": "envoyee", "en_cours": "envoyee",
    "partielle": "partielle", "reception_partielle": "partielle",
    "recue": "recue", "livree": "recue", "receptionnee": "recue",
    "cloturee": "cloturee", "soldee": "cloturee", "facturee": "cloturee",
}

STATUTS_LIGNE = {
    "en_attente": "en_attente", "attente": "en_attente", "commandee": "en_attente",
    "en_cours": "en_attente",
    "recue": "recue", "livree": "recue", "receptionnee": "recue",
    "annulee": "annulee", "annule": "annulee", "supprimee": "annulee",
}


def cle_commande(cmd) -> str:
    return _cle(cmd.source_id or cmd.numero or "")


def load_commande(conn, cmd, site_id: int = 1) -> int:
    """Crée l'en-tête d'un bon de commande repris.

    Le fournisseur doit avoir été repris avant, faute de quoi la commande perdrait
    son destinataire. Les lignes passent par `load_ligne_commande` : une ligne
    fautive part au rapport sans emporter le bon entier.
    """
    cle = cle_commande(cmd)
    if not cle:
        raise DonneeSourceIncomplete("commande sans identifiant ni numéro")
    existant = _mapped(conn, "commande", cle)
    if existant:
        return existant
    if not (cmd.fournisseur_source_id or "").strip():
        raise DonneeSourceIncomplete("commande sans fournisseur")
    # Un export désigne son fournisseur par son code, ou par son nom quand la
    # source ne numérote pas ses comptes : les deux clés sont cherchées.
    reference = cmd.fournisseur_source_id.strip()
    fournisseur_id = (_mapped(conn, "fournisseur", _cle(reference))
                      or _mapped(conn, "fournisseur", _cle("nom", reference.lower())))
    if not fournisseur_id:
        raise DonneeSourceIncomplete(
            f"fournisseur « {cmd.fournisseur_source_id} » absent de la base : "
            "reprendre les fournisseurs avant les commandes")

    statut = _valeur_controlee(cmd.statut, STATUTS_COMMANDE, "statut de commande",
                               defaut="brouillon")
    date_commande = _date(cmd.date_commande)
    # Ce que la source ne dit pas est écrit dans la note plutôt que comblé : un
    # bon repris sans statut ni date reste reconnaissable par l'acquéreur.
    reserves = []
    if not _code(cmd.statut):
        reserves.append("statut d'origine non renseigné")
    if cmd.date_commande and not date_commande:
        reserves.append(f"date de commande illisible dans la source : {cmd.date_commande}")
    elif not cmd.date_commande:
        reserves.append("date de commande absente de la source")

    cur = conn.cursor()
    numero = (cmd.numero or "").strip()[:20]
    if not numero:
        from services.acquisitions import prochain_numero_commande
        numero = prochain_numero_commande(cur)
    cur.execute(
        "INSERT INTO acq_commandes (fournisseur_id, numero, date_commande, site_id, "
        " statut, notes, created_by) VALUES (%s,%s,%s,%s,%s,%s,'reprise')",
        (fournisseur_id, numero, date_commande, site_id, statut,
         _notes(cmd.notes, cmd.champs_locaux, reserves)))
    cid = cur.lastrowid
    conn.commit()
    cur.close()
    _map(conn, "commande", cle, cid)
    return cid


def cle_ligne_commande(ligne) -> str:
    return _cle(ligne.source_id or "")


def _acq_notice(conn, ligne) -> int:
    """Notice d'acquisition portant le titre commandé.

    Le module des acquisitions décrit ce qu'il commande dans sa propre table :
    un document commandé n'est pas encore catalogué, et le sera parfois sous une
    autre forme. Quand la source rattache la ligne à une notice déjà reprise, le
    lien vers le catalogue est posé et le titre en est tiré.
    """
    cle = _cle("ligne", ligne.source_id)
    existant = _mapped(conn, "acq_notice", cle)
    if existant:
        return existant
    notice_id = (_mapped(conn, "notice", ligne.notice_source_id)
                 if (ligne.notice_source_id or "").strip() else None)
    titre = (ligne.titre or "").strip()
    if not titre and notice_id:
        titre = _titre_catalogue(conn, notice_id) or ""
    if not titre:
        raise DonneeSourceIncomplete("ligne de commande sans titre ni notice du catalogue")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO acq_notices (titre, auteur, isbn, editeur, prix_public, notes, "
        " notice_id, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,'reprise')",
        (titre[:500], (ligne.auteur or "")[:255], (ligne.isbn or "")[:20],
         (ligne.editeur or "")[:255], ligne.prix_unitaire,
         _notes(None, ligne.champs_locaux), notice_id))
    aid = cur.lastrowid
    conn.commit()
    cur.close()
    _map(conn, "acq_notice", cle, aid)
    return aid


def load_ligne_commande(conn, ligne, commande_id: int) -> int:
    """Crée une ligne de bon de commande, avec la notice d'acquisition qu'elle
    engage. Idempotent par identifiant de ligne source.

    Le prix unitaire est exigé : sans lui, l'engagement comptable repris ne vaut
    rien et fausserait le suivi budgétaire de l'exercice.
    """
    cle = cle_ligne_commande(ligne)
    if not cle:
        raise DonneeSourceIncomplete("ligne de commande sans identifiant source")
    existant = _mapped(conn, "ligne_commande", cle)
    if existant:
        return existant
    if ligne.prix_unitaire is None:
        raise DonneeSourceIncomplete("ligne de commande sans prix unitaire exploitable")
    statut = _valeur_controlee(ligne.statut, STATUTS_LIGNE, "statut de ligne de commande",
                               defaut="en_attente")
    if ligne.quantite is not None and ligne.quantite <= 0:
        raise DonneeSourceIncomplete(
            f"ligne de commande d'une quantité de {ligne.quantite} exemplaire")
    acq_notice_id = _acq_notice(conn, ligne)
    quantite = ligne.quantite or 1

    colonnes, marques, valeurs = "", "", []
    if ligne.exercice:
        # L'exercice budgétaire n'existe que sur les bases déjà migrées ; il n'est
        # écrit que si la source le porte.
        colonnes, marques, valeurs = ", exercice", ", %s", [ligne.exercice]
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO acq_lignes_commande (commande_id, acq_notice_id, quantite, "
        f" prix_unitaire, remise_pct, statut{colonnes}) "
        f"VALUES (%s,%s,%s,%s,%s,%s{marques})",
        [commande_id, acq_notice_id, quantite, ligne.prix_unitaire,
         ligne.remise_pct or 0, statut] + valeurs)
    lid = cur.lastrowid
    conn.commit()
    cur.close()
    _map(conn, "ligne_commande", cle, lid)
    return lid


# ── Réservations ──────────────────────────────────────────────────────────────

# Une réservation reprise garde son état : la file d'attente du système sortant
# est l'engagement pris envers les lecteurs, elle ne se recalcule pas.
STATUTS_RESERVATION = {
    "en_attente": "en_attente", "attente": "en_attente", "en_file": "en_attente",
    "active": "en_attente", "en_cours": "en_attente",
    "disponible": "disponible", "mise_a_disposition": "disponible",
    "mise_de_cote": "disponible", "a_retirer": "disponible",
    "en_transit": "en_transit", "transit": "en_transit",
    "expiree": "expiree", "perimee": "expiree",
    "annulee": "annulee", "annule": "annulee",
    "suspendue": "suspendue", "gelee": "suspendue",
}

STATUTS_RESERVATION_ACTIVE = ("en_attente", "disponible", "suspendue", "en_transit")


def cle_reservation(r) -> str:
    """Clé de correspondance d'une réservation. Sans identifiant de demande dans
    la source, le couple lecteur + document désigne la demande : un même lecteur
    ne réserve pas deux fois le même document."""
    if (r.source_id or "").strip():
        return _cle(r.source_id)
    return _cle("u", r.usager_source_id, "d",
                r.notice_source_id or r.exemplaire_source_id)


def load_reservation(conn, r, site_id: int = 1) -> int:
    """Crée une réservation en cours, à sa place dans la file d'attente.

    Le lecteur et le document doivent avoir été repris avant. Le rang de la file
    vient de la source quand elle le donne ; sinon la demande prend la fin de la
    file existante, ce qui respecte l'ordre d'arrivée des lignes reprises.
    """
    cle = cle_reservation(r)
    existant = _mapped(conn, "reservation", cle)
    if existant:
        return existant
    if not (r.usager_source_id or "").strip():
        raise DonneeSourceIncomplete("réservation sans lecteur")
    usager_id = _mapped(conn, "usager", r.usager_source_id)
    if not usager_id:
        raise DonneeSourceIncomplete(
            f"lecteur « {r.usager_source_id} » absent de la base : reprendre les usagers avant")

    exemplaire_id = _exemplaire_cible(conn, r.exemplaire_source_id)
    notice_id = (_mapped(conn, "notice", r.notice_source_id)
                 if (r.notice_source_id or "").strip() else None)
    if not notice_id and exemplaire_id:
        notice_id, _ = _notice_de_exemplaire(conn, exemplaire_id)
    if not notice_id:
        raise DonneeSourceIncomplete(
            "document réservé introuvable : ni notice ni exemplaire repris "
            f"(notice « {r.notice_source_id or '—'} », exemplaire « {r.exemplaire_source_id or '—'} »)")

    statut = _valeur_controlee(r.statut, STATUTS_RESERVATION, "statut de réservation",
                               defaut="en_attente")
    cur = conn.cursor()
    # Reprise rejouée sur une base où la table de correspondance a été perdue :
    # la demande déjà présente est retrouvée et remise en correspondance, plutôt
    # que doublée dans la file d'attente du même lecteur.
    marques = ",".join(["%s"] * len(STATUTS_RESERVATION_ACTIVE))
    cur.execute(f"SELECT id FROM reservations WHERE notice_id=%s AND usager_id=%s "
                f"AND statut IN ({marques}) LIMIT 1",
                [notice_id, usager_id] + list(STATUTS_RESERVATION_ACTIVE))
    deja = cur.fetchone()
    if deja:
        cur.close()
        _map(conn, "reservation", cle, deja[0])
        return deja[0]

    priorite = r.priorite
    if priorite is None:
        cur.execute("SELECT COALESCE(MAX(priorite),0)+1 FROM reservations "
                    "WHERE notice_id=%s AND statut NOT IN ('annulee','expiree')", (notice_id,))
        rang = cur.fetchone()
        priorite = rang[0] if rang and rang[0] is not None else 1
    site_resa = _site(conn, r.site_code, site_id)[0] if r.site_code else site_id
    date_resa = _horodatage(r.date_resa) or f"{DATE_REPRISE} 00:00:00"
    reserves = [] if r.date_resa else ["date de demande absente de la source"]
    cur.execute(
        "INSERT INTO reservations (notice_id, exemplaire_id, usager_id, site_id, statut, "
        " priorite, date_resa, date_disponible, date_expiration, notes) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (notice_id, exemplaire_id, usager_id, site_resa, statut, priorite, date_resa,
         _horodatage(r.date_disponible), _horodatage(r.date_expiration),
         _notes(r.notes, r.champs_locaux, reserves)))
    rid = cur.lastrowid
    conn.commit()
    cur.close()
    _map(conn, "reservation", cle, rid)
    return rid


# ── Journal de circulation ────────────────────────────────────────────────────

# Mouvements que le journal sait porter, et les libellés des systèmes sortants
# qui y mènent. Un mouvement d'un autre genre arrête la ligne : le journal
# alimente les statistiques d'activité, un prêt rangé en retour les fausse.
TYPES_CIRCULATION = {
    "pret": "pret", "prets": "pret", "emprunt": "pret", "checkout": "pret",
    "sortie": "pret",
    "retour": "retour", "checkin": "retour", "rendu": "retour", "restitution": "retour",
    "prolongation": "prolongation", "renouvellement": "prolongation", "renewal": "prolongation",
    "transit_depart": "transit_depart", "depart_transit": "transit_depart",
    "envoi_navette": "transit_depart",
    "transit_reception": "transit_reception", "reception_transit": "transit_reception",
    "reception_navette": "transit_reception",
    "perte": "perte", "perdu": "perte", "document_perdu": "perte",
    "desherbage": "desherbage", "pilon": "desherbage", "retrait_collection": "desherbage",
}


def cle_evenement_circulation(ev) -> str:
    """Clé de correspondance d'un mouvement. Un historique n'a presque jamais
    d'identifiant de ligne : l'exemplaire, la nature du mouvement, sa date et son
    lecteur le désignent, et redonnent la même clé au rejeu du même fichier."""
    if (ev.source_id or "").strip():
        return _cle(ev.source_id)
    return _cle("ev", ev.exemplaire_source_id, _code(ev.type_evenement),
                _horodatage(ev.date_evenement), ev.usager_source_id)


def load_evenement_circulation(conn, ev, site_id: int = 1) -> int:
    """Écrit un mouvement de l'historique de circulation.

    L'exemplaire est obligatoire, la date aussi : un mouvement sans support ni
    date ne compte dans aucune statistique et n'éclaire aucun litige. Le lecteur,
    lui, manque sur les historiques déjà anonymisés par le système sortant ; le
    mouvement est alors repris marqué comme tel.
    """
    cle = cle_evenement_circulation(ev)
    existant = _mapped(conn, "circulation", cle)
    if existant:
        return existant
    exemplaire_id = _exemplaire_cible(conn, ev.exemplaire_source_id)
    if not exemplaire_id:
        raise DonneeSourceIncomplete(
            f"exemplaire « {ev.exemplaire_source_id or '—'} » absent de la base : "
            "reprendre les exemplaires avant l'historique")
    type_event = _valeur_controlee(ev.type_evenement, TYPES_CIRCULATION,
                                   "type de mouvement de circulation", defaut="")
    if not type_event:
        raise DonneeSourceIncomplete("mouvement de circulation sans nature")
    horodatage = _horodatage(ev.date_evenement)
    if not horodatage:
        raise DonneeSourceIncomplete(
            f"mouvement de circulation sans date exploitable : {ev.date_evenement or '—'}")

    notice_id, code_barres = _notice_de_exemplaire(conn, exemplaire_id)
    usager_id = (_mapped(conn, "usager", ev.usager_source_id)
                 if (ev.usager_source_id or "").strip() else None)
    usager_nom = None
    if usager_id:
        cur = conn.cursor()
        cur.execute("SELECT nom, prenom FROM usagers WHERE id=%s", (usager_id,))
        row = cur.fetchone()
        cur.close()
        if row:
            usager_nom = " ".join(p for p in (row[1], row[0]) if p)[:200]
    site_ev, site_nom = _site(conn, ev.site_code, site_id)
    # Le lecteur absent d'un historique repris ne reviendra pas : la ligne est
    # marquée anonymisée, comme le fait la purge de rétention, pour que les
    # écrans n'aillent pas chercher un compte qui n'existe pas.
    anonymise = 0 if usager_id else 1
    details = {"origine": "reprise"}
    if ev.details:
        details["source"] = ev.details
    if ev.usager_source_id and not usager_id:
        details["lecteur_source"] = ev.usager_source_id
    for cle_locale, valeur in (ev.champs_locaux or {}).items():
        if valeur not in (None, ""):
            details[cle_locale] = valeur

    cur = conn.cursor()
    cur.execute(
        "INSERT INTO circulation_log (exemplaire_id, notice_id, code_barres, type_event, "
        " usager_id, usager_nom, site_id, site_nom, details, anonymise, created_at) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (exemplaire_id, notice_id, code_barres, type_event, usager_id,
         usager_nom or ("[anonymise]" if anonymise else None), site_ev, site_nom,
         json.dumps(details, ensure_ascii=False), anonymise, horodatage))
    eid = cur.lastrowid
    conn.commit()
    cur.close()
    _map(conn, "circulation", cle, eid)
    return eid
