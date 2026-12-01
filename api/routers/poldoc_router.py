"""
Module Politique documentaire — enveloppes budgétaires, objectifs, suivi d'exécution.
Les critères des enveloppes sont paramétrables (JSON) sur n'importe quel champ exemplaire.

Ce routeur porte aussi la gestion des crédits : exercices budgétaires et leurs
règles d'ouverture, devise de chaque ligne, transferts de crédits entre deux
enveloppes et chargement des dotations depuis un fichier tableur. Les décisions
correspondantes — refuser, rejeter, autoriser — sont dans `services.poldoc_budget`
pour rester testables sans base ; ce fichier lit, écrit et journalise.
"""
import hashlib
import os
import unicodedata
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional, Dict, List
from datetime import date, datetime
from db import get_db
from auth import get_current_user
from services import audit_service
from services import perimetre
from services import poldoc_budget as budget
import json

router = APIRouter(prefix="/api/poldoc", tags=["politique-documentaire"])


def _dict(row, cols):
    d = dict(zip(cols, row))
    for k, v in d.items():
        if isinstance(v, (date, datetime)):
            d[k] = v.isoformat()
    return d


def _param(cur, cle: str, defaut: str = "") -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    row = cur.fetchone()
    return row[0] if row and row[0] not in (None, "") else defaut


def _login(user) -> str:
    return user.get("login") or user.get("sub") or "inconnu"


def _est_admin_general(user) -> bool:
    return user.get("role") in ("admin_general", "demo")


# ── Schemas ──────────────────────────────────────────────────────────────────

class EnveloppeIn(BaseModel):
    nom: str
    parent_id: Optional[int] = None
    criteres: Dict = {}      # {"section":"Jeunesse","type_doc":"monographie","cote_prefix":"BD"}
    annee: int
    montant_cible: float = 0
    docs_cible: int = 0
    taux_renouvellement_cible: Optional[float] = None
    notes: Optional[str] = None
    terme_thesaurus_id: Optional[int] = None
    devise: Optional[str] = None      # ISO 4217 ; hérité du parent ou de l'exercice
    site_id: Optional[int] = None     # bibliothèque dont cette enveloppe est le budget propre


class TransfertIn(BaseModel):
    source_id: int
    cible_id: int
    montant: float
    note: str


class AnnulationIn(BaseModel):
    motif: str = ""


class ExerciceIn(BaseModel):
    annee: int
    libelle: Optional[str] = None
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    devise: Optional[str] = None
    ouverture_anticipee_jours: Optional[int] = None
    notes: Optional[str] = None


# ── Helpers — construction du WHERE depuis les critères JSON ─────────────────

def _criteres_to_where(criteres: dict, table_alias: str = "e") -> tuple:
    """Convertit les critères JSON en clause WHERE SQL."""
    where_parts = []
    vals = []
    for key, val in criteres.items():
        if key == "cote_prefix":
            where_parts.append(f"{table_alias}.cote LIKE %s")
            vals.append(f"{val}%")
        elif key in ("section", "localisation", "type_doc", "statut"):
            where_parts.append(f"{table_alias}.{key} = %s")
            vals.append(val)
        elif key == "site_id":
            where_parts.append(f"{table_alias}.site_id = %s")
            vals.append(int(val))
        elif key == "genre":
            # La fiction se classe par la zone 608 de la notice ; une commande porte son genre.
            if table_alias == "n":
                where_parts.append("n.genre = %s")
            else:
                where_parts.append(f"EXISTS (SELECT 1 FROM zones z_g JOIN sous_zones s_g ON s_g.zone_id=z_g.id "
                                   f"WHERE z_g.notice_id={table_alias}.notice_id AND z_g.code='608' AND s_g.code='a' AND s_g.valeur=%s)")
            vals.append(val)
    return " AND ".join(where_parts) if where_parts else "1=1", vals


def _compute_execution(conn, env: dict) -> dict:
    """Calcule l'exécution d'une enveloppe pour l'année donnée."""
    cur = conn.cursor()
    criteres = json.loads(env["criteres"]) if isinstance(env["criteres"], str) else env["criteres"]
    annee = env["annee"]
    # Le budget propre d'une bibliothèque ne compte que ses exemplaires et ses commandes.
    site_budget = env.get("site_id")
    if site_budget:
        criteres = {**criteres, "site_id": site_budget}
    where_crit, vals_crit = _criteres_to_where(criteres)

    # Dépensé : exemplaires acquis cette année correspondant aux critères
    cur.execute(f"""
        SELECT COUNT(*) AS nb, COALESCE(SUM(e.prix), 0) AS montant
        FROM exemplaires e
        WHERE YEAR(e.date_acquisition) = %s AND e.statut != 'desherbee'
          AND (e.enveloppe_id = %s OR (e.enveloppe_id IS NULL AND {where_crit}))
    """, [annee, env["id"]] + vals_crit)
    row = cur.fetchone()
    docs_acquis = row[0]
    depense = float(row[1])

    # Engagé : lignes de commande en attente correspondant aux critères de l'enveloppe.
    # Avant réception, l'exemplaire n'existe pas encore ; seuls les critères portés par la
    # notice d'acquisition (type_doc) sont évaluables. Les critères plus fins (section, cote,
    # localisation, site) ne le sont qu'à la réception → on filtre ici sur ce qui est
    # disponible (type_doc) pour ne plus imputer le même engagé à toutes les enveloppes.
    #
    # Une ligne peut désigner elle-même sa ligne de crédit (`enveloppe_id`), ce
    # que fait l'ouverture d'une commande depuis un bouquet de ressources
    # électroniques. L'imputation explicite l'emporte alors sur les critères, et
    # elle est retirée du calcul par critères : sans cette exclusion, la même
    # somme serait comptée deux fois, ici et sur l'enveloppe désignée.
    acq_criteres = {k: v for k, v in criteres.items() if k in ("type_doc", "section", "genre")}
    where_acq, vals_acq = _criteres_to_where(acq_criteres, table_alias="n")
    if site_budget:
        where_acq += " AND c.site_id = %s"
        vals_acq = vals_acq + [site_budget]
    cur.execute(f"""
        SELECT COALESCE(SUM(l.montant_net), 0)
        FROM acq_lignes_commande l
        JOIN acq_commandes c ON c.id = l.commande_id
        JOIN acq_notices n ON n.id = l.acq_notice_id
        WHERE l.statut = 'en_attente'
          AND COALESCE(l.exercice, YEAR(c.date_commande)) = %s
          AND c.statut IN ('envoyee','partielle')
          AND l.enveloppe_id IS NULL AND {where_acq}
    """, [annee] + vals_acq)
    engage = float(cur.fetchone()[0])

    # Engagé imputé nommément sur cette enveloppe, quels que soient ses critères.
    cur.execute("""
        SELECT COALESCE(SUM(l.montant_net), 0)
        FROM acq_lignes_commande l
        JOIN acq_commandes c ON c.id = l.commande_id
        WHERE l.statut = 'en_attente' AND l.enveloppe_id = %s
          AND COALESCE(l.exercice, YEAR(c.date_commande)) = %s
          AND c.statut IN ('envoyee','partielle')
    """, (env["id"], annee))
    engage += float(cur.fetchone()[0])

    # Abonnements imputés sur cette enveloppe : le montant annuel engage le crédit de
    # chaque exercice que l'abonnement couvre, sans facture ni réception à attendre.
    cur.execute("""
        SELECT COUNT(*), COALESCE(SUM(a.montant_annuel), 0)
        FROM periodiques_abonnements a
        WHERE a.enveloppe_id = %s AND a.actif = 1 AND a.montant_annuel IS NOT NULL
          AND (a.date_debut IS NULL OR YEAR(a.date_debut) <= %s)
          AND (a.date_fin IS NULL OR YEAR(a.date_fin) >= %s)
    """, (env["id"], annee, annee))
    nb_abonnements, montant_abonnements = cur.fetchone()
    montant_abonnements = float(montant_abonnements or 0)
    engage += montant_abonnements

    # Fonds existant (pour taux de renouvellement)
    cur.execute(f"SELECT COUNT(*) FROM exemplaires e WHERE e.statut != 'desherbee' AND {where_crit}", vals_crit)
    fonds = cur.fetchone()[0]

    cur.close()

    montant_cible = float(env["montant_cible"] or 0)
    docs_cible = int(env["docs_cible"] or 0)

    return {
        "depense": round(depense, 2),
        "engage": round(engage, 2),
        "abonnements": {"nombre": int(nb_abonnements or 0), "montant": round(montant_abonnements, 2)},
        "reste": round(montant_cible - depense - engage, 2) if montant_cible else None,
        "pct_execution": round((depense + engage) / montant_cible * 100, 1) if montant_cible > 0 else 0,
        "docs_acquis": docs_acquis,
        "pct_docs": round(docs_acquis / docs_cible * 100, 1) if docs_cible > 0 else 0,
        "fonds_existant": fonds,
        "taux_renouvellement_reel": round(docs_acquis / fonds * 100, 2) if fonds > 0 else 0,
    }


# ── Exercices budgétaires — lecture et garde d'écriture ──────────────────────

EX_COLS = ["annee","libelle","date_debut","date_fin","devise","statut",
           "ouverture_anticipee_jours","notes","ouvert_le","ouvert_par",
           "clos_le","clos_par","archive_le","archive_par","created_at"]


def _lire_exercice(conn, annee: int) -> Optional[dict]:
    """Rend l'exercice d'une année, ou None s'il n'a jamais été déclaré."""
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(EX_COLS)} FROM poldoc_exercices WHERE annee=%s", (annee,))
    row = cur.fetchone()
    cur.close()
    return _dict(row, EX_COLS) if row else None


def _exercice_ou_defaut(conn, annee: int, creer: bool = False, agent: str = "") -> dict:
    """Rend l'exercice d'une année, en le créant à l'état « préparé » si besoin.

    Un exercice absent n'est pas une erreur : l'établissement peut créer une
    enveloppe sur une année dont il n'a encore rien déclaré. On matérialise alors
    l'exercice avec la période fiscale réglée dans les paramètres, plutôt que
    d'imposer une saisie préalable qui n'apporterait rien.
    """
    existant = _lire_exercice(conn, annee)
    if existant or not creer:
        if existant:
            return existant
        debut, fin = budget.periode_par_defaut(annee)
        return {"annee": annee, "libelle": f"Exercice {annee}", "statut": "prepare",
                "date_debut": debut.isoformat(), "date_fin": fin.isoformat(),
                "devise": budget.DEVISE_DEFAUT, "ouverture_anticipee_jours": None,
                "_virtuel": True}
    cur = conn.cursor()
    mois = int(_param(cur, "poldoc_exercice_debut_mois", "1") or 1)
    jour = int(_param(cur, "poldoc_exercice_debut_jour", "1") or 1)
    devise = budget.normaliser_devise(_param(cur, "poldoc_devise_defaut", budget.DEVISE_DEFAUT))
    debut, fin = budget.periode_par_defaut(annee, mois, jour)
    cur.execute(
        "INSERT IGNORE INTO poldoc_exercices (annee, libelle, date_debut, date_fin, devise, statut) "
        "VALUES (%s,%s,%s,%s,%s,'prepare')",
        (annee, f"Exercice {annee}", debut, fin, devise))
    conn.commit()
    cur.close()
    return _lire_exercice(conn, annee)


def _garde_ecriture(conn, annee: int):
    """Refuse une écriture sur un exercice clos ou archivé.

    Sans cette garde, l'archivage ne serait qu'un filtre d'affichage : les
    enveloppes d'un exercice sorti des listes resteraient modifiables par
    n'importe quelle route. C'est ce qui donne sa valeur à la clôture.
    """
    motif = budget.motif_de_refus_ecriture(_lire_exercice(conn, annee))
    if motif:
        raise HTTPException(409, motif)


def _statuts_exercices(conn) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT annee, statut FROM poldoc_exercices")
    statuts = {int(r[0]): r[1] for r in cur.fetchall()}
    cur.close()
    return statuts


def _engage_de_l_exercice(conn, annee: int) -> float:
    """Montant des commandes envoyées et non encore reçues sur l'exercice.

    Sert à la clôture : c'est la somme qui retomberait dans le vide si l'exercice
    fermait avec des lignes en attente de réception.
    """
    cur = conn.cursor()
    cur.execute("""
        SELECT COALESCE(SUM(l.montant_net), 0)
        FROM acq_lignes_commande l
        JOIN acq_commandes c ON c.id = l.commande_id
        WHERE l.statut = 'en_attente'
          AND COALESCE(l.exercice, YEAR(c.date_commande)) = %s
          AND c.statut IN ('envoyee','partielle')
    """, (annee,))
    total = float(cur.fetchone()[0] or 0)
    cur.close()
    return round(total, 2)


# ── Endpoints ────────────────────────────────────────────────────────────────

ENV_COLS = ["id","nom","parent_id","criteres","annee","montant_cible","docs_cible","taux_renouvellement_cible","notes","terme_thesaurus_id","devise","created_at","site_id"]

@router.get("/enveloppes")
def list_enveloppes(annee: int = Query(None), site_id: int = Query(None),
                    conn=Depends(get_db), user=Depends(get_current_user)):
    return _enveloppes_visibles(conn, annee, site_id, perimetre.sites_acquisitions(conn, user))


def _enveloppes_visibles(conn, annee, site_id, sites):
    filtre, valeurs = perimetre.clause(sites, "site_id")
    if site_id:
        filtre += " AND site_id=%s"
        valeurs = valeurs + [site_id]
    cur = conn.cursor()
    a = annee or date.today().year
    cur.execute(f"SELECT {','.join(ENV_COLS)} FROM poldoc_enveloppes WHERE annee=%s AND {filtre} ORDER BY nom",
                [a] + valeurs)
    rows = [_dict(r, ENV_COLS) for r in cur.fetchall()]
    cur.close()
    # Une enveloppe dont la mère reste cachée devient racine de l'arbre affiché.
    connues = {r["id"] for r in rows}
    for r in rows:
        if r["parent_id"] not in connues:
            r["parent_id"] = None

    # Calculer l'exécution pour chaque enveloppe (feuilles uniquement)
    for env in rows:
        if isinstance(env["criteres"], str):
            env["criteres"] = json.loads(env["criteres"])
        # Ne calculer l'exécution que si c'est une feuille (pas de children)
        has_children = any(r["parent_id"] == env["id"] for r in rows)
        if has_children:
            env["execution"] = None  # sera agrégé
        else:
            env["execution"] = _compute_execution(conn, env)

    # Agréger les parents depuis les enfants
    def _aggregate(env_id):
        children = [r for r in rows if r["parent_id"] == env_id]
        if not children:
            return
        for child in children:
            _aggregate(child["id"])
        env = next(r for r in rows if r["id"] == env_id)
        child_execs = [c["execution"] for c in children if c["execution"]]
        if child_execs:
            montant_cible = float(env["montant_cible"] or 0) or sum(float(c.get("montant_cible", 0) or 0) for c in children)
            depense = sum(e["depense"] for e in child_execs)
            engage = sum(e["engage"] for e in child_execs)
            docs_acquis = sum(e["docs_acquis"] for e in child_execs)
            fonds = sum(e["fonds_existant"] for e in child_execs)
            env["execution"] = {
                "depense": round(depense, 2),
                "engage": round(engage, 2),
                "reste": round(montant_cible - depense - engage, 2) if montant_cible else None,
                "pct_execution": round((depense + engage) / montant_cible * 100, 1) if montant_cible > 0 else 0,
                "docs_acquis": docs_acquis,
                "pct_docs": round(docs_acquis / int(env["docs_cible"] or 0) * 100, 1) if int(env["docs_cible"] or 0) > 0 else 0,
                "fonds_existant": fonds,
                "taux_renouvellement_reel": round(docs_acquis / fonds * 100, 2) if fonds > 0 else 0,
            }

    # Agréger depuis les racines
    roots = [r for r in rows if not r["parent_id"]]
    for root in roots:
        _aggregate(root["id"])

    # Construire l'arbre
    def _build_tree(parent_id):
        children = [r for r in rows if r["parent_id"] == parent_id]
        for child in children:
            child["children"] = _build_tree(child["id"])
        return children

    tree = _build_tree(None)
    # Retourner aussi la liste plate pour compatibilité
    return {"tree": tree, "flat": rows}

@router.get("/enveloppes/{eid}")
def get_enveloppe(eid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(ENV_COLS)} FROM poldoc_enveloppes WHERE id=%s", (eid,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Enveloppe introuvable")
    env = _dict(row, ENV_COLS)
    if isinstance(env["criteres"], str):
        env["criteres"] = json.loads(env["criteres"])
    env["execution"] = _compute_execution(conn, env)
    cur.close()
    return env

def _devise_de_l_enveloppe(conn, body: EnveloppeIn) -> str:
    """Détermine la devise d'une enveloppe à la création ou à la modification.

    Une sous-enveloppe tient forcément ses crédits dans la devise de sa parente :
    l'écran additionne les filles pour afficher la mère, et une addition de
    montants libellés dans deux monnaies ne veut rien dire. À défaut de parente,
    la devise vient de la saisie, puis de l'exercice, puis du paramètre général.
    """
    cur = conn.cursor()
    devise_parente = None
    if body.parent_id:
        cur.execute("SELECT devise, annee FROM poldoc_enveloppes WHERE id=%s", (body.parent_id,))
        row = cur.fetchone()
        if not row:
            cur.close(); raise HTTPException(404, "Enveloppe parente introuvable")
        devise_parente = row[0] or budget.DEVISE_DEFAUT
        if int(row[1]) != int(body.annee):
            cur.close()
            raise HTTPException(400, f"L'enveloppe parente appartient à l'exercice {row[1]} "
                                     f"et non à {body.annee}.")
    try:
        demandee = budget.normaliser_devise(body.devise, defaut=None) if body.devise else None
    except ValueError as e:
        cur.close(); raise HTTPException(400, str(e))
    if devise_parente:
        if demandee and demandee != devise_parente:
            cur.close()
            raise HTTPException(400, f"L'enveloppe parente tient ses crédits en {devise_parente} : "
                                     f"une sous-enveloppe ne peut pas être libellée en {demandee}.")
        cur.close()
        return devise_parente
    if demandee:
        cur.close()
        return demandee
    exercice = _lire_exercice(conn, body.annee)
    devise = (exercice or {}).get("devise") or _param(cur, "poldoc_devise_defaut", budget.DEVISE_DEFAUT)
    cur.close()
    return budget.normaliser_devise(devise)


@router.post("/enveloppes", status_code=201)
def create_enveloppe(body: EnveloppeIn, conn=Depends(get_db), user=Depends(get_current_user)):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, perimetre.sites_acquisitions(conn, user))
    _garde_ecriture(conn, body.annee)
    devise = _devise_de_l_enveloppe(conn, body)
    _exercice_ou_defaut(conn, body.annee, creer=True, agent=_login(user))
    cur = conn.cursor()
    cur.execute("""INSERT INTO poldoc_enveloppes (nom, parent_id, criteres, annee, montant_cible, docs_cible, taux_renouvellement_cible, notes, terme_thesaurus_id, devise, site_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (body.nom, body.parent_id, json.dumps(body.criteres), body.annee, body.montant_cible, body.docs_cible,
                 body.taux_renouvellement_cible, body.notes, body.terme_thesaurus_id, devise, site_id))
    eid = cur.lastrowid
    conn.commit(); cur.close()
    return get_enveloppe(eid, conn)

@router.put("/enveloppes/{eid}")
def update_enveloppe(eid: int, body: EnveloppeIn, conn=Depends(get_db), user=Depends(get_current_user)):
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, perimetre.sites_acquisitions(conn, user))
    cur = conn.cursor()
    cur.execute("SELECT annee FROM poldoc_enveloppes WHERE id=%s", (eid,))
    ancienne = cur.fetchone()
    cur.close()
    if not ancienne:
        raise HTTPException(404, "Enveloppe introuvable")
    # La garde porte sur les deux exercices : celui d'où l'enveloppe part et
    # celui où elle arrive, une modification pouvant changer l'année.
    _garde_ecriture(conn, int(ancienne[0]))
    _garde_ecriture(conn, body.annee)
    devise = _devise_de_l_enveloppe(conn, body)
    cur = conn.cursor()
    cur.execute("""UPDATE poldoc_enveloppes SET nom=%s, parent_id=%s, criteres=%s, annee=%s, montant_cible=%s,
                   docs_cible=%s, taux_renouvellement_cible=%s, notes=%s, terme_thesaurus_id=%s, devise=%s, site_id=%s WHERE id=%s""",
                (body.nom, body.parent_id, json.dumps(body.criteres), body.annee, body.montant_cible, body.docs_cible,
                 body.taux_renouvellement_cible, body.notes, body.terme_thesaurus_id, devise, site_id, eid))
    # Les filles suivent la devise de leur mère, sans quoi l'arborescence
    # deviendrait multidevise après un simple changement sur la racine.
    cur.execute("UPDATE poldoc_enveloppes SET devise=%s WHERE parent_id=%s", (devise, eid))
    conn.commit(); cur.close()
    return get_enveloppe(eid, conn)

@router.delete("/enveloppes/{eid}")
def delete_enveloppe(eid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT annee FROM poldoc_enveloppes WHERE id=%s", (eid,))
    row = cur.fetchone()
    cur.close()
    if row:
        _garde_ecriture(conn, int(row[0]))
    cur = conn.cursor()
    cur.execute("DELETE FROM poldoc_enveloppes WHERE id=%s", (eid,))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Reconduction N+1 ─────────────────────────────────────────────────────────

@router.post("/reconduire/{annee_source}/{annee_cible}")
def reconduire(annee_source: int, annee_cible: int, ajustement_pct: float = Query(0, description="Ajustement % sur les montants (ex: 5 pour +5%)"),
               conn=Depends(get_db), user=Depends(get_current_user)):
    """Copie toutes les enveloppes d'une année vers la suivante avec ajustement optionnel.

    L'exercice source peut être clos ou archivé : c'est même le cas courant, on
    reconduit une année terminée. Seul l'exercice d'arrivée doit être ouvert à
    l'écriture. L'exercice d'arrivée est créé à l'état « préparé » s'il n'existe
    pas encore, de sorte que la préparation de l'année suivante n'ouvre aucune
    caisse tant que personne ne l'a décidé.
    """
    _garde_ecriture(conn, annee_cible)
    # Une bibliothèque autonome reconduit ses seules enveloppes, sans attendre les autres.
    filtre, valeurs = perimetre.clause(perimetre.sites_acquisitions(conn, user), "site_id")
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM poldoc_enveloppes WHERE annee=%s AND {filtre}", [annee_cible] + valeurs)
    if cur.fetchone()[0] > 0:
        cur.close(); raise HTTPException(400, f"Des enveloppes existent déjà pour {annee_cible}")

    cur.execute(f"SELECT {','.join(ENV_COLS)} FROM poldoc_enveloppes WHERE annee=%s AND {filtre}", [annee_source] + valeurs)
    sources = [_dict(r, ENV_COLS) for r in cur.fetchall()]
    if not sources:
        cur.close(); raise HTTPException(404, f"Aucune enveloppe pour {annee_source}")

    coeff = 1 + ajustement_pct / 100
    created = 0
    # Mapper les anciens IDs vers les nouveaux pour recréer la hiérarchie
    id_map = {}
    # D'abord les racines, puis les enfants
    for env in sorted(sources, key=lambda e: (e["parent_id"] or 0)):
        nouveau_montant = round(float(env["montant_cible"] or 0) * coeff, 2)
        new_parent = id_map.get(env["parent_id"]) if env["parent_id"] else None
        cur.execute("""INSERT INTO poldoc_enveloppes (nom, parent_id, criteres, annee, montant_cible, docs_cible, taux_renouvellement_cible, notes, terme_thesaurus_id, devise, site_id)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (env["nom"], new_parent,
                     env["criteres"] if isinstance(env["criteres"], str) else json.dumps(env["criteres"]),
                     annee_cible, nouveau_montant, env["docs_cible"], env["taux_renouvellement_cible"], env["notes"],
                     env.get("terme_thesaurus_id"), env.get("devise") or budget.DEVISE_DEFAUT, env.get("site_id")))
        id_map[env["id"]] = cur.lastrowid
        created += 1

    conn.commit(); cur.close()
    # L'exercice d'arrivée est matérialisé après la copie, à l'état « préparé ».
    _exercice_ou_defaut(conn, annee_cible, creer=True, agent=_login(user))
    return {"ok": True, "created": created, "annee_cible": annee_cible}


# ── Synthèse annuelle ────────────────────────────────────────────────────────

@router.get("/synthese/{annee}")
def synthese_annuelle(annee: int, site_id: int = Query(None), conn=Depends(get_db),
                      user=Depends(get_current_user)):
    """Vue d'ensemble de la politique documentaire pour une année, donc l'état des comptes.

    Pour un agent autonome, elle ne porte que sur les enveloppes de ses bibliothèques.
    """
    result = _enveloppes_visibles(conn, annee, site_id, perimetre.sites_acquisitions(conn, user))
    enveloppes = result["flat"] if isinstance(result, dict) else result
    # Ne compter que les feuilles pour éviter le double-comptage
    feuilles = [e for e in enveloppes if not any(r["parent_id"] == e["id"] for r in enveloppes)]

    total_cible = sum(float(e["montant_cible"] or 0) for e in feuilles)
    total_depense = sum(e["execution"]["depense"] for e in feuilles if e.get("execution"))
    total_engage = sum(e["execution"]["engage"] for e in feuilles if e.get("execution"))
    total_docs_cible = sum(int(e["docs_cible"] or 0) for e in feuilles)
    total_docs_acquis = sum(e["execution"]["docs_acquis"] for e in feuilles if e.get("execution"))

    # Totaux par devise. Les quatre totaux généraux restent exprimés dans la
    # devise de référence de l'exercice : additionner des euros et des dollars
    # donnerait un nombre qui ne veut rien dire, et l'écran doit pouvoir afficher
    # un chiffre juste même quand une ligne est tenue dans une autre monnaie.
    exercice = _lire_exercice(conn, annee)
    reference = (exercice or {}).get("devise") or budget.DEVISE_DEFAUT
    par_devise = {}
    for e in feuilles:
        devise = e.get("devise") or budget.DEVISE_DEFAUT
        agr = par_devise.setdefault(devise, {"devise": devise, "libelle": budget.libelle_devise(devise),
                                             "cible": 0.0, "depense": 0.0, "engage": 0.0,
                                             "nb_enveloppes": 0})
        agr["cible"] += float(e["montant_cible"] or 0)
        agr["nb_enveloppes"] += 1
        if e.get("execution"):
            agr["depense"] += e["execution"]["depense"]
            agr["engage"] += e["execution"]["engage"]
    for agr in par_devise.values():
        agr["cible"] = round(agr["cible"], 2)
        agr["depense"] = round(agr["depense"], 2)
        agr["engage"] = round(agr["engage"], 2)
        agr["reste"] = round(agr["cible"] - agr["depense"] - agr["engage"], 2)
        agr["pct_execution"] = round((agr["depense"] + agr["engage"]) / agr["cible"] * 100, 1) if agr["cible"] > 0 else 0
    ref = par_devise.get(reference)
    if ref:
        total_cible, total_depense, total_engage = ref["cible"], ref["depense"], ref["engage"]

    return {
        "annee": annee,
        "nb_enveloppes": len(enveloppes),
        "devise_reference": reference,
        "budget_total_cible": round(total_cible, 2),
        "budget_depense": round(total_depense, 2),
        "budget_engage": round(total_engage, 2),
        "budget_reste": round(total_cible - total_depense - total_engage, 2),
        "pct_execution_global": round((total_depense + total_engage) / total_cible * 100, 1) if total_cible > 0 else 0,
        "docs_total_cible": total_docs_cible,
        "docs_total_acquis": total_docs_acquis,
        "par_devise": sorted(par_devise.values(), key=lambda d: (d["devise"] != reference, d["devise"])),
        "exercice": exercice,
        "enveloppes": result["tree"] if isinstance(result, dict) else enveloppes,
        "flat": enveloppes,
    }


# ══════════════════════════════════════════════════════════════════════════════
# DEVISES
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/devises")
def list_devises(conn=Depends(get_db), _=Depends(get_current_user)):
    """Codes proposés au sélecteur, et devise retenue par défaut à la création."""
    cur = conn.cursor()
    defaut = _param(cur, "poldoc_devise_defaut", budget.DEVISE_DEFAUT)
    cur.close()
    return {
        "defaut": defaut,
        "devises": [{"code": c, "libelle": libelle, "symbole": symbole}
                    for c, libelle, symbole in budget.DEVISES],
    }


# ══════════════════════════════════════════════════════════════════════════════
# EXERCICES BUDGÉTAIRES — ouverture anticipée, clôture, archivage
# ══════════════════════════════════════════════════════════════════════════════

def _exercice_enrichi(conn, exercice: dict) -> dict:
    """Complète un exercice de ce qui se lit d'un coup d'œil dans la liste :
    nombre d'enveloppes, dotation totale, et la date à partir de laquelle il
    devient ouvrable."""
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*), COALESCE(SUM(montant_cible),0) FROM poldoc_enveloppes WHERE annee=%s",
                (exercice["annee"],))
    nb, total = cur.fetchone()
    jours_defaut = int(_param(cur, "poldoc_ouverture_anticipee_jours",
                              str(budget.OUVERTURE_ANTICIPEE_DEFAUT)) or 0)
    cur.close()
    anticipation = exercice.get("ouverture_anticipee_jours")
    anticipation = jours_defaut if anticipation is None else int(anticipation)
    debut = exercice.get("date_debut")
    debut = date.fromisoformat(str(debut)[:10]) if debut else date(int(exercice["annee"]), 1, 1)
    return {
        **exercice,
        "nb_enveloppes": int(nb or 0),
        "montant_total": round(float(total or 0), 2),
        "ouverture_anticipee_effective": anticipation,
        "ouvrable_a_partir_du": budget.date_ouverture_possible(debut, anticipation).isoformat(),
    }


@router.get("/exercices")
def list_exercices(inclure_archives: bool = Query(False, description="Inclure les exercices archivés"),
                   conn=Depends(get_db), _=Depends(get_current_user)):
    """Liste les exercices budgétaires.

    Les exercices archivés sont hors de cette liste par défaut : c'est ce que
    veut dire « sortir des listes courantes ». Ils restent accessibles d'une
    case à cocher et restent reconductibles.
    """
    cur = conn.cursor()
    where = "" if inclure_archives else "WHERE statut <> 'archive'"
    cur.execute(f"SELECT {','.join(EX_COLS)} FROM poldoc_exercices {where} ORDER BY annee DESC")
    lignes = [_dict(r, EX_COLS) for r in cur.fetchall()]
    cur.close()
    return [_exercice_enrichi(conn, e) for e in lignes]


@router.get("/exercices/{annee}")
def get_exercice(annee: int, conn=Depends(get_db), _=Depends(get_current_user)):
    exercice = _lire_exercice(conn, annee)
    if not exercice:
        raise HTTPException(404, f"Aucun exercice {annee} déclaré")
    return _exercice_enrichi(conn, exercice)


@router.post("/exercices", status_code=201)
def create_exercice(body: ExerciceIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Déclare un exercice. Il naît à l'état « préparé » : on peut y créer des
    enveloppes et y reconduire l'année précédente, mais il n'est pas encore la
    caisse dans laquelle s'imputent les commandes."""
    if _lire_exercice(conn, body.annee):
        raise HTTPException(409, f"L'exercice {body.annee} est déjà déclaré")
    cur = conn.cursor()
    mois = int(_param(cur, "poldoc_exercice_debut_mois", "1") or 1)
    jour = int(_param(cur, "poldoc_exercice_debut_jour", "1") or 1)
    defaut_debut, defaut_fin = budget.periode_par_defaut(body.annee, mois, jour)
    try:
        devise = budget.normaliser_devise(
            body.devise or _param(cur, "poldoc_devise_defaut", budget.DEVISE_DEFAUT))
    except ValueError as e:
        cur.close(); raise HTTPException(400, str(e))
    debut = body.date_debut or defaut_debut.isoformat()
    fin = body.date_fin or defaut_fin.isoformat()
    if fin <= debut:
        cur.close(); raise HTTPException(400, "La fin de la période fiscale doit suivre son début.")
    cur.execute("""INSERT INTO poldoc_exercices
                   (annee, libelle, date_debut, date_fin, devise, statut,
                    ouverture_anticipee_jours, notes)
                   VALUES (%s,%s,%s,%s,%s,'prepare',%s,%s)""",
                (body.annee, body.libelle or f"Exercice {body.annee}", debut, fin, devise,
                 body.ouverture_anticipee_jours, body.notes))
    conn.commit(); cur.close()
    return _exercice_enrichi(conn, _lire_exercice(conn, body.annee))


@router.put("/exercices/{annee}")
def update_exercice(annee: int, body: ExerciceIn, conn=Depends(get_db), _=Depends(get_current_user)):
    exercice = _lire_exercice(conn, annee)
    if not exercice:
        raise HTTPException(404, f"Aucun exercice {annee} déclaré")
    if exercice["statut"] == "archive":
        raise HTTPException(409, f"L'exercice {annee} est archivé : désarchivez-le avant de le modifier.")
    try:
        devise = budget.normaliser_devise(body.devise or exercice["devise"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    debut = body.date_debut or str(exercice["date_debut"])[:10]
    fin = body.date_fin or str(exercice["date_fin"])[:10]
    if fin <= debut:
        raise HTTPException(400, "La fin de la période fiscale doit suivre son début.")
    cur = conn.cursor()
    cur.execute("""UPDATE poldoc_exercices SET libelle=%s, date_debut=%s, date_fin=%s, devise=%s,
                   ouverture_anticipee_jours=%s, notes=%s WHERE annee=%s""",
                (body.libelle or exercice["libelle"], debut, fin, devise,
                 body.ouverture_anticipee_jours, body.notes, annee))
    conn.commit(); cur.close()
    return _exercice_enrichi(conn, _lire_exercice(conn, annee))


@router.post("/exercices/{annee}/ouvrir")
def ouvrir_exercice(annee: int, request: Request,
                    force: bool = Query(False, description="Ouvrir avant la fenêtre autorisée (administrateur général)"),
                    conn=Depends(get_db), user=Depends(get_current_user)):
    """Ouvre un exercice, éventuellement avant le début de sa période fiscale.

    La fenêtre d'anticipation est réglée par `poldoc_ouverture_anticipee_jours`,
    trente jours à la livraison, et se surcharge exercice par exercice. Passer
    outre demande le rôle d'administrateur général et laisse une trace nominative
    au journal d'audit.
    """
    exercice = _exercice_ou_defaut(conn, annee, creer=True, agent=_login(user))
    cur = conn.cursor()
    jours = int(_param(cur, "poldoc_ouverture_anticipee_jours",
                       str(budget.OUVERTURE_ANTICIPEE_DEFAUT)) or 0)
    cur.execute("SELECT COUNT(*) FROM poldoc_enveloppes WHERE annee=%s", (annee,))
    nb_enveloppes = int(cur.fetchone()[0] or 0)
    cur.close()
    if force and not _est_admin_general(user):
        raise HTTPException(403, "L'ouverture anticipée hors fenêtre est réservée à "
                                 "l'administrateur général.")
    motif = budget.motif_de_refus_ouverture(exercice, jours_anticipation=jours,
                                            nb_enveloppes=nb_enveloppes, force=force)
    if motif:
        raise HTTPException(409, motif)
    cur = conn.cursor()
    cur.execute("UPDATE poldoc_exercices SET statut='ouvert', ouvert_le=NOW(), ouvert_par=%s WHERE annee=%s",
                (_login(user), annee))
    conn.commit(); cur.close()
    audit_service.journaliser(
        _login(user), "budget.exercice.ouverture", cible=f"exercice {annee}",
        ip=audit_service.client_ip(request),
        details={"annee": annee, "anticipee_forcee": bool(force),
                 "debut_periode": str(exercice.get("date_debut"))[:10],
                 "nb_enveloppes": nb_enveloppes})
    return _exercice_enrichi(conn, _lire_exercice(conn, annee))


@router.post("/exercices/{annee}/clore")
def clore_exercice(annee: int, request: Request,
                   force: bool = Query(False, description="Clore malgré des engagements non soldés"),
                   conn=Depends(get_db), user=Depends(get_current_user)):
    """Clôt un exercice. Ses enveloppes deviennent consultables mais non modifiables."""
    exercice = _lire_exercice(conn, annee)
    if not exercice:
        raise HTTPException(404, f"Aucun exercice {annee} déclaré")
    engage = _engage_de_l_exercice(conn, annee)
    if force and not _est_admin_general(user):
        raise HTTPException(403, "La clôture forcée est réservée à l'administrateur général.")
    motif = budget.motif_de_refus_cloture(exercice, engage=engage, force=force)
    if motif:
        raise HTTPException(409, motif)
    cur = conn.cursor()
    cur.execute("UPDATE poldoc_exercices SET statut='clos', clos_le=NOW(), clos_par=%s WHERE annee=%s",
                (_login(user), annee))
    conn.commit(); cur.close()
    audit_service.journaliser(
        _login(user), "budget.exercice.cloture", cible=f"exercice {annee}",
        ip=audit_service.client_ip(request),
        details={"annee": annee, "engage_restant": engage, "forcee": bool(force)})
    return _exercice_enrichi(conn, _lire_exercice(conn, annee))


@router.post("/exercices/{annee}/rouvrir")
def rouvrir_exercice(annee: int, request: Request, conn=Depends(get_db), user=Depends(get_current_user)):
    """Rouvre un exercice clos. Réservé à l'administrateur général et journalisé :
    remettre en écriture un budget déjà arrêté est une décision de gestion."""
    if not _est_admin_general(user):
        raise HTTPException(403, "La réouverture d'un exercice clos est réservée à "
                                 "l'administrateur général.")
    exercice = _lire_exercice(conn, annee)
    if not exercice:
        raise HTTPException(404, f"Aucun exercice {annee} déclaré")
    if exercice["statut"] != "clos":
        raise HTTPException(409, f"Seul un exercice clos se rouvre ; l'exercice {annee} "
                                 f"est à l'état « {exercice['statut']} ».")
    cur = conn.cursor()
    cur.execute("UPDATE poldoc_exercices SET statut='ouvert', ouvert_le=NOW(), ouvert_par=%s, "
                "clos_le=NULL, clos_par=NULL WHERE annee=%s", (_login(user), annee))
    conn.commit(); cur.close()
    audit_service.journaliser(
        _login(user), "budget.exercice.reouverture", cible=f"exercice {annee}",
        ip=audit_service.client_ip(request), details={"annee": annee})
    return _exercice_enrichi(conn, _lire_exercice(conn, annee))


@router.post("/exercices/{annee}/archiver")
def archiver_exercice(annee: int, request: Request, conn=Depends(get_db), user=Depends(get_current_user)):
    """Archive un exercice clos : il quitte les listes courantes sans rien perdre.

    Ses enveloppes restent lisibles en cochant « exercices archivés » et restent
    une source de reconduction valable pour les années suivantes, ce qui est
    précisément ce qu'on attend d'un exercice archivé : qu'il serve encore.
    """
    exercice = _lire_exercice(conn, annee)
    motif = budget.motif_de_refus_archivage(exercice)
    if motif:
        raise HTTPException(404 if exercice is None else 409, motif)
    cur = conn.cursor()
    cur.execute("UPDATE poldoc_exercices SET statut='archive', archive_le=NOW(), archive_par=%s WHERE annee=%s",
                (_login(user), annee))
    conn.commit(); cur.close()
    audit_service.journaliser(
        _login(user), "budget.exercice.archivage", cible=f"exercice {annee}",
        ip=audit_service.client_ip(request), details={"annee": annee})
    return _exercice_enrichi(conn, _lire_exercice(conn, annee))


@router.post("/exercices/{annee}/desarchiver")
def desarchiver_exercice(annee: int, request: Request, conn=Depends(get_db), user=Depends(get_current_user)):
    """Ramène un exercice archivé à l'état clos, donc de nouveau dans les listes."""
    exercice = _lire_exercice(conn, annee)
    if not exercice:
        raise HTTPException(404, f"Aucun exercice {annee} déclaré")
    if exercice["statut"] != "archive":
        raise HTTPException(409, f"L'exercice {annee} n'est pas archivé.")
    cur = conn.cursor()
    cur.execute("UPDATE poldoc_exercices SET statut='clos', archive_le=NULL, archive_par=NULL WHERE annee=%s",
                (annee,))
    conn.commit(); cur.close()
    audit_service.journaliser(
        _login(user), "budget.exercice.desarchivage", cible=f"exercice {annee}",
        ip=audit_service.client_ip(request), details={"annee": annee})
    return _exercice_enrichi(conn, _lire_exercice(conn, annee))


# ══════════════════════════════════════════════════════════════════════════════
# TRANSFERTS DE CRÉDITS ET JOURNAL DES MOUVEMENTS
# ══════════════════════════════════════════════════════════════════════════════

MVT_COLS = ["id","type","annee","source_id","source_nom","source_avant","source_apres",
            "cible_id","cible_nom","cible_avant","cible_apres","montant","devise","note",
            "chargement_id","origine_id","annule_le","annule_par","annule_motif",
            "contrepasse_id","agent_id","agent_login","created_at"]


def _enveloppes_de_l_annee(conn, annee: int) -> List[dict]:
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(ENV_COLS)} FROM poldoc_enveloppes WHERE annee=%s", (annee,))
    lignes = [_dict(r, ENV_COLS) for r in cur.fetchall()]
    cur.close()
    for env in lignes:
        if isinstance(env["criteres"], str):
            env["criteres"] = json.loads(env["criteres"])
    return lignes


def _disponible(conn, env: dict, toutes: List[dict]) -> float:
    """Crédit encore libre sur une enveloppe.

    Sur une feuille, c'est la dotation moins le réalisé et moins l'engagé. Sur
    une enveloppe qui en porte d'autres, c'est la dotation moins ce qui a déjà
    été réparti entre ses filles : la consommation, elle, s'impute sur les
    feuilles, et la compter deux fois interdirait des mouvements parfaitement
    légitimes.
    """
    filles = [e for e in toutes if e.get("parent_id") == env["id"]]
    dotation = float(env["montant_cible"] or 0)
    if filles:
        return round(dotation - sum(float(f["montant_cible"] or 0) for f in filles), 2)
    execution = _compute_execution(conn, env)
    return round(dotation - execution["depense"] - execution["engage"], 2)


def _ecrire_mouvement(conn, mouvement: dict) -> int:
    colonnes = ["type","annee","source_id","source_nom","source_avant","source_apres",
                "cible_id","cible_nom","cible_avant","cible_apres","montant","devise","note",
                "chargement_id","origine_id","agent_id","agent_login"]
    cur = conn.cursor()
    cur.execute(
        f"INSERT INTO poldoc_mouvements ({','.join(colonnes)}) "
        f"VALUES ({','.join(['%s'] * len(colonnes))})",
        tuple(mouvement.get(c) for c in colonnes))
    mid = cur.lastrowid
    conn.commit(); cur.close()
    return mid


@router.get("/mouvements")
def list_mouvements(annee: int = Query(None), enveloppe_id: int = Query(None),
                    limit: int = Query(200, le=1000),
                    conn=Depends(get_db), user=Depends(get_current_user)):
    """Journal des mouvements de crédits, du plus récent au plus ancien.

    Les mouvements contrepassés y restent, marqués comme tels, avec le numéro de
    la contrepassation : c'est l'intérêt d'un journal en ajout seul.
    """
    where, vals = ["1=1"], []
    sites = perimetre.sites_acquisitions(conn, user)
    if sites is not None:
        filtre, valeurs = perimetre.clause(sites, "e.site_id")
        where.append(f"EXISTS (SELECT 1 FROM poldoc_enveloppes e WHERE e.id IN (source_id, cible_id) AND {filtre})")
        vals += valeurs
    if annee:
        where.append("annee=%s"); vals.append(annee)
    if enveloppe_id:
        where.append("(source_id=%s OR cible_id=%s)"); vals += [enveloppe_id, enveloppe_id]
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(MVT_COLS)} FROM poldoc_mouvements "
                f"WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT %s", vals + [limit])
    lignes = [_dict(r, MVT_COLS) for r in cur.fetchall()]
    cur.close()
    for m in lignes:
        for cle in ("montant", "source_avant", "source_apres", "cible_avant", "cible_apres"):
            if m.get(cle) is not None:
                m[cle] = float(m[cle])
    return lignes


@router.post("/transferts", status_code=201)
def creer_transfert(body: TransfertIn, request: Request,
                    conn=Depends(get_db), user=Depends(get_current_user)):
    """Transfère des crédits d'une enveloppe vers une autre.

    Opération sensible : elle déplace de l'argent entre deux lignes budgétaires
    sans passer par une commande. Elle porte donc obligatoirement une note de
    transaction, elle est refusée si l'enveloppe de départ n'a plus le disponible
    correspondant, et elle laisse au journal d'audit une trace nominative qui
    nomme les deux enveloppes et le montant.
    """
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(ENV_COLS)} FROM poldoc_enveloppes WHERE id IN (%s,%s)",
                (body.source_id, body.cible_id))
    trouvees = {r[0]: _dict(r, ENV_COLS) for r in cur.fetchall()}
    cur.close()
    source = trouvees.get(body.source_id)
    cible = trouvees.get(body.cible_id)
    if source is None or cible is None:
        raise HTTPException(404, "Enveloppe de départ ou d'arrivée introuvable")
    # Les deux lignes doivent appartenir à l'agent : un budget autonome ne se débite
    # ni ne se crédite depuis une autre bibliothèque.
    sites = perimetre.sites_acquisitions(conn, user)
    if sites is not None and not all(e.get("site_id") in sites for e in (source, cible)):
        raise HTTPException(403, "Une de ces enveloppes relève d'une autre bibliothèque")

    toutes = _enveloppes_de_l_annee(conn, int(source["annee"]))
    disponible = _disponible(conn, source, toutes)
    statut = (_lire_exercice(conn, int(source["annee"])) or {}).get("statut", "ouvert")
    montant = round(float(body.montant), 2)
    motif = budget.motif_de_refus_transfert(source, cible, montant, body.note,
                                            disponible, statut_exercice=statut)
    if motif:
        raise HTTPException(409, motif)

    source_avant = round(float(source["montant_cible"] or 0), 2)
    cible_avant = round(float(cible["montant_cible"] or 0), 2)
    source_apres = round(source_avant - montant, 2)
    cible_apres = round(cible_avant + montant, 2)
    cur = conn.cursor()
    cur.execute("UPDATE poldoc_enveloppes SET montant_cible=%s WHERE id=%s", (source_apres, source["id"]))
    cur.execute("UPDATE poldoc_enveloppes SET montant_cible=%s WHERE id=%s", (cible_apres, cible["id"]))
    conn.commit(); cur.close()

    devise = source.get("devise") or budget.DEVISE_DEFAUT
    mid = _ecrire_mouvement(conn, {
        "type": "transfert", "annee": int(source["annee"]),
        "source_id": source["id"], "source_nom": source["nom"],
        "source_avant": source_avant, "source_apres": source_apres,
        "cible_id": cible["id"], "cible_nom": cible["nom"],
        "cible_avant": cible_avant, "cible_apres": cible_apres,
        "montant": montant, "devise": devise, "note": body.note.strip(),
        "chargement_id": None, "origine_id": None,
        "agent_id": user.get("id"), "agent_login": _login(user),
    })
    audit_service.journaliser(
        _login(user), "budget.transfert",
        cible=f"{source['nom']} → {cible['nom']}",
        acteur_id=user.get("id"), ip=audit_service.client_ip(request),
        details={"mouvement_id": mid, "annee": int(source["annee"]),
                 "source_id": source["id"], "source_nom": source["nom"],
                 "cible_id": cible["id"], "cible_nom": cible["nom"],
                 "montant": montant, "devise": devise, "note": body.note.strip()})
    return {"ok": True, "mouvement_id": mid, "montant": montant, "devise": devise,
            "source": {"id": source["id"], "nom": source["nom"], "montant_cible": source_apres},
            "cible": {"id": cible["id"], "nom": cible["nom"], "montant_cible": cible_apres}}


@router.post("/mouvements/{mid}/contrepasser")
def contrepasser_mouvement(mid: int, body: AnnulationIn, request: Request,
                           conn=Depends(get_db), user=Depends(get_current_user)):
    """Annule un mouvement en écrivant le mouvement inverse.

    Le mouvement d'origine n'est ni effacé ni modifié dans ses montants : il
    reçoit une date de contrepassation, l'auteur et le motif, et le numéro du
    mouvement qui l'annule. L'historique se lit donc dans les deux sens, ce que
    demande tout contrôle a posteriori.
    """
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(MVT_COLS)} FROM poldoc_mouvements WHERE id=%s", (mid,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Mouvement introuvable")
    mouvement = _dict(row, MVT_COLS)
    mouvement["montant"] = float(mouvement["montant"] or 0)
    annee = int(mouvement["annee"])
    statut = (_lire_exercice(conn, annee) or {}).get("statut", "ouvert")

    toutes = _enveloppes_de_l_annee(conn, annee)
    par_id = {e["id"]: e for e in toutes}
    cible = par_id.get(mouvement["cible_id"])
    disponible_cible = _disponible(conn, cible, toutes) if cible else None
    motif = budget.motif_de_refus_annulation(mouvement, statut_exercice=statut,
                                             disponible_cible=disponible_cible)
    if motif:
        raise HTTPException(409, motif)

    source = par_id.get(mouvement["source_id"]) if mouvement["source_id"] else None
    montant = mouvement["montant"]
    cur = conn.cursor()
    nouveaux = {}
    if cible is not None:
        avant = round(float(cible["montant_cible"] or 0), 2)
        apres = round(avant - montant, 2)
        cur.execute("UPDATE poldoc_enveloppes SET montant_cible=%s WHERE id=%s", (apres, cible["id"]))
        nouveaux["cible"] = (avant, apres)
    if source is not None:
        avant = round(float(source["montant_cible"] or 0), 2)
        apres = round(avant + montant, 2)
        cur.execute("UPDATE poldoc_enveloppes SET montant_cible=%s WHERE id=%s", (apres, source["id"]))
        nouveaux["source"] = (avant, apres)
    conn.commit(); cur.close()

    note = (f"Contrepassation du mouvement n° {mid}"
            + (f" — {body.motif.strip()}" if body.motif.strip() else ""))
    inverse = _ecrire_mouvement(conn, {
        "type": "contrepassation", "annee": annee,
        # Le sens s'inverse : ce qui était l'arrivée redevient le départ.
        "source_id": mouvement["cible_id"], "source_nom": mouvement["cible_nom"],
        "source_avant": nouveaux.get("cible", (None, None))[0],
        "source_apres": nouveaux.get("cible", (None, None))[1],
        "cible_id": mouvement["source_id"], "cible_nom": mouvement["source_nom"],
        "cible_avant": nouveaux.get("source", (None, None))[0],
        "cible_apres": nouveaux.get("source", (None, None))[1],
        "montant": montant, "devise": mouvement["devise"], "note": note,
        "chargement_id": mouvement.get("chargement_id"), "origine_id": mid,
        "agent_id": user.get("id"), "agent_login": _login(user),
    })
    cur = conn.cursor()
    cur.execute("UPDATE poldoc_mouvements SET annule_le=NOW(), annule_par=%s, annule_motif=%s, "
                "contrepasse_id=%s WHERE id=%s",
                (_login(user), (body.motif or "").strip()[:255], inverse, mid))
    conn.commit(); cur.close()
    audit_service.journaliser(
        _login(user), "budget.transfert.contrepassation",
        cible=f"mouvement {mid}", acteur_id=user.get("id"),
        ip=audit_service.client_ip(request),
        details={"mouvement_id": mid, "contrepassation_id": inverse, "annee": annee,
                 "montant": montant, "devise": mouvement["devise"],
                 "motif": (body.motif or "").strip()})
    return {"ok": True, "contrepassation_id": inverse}


# ══════════════════════════════════════════════════════════════════════════════
# CHARGEMENT DES CRÉDITS DEPUIS UN FICHIER DÉPOSÉ SUR LE SERVEUR
# ══════════════════════════════════════════════════════════════════════════════

EXTENSIONS_LUES = (".csv", ".tsv", ".txt", ".xlsx", ".xlsm")
CHG_COLS = ["id","annee","source","fichier","empreinte","mode_defaut","statut","nb_lignes",
            "nb_appliquees","nb_rejets","montant_total","rapport","erreur","agent_login","created_at"]


def _depot_chemin(conn) -> str:
    cur = conn.cursor()
    chemin = (_param(cur, "poldoc_credits_depot", "") or "").strip()
    cur.close()
    return chemin


def _fichier_du_depot(depot: str, nom: str) -> str:
    """Résout un nom de fichier à l'intérieur du répertoire de dépôt.

    Le nom vient d'une requête HTTP : il est réduit à son dernier segment puis le
    chemin résolu est vérifié comme étant sous le dépôt. Sans cette double garde,
    un nom du genre « ../../etc/passwd » ferait lire au serveur ce qu'il ne doit
    pas lire.
    """
    if not depot:
        raise HTTPException(409, "Aucun répertoire de dépôt n'est configuré "
                                 "(paramètre poldoc_credits_depot).")
    nom = os.path.basename(str(nom or "").strip())
    if not nom:
        raise HTTPException(400, "Nom de fichier vide")
    racine = os.path.realpath(depot)
    chemin = os.path.realpath(os.path.join(racine, nom))
    if chemin != racine and not chemin.startswith(racine + os.sep):
        raise HTTPException(400, "Nom de fichier hors du répertoire de dépôt")
    if not os.path.isfile(chemin):
        raise HTTPException(404, f"Fichier « {nom} » absent du répertoire de dépôt")
    return chemin


@router.get("/credits/depot")
def list_depot(conn=Depends(get_db), _=Depends(get_current_user)):
    """Liste les fichiers de crédits déposés sur le serveur.

    Le répertoire est celui que le service financier alimente, par dépôt SFTP ou
    par partage monté. L'application ne va pas le chercher toute seule : c'est un
    agent qui déclenche le chargement, après avoir vu ce que le fichier contient.
    """
    depot = _depot_chemin(conn)
    if not depot:
        return {"chemin": "", "configure": False, "existe": False, "fichiers": [],
                "message": "Renseignez le paramètre poldoc_credits_depot avec le "
                           "répertoire où le service financier dépose ses fichiers."}
    if not os.path.isdir(depot):
        return {"chemin": depot, "configure": True, "existe": False, "fichiers": [],
                "message": f"Le répertoire « {depot} » n'existe pas ou n'est pas lisible "
                           f"par l'application."}
    cur = conn.cursor()
    cur.execute("SELECT empreinte FROM poldoc_chargements WHERE statut='applique' AND empreinte<>''")
    deja = {r[0] for r in cur.fetchall()}
    cur.close()
    fichiers = []
    for entree in sorted(os.scandir(depot), key=lambda e: e.name):
        if not entree.is_file() or not entree.name.lower().endswith(EXTENSIONS_LUES):
            continue
        info = entree.stat()
        empreinte = ""
        try:
            with open(entree.path, "rb") as flux:
                empreinte = hashlib.sha256(flux.read()).hexdigest()
        except OSError:
            pass
        fichiers.append({
            "nom": entree.name,
            "taille": info.st_size,
            "modifie_le": datetime.fromtimestamp(info.st_mtime).isoformat(timespec="seconds"),
            "deja_charge": empreinte in deja,
        })
    return {"chemin": depot, "configure": True, "existe": True, "fichiers": fichiers,
            "repertoire_traites": os.path.join(depot, "traites")}


def _executer_chargement(conn, user, request, contenu: bytes, nom_fichier: str,
                         annee: int, mode: str, simulation: bool, source: str) -> dict:
    """Analyse un fichier de crédits, puis applique ses lignes si on le lui demande.

    La simulation est le mode par défaut de la route : on montre d'abord le
    rapport, on écrit ensuite. Un chargement qui modifie une centaine de lignes
    budgétaires ne doit pas partir sur un clic.
    """
    empreinte = hashlib.sha256(contenu).hexdigest()
    enveloppes = _enveloppes_de_l_annee(conn, annee)
    par_id = {e["id"]: e for e in enveloppes}
    for env in enveloppes:
        parent = par_id.get(env.get("parent_id"))
        env["parent_nom"] = parent["nom"] if parent else None

    try:
        _entetes, lignes = budget.analyser_tableur(contenu, nom_fichier)
    except ValueError as e:
        cur = conn.cursor()
        cur.execute("""INSERT INTO poldoc_chargements
                       (annee, source, fichier, empreinte, mode_defaut, statut, erreur, agent_login)
                       VALUES (%s,%s,%s,%s,%s,'echec',%s,%s)""",
                    (annee, source, nom_fichier[:500], empreinte, mode, str(e)[:500], _login(user)))
        conn.commit(); cur.close()
        raise HTTPException(400, str(e))

    operations, rejets = budget.preparer_chargement(
        lignes, enveloppes, annee, mode_defaut=mode,
        statuts_exercices=_statuts_exercices(conn))
    montant_total = round(sum(o["apres"] for o in operations), 2)

    cur = conn.cursor()
    cur.execute("""INSERT INTO poldoc_chargements
                   (annee, source, fichier, empreinte, mode_defaut, statut, nb_lignes,
                    nb_appliquees, nb_rejets, montant_total, rapport, agent_login)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (annee, source, nom_fichier[:500], empreinte, mode,
                 "simulation" if simulation else "applique",
                 len(lignes), 0 if simulation else len(operations), len(rejets),
                 montant_total, json.dumps({"rejets": rejets, "operations": operations},
                                           ensure_ascii=False),
                 _login(user)))
    chargement_id = cur.lastrowid
    conn.commit(); cur.close()

    if not simulation:
        for operation in operations:
            cur = conn.cursor()
            cur.execute("UPDATE poldoc_enveloppes SET montant_cible=%s WHERE id=%s",
                        (operation["apres"], operation["enveloppe_id"]))
            conn.commit(); cur.close()
            _ecrire_mouvement(conn, {
                "type": "chargement", "annee": operation["annee"],
                "source_id": None, "source_nom": None,
                "source_avant": None, "source_apres": None,
                "cible_id": operation["enveloppe_id"], "cible_nom": operation["enveloppe_nom"],
                "cible_avant": operation["avant"], "cible_apres": operation["apres"],
                "montant": operation["delta"], "devise": operation["devise"],
                "note": operation["note"], "chargement_id": chargement_id, "origine_id": None,
                "agent_id": user.get("id"), "agent_login": _login(user),
            })
        audit_service.journaliser(
            _login(user), "budget.chargement", cible=os.path.basename(nom_fichier),
            acteur_id=user.get("id"), ip=audit_service.client_ip(request),
            details={"chargement_id": chargement_id, "annee": annee, "source": source,
                     "mode": mode, "lignes": len(lignes), "appliquees": len(operations),
                     "rejets": len(rejets), "empreinte": empreinte})

    return {
        "chargement_id": chargement_id,
        "simulation": simulation,
        "annee": annee,
        "fichier": nom_fichier,
        "mode": mode,
        "nb_lignes": len(lignes),
        "nb_appliquees": len(operations),
        "nb_rejets": len(rejets),
        "operations": operations,
        "rejets": rejets,
    }


@router.post("/credits/charger")
async def charger_credits(request: Request,
                          annee: int = Query(..., description="Exercice sur lequel imputer les crédits"),
                          simulation: bool = Query(True, description="Ne rien écrire, rendre seulement le rapport"),
                          mode: str = Query("remplacer", description="remplacer (le fichier fait autorité) ou ajouter"),
                          nom_fichier: str = Query(None, description="Fichier du répertoire de dépôt"),
                          fichier: UploadFile = File(None),
                          conn=Depends(get_db), user=Depends(get_current_user)):
    """Charge les dotations d'un exercice depuis un fichier au format tableur.

    Deux origines : un fichier déposé sur le serveur par le service financier,
    désigné par son nom, ou un fichier téléversé depuis le poste de l'agent. Le
    traitement est le même dans les deux cas ; c'est l'origine qui change et qui
    est journalisée.

    Une fois le chargement réellement appliqué, le fichier venu du dépôt est
    déplacé dans le sous-répertoire « traites » : sans cela, un chargement
    quotidien rejouerait indéfiniment le même fichier.
    """
    if mode not in budget.MODES:
        raise HTTPException(400, f"Mode « {mode} » inconnu : attendu « remplacer » ou « ajouter ».")
    _garde_ecriture(conn, annee)

    depot = _depot_chemin(conn)
    chemin = None
    if fichier is not None and getattr(fichier, "filename", None):
        contenu = await fichier.read()
        nom = fichier.filename
        source = "televerse"
    elif nom_fichier:
        chemin = _fichier_du_depot(depot, nom_fichier)
        with open(chemin, "rb") as flux:
            contenu = flux.read()
        nom = os.path.basename(chemin)
        source = "depot"
    else:
        raise HTTPException(400, "Fournir un fichier téléversé ou le nom d'un fichier du dépôt")
    if not contenu:
        raise HTTPException(400, "Le fichier est vide")

    rapport = _executer_chargement(conn, user, request, contenu, nom, annee, mode,
                                   simulation, source)

    rapport["fichier_deplace"] = False
    if chemin and not simulation and rapport["nb_appliquees"]:
        traites = os.path.join(os.path.dirname(chemin), "traites")
        try:
            os.makedirs(traites, exist_ok=True)
            horodatage = datetime.now().strftime("%Y%m%d-%H%M%S")
            os.replace(chemin, os.path.join(traites, f"{horodatage}_{os.path.basename(chemin)}"))
            rapport["fichier_deplace"] = True
        except OSError as e:
            # Un dépôt monté en lecture seule ne doit pas annuler un chargement
            # déjà écrit en base ; on le dit, l'agent retirera le fichier.
            rapport["avertissement"] = (f"Crédits chargés, mais le fichier n'a pas pu être "
                                        f"déplacé dans « traites » ({e}). Retirez-le du dépôt "
                                        f"pour qu'il ne soit pas rechargé.")
    return rapport


@router.get("/chargements")
def list_chargements(annee: int = Query(None), limit: int = Query(50, le=500),
                     conn=Depends(get_db), _=Depends(get_current_user)):
    """Historique des chargements, simulations comprises."""
    where, vals = ["1=1"], []
    if annee:
        where.append("annee=%s"); vals.append(annee)
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(CHG_COLS)} FROM poldoc_chargements "
                f"WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT %s", vals + [limit])
    lignes = [_dict(r, CHG_COLS) for r in cur.fetchall()]
    cur.close()
    for ligne in lignes:
        if isinstance(ligne.get("rapport"), str):
            try:
                ligne["rapport"] = json.loads(ligne["rapport"])
            except ValueError:
                ligne["rapport"] = None
        ligne["montant_total"] = float(ligne["montant_total"] or 0)
    return lignes


@router.get("/chargements/{cid}/rejets.csv")
def export_rejets(cid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Rapport de rejets d'un chargement, au format tableur.

    L'agent le renvoie tel quel au service financier : chaque ligne porte son
    numéro dans le fichier d'origine et la raison du rejet en clair.
    """
    cur = conn.cursor()
    cur.execute("SELECT rapport, fichier FROM poldoc_chargements WHERE id=%s", (cid,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Chargement introuvable")
    rapport = row[0]
    if isinstance(rapport, str):
        rapport = json.loads(rapport or "{}")
    rejets = (rapport or {}).get("rejets", [])
    contenu = budget.rapport_csv(rejets)
    nom = os.path.basename(str(row[1] or "credits"))
    nom = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode() or "credits"
    return Response(
        content=contenu.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="rejets_{cid}_{nom}.csv"'})


@router.post("/chargements/{cid}/annuler")
def annuler_chargement(cid: int, body: AnnulationIn, request: Request,
                       conn=Depends(get_db), user=Depends(get_current_user)):
    """Contrepasse en une fois tous les mouvements d'un chargement appliqué.

    Un fichier erroné se rattrape ainsi sans ressaisie : chaque ligne retrouve la
    dotation qu'elle avait avant le chargement, et le journal garde les deux
    passages.
    """
    cur = conn.cursor()
    cur.execute("SELECT statut FROM poldoc_chargements WHERE id=%s", (cid,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Chargement introuvable")
    if row[0] != "applique":
        raise HTTPException(409, "Seul un chargement appliqué se contrepasse.")
    cur = conn.cursor()
    cur.execute("SELECT id FROM poldoc_mouvements WHERE chargement_id=%s AND annule_le IS NULL "
                "AND type='chargement' ORDER BY id DESC", (cid,))
    mouvements = [r[0] for r in cur.fetchall()]
    cur.close()
    if not mouvements:
        raise HTTPException(409, "Ce chargement n'a plus aucun mouvement à contrepasser.")
    faits, refus = [], []
    for mid in mouvements:
        try:
            faits.append(contrepasser_mouvement(
                mid, AnnulationIn(motif=body.motif or f"Annulation du chargement n° {cid}"),
                request, conn, user)["contrepassation_id"])
        except HTTPException as e:
            refus.append({"mouvement_id": mid, "motif": e.detail})
    return {"ok": not refus, "contrepasses": len(faits), "refus": refus}
