"""
Stats à la demande — query builder structuré sur toutes les tables du SIGB.
Pas de SQL brut : mesures + dimensions + filtres prédéfinis, croisements libres.

Chaque mesure déclare les dimensions avec lesquelles elle se croise réellement.
Une dimension proposée qui ne rend jamais de ligne vaut moins que son absence :
elle fait croire à une analyse possible, et le service qui la tente reçoit une
erreur au lieu d'un tableau. La liste sert donc à deux choses, et aux deux bouts
de la chaîne : l'écran ne propose que ce qui se croise, et la requête refuse
poliment ce qui arriverait quand même.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List
from datetime import date, datetime
from decimal import Decimal
from db import get_db
from services import perimetre
from auth import get_current_user
from services import sushi

router = APIRouter(prefix="/api/stats", tags=["stats"])


# ══════════════════════════════════════════════════════════════════════════════
# CATALOGUE DES MESURES ET DIMENSIONS DISPONIBLES
# ══════════════════════════════════════════════════════════════════════════════

# Groupes de dimensions, pour que chaque mesure dise en une ligne ce qu'elle sait
# croiser plutôt que de recopier douze clés.
DIMS_TEMPS = ["mois", "annee", "trimestre", "jour_semaine"]
DIMS_EXEMPLAIRE = ["type_doc", "section", "localisation", "statut_exemplaire"]
DIMS_USAGER = ["type_usager", "tranche_age", "ville", "abonnement"]

# Les relevés d'usage électroniques arrivent au mois : le jour de la semaine n'a
# pas de sens pour eux, et le proposer donnerait sept fois la même colonne.
DIMS_TEMPS_MENSUEL = ["mois", "annee", "trimestre"]
DIMS_ESR = ["esr_bouquet", "esr_plateforme", "esr_fournisseur", "esr_titre",
            "esr_rapport", "esr_metrique", "esr_type_acces",
            "esr_imputation", "esr_statut_bouquet"]
# Le coût est annuel et porté par le bouquet : ni le titre ni le mois ne le
# découpent, et une dépense annuelle rapportée à un seul mois serait fausse.
DIMS_ESR_COUT = ["annee", "esr_bouquet", "esr_fournisseur",
                 "esr_imputation", "esr_statut_bouquet"]


def _liste_sql(valeurs) -> str:
    """Liste de littéraux pour un IN. Les valeurs viennent du code, jamais d'une saisie."""
    return "(" + ", ".join("'" + v.replace("'", "") + "'" for v in valeurs) + ")"


# Vues de la couche d'analyse des usages électroniques. Le même alias sert aux
# deux, et les colonnes qu'une dimension nomme existent dans l'une et l'autre :
# c'est ce qui permet à « Par bouquet » de valoir pour les consultations comme
# pour le coût par usage.
VUE_USAGES_ESR = "v_esr_usages_analyse ue"
VUE_COUT_ESR = "v_esr_cout_usage_analyse ue"

MESURES = {
    # ── Prêts ────────────────────────────────────────────────────────────────
    "prets": {
        "label": "Nombre de prêts",
        "sql": "COUNT(p.id)",
        "from": "prets p JOIN exemplaires e ON e.id=p.exemplaire_id LEFT JOIN usagers u ON u.id=p.usager_id",
        "date_col": "p.date_pret",
        "dimensions": DIMS_TEMPS + DIMS_EXEMPLAIRE + DIMS_USAGER + ["site"],
    },
    "prets_retard": {
        "label": "Prêts en retard",
        "sql": "COUNT(p.id)",
        "from": "prets p JOIN exemplaires e ON e.id=p.exemplaire_id LEFT JOIN usagers u ON u.id=p.usager_id",
        "date_col": "p.date_pret",
        "extra_where": "p.date_retour_effective > p.date_retour_prevue",
        "dimensions": DIMS_TEMPS + DIMS_EXEMPLAIRE + DIMS_USAGER + ["site"],
    },
    "duree_pret_moyenne": {
        "label": "Durée moyenne de prêt (jours)",
        "sql": "ROUND(AVG(DATEDIFF(COALESCE(p.date_retour_effective, CURDATE()), p.date_pret)), 1)",
        "from": "prets p JOIN exemplaires e ON e.id=p.exemplaire_id LEFT JOIN usagers u ON u.id=p.usager_id",
        "date_col": "p.date_pret",
        "dimensions": DIMS_TEMPS + DIMS_EXEMPLAIRE + DIMS_USAGER + ["site"],
    },

    # ── Retours ──────────────────────────────────────────────────────────────
    "retours": {
        "label": "Nombre de retours",
        "sql": "COUNT(p.id)",
        "from": "prets p JOIN exemplaires e ON e.id=p.exemplaire_id LEFT JOIN usagers u ON u.id=p.usager_id",
        "date_col": "p.date_retour_effective",
        "extra_where": "p.date_retour_effective IS NOT NULL",
        "dimensions": DIMS_TEMPS + DIMS_EXEMPLAIRE + DIMS_USAGER + ["site"],
    },

    # ── Usagers ──────────────────────────────────────────────────────────────
    "usagers_inscrits": {
        "label": "Inscriptions",
        "sql": "COUNT(u.id)",
        "from": "usagers u",
        "date_col": "u.date_inscription",
        "dimensions": DIMS_TEMPS + DIMS_USAGER + ["site"],
    },
    "usagers_actifs": {
        "label": "Usagers actifs (au moins 1 prêt)",
        "sql": "COUNT(DISTINCT p.usager_id)",
        "from": "prets p JOIN usagers u ON u.id=p.usager_id",
        "date_col": "p.date_pret",
        "dimensions": DIMS_TEMPS + DIMS_USAGER + ["site"],
    },

    # ── Exemplaires ──────────────────────────────────────────────────────────
    "exemplaires_fonds": {
        "label": "Exemplaires dans le fonds",
        "sql": "COUNT(e.id)",
        "from": "exemplaires e",
        "date_col": None,  # pas de filtre date (état courant)
        # Sans colonne de date, un regroupement par mois rangerait tout le fonds
        # dans le mois courant : les dimensions temporelles ne sont pas offertes.
        "dimensions": DIMS_EXEMPLAIRE + ["site"],
    },
    "exemplaires_acquis": {
        "label": "Acquisitions",
        "sql": "COUNT(e.id)",
        "from": "exemplaires e",
        "date_col": "e.date_acquisition",
        "dimensions": DIMS_TEMPS + DIMS_EXEMPLAIRE + ["site"],
    },
    "acquisitions_montant": {
        "label": "Montant des acquisitions (€)",
        "sql": "ROUND(COALESCE(SUM(e.prix), 0), 2)",
        "from": "exemplaires e",
        "date_col": "e.date_acquisition",
        "dimensions": DIMS_TEMPS + DIMS_EXEMPLAIRE + ["site"],
    },

    # ── Réservations ─────────────────────────────────────────────────────────
    "reservations": {
        "label": "Nombre de réservations",
        "sql": "COUNT(r.id)",
        "from": "reservations r LEFT JOIN exemplaires e ON e.id=r.exemplaire_id",
        # La colonne s'appelle date_resa : sous son ancien nom, la mesure ne
        # renvoyait qu'une erreur de base de données, quelle que soit la dimension.
        "date_col": "r.date_resa",
        "dimensions": DIMS_TEMPS + DIMS_EXEMPLAIRE + ["site"],
    },

    # ── Amendes ──────────────────────────────────────────────────────────────
    "amendes_montant": {
        "label": "Montant des amendes (€)",
        "sql": "ROUND(COALESCE(SUM(a.montant), 0), 2)",
        "from": "amendes a LEFT JOIN usagers u ON u.id=a.usager_id",
        "date_col": "a.created_at",
        "dimensions": DIMS_TEMPS + DIMS_USAGER + ["statut_amende", "site"],
    },
    "amendes_nombre": {
        "label": "Nombre d'amendes",
        "sql": "COUNT(a.id)",
        "from": "amendes a LEFT JOIN usagers u ON u.id=a.usager_id",
        "date_col": "a.created_at",
        "dimensions": DIMS_TEMPS + DIMS_USAGER + ["statut_amende", "site"],
    },

    # ── Matériel ─────────────────────────────────────────────────────────────
    "materiel_reservations": {
        "label": "Réservations matériel",
        "sql": "COUNT(mr.id)",
        "from": "materiel_reservations mr JOIN materiel_items mi ON mi.id=mr.item_id JOIN materiel_categories mc ON mc.id=mi.categorie_id",
        "date_col": "mr.date_debut",
        "dimensions": DIMS_TEMPS + ["categorie_materiel"],
    },

    # ── Notices ──────────────────────────────────────────────────────────────
    "notices": {
        "label": "Nombre de notices",
        "sql": "COUNT(n.id)",
        "from": "notices n",
        "date_col": "n.created_at",
        "dimensions": list(DIMS_TEMPS),
    },

    # ── Ressources électroniques ─────────────────────────────────────────────
    # Les relevés normalisés entrent dans l'outil décisionnel au même titre que
    # les prêts. La mesure de référence est la consultation unique par session :
    # c'est la seule qui se compare d'un éditeur à l'autre, parce qu'elle ne
    # récompense pas les plateformes qui découpent un article en fichiers.
    "esr_consultations": {
        "label": "Consultations de ressources électroniques",
        "sql": "CAST(COALESCE(SUM(ue.valeur), 0) AS SIGNED)",
        "from": VUE_USAGES_ESR,
        "date_col": "ue.date_periode",
        "extra_where": f"ue.metrique = '{sushi.METRIQUE_DE_REFERENCE}'",
        "dimensions": DIMS_TEMPS_MENSUEL + DIMS_ESR,
    },
    "esr_consultations_totales": {
        "label": "Consultations relevées, toutes métriques de lecture",
        "sql": "CAST(COALESCE(SUM(ue.valeur), 0) AS SIGNED)",
        "from": VUE_USAGES_ESR,
        "date_col": "ue.date_periode",
        "extra_where": "ue.metrique IN ('Total_Item_Requests', 'Unique_Item_Requests', "
                       "'Unique_Title_Requests')",
        "dimensions": DIMS_TEMPS_MENSUEL + DIMS_ESR,
    },
    # Un refus dit qu'un lecteur s'est présenté et n'est pas entré : c'est
    # l'argument d'une ouverture d'abonnement, et il se perd si on le confond
    # avec une absence de consultation.
    "esr_refus_acces": {
        "label": "Refus d'accès aux ressources électroniques",
        "sql": "CAST(COALESCE(SUM(ue.valeur), 0) AS SIGNED)",
        "from": VUE_USAGES_ESR,
        "date_col": "ue.date_periode",
        "extra_where": f"ue.metrique IN {_liste_sql(sushi.METRIQUES_REFUS)}",
        "dimensions": DIMS_TEMPS_MENSUEL + DIMS_ESR,
    },
    "esr_recherches": {
        "label": "Recherches dans les ressources électroniques",
        "sql": "CAST(COALESCE(SUM(ue.valeur), 0) AS SIGNED)",
        "from": VUE_USAGES_ESR,
        "date_col": "ue.date_periode",
        "extra_where": f"ue.metrique IN {_liste_sql(sushi.METRIQUES_RECHERCHE)}",
        "dimensions": DIMS_TEMPS_MENSUEL + DIMS_ESR,
    },
    # La dépense voyage avec les consultations qui la justifient : trois colonnes
    # dans le même fichier, pour que l'arbitrage se lise sans rapprocher deux
    # exports à la main.
    "esr_cout_par_usage": {
        "label": "Coût par consultation (€)",
        "sql": "ROUND(SUM(ue.cout_annuel) / NULLIF(SUM(ue.consultations), 0), 2)",
        "from": VUE_COUT_ESR,
        "date_col": "ue.date_periode",
        "extra_where": f"ue.metrique = '{sushi.METRIQUE_DE_REFERENCE}'",
        "dimensions": DIMS_ESR_COUT,
        "colonnes_sup": [
            ("CAST(COALESCE(SUM(ue.consultations), 0) AS SIGNED)", "consultations", "Consultations relevées"),
            ("ROUND(COALESCE(SUM(ue.cout_annuel), 0), 2)", "depense", "Dépense annuelle (€)"),
            ("MAX(ue.nb_titres_rapproches)", "titres_rapproches", "Titres rapprochés"),
            ("MAX(ue.nb_titres)", "titres_bouquet", "Titres du bouquet"),
        ],
    },
    "esr_depense": {
        "label": "Dépense annuelle des ressources électroniques (€)",
        "sql": "ROUND(COALESCE(SUM(ue.cout_annuel), 0), 2)",
        "from": VUE_COUT_ESR,
        "date_col": "ue.date_periode",
        "extra_where": f"ue.metrique = '{sushi.METRIQUE_DE_REFERENCE}'",
        "dimensions": DIMS_ESR_COUT,
    },
}

DIMENSIONS = {
    # ── Temporelles ──────────────────────────────────────────────────────────
    "mois": {
        "label": "Par mois",
        "sql": "DATE_FORMAT({date_col}, '%Y-%m')",
        "alias": "mois",
        "order": "mois",
    },
    "annee": {
        "label": "Par année",
        "sql": "YEAR({date_col})",
        "alias": "annee",
        "order": "annee",
    },
    "jour_semaine": {
        "label": "Par jour de la semaine",
        "sql": "DAYNAME({date_col})",
        "alias": "jour_semaine",
        "order": "DAYOFWEEK({date_col})",
    },
    "trimestre": {
        "label": "Par trimestre",
        "sql": "CONCAT(YEAR({date_col}), '-T', QUARTER({date_col}))",
        "alias": "trimestre",
        "order": "trimestre",
    },

    # ── Documents ────────────────────────────────────────────────────────────
    "type_doc": {
        "label": "Par type de document",
        "sql": "e.type_doc",
        "alias": "type_doc",
        "requires": "exemplaires",
    },
    "section": {
        "label": "Par section",
        "sql": "COALESCE(e.section, '(non renseigné)')",
        "alias": "section",
        "requires": "exemplaires",
    },
    "localisation": {
        "label": "Par localisation",
        "sql": "COALESCE(e.localisation, '(non renseigné)')",
        "alias": "localisation",
        "requires": "exemplaires",
    },
    "statut_exemplaire": {
        "label": "Par statut de l'exemplaire",
        "sql": "e.statut",
        "alias": "statut_exemplaire",
        "requires": "exemplaires",
    },

    # ── Usagers ──────────────────────────────────────────────────────────────
    "type_usager": {
        "label": "Par type d'usager",
        "sql": "u.type_usager",
        "alias": "type_usager",
        "requires": "usagers",
    },
    "tranche_age": {
        "label": "Par tranche d'âge",
        "sql": "CASE WHEN u.date_naissance IS NULL THEN 'Inconnu' WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 15 THEN '0-14 ans' WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 65 THEN '15-64 ans' ELSE '65+ ans' END",
        "alias": "tranche_age",
        "requires": "usagers",
    },
    "ville": {
        "label": "Par ville",
        "sql": "COALESCE(u.ville, '(non renseigné)')",
        "alias": "ville",
        "requires": "usagers",
    },
    "abonnement": {
        "label": "Par type d'abonnement",
        "sql": "COALESCE(ta.nom, '(sans abonnement)')",
        "alias": "abonnement",
        "requires": "abonnement",
        "extra_join": "LEFT JOIN types_abonnement ta ON ta.id=u.type_abonnement_id",
    },

    # ── Sites ────────────────────────────────────────────────────────────────
    "site": {
        "label": "Par site / bibliothèque",
        "sql": "COALESCE(s.nom, '(non affecté)')",
        "alias": "site",
        "requires": "site",
    },

    # ── Matériel ─────────────────────────────────────────────────────────────
    "categorie_materiel": {
        "label": "Par catégorie de matériel",
        "sql": "mc.nom",
        "alias": "categorie_materiel",
        "requires": "materiel",
    },

    # ── Amendes ──────────────────────────────────────────────────────────────
    "statut_amende": {
        "label": "Par statut d'amende",
        "sql": "a.statut",
        "alias": "statut_amende",
        "requires": "amendes",
    },

    # ── Ressources électroniques ─────────────────────────────────────────────
    # Toutes lisent une colonne des vues d'analyse des relevés : aucune jointure
    # supplémentaire, donc aucun risque de dédoubler une ligne de relevé.
    "esr_bouquet": {
        "label": "Par bouquet de ressources électroniques",
        "sql": "ue.bouquet",
        "alias": "bouquet",
        "requires": "esr",
    },
    "esr_plateforme": {
        "label": "Par plateforme",
        "sql": "ue.plateforme",
        "alias": "plateforme",
        "requires": "esr",
    },
    "esr_fournisseur": {
        "label": "Par fournisseur",
        "sql": "ue.fournisseur",
        "alias": "fournisseur",
        "requires": "esr",
    },
    "esr_titre": {
        "label": "Par titre consulté",
        "sql": "ue.titre",
        "alias": "titre_consulte",
        "requires": "esr",
    },
    "esr_rapport": {
        "label": "Par rapport normalisé",
        "sql": "ue.rapport",
        "alias": "rapport",
        "requires": "esr",
    },
    "esr_metrique": {
        "label": "Par mesure normalisée",
        "sql": "ue.metrique",
        "alias": "metrique",
        "requires": "esr",
    },
    "esr_type_acces": {
        "label": "Par type d'accès",
        "sql": "ue.type_acces",
        "alias": "type_acces",
        "requires": "esr",
    },
    "esr_imputation": {
        "label": "Par imputation budgétaire",
        "sql": "ue.imputation",
        "alias": "imputation",
        "requires": "esr",
    },
    "esr_statut_bouquet": {
        "label": "Par statut du bouquet",
        "sql": "ue.statut_bouquet",
        "alias": "statut_bouquet",
        "requires": "esr",
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# QUERY BUILDER
# ══════════════════════════════════════════════════════════════════════════════

# Le catalogue est commun : compter ses notices ne révèle rien d'une bibliothèque.
MESURES_DU_RESEAU = {"notices"}


def _build_query(mesure_key: str, dimension_keys: list, date_debut: str = None, date_fin: str = None, site_id: int = None,
                 sites: list = None):
    """Construit la requête SQL sécurisée à partir des clés mesure/dimensions."""
    mesure = MESURES.get(mesure_key)
    if not mesure:
        raise HTTPException(400, f"Mesure inconnue : {mesure_key}")

    autorisees = set(mesure.get("dimensions", []))
    dims = []
    for dk in dimension_keys:
        d = DIMENSIONS.get(dk)
        if not d:
            raise HTTPException(400, f"Dimension inconnue : {dk}")
        # Refuser tôt vaut mieux que renvoyer une erreur de base de données :
        # le message dit ce qui ne se croise pas, et avec quoi.
        if dk not in autorisees:
            raise HTTPException(
                400, f"La dimension « {d['label']} » ne se croise pas avec la mesure "
                     f"« {mesure['label']} ».")
        dims.append((dk, d))

    from_clause = mesure["from"]
    date_col = mesure.get("date_col")
    where_parts = []
    vals = []

    # Extra joins pour les dimensions
    for dk, d in dims:
        if d.get("extra_join"):
            from_clause += " " + d["extra_join"]
        req = d.get("requires", "")
        if req == "site":
            if "JOIN sites" not in from_clause:
                if "prets p" in from_clause:
                    from_clause += " LEFT JOIN sites s ON s.id=p.site_pret_id"
                elif "exemplaires e" in from_clause:
                    from_clause += " LEFT JOIN sites s ON s.id=e.site_id"
                elif "usagers u" in from_clause:
                    from_clause += " LEFT JOIN sites s ON s.id=u.site_id"

    # Filtres date
    if date_debut and date_col:
        where_parts.append(f"{date_col} >= %s")
        vals.append(date_debut)
    if date_fin and date_col:
        where_parts.append(f"{date_col} <= %s")
        vals.append(date_fin + " 23:59:59")

    # Filtre site. Une mesure qui ne porte pas de site n'est pas filtrée, et
    # aucune valeur n'est ajoutée : une condition sans marque et une valeur en
    # trop décalaient tous les paramètres suivants et faisaient échouer la
    # requête entière.
    # `sites` borne le croisement au périmètre d'un agent limité à ses bibliothèques.
    colonne_site = ("p.site_pret_id" if "prets p" in from_clause else
                    "e.site_id" if "exemplaires e" in from_clause else
                    "u.site_id" if "usagers u" in from_clause else None)
    if site_id and colonne_site:
        where_parts.append(f"{colonne_site} = %s")
        vals.append(site_id)
    if sites is not None and mesure_key not in MESURES_DU_RESEAU:
        # Une mesure sans bibliothèque ne se borne pas : l'agent limité ne la voit pas.
        if not colonne_site:
            raise HTTPException(403, "Cette mesure couvre tout le réseau : votre compte ne peut pas la consulter")
        filtre, valeurs = perimetre.clause(sites, colonne_site)
        where_parts.append(filtre)
        vals.extend(valeurs)

    # Extra where de la mesure
    if mesure.get("extra_where"):
        where_parts.append(mesure["extra_where"])

    where_sql = " AND ".join(where_parts) if where_parts else "1=1"

    # SELECT
    select_parts = []
    group_parts = []
    order_parts = []

    for dk, d in dims:
        dim_sql = d["sql"].replace("{date_col}", date_col or "CURDATE()")
        select_parts.append(f"{dim_sql} AS {d['alias']}")
        group_parts.append(dim_sql)
        order_sql = d.get("order", d["alias"]).replace("{date_col}", date_col or "CURDATE()")
        order_parts.append(order_sql)

    # Colonnes d'appoint : elles accompagnent la mesure sans la remplacer. Le
    # coût par consultation ne se lit pas seul — il faut voir sur combien de
    # consultations et sur quelle dépense il est calculé, dans le même fichier.
    for sql_sup, alias_sup, _ in mesure.get("colonnes_sup", []):
        select_parts.append(f"{sql_sup} AS {alias_sup}")

    select_parts.append(f"{mesure['sql']} AS valeur")

    sql = f"SELECT {', '.join(select_parts)} FROM {from_clause} WHERE {where_sql}"
    if group_parts:
        sql += f" GROUP BY {', '.join(group_parts)}"
    if order_parts:
        sql += f" ORDER BY {', '.join(order_parts)}"
    sql += " LIMIT 1000"

    return sql, vals


# ══════════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/catalogue")
def catalogue(conn=Depends(get_db), _=Depends(get_current_user)):
    """Catalogue des mesures et des dimensions, chaque mesure disant ce qu'elle croise."""
    return {
        "mesures": [{"key": k, "label": v["label"],
                     "has_date": v.get("date_col") is not None,
                     "dimensions": list(v.get("dimensions", []))}
                    for k, v in MESURES.items()],
        "dimensions": [{"key": k, "label": v["label"]} for k, v in DIMENSIONS.items()],
    }


class StatsRequest(BaseModel):
    mesure: str
    dimensions: List[str] = []
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    site_id: Optional[int] = None


@router.post("/query")
def query_stats(body: StatsRequest, conn=Depends(get_db), user=Depends(get_current_user)):
    """Exécute une requête statistique structurée, bornée au périmètre de l'agent."""
    sql, vals = _build_query(body.mesure, body.dimensions, body.date_debut, body.date_fin, body.site_id,
                             sites=perimetre.sites_du_compte(conn, user))

    cur = conn.cursor()
    try:
        cur.execute(sql, vals)
        columns = [desc[0] for desc in cur.description]
        rows = []
        for row in cur.fetchall():
            r = {}
            for i, col in enumerate(columns):
                v = row[i]
                if isinstance(v, (date, datetime)):
                    v = v.isoformat()
                # Un montant reste un nombre jusque dans le tableur. Rendu en
                # texte, il s'y colle à gauche et refuse de s'additionner.
                elif isinstance(v, Decimal):
                    v = float(v)
                elif v is not None and not isinstance(v, (int, float, str)):
                    v = str(v)
                r[col] = v
            rows.append(r)
    except Exception as e:
        cur.close()
        raise HTTPException(500, f"Erreur d'exécution : {str(e)[:200]}")

    cur.close()

    mesure_meta = MESURES[body.mesure]
    dim_labels = [DIMENSIONS[d]["alias"] for d in body.dimensions]
    # L'écran a besoin de savoir lesquelles de ces colonnes sont des nombres à
    # aligner à droite : les dimensions rangent, les mesures se comparent.
    colonnes_mesure = [alias for _, alias, _ in mesure_meta.get("colonnes_sup", [])] + ["valeur"]

    return {
        "mesure": body.mesure,
        "mesure_label": mesure_meta["label"],
        "dimensions": body.dimensions,
        "dimension_labels": dim_labels,
        "colonnes_mesure": colonnes_mesure,
        "date_debut": body.date_debut,
        "date_fin": body.date_fin,
        "site_id": body.site_id,
        "nb_resultats": len(rows),
        "colonnes": columns,
        "donnees": rows,
    }


@router.post("/query/csv")
def query_stats_csv(body: StatsRequest, conn=Depends(get_db), user=Depends(get_current_user)):
    """Export CSV d'une requête statistique."""
    import csv, io
    from fastapi.responses import Response

    result = query_stats(body, conn, user)

    buf = io.StringIO()
    buf.write('\ufeff')
    w = csv.writer(buf, delimiter=';')
    w.writerow(result["colonnes"])
    for row in result["donnees"]:
        w.writerow([row.get(c, '') for c in result["colonnes"]])

    return Response(
        content=buf.getvalue().encode('utf-8'),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=stats_{body.mesure}.csv"}
    )


def _titres_colonnes(result: dict) -> list:
    """Libellés lisibles des colonnes du croisement.

    La colonne de résultat s'appelle « valeur » en interne ; dans un fichier
    remis à un service, elle porte le nom de la mesure demandée, faute de quoi
    trois exports empilés dans le même tableur deviennent indistinguables.
    """
    par_alias = {d["alias"]: d["label"] for d in DIMENSIONS.values()}
    par_alias.update({alias: titre for _, alias, titre
                      in MESURES[result["mesure"]].get("colonnes_sup", [])})
    titres = []
    for colonne in result["colonnes"]:
        if colonne == "valeur":
            titres.append(result["mesure_label"])
        else:
            libelle = par_alias.get(colonne, colonne)
            if libelle.startswith("Par "):
                libelle = libelle[4:]
            titres.append(libelle[:1].upper() + libelle[1:])
    return titres


@router.post("/query/xlsx", summary="Export tableur d'un croisement",
             description="Classeur d'une feuille : ligne de titres, puis un enregistrement "
                         "par ligne du croisement. Les mesures restent des nombres, "
                         "immédiatement sommables dans le tableur.")
def query_stats_xlsx(body: StatsRequest, conn=Depends(get_db), user=Depends(get_current_user)):
    from fastapi.responses import Response
    from services.formats_export import construire_xlsx, TYPE_MIME_XLSX

    result = query_stats(body, conn, user)
    contenu = construire_xlsx(result["colonnes"], result["donnees"],
                              titres=_titres_colonnes(result),
                              nom_feuille=result["mesure_label"])
    return Response(
        content=contenu,
        media_type=TYPE_MIME_XLSX,
        headers={"Content-Disposition": f"attachment; filename=stats_{body.mesure}.xlsx"},
    )


def _stats_document(body, format_sortie, conn, user):
    from fastapi.responses import Response
    from services import documents_gestion as doc

    result = query_stats(body, conn, user)
    titres = _titres_colonnes(result)
    lignes = [[l.get(c) for c in result["colonnes"]] if isinstance(l, dict) else list(l) for l in result["donnees"]]
    cur = conn.cursor()
    modele = doc.lire_modele(cur, "statistiques")
    cur.close()
    periode = " à ".join(x for x in (result["date_debut"], result["date_fin"]) if x)
    blocs = [doc.Paragraphe(f"Période : {periode}")] if periode else []
    if lignes and len(lignes[0]) >= 2:
        image = doc.graphique_barres([l[0] for l in lignes], [l[-1] if isinstance(l[-1], (int, float)) else 0 for l in lignes], modele.get("couleur"))
        if image:
            blocs.append(doc.Image(image))
    blocs.append(doc.Tableau(titres, lignes))
    contenu = doc.produire(format_sortie, f"Statistiques : {result['mesure_label']}", blocs, modele)
    return Response(content=contenu, media_type=doc.FORMATS[format_sortie],
                    headers={"Content-Disposition": f"attachment; filename=stats_{body.mesure}.{format_sortie}"})


@router.post("/query/docx", summary="Croisement en traitement de texte Word")
def query_stats_docx(body: StatsRequest, conn=Depends(get_db), user=Depends(get_current_user)):
    return _stats_document(body, "docx", conn, user)


@router.post("/query/odt", summary="Croisement en traitement de texte OpenDocument")
def query_stats_odt(body: StatsRequest, conn=Depends(get_db), user=Depends(get_current_user)):
    return _stats_document(body, "odt", conn, user)


@router.post("/query/pdf", summary="Croisement en PDF, mis en forme")
def query_stats_pdf(body: StatsRequest, conn=Depends(get_db), user=Depends(get_current_user)):
    return _stats_document(body, "pdf", conn, user)


@router.post("/query/xml", summary="Export XML d'un croisement",
             description="Document XML décrivant les colonnes puis les lignes du "
                         "croisement, avec la mesure, les dimensions et la période "
                         "demandées portées en attributs.")
def query_stats_xml(body: StatsRequest, conn=Depends(get_db), user=Depends(get_current_user)):
    from fastapi.responses import Response
    from services.formats_export import construire_xml

    result = query_stats(body, conn, user)
    # Les critères voyagent avec les données : un fichier retrouvé six mois plus
    # tard doit dire de lui-même sur quelle période il a été calculé.
    meta = {"mesure": result["mesure"], "mesure_libelle": result["mesure_label"],
            "dimensions": ",".join(result["dimensions"]),
            "date_debut": result["date_debut"] or "", "date_fin": result["date_fin"] or "",
            "nb_resultats": result["nb_resultats"]}
    contenu = construire_xml(result["colonnes"], result["donnees"],
                             racine="statistiques", element="resultat",
                             titres=_titres_colonnes(result), meta=meta)
    return Response(
        content=contenu,
        media_type="application/xml; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=stats_{body.mesure}.xml"},
    )


# ── Cartographie des statistiques par site ────────────────────────────────────
_CARTO_MESURES = {
    "prets":        {"table": "prets",        "col": "site_pret_id", "date_col": "date_pret",        "label": "Prêts"},
    "reservations": {"table": "reservations", "col": "site_id",      "date_col": "date_resa", "label": "Réservations"},
    "exemplaires":  {"table": "exemplaires",  "col": "site_id",      "date_col": None, "extra": "statut <> 'desherbee'", "label": "Exemplaires"},
    "usagers":      {"table": "usagers",      "col": "site_id",      "date_col": None, "label": "Usagers rattachés"},
}


@router.get("/carto", summary="Statistiques cartographiées par bibliothèque",
            description="Renvoie, pour chaque site géolocalisé, la valeur d'une mesure "
                        "(prêts, réservations, exemplaires, usagers) afin d'alimenter une carte.")
def stats_carto(mesure: str = Query("prets"), du: Optional[str] = Query(None), au: Optional[str] = Query(None),
                conn=Depends(get_db), user=Depends(get_current_user)):
    m = _CARTO_MESURES.get(mesure)
    if not m:
        raise HTTPException(400, f"Mesure inconnue : {mesure}")
    conds, params = [f"t.{m['col']} = s.id"], []
    if m.get("extra"):
        conds.append(m["extra"])
    if m.get("date_col") and du:
        conds.append(f"t.{m['date_col']} >= %s"); params.append(du)
    if m.get("date_col") and au:
        conds.append(f"t.{m['date_col']} <= %s"); params.append(au)
    sub = f"(SELECT COUNT(*) FROM {m['table']} t WHERE {' AND '.join(conds)})"
    cur = conn.cursor(dictionary=True)
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "s.id")
    cur.execute(f"""SELECT s.id, s.nom, s.latitude, s.longitude, {sub} AS valeur
                    FROM sites s WHERE s.actif=1 AND s.latitude IS NOT NULL AND s.longitude IS NOT NULL
                    AND {filtre} ORDER BY s.nom""", params + valeurs)
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["latitude"] = float(r["latitude"]) if r["latitude"] is not None else None
        r["longitude"] = float(r["longitude"]) if r["longitude"] is not None else None
        r["valeur"] = int(r["valeur"] or 0)
    return {"mesure": mesure, "label": m["label"], "sites": rows,
            "total": sum(r["valeur"] for r in rows)}
