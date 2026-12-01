"""
Module Circulation — Prêts, retours, prolongations, réservations.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional
from datetime import date, datetime, timedelta
import json as _json
from db import get_db
from services import fermetures as fermetures_service
from services import pret_caracterisation
from services import navette, perimetre, regles_pret, cartes_lecteur, statuts_exemplaire
from services import guichet_lecteur as guichet
from auth import get_current_user
from routers.amendes import appliquer_retard, check_suspension_active
from routers.reservations_router import notifier_premiere_resa

router = APIRouter(prefix="/api/circulation", tags=["circulation"])


def _contexte_fermetures(site_id: int, conn) -> dict:
    """Fermetures applicables à un site, tous niveaux confondus, et jours fermés hebdomadaires.

    Les trois portées sont ramenées ensemble : la règle de préséance, qui fait
    prévaloir la déclaration la plus fine, est appliquée par services.fermetures et
    non ici, afin qu'elle reste vérifiable sans base.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT reseau_id FROM sites WHERE id = %s", (site_id,))
    ligne = cur.fetchone()
    reseau_id = (ligne or {}).get("reseau_id")
    try:
        cur.execute("""SELECT id, site_id, reseau_id, portee, mode, date_debut, date_fin,
                              date_retour_fixe, motif, ouverture
                       FROM fermetures_exceptionnelles
                       WHERE portee = 'institution'
                          OR (portee = 'reseau' AND reseau_id <=> %s)
                          OR (portee = 'site' AND site_id = %s)""",
                    (reseau_id, site_id))
        fermetures = cur.fetchall()
    except Exception:
        # Base antérieure aux trois niveaux : on retombe sur les fermetures de site,
        # avec le comportement historique. Une installation qui n'a pas encore reçu
        # la migration continue de prêter plutôt que de refuser toute opération.
        cur.execute("SELECT id, site_id, date_debut, date_fin, motif "
                    "FROM fermetures_exceptionnelles WHERE site_id = %s", (site_id,))
        fermetures = [{**f, "portee": "site", "mode": "non_decompte",
                       "reseau_id": None, "date_retour_fixe": None, "ouverture": 0}
                      for f in cur.fetchall()]
    cur.execute("SELECT jour_semaine, ferme FROM horaires WHERE site_id = %s", (site_id,))
    horaires = cur.fetchall()
    cur.close()
    return {
        "fermetures": fermetures,
        "reseau_id": reseau_id,
        # Sans horaires déclarés, aucun jour n'est réputé fermé : on ne devine pas.
        "jours_fermes_hebdo": {h["jour_semaine"] for h in horaires if h["ferme"]},
        # Distinct de l'ensemble ci-dessus : une bibliothèque ouverte sept jours
        # sur sept a bien des horaires déclarés et aucun jour fermé, ce que le
        # seul ensemble vide ne permettrait pas de distinguer d'une absence
        # totale de saisie.
        "horaires_declares": bool(horaires),
    }


def _jour_ouverture(site_id: int, reference: date, conn, *, sens: int, portee_jours: int) -> date:
    """Premier jour d'ouverture atteint en partant de `reference`, dans un sens donné.

    Le contexte des fermetures est lu une fois puis parcouru en mémoire : la
    version précédente rouvrait une requête par jour examiné, ce qui coûtait
    jusqu'à trente allers-retours pour une seule prolongation.

    L'absence totale d'horaires déclarés rend la date de référence inchangée. Ce
    n'est pas une commodité : une installation qui n'a pas encore saisi ses
    horaires ne doit pas voir ses dates de retour déplacées par une hypothèse.
    """
    contexte = _contexte_fermetures(site_id, conn)
    if not contexte["horaires_declares"]:
        return reference
    for delta in range(0, portee_jours + 1):
        d = reference + timedelta(days=sens * delta)
        if not fermetures_service.jour_ferme(contexte["fermetures"],
                                             contexte["jours_fermes_hebdo"],
                                             site_id, contexte["reseau_id"], d):
            return d
    # Tous les jours examinés sont fermés : on rend la référence plutôt qu'une
    # date arbitraire, faute de quoi l'anomalie de paramétrage se transformerait
    # en date de retour fantaisiste inscrite au dossier du lecteur.
    return reference


def _dernier_jour_ouverture(site_id: int, reference: date, conn) -> date:
    """Dernier jour d'ouverture antérieur ou égal à la référence (recul de 14 jours au plus)."""
    return _jour_ouverture(site_id, reference, conn, sens=-1, portee_jours=14)


def _prochain_jour_ouverture(site_id: int, reference: date, conn) -> date:
    """Prochain jour d'ouverture postérieur ou égal à la référence (avance de 30 jours au plus)."""
    return _jour_ouverture(site_id, reference, conn, sens=1, portee_jours=30)


# ── Schemas ───────────────────────────────────────────────────────────────────

class PretIn(BaseModel):
    code_barres: str
    usager_id: int
    site_pret_id: int = 1
    duree_jours: Optional[int] = None   # None = selon abonnement
    sur_place: bool = False

class RetourIn(BaseModel):
    code_barres: str
    site_retour_id: int = 1
    date_retour: Optional[str] = None  # YYYY-MM-DD, None = aujourd'hui
    mode_boite_retour: bool = False     # Si True, ajuste la date au dernier jour d'ouverture

class ProlongIn(BaseModel):
    duree_jours: Optional[int] = None  # None = durée de l'abonnement

class ProlongerLotIn(BaseModel):
    pret_ids: list[int]
    nouvelle_date: str  # YYYY-MM-DD — the target date


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_exemplaire_by_cb(cur, code_barres: str):
    cur.execute(
        """SELECT e.id, e.notice_id, e.statut, e.pret_possible,
                  e.cote, e.localisation, e.type_doc,
                  COALESCE(sz.valeur,'[sans titre]') AS titre
           FROM exemplaires e
           LEFT JOIN zones z ON z.notice_id = e.notice_id AND z.code='200'
           LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
           WHERE e.code_barres = %s
           LIMIT 1""",
        (code_barres,)
    )
    return cur.fetchone()

def _alerte_exemplaire(conn, exemplaire_id: int):
    """Message que l'exemplaire porte au prêt et au retour : contenu à vérifier, piège posé par l'agent."""
    cur = conn.cursor()
    cur.execute("SELECT message_circulation FROM exemplaires WHERE id=%s", (exemplaire_id,))
    ligne = cur.fetchone()
    cur.close()
    return (ligne[0] or None) if ligne else None


def _get_usager(cur, usager_id: int):
    cur.execute(
        """SELECT u.id, u.nom, u.prenom, u.numero, u.actif,
                  u.date_expiration, u.solde_portefeuille,
                  ta.quota_pret, ta.duree_mois,
                  COALESCE(ta.duree_pret_jours, 21) AS duree_pret_jours,
                  COALESCE(ta.duree_prolongation_jours, 14) AS duree_prolongation_jours,
                  ta.type_usager, u.site_id, u.type_abonnement_id, ta.quota_reseau
           FROM usagers u
           LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id
           WHERE u.id = %s""",
        (usager_id,)
    )
    return cur.fetchone()

def _site_du_pret(cur, pret_id: int):
    """Bibliothèque qui a consenti le prêt, à défaut celle de l'exemplaire."""
    cur.execute("SELECT COALESCE(p.site_pret_id, e.site_id) FROM prets p "
                "JOIN exemplaires e ON e.id=p.exemplaire_id WHERE p.id=%s", (pret_id,))
    ligne = cur.fetchone()
    return ligne[0] if ligne else None


def _collection_exemplaire(cur, exemplaire_id: int):
    """Section et fonds de l'exemplaire : les parties de collection qu'une règle peut viser."""
    cur.execute("SELECT section, fonds_id FROM exemplaires WHERE id=%s", (exemplaire_id,))
    return cur.fetchone() or (None, None)

def _format_pret(row) -> dict:
    (id_, ex_id, us_id, date_pret, date_retour_prevue, date_retour_eff,
     statut, nb_prolongations, retour_reclame, sur_place, note, cb, cote, titre, nom, prenom, numero,
     site_pret_id, site_ex_id, site_pret_nom, site_ex_nom, notice_id) = row
    today = date.today()
    retard_jours = 0
    if statut == 'en_cours' and date_retour_prevue and date_retour_prevue < today:
        retard_jours = (today - date_retour_prevue).days
    return {
        "id": id_,
        "exemplaire_id": ex_id,
        "notice_id": notice_id,
        "usager_id": us_id,
        "date_pret": str(date_pret),
        "date_retour_prevue": str(date_retour_prevue) if date_retour_prevue else None,
        "date_retour_effective": str(date_retour_eff) if date_retour_eff else None,
        "statut": statut,
        "nb_prolongations": nb_prolongations,
        "retour_reclame": bool(retour_reclame),
        "sur_place": bool(sur_place),
        "note": note,
        "code_barres": cb,
        "cote": cote,
        "titre": titre,
        "usager_nom": f"{prenom} {nom}".strip(),
        "usager_numero": numero,
        "retard_jours": retard_jours,
        "site_pret_id": site_pret_id,
        "site_exemplaire_id": site_ex_id,
        "site_pret_nom": site_pret_nom,
        "site_exemplaire_nom": site_ex_nom,
        "intersite": site_pret_id != site_ex_id if site_pret_id and site_ex_id else False,
    }

PRET_SELECT = """
    SELECT p.id, p.exemplaire_id, p.usager_id, p.date_pret,
           p.date_retour_prevue, p.date_retour_effective, p.statut,
           p.nb_prolongations, p.retour_reclame, p.sur_place, p.note,
           e.code_barres, e.cote,
           COALESCE(sz.valeur,'[sans titre]') AS titre,
           u.nom, u.prenom, u.numero,
           p.site_pret_id, e.site_id AS site_exemplaire_id,
           sp.nom AS site_pret_nom, se.nom AS site_exemplaire_nom, e.notice_id
    FROM prets p
    JOIN exemplaires e ON e.id = p.exemplaire_id
    JOIN usagers u ON u.id = p.usager_id
    LEFT JOIN zones z ON z.notice_id = e.notice_id AND z.code='200'
    LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
    LEFT JOIN sites sp ON sp.id = p.site_pret_id
    LEFT JOIN sites se ON se.id = e.site_id
"""


def _log_event(conn, exemplaire_id, notice_id, code_barres, type_event,
               usager_id=None, usager_nom=None, site_id=None, site_nom=None, details=None):
    """Insert an append-only entry into circulation_log."""
    cur = conn.cursor()
    details_json = _json.dumps(details, default=str) if details else None
    cur.execute(
        "INSERT INTO circulation_log "
        "(exemplaire_id, notice_id, code_barres, type_event, usager_id, usager_nom, site_id, site_nom, details) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (exemplaire_id, notice_id, code_barres, type_event,
         usager_id, usager_nom, site_id, site_nom, details_json)
    )
    conn.commit()
    cur.close()


def _creer_transit(cur, ex_id, notice_id, code_barres, origine, destination) -> dict:
    """Met le document en route. Une réservation qui l'attend se relie à part."""
    cur.execute("UPDATE exemplaires SET statut='en_transit', site_present_id=NULL WHERE id=%s", (ex_id,))
    cur.execute("SELECT nom FROM sites WHERE id=%s", (destination,))
    site_dest = cur.fetchone()
    cur.execute("SELECT nom FROM sites WHERE id=%s", (origine,))
    site_orig = cur.fetchone()
    cur.execute(
        "SELECT COALESCE(sz.valeur,'[sans titre]') FROM exemplaires e"
        " LEFT JOIN zones z ON z.notice_id=e.notice_id AND z.code='200'"
        " LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'"
        " WHERE e.id=%s", (ex_id,))
    titre_row = cur.fetchone()
    cur.execute(
        "INSERT INTO transits (exemplaire_id, notice_id, code_barres, titre, site_origine_id, site_destination_id)"
        " VALUES (%s,%s,%s,%s,%s,%s)",
        (ex_id, notice_id, code_barres, titre_row[0] if titre_row else '', origine, destination))
    return {
        "en_transit": True,
        "transit_id": cur.lastrowid,
        "site_destination_id": destination,
        "site_origine": site_orig[0] if site_orig else str(origine),
        "site_destination": site_dest[0] if site_dest else str(destination),
    }


def _exiger_lieu_de_retour(conn, ex_id, site_retour) -> Optional[dict]:
    """Rend la règle de retour du document. Hors navette, seul le lieu imposé accepte le retour."""
    cur = conn.cursor()
    cur.execute("SELECT type_doc FROM exemplaires WHERE id=%s", (ex_id,))
    ligne = cur.fetchone()
    cur.close()
    regle = navette.retour_impose(conn, ligne[0] if ligne else None)
    if regle and regle["hors_navette"] and regle["site_id"] != site_retour:
        raise HTTPException(409, f"Ce document ne circule pas par la navette : il se rend à {regle['site_nom']}.")
    return regle


def _lieu_a_annoncer(conn, ex_id) -> Optional[str]:
    """Le guichet annonce au prêt le lieu où ce document devra revenir."""
    cur = conn.cursor()
    cur.execute("SELECT type_doc FROM exemplaires WHERE id=%s", (ex_id,))
    ligne = cur.fetchone()
    cur.close()
    regle = navette.retour_impose(conn, ligne[0] if ligne else None)
    return regle["site_nom"] if regle else None


def _apres_depart(conn, transit: Optional[dict]) -> None:
    """Sans délai de route, le réglage d'arrivée automatique clôt le transit à l'instant."""
    reglages = navette.reglages_arrivee(conn)
    if transit and reglages["automatique"] and reglages["delai_heures"] == 0:
        transit["arrive"] = bool(navette.arrivees_echues(conn))


ACTIONS_RETOUR = {
    "transfert_reservation": "Transfert vers le lieu de retrait de la réservation",
    "transfert": "Transfert vers sa bibliothèque",
    "reservation": "Réservation à mettre de côté ici",
    "rattachement": "Rattaché à cette bibliothèque (fonds flottant)",
    "depot": "Retour au rayon du dépôt",
    "reintegration": "Réintégration au rayon",
}


def action_du_retour(transit, flottant, resa_activee, en_depot=False) -> dict:
    """L'action que le logiciel attribue au document rendu, sans choix de l'agent."""
    if transit and transit.get("pour_reservation"):
        code = "transfert_reservation"
    elif transit:
        code = "transfert"
    elif resa_activee:
        code = "reservation"
    elif flottant:
        code = "rattachement"
    elif en_depot:
        code = "depot"
    else:
        code = "reintegration"
    return {"action": code, "action_libelle": ACTIONS_RETOUR[code]}


def _retour_document_perdu(conn, ex_id, site_id):
    """Un document déclaré perdu revient : il retrouve sa place et la mention disparaît.

    Le prêt qui l'avait déclaré perdu se clôt à la date du jour. L'amende de remplacement,
    si elle existe, reste à l'appréciation de l'agent, qui la lit sur le compte du lecteur.
    """
    cur = conn.cursor()
    cur.execute("SELECT statut, site_id, code_barres, notice_id FROM exemplaires WHERE id=%s", (ex_id,))
    ligne = cur.fetchone()
    if not ligne or ligne[0] != "perdue":
        cur.close()
        return None
    _, site_exemplaire, code_barres, notice_id = ligne
    regle = _exiger_lieu_de_retour(conn, ex_id, site_id)
    if regle:
        site_exemplaire = regle["site_id"]
    cur.execute("SELECT id, usager_id FROM prets WHERE exemplaire_id=%s AND statut='perdu' ORDER BY id DESC LIMIT 1", (ex_id,))
    pret = cur.fetchone()
    if pret:
        cur.execute("UPDATE prets SET statut='rendu', date_retour_effective=CURDATE(), site_retour_id=%s WHERE id=%s", (site_id, pret[0]))
    transit = None
    if site_exemplaire and site_exemplaire != site_id:
        transit = _creer_transit(cur, ex_id, notice_id, code_barres, site_id, site_exemplaire)
    else:
        cur.execute("UPDATE exemplaires SET statut='disponible', site_present_id=NULLIF(%s, site_id) WHERE id=%s", (site_id, ex_id))
    conn.commit()
    _apres_depart(conn, transit)
    cur.execute("SELECT COALESCE(sz.valeur,'[sans titre]'), e.cote FROM exemplaires e LEFT JOIN zones z ON z.notice_id=e.notice_id AND z.code='200' "
                "LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' WHERE e.id=%s", (ex_id,))
    titre, cote = cur.fetchone()
    cur.close()
    resa = notifier_premiere_resa(conn, notice_id, ex_id) if not transit else None
    return {"retrouve": True, "exemplaire_id": ex_id, "notice_id": notice_id, "titre": titre, "cote": cote,
            "code_barres": code_barres, "retard_jours": 0, "usager_nom": "", "transit": transit,
            "resa_activee": resa, **action_du_retour(transit, None, resa),
            "alertes": {"document": "Document déclaré perdu, retrouvé au retour : la mention a été retirée."}}


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/pret", summary="Enregistrer un prêt", description="Associe un exemplaire (par code-barres) à un usager. Vérifie les règles de circulation, quotas, suspensions et retards. Retourne le prêt créé avec la date de retour prévue.")
def faire_pret(body: PretIn, conn=Depends(get_db), user=Depends(get_current_user)):
    perimetre.exiger_site(conn, user, body.site_pret_id)
    cur = conn.cursor()

    # Exemplaire
    ex = _get_exemplaire_by_cb(cur, body.code_barres)
    if not ex:
        cur.close(); raise HTTPException(404, "Code-barres inconnu")
    ex_id, notice_id, statut_ex, pret_possible, cote, localisation, ex_type_doc, titre = ex
    if not pret_possible:
        cur.close(); raise HTTPException(400, "Cet exemplaire n'est pas prêtable")
    if statut_ex == 'reservee':
        # Un exemplaire mis de côté ne sort que pour le lecteur qui l'attend.
        cur.execute(
            "SELECT usager_id FROM reservations WHERE exemplaire_id=%s "
            "AND statut IN ('disponible','en_transit') ORDER BY date_disponible LIMIT 1", (ex_id,))
        attente = cur.fetchone()
        if attente and attente[0] != body.usager_id:
            cur.close(); raise HTTPException(400, "Exemplaire mis de côté pour un autre lecteur")
    elif statut_ex != 'disponible' and not statuts_exemplaire.pretable(cur, statut_ex):
        cur.close(); raise HTTPException(400, f"Exemplaire non disponible (statut: {statut_ex})")

    # Usager
    us = _get_usager(cur, body.usager_id)
    if not us:
        cur.close(); raise HTTPException(404, "Usager introuvable")
    (us_id, nom, prenom, numero, actif, date_exp, solde, quota_pret, duree_mois, duree_pret_jours,
     duree_prolongation_jours, type_usager, site_lecteur, abonnement_id, quota_reseau_abonnement) = us
    if not actif:
        cur.close(); raise HTTPException(400, "Compte usager inactif")
    suspension = check_suspension_active(cur, body.usager_id)
    if suspension:
        cur.close(); raise HTTPException(400, f"Compte suspendu jusqu'au {suspension['date_fin']} — {suspension['motif']}")
    blocage = guichet.motif_blocage(cur, body.usager_id)
    if blocage:
        cur.close(); raise HTTPException(400, blocage)
    # L'échéance se lit dans la bibliothèque du prêt : chaque site garde la sienne.
    motif_echeance = guichet.motif_echeance(cur, body.usager_id, body.site_pret_id)
    if motif_echeance:
        cur.close(); raise HTTPException(400, motif_echeance)

    # Carte du lecteur dans cette bibliothèque : en réseau partiel, elle porte ses droits.
    carte = cartes_lecteur.carte_du_site(cur, body.usager_id, body.site_pret_id)
    motif_carte = cartes_lecteur.motif_de_refus(perimetre.mode_cartes(conn), carte, site_lecteur, body.site_pret_id)
    if motif_carte:
        cur.close(); raise HTTPException(400, motif_carte)
    if carte and carte.get("type_abonnement_id"):
        abonnement_id = carte["type_abonnement_id"]
        quota_pret = carte["quota_pret"]
        quota_reseau_abonnement = carte["quota_reseau"]
        duree_pret_jours = carte["duree_pret_jours"]
        duree_prolongation_jours = carte["duree_prolongation_jours"]

    # Règle de circulation (l'emporte sur l'abonnement quand elle existe)
    section, fonds_id = _collection_exemplaire(cur, ex_id)
    regle = regles_pret.resoudre(cur, body.site_pret_id, ex_type_doc, type_usager,
                                 section=section, fonds_id=fonds_id, type_abonnement_id=abonnement_id)
    if regle:
        if not regle["pret_possible"]:
            cur.close(); raise HTTPException(400, "Ce type de document n'est pas prêtable pour ce type d'usager")
        duree_pret_jours = regle["duree_pret_jours"]
        duree_prolongation_jours = regle["duree_prolongation_jours"]

    # Quotas de la règle, de la bibliothèque et du réseau (hors consultations sur place)
    if not body.sur_place:
        motif_quota = regles_pret.motif_de_refus(
            cur, body.usager_id, body.site_pret_id, regle, quota_pret, quota_reseau_abonnement,
            compte_au_site=bool(carte and carte.get("type_abonnement_id")))
        if motif_quota:
            cur.close(); raise HTTPException(400, motif_quota)

    # Durée. Un document en dépôt prête pour la durée du dépôt, là où il est déposé.
    cur.execute("SELECT depot_site_id, depot_duree_pret_jours, message_circulation, site_id FROM exemplaires WHERE id=%s", (ex_id,))
    depot_site, depot_duree, message_document, site_proprietaire = cur.fetchone()
    if body.duree_jours:
        duree = body.duree_jours
    elif depot_duree and depot_site == body.site_pret_id:
        duree = depot_duree
    else:
        duree = duree_pret_jours

    today = date.today()
    # Le calcul tient compte des trois niveaux de fermeture et du mode déclaré sur
    # chacune : un jour férié isolé s'ajoute à la durée, une fermeture estivale ne
    # s'ajoute pas, et une période à retour fixe impose sa date commune.
    contexte = _contexte_fermetures(body.site_pret_id, conn)
    calcul = fermetures_service.date_de_retour(
        today, duree, fermetures=contexte["fermetures"],
        jours_fermes_hebdo=contexte["jours_fermes_hebdo"],
        site_id=body.site_pret_id, reseau_id=contexte["reseau_id"])
    date_retour = calcul["date"]

    # Créer le prêt. Les codes qui décrivent l'emprunteur sont relevés maintenant :
    # ils resteront lisibles quand le lien vers son compte aura été effacé, et
    # c'est ce qui permet de compter les prêts par population l'année suivante.
    colonnes, marques, valeurs = pret_caracterisation.complement_insert(
        conn, body.usager_id, today)
    cur.execute(
        "INSERT INTO prets (exemplaire_id, usager_id, site_pret_id, date_pret, "
        f"date_retour_prevue, statut, sur_place{colonnes}) "
        f"VALUES (%s,%s,%s,%s,%s,'en_cours',%s{marques})",
        [ex_id, body.usager_id, body.site_pret_id, today, date_retour,
         1 if body.sur_place else 0] + valeurs
    )
    pret_id = cur.lastrowid
    cur.execute("UPDATE exemplaires SET statut='pretee' WHERE id=%s", (ex_id,))
    # Le prêt honore la réservation de ce lecteur sur ce titre, celle de cet exemplaire d'abord.
    cur.execute(
        "UPDATE reservations SET statut='honoree' WHERE usager_id=%s AND notice_id=%s "
        "AND statut IN ('disponible','en_transit','en_attente') "
        "ORDER BY exemplaire_id=%s DESC, date_resa LIMIT 1",
        (body.usager_id, notice_id, ex_id))
    conn.commit()

    # ── Log circulation ──
    site_nom_log = None
    cur_s = conn.cursor()
    cur_s.execute("SELECT nom FROM sites WHERE id=%s", (body.site_pret_id,))
    r = cur_s.fetchone()
    if r:
        site_nom_log = r[0]
    cur_s.close()
    _log_event(conn, ex_id, notice_id, body.code_barres, 'pret',
               usager_id=body.usager_id, usager_nom=f"{prenom} {nom}".strip(),
               site_id=body.site_pret_id, site_nom=site_nom_log,
               details={"date_retour_prevue": str(date_retour), "sur_place": body.sur_place, "pret_id": pret_id})

    cur.execute(PRET_SELECT + " WHERE p.id=%s", (pret_id,))
    row = cur.fetchone()
    cur.close()
    pret_out = _format_pret(row)
    cur_a = conn.cursor(dictionary=True)
    pret_out["alertes"] = {
        "document": message_document,
        "deja_emprunte": guichet.deja_emprunte(cur_a, body.usager_id, notice_id, pret_id),
        "hors_site": pret_out["site_exemplaire_nom"] if site_proprietaire and site_proprietaire != body.site_pret_id else None,
        "retour_impose": _lieu_a_annoncer(conn, ex_id),
    }
    pret_out["statut_exemplaire"] = statuts_exemplaire.completer_statut_affiche(cur_a, [{"id": ex_id, "statut": "pretee"}])[0]["statut_affiche"]
    cur_a.close()
    try:
        from services.rule_engine import emit_event_safe
        emit_event_safe(conn, "pret_cree", pret_out, entity_id=pret_id)
    except Exception:
        pass
    return pret_out


@router.post("/retour", summary="Enregistrer un retour", description="Retour d'un exemplaire par code-barres. Gère le transit inter-sites, le fonds flottant, les amendes de retard, les suspensions automatiques et l'activation des réservations en attente.")
def faire_retour(body: RetourIn, conn=Depends(get_db), user=Depends(get_current_user)):
    perimetre.exiger_site(conn, user, body.site_retour_id)
    cur = conn.cursor(dictionary=True)

    ex = _get_exemplaire_by_cb(cur, body.code_barres)
    if not ex:
        cur.close(); raise HTTPException(404, "Code-barres inconnu")
    ex_id = ex['id'] if isinstance(ex, dict) else ex[0]

    # Si l'exemplaire est déjà en_transit, on réceptionne le transit
    cur2 = conn.cursor(dictionary=True)
    cur2.execute(
        "SELECT id FROM transits WHERE exemplaire_id=%s AND statut='en_cours' LIMIT 1", (ex_id,)
    )
    transit_row = cur2.fetchone()
    cur2.close()
    if transit_row:
        # Déléguer à la réception de transit
        from routers.transit_router import _recevoir_transit
        result = _recevoir_transit(transit_row['id'], body.site_retour_id, conn)
        cur.close()
        return result

    cur2 = conn.cursor()
    cur2.execute(
        "SELECT id, date_retour_prevue FROM prets WHERE exemplaire_id=%s AND statut='en_cours' ORDER BY date_pret DESC LIMIT 1",
        (ex_id,)
    )
    pret = cur2.fetchone()
    cur2.close()
    if not pret:
        # Un document déclaré absent d'un récolement réapparaît au retour : il regagne son statut.
        from services.recolement_absences import lever_absence
        leve = lever_absence(conn, ex_id, "retour")
        retrouve = _retour_document_perdu(conn, ex_id, body.site_retour_id)
        cur.close()
        if retrouve:
            return retrouve
        if leve:
            return {"titre": ex["titre"], "absence_levee": True, "statut_rendu": leve,
                    "alertes": {"document": _alerte_exemplaire(conn, ex_id)}}
        raise HTTPException(400, "Aucun prêt en cours pour cet exemplaire")

    regle_retour = _exiger_lieu_de_retour(conn, ex_id, body.site_retour_id)
    pret_id, date_retour_prevue = pret
    today = date.fromisoformat(body.date_retour) if body.date_retour else date.today()
    # Mode boîte de retour : ajuster au dernier jour d'ouverture
    if body.mode_boite_retour and not body.date_retour:
        today = _dernier_jour_ouverture(body.site_retour_id, today, conn)
    retard = (today - date_retour_prevue).days if date_retour_prevue and today > date_retour_prevue else 0

    # Récupérer le site d'appartenance et le flag flottant de l'exemplaire
    cur3 = conn.cursor()
    cur3.execute("SELECT site_id, notice_id, flottant FROM exemplaires WHERE id=%s", (ex_id,))
    ex_info = cur3.fetchone()
    cur3.close()
    site_exemplaire_id = ex_info[0] if ex_info else None
    notice_id = ex_info[1] if ex_info else None
    is_flottant = bool(ex_info[2]) if ex_info else False

    # Clôturer le prêt + stocker site_retour_id
    cur4 = conn.cursor()
    cur4.execute("UPDATE prets SET statut='rendu', date_retour_effective=%s, site_retour_id=%s WHERE id=%s",
                 (today, body.site_retour_id, pret_id))
    cur4.execute("SELECT usager_id FROM prets WHERE id=%s", (pret_id,))
    uid_row = cur4.fetchone()

    from routers.reservations_router import prochaine_reservation
    resa_suivante = prochaine_reservation(conn, notice_id, ex_id) if notice_id else None
    cur4.execute("SELECT depot_site_id FROM exemplaires WHERE id=%s", (ex_id,))
    depot_ligne = cur4.fetchone()
    site_depot = depot_ligne[0] if depot_ligne else None
    # Le document va là où on l'attend : le site de retrait d'abord, sans repasser par sa
    # bibliothèque ; sinon son lieu de dépôt ; sinon sa bibliothèque d'appartenance.
    # Un lieu de retour imposé passe avant la bibliothèque d'appartenance ; hors navette, le
    # document ne bouge plus et la réservation se retire à ce lieu.
    destination = site_depot or (regle_retour["site_id"] if regle_retour else site_exemplaire_id)
    retrait_deplace = None
    if resa_suivante and regle_retour and regle_retour["hors_navette"]:
        destination = regle_retour["site_id"]
        if resa_suivante["site_id"] != destination:
            cur4.execute("UPDATE reservations SET site_id=%s WHERE id=%s", (destination, resa_suivante["id"]))
            retrait_deplace = regle_retour["site_nom"]
    elif resa_suivante and resa_suivante["site_id"]:
        destination = resa_suivante["site_id"]

    transit = None
    flottant_info = None
    if is_flottant and not resa_suivante and body.site_retour_id != site_exemplaire_id and (not regle_retour or regle_retour["site_id"] == body.site_retour_id):
        # Fonds flottant : rattacher l'exemplaire au site de retour, pas de transit
        cur4.execute("UPDATE exemplaires SET statut='disponible', site_id=%s, site_present_id=NULL WHERE id=%s",
                     (body.site_retour_id, ex_id))
        cur4.execute("SELECT nom FROM sites WHERE id=%s", (body.site_retour_id,))
        nouveau_site_row = cur4.fetchone()
        conn.commit()
        flottant_info = {
            "flottant": True,
            "nouveau_site": nouveau_site_row[0] if nouveau_site_row else str(body.site_retour_id),
        }
    elif destination and body.site_retour_id != destination:
        transit = _creer_transit(cur4, ex_id, notice_id, body.code_barres, body.site_retour_id, destination)
        if resa_suivante:
            cur4.execute("UPDATE reservations SET statut='en_transit', exemplaire_id=%s WHERE id=%s",
                         (ex_id, resa_suivante["id"]))
            transit["pour_reservation"] = resa_suivante["id"]
        conn.commit()
    else:
        cur4.execute("UPDATE exemplaires SET statut=%s, site_present_id=NULLIF(%s, site_id) WHERE id=%s",
                     ("en_depot" if site_depot == body.site_retour_id else "disponible", body.site_retour_id, ex_id))
        conn.commit()

    # Sanctions retard (même si transit)
    sanctions = {}
    if uid_row:
        sanctions = appliquer_retard(cur4, conn, uid_row[0], pret_id, retard)
    cur4.close()

    # Le document rendu sort d'un éventuel dernier rappel et redevient réservable.
    from services.notification_service import clore_dernier_rappel
    clore_dernier_rappel(conn, pret_id)

    # Réservation : le document est sur place, le réservataire suivant est servi.
    resa_activee = None
    if not transit and notice_id:
        resa_activee = notifier_premiere_resa(conn, notice_id, ex_id)

    # ── Log circulation (retour) ──
    usager_id_log = uid_row[0] if uid_row else None
    usager_nom_log = None
    if usager_id_log:
        cur_u = conn.cursor()
        cur_u.execute("SELECT nom, prenom FROM usagers WHERE id=%s", (usager_id_log,))
        u_row = cur_u.fetchone()
        cur_u.close()
        if u_row:
            usager_nom_log = f"{u_row[1]} {u_row[0]}".strip()
    site_retour_nom = None
    cur_sn = conn.cursor()
    cur_sn.execute("SELECT nom FROM sites WHERE id=%s", (body.site_retour_id,))
    sn_row = cur_sn.fetchone()
    cur_sn.close()
    if sn_row:
        site_retour_nom = sn_row[0]
    _log_event(conn, ex_id, notice_id, body.code_barres, 'retour',
               usager_id=usager_id_log, usager_nom=usager_nom_log,
               site_id=body.site_retour_id, site_nom=site_retour_nom,
               details={"retard_jours": retard, "pret_id": pret_id,
                         "date_retour_effective": str(today)})
    if transit:
        _log_event(conn, ex_id, notice_id, body.code_barres, 'transit_depart',
                   usager_id=usager_id_log, usager_nom=usager_nom_log,
                   site_id=body.site_retour_id, site_nom=site_retour_nom,
                   details={"site_destination": transit["site_destination"],
                             "site_destination_id": transit["site_destination_id"]})
    # Après la trace du départ : l'arrivée sans délai de route se journalise à sa suite.
    _apres_depart(conn, transit)

    cur5 = conn.cursor()
    cur5.execute(PRET_SELECT + " WHERE p.id=%s", (pret_id,))
    row = cur5.fetchone()
    cur5.close()
    cur.close()

    result = _format_pret(row)
    result["retard_jours"] = retard
    result["sanctions"] = sanctions
    result["transit"] = transit
    result["flottant"] = flottant_info
    result["resa_activee"] = resa_activee
    result["retrait_deplace"] = retrait_deplace
    result.update(action_du_retour(transit, flottant_info, resa_activee, site_depot == body.site_retour_id and not transit))
    cur_a = conn.cursor(dictionary=True)
    cur_a.execute("SELECT message_circulation FROM exemplaires WHERE id=%s", (ex_id,))
    ligne_doc = cur_a.fetchone()
    result["alertes"] = {
        "document": ligne_doc["message_circulation"] if ligne_doc else None,
        "lecteur": guichet.alertes_lecteur(cur_a, usager_id_log, body.site_retour_id) if usager_id_log else None,
        "hors_site": result["site_exemplaire_nom"] if site_exemplaire_id and site_exemplaire_id != body.site_retour_id else None,
    }
    cur_a.close()
    try:
        from services.rule_engine import emit_event_safe
        emit_event_safe(conn, "pret_retourne", result, entity_id=result.get("id"))
    except Exception:
        pass
    return result


@router.post("/prolonger/{pret_id:int}", summary="Prolonger un prêt", description="Prolonge la durée d'un prêt en cours. Vérifie le nombre maximum de prolongations autorisé par les règles de circulation.")
def prolonger(pret_id: int, body: ProlongIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        "SELECT id, date_retour_prevue, statut, nb_prolongations FROM prets WHERE id=%s",
        (pret_id,)
    )
    pret = cur.fetchone()
    if not pret:
        cur.close(); raise HTTPException(404, "Prêt introuvable")
    perimetre.exiger_site(conn, user, _site_du_pret(cur, pret_id))
    cur.close()
    return prolonger_pret(conn, pret_id, body.duree_jours)


def prolonger_pret(conn, pret_id: int, duree_demandee: Optional[int] = None):
    """Prolonge un prêt selon la règle : le guichet et le portail passent par ici."""
    cur = conn.cursor()
    cur.execute("SELECT id, date_retour_prevue, statut, nb_prolongations FROM prets WHERE id=%s", (pret_id,))
    pret = cur.fetchone()
    if pret[2] != 'en_cours':
        cur.close(); raise HTTPException(400, "Prêt non actif")
    cur.execute("SELECT usager_id FROM prets WHERE id=%s", (pret_id,))
    fermeture = guichet.motif_prolongation_refusee(cur, cur.fetchone()[0])
    if fermeture:
        cur.close(); raise HTTPException(400, fermeture)

    nb_prolongations = pret[3]

    # Résoudre la règle de circulation pour durée + max prolongations
    cur.execute("""SELECT e.type_doc, COALESCE(p.site_pret_id, e.site_id), ta.type_usager,
                          COALESCE(ta.duree_prolongation_jours, 14),
                          e.section, e.fonds_id, p.usager_id
                   FROM prets p
                   JOIN exemplaires e ON e.id = p.exemplaire_id
                   JOIN usagers u ON u.id = p.usager_id
                   LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id
                   WHERE p.id = %s""", (pret_id,))
    ctx = cur.fetchone()
    regle = None
    duree_prolongation = 14
    nb_max = None
    if ctx:
        type_doc, site_id, type_usager, duree_abo, section, fonds_id, usager_id = ctx
        # La prolongation suit la règle retenue au prêt : celle de la bibliothèque qui a prêté,
        # avec l'abonnement de la carte que le lecteur y détient.
        abonnement_id = cartes_lecteur.abonnement_applicable(cur, usager_id, site_id)
        cur.execute("SELECT duree_prolongation_jours FROM types_abonnement WHERE id=%s", (abonnement_id,))
        abonnement = cur.fetchone()
        if abonnement and abonnement[0]:
            duree_abo = abonnement[0]
        regle = regles_pret.resoudre(cur, site_id, type_doc, type_usager, section=section,
                                     fonds_id=fonds_id, type_abonnement_id=abonnement_id)
        duree_prolongation = regle["duree_prolongation_jours"] if regle else duree_abo
        nb_max = regle["nb_prolongations_max"] if regle else None

    # Vérifier le plafond si défini
    if nb_max is not None and nb_prolongations >= nb_max:
        cur.close()
        raise HTTPException(400, f"Nombre maximum de prolongations atteint ({nb_max})")

    if duree_demandee:
        duree_prolongation = duree_demandee

    base = pret[1] if pret[1] else date.today()
    nouvelle_date = base + timedelta(days=duree_prolongation)
    # Si la nouvelle date tombe un jour fermé, avancer au prochain jour d'ouverture
    site_prolongation = ctx[1] if ctx else 1
    nouvelle_date = _prochain_jour_ouverture(site_prolongation, nouvelle_date, conn)
    cur.execute(
        "UPDATE prets SET date_retour_prevue=%s, nb_prolongations=nb_prolongations+1 WHERE id=%s",
        (nouvelle_date, pret_id)
    )
    conn.commit()

    # ── Log circulation (prolongation) ──
    cur.execute("""SELECT p.exemplaire_id, e.notice_id, e.code_barres, p.usager_id,
                          u.nom, u.prenom, p.site_pret_id, s.nom AS site_nom
                   FROM prets p
                   JOIN exemplaires e ON e.id = p.exemplaire_id
                   JOIN usagers u ON u.id = p.usager_id
                   LEFT JOIN sites s ON s.id = p.site_pret_id
                   WHERE p.id = %s""", (pret_id,))
    log_ctx = cur.fetchone()
    if log_ctx:
        _log_event(conn, log_ctx[0], log_ctx[1], log_ctx[2], 'prolongation',
                   usager_id=log_ctx[3], usager_nom=f"{log_ctx[5]} {log_ctx[4]}".strip(),
                   site_id=log_ctx[6], site_nom=log_ctx[7],
                   details={"ancienne_date": str(base), "nouvelle_date": str(nouvelle_date), "pret_id": pret_id})

    cur.execute(PRET_SELECT + " WHERE p.id=%s", (pret_id,))
    row = cur.fetchone()
    cur.close()
    result = _format_pret(row)
    result["nb_prolongations_max"] = nb_max
    return result


@router.get("/prets", summary="Rechercher des prêts", description="Liste paginée des prêts avec filtres : statut, usager, site, dates, recherche textuelle. Tri configurable.")
def liste_prets(
    statut: Optional[str] = Query(None),
    retard_only: bool = False,
    search: str = "",
    q: str = "",
    usager_id: Optional[int] = Query(None),
    site_id: Optional[int] = Query(None),
    date_pret_from: Optional[str] = Query(None),
    date_pret_to: Optional[str] = Query(None),
    date_retour_from: Optional[str] = Query(None),
    date_retour_to: Optional[str] = Query(None),
    sort: Optional[str] = Query(None),
    sens: str = Query("asc", pattern="^(asc|desc)$"),
    limit: int = Query(50, le=500),
    offset: int = Query(0),
    conn=Depends(get_db),
    user=Depends(get_current_user),
):
    cur = conn.cursor()
    where: list[str] = []
    params: list = []
    # Quand les lecteurs ne se voient pas d'une bibliothèque à l'autre, leurs prêts non plus.
    sites_visibles = perimetre.sites_usagers(conn, user)
    if sites_visibles is not None:
        filtre_site, valeurs_site = perimetre.clause_usagers(sites_visibles)
        where.append(filtre_site)
        params += valeurs_site

    # Backward compatibility: default statut = en_cours if nothing specified
    if statut:
        if statut == "retard":
            where.append("p.statut = 'en_cours'")
            retard_only = True
        else:
            where.append("p.statut = %s")
            params.append(statut)
    elif not search and not q and not usager_id:
        where.append("p.statut = 'en_cours'")

    # Text search (support both 'search' and legacy 'q')
    txt = search or q
    if txt:
        where.append("(u.nom LIKE %s OR u.prenom LIKE %s OR u.numero LIKE %s OR e.code_barres LIKE %s OR sz.valeur LIKE %s)")
        like = f"%{txt}%"
        params += [like, like, like, like, like]

    if usager_id:
        where.append("p.usager_id = %s"); params.append(usager_id)
    if site_id:
        where.append("(p.site_pret_id = %s OR e.site_id = %s)"); params += [site_id, site_id]
    if retard_only:
        today = date.today()
        where.append("p.statut = 'en_cours' AND p.date_retour_prevue < %s")
        params.append(today)
    if date_pret_from:
        where.append("p.date_pret >= %s"); params.append(date_pret_from)
    if date_pret_to:
        where.append("p.date_pret <= %s"); params.append(date_pret_to)
    if date_retour_from:
        where.append("p.date_retour_prevue >= %s"); params.append(date_retour_from)
    if date_retour_to:
        where.append("p.date_retour_prevue <= %s"); params.append(date_retour_to)

    # Count total
    count_sql = "SELECT COUNT(*) FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id JOIN usagers u ON u.id=p.usager_id LEFT JOIN zones z ON z.notice_id=e.notice_id AND z.code='200' LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'"
    if where:
        count_sql += " WHERE " + " AND ".join(where)
    cur.execute(count_sql, params)
    total = cur.fetchone()[0]

    # Sort
    order_map = {
        "date_pret": "p.date_pret",
        "date_retour_prevue": "p.date_retour_prevue",
        "usager": "u.nom, u.prenom",
        "titre": "sz.valeur",
    }
    # Le sens vient d'une liste fermée, il ne peut donc pas être injecté dans le SQL.
    # Il s'applique à chaque colonne du classement, sans quoi un tri composé ne
    # serait renversé que sur sa dernière colonne.
    colonnes = order_map.get(sort or "", "p.date_retour_prevue")
    suffixe = " DESC" if sens == "desc" else " ASC"
    order = ", ".join(c.strip() + suffixe for c in colonnes.split(","))

    sql = PRET_SELECT
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {order} LIMIT %s OFFSET %s"
    params += [limit, offset]
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()

    return {"items": [_format_pret(r) for r in rows], "total": total}


class ReportEnMasseIn(BaseModel):
    date_debut: str = Field(..., description="Début de la période d'échéances visée, AAAA-MM-JJ")
    date_fin: str = Field(..., description="Fin de la période visée, AAAA-MM-JJ")
    nouvelle_date: str = Field(..., description="Date de retour appliquée, AAAA-MM-JJ")
    site_id: Optional[int] = Field(None, description="Restreint le report à un site")
    simuler: bool = Field(True, description="Compte les prêts sans les modifier")


@router.post("/reporter-retours")
def reporter_les_retours(body: ReportEnMasseIn, conn=Depends(get_db),
                         user=Depends(get_current_user)):
    """Reporte en masse les dates de retour échéant dans une période.

    C'est l'opération qu'appelle une fermeture imprévue, jour de grève ou dégât des
    eaux. Elle s'exécute d'abord en simulation, qui compte les prêts concernés sans
    rien modifier : un report qui s'applique sans compte préalable ne se vérifie
    qu'après coup, quand les lecteurs ont déjà reçu leurs messages.
    """
    from services import fermetures as fermetures_service

    debut = date.fromisoformat(body.date_debut)
    fin = date.fromisoformat(body.date_fin)
    nouvelle = date.fromisoformat(body.nouvelle_date)
    if fin < debut:
        raise HTTPException(400, "La période est inversée.")

    cur = conn.cursor(dictionary=True)
    conditions = ["p.statut = 'en_cours'", "p.date_retour_prevue BETWEEN %s AND %s"]
    valeurs = [debut, fin]
    # Sans site demandé, un agent limité ne reporte que les prêts de ses bibliothèques.
    sites = perimetre.sites_du_compte(conn, user)
    if body.site_id:
        perimetre.exiger_site(conn, user, body.site_id, sites)
        conditions.append("p.site_pret_id = %s")
        valeurs.append(body.site_id)
    elif sites is not None:
        filtre, complement = perimetre.clause(sites, "p.site_pret_id")
        conditions.append(filtre)
        valeurs.extend(complement)
    cur.execute("SELECT p.id, p.usager_id, p.date_retour_prevue FROM prets p WHERE "
                + " AND ".join(conditions), valeurs)
    prets = cur.fetchall()
    cur.close()

    touches = fermetures_service.prets_a_reporter(prets, debut, fin, nouvelle)
    if body.simuler:
        return {"simulation": True, "prets_concernes": len(touches),
                "lecteurs_concernes": len({t["usager_id"] for t in touches}),
                "nouvelle_date": nouvelle.isoformat()}

    if touches:
        cur = conn.cursor()
        cur.executemany("UPDATE prets SET date_retour_prevue = %s WHERE id = %s",
                        [(nouvelle, t["id"]) for t in touches])
        conn.commit()
        cur.close()
    return {"simulation": False, "prets_reportes": len(touches),
            "lecteurs_concernes": len({t["usager_id"] for t in touches}),
            "nouvelle_date": nouvelle.isoformat()}


@router.post("/prolonger/lot")
def prolonger_lot(body: ProlongerLotIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Prolonger plusieurs prêts jusqu'à une date donnée."""
    target = date.fromisoformat(body.nouvelle_date)
    sites = perimetre.sites_du_compte(conn, user)
    cur = conn.cursor()
    results = []
    for pid in body.pret_ids:
        try:
            cur.execute(
                "SELECT id, statut, date_retour_prevue, site_pret_id FROM prets WHERE id=%s",
                (pid,)
            )
            pret = cur.fetchone()
            if not pret:
                results.append({"pret_id": pid, "ok": False, "error": "Prêt introuvable"})
                continue
            if pret[1] != 'en_cours':
                results.append({"pret_id": pid, "ok": False, "error": "Prêt non actif"})
                continue
            site_du_pret = _site_du_pret(cur, pid)
            if sites is not None and site_du_pret not in sites:
                results.append({"pret_id": pid, "ok": False, "error": "Ce prêt relève d'une autre bibliothèque"})
                continue
            cur.execute("SELECT usager_id FROM prets WHERE id=%s", (pid,))
            fermeture = guichet.motif_prolongation_refusee(cur, cur.fetchone()[0])
            if fermeture:
                results.append({"pret_id": pid, "ok": False, "error": fermeture})
                continue
            # Adjust target to next open day for the site
            site_id = pret[3] or 1
            adj_date = _prochain_jour_ouverture(site_id, target, conn)
            cur.execute(
                "UPDATE prets SET date_retour_prevue=%s, nb_prolongations=nb_prolongations+1 WHERE id=%s",
                (adj_date, pid)
            )
            conn.commit()
            results.append({"pret_id": pid, "ok": True, "nouvelle_date": str(adj_date)})
        except Exception as e:
            results.append({"pret_id": pid, "ok": False, "error": str(e)})
    cur.close()
    return {"results": results}


@router.get("/prets/usager/{usager_id}")
def prets_usager(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(PRET_SELECT + " WHERE p.usager_id=%s ORDER BY p.date_pret DESC LIMIT 50", (usager_id,))
    rows = cur.fetchall()
    cur.close()
    return [_format_pret(r) for r in rows]


@router.get("/prets/exemplaire/{exemplaire_id}")
def prets_exemplaire(exemplaire_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    # L'historique nomme les emprunteurs : il suit la visibilité des lecteurs du réseau.
    filtre, valeurs = perimetre.clause_usagers(perimetre.sites_usagers(conn, user))
    cur = conn.cursor()
    cur.execute(PRET_SELECT + f" WHERE p.exemplaire_id=%s AND {filtre} ORDER BY p.date_pret DESC LIMIT 20",
                [exemplaire_id] + valeurs)
    rows = cur.fetchall()
    cur.close()
    return [_format_pret(r) for r in rows]


@router.get("/stats")
def stats_circulation(conn=Depends(get_db), user=Depends(get_current_user)):
    # Un agent limité lit les chiffres de ses bibliothèques, comme sur le tableau de bord.
    filtre, sites = perimetre.clause(perimetre.sites_du_compte(conn, user), "site_pret_id")
    cur = conn.cursor()
    today = date.today()

    cur.execute(f"SELECT COUNT(*) FROM prets WHERE statut='en_cours' AND {filtre}", sites)
    en_cours = cur.fetchone()[0]

    cur.execute(f"SELECT COUNT(*) FROM prets WHERE DATE(date_pret)=%s AND {filtre}", [today] + sites)
    prets_aujourd_hui = cur.fetchone()[0]

    cur.execute(f"SELECT COUNT(*) FROM prets WHERE DATE(date_retour_effective)=%s AND {filtre}", [today] + sites)
    retours_aujourd_hui = cur.fetchone()[0]

    cur.execute(f"SELECT COUNT(*) FROM prets WHERE statut='en_cours' AND date_retour_prevue < %s AND {filtre}",
                [today] + sites)
    retards = cur.fetchone()[0]

    cur.close()
    return {
        "en_cours": en_cours,
        "prets_aujourd_hui": prets_aujourd_hui,
        "retours_aujourd_hui": retours_aujourd_hui,
        "retards": retards,
    }


# ── Catalogage rapide ─────────────────────────────────────────────────────────

class CatalogageRapideIn(BaseModel):
    code_barres: str
    titre: str
    type_doc: str = "monographie"
    cote: Optional[str] = None

@router.post("/catalogage-rapide", status_code=201)
def catalogage_rapide(body: CatalogageRapideIn, conn=Depends(get_db), _=Depends(get_current_user)):
    """Crée une notice minimale + un exemplaire en une seule action (depuis l'écran de prêt)."""
    cur = conn.cursor()
    # Vérifier que le code-barres n'existe pas déjà
    cur.execute("SELECT id FROM exemplaires WHERE code_barres=%s", (body.code_barres,))
    if cur.fetchone():
        cur.close()
        raise HTTPException(400, f"Le code-barres '{body.code_barres}' existe déjà")

    # Créer la notice
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s, 'en_cours')", (body.type_doc,))
    notice_id = cur.lastrowid

    # Ajouter la zone 200$a (titre)
    cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s, '200', ' ', ' ', 0)", (notice_id,))
    zone_id = cur.lastrowid
    cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s, 'a', %s, 0)", (zone_id, body.titre))

    # Créer l'exemplaire
    cur.execute(
        "INSERT INTO exemplaires (notice_id, code_barres, cote, statut, date_acquisition) VALUES (%s, %s, %s, 'disponible', CURDATE())",
        (notice_id, body.code_barres, body.cote)
    )
    exemplaire_id = cur.lastrowid
    conn.commit()

    # Indexer dans Meilisearch
    try:
        import search_sync
        cur2 = conn.cursor(dictionary=True)
        cur2.execute("SELECT id, type_doc, statut FROM notices WHERE id=%s", (notice_id,))
        n = cur2.fetchone()
        cur2.execute("SELECT id, code, ind1, ind2, position FROM zones WHERE notice_id=%s", (notice_id,))
        zrows = cur2.fetchall()
        nf = {"id": n["id"], "type_doc": n["type_doc"], "statut": n["statut"], "zones": []}
        for zr in zrows:
            cur2.execute("SELECT code, valeur, position FROM sous_zones WHERE zone_id=%s", (zr["id"],))
            nf["zones"].append({**zr, "sous_zones": cur2.fetchall()})
        search_sync.index_notice(nf, [])
        cur2.close()
    except Exception:
        pass

    cur.close()
    return {"notice_id": notice_id, "exemplaire_id": exemplaire_id, "code_barres": body.code_barres}


# ── Retour réclamé ────────────────────────────────────────────────────────────

@router.post("/prets/{pret_id}/reclamer_retour")
def reclamer_retour(pret_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id, statut FROM prets WHERE id=%s", (pret_id,))
    pret = cur.fetchone()
    if not pret:
        cur.close(); raise HTTPException(404, "Prêt introuvable")
    if pret[1] != "en_cours":
        cur.close(); raise HTTPException(400, "Prêt non actif")
    cur.execute("UPDATE prets SET retour_reclame=1 WHERE id=%s", (pret_id,))
    conn.commit()
    cur.execute(PRET_SELECT + " WHERE p.id=%s", (pret_id,))
    row = cur.fetchone()
    cur.close()
    return _format_pret(row)


class ResolutionIn(BaseModel):
    action: str  # "retrouve" ou "perdu"

@router.post("/prets/{pret_id}/resoudre_reclamation")
def resoudre_reclamation(pret_id: int, body: ResolutionIn, conn=Depends(get_db), _=Depends(get_current_user)):
    if body.action not in ("retrouve", "perdu"):
        raise HTTPException(400, "Action invalide — 'retrouve' ou 'perdu'")
    cur = conn.cursor()
    cur.execute("SELECT id, exemplaire_id, statut FROM prets WHERE id=%s", (pret_id,))
    pret = cur.fetchone()
    if not pret:
        cur.close(); raise HTTPException(404, "Prêt introuvable")
    _, ex_id, statut = pret
    if statut != "en_cours":
        cur.close(); raise HTTPException(400, "Prêt non actif")

    today = date.today()
    if body.action == "retrouve":
        cur.execute("UPDATE prets SET statut='rendu', date_retour_effective=%s, retour_reclame=0 WHERE id=%s", (today, pret_id))
        cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s", (ex_id,))
    else:
        cur.execute("UPDATE prets SET statut='perdu', retour_reclame=0 WHERE id=%s", (pret_id,))
        cur.execute("UPDATE exemplaires SET statut='perdue' WHERE id=%s", (ex_id,))
    conn.commit()
    cur.close()
    return {"ok": True, "action": body.action}


# ── Signalement perdu ─────────────────────────────────────────────────────────

class PerduIn(BaseModel):
    montant_remplacement: Optional[float] = None  # None ou 0 = pas de facturation

@router.post("/prets/{pret_id}/marquer_perdu")
def marquer_perdu(pret_id: int, body: PerduIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id, exemplaire_id, usager_id, statut FROM prets WHERE id=%s", (pret_id,))
    pret = cur.fetchone()
    if not pret:
        cur.close(); raise HTTPException(404, "Prêt introuvable")
    _, ex_id, usager_id, statut = pret
    if statut != "en_cours":
        cur.close(); raise HTTPException(400, "Prêt non actif")

    cur.execute("UPDATE prets SET statut='perdu', retour_reclame=0 WHERE id=%s", (pret_id,))
    cur.execute("UPDATE exemplaires SET statut='perdue' WHERE id=%s", (ex_id,))

    amende = None
    if body.montant_remplacement and body.montant_remplacement > 0:
        montant = round(body.montant_remplacement, 2)
        cur.execute(
            "INSERT INTO amendes (usager_id, pret_id, jours_retard, montant, statut, note) "
            "VALUES (%s,%s,0,%s,'en_cours','Remplacement exemplaire perdu')",
            (usager_id, pret_id, montant)
        )
        cur.execute(
            "UPDATE usagers SET solde_portefeuille = solde_portefeuille - %s WHERE id=%s",
            (montant, usager_id)
        )
        amende = {"montant": montant}

    conn.commit()

    # ── Log circulation (perte) ──
    cur.execute("""SELECT e.notice_id, e.code_barres, u.nom, u.prenom, p.site_pret_id, s.nom AS site_nom
                   FROM prets p
                   JOIN exemplaires e ON e.id = p.exemplaire_id
                   JOIN usagers u ON u.id = p.usager_id
                   LEFT JOIN sites s ON s.id = p.site_pret_id
                   WHERE p.id = %s""", (pret_id,))
    log_ctx = cur.fetchone()
    if log_ctx:
        _log_event(conn, ex_id, log_ctx[0], log_ctx[1], 'perte',
                   usager_id=usager_id, usager_nom=f"{log_ctx[3]} {log_ctx[2]}".strip(),
                   site_id=log_ctx[4], site_nom=log_ctx[5],
                   details={"pret_id": pret_id, "montant_remplacement": body.montant_remplacement})

    cur.close()
    return {"ok": True, "amende": amende}


# -- Note sur pret ------------------------------------------------------------

class NoteIn(BaseModel):
    note: Optional[str] = None

@router.patch("/prets/{pret_id}/note")
def update_note(pret_id: int, body: NoteIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM prets WHERE id=%s", (pret_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Pret introuvable")
    cur.execute("UPDATE prets SET note=%s WHERE id=%s", (body.note or None, pret_id))
    conn.commit()
    cur.close()
    return {"ok": True}


# -- Pret par lot -------------------------------------------------------------

class PretLotIn(BaseModel):
    codes_barres: list[str]
    usager_id: int
    site_pret_id: int = 1
    sur_place: bool = False

@router.post("/pret/lot")
def pret_par_lot(body: PretLotIn, conn=Depends(get_db), user=Depends(get_current_user)):
    results = []
    for cb in body.codes_barres:
        cb = cb.strip()
        if not cb:
            continue
        try:
            p = PretIn(code_barres=cb, usager_id=body.usager_id,
                       site_pret_id=body.site_pret_id, sur_place=body.sur_place)
            r = faire_pret(p, conn, user)
            results.append({"code_barres": cb, "ok": True, "titre": r["titre"], "date_retour_prevue": r["date_retour_prevue"]})
        except HTTPException as e:
            results.append({"code_barres": cb, "ok": False, "erreur": e.detail})
        except Exception as e:
            results.append({"code_barres": cb, "ok": False, "erreur": str(e)})
    return results


# -- Retour par lot -----------------------------------------------------------

class RetourLotIn(BaseModel):
    codes_barres: list[str]
    site_retour_id: int = 1

@router.post("/retour/lot")
def retour_par_lot(body: RetourLotIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Retour en masse depuis une liste de codes-barres."""
    results = []
    for cb in body.codes_barres:
        cb = cb.strip()
        if not cb:
            continue
        try:
            r_in = RetourIn(code_barres=cb, site_retour_id=body.site_retour_id)
            r = faire_retour(r_in, conn, user)
            entry = {"code_barres": cb, "ok": True, "titre": r.get("titre", ""),
                     "retard_jours": r.get("retard_jours", 0)}
            if r.get("sanctions"):
                entry["sanctions"] = r["sanctions"]
            if r.get("transit"):
                entry["transit"] = r["transit"]
            results.append(entry)
        except HTTPException as e:
            results.append({"code_barres": cb, "ok": False, "erreur": e.detail})
        except Exception as e:
            results.append({"code_barres": cb, "ok": False, "erreur": str(e)})
    return results


# -- Prêt par panier ---------------------------------------------------------

class PretPanierIn(BaseModel):
    panier_id: int
    usager_id: int
    site_pret_id: int = 1
    sur_place: bool = False

@router.post("/pret/panier")
def pret_panier(body: PretPanierIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Prêt en masse : tous les exemplaires d'un panier à un usager."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s", (body.panier_id,))
    panier = cur.fetchone()
    if not panier:
        cur.close(); raise HTTPException(404, "Panier introuvable")
    if panier["type_entite"] != "exemplaire":
        cur.close(); raise HTTPException(400, "Ce panier ne contient pas d'exemplaires")

    cur.execute(
        """SELECT e.code_barres
           FROM panier_items pi JOIN exemplaires e ON e.id = pi.item_id
           WHERE pi.panier_id = %s""",
        (body.panier_id,)
    )
    rows = cur.fetchall()
    cur.close()

    if not rows:
        raise HTTPException(400, "Panier vide")

    codes = [r["code_barres"] for r in rows if r["code_barres"]]
    lot = PretLotIn(codes_barres=codes, usager_id=body.usager_id,
                    site_pret_id=body.site_pret_id, sur_place=body.sur_place)
    return pret_par_lot(lot, conn, user)


# -- Retour par panier -------------------------------------------------------

class RetourPanierIn(BaseModel):
    panier_id: int
    site_retour_id: int = 1

@router.post("/retour/panier")
def retour_panier(body: RetourPanierIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Retour en masse : tous les exemplaires d'un panier."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s", (body.panier_id,))
    panier = cur.fetchone()
    if not panier:
        cur.close(); raise HTTPException(404, "Panier introuvable")
    if panier["type_entite"] != "exemplaire":
        cur.close(); raise HTTPException(400, "Ce panier ne contient pas d'exemplaires")

    cur.execute(
        """SELECT e.code_barres
           FROM panier_items pi JOIN exemplaires e ON e.id = pi.item_id
           WHERE pi.panier_id = %s""",
        (body.panier_id,)
    )
    rows = cur.fetchall()
    cur.close()

    if not rows:
        raise HTTPException(400, "Panier vide")

    codes = [r["code_barres"] for r in rows if r["code_barres"]]
    lot = RetourLotIn(codes_barres=codes, site_retour_id=body.site_retour_id)
    return retour_par_lot(lot, conn, user)


# ── Prêt de secours (replay offline) ────────────────────────────────────────

class PretSecoursIn(BaseModel):
    numero_usager: str        # code-barres carte usager
    code_barres_item: str     # code-barres exemplaire
    date_pret: Optional[str] = None  # YYYY-MM-DD, None = aujourd'hui
    site_pret_id: int = 1

@router.post("/pret-secours")
def pret_secours(body: PretSecoursIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """
    Replay d'un prêt de secours enregistré hors-ligne.
    Résout l'usager par numéro de carte, crée le prêt avec la date d'origine.
    Passe outre les règles de gestion (quota, suspension, expiration)
    car le prêt a déjà été effectué physiquement.
    """
    perimetre.exiger_site(conn, user, body.site_pret_id)
    cur = conn.cursor()

    # Trouver l'usager par numéro de carte
    cur.execute(f"SELECT u.id FROM usagers u WHERE {cartes_lecteur.condition_numero('u')}",
                (body.numero_usager,) * 3)
    usager_row = cur.fetchone()
    if not usager_row:
        cur.close()
        raise HTTPException(400, f"Usager inconnu (carte {body.numero_usager})")
    usager_id = usager_row[0]

    # Trouver l'exemplaire
    ex = _get_exemplaire_by_cb(cur, body.code_barres_item)
    if not ex:
        cur.close()
        raise HTTPException(400, f"Exemplaire inconnu (code-barres {body.code_barres_item})")

    ex_id = ex[0]
    statut_ex = ex[2]

    # Si l'exemplaire est déjà prêté, c'est un conflit
    if statut_ex == 'pretee':
        cur.close()
        raise HTTPException(409, "Exemplaire déjà prêté à un autre lecteur")

    # Date du prêt (celle de l'enregistrement hors ligne) et durée de la règle applicable.
    date_pret_val = body.date_pret or str(date.today())
    duree = guichet.duree_de_secours(cur, usager_id, ex_id, body.site_pret_id)
    date_retour = guichet.retour_prevu_secours(date.fromisoformat(date_pret_val), duree)

    # Créer le prêt, avec la caractérisation de l'emprunteur relevée à la date de
    # la transaction hors ligne et non à celle de la synchronisation.
    colonnes, marques, valeurs = pret_caracterisation.complement_insert(
        conn, usager_id, date_pret_val)
    cur.execute(
        "INSERT INTO prets "
        "(exemplaire_id, usager_id, date_pret, date_retour_prevue, statut, "
        f"site_pret_id, nb_prolongations, secours{colonnes}) "
        f"VALUES (%s, %s, %s, %s, 'en_cours', %s, 0, 1{marques})",
        [ex_id, usager_id, date_pret_val, str(date_retour), body.site_pret_id] + valeurs
    )
    cur.execute("UPDATE exemplaires SET statut='pretee' WHERE id=%s", (ex_id,))
    conn.commit()
    cur.close()

    return {
        "ok": True,
        "usager_id": usager_id,
        "exemplaire_id": ex_id,
        "date_pret": date_pret_val,
        "date_retour_prevue": str(date_retour),
        "duree_jours": duree,
    }


class OperationSecoursIn(BaseModel):
    type: str = "pret"            # pret ou retour
    numero_usager: Optional[str] = None
    code_barres: str
    horodatage: Optional[str] = None
    ref: Optional[str] = None     # identifiant local, rendu tel quel


class RejeuSecoursIn(BaseModel):
    site_id: int = 1
    operations: list[OperationSecoursIn]


@router.post("/secours/rejeu", summary="Restituer les opérations du mode de secours",
             description="Rejoue dans l'ordre chronologique les prêts et les retours saisis pendant une panne, "
                         "à leur date d'origine, et conserve un rapport consultable et imprimable.")
def rejeu_secours(body: RejeuSecoursIn, conn=Depends(get_db), user=Depends(get_current_user)):
    perimetre.exiger_site(conn, user, body.site_id)
    resultats = []
    for op in sorted(body.operations, key=lambda o: o.horodatage or ""):
        jour = (op.horodatage or str(date.today()))[:10]
        ligne = {"ref": op.ref, "type": op.type, "numero_usager": op.numero_usager,
                 "code_barres": op.code_barres, "horodatage": op.horodatage}
        try:
            if op.type == "retour":
                r = faire_retour(RetourIn(code_barres=op.code_barres, site_retour_id=body.site_id, date_retour=jour), conn, user)
                ligne.update(ok=True, titre=r.get("titre"), detail="Retour enregistré" + (f", retard de {r['retard_jours']} j" if r.get("retard_jours") else ""))
            else:
                r = pret_secours(PretSecoursIn(numero_usager=op.numero_usager or "", code_barres_item=op.code_barres,
                                               date_pret=jour, site_pret_id=body.site_id), conn, user)
                ligne.update(ok=True, detail=f"Prêt enregistré, retour prévu le {r['date_retour_prevue']}")
        except HTTPException as e:
            conn.rollback()
            ligne.update(ok=False, detail=str(e.detail))
        except Exception as e:
            conn.rollback()
            ligne.update(ok=False, detail=f"Erreur : {e}")
        resultats.append(ligne)
    reussies = sum(1 for r in resultats if r["ok"])
    cur = conn.cursor()
    cur.execute("INSERT INTO secours_rapports (site_id, agent_login, nb_operations, nb_reussies, nb_conflits, detail) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (body.site_id, user.get("login", ""), len(resultats), reussies, len(resultats) - reussies,
                 _json.dumps(resultats, ensure_ascii=False)))
    rapport = cur.lastrowid
    conn.commit()
    cur.close()
    return {"rapport_id": rapport, "reussies": reussies, "conflits": len(resultats) - reussies, "operations": resultats}


@router.get("/secours/rapports", summary="Rapports de mode de secours")
def rapports_secours(conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "r.site_id", avec_nul=True)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT r.id, r.site_id, s.nom AS site_nom, r.agent_login, r.created_at, r.nb_operations, r.nb_reussies, r.nb_conflits "
                f"FROM secours_rapports r LEFT JOIN sites s ON s.id=r.site_id WHERE {filtre} ORDER BY r.id DESC LIMIT 50", valeurs)
    lignes = [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in cur.fetchall()]
    cur.close()
    return lignes


def _rapport_secours(conn, user, rapport_id):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT r.*, s.nom AS site_nom FROM secours_rapports r LEFT JOIN sites s ON s.id=r.site_id WHERE r.id=%s", (rapport_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Rapport introuvable")
    if ligne["site_id"]:
        perimetre.exiger_site(conn, user, ligne["site_id"])
    ligne["detail"] = _json.loads(ligne["detail"] or "[]")
    ligne["created_at"] = str(ligne["created_at"])
    return ligne


@router.get("/secours/rapports/{rapport_id}", summary="Détail d'un rapport de mode de secours")
def rapport_secours(rapport_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    return _rapport_secours(conn, user, rapport_id)


@router.get("/secours/rapports/{rapport_id}/pdf", summary="Rapport de mode de secours en PDF")
def rapport_secours_pdf(rapport_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    from fastapi.responses import Response
    from fpdf import FPDF
    from services.notification_service import _latin1
    r = _rapport_secours(conn, user, rapport_id)
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, _latin1(f"Rapport du mode de secours n° {r['id']}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, _latin1(f"{r.get('site_nom') or ''}, {r['created_at']}, agent {r.get('agent_login') or ''}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, _latin1(f"{r['nb_operations']} opérations : {r['nb_reussies']} restituées, {r['nb_conflits']} en conflit"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "", 9)
    for op in r["detail"]:
        texte = (f"{op.get('horodatage') or ''}  {'Retour' if op.get('type') == 'retour' else 'Prêt'}  "
                 f"{op.get('code_barres')}  {op.get('numero_usager') or ''}  : {op.get('detail')}")
        pdf.multi_cell(0, 5, _latin1(texte), new_x="LMARGIN", new_y="NEXT")
    return Response(content=bytes(pdf.output()), media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename=rapport_secours_{rapport_id}.pdf"})


# ── Anonymisation RGPD ──────────────────────────────────────────────────────

from auth import require_admin_general

admin_circulation_router = APIRouter(prefix="/api/admin", tags=["admin-circulation"])


@admin_circulation_router.post("/anonymiser-circulation")
def anonymiser_circulation(conn=Depends(get_db), _=Depends(require_admin_general)):
    """Retire du journal de circulation le nom des emprunteurs, passé la rétention.

    Même traitement que celui de nuit, déclenché à la main. La durée retenue est
    celle du paramètre `retention_journal_mois`. L'opération est définitive : le
    lien vers le compte est effacé et le nom remplacé par une mention.
    """
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='retention_journal_mois'")
    ligne = cur.fetchone()
    mois = int(ligne[0]) if ligne and str(ligne[0]).strip().isdigit() else 3
    cur.execute(
        "UPDATE circulation_log SET usager_id = NULL, usager_nom = '[anonymise]', anonymise = 1 "
        "WHERE created_at < DATE_SUB(NOW(), INTERVAL %s MONTH) AND anonymise = 0",
        (mois,)
    )
    anonymized = cur.rowcount
    conn.commit()
    cur.close()
    return {"anonymized": anonymized, "retention_mois": mois}
