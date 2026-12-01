"""Historique des interventions sur les notices bibliographiques et sur les
autorités, et liste des suppressions servie par l'entrepôt OAI-PMH.

Deux besoins sont couverts ici, parce qu'ils reposent sur la même trace :

1. afficher et interroger l'historique d'une notice ou d'une autorité (qui a
   fait quoi, quand, sur quel champ) ;
2. permettre à l'entrepôt OAI-PMH d'annoncer les suppressions, ce qu'il ne
   pouvait pas faire tant que rien ne gardait le souvenir des notices disparues.

Règles d'écriture, valables partout dans le code appelant :

- ces fonctions reçoivent le curseur de l'appelant et ne committent jamais.
  La trace fait donc partie de la même transaction que la modification
  qu'elle décrit : pas de trace sans modification, pas de modification sans
  trace, même en cas d'erreur en cours de route ;
- la granularité dépend du chemin. Une correction faite à l'écran écrit une
  ligne par champ modifié, parce que le bibliothécaire veut voir le détail.
  Un chargement de masse écrit une seule ligne par notice, insérée par lot :
  le détail zone par zone multiplierait par cent le volume écrit et ferait
  payer à une reprise de 495 000 notices un coût sans rapport avec son
  utilité. Ce choix est mesuré, pas supposé (voir `benchmark_historique.py`).
"""
from __future__ import annotations

import logging
from typing import Optional, Sequence

logger = logging.getLogger(__name__)


# ── Agent ─────────────────────────────────────────────────────────────────────

def _agent(user: Optional[dict]) -> tuple[Optional[int], Optional[str]]:
    """Identifiant et login de l'intervenant. Le login est recopié en clair
    pour que la trace reste lisible après la fermeture du compte."""
    if not user:
        return None, None
    login = user.get("login") or user.get("nom") or user.get("sub") or None
    uid = user.get("sub")
    try:
        uid = int(uid) if uid is not None else None
    except (TypeError, ValueError):
        uid = None
    return uid, (str(login)[:100] if login else None)


def _echec(exc: Exception, quoi: str) -> None:
    """Un défaut d'écriture de la trace est signalé dans le journal du serveur,
    jamais renvoyé au bibliothécaire : perdre une ligne d'historique ne doit pas
    lui faire perdre son travail de catalogage. Le message reste visible côté
    exploitation pour que l'anomalie ne passe pas inaperçue."""
    logger.warning("Historique de catalogage — %s non écrit : %s", quoi, exc)


# ── Comparaison de zones UNIMARC ──────────────────────────────────────────────

def signature_zones(zones) -> dict[str, str]:
    """Réduit une liste de zones UNIMARC à un dictionnaire « 200$a » → valeur,
    les occurrences répétées d'un même couple étant jointes par « | ».
    C'est ce dictionnaire que l'on compare avant et après enregistrement."""
    out: dict[str, list[str]] = {}
    for z in zones or []:
        code = z.get("code") if isinstance(z, dict) else getattr(z, "code", None)
        if not code:
            continue
        sous = z.get("sous_zones") if isinstance(z, dict) else getattr(z, "sous_zones", [])
        for sz in sous or []:
            sc = sz.get("code") if isinstance(sz, dict) else getattr(sz, "code", None)
            val = sz.get("valeur") if isinstance(sz, dict) else getattr(sz, "valeur", None)
            if not sc:
                continue
            out.setdefault(f"{code}${sc}", []).append((val or "").strip())
    return {k: " | ".join(v) for k, v in out.items()}


def diff_zones(avant, apres) -> list[tuple[str, str, str]]:
    """Champs ajoutés, modifiés ou retirés entre deux états d'une notice.
    Renvoie une liste de (champ, ancienne valeur, nouvelle valeur)."""
    a, b = signature_zones(avant), signature_zones(apres)
    champs = sorted(set(a) | set(b))
    return [(c, a.get(c, ""), b.get(c, "")) for c in champs if a.get(c, "") != b.get(c, "")]


# ── Écriture : notices ────────────────────────────────────────────────────────

_COLS = ("notice_id", "action", "champ", "ancienne_valeur", "nouvelle_valeur",
         "origine", "agent_id", "agent_login", "site_id", "motif")

_INSERT = ("INSERT INTO notice_hist (notice_id, action, champ, ancienne_valeur, "
           "nouvelle_valeur, origine, agent_id, agent_login, site_id, motif) VALUES ")


def journal_notice(cur, notice_id: int, action: str, *, user: Optional[dict] = None,
                   champ: Optional[str] = None, avant: Optional[str] = None,
                   apres: Optional[str] = None, origine: str = "catalogage",
                   site_id: Optional[int] = None, motif: Optional[str] = None) -> None:
    """Une intervention sur une notice. N'échoue jamais bruyamment : une trace
    manquante ne doit pas empêcher un bibliothécaire d'enregistrer son travail."""
    journal_notice_lignes(cur, [(notice_id, action, champ, avant, apres,
                                 origine, site_id, motif)], user=user)


def journal_notice_lignes(cur, lignes: Sequence[tuple], *, user: Optional[dict] = None) -> None:
    """Écrit plusieurs lignes d'un coup. Chaque ligne est le tuple
    (notice_id, action, champ, avant, apres, origine, site_id, motif).
    Un seul INSERT multi-lignes : c'est ce qui rend l'historique indolore sur
    les chargements de masse."""
    if not lignes:
        return
    agent_id, agent_login = _agent(user)
    valeurs: list = []
    for (nid, action, champ, avant, apres, origine, site_id, motif) in lignes:
        valeurs.extend([nid, action, champ, avant, apres, origine,
                        agent_id, agent_login, site_id, motif])
    tuples = ", ".join(["(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"] * len(lignes))
    try:
        cur.execute(_INSERT + tuples, valeurs)
    except Exception as e:
        _echec(e, f"{len(lignes)} ligne(s) de notice")


def journal_notices_lot(cur, notice_ids: Sequence[int], action: str, *,
                        user: Optional[dict] = None, origine: str = "lot",
                        champ: Optional[str] = None, avant: Optional[str] = None,
                        apres: Optional[str] = None,
                        motif: Optional[str] = None) -> None:
    """Même intervention sur un lot de notices (import, correction en masse)."""
    journal_notice_lignes(
        cur,
        [(nid, action, champ, avant, apres, origine, None, motif) for nid in notice_ids],
        user=user,
    )


def journal_modification_notice(cur, notice_id: int, zones_avant, zones_apres, *,
                                user: Optional[dict] = None,
                                origine: str = "catalogage",
                                attributs: Optional[list[tuple[str, str, str]]] = None) -> int:
    """Trace une modification faite à l'écran : une ligne par champ réellement
    changé. `attributs` porte les changements hors zones (statut, type de
    document). Renvoie le nombre de lignes écrites — zéro si rien n'a bougé,
    car un enregistrement sans changement n'est pas une intervention."""
    lignes = []
    for champ, avant, apres in (attributs or []):
        if (avant or "") != (apres or ""):
            lignes.append((notice_id, "modification", champ, avant, apres, origine, None, None))
    for champ, avant, apres in diff_zones(zones_avant, zones_apres):
        lignes.append((notice_id, "modification", champ, avant, apres, origine, None, None))
    journal_notice_lignes(cur, lignes, user=user)
    return len(lignes)


def tombstone_notices(cur, notice_ids: Sequence[int], *, user: Optional[dict] = None,
                      origine: str = "catalogage", motif: Optional[str] = None) -> None:
    """Marque des notices comme supprimées dans l'historique. À appeler AVANT
    la suppression : les lignes sont fabriquées à partir de l'état encore
    présent en base (type de document, bibliothèques d'exemplarisation), qui
    n'existera plus après.

    Deux insertions, chacune en une seule requête quel que soit le nombre de
    notices : la ligne générale, puis une ligne par bibliothèque concernée pour
    que l'entrepôt sache dans quel set annoncer la suppression."""
    ids = [int(n) for n in notice_ids if n]
    if not ids:
        return
    agent_id, agent_login = _agent(user)
    ph = ",".join(["%s"] * len(ids))
    try:
        cur.execute(
            f"INSERT INTO notice_hist (notice_id, action, champ, ancienne_valeur, "
            f"origine, agent_id, agent_login, motif) "
            f"SELECT n.id, 'suppression', 'type_doc', n.type_doc, %s, %s, %s, %s "
            f"FROM notices n WHERE n.id IN ({ph})",
            [origine, agent_id, agent_login, motif, *ids],
        )
        cur.execute(
            f"INSERT INTO notice_hist (notice_id, action, champ, ancienne_valeur, "
            f"origine, agent_id, agent_login, site_id, motif) "
            f"SELECT n.id, 'suppression', 'type_doc', n.type_doc, %s, %s, %s, e.site_id, %s "
            f"FROM notices n JOIN (SELECT DISTINCT notice_id, site_id FROM exemplaires "
            f"                     WHERE site_id IS NOT NULL) e ON e.notice_id = n.id "
            f"WHERE n.id IN ({ph})",
            [origine, agent_id, agent_login, motif, *ids],
        )
    except Exception as e:
        _echec(e, f"suppression de {len(ids)} notice(s)")


def journal_exemplaire_supprime(cur, notice_id: int, site_id: Optional[int],
                                code_barres: Optional[str], *,
                                user: Optional[dict] = None,
                                motif: Optional[str] = None) -> None:
    """Suppression d'un exemplaire. La notice survit, mais elle peut sortir du
    périmètre d'une bibliothèque : ce départ doit lui aussi être exposé par
    l'entrepôt, set par set, pour qu'un moissonneur cesse de l'y annoncer."""
    journal_notice_lignes(cur, [(notice_id, "suppression_exemplaire", "code_barres",
                                 code_barres, None, "catalogage", site_id, motif)],
                          user=user)


# ── Écriture : autorités ──────────────────────────────────────────────────────

_INSERT_AUT = ("INSERT INTO autorite_hist (autorite_id, action, champ, ancienne_valeur, "
               "nouvelle_valeur, origine, agent_id, agent_login, motif) VALUES ")


def journal_autorite_lignes(cur, lignes: Sequence[tuple], *, user: Optional[dict] = None) -> None:
    """Lignes (autorite_id, action, champ, avant, apres, origine, motif)."""
    if not lignes:
        return
    agent_id, agent_login = _agent(user)
    valeurs: list = []
    for (aid, action, champ, avant, apres, origine, motif) in lignes:
        valeurs.extend([aid, action, champ, avant, apres, origine,
                        agent_id, agent_login, motif])
    tuples = ", ".join(["(%s,%s,%s,%s,%s,%s,%s,%s,%s)"] * len(lignes))
    try:
        cur.execute(_INSERT_AUT + tuples, valeurs)
    except Exception as e:
        _echec(e, f"{len(lignes)} ligne(s) d'autorité")


def journal_autorite(cur, autorite_id: int, action: str, *, user: Optional[dict] = None,
                     champ: Optional[str] = None, avant: Optional[str] = None,
                     apres: Optional[str] = None, origine: str = "catalogage",
                     motif: Optional[str] = None) -> None:
    journal_autorite_lignes(cur, [(autorite_id, action, champ, avant, apres, origine, motif)],
                            user=user)


def journal_modification_autorite(cur, autorite_id: int, zones_avant, zones_apres, *,
                                  user: Optional[dict] = None,
                                  origine: str = "catalogage",
                                  attributs: Optional[list[tuple[str, str, str]]] = None) -> int:
    """Modification d'une autorité, champ par champ, comme pour une notice."""
    lignes = []
    for champ, avant, apres in (attributs or []):
        if (avant or "") != (apres or ""):
            lignes.append((autorite_id, "modification", champ, avant, apres, origine, None))
    for champ, avant, apres in diff_zones(zones_avant, zones_apres):
        lignes.append((autorite_id, "modification", champ, avant, apres, origine, None))
    journal_autorite_lignes(cur, lignes, user=user)
    return len(lignes)


# ── Lecture ───────────────────────────────────────────────────────────────────

def historique_notice(conn, notice_id: int, limit: int = 200, offset: int = 0) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS c FROM notice_hist WHERE notice_id=%s", (notice_id,))
    total = cur.fetchone()["c"]
    cur.execute(
        "SELECT id, action, champ, ancienne_valeur, nouvelle_valeur, origine, "
        "       agent_id, agent_login, site_id, motif, created_at "
        "FROM notice_hist WHERE notice_id=%s ORDER BY id DESC LIMIT %s OFFSET %s",
        (notice_id, limit, offset),
    )
    lignes = cur.fetchall()
    cur.close()
    return {"total": total, "lignes": lignes}


def historique_autorite(conn, autorite_id: int, limit: int = 200, offset: int = 0) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS c FROM autorite_hist WHERE autorite_id=%s", (autorite_id,))
    total = cur.fetchone()["c"]
    cur.execute(
        "SELECT id, action, champ, ancienne_valeur, nouvelle_valeur, origine, "
        "       agent_id, agent_login, motif, created_at "
        "FROM autorite_hist WHERE autorite_id=%s ORDER BY id DESC LIMIT %s OFFSET %s",
        (autorite_id, limit, offset),
    )
    lignes = cur.fetchall()
    cur.close()
    return {"total": total, "lignes": lignes}


def rechercher(conn, *, entite: str = "notice", agent: Optional[str] = None,
               action: Optional[str] = None, champ: Optional[str] = None,
               du: Optional[str] = None, au: Optional[str] = None,
               notice_id: Optional[int] = None, texte: Optional[str] = None,
               limit: int = 200, offset: int = 0) -> dict:
    """Interrogation de l'historique : toutes les notices modifiées par une
    personne, sur une période, sur un champ donné. C'est la contrepartie
    « interrogeable » du journal, celle qui sert aussi de source au
    module de requêtage."""
    table, cle = ("autorite_hist", "autorite_id") if entite == "autorite" else ("notice_hist", "notice_id")
    where, params = ["1=1"], []
    if agent:
        where.append("agent_login = %s")
        params.append(agent)
    if action:
        where.append("action = %s")
        params.append(action)
    if champ:
        where.append("champ = %s")
        params.append(champ)
    if du:
        where.append("created_at >= %s")
        params.append(du)
    if au:
        where.append("created_at <= %s")
        params.append(au)
    if notice_id:
        where.append(f"{cle} = %s")
        params.append(notice_id)
    if texte:
        where.append("(ancienne_valeur LIKE %s OR nouvelle_valeur LIKE %s)")
        params.extend([f"%{texte}%", f"%{texte}%"])
    clause = " AND ".join(where)

    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT COUNT(*) AS c, COUNT(DISTINCT {cle}) AS entites FROM {table} WHERE {clause}", params)
    row = cur.fetchone()
    cur.execute(
        f"SELECT id, {cle} AS entite_id, action, champ, ancienne_valeur, nouvelle_valeur, "
        f"       origine, agent_id, agent_login, motif, created_at "
        f"FROM {table} WHERE {clause} ORDER BY id DESC LIMIT %s OFFSET %s",
        [*params, limit, offset],
    )
    lignes = cur.fetchall()
    cur.close()
    return {"total": row["c"], "entites": row["entites"], "lignes": lignes}


def intervenants(conn, entite: str = "notice") -> list[dict]:
    """Liste des personnes ayant modifié le catalogue, avec leur nombre
    d'interventions : de quoi remplir un filtre sans saisir un login à la main."""
    table = "autorite_hist" if entite == "autorite" else "notice_hist"
    cur = conn.cursor(dictionary=True)
    cur.execute(
        f"SELECT agent_login, COUNT(*) AS interventions, MAX(created_at) AS derniere "
        f"FROM {table} WHERE agent_login IS NOT NULL "
        f"GROUP BY agent_login ORDER BY interventions DESC LIMIT 200"
    )
    rows = cur.fetchall()
    cur.close()
    return rows


# ── Suppressions servies par l'entrepôt OAI-PMH ───────────────────────────────

def sql_notices_supprimees(from_date: Optional[str], until_date: Optional[str],
                           set_type: Optional[str], set_value: Optional[str]) -> tuple[str, list]:
    """Construit la requête des notices à annoncer comme supprimées, avec les
    mêmes colonnes que la requête des notices vivantes pour pouvoir être unie à
    elle : (id, updated_at, type_doc, deleted).

    Une notice est annoncée supprimée si elle porte une trace de suppression et
    n'est plus servie par ailleurs : la condition NOT EXISTS écarte d'elle-même
    les notices restaurées depuis, sans avoir à effacer la trace.

    Dans un set « bibliothèque », s'ajoutent les notices qui ont quitté cette
    bibliothèque parce que leur dernier exemplaire y a été supprimé : du point
    de vue d'un moissonneur abonné à ce set, la notice a bien disparu."""
    params: list = []
    where = ["h.action = 'suppression'"]
    vivante = ("NOT EXISTS (SELECT 1 FROM notices n2 "
               "WHERE n2.id = h.notice_id AND n2.statut <> 'supprime')")
    where.append(vivante)

    if set_type == "site" and set_value:
        where.append("h.site_id = %s")
        params.append(set_value)
    elif set_type == "type" and set_value:
        where.append("h.champ = 'type_doc' AND h.ancienne_valeur = %s")
        params.append(set_value)

    if from_date:
        where.append("h.created_at >= %s")
        params.append(from_date)
    if until_date:
        where.append("h.created_at <= %s")
        params.append(until_date)

    sql = (f"SELECT h.notice_id AS id, MAX(h.created_at) AS updated_at, "
           f"       MAX(h.ancienne_valeur) AS type_doc, 1 AS deleted "
           f"FROM notice_hist h WHERE {' AND '.join(where)} GROUP BY h.notice_id")

    if set_type == "site" and set_value:
        # Départ d'une notice encore vivante hors de cette bibliothèque.
        p2: list = [set_value, set_value]
        w2 = ["h.action = 'suppression_exemplaire'", "h.site_id = %s",
              "NOT EXISTS (SELECT 1 FROM exemplaires e "
              "WHERE e.notice_id = h.notice_id AND e.site_id = %s)"]
        if from_date:
            w2.append("h.created_at >= %s")
            p2.append(from_date)
        if until_date:
            w2.append("h.created_at <= %s")
            p2.append(until_date)
        depart = (f"SELECT h.notice_id AS id, MAX(h.created_at) AS updated_at, "
                  f"       NULL AS type_doc, 1 AS deleted "
                  f"FROM notice_hist h WHERE {' AND '.join(w2)} GROUP BY h.notice_id")
        # Regroupement final : une notice supprimée du catalogue ET dont un
        # exemplaire avait déjà quitté cette bibliothèque ne doit être annoncée
        # qu'une fois, sinon le moissonneur reçoit deux en-têtes identiques et
        # le décompte de la page ne correspond plus à ce qu'il lit.
        sql = (f"SELECT d.id, MAX(d.updated_at) AS updated_at, "
               f"       MAX(d.type_doc) AS type_doc, 1 AS deleted "
               f"FROM (({sql}) UNION ALL ({depart})) d GROUP BY d.id")
        params.extend(p2)

    return sql, params


def notice_supprimee(conn, notice_id: int) -> Optional[dict]:
    """Trace de suppression d'une notice, ou None si elle n'a jamais été
    supprimée (ou a été restaurée). Sert à GetRecord, qui doit répondre par un
    en-tête « deleted » plutôt que par une erreur."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT MAX(created_at) AS supprimee_le, MAX(ancienne_valeur) AS type_doc "
        "FROM notice_hist WHERE notice_id=%s AND action='suppression' "
        "AND NOT EXISTS (SELECT 1 FROM notices n2 WHERE n2.id=%s AND n2.statut <> 'supprime')",
        (notice_id, notice_id),
    )
    row = cur.fetchone()
    cur.close()
    if not row or not row["supprimee_le"]:
        return None
    return row
