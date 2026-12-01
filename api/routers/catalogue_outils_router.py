"""Outils du catalogue : dépôts externes, tomes manquants, cote proposée, éléments RDA,
types de notice, lots d'autorités, traitements récurrents et réglages."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from auth import get_current_user, require_admin_general, require_module_admin
from db import get_db
from routers.acquisitions_suivi_router import _tableur
from services import perimetre, statuts_exemplaire

router = APIRouter(prefix="/api", tags=["catalogue"])


def _dates(d: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in d.items()}


# ══ Dépôts externes : médiathèque départementale, prêteur, autre réseau ═════════

class DepotIn(BaseModel):
    nom: str
    site_id: Optional[int] = None
    fonds_id: Optional[int] = None
    date_arrivee: Optional[date] = None
    date_retour_prevue: Optional[date] = None
    note: Optional[str] = None


def _depot_ou_404(cur, depot_id: int) -> dict:
    cur.execute("""SELECT d.*, s.nom AS site_nom, f.nom AS fonds_nom FROM depots_externes d
                   LEFT JOIN sites s ON s.id=d.site_id LEFT JOIN fonds f ON f.id=d.fonds_id WHERE d.id=%s""", (depot_id,))
    d = cur.fetchone()
    if not d:
        raise HTTPException(404, "Dépôt introuvable")
    return _dates(d)


@router.get("/depots", summary="Dépôts reçus d'un prêteur extérieur")
def lister_depots(statut: str = "", site_id: Optional[int] = None, conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "d.site_id")
    where, vals = [filtre], list(valeurs)
    if statut:
        where.append("d.statut=%s"); vals.append(statut)
    if site_id:
        where.append("d.site_id=%s"); vals.append(site_id)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT d.*, s.nom AS site_nom, f.nom AS fonds_nom,
                           (SELECT COUNT(*) FROM depot_exemplaires x WHERE x.depot_id=d.id) AS nb_total,
                           (SELECT COUNT(*) FROM depot_exemplaires x WHERE x.depot_id=d.id AND x.statut='en_depot') AS nb_en_depot,
                           (SELECT COUNT(*) FROM depot_exemplaires x WHERE x.depot_id=d.id AND x.statut='rendu') AS nb_rendus,
                           (SELECT COUNT(*) FROM depot_exemplaires x WHERE x.depot_id=d.id AND x.statut='retire') AS nb_retires
                    FROM depots_externes d LEFT JOIN sites s ON s.id=d.site_id LEFT JOIN fonds f ON f.id=d.fonds_id
                    WHERE {' AND '.join(where)} ORDER BY d.created_at DESC""", vals)
    lignes = [_dates(l) for l in cur.fetchall()]
    cur.close()
    return lignes


@router.post("/depots", status_code=201, summary="Ouvrir un dépôt")
def creer_depot(body: DepotIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if not body.nom.strip():
        raise HTTPException(400, "Le nom du dépôt est obligatoire")
    site_id = perimetre.site_cible(conn, user, body.site_id)
    cur = conn.cursor()
    cur.execute("INSERT INTO depots_externes (nom, site_id, fonds_id, date_arrivee, date_retour_prevue, note, created_by) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (body.nom.strip(), site_id, body.fonds_id, body.date_arrivee or date.today(), body.date_retour_prevue,
                 body.note, user.get("login", "")))
    depot_id = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": depot_id}


@router.get("/depots/{depot_id}", summary="Contenu d'un dépôt")
def lire_depot(depot_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    d = _depot_ou_404(cur, depot_id)
    cur.execute("""SELECT x.id, x.exemplaire_id, x.code_barres, x.titre, x.statut, x.date_retour,
                          e.cote, e.section, e.statut AS statut_exemplaire
                   FROM depot_exemplaires x LEFT JOIN exemplaires e ON e.id=x.exemplaire_id
                   WHERE x.depot_id=%s ORDER BY x.statut, x.titre""", (depot_id,))
    d["exemplaires"] = [_dates(l) for l in cur.fetchall()]
    cur.close()
    return d


@router.put("/depots/{depot_id}", summary="Modifier un dépôt")
def modifier_depot(depot_id: int, body: DepotIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    _depot_ou_404(cur, depot_id)
    cur.execute("UPDATE depots_externes SET nom=%s, fonds_id=%s, date_arrivee=%s, date_retour_prevue=%s, note=%s WHERE id=%s",
                (body.nom.strip(), body.fonds_id, body.date_arrivee, body.date_retour_prevue, body.note, depot_id))
    conn.commit(); cur.close()
    return {"ok": True}


class CodesIn(BaseModel):
    codes_barres: List[str]


@router.post("/depots/{depot_id}/exemplaires", summary="Rattacher au dépôt des exemplaires déjà présents")
def rattacher_exemplaires(depot_id: int, body: CodesIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    d = _depot_ou_404(cur, depot_id)
    ajoutes, inconnus = 0, []
    for code in {c.strip() for c in body.codes_barres if c.strip()}:
        cur.execute("""SELECT e.id, sz.valeur AS titre FROM exemplaires e
                       LEFT JOIN zones z ON z.notice_id=e.notice_id AND z.code='200'
                       LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'
                       WHERE e.code_barres=%s AND e.site_id=%s LIMIT 1""", (code, d["site_id"]))
        ex = cur.fetchone()
        if not ex:
            inconnus.append(code)
            continue
        cur.execute("INSERT IGNORE INTO depot_exemplaires (depot_id, exemplaire_id, code_barres, titre) VALUES (%s,%s,%s,%s)",
                    (depot_id, ex["id"], code, (ex["titre"] or "")[:255]))
        ajoutes += cur.rowcount
        if d["fonds_id"]:
            cur.execute("UPDATE exemplaires SET fonds_id=%s WHERE id=%s", (d["fonds_id"], ex["id"]))
    conn.commit(); cur.close()
    return {"ajoutes": ajoutes, "inconnus": inconnus}


def _maj_statut_depot(cur, depot_id: int) -> str:
    cur.execute("SELECT COUNT(*) AS n FROM depot_exemplaires WHERE depot_id=%s AND statut='en_depot'", (depot_id,))
    reste = cur.fetchone()["n"]
    statut = "en_cours" if reste else "clos"
    cur.execute("UPDATE depots_externes SET statut=%s WHERE id=%s", (statut, depot_id))
    return statut


@router.post("/depots/{depot_id}/retour", summary="Retour partiel ou total au prêteur",
             description="Pointe les codes-barres rendus. Un document en prêt reste au dépôt et le compte rendu le signale.")
def retour_depot(depot_id: int, body: CodesIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    _depot_ou_404(cur, depot_id)
    rendus, en_pret, hors_depot = [], [], []
    for code in {c.strip() for c in body.codes_barres if c.strip()}:
        cur.execute("""SELECT x.id, x.exemplaire_id, x.statut, e.statut AS statut_ex FROM depot_exemplaires x
                       LEFT JOIN exemplaires e ON e.id=x.exemplaire_id
                       WHERE x.depot_id=%s AND x.code_barres=%s""", (depot_id, code))
        x = cur.fetchone()
        if not x or x["statut"] != "en_depot":
            hors_depot.append(code)
        elif x["statut_ex"] == "pretee":
            en_pret.append(code)
        else:
            cur.execute("UPDATE depot_exemplaires SET statut='rendu', date_retour=CURDATE() WHERE id=%s", (x["id"],))
            # Le document repart : il sort des rayons et du prêt tout de suite.
            cur.execute("UPDATE exemplaires SET pret_possible=0, reservable=0, statut='retiree' WHERE id=%s "
                        "AND EXISTS (SELECT 1 FROM exemplaire_statuts WHERE famille='statut' AND code='retiree')",
                        (x["exemplaire_id"],))
            cur.execute("UPDATE exemplaires SET pret_possible=0, reservable=0 WHERE id=%s", (x["exemplaire_id"],))
            rendus.append(code)
    statut = _maj_statut_depot(cur, depot_id)
    conn.commit(); cur.close()
    return {"rendus": rendus, "en_pret": en_pret, "hors_depot": hors_depot, "statut_depot": statut}


@router.post("/depots/{depot_id}/retirer", summary="Retirer du catalogue les exemplaires rendus",
             description="Supprime les exemplaires rendus et, sur demande, la notice restée sans exemplaire.")
def retirer_depot(depot_id: int, supprimer_notices: bool = Query(False), conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    _depot_ou_404(cur, depot_id)
    cur.execute("""SELECT x.id, x.exemplaire_id, e.notice_id FROM depot_exemplaires x
                   JOIN exemplaires e ON e.id=x.exemplaire_id WHERE x.depot_id=%s AND x.statut='rendu'""", (depot_id,))
    lignes = cur.fetchall()
    notices = set()
    for x in lignes:
        cur.execute("DELETE FROM exemplaires WHERE id=%s", (x["exemplaire_id"],))
        cur.execute("UPDATE depot_exemplaires SET statut='retire', exemplaire_id=NULL WHERE id=%s", (x["id"],))
        notices.add(x["notice_id"])
    notices_retirees = 0
    if supprimer_notices:
        for nid in notices:
            cur.execute("SELECT COUNT(*) AS n FROM exemplaires WHERE notice_id=%s", (nid,))
            if cur.fetchone()["n"] == 0:
                cur.execute("UPDATE notices SET statut='supprime' WHERE id=%s", (nid,))
                notices_retirees += 1
    conn.commit(); cur.close()
    return {"exemplaires_retires": len(lignes), "notices_retirees": notices_retirees}


@router.get("/depots/{depot_id}/bordereau", summary="Bordereau du dépôt en tableur")
def bordereau_depot(depot_id: int, format: str = Query("csv"), statut: str = "", conn=Depends(get_db), _=Depends(get_current_user)):
    if format not in ("csv", "xlsx"):
        raise HTTPException(400, "Format inconnu")
    d = lire_depot(depot_id, conn)
    lignes = [x for x in d["exemplaires"] if not statut or x["statut"] == statut]
    return _tableur(["Code-barres", "Titre", "Cote", "État", "Retour"],
                    [[x["code_barres"], x["titre"], x["cote"], x["statut"], x["date_retour"]] for x in lignes],
                    format, f"depot_{depot_id}")


# ══ Séries : tomes manquants ═══════════════════════════════════════════════════

def _numero_tome(texte) -> Optional[int]:
    m = re.search(r"\d+", str(texte or ""))
    return int(m.group()) if m else None


def _plage_manquante(numeros: set) -> list:
    return [n for n in range(1, max(numeros) + 1) if n not in numeros] if numeros else []


def calculer_manques(cur, site_id: Optional[int] = None, serie: str = "", limite: int = 200) -> list:
    """Compare les tomes présents d'une série à la suite 1…n.

    Une série se reconnaît à sa zone 461 (ensemble) ou 225 (collection) qui porte un numéro.
    Le numéro vient de $v, à défaut de la tomaison de l'exemplaire. Avec un site, seuls ses
    exemplaires comptent : un tome présent ailleurs dans le réseau manque ici.
    """
    conditions = ["n.statut<>'supprime'"]
    valeurs: list = []
    jointure_ex = "JOIN exemplaires e ON e.notice_id=n.id AND e.statut NOT IN ('desherbee','perdue')"
    if site_id:
        jointure_ex += " AND e.site_id=%s"
        valeurs.append(site_id)
    cur.execute(f"""
        SELECT n.id AS notice_id, z.code, st.valeur AS serie, sv.valeur AS volume, e.tomaison, e.site_id
        FROM notices n {jointure_ex}
        JOIN zones z ON z.notice_id=n.id AND z.code IN ('461','225')
        JOIN sous_zones st ON st.zone_id=z.id AND st.code=IF(z.code='461','t','a')
        LEFT JOIN sous_zones sv ON sv.zone_id=z.id AND sv.code='v'
        WHERE {' AND '.join(conditions)}""", valeurs)
    series: dict = {}
    for l in cur.fetchall():
        nom = (l["serie"] or "").strip()
        if not nom:
            continue
        cle = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().casefold()
        numero = _numero_tome(l["volume"]) or _numero_tome(l["tomaison"])
        s = series.setdefault(cle, {"serie": nom, "numeros": set(), "notices": set()})
        s["notices"].add(l["notice_id"])
        if numero and numero < 1000:
            s["numeros"].add(numero)
    filtre = serie.casefold().strip()
    # Une collection d'éditeur numérote tous ses titres : sous ce taux de présence, elle ne se lit pas comme une série.
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='series_manques_taux_min'")
    ligne = cur.fetchone()
    valeur = (ligne["valeur"] if ligne else "") or ""
    taux_min = int(valeur) if str(valeur).isascii() and str(valeur).isdigit() else 30
    sortie = []
    for s in series.values():
        manquants = _plage_manquante(s["numeros"])
        if not manquants or (filtre and filtre not in s["serie"].casefold()):
            continue
        if not filtre and 100 * len(s["numeros"]) < taux_min * (len(s["numeros"]) + len(manquants)):
            continue
        sortie.append({"serie": s["serie"], "presents": sorted(s["numeros"]), "manquants": manquants,
                       "nb_notices": len(s["notices"]), "notice_ids": sorted(s["notices"])[:50]})
    sortie.sort(key=lambda x: (-len(x["manquants"]), x["serie"].casefold()))
    return sortie[:limite]


@router.get("/series/manques", summary="Tomes manquants des séries",
            description="Liste les séries dont la numérotation présente un trou, pour le réseau ou pour une bibliothèque.")
def series_manques(site_id: Optional[int] = None, serie: str = "", limite: int = Query(200, le=1000),
                   conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    lignes = calculer_manques(cur, site_id, serie, limite)
    cur.close()
    return {"total": len(lignes), "series": lignes}


# ══ Cote proposée ══════════════════════════════════════════════════════════════

def _valeur_zone(cur, notice_id: int, zone: str, sous_zone: str) -> str:
    cur.execute("SELECT s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id "
                "WHERE z.notice_id=%s AND z.code=%s AND s.code=%s ORDER BY z.position, s.position LIMIT 1",
                (notice_id, zone, sous_zone))
    l = cur.fetchone()
    return (l[0] or "").strip() if l else ""


def _trois_lettres(texte: str) -> str:
    plat = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z]", "", plat).upper()[:3]


@router.get("/catalogue/proposer-cote", summary="Proposition de cote pour un exemplaire",
            description="Applique la règle de l'établissement aux zones de la notice : indice, auteur, titre, section, année.")
def proposer_cote(notice_id: int, section: str = "", conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT type_doc FROM notices WHERE id=%s", (notice_id,))
    n = cur.fetchone()
    if not n:
        cur.close(); raise HTTPException(404, "Notice introuvable")
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='cote_regle'")
    r = cur.fetchone()
    regle = (r[0] if r and r[0] else "{classe} {auteur3}")
    classe = _valeur_zone(cur, notice_id, "676", "a") or _valeur_zone(cur, notice_id, "686", "a")
    auteur = _valeur_zone(cur, notice_id, "700", "a") or _valeur_zone(cur, notice_id, "710", "a")
    titre = _valeur_zone(cur, notice_id, "200", "a")
    annee = _valeur_zone(cur, notice_id, "210", "d")
    valeurs = {"classe": classe, "auteur3": _trois_lettres(auteur), "titre3": _trois_lettres(titre),
               "section": section, "annee": (re.search(r"\d{4}", annee).group() if re.search(r"\d{4}", annee) else ""),
               "type": n[0] or ""}
    cote = re.sub(r"\{(\w+)\}", lambda m: valeurs.get(m.group(1), ""), regle)
    cur.close()
    return {"cote": re.sub(r"\s+", " ", cote).strip(), "regle": regle, "elements": valeurs}


# ══ Éléments RDA (UNIMARC 181, 182, 183) ═══════════════════════════════════════

# Valeurs d'origine des zones 181, 182 et 183, par type de notice. Les codes viennent de
# la liste RDAfrCarrier du Comité français Unimarc et du mémo de catalogage de l'Abes ;
# l'administrateur les ajuste dans les réglages du catalogue, et y ajoute ses propres types.
RDA_PAR_TYPE = {
    "monographie": ("txt", "n", "nga"), "texte_imprime": ("txt", "n", "nga"), "periodique": ("txt", "n", "nga"),
    "manuscrit": ("txt", "n", "nga"), "carte": ("cri", "n", "nda"),
    "dvd": ("tdi", "v", "vcc"), "video": ("tdi", "v", "vcc"),
    "document_sonore": ("spw", "s", "sea"), "musique": ("prm", "s", "sea"), "musique_notee": ("ntm", "n", "nga"),
    "numerique": ("txt", "c", "ceb"), "ressource_electronique": ("txt", "c", "ceb"), "multimedia": ("xxx", "c", "caz"),
    "objet": ("tdf", "n", "nez"),
}
_RDA_FORMAT = {"contenu": re.compile(r"^[a-z]{3}$"), "mediation": re.compile(r"^[a-z]$"), "support": re.compile(r"^[a-z]{3}$")}


def correspondance_rda(cur) -> dict:
    """Trio (contenu, médiation, support) de chaque type de notice : réglage, sinon valeurs d'origine."""
    table = dict(RDA_PAR_TYPE)
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='rda_correspondance'")
    ligne = cur.fetchone()
    if ligne and ligne[0]:
        try:
            for code, trio in json.loads(ligne[0]).items():
                table[code] = (trio["contenu"], trio["mediation"], trio["support"])
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    return table


@router.get("/catalogue/rda", summary="Correspondance entre types de notice et éléments RDA")
def lire_rda(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    table = correspondance_rda(cur)
    cur.close()
    return {c: {"contenu": t[0], "mediation": t[1], "support": t[2]} for c, t in table.items()}


class CorrespondanceRdaIn(BaseModel):
    correspondance: dict


@router.put("/catalogue/rda", summary="Modifier la correspondance RDA")
def ecrire_rda(body: CorrespondanceRdaIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    propre = {}
    for code, trio in body.correspondance.items():
        if not isinstance(trio, dict):
            raise HTTPException(400, f"Valeurs attendues pour le type {code}")
        for champ, motif in _RDA_FORMAT.items():
            if not motif.match(str(trio.get(champ) or "")):
                raise HTTPException(400, f"Code RDA invalide pour le type {code} : {champ}")
        propre[code] = {c: trio[c] for c in _RDA_FORMAT}
    cur = conn.cursor()
    cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES ('rda_correspondance',%s) "
                "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (json.dumps(propre),))
    conn.commit(); cur.close()
    return {"ok": True}


@router.post("/catalogue/notices/{notice_id}/rda", summary="Ajouter les éléments RDA déduits du type de document",
             description="Ajoute les zones 181, 182 et 183 absentes. Une zone déjà présente reste telle quelle.")
def completer_rda(notice_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT type_doc FROM notices WHERE id=%s", (notice_id,))
    n = cur.fetchone()
    if not n:
        cur.close(); raise HTTPException(404, "Notice introuvable")
    valeurs = correspondance_rda(cur).get(n[0])
    if not valeurs:
        cur.close(); raise HTTPException(400, f"Aucune correspondance RDA pour le type {n[0]}")
    ajoutees = []
    cur.execute("SELECT COALESCE(MAX(position),0) FROM zones WHERE notice_id=%s", (notice_id,))
    position = cur.fetchone()[0]
    zones = (("181", " ", "c", valeurs[0], "rdacontent"), ("182", " ", "c", valeurs[1], "rdamedia"),
             ("183", "1", "a", valeurs[2], "RDAfrCarrier"))
    for code, ind2, sous_zone, valeur, source in zones:
        cur.execute("SELECT 1 FROM zones WHERE notice_id=%s AND code=%s", (notice_id, code))
        if cur.fetchone():
            continue
        position += 1
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,' ',%s,%s)", (notice_id, code, ind2, position))
        zone_id = cur.lastrowid
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,0)", (zone_id, sous_zone, valeur))
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'2',%s,1)", (zone_id, source))
        ajoutees.append(code)
    conn.commit(); cur.close()
    return {"ajoutees": ajoutees}


# ══ Types de notice ════════════════════════════════════════════════════════════

@router.get("/types-notice", summary="Types de notice")
def lister_types_notice(actifs: bool = True, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT code, libelle, position, actif, systeme FROM types_notice "
                + ("WHERE actif=1 " if actifs else "") + "ORDER BY position, libelle")
    lignes = cur.fetchall()
    cur.close()
    for l in lignes:
        l["actif"], l["systeme"] = bool(l["actif"]), bool(l["systeme"])
    return lignes


class TypeNoticeIn(BaseModel):
    code: str
    libelle: str
    position: int = 100
    actif: bool = True


@router.put("/types-notice", summary="Ajouter ou modifier un type de notice")
def ecrire_type_notice(body: TypeNoticeIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    if not statuts_exemplaire.code_valide(body.code) or not body.libelle.strip():
        raise HTTPException(400, "Code de 2 à 40 lettres minuscules, chiffres ou tirets bas, et libellé obligatoire")
    import migrations_catalogue
    cur = conn.cursor()
    cur.execute("SELECT column_type FROM information_schema.columns WHERE table_schema=DATABASE() "
                "AND table_name='notices' AND column_name='type_doc'")
    brut = cur.fetchone()[0]
    brut = brut.decode() if isinstance(brut, (bytes, bytearray)) else str(brut)
    presentes = migrations_catalogue.valeurs_enum(brut)
    if presentes and body.code not in presentes:
        # On lit les valeurs réelles et on ajoute : une base ancienne garde les siennes.
        liste = ",".join("'" + v.replace("'", "''") + "'" for v in presentes + [body.code])
        cur.execute(f"ALTER TABLE notices MODIFY type_doc ENUM({liste}) DEFAULT 'monographie'")
    cur.execute("INSERT INTO types_notice (code, libelle, position, actif) VALUES (%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE libelle=VALUES(libelle), position=VALUES(position), actif=VALUES(actif)",
                (body.code, body.libelle.strip(), body.position, int(body.actif)))
    conn.commit(); cur.close()
    return {"ok": True}


# ══ Autorités par lot ══════════════════════════════════════════════════════════

class LotAutoritesIn(BaseModel):
    ids: List[int]
    action: str            # statut | agence | fusionner | supprimer
    valeur: Optional[str] = None
    cible_id: Optional[int] = None
    apercu: bool = False


@router.post("/catalogue/autorites/lot", summary="Modifier des autorités par lot",
             description="Change le statut ou l'agence, fusionne vers une autorité ou supprime celles sans notice liée, avec aperçu.")
def lot_autorites(body: LotAutoritesIn, conn=Depends(get_db), user=Depends(require_module_admin("catalogage"))):
    if not body.ids:
        raise HTTPException(400, "Sélectionnez au moins une autorité")
    if body.action not in ("statut", "agence", "fusionner", "supprimer"):
        raise HTTPException(400, "Action inconnue")
    marques = ",".join(["%s"] * len(body.ids))
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT a.id, a.forme_retenue, a.statut, a.source_agence,
                           (SELECT COUNT(*) FROM zone_autorite_links l WHERE l.autorite_id=a.id) AS nb_liens
                    FROM autorites a WHERE a.id IN ({marques})""", body.ids)
    lignes = cur.fetchall()
    if body.apercu:
        cur.close()
        return {"apercu": lignes, "total": len(lignes), "liens_touches": sum(l["nb_liens"] for l in lignes)}
    modifiees, ignorees = 0, []
    if body.action == "statut":
        if body.valeur not in ("validee", "provisoire", "supprimee"):
            cur.close(); raise HTTPException(400, "Statut d'autorité inconnu")
        cur.execute(f"UPDATE autorites SET statut=%s WHERE id IN ({marques})", [body.valeur] + body.ids)
        modifiees = cur.rowcount
    elif body.action == "agence":
        cur.execute(f"UPDATE autorites SET source_agence=%s WHERE id IN ({marques})", [body.valeur or None] + body.ids)
        modifiees = cur.rowcount
    elif body.action == "supprimer":
        for l in lignes:
            if l["nb_liens"]:
                ignorees.append({"id": l["id"], "motif": f"{l['nb_liens']} notice(s) liée(s)"})
                continue
            cur.execute("DELETE FROM autorites WHERE id=%s", (l["id"],))
            modifiees += 1
    conn.commit(); cur.close()
    if body.action == "fusionner":
        if not body.cible_id:
            raise HTTPException(400, "Choisissez l'autorité à conserver")
        from routers.autorites import merge_autorites
        for aid in body.ids:
            if aid != body.cible_id:
                merge_autorites(body.cible_id, aid, conn, user)
                modifiees += 1
    return {"modifiees": modifiees, "ignorees": ignorees}


# ══ Traitements récurrents sur un panier ═══════════════════════════════════════

FREQUENCES = {"quotidienne": 1, "hebdomadaire": 7, "mensuelle": 30, "annuelle": 365}


class TraitementIn(BaseModel):
    panier_id: int
    libelle: str
    action: str
    params: dict = {}
    frequence: str = "mensuelle"
    prochaine_execution: datetime
    actif: bool = True


def _controler_traitement(conn, body: TraitementIn, user) -> None:
    from routers.paniers_router import SCALAR_ACTIONS
    if body.frequence not in FREQUENCES:
        raise HTTPException(400, "Fréquence inconnue")
    if not body.libelle.strip():
        raise HTTPException(400, "Nommez le traitement")
    cur = conn.cursor()
    cur.execute("SELECT type_entite FROM paniers WHERE id=%s AND user_id=%s", (body.panier_id, int(user["sub"])))
    p = cur.fetchone()
    if not p:
        cur.close(); raise HTTPException(404, "Panier introuvable")
    if (p[0], body.action) not in SCALAR_ACTIONS:
        cur.close(); raise HTTPException(400, "Seules les corrections simples se répètent : statut, localisation, section, type, prêtable, réservable")
    cur.execute("SELECT item_id FROM panier_items WHERE panier_id=%s", (body.panier_id,))
    perimetre.refuser_lot_hors_perimetre(conn, user, p[0], [l[0] for l in cur.fetchall()])
    cur.close()


@router.get("/traitements-recurrents", summary="Traitements récurrents de l'agent")
def lister_traitements(conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT t.*, p.nom AS panier_nom FROM traitements_recurrents t JOIN paniers p ON p.id=t.panier_id
                   WHERE t.user_id=%s ORDER BY t.prochaine_execution""", (int(user["sub"]),))
    lignes = []
    for l in cur.fetchall():
        l = _dates(l)
        l["params"] = json.loads(l["params"] or "{}")
        l["actif"] = bool(l["actif"])
        lignes.append(l)
    cur.close()
    return lignes


@router.post("/traitements-recurrents", status_code=201, summary="Enregistrer un traitement récurrent")
def creer_traitement(body: TraitementIn, conn=Depends(get_db), user=Depends(get_current_user)):
    _controler_traitement(conn, body, user)
    cur = conn.cursor()
    cur.execute("INSERT INTO traitements_recurrents (user_id, panier_id, libelle, action, params, frequence, prochaine_execution, actif) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (int(user["sub"]), body.panier_id, body.libelle.strip(), body.action, json.dumps(body.params),
                 body.frequence, body.prochaine_execution, int(body.actif)))
    tid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": tid}


@router.delete("/traitements-recurrents/{tid}", summary="Supprimer un traitement récurrent")
def supprimer_traitement(tid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM traitements_recurrents WHERE id=%s AND user_id=%s", (tid, int(user["sub"])))
    if cur.rowcount == 0:
        cur.close(); raise HTTPException(404, "Traitement introuvable")
    conn.commit(); cur.close()
    return {"ok": True}


def planifier_traitements_dus(conn) -> int:
    """Pose une correction planifiée pour chaque traitement échu : le passage habituel l'exécute,
    avec le périmètre actuel de l'agent qui l'a enregistré."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT t.*, p.type_entite FROM traitements_recurrents t JOIN paniers p ON p.id=t.panier_id
                   WHERE t.actif=1 AND t.prochaine_execution<=NOW() LIMIT 100""")
    dus = cur.fetchall()
    for t in dus:
        cur.execute("INSERT INTO batch_jobs (panier_id, type_entite, action, params, date_execution, user_id) "
                    "VALUES (%s,%s,%s,%s,NOW(),%s)",
                    (t["panier_id"], t["type_entite"], t["action"], t["params"] or "{}", t["user_id"]))
        suivante = t["prochaine_execution"]
        pas = timedelta(days=FREQUENCES.get(t["frequence"], 30))
        maintenant = datetime.now()
        while suivante <= maintenant:
            suivante += pas
        cur.execute("UPDATE traitements_recurrents SET prochaine_execution=%s, derniere_execution=NOW(), "
                    "dernier_resultat='Correction transmise' WHERE id=%s", (suivante, t["id"]))
    conn.commit(); cur.close()
    return len(dus)


# ══ Réglages du catalogue ══════════════════════════════════════════════════════

REGLAGES_CATALOGUE = {
    "cote_regle": "{classe} {auteur3}",
    "recherche_champs_simple": "",
    "recherche_raccourcis": "",
    "recherche_phonetique_active": "1",
    "recherche_phonetique_seuil": "20",
    "series_manques_taux_min": "30",
    "codes_pilon": "",
    "export_995_correspondance": "",
    "statut_pret_hors_site": statuts_exemplaire.STATUT_HORS_SITE_DEFAUT,
}


@router.get("/catalogue/reglages", summary="Réglages du catalogue")
def lire_reglages(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    marques = ",".join(["%s"] * len(REGLAGES_CATALOGUE))
    cur.execute(f"SELECT cle, valeur FROM parametres_globaux WHERE cle IN ({marques})", list(REGLAGES_CATALOGUE))
    lus = dict(cur.fetchall())
    cur.close()
    return {c: (lus[c] if lus.get(c) is not None else d) for c, d in REGLAGES_CATALOGUE.items()}


class ReglagesIn(BaseModel):
    reglages: dict


@router.put("/catalogue/reglages", summary="Modifier les réglages du catalogue")
def ecrire_reglages(body: ReglagesIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    for cle, valeur in body.reglages.items():
        if cle not in REGLAGES_CATALOGUE:
            cur.close(); raise HTTPException(400, f"Réglage inconnu : {cle}")
        texte = str(valeur)
        if cle == "recherche_raccourcis" and texte.strip():
            try:
                liste = json.loads(texte)
                assert isinstance(liste, list) and all({"label", "zone", "sous_zone"} <= set(x) for x in liste)
            except (ValueError, AssertionError, TypeError):
                cur.close(); raise HTTPException(400, "Raccourcis attendus : une liste d'objets label, zone, sous_zone")
        if cle == "statut_pret_hors_site" and texte.strip() and not statuts_exemplaire.lire(cur, "statut", texte.strip()):
            cur.close(); raise HTTPException(400, f"Statut inconnu : {texte}")
        if cle == "export_995_correspondance" and texte.strip():
            from importers.exporters import CHAMPS_995
            try:
                table = json.loads(texte)
                assert isinstance(table, dict) and set(table) <= set(CHAMPS_995)
                assert all(re.fullmatch(r"[a-z0-9]?", str(v)) for v in table.values())
                pleines = [v for v in table.values() if v]
                assert len(pleines) == len(set(pleines))
            except (ValueError, AssertionError, TypeError):
                cur.close(); raise HTTPException(400, "Chaque donnée de l'exemplaire attend une sous-zone distincte, d'une lettre ou d'un chiffre")
        if cle == "series_manques_taux_min" and not (texte.isascii() and texte.isdigit() and int(texte) <= 100):
            cur.close(); raise HTTPException(400, "Le taux se compte de 0 à 100.")
        if cle == "recherche_phonetique_seuil" and not (texte.isdigit() and int(texte) > 0):
            cur.close(); raise HTTPException(400, "Le seuil se compte en résultats")
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, texte))
    conn.commit(); cur.close()
    return {"ok": True}


# ══ Historique des statistiques ════════════════════════════════════════════════

def photographier_mois(conn, annee: int, mois: int) -> int:
    """Fige les compteurs d'un mois : supprimer un exemplaire ou un prêt ensuite ne change plus l'histoire."""
    debut = date(annee, mois, 1)
    fin = date(annee + (mois == 12), (mois % 12) + 1, 1)
    cur = conn.cursor()
    requetes = {
        "prets": ("SELECT COALESCE(p.site_pret_id, e.site_id, 0), COALESCE(e.section,''), COUNT(*) FROM prets p "
                  "JOIN exemplaires e ON e.id=p.exemplaire_id WHERE p.date_pret>=%s AND p.date_pret<%s GROUP BY 1,2", (debut, fin)),
        "acquisitions": ("SELECT COALESCE(site_id,0), COALESCE(section,''), COUNT(*) FROM exemplaires "
                         "WHERE date_acquisition>=%s AND date_acquisition<%s GROUP BY 1,2", (debut, fin)),
        "fonds": ("SELECT COALESCE(site_id,0), COALESCE(section,''), COUNT(*) FROM exemplaires "
                  "WHERE statut<>'desherbee' AND (date_acquisition IS NULL OR date_acquisition<%s) GROUP BY 1,2", (fin,)),
        "inscriptions": ("SELECT COALESCE(site_id,0), '', COUNT(*) FROM usagers "
                         "WHERE date_inscription>=%s AND date_inscription<%s GROUP BY 1,2", (debut, fin)),
        "emprunteurs": ("SELECT COALESCE(p.site_pret_id,0), '', COUNT(DISTINCT p.usager_id) FROM prets p "
                        "WHERE p.date_pret>=%s AND p.date_pret<%s AND p.usager_id IS NOT NULL GROUP BY 1,2", (debut, fin)),
        "reservations": ("SELECT COALESCE(site_id,0), '', COUNT(*) FROM reservations "
                         "WHERE date_resa>=%s AND date_resa<%s GROUP BY 1,2", (debut, fin)),
    }
    # Le même relevé par type de document, dans sa table : les totaux du mois ne changent pas.
    par_type = {
        "prets": ("SELECT COALESCE(p.site_pret_id, e.site_id, 0), COALESCE(e.section,''), COALESCE(n.type_doc,''), COUNT(*) FROM prets p "
                  "JOIN exemplaires e ON e.id=p.exemplaire_id JOIN notices n ON n.id=e.notice_id "
                  "WHERE p.date_pret>=%s AND p.date_pret<%s GROUP BY 1,2,3", (debut, fin)),
        "acquisitions": ("SELECT COALESCE(e.site_id,0), COALESCE(e.section,''), COALESCE(n.type_doc,''), COUNT(*) FROM exemplaires e "
                         "JOIN notices n ON n.id=e.notice_id WHERE e.date_acquisition>=%s AND e.date_acquisition<%s GROUP BY 1,2,3", (debut, fin)),
        "fonds": ("SELECT COALESCE(e.site_id,0), COALESCE(e.section,''), COALESCE(n.type_doc,''), COUNT(*) FROM exemplaires e "
                  "JOIN notices n ON n.id=e.notice_id WHERE e.statut<>'desherbee' AND (e.date_acquisition IS NULL OR e.date_acquisition<%s) GROUP BY 1,2,3", (fin,)),
    }
    for mesure, (sql, params) in par_type.items():
        cur.execute(sql, params)
        for site, section, type_doc, valeur in cur.fetchall():
            cur.execute("INSERT INTO stats_historique_type (annee, mois, site_id, section, type_doc, mesure, valeur) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE valeur=GREATEST(valeur, VALUES(valeur))",
                        (annee, mois, int(site or 0), (section or "")[:100], (type_doc or "")[:40], mesure, int(valeur)))
    ecrites = 0
    for mesure, (sql, params) in requetes.items():
        cur.execute(sql, params)
        for site, section, valeur in cur.fetchall():
            cur.execute("INSERT INTO stats_historique_mensuel (annee, mois, site_id, section, mesure, valeur) "
                        "VALUES (%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE valeur=GREATEST(valeur, VALUES(valeur))",
                        (annee, mois, int(site or 0), (section or "")[:100], mesure, int(valeur)))
            ecrites += 1
    conn.commit(); cur.close()
    return ecrites


@router.get("/stats-historique", summary="Évolution des collections, acquisitions, prêts et emprunteurs au fil des ans")
def stats_historique(site_id: Optional[int] = None, section: str = "", type_doc: str = "", format: str = "json",
                     conn=Depends(get_db), user=Depends(get_current_user)):
    sites = perimetre.sites_du_compte(conn, user)
    if site_id:
        perimetre.exiger_site(conn, user, site_id, sites)
        sites = [site_id]
    filtre, valeurs = perimetre.clause(sites, "site_id")
    where, vals = [filtre], list(valeurs)
    if section:
        where.append("section=%s"); vals.append(section)
    table = "stats_historique_mensuel"
    if type_doc:
        # Emprunteurs, inscriptions et réservations ne se ventilent pas par document : ces colonnes restent à zéro.
        table = "stats_historique_type"
        where.append("type_doc=%s"); vals.append(type_doc)
    cur = conn.cursor()
    # Le fonds se lit au dernier mois photographié de l'année ; les flux s'additionnent.
    cur.execute(f"SELECT annee, mesure, SUM(valeur) FROM {table} WHERE {' AND '.join(where)} "
                "AND mesure<>'fonds' GROUP BY annee, mesure", vals)
    annees: dict = {}
    for annee, mesure, valeur in cur.fetchall():
        annees.setdefault(annee, {})[mesure] = int(valeur)
    cur.execute(f"""SELECT h.annee, SUM(h.valeur) FROM {table} h
                    JOIN (SELECT annee, MAX(mois) AS m FROM {table} WHERE mesure='fonds' GROUP BY annee) d
                      ON d.annee=h.annee AND d.m=h.mois
                    WHERE h.mesure='fonds' AND {' AND '.join(where).replace('site_id', 'h.site_id').replace('section=', 'h.section=').replace('type_doc=', 'h.type_doc=')}
                    GROUP BY h.annee""", vals)
    for annee, valeur in cur.fetchall():
        annees.setdefault(annee, {})["fonds"] = int(valeur)
    cur.close()
    lignes = [{"annee": a, **{m: annees[a].get(m, 0) for m in ("fonds", "acquisitions", "prets", "emprunteurs", "inscriptions", "reservations")}}
              for a in sorted(annees)]
    if format in ("csv", "xlsx"):
        return _tableur(["Année", "Fonds", "Acquisitions", "Prêts", "Emprunteurs (somme des mois)", "Inscriptions", "Réservations"],
                        [[l["annee"], l["fonds"], l["acquisitions"], l["prets"], l["emprunteurs"], l["inscriptions"], l["reservations"]] for l in lignes],
                        format, "historique")
    return {"lignes": lignes}


@router.post("/stats-historique/photographier", summary="Calculer l'historique d'une période passée")
def photographier(annee: int = Query(...), conn=Depends(get_db), _=Depends(require_admin_general)):
    if not 2000 <= annee <= date.today().year:
        raise HTTPException(400, "Année invalide")
    total = 0
    for mois in range(1, 13):
        if date(annee, mois, 1) <= date.today():
            total += photographier_mois(conn, annee, mois)
    return {"lignes": total}
