"""Résolveur de liens : conduire le lecteur du signalement au texte intégral.

Le catalogue signale un titre ; l'accès, lui, dépend des bouquets souscrits, de
la période couverte, de l'embargo éventuel et de la sélection opérée par la
bibliothèque. Ce module répond à deux questions.

« Ai-je accès à ce titre ? »
    Pour une notice du catalogue, quels bouquets actifs la couvrent, et par quel
    lien. C'est ce qui alimente la mention d'accès du catalogue public.

« Ai-je accès à cette référence ? »
    Pour une citation venue de l'extérieur, décrite par ses identifiants et son
    année, même réponse. C'est la fonction attendue d'un résolveur de liens
    interrogé par une adresse normalisée.

Trois règles gouvernent la réponse, et aucune n'est facultative.

**Seuls les bouquets actifs et non périmés comptent.** Un bouquet en test ne
s'adresse qu'aux professionnels ; un bouquet dont la date de fin est passée ne
donne plus accès à rien.

**Seuls les titres sélectionnés et non retirés comptent.** Un bouquet acheté au
titre ne couvre que sa sélection ; un titre retiré de la liste du fournisseur
n'est plus accessible, même si la notice existe toujours.

**La période demandée doit tomber dans la couverture.** Sans ce contrôle, on
promettrait au lecteur un article de 1985 dans un bouquet qui commence en 2010.

Une quatrième information accompagne l'accès sans jamais le refuser : le nombre
d'accès simultanés que le contrat autorise, lu sur la licence en vigueur du
bouquet. C'est une limite imposée par l'éditeur, dont le décompte se fait chez
lui ; l'application la transmet pour que le lecteur comprenne un refus venu de la
plateforme, et n'en tire aucune décision de son côté.
"""

import re
from datetime import date

from services.re_licences import SQL_ACCES_SIMULTANES, libelle_acces_simultanes

# ── Couverture et embargo ─────────────────────────────────────────────────────

_ANNEE = re.compile(r"(1[5-9]\d{2}|20\d{2}|21\d{2})")
# Syntaxe d'embargo de la norme KBART : un type, une durée, une unité.
_EMBARGO = re.compile(r"^\s*([PR])\s*(\d+)\s*([DMY])\s*$", re.I)

_JOURS = {"D": 1, "M": 30, "Y": 365}


def annee(valeur):
    """Extrait une année d'un champ de date KBART, qui n'est pas toujours une date.

    Les fichiers portent « 2019 », « 2019-04-01 », « avr. 2019 », voire un
    intervalle. On ne cherche donc qu'une année plausible.
    """
    if valeur is None:
        return None
    m = _ANNEE.search(str(valeur))
    return int(m.group(1)) if m else None


def lire_embargo(valeur):
    """Traduit un embargo KBART en dictionnaire exploitable.

    L'embargo décrit la fenêtre RÉELLEMENT accessible, et le type dit de quel
    côté elle se situe.

    ``R`` : la fenêtre est la période récente. ``R3Y`` signifie que les trois
    dernières années sont accessibles, et rien avant.

    ``P`` : la fenêtre est l'archive. ``P3Y`` signifie que tout ce qui a plus de
    trois ans est accessible, et rien de plus récent.

    Cette lecture est établie sur les fichiers de Cairn, dont le modèle est connu
    et sert de vérification : Cairn publie deux lignes par revue, l'une payante
    portant ``R3Y`` — l'abonnement donne les trois dernières années — et l'autre
    gratuite portant ``P3Y`` — le libre accès porte sur l'antériorité. Une lecture
    inverse ferait répondre au lecteur le contraire de la vérité.

    Renvoie None si le champ est vide ou illisible : un embargo qu'on ne sait pas
    lire ne doit jamais restreindre un accès, sinon une syntaxe exotique priverait
    le lecteur d'un texte auquel la bibliothèque est abonnée.
    """
    if not valeur:
        return None
    m = _EMBARGO.match(str(valeur))
    if not m:
        return None
    type_, duree, unite = m.group(1).upper(), int(m.group(2)), m.group(3).upper()
    return {"type": type_, "duree": duree, "unite": unite,
            "jours": duree * _JOURS[unite],
            "libelle": _libelle_embargo(type_, duree, unite)}


def _libelle_embargo(type_, duree, unite):
    mot = {"D": "jour", "M": "mois", "Y": "an" if duree == 1 else "ans"}[unite]
    if unite == "M":
        duree_txt = f"{duree} mois"
    else:
        duree_txt = f"{duree} {mot}" + ("s" if unite == "D" and duree > 1 else "")
    if type_ == "R":
        return f"seuls les {duree_txt} les plus récents sont accessibles"
    return f"les {duree_txt} les plus récents ne sont pas accessibles"


def fenetre_accessible(titre, aujourdhui=None):
    """Bornes d'années réellement accessibles pour un titre, embargo compris.

    Renvoie (debut, fin) où None signifie « pas de borne ». Sert autant au
    contrôle qu'à l'affichage : le lecteur voit la période sur laquelle il peut
    compter, pas celle que le fournisseur annonce.
    """
    ref = aujourdhui or date.today()
    debut = annee(titre.get("date_first_issue_online")) \
        or annee(titre.get("date_monograph_published_online")) \
        or annee(titre.get("date_monograph_published_print"))
    fin = annee(titre.get("date_last_issue_online"))

    emb = lire_embargo(titre.get("embargo_info"))
    if emb:
        annees = max(1, round(emb["jours"] / 365)) if emb["unite"] != "Y" else emb["duree"]
        mur = ref.year - annees
        if emb["type"] == "R":
            # Fenêtre récente : l'accès commence au mur et court jusqu'à maintenant.
            debut = mur if debut is None else max(debut, mur)
        else:
            # Archive : l'accès s'arrête au mur, qui avance avec le temps.
            fin = mur if fin is None else min(fin, mur)
    return debut, fin


def couvre(titre, an, aujourdhui=None):
    """Le titre couvre-t-il l'année demandée ?

    Une année absente vaut « on ne sait pas » et ne disqualifie pas : le lecteur
    qui cherche une revue sans préciser d'année doit voir l'accès.
    """
    if an is None:
        return True
    debut, fin = fenetre_accessible(titre, aujourdhui)
    if debut is not None and an < debut:
        return False
    if fin is not None and an > fin:
        return False
    return True


# ── Rapprochement des titres et des notices locales ───────────────────────────

def _normaliser_identifiant(v):
    return re.sub(r"[^0-9xX]", "", str(v or "")).upper() or None


def rapprocher_notices(conn, bouquet_id=None, limite=None):
    """Rattache les titres des bouquets aux notices du catalogue local.

    Trois voies, de la plus sûre à la moins sûre : le PPN du catalogue collectif
    fourni par la base de connaissance nationale, puis l'ISSN, puis l'ISBN. Aucun
    rapprochement sur le titre : sur des dizaines de milliers de lignes il
    produirait des faux positifs qu'aucun bibliothécaire ne pourrait relire.

    Ne touche jamais un rattachement déjà posé : un lien vérifié à la main ne doit
    pas être défait par un traitement de masse.
    """
    ou = ["t.notice_id IS NULL", "t.retire = 0"]
    params = []
    if bouquet_id:
        ou.append("t.bouquet_id = %s")
        params.append(bouquet_id)
    where = "WHERE " + " AND ".join(ou)

    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT t.id, t.best_ppn, t.print_identifier, t.online_identifier
                    FROM re_titres t {where}
                    ORDER BY t.id {'LIMIT %s' if limite else ''}""",
                params + ([limite] if limite else []))
    candidats = cur.fetchall()

    comptes = {"examines": len(candidats), "par_ppn": 0, "par_issn": 0, "par_isbn": 0}
    maj = conn.cursor()
    for t in candidats:
        nid = None
        if t["best_ppn"]:
            nid = _notice_par_zone(cur, "003", t["best_ppn"])
            if nid:
                comptes["par_ppn"] += 1
        if nid is None:
            for ident in (t["online_identifier"], t["print_identifier"]):
                norm = _normaliser_identifiant(ident)
                if not norm:
                    continue
                nid = _notice_par_zone(cur, "011", norm, normaliser=True)
                if nid:
                    comptes["par_issn"] += 1
                    break
                nid = _notice_par_zone(cur, "010", norm, normaliser=True)
                if nid:
                    comptes["par_isbn"] += 1
                    break
        if nid:
            maj.execute("UPDATE re_titres SET notice_id = %s WHERE id = %s", (nid, t["id"]))
    conn.commit()
    maj.close()
    cur.close()
    comptes["rattaches"] = comptes["par_ppn"] + comptes["par_issn"] + comptes["par_isbn"]
    return comptes


def _notice_par_zone(cur, zone, valeur, normaliser=False):
    """Première notice valide portant cette valeur dans la zone indiquée."""
    if normaliser:
        # Les identifiants sont saisis avec ou sans tiret : on compare le nu.
        cur.execute("""SELECT z.notice_id FROM zones z
                       JOIN sous_zones sz ON sz.zone_id = z.id
                       JOIN notices n ON n.id = z.notice_id
                       WHERE z.code = %s AND sz.code = 'a' AND n.statut = 'valide'
                         AND UPPER(REPLACE(REPLACE(REPLACE(sz.valeur,'-',''),' ',''),'.','')) = %s
                       ORDER BY z.notice_id LIMIT 1""", (zone, valeur))
    else:
        cur.execute("""SELECT z.notice_id FROM zones z
                       JOIN sous_zones sz ON sz.zone_id = z.id
                       JOIN notices n ON n.id = z.notice_id
                       WHERE z.code = %s AND sz.code = 'a' AND n.statut = 'valide'
                         AND sz.valeur LIKE %s
                       ORDER BY z.notice_id LIMIT 1""", (zone, f"%{valeur}%"))
    row = cur.fetchone()
    return row["notice_id"] if row else None


# ── Résolution ────────────────────────────────────────────────────────────────

# Un bouquet ne donne accès que s'il est actif et dans sa période de validité.
_BOUQUETS_OUVERTS = """
    b.statut = 'actif'
    AND (b.date_debut IS NULL OR b.date_debut <= CURDATE())
    AND (b.date_fin  IS NULL OR b.date_fin  >= CURDATE())
"""


def lien_servi(ligne):
    """Adresse réellement proposée au lecteur, selon la modalité d'accès du bouquet.

    Seul le serveur mandataire inverse transforme le lien : il faut préfixer
    l'adresse de la ressource pour que la reconnaissance de l'établissement opère
    depuis l'extérieur. La reconnaissance par adresse, l'authentification
    centralisée et la fédération d'identité agissent en amont et laissent le lien
    inchangé.
    """
    url = ligne.get("title_url")
    if not url:
        return None
    if ligne.get("mode_acces") == "proxy_inverse" and ligne.get("url_proxy"):
        return ligne["url_proxy"].rstrip("/") + "/login?url=" + url
    return url


def _lignes_vers_acces(lignes, an, aujourdhui=None):
    """Transforme des lignes de titres en accès, du meilleur au moins bon.

    L'ordre est la priorité du bouquet puis la profondeur de couverture : le texte
    intégral passe devant un simple dépouillement, et un bouquet dont la
    bibliothèque a réglé la priorité plus haut passe devant les autres.
    """
    acces = []
    for l in lignes:
        if not couvre(l, an, aujourdhui):
            continue
        debut, fin = fenetre_accessible(l, aujourdhui)
        emb = lire_embargo(l.get("embargo_info"))
        acces.append({
            # L'identifiant de la LIGNE, pas seulement du bouquet : c'est lui qui
            # permet au lecteur de signaler l'erreur sur le titre exact.
            "titre_id": l.get("id"),
            "bouquet_id": l["bouquet_id"],
            "bouquet": l.get("bouquet_affiche") or l.get("bouquet_nom"),
            "fournisseur": l.get("fournisseur_nom"),
            "titre": l["publication_title"],
            "url": lien_servi(l),
            "mode_acces": l.get("mode_acces") or "non_precise",
            "note_acces": l.get("note_acces"),
            "profondeur": l.get("coverage_depth"),
            "libre_acces": (l.get("access_type") or "").upper() == "F",
            "annee_debut": debut,
            "annee_fin": fin,
            "embargo": emb["libelle"] if emb else None,
            # Limite contractuelle, reprise du livre numérique où elle s'affiche
            # déjà à côté de l'exemplaire : un nombre, et la phrase qui le dit.
            # Nulle quand le contrat est muet, l'écran n'ayant alors rien à
            # annoncer au lecteur.
            "acces_simultanes": (int(l["acces_simultanes"])
                                 if l.get("acces_simultanes") is not None else None),
            "acces_simultanes_libelle": libelle_acces_simultanes(
                l.get("acces_simultanes")),
            "priorite": l.get("priorite") or 0,
        })
    acces.sort(key=lambda a: (-a["priorite"],
                              0 if a["profondeur"] == "fulltext" else 1,
                              a["bouquet"] or ""))
    return acces


def acces_pour_notice(conn, notice_id, an=None, inclure_test=False, aujourdhui=None):
    """Accès électroniques d'une notice du catalogue local."""
    statuts = "b.statut IN ('actif','en_test')" if inclure_test else _BOUQUETS_OUVERTS
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT t.*, b.id AS bouquet_id, b.nom AS bouquet_nom,
               b.nom_affiche AS bouquet_affiche, b.priorite, b.mode_acces,
               b.url_proxy, b.note_acces, f.nom AS fournisseur_nom,
               {SQL_ACCES_SIMULTANES} AS acces_simultanes
        FROM re_titres t
        JOIN re_bouquets b ON b.id = t.bouquet_id
        LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id
        WHERE t.notice_id = %s AND t.retire = 0 AND t.selectionne = 1 AND {statuts}
    """, (notice_id,))
    lignes = cur.fetchall()
    cur.close()
    return _lignes_vers_acces(lignes, an, aujourdhui)


def resoudre(conn, *, issn=None, isbn=None, titre=None, annee_demandee=None,
             inclure_test=False, aujourdhui=None):
    """Accès électroniques d'une référence décrite par ses identifiants.

    C'est le point d'entrée du résolveur de liens. L'identifiant est préféré au
    titre, et le titre n'est utilisé qu'à défaut, sur une correspondance exacte :
    un rapprochement approximatif produirait des liens faux, ce qui est pire que
    pas de lien.
    """
    statuts = "b.statut IN ('actif','en_test')" if inclure_test else _BOUQUETS_OUVERTS
    conditions, params = [], []
    for ident in (issn, isbn):
        norm = _normaliser_identifiant(ident)
        if norm:
            conditions.append(
                "UPPER(REPLACE(REPLACE(t.print_identifier,'-',''),' ','')) = %s "
                "OR UPPER(REPLACE(REPLACE(t.online_identifier,'-',''),' ','')) = %s")
            params += [norm, norm]
    if not conditions and titre:
        conditions.append("t.publication_title = %s")
        params.append(titre.strip())
    if not conditions:
        return []

    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT t.*, b.id AS bouquet_id, b.nom AS bouquet_nom,
               b.nom_affiche AS bouquet_affiche, b.priorite, b.mode_acces,
               b.url_proxy, b.note_acces, f.nom AS fournisseur_nom,
               {SQL_ACCES_SIMULTANES} AS acces_simultanes
        FROM re_titres t
        JOIN re_bouquets b ON b.id = t.bouquet_id
        LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id
        WHERE ({' OR '.join(conditions)})
          AND t.retire = 0 AND t.selectionne = 1 AND {statuts}
    """, params)
    lignes = cur.fetchall()
    cur.close()
    return _lignes_vers_acces(lignes, annee_demandee, aujourdhui)


def acces_par_notices(conn, notice_ids, aujourdhui=None):
    """Présence d'un accès pour un lot de notices, en une seule requête.

    Sert aux listes de résultats : appeler ``acces_pour_notice`` pour chacune des
    cinquante lignes d'une page produirait cinquante requêtes.
    """
    if not notice_ids:
        return {}
    marques = ",".join(["%s"] * len(notice_ids))
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT t.*, b.id AS bouquet_id, b.nom AS bouquet_nom,
               b.nom_affiche AS bouquet_affiche, b.priorite, b.mode_acces,
               b.url_proxy, b.note_acces, f.nom AS fournisseur_nom,
               {SQL_ACCES_SIMULTANES} AS acces_simultanes
        FROM re_titres t
        JOIN re_bouquets b ON b.id = t.bouquet_id
        LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id
        WHERE t.notice_id IN ({marques})
          AND t.retire = 0 AND t.selectionne = 1 AND {_BOUQUETS_OUVERTS}
    """, list(notice_ids))
    par_notice = {}
    for l in cur.fetchall():
        par_notice.setdefault(l["notice_id"], []).append(l)
    cur.close()
    return {nid: _lignes_vers_acces(lignes, None, aujourdhui)
            for nid, lignes in par_notice.items()}


# ── Listes de ressources pour le catalogue public ─────────────────────────────

def liste_ressources(conn, *, lettre=None, recherche=None, discipline=None,
                     page=1, par_page=100):
    """Liste alphabétique ou thématique des ressources accessibles.

    La discipline est lue dans les champs locaux du bouquet, sous la clé
    « discipline » : c'est la bibliothèque qui la renseigne, la base de
    connaissance nationale ne la porte pas.
    """
    ou = ["t.retire = 0", "t.selectionne = 1", _BOUQUETS_OUVERTS.strip()]
    params = []
    if lettre:
        ou.append("t.publication_title LIKE %s")
        params.append(f"{lettre}%")
    if recherche:
        ou.append("(t.publication_title LIKE %s OR t.publisher_name LIKE %s)")
        params += [f"%{recherche}%"] * 2
    if discipline:
        ou.append("""EXISTS (SELECT 1 FROM re_champs_locaux cl
                            WHERE cl.portee = 'bouquet' AND cl.cible_id = b.id
                              AND cl.cle = 'discipline' AND cl.valeur = %s)""")
        params.append(discipline)
    where = "WHERE " + " AND ".join(ou)

    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT COUNT(DISTINCT t.publication_title) AS total
                    FROM re_titres t JOIN re_bouquets b ON b.id = t.bouquet_id {where}""",
                params)
    total = cur.fetchone()["total"]
    cur.execute(f"""
        SELECT MIN(t.id) AS id, t.publication_title, MAX(t.publisher_name) AS publisher_name,
               MIN(t.date_first_issue_online) AS depuis, MAX(t.date_last_issue_online) AS jusqu_a,
               COUNT(DISTINCT b.id) AS nb_bouquets,
               MAX(t.notice_id) AS notice_id
        FROM re_titres t JOIN re_bouquets b ON b.id = t.bouquet_id
        {where}
        GROUP BY t.publication_title
        ORDER BY t.publication_title
        LIMIT %s OFFSET %s""", params + [par_page, (page - 1) * par_page])
    rows = cur.fetchall()
    cur.close()
    return {"total": total, "page": page, "par_page": par_page, "ressources": rows}


def disciplines(conn):
    """Disciplines déclarées en champ local, avec le nombre de bouquets actifs."""
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT cl.valeur AS discipline, COUNT(DISTINCT b.id) AS nb_bouquets
                    FROM re_champs_locaux cl
                    JOIN re_bouquets b ON b.id = cl.cible_id
                    WHERE cl.portee = 'bouquet' AND cl.cle = 'discipline'
                      AND cl.valeur IS NOT NULL AND cl.valeur <> ''
                      AND {_BOUQUETS_OUVERTS}
                    GROUP BY cl.valeur ORDER BY cl.valeur""")
    rows = cur.fetchall()
    cur.close()
    return rows
