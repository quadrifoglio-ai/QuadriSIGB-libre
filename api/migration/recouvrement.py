"""Recouvrement des notices par la BnF ou par un fichier de fournisseur, et retrait de
Blanc-Montmayeur au profit de RAMEAU sur les collections désignées.

Les décisions viennent des profils réglés à l'écran : selon le type de document et le lot,
un profil dit quelle source interroger, avec quelles clés, quelles zones remplacer et ce
que la comparaison doit confirmer. Une notice non recouverte reste chargée telle quelle,
et le compte rendu donne la raison.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Callable, Optional

from . import bnf, conversion
from .pivot import NoticePivot, SousZone, Zone

_ZONES_CLES = {"isbn": [("010", "a")], "issn": [("011", "a")], "ean": [("073", "a")]}
_LIBELLES_CLES = {"isbn": "ISBN", "issn": "ISSN", "ean": "EAN"}
_LIBELLES_SOURCES = {"bnf": "BnF", "fournisseur": "fichier du fournisseur"}


def chiffres(valeur: Optional[str]) -> str:
    return re.sub(r"[^0-9Xx]", "", valeur or "").upper()


def isbn13(valeur: Optional[str]) -> str:
    """ISBN ramené à sa forme à treize chiffres : les deux formes désignent le même livre."""
    brut = chiffres(valeur)
    if len(brut) == 10:
        corps = "978" + brut[:9]
        somme = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(corps))
        return corps + str((10 - somme % 10) % 10)
    return brut


def isbn10(valeur: Optional[str]) -> str:
    """Forme à dix chiffres d'un ISBN commençant par 978 ; chaîne vide s'il n'en a pas."""
    brut = chiffres(valeur)
    if len(brut) != 13 or not brut.startswith("978"):
        return ""
    corps = brut[3:12]
    reste = (11 - sum(int(c) * (10 - i) for i, c in enumerate(corps)) % 11) % 11
    return corps + ("X" if reste == 10 else str(reste))


def formes_a_interroger(cle: str, valeur: str) -> list[str]:
    """La BnF n'indexe un livre ancien que sous la forme imprimée : son ISBN à treize chiffres
    ne le retrouve pas. On pose donc la question sous les deux formes."""
    if cle == "isbn" and isbn10(valeur):
        return [valeur, isbn10(valeur)]
    return [valeur]


def valeur_cle(notice: NoticePivot, cle: str) -> str:
    """Valeur normalisée d'une clé de la notice. Un EAN à 978 ou 979 écrit en 073 vaut ISBN."""
    for code, sz in _ZONES_CLES[cle]:
        for zone in notice.zones:
            if zone.code == code:
                v = zone.premiere(sz)
                if v and chiffres(v):
                    return isbn13(v) if cle == "isbn" else chiffres(v)
    if cle == "isbn":
        ean = valeur_cle(notice, "ean")
        return ean if ean.startswith(("978", "979")) else ""
    return ""


def annee(notice: NoticePivot) -> str:
    return conversion._annee(notice)


def profil_pour(notice: NoticePivot, profils: list, collections: set) -> Optional[dict]:
    """Premier profil applicable. Un critère laissé vide n'écarte rien."""
    for profil in profils:
        if profil.get("types_doc") and notice.type_doc not in profil["types_doc"]:
            continue
        if profil.get("lots") and notice.lot not in profil["lots"]:
            continue
        if profil.get("collections") and not collections.intersection(profil["collections"]):
            continue
        return profil
    return None


def _correspond(motif: str, code: str) -> bool:
    motif = motif.strip().upper()
    if "X" in motif:
        return code.startswith(motif.split("X")[0])
    return code == motif


def zone_listee(code: str, motifs: list) -> bool:
    return any(_correspond(m, code) for m in motifs or [])


def appliquer_zones(local: NoticePivot, source: NoticePivot, zones_ecrasees: list) -> NoticePivot:
    """Remplace les zones désignées par celles de la source ; toutes les autres restent.
    Une zone désignée que la source ne porte pas reste locale."""
    codes_source = {z.code for z in source.zones}
    garde = [z for z in local.zones
             if not (zone_listee(z.code, zones_ecrasees) and z.code in codes_source)]
    apport = [z for z in source.zones if zone_listee(z.code, zones_ecrasees)]
    return NoticePivot(source_id=local.source_id, zones=sorted(garde + apport, key=lambda z: z.code),
                       type_doc=local.type_doc, lot=local.lot, ean=local.ean,
                       champs_locaux=dict(local.champs_locaux))


def concorde(local: NoticePivot, source: NoticePivot, exiger: list) -> Optional[str]:
    """Rend None si les notices concordent, sinon le critère qui les sépare."""
    if "titre" in exiger:
        t_loc, t_src = conversion._norm(local.valeur("200", "a")), conversion._norm(source.valeur("200", "a"))
        if not t_loc or t_loc != t_src:
            return "titre"
    if "auteur" in exiger:
        a_loc = conversion._auteur(local)
        if a_loc and a_loc != conversion._auteur(source):
            return "auteur"
    if "date" in exiger:
        an = annee(local)
        if an and an != annee(source):
            return "date"
    return None


@dataclass
class Resultat:
    notice: NoticePivot
    recouverte: bool
    motif_code: str = ""
    motif: str = ""
    source: str = ""


def recouvrir(notice: NoticePivot, profil: Optional[dict], interroger: Callable) -> Resultat:
    """`interroger(source, cle, valeur)` rend une notice ou None, et lève
    `bnf.SourceInjoignable` en cas de panne."""
    if not profil:
        return Resultat(notice, False, "sans_profil", "aucun profil de recouvrement ne s'applique à ce document")
    if profil.get("source") == "aucune":
        return Resultat(notice, False, "profil_sans_source", f"profil « {profil.get('nom')} » : recouvrement non demandé")
    sources = {"bnf": ["bnf"], "fournisseur": ["fournisseur"], "fournisseur_puis_bnf": ["fournisseur", "bnf"],
               "bnf_puis_fournisseur": ["bnf", "fournisseur"]}.get(profil.get("source"), ["bnf"])
    essais, ecart = [], None
    for cle in profil.get("cles") or []:
        valeur = valeur_cle(notice, cle)
        if not valeur:
            continue
        for source in sources:
            for forme in formes_a_interroger(cle, valeur):
                essais.append(f"{_LIBELLES_CLES[cle]} {forme} ({_LIBELLES_SOURCES[source]})")
                candidate = interroger(source, cle, forme)
                if candidate is None:
                    continue
                critere = concorde(notice, candidate, profil.get("exiger") or [])
                if critere:
                    ecart = (critere, _LIBELLES_CLES[cle], forme, _LIBELLES_SOURCES[source], candidate.valeur("200", "a"))
                    continue
                return Resultat(appliquer_zones(notice, candidate, profil.get("zones_ecrasees") or []), True, source=source)
    if ecart:
        return Resultat(notice, False, "discordance",
                        f"notice trouvée par {ecart[1]} {ecart[2]} ({ecart[3]}), {ecart[0]} différent : « {ecart[4] or ''} »")
    if not essais:
        cles = ", ".join(_LIBELLES_CLES[c] for c in profil.get("cles") or [])
        return Resultat(notice, False, "sans_cle", f"aucune clé renseignée dans la notice ({cles})")
    return Resultat(notice, False, "absente", "aucune notice trouvée : " + " ; ".join(essais))


# ── Blanc-Montmayeur ──────────────────────────────────────────────────────────

def _est_marquee(zone: Zone, reglage: dict) -> bool:
    marqueurs = {m.strip().casefold() for m in reglage.get("marqueurs") or []}
    code = reglage.get("sous_zone") or "2"
    return any(s.code == code and (s.valeur or "").strip().casefold() in marqueurs for s in zone.sous_zones)


def collection_exclue(attributs: dict, type_doc: str, reglage: dict) -> bool:
    """La notice relève-t-elle d'une collection où Blanc-Montmayeur reste ? `attributs` donne,
    par champ, les valeurs portées par ses exemplaires. Une seule suffit à la protéger."""
    for exclusion in reglage.get("exclusions") or []:
        champ, valeurs = exclusion.get("champ"), {str(v).casefold() for v in exclusion.get("valeurs") or []}
        portees = {type_doc} if champ == "type_doc" else attributs.get(champ, set())
        if any(str(v).casefold() in valeurs for v in portees):
            return True
    return False


def appliquer_blanc_montmayeur(locale: NoticePivot, finale: NoticePivot, attributs: dict, reglage: dict) -> tuple[NoticePivot, str]:
    """Rend la notice et ce qui s'est passé : « retire », « conserve_exclue »,
    « conserve_sans_rameau », « retire_sans_rameau » ou chaîne vide si rien ne concernait la notice."""
    zones_bm = {z.code for z in locale.zones} & set(reglage.get("zones") or ["606"])
    vedettes_locales = [z for z in locale.zones if z.code in zones_bm and _est_marquee(z, reglage)]
    if not vedettes_locales:
        return finale, ""
    autres = [z for z in finale.zones if not (z.code in zones_bm and _est_marquee(z, reglage))]
    if collection_exclue(attributs, locale.type_doc, reglage):
        finale.zones = sorted(autres + vedettes_locales, key=lambda z: z.code)
        return finale, "conserve_exclue"
    a_rameau = any(z.code in zones_bm for z in autres)
    if a_rameau:
        finale.zones = autres
        return finale, "retire"
    if reglage.get("conserver_sans_rameau", True):
        finale.zones = sorted(autres + vedettes_locales, key=lambda z: z.code)
        return finale, "conserve_sans_rameau"
    finale.zones = autres
    return finale, "retire_sans_rameau"


# ── Interrogation avec cache ──────────────────────────────────────────────────

def notice_vers_json(n: NoticePivot) -> str:
    return json.dumps({"type_doc": n.type_doc, "zones": [
        {"code": z.code, "ind1": z.ind1, "ind2": z.ind2,
         "sous_zones": [{"code": s.code, "valeur": s.valeur} for s in z.sous_zones]} for z in n.zones]},
        ensure_ascii=False)


def notice_depuis_json(texte: str) -> NoticePivot:
    d = json.loads(texte)
    return NoticePivot(source_id="", type_doc=d.get("type_doc", "monographie"), zones=[
        Zone(code=z["code"], ind1=z.get("ind1", " "), ind2=z.get("ind2", " "),
             sous_zones=[SousZone(code=s["code"], valeur=s["valeur"]) for s in z.get("sous_zones", [])])
        for z in d.get("zones", [])])


def interrogateur(conn, recherche=bnf.rechercher_par_cle) -> Callable:
    """Fabrique la fonction d'interrogation d'une reprise. La BnF répond une fois : une reprise
    à blanc rejouée lit le cache, y compris pour « aucune notice ». Une panne n'y entre pas."""

    def interroger(source: str, cle: str, valeur: str) -> Optional[NoticePivot]:
        cur = conn.cursor()
        try:
            if source == "fournisseur":
                cur.execute("SELECT contenu FROM reprise_notices_fournisseur WHERE cle=%s", (f"{cle}:{valeur}",))
                ligne = cur.fetchone()
                return notice_depuis_json(ligne[0]) if ligne else None
            cle_cache = f"bnf:{cle}:{valeur}"
            cur.execute("SELECT contenu FROM reprise_cache_sources WHERE cle=%s", (cle_cache,))
            ligne = cur.fetchone()
            if ligne:
                return notice_depuis_json(ligne[0]) if ligne[0] else None
            trouvee = recherche(cle, valeur)
            cur.execute("INSERT INTO reprise_cache_sources (cle, contenu) VALUES (%s,%s) "
                        "ON DUPLICATE KEY UPDATE contenu=VALUES(contenu), interroge_le=NOW()",
                        (cle_cache, notice_vers_json(trouvee) if trouvee else None))
            conn.commit()
            return trouvee
        finally:
            cur.close()

    return interroger


def charger_fichier_fournisseur(conn, data: bytes, fichier: str) -> dict:
    """Range les notices d'un fichier UNIMARC de fournisseur par ISBN, ISSN et EAN."""
    from .sources import sierra_iso2709
    notices = sierra_iso2709.read_notices(data)
    cur = conn.cursor()
    indexees = sans_cle = 0
    for n in notices:
        cles = [(c, valeur_cle(n, c)) for c in ("isbn", "issn", "ean")]
        cles = [(c, v) for c, v in cles if v]
        if not cles:
            sans_cle += 1
            continue
        contenu = notice_vers_json(n)
        for c, v in cles:
            cur.execute("INSERT INTO reprise_notices_fournisseur (cle, fichier, contenu) VALUES (%s,%s,%s) "
                        "ON DUPLICATE KEY UPDATE fichier=VALUES(fichier), contenu=VALUES(contenu), charge_le=NOW()",
                        (f"{c}:{v}", fichier[:255], contenu))
        indexees += 1
    conn.commit()
    cur.close()
    return {"notices_lues": len(notices), "notices_indexees": indexees, "notices_sans_cle": sans_cle}
