"""
Adaptateurs source Sierra : exports CSV usagers / prêts / périodiques.

Les exemplaires sont repris depuis la zone 945 des notices (cf. sierra_iso2709) ;
ces trois exports CSV complètent la reprise. Les colonnes sont repérées par
sous-chaîne du libellé d'en-tête normalisé (robuste aux variantes d'encodage des
en-têtes Sierra, ex. « Notice n̊(Lecteur) »).
"""
from __future__ import annotations
import csv
import io
import unicodedata

from ..pivot import UsagerPivot, PretPivot, PeriodiquePivot


def _decode(data: bytes) -> str:
    for enc in ("utf-8", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper()
    return "".join(c for c in s if c.isalnum())


def _rows(data: bytes):
    rdr = csv.reader(io.StringIO(_decode(data)))
    header = next(rdr, [])
    return [_norm(h) for h in header], rdr


def _col(norm, *subs) -> int:
    """Index de la 1re colonne dont le libellé normalisé contient TOUTES les sous-chaînes."""
    for i, h in enumerate(norm):
        if all(_norm(s) in h for s in subs):
            return i
    return -1


def _val(row, i):
    v = row[i].strip() if 0 <= i < len(row) else ""
    return v or None


def read_usagers(data: bytes) -> list[UsagerPivot]:
    """Export usagers Sierra. NB : échantillon pseudonymisé (ni nom, ni adresse,
    ni e-mail) — on reprend identifiants, type, dates et solde."""
    norm, rdr = _rows(data)
    c_src = _col(norm, "RECORD", "LECTEUR")
    c_bar = _col(norm, "BARCODE")
    c_typ = _col(norm, "PTYPE")
    c_naissance = _col(norm, "BIRTH")
    c_inscr = _col(norm, "CREATED")
    c_exp = _col(norm, "EXPDATE")
    c_solde = _col(norm, "MONEYOWED")
    out = []
    for row in rdr:
        src = _val(row, c_src)
        if not src:
            continue
        out.append(UsagerPivot(
            source_id=src,
            type_lecteur=_val(row, c_typ),
            champs_locaux={
                "numero": _val(row, c_bar) or src,
                "date_naissance": _val(row, c_naissance),
                "date_inscription": _val(row, c_inscr),
                "date_expiration": _val(row, c_exp),
                "solde": _val(row, c_solde),
            },
        ))
    return out


def read_prets(data: bytes) -> list[PretPivot]:
    """Prêts en cours : lien lecteur (p…) ↔ exemplaire (n° Sierra .i…). Les lignes
    sans exemplaire (réservations / expirations) sont ignorées."""
    norm, rdr = _rows(data)
    c_lecteur = _col(norm, "LECTEUR")
    c_exemplaire = _col(norm, "EXEMPLAIRE")
    c_echeance = _col(norm, "ECHEANCE")
    out = []
    for row in rdr:
        item = _val(row, c_exemplaire)
        usager = _val(row, c_lecteur)
        if not item or not usager:
            continue
        out.append(PretPivot(
            exemplaire_code_barres=item,        # n° d'exemplaire .i… (résolu via map item)
            usager_source_id=usager,
            date_retour_prevue=_val(row, c_echeance),
        ))
    return out


def read_periodiques(data: bytes) -> list[PeriodiquePivot]:
    """États de collection (notice « c » Sierra). NB : l'export ne porte ni titre
    ni lien bibliographique → le rattachement à la notice de périodique n'est pas
    réalisable depuis ce seul fichier."""
    norm, rdr = _rows(data)
    c_src = _col(norm, "RECORD")
    c_cote = _col(norm, "CALL")
    c_loc = _col(norm, "LOCATION")
    c_vendor = _col(norm, "VENDOR")
    c_libhas = _col(norm, "LIBHAS")
    out = []
    for row in rdr:
        src = _val(row, c_src)
        if not src:
            continue
        etat = _val(row, c_libhas)
        out.append(PeriodiquePivot(
            source_id=src,
            abonnement={"cote": _val(row, c_cote), "localisation": _val(row, c_loc),
                        "fournisseur": _val(row, c_vendor)},
            etat_collection=[etat] if etat else [],
        ))
    return out
