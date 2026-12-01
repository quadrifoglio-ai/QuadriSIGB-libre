from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, model_validator
from typing import Optional, List
from datetime import date, datetime, timedelta
import json as _json
from db import get_db
from auth import get_current_user, get_current_user_optional
from services import historique_catalogage as hist
from services import exemplaire_cotation, code_barres, perimetre, statuts_exemplaire
from services.localisation_temporaire import sql_localisation_effective

router = APIRouter(prefix="/api/exemplaires", tags=["exemplaires"])


class ExemplaireIn(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _vide_vaut_absent(cls, valeurs):
        """Le formulaire envoie une chaîne vide pour un champ non rempli : ce n'est ni une date ni un nombre."""
        if isinstance(valeurs, dict):
            for champ in ("localisation_temporaire_fin", "date_acquisition", "date_inventaire", "date_derniere_circulation",
                          "prix", "nb_prets_total", "fonds_id", "fournisseur_id", "enveloppe_id", "site_id"):
                if valeurs.get(champ) == "":
                    valeurs = {**valeurs, champ: None}
        return valeurs

    code_barres: Optional[str] = None
    cote: Optional[str] = None
    cote_type: Optional[str] = None
    localisation: Optional[str] = None
    localisation_temporaire: Optional[str] = None
    localisation_temporaire_fin: Optional[date] = None
    zone_locale_1: Optional[str] = None
    zone_locale_2: Optional[str] = None
    zone_locale_3: Optional[str] = None
    section: Optional[str] = None
    type_doc: Optional[str] = None
    statut: str = 'disponible'
    pret_possible: bool = True
    reservable: bool = True
    etat_physique: int = 4
    flottant: bool = False
    fonds_id: Optional[int] = None
    site_id: Optional[int] = None
    date_acquisition: Optional[date] = None
    prix: Optional[float] = None
    mode_acquisition: str = 'achat'
    origine_acquisition: Optional[str] = None
    numero_inventaire: Optional[str] = None
    date_inventaire: Optional[date] = None
    tomaison: Optional[str] = None
    code_gestion: Optional[str] = None
    note_public_type: Optional[str] = None
    code_statistique: Optional[str] = None
    nb_prets_total: Optional[int] = None
    date_derniere_circulation: Optional[date] = None
    nouveaute: bool = False
    motif_pilon: Optional[str] = None
    message_circulation: Optional[str] = None
    fournisseur_id: Optional[int] = None
    enveloppe_id: Optional[int] = None
    note: Optional[str] = None
    note_interne: Optional[str] = None


_BOOL_FIELDS = {"pret_possible", "reservable", "flottant", "nouveaute"}
_FIELDS = [
    "code_barres", "cote", "cote_type", "localisation", "section", "type_doc", "statut",
    "localisation_temporaire", "localisation_temporaire_fin",
    "zone_locale_1", "zone_locale_2", "zone_locale_3",
    "pret_possible", "reservable", "etat_physique", "flottant", "fonds_id", "site_id",
    "date_acquisition", "prix", "mode_acquisition", "origine_acquisition",
    "numero_inventaire", "date_inventaire", "tomaison", "code_gestion",
    "note_public_type", "code_statistique", "nb_prets_total", "date_derniere_circulation",
    "nouveaute", "motif_pilon", "message_circulation", "fournisseur_id", "enveloppe_id", "note", "note_interne",
]


def _vals(data: "ExemplaireIn") -> dict:
    out = {}
    for f in _FIELDS:
        v = getattr(data, f)
        out[f] = int(bool(v)) if f in _BOOL_FIELDS else v
    return out


def _valider_listes_fermees(cur, data: "ExemplaireIn") -> None:
    """Refuse un type de cote ou une zone locale hors des listes autorisées.

    La liste déroulante de la fiche ne suffit pas : la reprise de données, les
    traitements par lot et l'API ouverte écrivent sans passer par elle, et une
    valeur inventée rendrait la facette de recherche illisible.
    """
    if not exemplaire_cotation.valide(data.cote_type):
        raise HTTPException(400, f"Type de cote inconnu : {data.cote_type}")
    statuts_exemplaire.exiger(cur, "statut", data.statut)
    statuts_exemplaire.exiger(cur, "gestion", data.code_gestion)
    for numero in (1, 2, 3):
        valeur = getattr(data, f"zone_locale_{numero}")
        if not valeur:
            continue
        cur.execute("SELECT valeur FROM exemplaire_zones_locales_valeurs "
                    "WHERE zone_numero=%s AND actif=1", (numero,))
        autorisees = {r[0] if not isinstance(r, dict) else r["valeur"] for r in cur.fetchall()}
        # Une zone sans valeur déclarée n'est pas encore paramétrée : rien à contrôler.
        if autorisees and valeur not in autorisees:
            raise HTTPException(400, f"Valeur hors liste pour la zone locale {numero} : {valeur}")


def _refuser_code_pris(cur, code: Optional[str], sauf: Optional[int] = None) -> None:
    """Un code déjà porté s'annonce à l'agent, sans erreur serveur."""
    if not (code or "").strip():
        return
    cur.execute("SELECT id FROM exemplaires WHERE code_barres=%s AND id<>%s", (code, sauf or 0))
    if cur.fetchone():
        raise HTTPException(409, f"Le code-barres {code} est déjà porté par un autre exemplaire")


def _param(cur, cle: str, default: str = "0") -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    r = cur.fetchone()
    return (r[0] if r and r[0] is not None else default)


def fmt(ex: dict) -> dict:
    if ex.get('date_acquisition'):
        ex['date_acquisition'] = str(ex['date_acquisition'])
    if ex.get('date_inventaire'):
        ex['date_inventaire'] = str(ex['date_inventaire'])
    if ex.get('nouveaute_fin'):
        ex['nouveaute_fin'] = str(ex['nouveaute_fin'])
    if ex.get('localisation_temporaire_fin'):
        ex['localisation_temporaire_fin'] = str(ex['localisation_temporaire_fin'])
    if ex.get('prix') is not None:
        ex['prix'] = float(ex['prix'])
    return ex


@router.get("/{exemplaire_id}/historique-localisation",
            summary="Historique de localisation d'un exemplaire",
            description="Retourne la liste chronologique des réaffectations de site / localisation / "
                        "section de l'exemplaire (fonds tournants, bibliothèques éphémères), avec "
                        "le panier d'origine et l'agent.")
def historique_localisation(exemplaire_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM exemplaires WHERE id=%s", (exemplaire_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Exemplaire introuvable")
    cur.execute("""
        SELECT h.id, h.origine, h.panier_id, h.motif, h.created_at,
               h.ancien_site_id, sa.nom AS ancien_site_nom, h.ancienne_localisation, h.ancienne_section,
               h.nouveau_site_id, sn.nom AS nouveau_site_nom, h.nouvelle_localisation, h.nouvelle_section,
               h.agent_id, CONCAT_WS(' ', u.prenom, u.nom) AS agent_nom, p.nom AS panier_nom
        FROM exemplaire_localisation_hist h
        LEFT JOIN sites sa ON sa.id = h.ancien_site_id
        LEFT JOIN sites sn ON sn.id = h.nouveau_site_id
        LEFT JOIN utilisateurs u ON u.id = h.agent_id
        LEFT JOIN paniers p ON p.id = h.panier_id
        WHERE h.exemplaire_id=%s
        ORDER BY h.id DESC
    """, (exemplaire_id,))
    rows = cur.fetchall()
    for r in rows:
        if hasattr(r.get('created_at'), 'isoformat'):
            r['created_at'] = r['created_at'].isoformat()
    cur.close()
    return rows



@router.get("/search", summary="Rechercher des exemplaires", description="Recherche full-text sur tous les champs (code-barres, cote, titre, auteur…) avec facettes par statut, section, localisation, type, site.")
def search_exemplaires(
    q: str = "",
    statut: Optional[str] = None,
    section: Optional[str] = None,
    localisation: Optional[str] = None,
    type_doc: Optional[str] = None,
    site: Optional[str] = None,
    flottant: Optional[str] = None,
    cote_type: Optional[str] = None,
    zone_locale_1: Optional[str] = None,
    zone_locale_2: Optional[str] = None,
    zone_locale_3: Optional[str] = None,
    deplace: Optional[str] = None,
    localisation_path: Optional[str] = None,
    code_gestion: Optional[str] = None,
    motif_pilon: Optional[str] = None,
    page: int = 1,
    limit: int = 25,
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    """Recherche exemplaires sur tous les champs (exemplaire + notice) avec facettes."""
    joins = (
        "LEFT JOIN zones z_titre ON z_titre.notice_id = e.notice_id AND z_titre.code = '200' "
        "LEFT JOIN sous_zones sz_titre ON sz_titre.zone_id = z_titre.id AND sz_titre.code = 'a' "
        "LEFT JOIN zones z_auteur ON z_auteur.notice_id = e.notice_id AND z_auteur.code = '700' "
        "LEFT JOIN sous_zones sz_auteur ON sz_auteur.zone_id = z_auteur.id AND sz_auteur.code = 'a' "
        "LEFT JOIN zones z_editeur ON z_editeur.notice_id = e.notice_id AND z_editeur.code = '210' "
        "LEFT JOIN sous_zones sz_editeur ON sz_editeur.zone_id = z_editeur.id AND sz_editeur.code = 'c' "
        "LEFT JOIN sites s ON e.site_id = s.id "
    )
    conditions = []
    params: list = []
    if q:
        conditions.append(
            "(e.code_barres LIKE %s OR e.cote LIKE %s OR e.section LIKE %s "
            "OR e.localisation LIKE %s OR e.localisation_temporaire LIKE %s OR e.type_doc LIKE %s "
            "OR e.zone_locale_1 LIKE %s OR e.zone_locale_2 LIKE %s OR e.zone_locale_3 LIKE %s "
            "OR sz_titre.valeur LIKE %s OR sz_auteur.valeur LIKE %s OR sz_editeur.valeur LIKE %s)"
        )
        like = f"%{q}%"
        params.extend([like] * 12)
    if statut:
        conditions.append("e.statut = %s")
        params.append(statut)
    if motif_pilon:
        conditions.append("e.motif_pilon = %s")
        params.append(motif_pilon)
    if section:
        conditions.append("e.section = %s")
        params.append(section)
    if localisation:
        conditions.append("e.localisation = %s")
        params.append(localisation)
    if type_doc:
        conditions.append("e.type_doc = %s")
        params.append(type_doc)
    if site:
        conditions.append("s.nom = %s")
        params.append(site)
    if flottant is not None:
        conditions.append("e.flottant = %s")
        params.append(int(flottant == "1" or flottant == "true"))
    if cote_type:
        conditions.append("e.cote_type = %s")
        params.append(cote_type)
    for valeur, colonne in ((zone_locale_1, "e.zone_locale_1"),
                            (zone_locale_2, "e.zone_locale_2"),
                            (zone_locale_3, "e.zone_locale_3")):
        if valeur:
            conditions.append(f"{colonne} = %s")
            params.append(valeur)
    if code_gestion:
        conditions.append("e.code_gestion = %s")
        params.append(code_gestion)
    if deplace in ("1", "true"):
        # Récupérer la vitrine : les exemplaires actuellement hors de leur rayon.
        conditions.append("e.localisation_temporaire IS NOT NULL AND e.localisation_temporaire <> '' "
                          "AND (e.localisation_temporaire_fin IS NULL "
                          "OR e.localisation_temporaire_fin >= CURDATE())")
    elif deplace in ("0", "false"):
        conditions.append("(e.localisation_temporaire IS NULL OR e.localisation_temporaire = '' "
                          "OR (e.localisation_temporaire_fin IS NOT NULL "
                          "AND e.localisation_temporaire_fin < CURDATE()))")
    if localisation_path:
        # Filtre hiérarchique : le nœud et tout son sous-arbre (chemin matérialisé)
        conditions.append("e.localisation_path LIKE %s")
        params.append(localisation_path + "%")
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    cur = conn.cursor(dictionary=True)
    # Résultats — GROUP BY e.id pour éviter le produit cartésien des zones multivaluées
    cur.execute(
        f"SELECT e.*, "
        f"(SELECT CONCAT_WS(' ', uu.nom, uu.prenom) FROM prets pp JOIN usagers uu ON uu.id=pp.usager_id WHERE pp.exemplaire_id=e.id ORDER BY pp.date_pret DESC, pp.id DESC LIMIT 1) AS dernier_emprunteur, "
        f"(SELECT pp.usager_id FROM prets pp WHERE pp.exemplaire_id=e.id ORDER BY pp.date_pret DESC, pp.id DESC LIMIT 1) AS dernier_emprunteur_id, "
        f"(SELECT pp.statut FROM prets pp WHERE pp.exemplaire_id=e.id ORDER BY pp.date_pret DESC, pp.id DESC LIMIT 1) AS dernier_pret_statut, "
        f"MAX(sz_titre.valeur) AS titre, "
        f"GROUP_CONCAT(DISTINCT sz_auteur.valeur SEPARATOR ', ') AS auteur, "
        f"MAX(sz_editeur.valeur) AS editeur, MAX(s.nom) AS site_nom, "
        f"{sql_localisation_effective('e')} AS localisation_effective "
        f"FROM exemplaires e {joins} "
        f"{where} GROUP BY e.id ORDER BY e.code_barres, e.cote LIMIT %s OFFSET %s",
        params + [limit, (page - 1) * limit]
    )
    rows = statuts_exemplaire.completer_statut_affiche(cur, [fmt(r) for r in cur.fetchall()])

    # Total
    cur.execute(
        f"SELECT COUNT(DISTINCT e.id) as total FROM exemplaires e {joins} {where}", params
    )
    total = cur.fetchone()["total"]

    # Facettes
    facets = {}
    for facet_col, facet_label in [("e.section", "section"), ("e.localisation", "localisation"),
                                     ("e.type_doc", "type_doc"), ("e.statut", "statut"), ("s.nom", "site"),
                                     ("e.cote_type", "cote_type"),
                                     ("e.code_gestion", "code_gestion"),
                                     ("e.zone_locale_1", "zone_locale_1"),
                                     ("e.zone_locale_2", "zone_locale_2"),
                                     ("e.zone_locale_3", "zone_locale_3")]:
        cur.execute(
            f"SELECT {facet_col} AS val, COUNT(DISTINCT e.id) AS nb "
            f"FROM exemplaires e {joins} {where} "
            f"GROUP BY {facet_col} HAVING val IS NOT NULL AND val != '' ORDER BY nb DESC LIMIT 20",
            params
        )
        facets[facet_label] = {r["val"]: r["nb"] for r in cur.fetchall()}

    cur.close()
    return {"items": rows, "total": total, "page": page, "limit": limit, "facets": facets}

@router.get("/notice/{notice_id}")
def list_by_notice(notice_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT e.*, "
        "(SELECT CONCAT_WS(' ', uu.nom, uu.prenom) FROM prets pp JOIN usagers uu ON uu.id=pp.usager_id WHERE pp.exemplaire_id=e.id ORDER BY pp.date_pret DESC, pp.id DESC LIMIT 1) AS dernier_emprunteur, "
        "(SELECT pp.usager_id FROM prets pp WHERE pp.exemplaire_id=e.id ORDER BY pp.date_pret DESC, pp.id DESC LIMIT 1) AS dernier_emprunteur_id, "
        "(SELECT pp.statut FROM prets pp WHERE pp.exemplaire_id=e.id ORDER BY pp.date_pret DESC, pp.id DESC LIMIT 1) AS dernier_pret_statut, "
        "(SELECT sp.nom FROM sites sp WHERE sp.id=e.site_present_id) AS site_present_nom, "
        "(SELECT sd.nom FROM transits t JOIN sites sd ON sd.id=t.site_destination_id WHERE t.exemplaire_id=e.id AND t.statut='en_cours' ORDER BY t.id DESC LIMIT 1) AS transit_vers "
        "FROM exemplaires e WHERE e.notice_id = %s ORDER BY e.created_at",
        (notice_id,)
    )
    rows = statuts_exemplaire.completer_statut_affiche(cur, [fmt(r) for r in cur.fetchall()])
    cur.close()
    return rows


@router.get("/{ex_id}/derniers-prets", summary="3 derniers prêts de l'exemplaire",
            description="Emprunteur, date de prêt, date et lieu de retour des 3 derniers prêts (réclamation des retards, suivi de circulation).")
def derniers_prets(ex_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT p.id, p.date_pret, p.date_retour_effective, p.date_retour_prevue, p.statut, "
        "CONCAT_WS(' ', u.nom, u.prenom) AS emprunteur, u.id AS usager_id, u.numero AS usager_numero, "
        "sp.nom AS lieu_pret, sr.nom AS lieu_retour "
        "FROM prets p "
        "LEFT JOIN usagers u ON u.id = p.usager_id "
        "LEFT JOIN sites sp ON sp.id = p.site_pret_id "
        "LEFT JOIN sites sr ON sr.id = p.site_retour_id "
        "WHERE p.exemplaire_id = %s ORDER BY p.date_pret DESC, p.id DESC LIMIT 3",
        (ex_id,)
    )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        for k in ("date_pret", "date_retour_effective", "date_retour_prevue"):
            if r.get(k):
                r[k] = str(r[k])
    return rows


@router.get("/{ex_id}")
def get_exemplaire(ex_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM exemplaires WHERE id = %s", (ex_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(404, "Exemplaire introuvable")
    # Statistiques de prêt calculées
    cur.execute(
        "SELECT COUNT(*) AS total, "
        "SUM(YEAR(date_pret)=YEAR(CURDATE())) AS annee, "
        "MAX(date_pret) AS dernier "
        "FROM prets WHERE exemplaire_id=%s", (ex_id,))
    st = cur.fetchone() or {}
    row["stats_pret"] = {
        "nb_total": int(st.get("total") or 0),
        "nb_annee": int(st.get("annee") or 0),
        "date_dernier_pret": str(st["dernier"]) if st.get("dernier") else None,
    }
    sortie = statuts_exemplaire.completer_statut_affiche(cur, [fmt(row)])[0]
    cur.close()
    return sortie


@router.post("/notice/{notice_id}", status_code=201, summary="Créer un exemplaire", description="Ajoute un exemplaire à une notice. Champs : code-barres, cote, localisation, section, statut, prêtable, réservable, prix, date d'acquisition.")
def create_exemplaire(notice_id: int, data: ExemplaireIn, conn=Depends(get_db),
                      user=Depends(get_current_user)):
    data.site_id = perimetre.site_pour_creation(conn, user, data.site_id)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM notices WHERE id = %s", (notice_id,))
    if not cur.fetchone():
        raise HTTPException(404, "Notice introuvable")
    cur = conn.cursor()
    _valider_listes_fermees(cur, data)
    vals = _vals(data)
    vals["notice_id"] = notice_id
    # Une bibliothèque à préfixe numérote seule et refuse le code d'une autre.
    if not (vals.get("code_barres") or "").strip() and vals.get("site_id"):
        vals["code_barres"] = code_barres.prochain(cur, vals["site_id"])
    code_barres.controler(cur, vals.get("code_barres"), vals.get("site_id"))
    # Le catalogueur ne choisit le système de cotation que lorsqu'il s'écarte de
    # celui de sa bibliothèque : sinon, le réglage du site s'applique seul.
    _refuser_code_pris(cur, vals.get("code_barres"))
    if not vals.get("cote_type"):
        vals["cote_type"] = exemplaire_cotation.type_par_defaut(cur, vals.get("site_id"))
    # Statut nouveauté automatique selon le paramètre de durée
    duree = int((_param(cur, "nouveaute_duree_jours", "0")) or 0)
    if duree > 0 and not vals.get("nouveaute"):
        vals["nouveaute"] = 1
    if vals.get("nouveaute") and duree > 0:
        vals["nouveaute_fin"] = date.today() + timedelta(days=duree)
    cols = list(vals.keys())
    cur.execute(
        f"INSERT INTO exemplaires ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))})",
        [vals[c] for c in cols])
    ex_id = cur.lastrowid
    # N° d'inventaire auto si non fourni : AAAA-NNNNN
    if not vals.get("numero_inventaire"):
        cur.execute("UPDATE exemplaires SET numero_inventaire=CONCAT(YEAR(CURDATE()),'-',LPAD(%s,5,'0')) WHERE id=%s",
                    (ex_id, ex_id))
    conn.commit()
    cur.close()
    return get_exemplaire(ex_id, conn)


@router.put("/{ex_id}", summary="Modifier un exemplaire", description="Met à jour les champs d'un exemplaire existant.")
def update_exemplaire(ex_id: int, data: ExemplaireIn, conn=Depends(get_db),
                      user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, code_barres, site_id FROM exemplaires WHERE id = %s", (ex_id,))
    existant = cur.fetchone()
    if not existant:
        raise HTTPException(404, "Exemplaire introuvable")
    sites = perimetre.sites_du_compte(conn, user)
    perimetre.exiger_site(conn, user, existant["site_id"], sites)
    perimetre.exiger_site(conn, user, data.site_id, sites)
    # Un agent limité n'efface pas le rattachement en laissant le champ vide.
    if data.site_id is None and sites is not None:
        data.site_id = existant["site_id"]
    cur = conn.cursor()
    _valider_listes_fermees(cur, data)
    vals = _vals(data)
    # L'exemplaire repris ou transféré garde son étiquette : seul un code changé se contrôle.
    if (vals.get("code_barres") or "") != (existant["code_barres"] or ""):
        code_barres.controler(cur, vals.get("code_barres"), vals.get("site_id"))
        _refuser_code_pris(cur, vals.get("code_barres"), ex_id)
    sets = ",".join(f"{c}=%s" for c in vals)
    cur.execute(f"UPDATE exemplaires SET {sets} WHERE id=%s", [vals[c] for c in vals] + [ex_id])
    conn.commit()
    cur.close()
    return get_exemplaire(ex_id, conn)


@router.delete("/{ex_id}")
def delete_exemplaire(ex_id: int, supprimer_notice_orpheline: bool = False, conn=Depends(get_db),
                      user=Depends(get_current_user_optional)):
    """Supprime un exemplaire. Si c'est le dernier de sa notice, la notice devient
    orpheline : le drapeau supprimer_notice_orpheline la supprime aussi.
    La réponse signale toujours si la notice est devenue orpheline."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT notice_id, site_id, code_barres FROM exemplaires WHERE id=%s", (ex_id,))
    row = cur.fetchone()
    notice_id = row["notice_id"] if row else None
    # Le départ d'un exemplaire est consigné avant sa disparition : c'est ce qui
    # permet à l'entrepôt d'annoncer qu'une notice a quitté le périmètre d'une
    # bibliothèque, même si elle reste au catalogue ailleurs.
    if row and notice_id:
        hist.journal_exemplaire_supprime(cur, notice_id, row.get("site_id"),
                                         row.get("code_barres"), user=user)
    cur.execute("DELETE FROM exemplaires WHERE id = %s", (ex_id,))
    orpheline = False
    notice_supprimee = False
    if notice_id:
        cur.execute("SELECT COUNT(*) AS c FROM exemplaires WHERE notice_id=%s", (notice_id,))
        orpheline = (cur.fetchone()["c"] == 0)
        if orpheline and supprimer_notice_orpheline:
            hist.tombstone_notices(cur, [notice_id], user=user,
                                   motif="Notice orpheline supprimée avec son dernier exemplaire")
            cur.execute("DELETE FROM notices WHERE id=%s", (notice_id,))
            notice_supprimee = True
    conn.commit()
    cur.close()
    return {"ok": True, "notice_id": notice_id, "notice_orpheline": orpheline,
            "notice_supprimee": notice_supprimee}


@router.get("/refs/codes-pilon", summary="Codes de pilon paramétrés",
            description="Liste des motifs de pilon/désherbage configurés (paramètre codes_pilon).")
def codes_pilon(conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='codes_pilon'")
    r = cur.fetchone()
    cur.close()
    raw = (r[0] if r and r[0] else "Mauvais état,Obsolète,Doublon,Perdu")
    return [c.strip() for c in raw.split(",") if c.strip()]


@router.get("/refs/types-cote", summary="Types de cote disponibles",
            description="Systèmes de cotation reconnus : Dewey, CDU, NLM, système propre à "
                        "l'établissement. Liste fermée ; seule la valeur attendue par défaut "
                        "dans chaque bibliothèque se paramètre, sur la fiche du site.")
def types_cote(_=Depends(get_current_user)):
    return [{"code": code, "libelle": libelle, "abrege": abrege}
            for code, libelle, abrege in exemplaire_cotation.TYPES_COTE]


@router.patch("/{ex_id}/statut")
def change_statut(ex_id: int, statut: str, conn=Depends(get_db)):
    cur = conn.cursor()
    statuts_exemplaire.exiger(cur, "statut", statut)
    cur.execute("UPDATE exemplaires SET statut=%s WHERE id=%s", (statut, ex_id))
    conn.commit()
    cur.close()
    return get_exemplaire(ex_id, conn)


@router.get("/{ex_id}/historique")
def historique_exemplaire(ex_id: int, limit: int = Query(50, le=200), conn=Depends(get_db), _=Depends(get_current_user)):
    """Journal de circulation d'un exemplaire (le plus recent en premier)."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, exemplaire_id, notice_id, code_barres, type_event, "
        "usager_id, usager_nom, site_id, site_nom, details, anonymise, created_at "
        "FROM circulation_log WHERE exemplaire_id=%s ORDER BY created_at DESC LIMIT %s",
        (ex_id, limit)
    )
    rows = cur.fetchall()
    cur.close()
    result = []
    for r in rows:
        entry = dict(r)
        entry["created_at"] = str(entry["created_at"]) if entry["created_at"] else None
        if entry.get("anonymise"):
            entry["usager_nom"] = "[anonymise]"
            entry["usager_id"] = None
        if entry.get("details"):
            try:
                entry["details"] = _json.loads(entry["details"])
            except Exception:
                pass
        result.append(entry)
    return result
