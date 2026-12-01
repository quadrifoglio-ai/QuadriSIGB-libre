"""
Encodage de la réponse Present via la pile ASN.1 de PyZ3950 (vendorisée).

Le codec maison (apdu.py) encode correctement Init et Search, mais ratait
l'emballage EXTERNAL/NamePlusRecord de la réponse Present (yaz refusait).
On réutilise ici l'encodeur de référence de PyZ3950 — interopérable avec yaz
par construction — uniquement pour cette réponse. PyZ3950 est figé dans
./vendor (modules client ccl/zoom retirés) : aucune dépendance réseau ni
impact sur le reste du produit.
"""
import os
import sys

_VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

from PyZ3950 import z3950, asn1  # noqa: E402


def encode_present_response(reference_id, records, next_pos, dbname=""):
    """records = liste de (oid_syntaxe:list[int], octets:bytes).
    Renvoie l'APDU presentResponse encodé (bytes), accepté par yaz."""
    named = []
    for oid_list, data in records:
        ext = asn1.EXTERNAL()
        ext.direct_reference = asn1.OidVal(list(oid_list))
        # MARC ISO 2709 (binaire), MARCXML et SUTRS : transmis en octets bruts.
        ext.encoding = ("octet-aligned", bytes(data))
        npr = z3950.NamePlusRecord()
        npr.name = dbname or ""
        npr.record = ("retrievalRecord", ext)
        named.append(npr)

    presp = z3950.PresentResponse()
    presp.numberOfRecordsReturned = len(named)
    presp.nextResultSetPosition = next_pos
    presp.presentStatus = 0  # success
    presp.records = ("responseRecords", named)
    if reference_id is not None:
        presp.referenceId = reference_id if isinstance(reference_id, bytes) else bytes(reference_id)

    return bytes(asn1.encode(z3950.APDU, ("presentResponse", presp)))
