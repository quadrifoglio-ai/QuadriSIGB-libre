"""
Exporteurs : Notice interne → UNIMARC ISO 2709 / MARC21 / MarcXML / Dublin Core
"""
import io
from typing import Optional
import pymarc
import xml.etree.ElementTree as ET


# ── Exemplaires (table relationnelle) → zones d'exemplaire pour l'export ──────
# Réversibilité / interop : une notice exportée porte son fonds.
# UNIMARC : zone locale 995 ; MARC21 : 852 (localisation, cote, code-barres).
_STATUT_LABEL = {
    "disponible": "Disponible", "pretee": "Prêté", "reservee": "Réservé",
    "perdue": "Perdu", "desherbee": "Désherbé", "en_traitement": "En traitement",
}


# Données de l'exemplaire et sous-zone de 995 qui les porte. La Recommandation 995 définit
# l'origine ($a), le dépositaire ($c), le code-barres ($f), la cote ($k), la catégorie de
# circulation ($o), le type ($r) et la note ($u) ; elle ne prévoit ni prix, ni budget, ni
# statut, ni nouveauté, ni visibilité : ces données occupent des sous-zones locales que
# l'administrateur peut déplacer ou vider dans les réglages du catalogue.
CHAMPS_995 = {
    "fournisseur": ("a", "Fournisseur"),
    "proprietaire": ("b", "Propriétaire"),
    "bibliotheque": ("c", "Bibliothèque de rattachement"),
    "section": ("d", "Secteur"),
    "localisation": ("e", "Localisation"),
    "code_barres": ("f", "Code-barres"),
    "cote": ("k", "Cote"),
    "circulation": ("o", "Catégorie de circulation : p prêtable, c consultation sur place"),
    "type_doc": ("r", "Type de document"),
    "note": ("u", "Note"),
    "prix": ("v", "Prix"),
    "budget": ("w", "Ligne budgétaire"),
    "statut": ("x", "Statut"),
    "nouveaute": ("y", "Nouveauté"),
    "visibilite": ("z", "Visibilité au portail"),
}

SQL_EXEMPLAIRES_995 = (
    "SELECT e.code_barres, e.cote, e.localisation, e.section, e.type_doc, e.statut, e.note, e.prix, e.nouveaute, "
    "e.pret_possible, e.origine_acquisition AS proprietaire, s.nom AS bibliotheque, f.nom AS fournisseur, "
    "v.nom AS budget, es.libelle AS statut_libelle, es.visible_portail "
    "FROM exemplaires e LEFT JOIN sites s ON s.id=e.site_id LEFT JOIN acq_fournisseurs f ON f.id=e.fournisseur_id "
    "LEFT JOIN poldoc_enveloppes v ON v.id=e.enveloppe_id "
    "LEFT JOIN exemplaire_statuts es ON es.famille='statut' AND es.code=e.statut "
    "WHERE e.notice_id=%s ORDER BY e.id")


def charger_exemplaires_995(conn, notices: list) -> None:
    """Pose sur chaque notice ses exemplaires et la correspondance réglée, pour la 995 et la 852."""
    import json
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='export_995_correspondance'")
    ligne = cur.fetchone()
    try:
        reglage = json.loads(ligne["valeur"]) if ligne and ligne["valeur"] else {}
    except ValueError:
        reglage = {}
    for n in notices:
        cur.execute(SQL_EXEMPLAIRES_995, (n["id"],))
        n["exemplaires"] = cur.fetchall()
        n["correspondance_995"] = reglage
    cur.close()


def _valeurs_995(e: dict) -> dict:
    prix = e.get("prix")
    return {
        **{c: e.get(c) for c in ("fournisseur", "proprietaire", "bibliotheque", "section", "localisation",
                                 "code_barres", "cote", "type_doc", "note", "budget")},
        "circulation": ("p" if e.get("pret_possible") else "c") if e.get("pret_possible") is not None else None,
        "prix": f"{float(prix):.2f}" if prix is not None else None,
        "statut": (e.get("statut_libelle") or _STATUT_LABEL.get(e["statut"], str(e["statut"]))) if e.get("statut") else None,
        "nouveaute": "oui" if e.get("nouveaute") else None,
        "visibilite": ("public" if e.get("visible_portail") else "masque") if e.get("visible_portail") is not None else None,
    }


def _exemplaires_to_995(exemplaires, correspondance: Optional[dict] = None) -> list:
    table = {champ: defaut[0] for champ, defaut in CHAMPS_995.items()}
    table.update({k: v for k, v in (correspondance or {}).items() if k in table})
    fields = []
    for e in exemplaires or []:
        valeurs = _valeurs_995(e)
        couples = [(table[c], valeurs.get(c)) for c in CHAMPS_995 if table[c] and valeurs.get(c) not in (None, "")]
        subs = [pymarc.Subfield(code, str(valeur)) for code, valeur in sorted(couples, key=lambda x: x[0])]
        if subs:
            fields.append(pymarc.Field(tag="995", indicators=[" ", " "], subfields=subs))
    return fields


def _exemplaires_to_852(exemplaires) -> list:
    fields = []
    for e in exemplaires or []:
        subs = []
        loc = " / ".join(x for x in (e.get("localisation"), e.get("section")) if x)
        if loc:                  subs.append(pymarc.Subfield("b", loc))
        if e.get("cote"):        subs.append(pymarc.Subfield("h", str(e["cote"])))
        if e.get("code_barres"): subs.append(pymarc.Subfield("p", str(e["code_barres"])))
        if subs:
            fields.append(pymarc.Field(tag="852", indicators=[" ", " "], subfields=subs))
    return fields


# ── Notice interne → pymarc.Record (UNIMARC) ─────────────────────────────────

def notice_to_unimarc_record(notice: dict) -> pymarc.Record:
    record = pymarc.Record(force_utf8=True)
    for z in sorted(notice.get("zones", []), key=lambda x: x.get("position", 0)):
        tag = z["code"]
        if not z.get("sous_zones"):
            continue
        if tag in ("001", "003", "005"):
            data = z["sous_zones"][0]["valeur"] if z["sous_zones"] else ""
            record.add_field(pymarc.Field(tag=tag, data=data))
        else:
            subs = []
            for sz in sorted(z.get("sous_zones", []), key=lambda x: x.get("position", 0)):
                if sz["valeur"]:
                    subs.append(pymarc.Subfield(sz["code"], sz["valeur"]))
            if subs:
                field = pymarc.Field(
                    tag=tag,
                    indicators=[z.get("ind1", " "), z.get("ind2", " ")],
                    subfields=subs,
                )
                record.add_field(field)
    for f in _exemplaires_to_995(notice.get("exemplaires"), notice.get("correspondance_995")):
        record.add_field(f)
    return record


# Mapping inverse UNIMARC → MARC21 (sous-zones)
_UNI_TO_M21_TAG = {
    "010": "020", "011": "022", "101": "041", "102": "044",
    "200": "245", "205": "250", "210": "264", "215": "300",
    "225": "490", "300": "500", "320": "504", "327": "505",
    "330": "520", "333": "521", "606": "650", "607": "651",
    "600": "600", "601": "610", "700": "100", "701": "700",
    "710": "110", "711": "710", "856": "856",
}
_UNI_SZ_TO_M21 = {
    ("010", "a"): ("020", "a"), ("011", "a"): ("022", "a"),
    ("101", "a"): ("041", "a"), ("102", "a"): ("044", "a"),
    ("200", "a"): ("245", "a"), ("200", "e"): ("245", "b"),
    ("200", "f"): ("245", "c"), ("200", "h"): ("245", "n"),
    ("205", "a"): ("250", "a"),
    ("210", "a"): ("264", "a"), ("210", "c"): ("264", "b"),
    ("210", "d"): ("264", "c"),
    ("215", "a"): ("300", "a"), ("215", "b"): ("300", "b"),
    ("215", "d"): ("300", "c"),
    ("225", "a"): ("490", "a"), ("225", "v"): ("490", "v"),
    ("300", "a"): ("500", "a"),
    ("330", "a"): ("520", "a"), ("333", "a"): ("521", "a"),
    ("606", "a"): ("650", "a"), ("606", "x"): ("650", "x"),
    ("607", "a"): ("651", "a"),
    ("700", "a"): ("100", "a"), ("700", "b"): ("100", "b"),
    ("700", "f"): ("100", "d"),
    ("701", "a"): ("700", "a"), ("701", "b"): ("700", "b"),
    ("710", "a"): ("110", "a"), ("711", "a"): ("700", "a"),
    ("856", "u"): ("856", "u"), ("856", "z"): ("856", "z"),
}


def notice_to_marc21_record(notice: dict) -> pymarc.Record:
    record = pymarc.Record(force_utf8=True)
    for z in sorted(notice.get("zones", []), key=lambda x: x.get("position", 0)):
        tag = z["code"]
        subs = []
        for sz in sorted(z.get("sous_zones", []), key=lambda x: x.get("position", 0)):
            mapping = _UNI_SZ_TO_M21.get((tag, sz["code"]))
            if mapping and sz["valeur"]:
                subs.append(pymarc.Subfield(mapping[1], sz["valeur"]))
        if subs:
            m21_tag = _UNI_TO_M21_TAG.get(tag, tag)
            try:
                field = pymarc.Field(
                    tag=m21_tag,
                    indicators=[z.get("ind1", " "), z.get("ind2", " ")],
                    subfields=subs,
                )
                record.add_field(field)
            except Exception:
                pass
    for f in _exemplaires_to_852(notice.get("exemplaires")):
        record.add_field(f)
    return record


# ── Sérialiseurs ─────────────────────────────────────────────────────────────

def notices_to_unimarc_iso(notices: list[dict]) -> bytes:
    # as_marc() par notice : évite la fermeture du flux par MARCWriter.close() (pymarc 5).
    return b"".join(notice_to_unimarc_record(n).as_marc() for n in notices)


def notices_to_marc21_iso(notices: list[dict]) -> bytes:
    return b"".join(notice_to_marc21_record(n).as_marc() for n in notices)


def notices_to_marcxml(notices: list[dict], flavor: str = "unimarc") -> bytes:
    from pymarc import marcxml
    NS = "http://www.loc.gov/MARC21/slim"
    ET.register_namespace("", NS)
    coll = ET.Element(f"{{{NS}}}collection")
    for n in notices:
        rec = notice_to_marc21_record(n) if flavor == "marc21" else notice_to_unimarc_record(n)
        coll.append(marcxml.record_to_xml_node(rec))
    return ET.tostring(coll, encoding="utf-8")


def notices_to_dublincore(notices: list[dict]) -> bytes:
    DC  = "http://purl.org/dc/elements/1.1/"
    OAI = "http://www.openarchives.org/OAI/2.0/dc/"
    ET.register_namespace("dc", DC)
    ET.register_namespace("oai_dc", OAI)

    root = ET.Element(f"{{{OAI}}}dc")

    def _get_sz(zones_by_code, code, szcode):
        for z in zones_by_code.get(code, []):
            for sz in z.get("sous_zones", []):
                if sz["code"] == szcode and sz["valeur"]:
                    return sz["valeur"]
        return None

    def _get_all_sz(zones_by_code, code, szcode):
        vals = []
        for z in zones_by_code.get(code, []):
            for sz in z.get("sous_zones", []):
                if sz["code"] == szcode and sz["valeur"]:
                    vals.append(sz["valeur"])
        return vals

    for notice in notices:
        rec = ET.SubElement(root, f"{{{OAI}}}Record")
        zbc: dict[str, list] = {}
        for z in notice.get("zones", []):
            zbc.setdefault(z["code"], []).append(z)

        for val in (_get_sz(zbc, "200", "a"),):
            if val: ET.SubElement(rec, f"{{{DC}}}title").text = val

        for val in _get_all_sz(zbc, "700", "a") + _get_all_sz(zbc, "701", "a"):
            if val: ET.SubElement(rec, f"{{{DC}}}creator").text = val

        for val in _get_all_sz(zbc, "606", "a") + _get_all_sz(zbc, "607", "a"):
            if val: ET.SubElement(rec, f"{{{DC}}}subject").text = val

        for val in (_get_sz(zbc, "330", "a"),):
            if val: ET.SubElement(rec, f"{{{DC}}}description").text = val

        for val in (_get_sz(zbc, "210", "c"),):
            if val: ET.SubElement(rec, f"{{{DC}}}publisher").text = val

        for val in (_get_sz(zbc, "210", "d"),):
            if val: ET.SubElement(rec, f"{{{DC}}}date").text = val

        ET.SubElement(rec, f"{{{DC}}}type").text = notice.get("type_doc", "monographie")

        for val in (_get_sz(zbc, "215", "a"),):
            if val: ET.SubElement(rec, f"{{{DC}}}format").text = val

        for val in (_get_sz(zbc, "101", "a"),):
            if val: ET.SubElement(rec, f"{{{DC}}}language").text = val

        for isbn in _get_all_sz(zbc, "010", "a"):
            ET.SubElement(rec, f"{{{DC}}}identifier").text = f"ISBN:{isbn}"

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode", xml_declaration=True).encode("utf-8")
