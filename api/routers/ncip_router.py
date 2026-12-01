"""
Module NCIP (NISO Circulation Interchange Protocol, ANSI/NISO Z39.83) — serveur.

NCIP est requête/réponse HTTP/XML (contrairement à SIP2 qui est un protocole à
socket TCP persistant, servi par le conteneur `sip2/`). On l'implémente donc
comme un router FastAPI : un point d'entrée unique POST /api/ncip reçoit un
NCIPMessage XML, on le route vers le handler du message, et on réutilise la
logique métier de circulation/réservations existante (aucune duplication).

Messages pris en charge (cœur automate + partage de ressources) :
  LookupUser, LookupItem, CheckOutItem, CheckInItem, RenewItem,
  RequestItem, CancelRequestItem.
Tout autre message reçoit une réponse Problem (Unsupported Service).

Sécurité : le XML entrant est parsé via defusedxml (anti-XXE/entity-expansion).
Authentification : Bearer ou clé X-API-Key (get_current_user). Le service est
de plus gardé par le paramètre global `ncip_actif`.
"""
from fastapi import APIRouter, Request, Response, Depends, HTTPException
import xml.etree.ElementTree as ET
from defusedxml.ElementTree import fromstring as safe_fromstring
from datetime import date

from db import get_db
from auth import get_current_user
from routers.circulation import (
    faire_pret, faire_retour, prolonger,
    PretIn, RetourIn, ProlongIn, _get_exemplaire_by_cb,
)
from routers.reservations_router import creer_resa, annuler_resa, ResaIn

router = APIRouter(prefix="/api/ncip", tags=["ncip"])

NCIP_NS = "http://www.niso.org/2008/ncip"
NCIP_VERSION = "http://www.niso.org/schemas/ncip/v2_0/ncip_v2_0.xsd"
ET.register_namespace("", NCIP_NS)


# ─────────────────────────────────────────────────────────────────────────────
#  Helpers XML (purs, testables sans base de données)
# ─────────────────────────────────────────────────────────────────────────────
def _q(tag: str) -> str:
    """Nom qualifié dans l'espace de noms NCIP."""
    return f"{{{NCIP_NS}}}{tag}"


def _el(parent, tag: str, text=None):
    """Crée un sous-élément NCIP (texte optionnel)."""
    e = ET.SubElement(parent, _q(tag))
    if text is not None:
        e.text = str(text)
    return e


def _localname(tag: str) -> str:
    """Nom local d'une balise (sans espace de noms)."""
    return tag.rsplit("}", 1)[-1]


def _find(elem, *path):
    """Descend par noms locaux, en ignorant l'espace de noms. None si absent."""
    cur = elem
    for name in path:
        nxt = None
        for child in list(cur):
            if _localname(child.tag) == name:
                nxt = child
                break
        if nxt is None:
            return None
        cur = nxt
    return cur


def _text(elem, *path):
    node = _find(elem, *path)
    return node.text.strip() if (node is not None and node.text) else None


def _message_root(message_elem) -> ET.Element:
    root = ET.Element(_q("NCIPMessage"), {"version": NCIP_VERSION})
    root.append(message_elem)
    return root


def _serialize(root: ET.Element) -> bytes:
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8")


def _problem(service: str, problem_type: str, detail: str = None, value: str = None) -> ET.Element:
    """Construit une réponse <ServiceResponse><Problem>…"""
    resp = ET.Element(_q(f"{service}Response"))
    prob = _el(resp, "Problem")
    _el(prob, "ProblemType", problem_type)
    if detail:
        _el(prob, "ProblemDetail", detail)
    if value:
        _el(prob, "ProblemValue", value)
    return resp


def _user_id_el(parent, value: str):
    uid = _el(parent, "UserId")
    _el(uid, "UserIdentifierValue", value)
    return uid


def _item_id_el(parent, value: str):
    iid = _el(parent, "ItemId")
    _el(iid, "ItemIdentifierValue", value)
    return iid


# Statut interne exemplaire → CirculationStatus NCIP (Z39.83 scheme)
_CIRC_STATUS = {
    "disponible": "Available On Shelf",
    "pretee": "On Loan",
    "prete": "On Loan",
    "reservee": "Available For Pickup",
    "transit": "In Transit Between Library Locations",
    "en_traitement": "In Process",
    "perdu": "Lost",
    "pilon": "Withdrawn",
    "retire": "Withdrawn",
}


# ─────────────────────────────────────────────────────────────────────────────
#  Résolution des identifiants
# ─────────────────────────────────────────────────────────────────────────────
def _resolve_usager(cur, carte: str):
    """UserIdentifierValue (n° de carte) → ligne usager, ou None."""
    cur.execute(
        "SELECT id, numero, nom, prenom, actif, date_expiration, "
        "COALESCE(solde_portefeuille, 0) "
        "FROM usagers WHERE numero=%s OR id IN (SELECT uc.usager_id FROM usager_cartes uc "
        "WHERE uc.actif=1 AND (uc.numero=%s OR uc.numero_ancien=%s))",
        (carte, carte, carte),
    )
    return cur.fetchone()


def _pret_actif_id(cur, code_barres: str):
    """Prêt en cours pour un code-barres d'exemplaire → id, ou None."""
    cur.execute(
        "SELECT p.id FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
        "WHERE e.code_barres=%s AND p.statut='en_cours' "
        "ORDER BY p.date_pret DESC LIMIT 1",
        (code_barres,),
    )
    row = cur.fetchone()
    return row[0] if row else None


def _resa_active_id(cur, usager_id: int, notice_id: int):
    cur.execute(
        "SELECT id FROM reservations WHERE usager_id=%s AND notice_id=%s "
        "AND statut IN ('en_attente','disponible') ORDER BY id DESC LIMIT 1",
        (usager_id, notice_id),
    )
    row = cur.fetchone()
    return row[0] if row else None


# ─────────────────────────────────────────────────────────────────────────────
#  Handlers de message
# ─────────────────────────────────────────────────────────────────────────────
def h_lookup_user(msg, conn) -> ET.Element:
    carte = _text(msg, "UserId", "UserIdentifierValue")
    cur = conn.cursor()
    resp = ET.Element(_q("LookupUserResponse"))
    if not carte:
        cur.close()
        return _problem("LookupUser", "Needed Data Missing", "UserIdentifierValue manquant")
    us = _resolve_usager(cur, carte)
    if not us:
        cur.close()
        return _problem("LookupUser", "Unknown User", "Usager introuvable", carte)
    us_id, numero, nom, prenom, actif, date_exp, solde = us
    _user_id_el(resp, numero)

    # Comptes
    cur.execute("SELECT COUNT(*) FROM prets WHERE usager_id=%s AND statut='en_cours'", (us_id,))
    nb_prets = cur.fetchone()[0]
    cur.execute(
        "SELECT COUNT(*) FROM reservations WHERE usager_id=%s AND statut IN ('en_attente','disponible')",
        (us_id,),
    )
    nb_resas = cur.fetchone()[0]
    cur.close()

    # Blocages
    if not actif:
        bt = _el(resp, "BlockOrTrap")
        _el(bt, "BlockOrTrapType", "Block Check Out")
    elif date_exp and date_exp < date.today():
        bt = _el(resp, "BlockOrTrap")
        _el(bt, "BlockOrTrapType", "Block Check Out")

    opt = _el(resp, "UserOptionalFields")
    name_info = _el(opt, "NameInformation")
    pers = _el(name_info, "PersonalNameInformation")
    struct = _el(pers, "StructuredPersonalUserName")
    _el(struct, "GivenName", prenom or "")
    _el(struct, "Surname", nom or "")
    _el(opt, "UserPrivilege")  # placeholder vide (extensible)
    if solde and float(solde) != 0:
        acct = _el(opt, "UserFiscalAccount")
        bal = _el(acct, "AccountBalance")
        _el(bal, "CurrencyCode", "EUR")
        _el(bal, "MonetaryValue", int(round(float(solde) * 100)))  # centimes
    _el(opt, "LoanedItemsCount", nb_prets)
    _el(opt, "RequestedItemsCount", nb_resas)
    return resp


def h_lookup_item(msg, conn) -> ET.Element:
    code = _text(msg, "ItemId", "ItemIdentifierValue")
    cur = conn.cursor()
    if not code:
        cur.close()
        return _problem("LookupItem", "Needed Data Missing", "ItemIdentifierValue manquant")
    ex = _get_exemplaire_by_cb(cur, code)
    cur.close()
    if not ex:
        return _problem("LookupItem", "Unknown Item", "Code-barres inconnu", code)
    # _get_exemplaire_by_cb → (id, notice_id, statut, pret_possible, cote, localisation, type_doc, titre)
    statut = ex[2]
    titre = ex[7]
    resp = ET.Element(_q("LookupItemResponse"))
    _item_id_el(resp, code)
    opt = _el(resp, "ItemOptionalFields")
    bib = _el(opt, "BibliographicDescription")
    _el(bib, "Title", titre or "")
    _el(opt, "CirculationStatus", _CIRC_STATUS.get(statut, "Other"))
    return resp


def h_check_out_item(msg, conn) -> ET.Element:
    carte = _text(msg, "UserId", "UserIdentifierValue")
    code = _text(msg, "ItemId", "ItemIdentifierValue")
    if not carte or not code:
        return _problem("CheckOutItem", "Needed Data Missing", "UserId et ItemId requis")
    cur = conn.cursor()
    us = _resolve_usager(cur, carte)
    cur.close()
    if not us:
        return _problem("CheckOutItem", "Unknown User", "Usager introuvable", carte)
    try:
        pret = faire_pret(PretIn(code_barres=code, usager_id=us[0]), conn, None)
    except HTTPException as e:
        return _problem("CheckOutItem", "Check Out Not Allowed", str(e.detail), code)
    resp = ET.Element(_q("CheckOutItemResponse"))
    _item_id_el(resp, code)
    _user_id_el(resp, us[1])
    if pret.get("date_retour_prevue"):
        _el(resp, "DateDue", f"{pret['date_retour_prevue']}T23:59:59")
    return resp


def h_check_in_item(msg, conn) -> ET.Element:
    code = _text(msg, "ItemId", "ItemIdentifierValue")
    if not code:
        return _problem("CheckInItem", "Needed Data Missing", "ItemId requis")
    try:
        result = faire_retour(RetourIn(code_barres=code), conn, None)
    except HTTPException as e:
        return _problem("CheckInItem", "Check In Item Not Possible", str(e.detail), code)
    resp = ET.Element(_q("CheckInItemResponse"))
    _item_id_el(resp, code)
    transit = result.get("transit") if isinstance(result, dict) else None
    if transit and transit.get("en_transit"):
        routing = _el(resp, "RoutingInformation")
        dest = _el(routing, "DestinationLocation")
        _el(dest, "LocationNameInstance")
        _el(_find(routing, "DestinationLocation"), "LocationNameValue",
            str(transit.get("site_destination", "")))
    return resp


def h_renew_item(msg, conn) -> ET.Element:
    code = _text(msg, "ItemId", "ItemIdentifierValue")
    if not code:
        return _problem("RenewItem", "Needed Data Missing", "ItemId requis")
    cur = conn.cursor()
    pret_id = _pret_actif_id(cur, code)
    cur.close()
    if not pret_id:
        return _problem("RenewItem", "Unknown Item", "Aucun prêt en cours pour ce code-barres", code)
    try:
        result = prolonger(pret_id, ProlongIn(), conn, None)
    except HTTPException as e:
        return _problem("RenewItem", "Renewal Not Allowed", str(e.detail), code)
    resp = ET.Element(_q("RenewItemResponse"))
    _item_id_el(resp, code)
    if result.get("date_retour_prevue"):
        _el(resp, "DateDue", f"{result['date_retour_prevue']}T23:59:59")
    return resp


def h_request_item(msg, conn) -> ET.Element:
    carte = _text(msg, "UserId", "UserIdentifierValue")
    code = _text(msg, "ItemId", "ItemIdentifierValue")
    if not carte or not code:
        return _problem("RequestItem", "Needed Data Missing", "UserId et ItemId requis")
    cur = conn.cursor()
    us = _resolve_usager(cur, carte)
    if not us:
        cur.close()
        return _problem("RequestItem", "Unknown User", "Usager introuvable", carte)
    ex = _get_exemplaire_by_cb(cur, code)
    cur.close()
    if not ex:
        return _problem("RequestItem", "Unknown Item", "Code-barres inconnu", code)
    notice_id = ex[1]
    try:
        resa = creer_resa(ResaIn(notice_id=notice_id, usager_id=us[0]), conn, None)
    except HTTPException as e:
        return _problem("RequestItem", "Request Not Allowed", str(e.detail), code)
    resp = ET.Element(_q("RequestItemResponse"))
    rid = _el(resp, "RequestId")
    _el(rid, "RequestIdentifierValue", resa.get("id"))
    _item_id_el(resp, code)
    _user_id_el(resp, us[1])
    return resp


def h_cancel_request_item(msg, conn) -> ET.Element:
    carte = _text(msg, "UserId", "UserIdentifierValue")
    code = _text(msg, "ItemId", "ItemIdentifierValue")
    if not carte or not code:
        return _problem("CancelRequestItem", "Needed Data Missing", "UserId et ItemId requis")
    cur = conn.cursor()
    us = _resolve_usager(cur, carte)
    if not us:
        cur.close()
        return _problem("CancelRequestItem", "Unknown User", "Usager introuvable", carte)
    ex = _get_exemplaire_by_cb(cur, code)
    if not ex:
        cur.close()
        return _problem("CancelRequestItem", "Unknown Item", "Code-barres inconnu", code)
    resa_id = _resa_active_id(cur, us[0], ex[1])
    cur.close()
    if not resa_id:
        return _problem("CancelRequestItem", "Unknown Request", "Aucune réservation active", code)
    try:
        annuler_resa(resa_id, conn, None)
    except HTTPException as e:
        return _problem("CancelRequestItem", "Cancel Request Item Not Possible", str(e.detail), code)
    resp = ET.Element(_q("CancelRequestItemResponse"))
    _item_id_el(resp, code)
    _user_id_el(resp, us[1])
    return resp


_HANDLERS = {
    "LookupUser": h_lookup_user,
    "LookupItem": h_lookup_item,
    "CheckOutItem": h_check_out_item,
    "CheckInItem": h_check_in_item,
    "RenewItem": h_renew_item,
    "RequestItem": h_request_item,
    "CancelRequestItem": h_cancel_request_item,
}


def dispatch(xml_bytes: bytes, conn) -> bytes:
    """Parse un NCIPMessage et renvoie le NCIPMessage de réponse (bytes)."""
    try:
        root = safe_fromstring(xml_bytes)
    except Exception:
        resp = _problem("Generic", "Invalid Message Syntax", "XML invalide")
        return _serialize(_message_root(resp))
    if _localname(root.tag) != "NCIPMessage":
        resp = _problem("Generic", "Invalid Message Syntax", "Racine NCIPMessage attendue")
        return _serialize(_message_root(resp))
    children = list(root)
    if not children:
        resp = _problem("Generic", "Needed Data Missing", "Aucun message")
        return _serialize(_message_root(resp))
    msg = children[0]
    name = _localname(msg.tag)
    handler = _HANDLERS.get(name)
    if handler is None:
        resp = _problem(name or "Generic", "Unsupported Service",
                        f"Message NCIP non pris en charge : {name}")
        return _serialize(_message_root(resp))
    resp = handler(msg, conn)
    return _serialize(_message_root(resp))


# ─────────────────────────────────────────────────────────────────────────────
#  Endpoint
# ─────────────────────────────────────────────────────────────────────────────
def _ncip_actif(conn) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='ncip_actif'")
    row = cur.fetchone()
    cur.close()
    return bool(row and row[0] == "1")


@router.post(
    "",
    summary="Point d'entrée NCIP (Z39.83)",
    description="Reçoit un NCIPMessage XML et retourne le NCIPMessage de réponse. "
                "Messages : LookupUser, LookupItem, CheckOutItem, CheckInItem, "
                "RenewItem, RequestItem, CancelRequestItem.",
)
async def ncip_endpoint(request: Request, conn=Depends(get_db), _=Depends(get_current_user)):
    if not _ncip_actif(conn):
        raise HTTPException(403, "Service NCIP désactivé (paramètre ncip_actif)")
    body = await request.body()
    xml_out = dispatch(body, conn)
    return Response(content=xml_out, media_type="application/xml")
