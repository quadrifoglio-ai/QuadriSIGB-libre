"""
Rapport SLL (Neoscrib) — extraction automatique des données SIGB.
Produit les ~55 codes Neoscrib extractibles depuis le SIGB pour une année donnée.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from db import get_db
from auth import get_current_user
from datetime import date
import urllib.request, urllib.parse, json as _json

router = APIRouter(prefix="/api/rapport-sll", tags=["rapport-sll"])


def _get_catalogue_visits(conn, annee: int) -> int:
    """Récupère le nombre de visites sur /catalogue via Matomo pour l'année donnée."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('matomo_url','matomo_site_id','matomo_token')")
    cfg = {r["cle"]: r["valeur"] for r in cur.fetchall()}
    cur.close()
    url = cfg.get("matomo_url", "").rstrip("/")
    token = cfg.get("matomo_token", "")
    site_id = cfg.get("matomo_site_id", "1")
    if not url or not token:
        return 0
    params = {
        "module": "API", "method": "Actions.getPageUrls",
        "idSite": site_id, "format": "JSON", "token_auth": token,
        "period": "range", "date": f"{annee}-01-01,{annee}-12-31",
        "filter_limit": "100", "flat": "1",
    }
    try:
        data = urllib.parse.urlencode(params).encode()
        with urllib.request.urlopen(f"{url}/index.php", data=data, timeout=15) as r:
            pages = _json.loads(r.read())
        if not isinstance(pages, list):
            return 0
        return sum(p.get("nb_visits", 0) for p in pages if "/catalogue" in p.get("label", ""))
    except Exception:
        return 0


# ── Mapping type_doc QuadriSIGB → catégories SLL ────────────────────────────

TYPE_DOC_LIVRE = ("monographie", "manuscrit")
TYPE_DOC_PERIODIQUE = ("periodique",)
TYPE_DOC_AV_MUSIQUE = ()  # à enrichir si sous-types ajoutés
TYPE_DOC_AV_VIDEO = ("dvd",)
TYPE_DOC_NUMERIQUE = ("numerique",)
TYPE_DOC_CARTE = ("carte",)
TYPE_DOC_JEU_VIDEO = ()  # via module matériel plutôt
TYPE_DOC_JEU_SOCIETE = ()

# Sections "jeunesse" — patterns courants (insensible à la casse)
SECTIONS_JEUNESSE = ("jeunesse", "enfant", "junior", "ado", "jeune", "bébé", "bebe", "youth")


def _is_jeunesse(section: str) -> bool:
    if not section:
        return False
    s = section.lower()
    return any(p in s for p in SECTIONS_JEUNESSE)


def _compute_sll(conn, annee: int, site_id: int = None) -> dict:
    """Calcule toutes les valeurs SLL extractibles du SIGB pour une année et un site."""
    cur = conn.cursor(dictionary=True)
    result = {}
    debut = f"{annee}-01-01"
    fin = f"{annee}-12-31"

    # Clause site pour filtrer par bibliothèque
    site_clause_ex = "AND e.site_id = %s" if site_id else ""
    site_clause_u = "AND u.site_id = %s" if site_id else ""
    site_clause_p = "AND p.site_pret_id = %s" if site_id else ""
    site_vals = [site_id] if site_id else []

    # ══════════════════════════════════════════════════════════════════════════
    # C2 — CATALOGUE
    # ══════════════════════════════════════════════════════════════════════════

    # C202 — notices rattachées à des exemplaires de ce site
    if site_id:
        cur.execute("SELECT COUNT(DISTINCT e.notice_id) AS c FROM exemplaires e WHERE e.site_id = %s AND e.statut != 'desherbee'", (site_id,))
    else:
        cur.execute("SELECT COUNT(*) AS c FROM notices WHERE statut='valide'")
    result["C202"] = cur.fetchone()["c"]

    result["C206"] = "QuadriSIGB"  # Nom du logiciel SIGB

    # ══════════════════════════════════════════════════════════════════════════
    # D1 — IMPRIMÉS (fonds au 31/12)
    # ══════════════════════════════════════════════════════════════════════════

    def _count_exemplaires(type_docs, jeunesse=None, excl_statuts=("desherbee",)):
        where = ["e.statut NOT IN (" + ",".join(f"'{s}'" for s in excl_statuts) + ")"]
        vals = []
        if site_id:
            where.append("e.site_id = %s")
            vals.append(site_id)
        if type_docs:
            placeholders = ",".join(["%s"] * len(type_docs))
            where.append(f"e.type_doc IN ({placeholders})")
            vals.extend(type_docs)
        if jeunesse is True:
            where.append("(" + " OR ".join(f"LOWER(e.section) LIKE %s" for _ in SECTIONS_JEUNESSE) + ")")
            vals.extend([f"%{p}%" for p in SECTIONS_JEUNESSE])
        elif jeunesse is False:
            conditions = " AND ".join(f"(LOWER(e.section) NOT LIKE %s OR e.section IS NULL)" for _ in SECTIONS_JEUNESSE)
            where.append(f"({conditions})")
            vals.extend([f"%{p}%" for p in SECTIONS_JEUNESSE])
        cur.execute(f"SELECT COUNT(*) AS c FROM exemplaires e WHERE {' AND '.join(where)}", vals)
        return cur.fetchone()["c"]

    # D101/D102/D103 — Livres adulte (UM = unités matérielles)
    result["D101"] = _count_exemplaires(TYPE_DOC_LIVRE, jeunesse=False)
    # D116/D117/D118 — Livres jeunesse
    result["D116"] = _count_exemplaires(TYPE_DOC_LIVRE, jeunesse=True)
    # D128/D129/D130 — Total livres
    result["D128"] = _count_exemplaires(TYPE_DOC_LIVRE)

    # D131 — Dont nombre de dons (non trackable sans champ dédié, on met 0)
    result["D131"] = 0

    # ══════════════════════════════════════════════════════════════════════════
    # D2 — PÉRIODIQUES EN COURS
    # ══════════════════════════════════════════════════════════════════════════

    # Nombre de titres de périodiques (notices de type périodique)
    cur.execute("SELECT COUNT(*) AS c FROM notices WHERE type_doc='periodique' AND statut='valide'")
    total_perio = cur.fetchone()["c"]

    result["D201"] = total_perio  # Adultes (on ne peut pas split sans section sur la notice)
    result["D203"] = 0  # Jeunesse — à affiner
    result["D211"] = total_perio  # Total

    # ══════════════════════════════════════════════════════════════════════════
    # D3 — AUTRES DOCUMENTS
    # ══════════════════════════════════════════════════════════════════════════

    result["D307"] = _count_exemplaires(TYPE_DOC_CARTE)  # Documents cartographiques
    result["D309"] = 0  # Musique imprimée (pas de type dédié)
    result["D314"] = 0  # Documents graphiques
    result["D321"] = result["D307"] + result["D309"] + result["D314"]  # Total autres docs

    # ══════════════════════════════════════════════════════════════════════════
    # D4 — DOCUMENTS AUDIOVISUELS
    # ══════════════════════════════════════════════════════════════════════════

    result["D401"] = 0  # Musique (CD) — pas de sous-type
    result["D405"] = 0  # Livres enregistrés (livres audio)
    result["D409"] = 0  # Total documents sonores
    result["D411"] = _count_exemplaires(TYPE_DOC_AV_VIDEO)  # Total documents vidéo
    result["D423"] = 0  # Livres enregistrés adultes
    result["D435"] = 0  # Livres enregistrés jeunesse
    result["D441"] = 0  # Documents vidéo jeunesse
    result["D444"] = 0  # Jeux vidéo — via module matériel

    # Jeux vidéo depuis le module matériel
    cur.execute("SELECT COUNT(*) AS c FROM materiel_items WHERE categorie_id IN (SELECT id FROM materiel_categories WHERE LOWER(nom) LIKE %s) AND etat != 'reforme'", ("%jeu%vid%",))
    result["D444"] = cur.fetchone()["c"]

    # ══════════════════════════════════════════════════════════════════════════
    # D5 — RESSOURCES NUMÉRIQUES
    # ══════════════════════════════════════════════════════════════════════════

    result["D521"] = _count_exemplaires(TYPE_DOC_NUMERIQUE)  # Livres numériques
    result["D523"] = 0  # Livres enregistrés numériques
    result["D527"] = 0  # Musique numérique
    result["D529"] = 0  # Vidéo numérique
    result["D533"] = 0  # Apprentissage en ligne

    # ══════════════════════════════════════════════════════════════════════════
    # E1 — USAGERS
    # ══════════════════════════════════════════════════════════════════════════

    def _count_usagers(tranche_age=None, type_usager=None, inscrits_annee=False, emprunteurs_annee=False):
        where = ["u.actif=1"]
        vals = []
        if site_id:
            where.append("u.site_id = %s")
            vals.append(site_id)
        if tranche_age == "enfant":  # 0-14
            where.append("u.date_naissance IS NOT NULL AND TIMESTAMPDIFF(YEAR, u.date_naissance, %s) < 15")
            vals.append(f"{annee}-12-31")
        elif tranche_age == "adulte_15_64":
            where.append("u.date_naissance IS NOT NULL AND TIMESTAMPDIFF(YEAR, u.date_naissance, %s) BETWEEN 15 AND 64")
            vals.append(f"{annee}-12-31")
        elif tranche_age == "adulte_65":
            where.append("u.date_naissance IS NOT NULL AND TIMESTAMPDIFF(YEAR, u.date_naissance, %s) >= 65")
            vals.append(f"{annee}-12-31")
        elif tranche_age == "adulte_total":
            where.append("(u.date_naissance IS NULL OR TIMESTAMPDIFF(YEAR, u.date_naissance, %s) >= 15)")
            vals.append(f"{annee}-12-31")
        if type_usager:
            where.append("u.type_usager=%s")
            vals.append(type_usager)
        if inscrits_annee:
            where.append("YEAR(u.date_inscription) = %s")
            vals.append(annee)
        if emprunteurs_annee:
            where.append("u.id IN (SELECT DISTINCT usager_id FROM prets WHERE YEAR(date_pret) = %s)")
            vals.append(annee)

        cur.execute(f"SELECT COUNT(*) AS c FROM usagers u WHERE {' AND '.join(where)}", vals)
        return cur.fetchone()["c"]

    # E101-E103 : Total inscrits / nouveaux inscrits / emprunteurs actifs
    result["E101"] = _count_usagers()
    result["E102"] = _count_usagers(inscrits_annee=True)
    result["E103"] = _count_usagers(emprunteurs_annee=True)

    # E104-E106 : Enfants (0-14)
    result["E104"] = _count_usagers(tranche_age="enfant")
    result["E105"] = _count_usagers(tranche_age="enfant", inscrits_annee=True)
    result["E106"] = _count_usagers(tranche_age="enfant", emprunteurs_annee=True)

    # E113-E115 : Adultes 15-64
    result["E113"] = _count_usagers(tranche_age="adulte_15_64")
    result["E114"] = _count_usagers(tranche_age="adulte_15_64", inscrits_annee=True)
    result["E115"] = _count_usagers(tranche_age="adulte_15_64", emprunteurs_annee=True)

    # E122-E124 : Adultes 65+
    result["E122"] = _count_usagers(tranche_age="adulte_65")
    result["E123"] = _count_usagers(tranche_age="adulte_65", inscrits_annee=True)
    result["E124"] = _count_usagers(tranche_age="adulte_65", emprunteurs_annee=True)

    # E131-E133 : Total adultes
    result["E131"] = _count_usagers(tranche_age="adulte_total")
    result["E132"] = _count_usagers(tranche_age="adulte_total", inscrits_annee=True)
    result["E133"] = _count_usagers(tranche_age="adulte_total", emprunteurs_annee=True)

    # E140-E142 : Résidents commune (non extractible sans code postal de référence)
    result["E140"] = 0
    result["E141"] = 0
    result["E142"] = 0

    # E143-E144 : Collectivités
    result["E143"] = _count_usagers(type_usager="collectivite")
    result["E144"] = _count_usagers(type_usager="collectivite", inscrits_annee=True)

    # E147 : Fréquentation annuelle (hors périmètre SIGB strict, mais on peut compter les prêts)
    pret_site_where = "AND site_pret_id = %s" if site_id else ""
    pret_site_vals = [site_id] if site_id else []
    cur.execute(f"SELECT COUNT(*) AS c FROM prets WHERE YEAR(date_pret) = %s {pret_site_where}", [annee] + pret_site_vals)
    result["E147"] = cur.fetchone()["c"]  # Approximation par nombre de transactions

    # ══════════════════════════════════════════════════════════════════════════
    # E2 — PRÊTS
    # ══════════════════════════════════════════════════════════════════════════

    def _count_prets(type_docs=None, collectivites=False):
        where = ["YEAR(p.date_pret) = %s"]
        vals = [annee]
        if site_id:
            where.append("p.site_pret_id = %s")
            vals.append(site_id)
        if type_docs:
            placeholders = ",".join(["%s"] * len(type_docs))
            where.append(f"e.type_doc IN ({placeholders})")
            vals.extend(type_docs)
        if collectivites:
            where.append("u.type_usager = 'collectivite'")
        cur.execute(f"""
            SELECT COUNT(*) AS c FROM prets p
            JOIN exemplaires e ON e.id = p.exemplaire_id
            {'JOIN usagers u ON u.id = p.usager_id' if collectivites else ''}
            WHERE {' AND '.join(where)}
        """, vals)
        return cur.fetchone()["c"]

    result["E201"] = _count_prets(TYPE_DOC_LIVRE)  # Prêts livres
    result["E205"] = _count_prets(TYPE_DOC_PERIODIQUE)  # Prêts périodiques
    result["E240"] = _count_prets(collectivites=True)  # Prêts aux collectivités

    # Jeux de société — depuis module matériel
    cur.execute("""
        SELECT COUNT(*) AS c FROM materiel_reservations r
        JOIN materiel_items i ON i.id = r.item_id
        JOIN materiel_categories c ON c.id = i.categorie_id
        WHERE LOWER(c.nom) LIKE %s AND YEAR(r.date_debut) = %s AND r.statut != 'annulee'
    """, ("%jeu%soci%", annee))
    result["E247"] = cur.fetchone()["c"]

    # Jeux vidéo
    cur.execute("""
        SELECT COUNT(*) AS c FROM materiel_reservations r
        JOIN materiel_items i ON i.id = r.item_id
        JOIN materiel_categories c ON c.id = i.categorie_id
        WHERE LOWER(c.nom) LIKE %s AND YEAR(r.date_debut) = %s AND r.statut != 'annulee'
    """, ("%jeu%vid%", annee))
    result["E248"] = cur.fetchone()["c"]

    # ══════════════════════════════════════════════════════════════════════════
    # E3 — AUTRES TYPES D'USAGE
    # ══════════════════════════════════════════════════════════════════════════

    # Réservations — filtrage site via l'exemplaire
    if site_id:
        cur.execute("SELECT COUNT(*) AS c FROM reservations r JOIN exemplaires e ON e.id = r.exemplaire_id WHERE YEAR(r.date_reservation) = %s AND e.site_id = %s", (annee, site_id))
    else:
        cur.execute("SELECT COUNT(*) AS c FROM reservations WHERE YEAR(date_reservation) = %s", (annee,))
    result["E302"] = cur.fetchone()["c"]

    # E504 — Consultations catalogue en ligne (via Matomo si configuré)
    result["E504"] = _get_catalogue_visits(conn, annee)
    result["E515"] = 0  # Consultations ressources numériques (PNB — à venir)

    # ══════════════════════════════════════════════════════════════════════════
    # F7 — ACQUISITIONS
    # ══════════════════════════════════════════════════════════════════════════

    acq_site = "AND site_id = %s" if site_id else ""
    acq_vals = [site_id] if site_id else []
    cur.execute(f"SELECT COALESCE(SUM(prix), 0) AS total FROM exemplaires WHERE YEAR(date_acquisition) = %s {acq_site}", [annee] + acq_vals)
    result["F714"] = round(cur.fetchone()["total"], 2)  # Total dépenses d'acquisition

    cur.close()
    return result


# ══════════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

# Métadonnées des codes produits
CODES_META = {
    "C202": {"libelle": "Nombre total de notices au catalogue", "section": "C2 - Catalogue"},
    "C206": {"libelle": "Nom du logiciel SIGB", "section": "C2 - Catalogue"},
    "D101": {"libelle": "Livres adulte (UM)", "section": "D1 - Imprimés"},
    "D116": {"libelle": "Livres jeunesse (UM)", "section": "D1 - Imprimés"},
    "D128": {"libelle": "Total livres (UM)", "section": "D1 - Imprimés"},
    "D131": {"libelle": "Dont nombre de dons (UM)", "section": "D1 - Imprimés"},
    "D201": {"libelle": "Périodiques adultes (titres en cours)", "section": "D2 - Périodiques"},
    "D203": {"libelle": "Périodiques jeunesse", "section": "D2 - Périodiques"},
    "D211": {"libelle": "Total périodiques", "section": "D2 - Périodiques"},
    "D307": {"libelle": "Documents cartographiques", "section": "D3 - Autres documents"},
    "D309": {"libelle": "Musique imprimée", "section": "D3 - Autres documents"},
    "D314": {"libelle": "Documents graphiques", "section": "D3 - Autres documents"},
    "D321": {"libelle": "Total autres documents", "section": "D3 - Autres documents"},
    "D401": {"libelle": "Musique (CD)", "section": "D4 - Audiovisuel"},
    "D405": {"libelle": "Livres enregistrés", "section": "D4 - Audiovisuel"},
    "D409": {"libelle": "Total documents sonores", "section": "D4 - Audiovisuel"},
    "D411": {"libelle": "Total documents vidéo", "section": "D4 - Audiovisuel"},
    "D423": {"libelle": "Livres enregistrés adultes", "section": "D4 - Audiovisuel"},
    "D435": {"libelle": "Livres enregistrés jeunesse", "section": "D4 - Audiovisuel"},
    "D441": {"libelle": "Documents vidéo jeunesse", "section": "D4 - Audiovisuel"},
    "D444": {"libelle": "Jeux vidéo", "section": "D4 - Audiovisuel"},
    "D521": {"libelle": "Livres numériques", "section": "D5 - Ressources numériques"},
    "D523": {"libelle": "Livres enregistrés numériques", "section": "D5 - Ressources numériques"},
    "D527": {"libelle": "Musique numérique", "section": "D5 - Ressources numériques"},
    "D529": {"libelle": "Vidéo numérique", "section": "D5 - Ressources numériques"},
    "D533": {"libelle": "Apprentissage en ligne", "section": "D5 - Ressources numériques"},
    "E101": {"libelle": "Inscrits totaux", "section": "E1 - Usagers"},
    "E102": {"libelle": "Nouvelles inscriptions", "section": "E1 - Usagers"},
    "E103": {"libelle": "Emprunteurs actifs", "section": "E1 - Usagers"},
    "E104": {"libelle": "Inscrits enfants (0-14)", "section": "E1 - Usagers"},
    "E105": {"libelle": "Nouvelles inscriptions enfants", "section": "E1 - Usagers"},
    "E106": {"libelle": "Emprunteurs actifs enfants", "section": "E1 - Usagers"},
    "E113": {"libelle": "Inscrits adultes 15-64", "section": "E1 - Usagers"},
    "E114": {"libelle": "Nouvelles inscriptions adultes 15-64", "section": "E1 - Usagers"},
    "E115": {"libelle": "Emprunteurs actifs adultes 15-64", "section": "E1 - Usagers"},
    "E122": {"libelle": "Inscrits adultes 65+", "section": "E1 - Usagers"},
    "E123": {"libelle": "Nouvelles inscriptions adultes 65+", "section": "E1 - Usagers"},
    "E124": {"libelle": "Emprunteurs actifs adultes 65+", "section": "E1 - Usagers"},
    "E131": {"libelle": "Total adultes inscrits", "section": "E1 - Usagers"},
    "E132": {"libelle": "Total nouvelles inscriptions adultes", "section": "E1 - Usagers"},
    "E133": {"libelle": "Total emprunteurs actifs adultes", "section": "E1 - Usagers"},
    "E140": {"libelle": "Résidents commune inscrits", "section": "E1 - Usagers"},
    "E141": {"libelle": "Résidents commune nouvelles inscriptions", "section": "E1 - Usagers"},
    "E142": {"libelle": "Résidents commune emprunteurs actifs", "section": "E1 - Usagers"},
    "E143": {"libelle": "Collectivités inscrites", "section": "E1 - Usagers"},
    "E144": {"libelle": "Collectivités nouvelles inscriptions", "section": "E1 - Usagers"},
    "E147": {"libelle": "Nombre de transactions de prêt (proxy fréquentation)", "section": "E1 - Usagers"},
    "E201": {"libelle": "Prêts de livres", "section": "E2 - Prêts"},
    "E205": {"libelle": "Prêts de périodiques", "section": "E2 - Prêts"},
    "E240": {"libelle": "Prêts aux collectivités", "section": "E2 - Prêts"},
    "E247": {"libelle": "Prêts jeux de société", "section": "E2 - Prêts"},
    "E248": {"libelle": "Prêts jeux vidéo", "section": "E2 - Prêts"},
    "E302": {"libelle": "Réservations", "section": "E3 - Autres usages"},
    "E504": {"libelle": "Consultations catalogue en ligne", "section": "E3 - Autres usages"},
    "E515": {"libelle": "Consultations ressources numériques", "section": "E3 - Autres usages"},
    "F714": {"libelle": "Total dépenses d'acquisition documents", "section": "F7 - Acquisitions"},
}


@router.get("/{annee}")
def rapport_sll(annee: int, site_id: int = Query(None, description="ID du site/bibliothèque (None = tous)"),
                conn=Depends(get_db), _=Depends(get_current_user)):
    """Produit les données SLL extractibles du SIGB pour l'année et le site donnés."""
    if annee < 2020 or annee > 2030:
        raise HTTPException(400, "Année invalide")

    valeurs = _compute_sll(conn, annee, site_id)

    # Structurer la réponse
    donnees = []
    for code, meta in CODES_META.items():
        val = valeurs.get(code, 0)
        donnees.append({
            "code_neoscrib": code,
            "libelle": meta["libelle"],
            "section": meta["section"],
            "valeur": val,
            "source": "sigb",
            "confiance": "calculé" if val != 0 else "à_vérifier",
        })

    # Nom du site si précisé
    site_nom = None
    if site_id:
        cur2 = conn.cursor(dictionary=True)
        cur2.execute("SELECT nom FROM sites WHERE id=%s", (site_id,))
        row = cur2.fetchone()
        site_nom = row["nom"] if row else None
        cur2.close()

    return {
        "annee": annee,
        "site_id": site_id,
        "site_nom": site_nom,
        "sigb": "QuadriSIGB",
        "date_extraction": date.today().isoformat(),
        "nb_codes": len(donnees),
        "nb_renseignes": sum(1 for d in donnees if d["valeur"] != 0 and d["valeur"] != ""),
        "donnees": donnees,
    }


@router.get("/{annee}/csv")
def rapport_sll_csv(annee: int, site_id: int = Query(None),
                    conn=Depends(get_db), _=Depends(get_current_user)):
    """Export CSV des données SLL pour import dans Quadrieval ou Neoscrib."""
    import csv, io
    from fastapi.responses import Response

    if annee < 2020 or annee > 2030:
        raise HTTPException(400, "Année invalide")

    valeurs = _compute_sll(conn, annee, site_id)

    buf = io.StringIO()
    buf.write('\ufeff')  # BOM UTF-8
    w = csv.writer(buf, delimiter=';')
    w.writerow(["code_neoscrib", "libelle", "section", "valeur", "source", "confiance"])

    for code in sorted(CODES_META.keys()):
        meta = CODES_META[code]
        val = valeurs.get(code, 0)
        w.writerow([code, meta["libelle"], meta["section"], val, "sigb",
                    "calculé" if val != 0 else "à_vérifier"])

    return Response(
        content=buf.getvalue().encode('utf-8'),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=rapport_sll_{annee}.csv"}
    )


@router.get("/{annee}/quadrieval")
def rapport_pour_quadrieval(annee: int, site_id: int = Query(None),
                            conn=Depends(get_db), _=Depends(get_current_user)):
    """Format optimisé pour injection dans Quadrieval (dict code → valeur)."""
    valeurs = _compute_sll(conn, annee, site_id)
    return {
        "sigb": "QuadriSIGB",
        "annee": annee,
        "date_extraction": date.today().isoformat(),
        "valeurs": {k: v for k, v in valeurs.items() if v != 0 and v != ""},
    }
