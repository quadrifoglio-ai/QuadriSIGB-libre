"""Récupération et mise à jour en lot des notices d'autorité de la BnF.

Après le recouvrement, les zones 6XX et 7XX portent en $3 l'identifiant de l'autorité. Ce
module va chercher la notice correspondante, reprend sa vedette, ses zones et ses renvois,
et note la date de vérification : la tâche suivante reprend là où celle-ci s'est arrêtée,
et une vérification périodique relève les vedettes que la BnF a modifiées.
"""
from __future__ import annotations

import datetime
import json
import re
from typing import Callable, Optional

from services.autorites_backfill import cle_bnf

from . import bnf, recouvrement
from .pivot import NoticePivot

SRU_AUTORITES = bnf.SRU_BASE
_ZONES_VEDETTE = ("200", "210", "215", "216", "220", "230", "240", "250", "260", "280")


def forme_vedette(notice: NoticePivot) -> Optional[str]:
    """Vedette d'une notice d'autorité UNIMARC : $a, $b, puis subdivisions."""
    for code in _ZONES_VEDETTE:
        zone = notice.zone(code)
        if not zone:
            continue
        nom = zone.premiere("a")
        if not nom:
            continue
        prenom = zone.premiere("b")
        forme = f"{nom}, {prenom}" if prenom and code in ("200", "210") else nom
        subdivisions = [s.valeur for s in zone.sous_zones if s.code in ("x", "y", "z", "j") and s.valeur]
        return " -- ".join([forme] + subdivisions)
    return None


def renvois(notice: NoticePivot) -> list[str]:
    formes = []
    for zone in notice.zones:
        if zone.code.startswith("4"):
            nom = zone.premiere("a")
            if nom:
                prenom = zone.premiere("b")
                formes.append(f"{nom}, {prenom}" if prenom else nom)
    return formes


def chercher_sru(identifiant: str) -> Optional[NoticePivot]:
    """Notice d'autorité BnF par son numéro (FRBNF à huit chiffres) ou son ARK."""
    if identifiant.isdigit():
        requete = f'aut.recordid all "{identifiant}"'
    else:
        requete = f'aut.persistentid all "{bnf._cql_escape(identifiant)}"'
    trouvees = bnf.search_strict(requete, base=SRU_AUTORITES, max_records=1)
    return trouvees[0] if trouvees else None


def _lire_cache(conn, recherche: Callable) -> Callable:
    def interroger(identifiant: str) -> Optional[NoticePivot]:
        cle = f"aut:{identifiant}"
        cur = conn.cursor()
        cur.execute("SELECT contenu FROM reprise_cache_sources WHERE cle=%s", (cle,))
        ligne = cur.fetchone()
        if ligne:
            cur.close()
            return recouvrement.notice_depuis_json(ligne[0]) if ligne[0] else None
        trouvee = recherche(identifiant)
        cur.execute("INSERT INTO reprise_cache_sources (cle, contenu) VALUES (%s,%s) ON DUPLICATE KEY UPDATE "
                    "contenu=VALUES(contenu), interroge_le=NOW()",
                    (cle, recouvrement.notice_vers_json(trouvee) if trouvee else None))
        conn.commit()
        cur.close()
        return trouvee
    return interroger


def _ecrire_notice(cur, autorite_id: int, notice: NoticePivot) -> None:
    cur.execute("DELETE FROM autorite_zones WHERE autorite_id=%s", (autorite_id,))
    for rang, zone in enumerate(notice.zones):
        cur.execute("INSERT INTO autorite_zones (autorite_id, code, ind1, ind2, position) VALUES (%s,%s,%s,%s,%s)",
                    (autorite_id, zone.code, zone.ind1 or " ", zone.ind2 or " ", rang))
        zone_id = cur.lastrowid
        for j, s in enumerate(zone.sous_zones):
            if (s.valeur or "").strip():
                cur.execute("INSERT INTO autorite_sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)",
                            (zone_id, s.code, s.valeur.strip(), j))


def actualiser(conn, limite: int = 2000, plus_vieilles_que_jours: int = 0, recherche: Callable = chercher_sru,
               progres=None, ids: Optional[list] = None) -> dict:
    """Traite un lot d'autorités à identifiant BnF : jamais vérifiées d'abord, puis, si
    `plus_vieilles_que_jours` est donné, celles dont la vérification a vieilli. Une panne
    de la BnF arrête le lot sans rien marquer : la tâche suivante reprend au même point."""
    interroger = _lire_cache(conn, recherche)
    cur = conn.cursor()
    ou = ["bnf_id IS NOT NULL", "bnf_id<>''"]
    params: list = []
    if ids is not None:
        if not ids:
            return {"traitees": 0, "mises_a_jour": 0, "vedettes_modifiees": [], "absentes": 0, "interrompu": None}
        ou.append("id IN (" + ",".join(["%s"] * len(ids)) + ")")
        params += ids
    elif plus_vieilles_que_jours:
        ou.append("(bnf_verifie_le IS NULL OR bnf_verifie_le < NOW() - INTERVAL %s DAY)")
        params.append(int(plus_vieilles_que_jours))
    else:
        ou.append("bnf_verifie_le IS NULL")
    cur.execute(f"SELECT id, bnf_id, forme_retenue FROM autorites WHERE {' AND '.join(ou)} ORDER BY bnf_verifie_le, id LIMIT %s",
                params + [int(limite)])
    lot = cur.fetchall()
    bilan = {"traitees": 0, "mises_a_jour": 0, "vedettes_modifiees": [], "absentes": 0, "interrompu": None}
    from services import historique_catalogage as hist
    for rang, (autorite_id, bnf_id, forme) in enumerate(lot, start=1):
        identifiant = cle_bnf(bnf_id) or bnf_id
        try:
            notice = interroger(identifiant)
        except bnf.SourceInjoignable as panne:
            bilan["interrompu"] = str(panne)
            break
        bilan["traitees"] += 1
        if notice is None:
            bilan["absentes"] += 1
            cur.execute("UPDATE autorites SET bnf_verifie_le=NOW() WHERE id=%s", (autorite_id,))
            conn.commit()
            continue
        vedette = forme_vedette(notice)
        _ecrire_notice(cur, autorite_id, notice)
        cur.execute("DELETE FROM autorite_renvois WHERE autorite_id=%s", (autorite_id,))
        for variante in renvois(notice):
            cur.execute("INSERT INTO autorite_renvois (autorite_id, forme) VALUES (%s,%s)", (autorite_id, variante[:500]))
        if vedette and vedette != forme:
            cur.execute("UPDATE autorites SET forme_retenue=%s, bnf_verifie_le=NOW() WHERE id=%s", (vedette, autorite_id))
            hist.journal_autorite(cur, autorite_id, "modification", user=None, champ="forme_retenue", avant=forme, apres=vedette)
            bilan["vedettes_modifiees"].append({"id": autorite_id, "avant": forme, "apres": vedette})
        else:
            cur.execute("UPDATE autorites SET bnf_verifie_le=NOW() WHERE id=%s", (autorite_id,))
        conn.commit()
        bilan["mises_a_jour"] += 1
        if progres and rang % 20 == 0:
            progres("autorites_bnf", rang)
    cur.close()
    bilan["vedettes_modifiees"] = bilan["vedettes_modifiees"][:200]
    return bilan
