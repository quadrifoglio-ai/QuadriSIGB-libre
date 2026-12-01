"""
Console de reprise (générique) — exposition du moteur de migration.

- GET  /api/migration/rules    : table de conversion (zone × lot) pour affichage.
- POST /api/migration/dry-run  : simulation sur un fichier de notices (ISO 2709
  UNIMARC ou CSV tabulaire) — routage par lot + alignement BnF en direct +
  écrasement par règles, sans aucun écrit en base. Plafonné (appels SRU BnF réels).
- POST /api/migration/run      : chargement RÉEL en base (idempotent), notices
  et, en option, exemplaires CSV rattachés. Exige une confirmation explicite.
- POST /api/migration/run-…    : les autres catégories de la reprise, une route
  par catégorie et dans l'ordre des dépendances — localisations, usagers, prêts,
  périodiques, fournisseurs, commandes, réservations, historique de circulation.

Réservé aux administrateurs du module catalogage, et du module circulation pour
les données des lecteurs.
"""
import json

from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException

from auth import require_module_admin
from db import get_db
import migration.config as mig_config
from migration.sources import sierra_iso2709, csv_tabulaire, sierra_csv
from migration import process, loaders

router = APIRouter(prefix="/api/migration", tags=["migration"])

MAX_DRY_RUN = 40    # plafond d'appels SRU BnF par simulation (BnF + réactivité)
MAX_RUN = 500       # plafond de notices par chargement réel (BnF synchrone) ; au-delà, fractionner le fichier

FORMATS = ("iso2709", "csv")


def _parse_mapping(mapping: str | None) -> dict | None:
    if not mapping:
        return None
    try:
        m = json.loads(mapping)
    except json.JSONDecodeError as e:
        raise HTTPException(400, f"Mapping JSON invalide : {e}")
    if not isinstance(m, dict):
        raise HTTPException(400, "Le mapping doit être un objet JSON {colonne: cible}.")
    return m


def _read_notices(data: bytes, format: str, mapping: dict | None):
    if format == "iso2709":
        return sierra_iso2709.read_notices(data)
    if format == "csv":
        return csv_tabulaire.read_notices(data, mapping=mapping)
    raise HTTPException(400, f"Format inconnu : {format}. Valeurs : {list(FORMATS)}")


@router.get("/rules", summary="Table de conversion (zone × lot)",
            description="Règles d'écrasement BnF par zone UNIMARC et par lot (Annexe 3).")
def rules(_=Depends(require_module_admin("catalogage"))):
    return mig_config.conversion_rules()


@router.post("/dry-run", summary="Simulation de reprise sur un fichier de notices",
             description="Charge un fichier de notices (ISO 2709 UNIMARC ou CSV), route par lot "
                         "(zone 990), aligne sur la BnF (perfect match ISBN+titre+auteur+date) et "
                         "applique les règles d'écrasement. Aucune écriture en base. Plafonné à 40 notices.")
async def dry_run(file: UploadFile = File(...),
                  format: str = Form("iso2709"),
                  lot_defaut: int | None = Form(None),
                  mapping: str | None = Form(None),
                  _=Depends(require_module_admin("catalogage"))):
    data = await file.read()
    mp = _parse_mapping(mapping)
    try:
        notices = _read_notices(data, format, mp)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"Fichier {format} illisible : {str(e)[:200]}")
    tronque = len(notices) > MAX_DRY_RUN
    echantillon = notices[:MAX_DRY_RUN]
    rapport = process.dry_run(echantillon, lot_defaut=lot_defaut)
    rapport["fichier"] = file.filename
    rapport["format"] = format
    rapport["notices_fichier"] = len(notices)
    rapport["tronque"] = tronque
    rapport["plafond"] = MAX_DRY_RUN
    return rapport


@router.post("/run", summary="Chargement réel de la reprise (écriture en base)",
             description="Convertit puis ÉCRIT les notices en base, de façon idempotente "
                         "(rejouable sans doublon via migration_map). Accepte en option un fichier "
                         "CSV d'exemplaires rattachés aux notices par leur identifiant source. "
                         "Exige confirmer=true. Chaque appel reprend jusqu'à 500 notices, "
                         "l'alignement BnF interrogeant l'agence notice par notice.")
async def run(file: UploadFile = File(...),
              format: str = Form("iso2709"),
              lot_defaut: int | None = Form(None),
              mapping: str | None = Form(None),
              site_id: int = Form(1),
              confirmer: bool = Form(False),
              fichier_exemplaires: UploadFile | None = File(None),
              mapping_exemplaires: str | None = Form(None),
              exemplaires_945: bool = Form(False),
              conn=Depends(get_db),
              _=Depends(require_module_admin("catalogage"))):
    if not confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis (écriture en base).")

    data = await file.read()
    mp = _parse_mapping(mapping)
    try:
        notices = _read_notices(data, format, mp)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"Fichier {format} illisible : {str(e)[:200]}")

    if len(notices) > MAX_RUN:
        raise HTTPException(413, f"Ce fichier porte {len(notices)} notices ; un appel en reprend "
                                 f"jusqu'à {MAX_RUN}, l'alignement BnF interrogeant l'agence notice "
                                 "par notice. Relancer le même fichier ne crée aucun doublon : la "
                                 "table de correspondance reconnaît les notices déjà reprises. La "
                                 "reprise d'un catalogue complet relève de la phase projet.")

    exemplaires = None
    if exemplaires_945 and format == "iso2709":
        # Certains exports embarquent les exemplaires en zone 945 de la notice
        # (aucun lien bib dans l'export CSV). On les extrait du même fichier.
        exemplaires = sierra_iso2709.read_exemplaires(data)
    elif fichier_exemplaires is not None:
        ex_data = await fichier_exemplaires.read()
        mp_ex = _parse_mapping(mapping_exemplaires)
        try:
            exemplaires = csv_tabulaire.read_exemplaires(ex_data, mapping=mp_ex)
        except Exception as e:
            raise HTTPException(400, f"Fichier exemplaires CSV illisible : {str(e)[:200]}")

    rapport = process.run(notices, conn, lot_defaut=lot_defaut, site_id=site_id,
                          exemplaires=exemplaires)
    rapport["fichier"] = file.filename
    rapport["format"] = format
    return rapport


@router.post("/run-localisations", summary="Reprise de l'arbre de localisations (Annexe 1)",
             description="Charge les localisations (code → libellé) depuis un CSV à 2 colonnes "
                         "(code,libellé), construit l'arbre et la table de correspondance. "
                         "À lancer AVANT les exemplaires pour résoudre les localisations. "
                         "Exige confirmer=true.")
async def run_localisations(file: UploadFile = File(...), site_id: int = Form(1),
                            confirmer: bool = Form(False),
                            conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    if not confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis.")
    import csv as _csv
    import io as _io
    loaders.ensure_map_table(conn)
    text = (await file.read()).decode("utf-8", "replace")
    locs = []
    for row in _csv.reader(_io.StringIO(text)):
        if len(row) >= 2 and row[0].strip():
            locs.append({"code": row[0].strip(), "libelle": row[1].strip()})
    code_to_id = loaders.load_localisation_tree(conn, site_id, locs)
    return {"localisations_source": len(locs), "localisations_chargees": len(code_to_id)}


@router.post("/run-usagers", summary="Chargement réel des usagers (CSV du système sortant)",
             description="Reprend les usagers depuis l'export CSV du système sortant (idempotent par n° de "
                         "notice lecteur). Échantillon souvent pseudonymisé (sans nom/adresse). "
                         "Exige confirmer=true.")
async def run_usagers(file: UploadFile = File(...), site_id: int = Form(1),
                      confirmer: bool = Form(False),
                      conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    if not confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis.")
    loaders.ensure_map_table(conn)
    usagers = sierra_csv.read_usagers(await file.read())
    charges = existants = 0
    for u in usagers:
        deja = loaders._mapped(conn, "usager", u.source_id) if u.source_id else None
        loaders.load_usager(conn, u, site_id=site_id)
        existants += 1 if deja else 0
        charges += 0 if deja else 1
    return {"usagers_total": len(usagers), "usagers_charges": charges,
            "usagers_existants": existants}


@router.post("/run-prets", summary="Chargement réel des prêts en cours (CSV du système sortant)",
             description="Reprend les prêts en cours (lien lecteur ↔ exemplaire par n° d'origine). "
                         "Les lignes sans exemplaire ou sans exemplaire reconnu sont signalées. "
                         "Exige confirmer=true.")
async def run_prets(file: UploadFile = File(...), site_id: int = Form(1),
                    confirmer: bool = Form(False),
                    conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    if not confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis.")
    loaders.ensure_map_table(conn)
    prets = sierra_csv.read_prets(await file.read())
    charges = non_rattaches = 0
    for p in prets:
        if loaders.load_pret(conn, p, site_id=site_id):
            charges += 1
        else:
            non_rattaches += 1
    return {"prets_rattachables": len(prets), "prets_charges": charges,
            "prets_exemplaire_introuvable_ou_deja_pret": non_rattaches}


@router.post("/run-periodiques", summary="Reprise des états de collection de périodiques (CSV du système sortant)",
             description="Charge les abonnements et états de collection (843/866) en les rattachant "
                         "à la notice de série par corrélation de cote (CALL# = PER xxxx). Les notices "
                         "de série doivent être chargées au préalable. Exige confirmer=true.")
async def run_periodiques(file: UploadFile = File(...), site_id: int = Form(1),
                          confirmer: bool = Form(False),
                          conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    if not confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis.")
    periodiques = sierra_csv.read_periodiques(await file.read())
    # Corrélation cote → notice : la cote du périodique (PER xxxx) est portée par
    # les exemplaires de la notice de série (945 $a). Faute de lien bib dans l'export
    # des états, c'est la clé de rattachement.
    cur = conn.cursor()
    cur.execute("SELECT UPPER(TRIM(cote)) c, notice_id FROM exemplaires WHERE cote LIKE 'PER %'")
    cote2notice = {}
    for c, nid in cur.fetchall():
        cote2notice.setdefault(c, nid)
    cur.close()
    charges = sans_lien = 0
    for p in periodiques:
        cote = (p.abonnement.get("cote") or "").strip().upper()
        nid = cote2notice.get(cote)
        if nid and loaders.load_periodique(conn, p, nid, site_id=site_id):
            charges += 1
        else:
            sans_lien += 1
    return {"etats_lus": len(periodiques), "rattaches_charges": charges,
            "sans_lien_bib": sans_lien,
            "note": "Rattachement par cote PER ; les états sans notice de série correspondante "
                    "dans le périmètre chargé restent à rattacher lors de la reprise complète."}


# ── Données de gestion : fournisseurs, commandes, réservations, historique ─────

def _lire_csv(lecteur, data: bytes, mapping: str | None, quoi: str):
    """Lit un CSV de reprise avec le mapping fourni. Un fichier illisible rend une
    erreur nommée : l'agent voit quel fichier reprendre, pas une trace technique."""
    try:
        return lecteur(data, mapping=_parse_mapping(mapping))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"Fichier {quoi} CSV illisible : {str(e)[:200]}")


@router.post("/run-fournisseurs", summary="Reprise des fournisseurs des acquisitions (CSV)",
             description="Charge les comptes fournisseurs (idempotent par code source, à défaut "
                         "par nom). À lancer AVANT les commandes, qui s'y rattachent. "
                         "Exige confirmer=true.")
async def run_fournisseurs(file: UploadFile = File(...),
                           mapping: str | None = Form(None),
                           confirmer: bool = Form(False),
                           conn=Depends(get_db),
                           _=Depends(require_module_admin("catalogage"))):
    if not confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis (écriture en base).")
    fournisseurs = _lire_csv(csv_tabulaire.read_fournisseurs, await file.read(),
                             mapping, "fournisseurs")
    rapport = process.run_fournisseurs(fournisseurs, conn)
    rapport["fichier"] = file.filename
    return rapport


@router.post("/run-commandes", summary="Reprise des commandes d'acquisition (CSV)",
             description="Charge les bons de commande et leurs lignes depuis un CSV à une ligne "
                         "par ligne de commande (regroupement sur commande_source_id). Les "
                         "fournisseurs doivent être repris au préalable ; les lignes sans prix ni "
                         "titre partent au rapport d'erreurs. Exige confirmer=true.")
async def run_commandes(file: UploadFile = File(...),
                        mapping: str | None = Form(None),
                        site_id: int = Form(1),
                        confirmer: bool = Form(False),
                        conn=Depends(get_db),
                        _=Depends(require_module_admin("catalogage"))):
    if not confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis (écriture en base).")
    commandes = _lire_csv(csv_tabulaire.read_commandes, await file.read(), mapping, "commandes")
    rapport = process.run_commandes(commandes, conn, site_id=site_id)
    rapport["fichier"] = file.filename
    return rapport


@router.post("/run-reservations", summary="Reprise des réservations en cours (CSV)",
             description="Charge les demandes en cours avec leur rang de file d'attente. Les "
                         "usagers et les documents doivent être repris au préalable ; une demande "
                         "dont le lecteur ou le document manque part au rapport d'erreurs. "
                         "Exige confirmer=true.")
async def run_reservations(file: UploadFile = File(...),
                           mapping: str | None = Form(None),
                           site_id: int = Form(1),
                           confirmer: bool = Form(False),
                           conn=Depends(get_db),
                           _=Depends(require_module_admin("circulation"))):
    if not confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis (écriture en base).")
    reservations = _lire_csv(csv_tabulaire.read_reservations, await file.read(),
                             mapping, "réservations")
    rapport = process.run_reservations(reservations, conn, site_id=site_id)
    rapport["fichier"] = file.filename
    return rapport


@router.post("/run-circulation", summary="Reprise de l'historique de circulation (CSV)",
             description="Charge les mouvements passés (prêt, retour, prolongation, transit, "
                         "perte, désherbage) dans le journal de circulation. Les exemplaires "
                         "doivent être repris au préalable ; les mouvements dont le lecteur a été "
                         "effacé par le système sortant sont repris anonymisés. "
                         "Exige confirmer=true.")
async def run_circulation(file: UploadFile = File(...),
                          mapping: str | None = Form(None),
                          site_id: int = Form(1),
                          confirmer: bool = Form(False),
                          conn=Depends(get_db),
                          _=Depends(require_module_admin("circulation"))):
    if not confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis (écriture en base).")
    evenements = _lire_csv(csv_tabulaire.read_circulation, await file.read(),
                           mapping, "historique de circulation")
    rapport = process.run_circulation(evenements, conn, site_id=site_id)
    rapport["fichier"] = file.filename
    return rapport
