"""Lecture d'un paquet de reprise : une archive produite par un connecteur.

Le moteur ne connaît aucun logiciel source. Il lit un manifeste, un fichier UNIMARC et des
CSV aux colonnes fixes, en flux pour tenir une base de plus de cent mille notices. Seuls
les noms attendus sont ouverts : une archive ne décide jamais de ce qui est lu.
"""
from __future__ import annotations

import csv
import io
import json
import zipfile
from typing import Iterator

from .pivot import ExemplairePivot, NoticePivot, Zone
from .sources import sierra_iso2709

FICHIERS = ("sites.csv", "autorites_locales.csv", "exemplaires.csv", "periodiques_abonnements.csv",
            "periodiques_etats.csv", "fascicules.csv", "liens_notices.csv", "usagers.csv", "prets_en_cours.csv",
            "reservations.csv", "historique_prets.csv", "amendes.csv", "oeuvres.csv", "notices_oeuvres.csv")
TAILLE_MAX = 8 * 1024 ** 3
_GS = b"\x1d"


class PaquetInvalide(Exception):
    """L'archive ne peut pas être lue ; le message s'adresse à l'administrateur."""


class Paquet:
    def __init__(self, chemin: str):
        try:
            self.z = zipfile.ZipFile(chemin)
        except (zipfile.BadZipFile, OSError) as e:
            raise PaquetInvalide(f"Archive illisible : {e}")
        noms = set(self.z.namelist())
        if "manifest.json" not in noms or "notices.mrc" not in noms:
            self.z.close()
            raise PaquetInvalide("L'archive doit contenir manifest.json et notices.mrc.")
        if sum(i.file_size for i in self.z.infolist()) > TAILLE_MAX:
            self.z.close()
            raise PaquetInvalide("Archive trop volumineuse une fois décompressée.")
        self.noms = noms
        try:
            self.manifest = json.loads(self.z.read("manifest.json").decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            self.z.close()
            raise PaquetInvalide(f"Manifeste illisible : {e}")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.z.close()

    def lignes(self, nom: str) -> Iterator[dict]:
        if nom not in self.noms:
            return
        with self.z.open(nom) as f:
            for ligne in csv.DictReader(io.TextIOWrapper(f, "utf-8", newline=""), delimiter=";", quotechar='"'):
                yield {k: (v or "").strip() for k, v in ligne.items() if k}

    def compter(self, nom: str) -> int:
        return sum(1 for _ in self.lignes(nom))

    def notices_brutes(self) -> Iterator[bytes]:
        """Enregistrements ISO 2709 un à un, sans charger le fichier en mémoire."""
        with self.z.open("notices.mrc") as f:
            reste = b""
            while True:
                bloc = f.read(1024 * 1024)
                if not bloc:
                    break
                morceaux = (reste + bloc).split(_GS)
                reste = morceaux.pop()
                for m in morceaux:
                    if m.strip():
                        yield m + _GS
            if reste.strip():
                yield reste

    def notices(self) -> Iterator[NoticePivot]:
        for brut in self.notices_brutes():
            lues = sierra_iso2709.read_notices(brut)
            if lues:
                yield lues[0]
            else:
                yield NoticePivot(source_id="", zones=[])

    def exemplaires_995(self, correspondance: dict) -> Iterator[ExemplairePivot]:
        """Exemplaires lus dans les zones 995, sous-zone par sous-zone selon la correspondance."""
        for notice in self.notices():
            yield from lire_995(notice, correspondance)


def lire_995(notice: NoticePivot, correspondance: dict) -> Iterator[ExemplairePivot]:
    """Une 995 donne un exemplaire ; une sous-zone sans cible reste dans les champs locaux."""
    attributs = set(ExemplairePivot.__dataclass_fields__)
    rang = 0
    for zone in notice.zones:
        if zone.code != "995":
            continue
        rang += 1
        ex = ExemplairePivot(code_barres="", notice_source_id=notice.source_id)
        locaux = {}
        for sz in zone.sous_zones:
            cible = correspondance.get(sz.code)
            if cible == "proprietaire":
                cible = "origine_acquisition"
            if cible in attributs and cible not in ("termes", "champs_locaux"):
                setattr(ex, cible, (sz.valeur or "").strip() or None)
            elif sz.valeur:
                locaux[f"995 ${sz.code}"] = sz.valeur
        ex.code_barres = (ex.code_barres or "").strip()
        ex.source_id = ex.source_id or ex.code_barres or f"{notice.source_id}#995-{rang}"
        ex.champs_locaux = locaux
        yield ex


def valeurs_rencontrees(p: Paquet) -> dict:
    """Valeurs distinctes des colonnes codées : ce que l'administrateur doit faire correspondre."""
    relevees: dict[str, dict] = {f: {} for f in ("site", "statut_exemplaire", "section", "type_exemplaire",
                                                 "categorie", "statut_lecteur", "sexe")}

    def noter(famille, valeur):
        if valeur:
            relevees[famille][valeur] = relevees[famille].get(valeur, 0) + 1

    if "exemplaires.csv" in p.noms:
        for e in p.lignes("exemplaires.csv"):
            noter("site", e.get("site_code")); noter("statut_exemplaire", e.get("statut"))
            noter("section", e.get("section")); noter("type_exemplaire", e.get("type_exemplaire"))
    elif p.manifest.get("exemplaires_en_995"):
        for e in p.exemplaires_995(p.manifest.get("correspondance_995") or {}):
            noter("site", e.site_code); noter("statut_exemplaire", e.statut)
            noter("section", e.section); noter("type_exemplaire", e.type_exemplaire)
    for u in p.lignes("usagers.csv"):
        noter("site", u.get("site_code")); noter("categorie", u.get("categorie"))
        noter("statut_lecteur", u.get("statut_lecteur")); noter("sexe", u.get("sexe"))
    return relevees


def zones_vers_json(zones: list[Zone]) -> list:
    return [{"code": z.code, "ind1": z.ind1, "ind2": z.ind2,
             "sous_zones": [{"code": s.code, "valeur": s.valeur} for s in z.sous_zones]} for z in zones]
