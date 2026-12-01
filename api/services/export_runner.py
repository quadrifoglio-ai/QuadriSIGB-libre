"""
Exécution des exports programmés.

Rejoue un modèle d'export enregistré pour produire un fichier et l'envoyer par
courriel en pièce jointe. Réutilise le moteur d'export unifié (export_router),
dans le format choisi au moment où le modèle a été enregistré : CSV, tableur ou
XML. Le destinataire d'un envoi automatique reçoit ainsi le même fichier que
s'il avait lancé l'export à la main.
"""
import json
from datetime import datetime

from routers.export_router import (_query_unified, _build_csv, _build_xlsx, _build_xml,
                                   FIELDS_NOTICES, FIELDS_EXEMPLAIRES_UNIFIED)
from services.formats_export import TYPE_MIME_XLSX
from services.notification_service import send_email


def _charger_modele(cur, modele_id: int):
    cur.execute("SELECT nom, fields, format, filters FROM modeles_export WHERE id=%s", (modele_id,))
    r = cur.fetchone()
    if not r:
        return None
    nom, fields_raw, fmt, filters_raw = r
    fields = json.loads(fields_raw or "[]")
    if isinstance(fields, dict):
        notice_fields = fields.get("notice_fields", [])
        exemplaire_fields = fields.get("exemplaire_fields", [])
    else:
        notice_fields, exemplaire_fields = list(fields), []
    filters = json.loads(filters_raw or "{}")
    return {"nom": nom, "notice_fields": notice_fields,
            "exemplaire_fields": exemplaire_fields, "format": fmt, "filters": filters}


# Extension et type de contenu par format enregistré dans le modèle.
_FORMATS = {
    "csv":  ("csv",  "text/csv"),
    "xlsx": ("xlsx", TYPE_MIME_XLSX),
    "xml":  ("xml",  "application/xml"),
}


def construire_fichier(conn, modele_id: int):
    """Retourne (filename, bytes, type_mime, nb_lignes) pour le modèle donné.

    Un modèle enregistré en PDF donne un tableau imprimable, qui n'a pas de sens
    en pièce jointe d'un envoi automatique : ce cas retombe sur le CSV, format
    tabulaire de référence.
    """
    cur = conn.cursor()
    mod = _charger_modele(cur, modele_id)
    cur.close()
    if not mod:
        raise ValueError("Modèle d'export introuvable")
    if not mod["notice_fields"] and not mod["exemplaire_fields"]:
        raise ValueError("Le modèle ne contient aucun champ")
    rows = _query_unified(conn, mod["notice_fields"], mod["exemplaire_fields"],
                          mod["filters"], None, None)
    all_fields = mod["notice_fields"] + mod["exemplaire_fields"]
    definitions = FIELDS_NOTICES + FIELDS_EXEMPLAIRES_UNIFIED

    format_demande = (mod.get("format") or "csv").lower()
    if format_demande not in _FORMATS:
        format_demande = "csv"
    if format_demande == "xlsx":
        data = _build_xlsx(rows, all_fields, definitions, "Export programmé")
    elif format_demande == "xml":
        data = _build_xml(rows, all_fields, definitions, "notices_exemplaires")
    else:
        data = _build_csv(rows, all_fields, definitions)

    extension, type_mime = _FORMATS[format_demande]
    stamp = datetime.now().strftime("%Y%m%d")
    safe = "".join(c if c.isalnum() else "_" for c in (mod["nom"] or "export"))[:40]
    return (f"{safe}_{stamp}.{extension}", data, type_mime, len(rows))


def construire_csv(conn, modele_id: int):
    """Compatibilité : même sortie que `construire_fichier`, sans le type MIME."""
    fname, data, _mime, nb = construire_fichier(conn, modele_id)
    return (fname, data, nb)


def executer_export(conn, prog: dict):
    """Construit et envoie un export programmé. prog : dict de exports_programmes.
    Retourne (ok: bool, message: str)."""
    try:
        fname, data, type_mime, nb = construire_fichier(conn, prog["modele_id"])
    except Exception as e:
        return False, str(e)[:500]
    corps = (f"Bonjour,\n\nVeuillez trouver ci-joint l'export automatique « {prog['nom']} » "
             f"({nb} ligne(s)), généré le {datetime.now().strftime('%d/%m/%Y')}.\n")
    erreur = send_email(prog["email"], f"Export automatique : {prog['nom']}", corps,
                        attachments=[(fname, data, type_mime)])
    if erreur:
        return False, erreur[:500]
    return True, f"{nb} ligne(s) envoyée(s) à {prog['email']}"
