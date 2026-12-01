"""Reprise et fusion de plusieurs bases en un catalogue commun.

Chaque base porte un préfixe : la notice n° 1 d'une base n'est jamais prise pour la notice
n° 1 d'une autre. Les notices communes se rapprochent par les critères réglés à l'écran,
et les exemplaires se rattachent à la notice retenue. Un code-barres ou un numéro de carte
déjà pris part au relevé des collisions et attend une décision, que les rejeux suivants
appliquent d'eux-mêmes.

Rien ne disparaît sans trace : toute ligne source finit chargée, déjà présente, rapprochée,
hors période ou rejetée avec son motif, et le compte rendu rapproche ces nombres du contenu
du paquet.

Ordre de chargement : autorités locales, notices, périodiques, exemplaires, lecteurs, prêts,
réservations, historique, amendes, autorités dérivées, contrôle.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import logging
from collections import Counter, defaultdict

from . import bnf, conversion, loaders, recouvrement, reglages as module_reglages
from .loaders import DonneeSourceIncomplete, _date, _mapped, _map
from .paquet import Paquet
from .pivot import (EvenementCirculationPivot, ExemplairePivot, PretPivot, ReservationPivot, SousZone,
                    UsagerPivot, Zone)

logger = logging.getLogger(__name__)

ETAPES = ("autorites_locales", "notices", "periodiques", "exemplaires", "usagers", "prets", "reservations",
          "historique", "amendes", "autorites", "controle")
STATUTS_EXEMPLAIRE = {"disponible", "pretee", "reservee", "perdue", "desherbee", "en_traitement", "en_transit"}


def _plier(valeur) -> str:
    return conversion._norm(str(valeur or ""))


def _vrai(valeur) -> bool:
    return str(valeur or "").strip().lower() in ("1", "o", "oui", "y", "yes", "true", "vrai")


class Reprise:
    """Une exécution sur une base : son contexte, ses volumes, ses anomalies."""

    def __init__(self, conn, base: dict, r: dict, compte_rendu_id: int, p: Paquet, interroger=None, progres=None):
        self.conn, self.base, self.r, self.cr, self.p = conn, base, r, compte_rendu_id, p
        self.prefixe = base["prefixe"]
        self.site_defaut = base["site_id"] or 1
        self.volumes: dict[str, Counter] = defaultdict(Counter)
        self.interroger = interroger or recouvrement.interrogateur(conn)
        self.progres = progres or (lambda etape, fait: None)
        self._correspondances = self._charger_correspondances()
        self._sites: dict[str, int] = {}
        self._localisations: dict[int, dict] = {}
        self._avertis: set = set()
        self._attributs_notices = None
        self._tampon: list = []
        self.collisions_a_decider = 0

    # ── Outils ────────────────────────────────────────────────────────────────

    def cle(self, *parties) -> str:
        return ":".join([self.prefixe] + [str(p) for p in parties])

    def _charger_correspondances(self) -> dict:
        cur = self.conn.cursor()
        cur.execute("SELECT base_id, famille, valeur_source, valeur_cible FROM reprise_correspondances "
                    "WHERE base_id IN (0,%s) ORDER BY base_id", (self.base["id"],))
        table: dict = {}
        for _base, famille, source, cible in cur.fetchall():
            table[(famille, _plier(source))] = cible  # la ligne propre à la base passe en dernier et l'emporte
        cur.close()
        return table

    def correspondance(self, famille: str, valeur, defaut=None):
        return self._correspondances.get((famille, _plier(valeur)), defaut)

    def anomalie(self, nature: str, entite: str, source_id, code: str, motif: str) -> None:
        self._tampon.append((self.cr, self.base["code"], nature, entite, str(source_id or "")[:190], code, motif))
        if len(self._tampon) >= 200:
            self.vider_tampon()
        if nature == "rejet":
            self.volumes[entite]["rejets"] += 1

    def avertir_une_fois(self, entite: str, cle: str, code: str, motif: str) -> None:
        if (entite, cle) not in self._avertis:
            self._avertis.add((entite, cle))
            self.anomalie("avertissement", entite, cle, code, motif)

    def vider_tampon(self) -> None:
        if not self._tampon:
            return
        cur = self.conn.cursor()
        cur.executemany("INSERT INTO reprise_anomalies (compte_rendu_id, base_code, nature, entite, source_id, "
                        "motif_code, motif) VALUES (%s,%s,%s,%s,%s,%s,%s)", self._tampon)
        self.conn.commit()
        cur.close()
        self._tampon = []

    def site(self, code) -> int:
        """Site cible d'un code source : correspondance, puis code du site, puis site de la base.
        Le repli se signale une fois par valeur : l'administrateur sait quoi régler."""
        code = (code or "").strip()
        if not code:
            return self.site_defaut
        if code in self._sites:
            return self._sites[code]
        cible = self.correspondance("site", code) or code
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM sites WHERE code=%s OR id=%s LIMIT 1",
                    (cible, int(cible) if str(cible).isdigit() else -1))
        ligne = cur.fetchone()
        cur.close()
        if ligne:
            self._sites[code] = ligne[0]
        else:
            self._sites[code] = self.site_defaut
            self.avertir_une_fois("sites", code, "site_sans_correspondance",
                                  f"site source « {code} » sans correspondance : rattaché au site de la base")
        return self._sites[code]

    def localisation(self, site_id: int, code, libelle) -> dict:
        if not code:
            return {}
        arbre = self._localisations.setdefault(site_id, {})
        if code not in arbre:
            cur = self.conn.cursor()
            cur.execute("SELECT id FROM localisations_hier WHERE site_id=%s AND code=%s LIMIT 1", (site_id, code))
            ligne = cur.fetchone()
            cur.close()
            if ligne:
                arbre[code] = ligne[0]
            else:
                arbre.update(loaders.load_localisation_tree(self.conn, site_id, [{"code": code, "libelle": libelle or code}]))
        return arbre

    # ── Autorités locales ─────────────────────────────────────────────────────

    def _thesaurus(self, nom: str) -> int:
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM thesaurus WHERE nom=%s LIMIT 1", (nom,))
        ligne = cur.fetchone()
        if ligne:
            cur.close()
            return ligne[0]
        cur.execute("INSERT INTO thesaurus (nom, description, actif) VALUES (%s,%s,1)", (nom[:100], "Repris à la migration"))
        ident = cur.lastrowid
        self.conn.commit()
        cur.close()
        _map(self.conn, "thesaurus", loaders._cle(self.cle("th", nom)), ident)
        return ident

    def terme(self, thesaurus: str, code: str, libelle: str | None = None, parent_code: str = "", note: str = "") -> int:
        """Terme d'un thésaurus local. Deux bases qui nomment pareil un genre partagent le terme ;
        la famille de correspondance « terme » permet d'unifier deux libellés voisins."""
        cle = self.cle("t", thesaurus, code)
        existant = _mapped(self.conn, "terme", loaders._cle(cle))
        if existant:
            return existant
        libelle = (libelle or code).strip()
        libelle = self.correspondance("terme", libelle, libelle)
        thesaurus_id = self._thesaurus(thesaurus)
        parent_id = None
        if parent_code:
            parent_id = _mapped(self.conn, "terme", loaders._cle(self.cle("t", thesaurus, parent_code)))
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM thesaurus_termes WHERE thesaurus_id=%s AND libelle=%s LIMIT 1", (thesaurus_id, libelle[:200]))
        ligne = cur.fetchone()
        if ligne:
            ident = ligne[0]
        else:
            niveau = 1
            if parent_id:
                cur.execute("SELECT niveau FROM thesaurus_termes WHERE id=%s", (parent_id,))
                rang = cur.fetchone()
                niveau = (rang[0] or 0) + 1 if rang else 1
            cur.execute("INSERT INTO thesaurus_termes (thesaurus_id, parent_id, niveau, libelle, code, note) "
                        "VALUES (%s,%s,%s,%s,%s,%s)",
                        (thesaurus_id, parent_id, niveau, libelle[:200], str(code)[:50], note[:500] or None))
            ident = cur.lastrowid
        self.conn.commit()
        cur.close()
        _map(self.conn, "terme", loaders._cle(cle), ident)
        return ident

    def etape_autorites_locales(self) -> None:
        v = self.volumes["autorites_locales"]
        lignes = list(self.p.lignes("autorites_locales.csv"))
        for rang in sorted(lignes, key=lambda l: bool(l.get("parent_code"))):
            v["source"] += 1
            if not rang.get("thesaurus") or not (rang.get("libelle") or rang.get("code")):
                self.anomalie("rejet", "autorites_locales", rang.get("code"), "incomplete", "terme sans thésaurus ni libellé")
                continue
            existe = _mapped(self.conn, "terme", loaders._cle(self.cle("t", rang["thesaurus"], rang.get("code") or rang.get("libelle"))))
            self.terme(rang["thesaurus"], rang.get("code") or rang["libelle"], rang.get("libelle"), rang.get("parent_code", ""), rang.get("note", ""))
            v["existants" if existe else "charges"] += 1

    # ── Notices ───────────────────────────────────────────────────────────────

    def _collections(self) -> dict:
        """Par notice source : les valeurs que portent ses exemplaires, section, genre, etc."""
        if self._attributs_notices is not None:
            return self._attributs_notices
        attributs: dict = defaultdict(lambda: defaultdict(set))
        for e in self._iter_exemplaires():
            porte = attributs[e.notice_source_id]
            for champ, valeur in (("section", e.section), ("type_exemplaire", e.type_exemplaire),
                                  ("code_statistique", e.code_statistique), ("localisation", e.localisation_code)):
                if valeur:
                    porte[champ].add(valeur)
            for _thes, terme in e.termes:
                porte["terme"].add(terme)
        self._attributs_notices = attributs
        return attributs

    def _cles_doublon(self, notice) -> list[tuple[str, str]]:
        """Clés de rapprochement actives, dans l'ordre des critères réglés."""
        cles = []
        for critere in self.r["dedoublonnage"]["criteres"]:
            if not critere.get("actif"):
                continue
            nom = critere["cle"]
            if nom == "titre_auteur_annee":
                titre = conversion._norm(notice.valeur("200", "a"))
                if titre:
                    empreinte = hashlib.sha1("|".join((titre, conversion._auteur(notice), recouvrement.annee(notice))).encode("utf-8")).hexdigest()
                    cles.append((nom, f"taa:{empreinte}"))
            else:
                valeur = recouvrement.valeur_cle(notice, nom)
                if valeur:
                    cles.append((nom, f"{nom}:{valeur}"))
        return cles

    def _titres_voisins(self, notice_id: int, notice) -> bool:
        r = self.r["dedoublonnage"]
        if not r.get("verifier_titre"):
            return True
        cur = self.conn.cursor()
        cur.execute("SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id "
                    "WHERE z.notice_id=%s AND z.code='200' AND sz.code='a' LIMIT 1", (notice_id,))
        ligne = cur.fetchone()
        cur.close()
        a, b = set(conversion._norm(ligne[0] if ligne else "").split()), set(conversion._norm(notice.valeur("200", "a")).split())
        if not a or not b:
            return True
        return len(a & b) / len(a | b) >= float(r.get("seuil_titre", 0.5))

    def _doublon(self, notice) -> tuple[int | None, str, str]:
        """Notice déjà reprise désignant le même document. Un identifiant commun sur des titres
        trop différents n'emporte pas le rapprochement : il part au compte rendu."""
        d = self.r["dedoublonnage"]
        if not d.get("actif"):
            return None, "", ""
        cur = self.conn.cursor()
        try:
            for critere, cle in self._cles_doublon(notice):
                cur.execute("SELECT c.notice_id, c.base_id FROM reprise_cles_notices c "
                            "JOIN notices n ON n.id=c.notice_id WHERE c.cle=%s", (cle,))
                ligne = cur.fetchone()
                if not ligne or (ligne[1] == self.base["id"] and not d.get("meme_base")):
                    continue
                if critere != "titre_auteur_annee" and not self._titres_voisins(ligne[0], notice):
                    self.anomalie("doublon_douteux", "notices", (notice.source_id or "").split(":", 1)[-1], "titres_differents",
                                  f"même {critere} ({cle.split(':', 1)[1]}) que la notice n° {ligne[0]}, titre trop "
                                  f"différent : « {notice.valeur('200', 'a') or ''} » ; notices gardées séparées")
                    continue
                return ligne[0], critere, cle
        finally:
            cur.close()
        return None, "", ""

    def _cumuler(self, notice_id: int, notice) -> int:
        """Ajoute à la notice retenue les zones d'indexation que la notice écartée porte seule."""
        motifs = list(self.r["dedoublonnage"].get("zones_a_cumuler") or []) + ["035"]
        cur = self.conn.cursor()
        cur.execute("SELECT z.id, z.code, sz.valeur FROM zones z LEFT JOIN sous_zones sz ON sz.zone_id=z.id "
                    "WHERE z.notice_id=%s ORDER BY z.id, sz.position", (notice_id,))
        presentes = defaultdict(list)
        for ident, code, valeur in cur.fetchall():
            presentes[(code, ident)].append(_plier(valeur))
        signatures = {(code, "|".join(vals)) for (code, _i), vals in presentes.items()}
        cur.execute("SELECT COALESCE(MAX(position),0)+1 FROM zones WHERE notice_id=%s", (notice_id,))
        position = cur.fetchone()[0]
        ajoutees = 0
        for zone in notice.zones:
            if not recouvrement.zone_listee(zone.code, motifs):
                continue
            signature = (zone.code, "|".join(_plier(s.valeur) for s in zone.sous_zones))
            if signature in signatures:
                continue
            signatures.add(signature)
            cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,%s,%s,%s)",
                        (notice_id, zone.code, zone.ind1 or " ", zone.ind2 or " ", position))
            zid = cur.lastrowid
            position += 1
            for rang, s in enumerate(zone.sous_zones):
                cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)",
                            (zid, s.code, s.valeur, rang))
            ajoutees += 1
        self.conn.commit()
        cur.close()
        return ajoutees

    def etape_notices(self) -> None:
        v = self.volumes["notices"]
        rec, bm = self.r["recouvrement"], self.r["blanc_montmayeur"]
        collections = self._collections() if (bm.get("actif") or any(p.get("collections") for p in rec["profils"])) else {}
        for entree in self.p.manifest.get("notices_hors_limite") or []:
            v["source"] += 1
            self.anomalie("rejet", "notices", entree.get("source_id"), "hors_limite_iso2709",
                          f"notice absente du paquet : {entree.get('motif')}")
        vus = set()
        for rang, notice in enumerate(self.p.notices(), start=1):
            v["source"] += 1
            if rang % 50 == 0:
                self.progres("notices", rang)
            sid = (notice.source_id or "").strip()
            if not sid:
                self.anomalie("rejet", "notices", f"enregistrement n° {rang}", "sans_identifiant",
                              "notice illisible ou sans identifiant d'origine (001, 035)")
                continue
            if sid in vus:
                self.anomalie("rejet", "notices", sid, "identifiant_double", "identifiant de notice présent deux fois dans le paquet")
                continue
            vus.add(sid)
            cle = self.cle(sid)
            if _mapped(self.conn, "notice", cle):
                v["existants"] += 1
                continue
            attributs = collections.get(sid, {}) if collections else {}
            finale, recouverte = notice, False
            if rec.get("actif"):
                profil = recouvrement.profil_pour(notice, rec["profils"], {x for vals in attributs.values() for x in vals})
                try:
                    res = recouvrement.recouvrir(notice, profil, self.interroger)
                except bnf.SourceInjoignable as panne:
                    self.anomalie("non_recouverte", "notices", sid, "source_injoignable", f"source injoignable : {panne}")
                    v["non_recouvertes"] += 1
                else:
                    finale, recouverte = res.notice, res.recouverte
                    if recouverte:
                        v["recouvertes"] += 1
                    else:
                        v["non_recouvertes"] += 1
                        self.anomalie("non_recouverte", "notices", sid, res.motif_code, res.motif)
            if bm.get("actif"):
                finale, issue = recouvrement.appliquer_blanc_montmayeur(notice, finale, attributs, bm)
                if issue:
                    v[f"blanc_montmayeur_{issue}"] += 1
                if issue == "conserve_sans_rameau":
                    self.anomalie("avertissement", "notices", sid, "blanc_montmayeur_sans_rameau",
                                  "vedette Blanc-Montmayeur conservée : aucune vedette RAMEAU pour la remplacer")
                elif issue == "retire_sans_rameau":
                    self.anomalie("avertissement", "notices", sid, "blanc_montmayeur_retire",
                                  "vedette Blanc-Montmayeur retirée sans vedette RAMEAU de remplacement")
            finale.source_id = cle
            finale.zones = list(finale.zones) + [Zone(code="035", sous_zones=[SousZone(code="a", valeur=cle)])]
            retenue, critere, valeur = self._doublon(finale)
            if retenue:
                _map(self.conn, "notice", cle, retenue)
                self._cumuler(retenue, finale)
                v["rapprochees"] += 1
                self.anomalie("doublon", "notices", sid, f"doublon_{critere}",
                              f"rapprochée de la notice n° {retenue} par {critere} ({valeur.split(':', 1)[1]})")
                continue
            try:
                notice_id = loaders.load_notice(self.conn, finale, indexer=False)
            except Exception as e:  # une notice que la base refuse ne doit pas arrêter la base entière
                self.conn.rollback()
                self.anomalie("rejet", "notices", sid, "refus_base", f"refus de la base : {str(e)[:300]}")
                continue
            cur = self.conn.cursor()
            for _critere, c in self._cles_doublon(finale) + self._cles_doublon(notice):
                cur.execute("INSERT IGNORE INTO reprise_cles_notices (cle, notice_id, base_id) VALUES (%s,%s,%s)",
                            (c, notice_id, self.base["id"]))
            self.conn.commit()
            cur.close()
            v["charges"] += 1
        self._liens_notices()
        self._oeuvres()

    def _liens_notices(self) -> None:
        v = self.volumes["liens_notices"]
        cur = self.conn.cursor()
        for rang, lien in enumerate(self.p.lignes("liens_notices.csv")):
            v["source"] += 1
            parent = _mapped(self.conn, "notice", self.cle(lien.get("parent_source_id")))
            enfant = _mapped(self.conn, "notice", self.cle(lien.get("enfant_source_id")))
            if not parent or not enfant:
                self.anomalie("rejet", "liens_notices", f"{lien.get('parent_source_id')}>{lien.get('enfant_source_id')}",
                              "notice_introuvable", "lien entre notices : l'une des deux n'est pas reprise")
                continue
            if parent == enfant:
                v["existants"] += 1
                continue
            cur.execute("INSERT IGNORE INTO notice_relations (parent_id, child_id, type_relation, position) "
                        "VALUES (%s,%s,'contient',%s)", (parent, enfant, rang))
            v["charges" if cur.rowcount else "existants"] += 1
        self.conn.commit()
        cur.close()

    def _oeuvres(self) -> None:
        """Œuvres et expressions de la source vers les autorités Titre uniforme et notice_oeuvre.

        L'œuvre reçoit la forme « auteur -- titre » que le regroupement par œuvre emploie : une
        œuvre reprise et une œuvre dérivée plus tard du catalogue se reconnaissent, sans doublon.
        L'expression ajoute sa langue ou sa version à cette forme, et pointe vers son œuvre.
        """
        v = self.volumes["oeuvres"]
        lignes = list(self.p.lignes("oeuvres.csv"))
        if not lignes and "notices_oeuvres.csv" not in self.p.noms:
            return
        cur = self.conn.cursor()
        cur.execute("SELECT id, forme_retenue FROM autorites WHERE type_autorite='TU'")
        par_forme = {forme: ident for ident, forme in cur.fetchall()}
        ids, parents = {}, {}
        for ligne in sorted(lignes, key=lambda l: l.get("nature") == "expression"):
            v["source"] += 1
            sid = ligne.get("source_id")
            titre = ligne.get("titre")
            if not sid or not titre:
                self.anomalie("rejet", "oeuvres", sid or "?", "incomplete", "œuvre sans identifiant ni titre")
                continue
            expression = ligne.get("nature") == "expression"
            cle = self.cle("oeuvre", sid)
            existant = _mapped(self.conn, "oeuvre", cle)
            if existant:
                ids[sid] = existant
                v["existants"] += 1
                continue
            base = f"{ligne['auteur']} -- " if ligne.get("auteur") else ""
            if expression:
                parent = ids.get(ligne.get("oeuvre_source_id") or "")
                titre_oeuvre = ""
                if parent:
                    cur.execute("SELECT forme_retenue FROM autorites WHERE id=%s", (parent,))
                    titre_oeuvre = (cur.fetchone() or [""])[0] or ""
                precision = ligne.get("langue") or ligne.get("version") or titre
                forme = f"{titre_oeuvre or base + titre} -- {precision}"
            else:
                forme = base + titre
            ident = par_forme.get(forme)
            cree = not ident
            if ident:
                # Autorité déjà au catalogue : on s'y rattache sans la prendre en charge au vidage.
                # Un titre uniforme encore sans nature la reçoit : sans elle, une expression
                # n'apparaîtrait pas sous son œuvre et l'onglet Œuvre refuserait de la choisir.
                cur.execute("UPDATE autorites SET entite_lrm=%s WHERE id=%s AND entite_lrm IS NULL",
                            ("expression" if expression else "oeuvre", ident))
                v["rapprochees"] += 1
            else:
                cur.execute("INSERT INTO autorites (type_autorite, statut, forme_retenue, source_agence, entite_lrm, "
                            "langue_expression, forme_oeuvre, date_oeuvre, version_expression) "
                            "VALUES ('TU','validee',%s,'REPRISE',%s,%s,%s,%s,%s)",
                            (forme, "expression" if expression else "oeuvre", (ligne.get("langue") or None),
                             (ligne.get("forme") or None), (ligne.get("date") or None), (ligne.get("version") or None)))
                ident = cur.lastrowid
                par_forme[forme] = ident
                v["charges"] += 1
            if expression and ligne.get("oeuvre_source_id"):
                parents[ident] = ligne["oeuvre_source_id"]
            ids[sid] = ident
            if cree:
                _map(self.conn, "oeuvre", cle, ident)
        for ident, parent_sid in parents.items():
            parent = ids.get(parent_sid)
            if parent:
                cur.execute("UPDATE autorites SET oeuvre_id=%s WHERE id=%s AND oeuvre_id IS NULL", (parent, ident))
            else:
                self.anomalie("avertissement", "oeuvres", parent_sid, "oeuvre_absente",
                              "expression dont l'œuvre n'est pas dans le paquet : reprise isolée")
        self.conn.commit()
        liens = self.volumes["notices_oeuvres"]
        for lien in self.p.lignes("notices_oeuvres.csv"):
            liens["source"] += 1
            notice = _mapped(self.conn, "notice", self.cle(lien.get("notice_source_id")))
            oeuvre = ids.get(lien.get("oeuvre_source_id") or "")
            expression = ids.get(lien.get("expression_source_id") or "") if lien.get("expression_source_id") else None
            if not notice or not oeuvre:
                self.anomalie("rejet", "notices_oeuvres", f"{lien.get('notice_source_id')}>{lien.get('oeuvre_source_id')}",
                              "introuvable", "lien de notice à œuvre : la notice ou l'œuvre n'est pas reprise")
                continue
            cur.execute("INSERT INTO notice_oeuvre (notice_id, autorite_id, source, expression_id) "
                        "VALUES (%s,%s,'reprise',%s) ON DUPLICATE KEY UPDATE autorite_id=VALUES(autorite_id), "
                        "source='reprise', expression_id=VALUES(expression_id)", (notice, oeuvre, expression))
            liens["charges"] += 1
        self.conn.commit()
        cur.close()

    # ── Périodiques ───────────────────────────────────────────────────────────

    def _abonnement(self, notice_id: int, site_id: int, ligne: dict | None = None, actif: int = 1) -> tuple[int, bool]:
        """Abonnement d'un titre sur un site : une notice retenue reçoit ceux de chaque base."""
        ligne = ligne or {}
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM periodiques_abonnements WHERE notice_id=%s AND site_id=%s LIMIT 1", (notice_id, site_id))
        existant = cur.fetchone()
        if existant:
            cur.close()
            return existant[0], False
        note = " ; ".join(x for x in (ligne.get("nom"), ligne.get("note")) if x) or None
        nb = ligne.get("nb_exemplaires")
        cur.execute("INSERT INTO periodiques_abonnements (notice_id, site_id, fournisseur, date_debut, date_fin, cote, "
                    "localisation, nb_exemplaires, note_interne, actif) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (notice_id, site_id, (ligne.get("fournisseur") or None), _date(ligne.get("date_debut")),
                     _date(ligne.get("date_fin")), ligne.get("cote") or None, (ligne.get("localisation") or None),
                     int(nb) if str(nb or "").isdigit() else 1, note, actif))
        ident = cur.lastrowid
        self.conn.commit()
        cur.close()
        return ident, True

    def etape_periodiques(self) -> None:
        v = self.volumes["abonnements"]
        for a in self.p.lignes("periodiques_abonnements.csv"):
            v["source"] += 1
            cle = self.cle(a.get("source_id") or a.get("notice_source_id"))
            if _mapped(self.conn, "abonnement", cle):
                v["existants"] += 1
                continue
            notice_id = _mapped(self.conn, "notice", self.cle(a.get("notice_source_id")))
            if not notice_id:
                self.anomalie("rejet", "abonnements", a.get("source_id"), "notice_introuvable",
                              f"titre de périodique « {a.get('notice_source_id')} » absent de la reprise")
                continue
            ident, cree = self._abonnement(notice_id, self.site(a.get("site_code")), a)
            _map(self.conn, "abonnement", cle, ident)
            v["charges" if cree else "rapprochees"] += 1

        v = self.volumes["etats_collection"]
        cur = self.conn.cursor()
        for rang, e in enumerate(self.p.lignes("periodiques_etats.csv"), start=1):
            v["source"] += 1
            cle = self.cle("etat", e.get("source_id") or f"{e.get('notice_source_id')}#{rang}")
            if _mapped(self.conn, "etat_collection", loaders._cle(cle)):
                v["existants"] += 1
                continue
            notice_id = _mapped(self.conn, "notice", self.cle(e.get("notice_source_id")))
            if not notice_id:
                self.anomalie("rejet", "etats_collection", e.get("source_id") or e.get("notice_source_id"),
                              "notice_introuvable", f"titre de périodique « {e.get('notice_source_id')} » absent de la reprise")
                continue
            lacunes = e.get("lacunes_structurees") or None
            if not lacunes and e.get("lacunes"):
                lacunes = json.dumps([{"label": x.strip()} for x in e["lacunes"].replace(",", ";").split(";") if x.strip()], ensure_ascii=False)
            nombre = lambda c: int(e[c]) if str(e.get(c) or "").isdigit() else None
            completude = e.get("completude") if e.get("completude") in ("complete", "lacunaire", "en_cours") else \
                ("lacunaire" if lacunes else "en_cours")
            cur.execute("INSERT INTO periodiques_etat_collection (notice_id, site_id, annee_debut, annee_fin, volume_debut, "
                        "volume_fin, numero_debut, numero_fin, lacunes, completude, localisation, note_interne, "
                        "texte_brut_import, auto_genere) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,0)",
                        (notice_id, self.site(e.get("site_code")), nombre("annee_debut"), nombre("annee_fin"),
                         e.get("volume_debut") or None, e.get("volume_fin") or None, e.get("numero_debut") or None,
                         e.get("numero_fin") or None, lacunes, completude, e.get("localisation") or None,
                         e.get("note") or None, e.get("texte_brut") or None))
            ident = cur.lastrowid
            self.conn.commit()
            _map(self.conn, "etat_collection", loaders._cle(cle), ident)
            v["charges"] += 1
        cur.close()

        self._fascicules()

    def _fascicules(self) -> None:
        """Fascicules bulletinés : ils arrivent reçus, à leur rang, sous l'abonnement du titre."""
        v = self.volumes["fascicules"]
        lignes = sorted(self.p.lignes("fascicules.csv"), key=lambda f: (f.get("notice_source_id", ""), _date(f.get("date_parution")) or ""))
        cur = self.conn.cursor()
        for f in lignes:
            v["source"] += 1
            sid = f.get("source_id")
            if not sid:
                self.anomalie("rejet", "fascicules", f.get("numero"), "sans_identifiant", "fascicule sans identifiant d'origine")
                continue
            cle = self.cle("f", sid)
            if _mapped(self.conn, "fascicule", cle):
                v["existants"] += 1
                continue
            notice_id = _mapped(self.conn, "notice", self.cle(f.get("notice_source_id")))
            if not notice_id:
                self.anomalie("rejet", "fascicules", sid, "notice_introuvable",
                              f"titre de périodique « {f.get('notice_source_id')} » absent de la reprise")
                continue
            abonnement = None
            if f.get("abonnement_source_id"):
                abonnement = _mapped(self.conn, "abonnement", self.cle(f["abonnement_source_id"]))
            if not abonnement:
                abonnement, cree = self._abonnement(notice_id, self.site(f.get("site_code")), actif=0)
                if cree:
                    self.anomalie("avertissement", "fascicules", sid, "abonnement_cree",
                                  "aucun abonnement connu pour ce titre sur ce site : abonnement clos créé pour porter le bulletinage")
            cur.execute("SELECT COALESCE(MAX(sequence_no),0)+1 FROM periodiques_numeros WHERE abonnement_id=%s", (abonnement,))
            sequence = cur.fetchone()[0]
            libelle = " ".join(x for x in (f.get("numero"), f"({f['mention_date']})" if f.get("mention_date") else "") if x)[:200] or sid
            parution = _date(f.get("date_parution"))
            statut = {"manquant": "manquant", "lacune": "lacune", "attendu": "attendu"}.get(_plier(f.get("statut")), "arrive")
            note = " ; ".join(x for x in (f.get("titre"), f.get("note")) if x) or None
            chiffres = "".join(c for c in (f.get("numero") or "") if c.isdigit())
            cur.execute("INSERT INTO periodiques_numeros (abonnement_id, sequence_no, label, val_x, statut, date_prevue, "
                        "date_reception, note) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                        (abonnement, sequence, libelle, int(chiffres) if chiffres and len(chiffres) < 9 else None,
                         statut, parution, parution if statut == "arrive" else None, note))
            ident = cur.lastrowid
            self.conn.commit()
            _map(self.conn, "fascicule", cle, ident)
            v["charges"] += 1
        cur.close()

    # ── Exemplaires ───────────────────────────────────────────────────────────

    def _iter_exemplaires(self):
        if "exemplaires.csv" in self.p.noms:
            for e in self.p.lignes("exemplaires.csv"):
                locaux = {}
                if e.get("champs_locaux"):
                    try:
                        locaux = json.loads(e["champs_locaux"])
                    except ValueError:
                        locaux = {"Champs locaux d'origine": e["champs_locaux"]}
                termes = [tuple(t.split("|", 1)) for t in (e.get("termes") or "").split("§") if "|" in t]
                pret = e.get("pret_possible"); resa = e.get("reservable")
                yield ExemplairePivot(
                    code_barres=e.get("code_barres", ""), notice_source_id=e.get("notice_source_id", ""),
                    source_id=e.get("source_id") or e.get("code_barres"), fascicule_source_id=e.get("fascicule_source_id") or None,
                    site_code=e.get("site_code") or None, localisation_code=e.get("localisation_code") or None,
                    localisation_libelle=e.get("localisation_libelle") or None, section=e.get("section") or None,
                    cote=e.get("cote") or None, cote_type=e.get("cote_type") or None,
                    type_exemplaire=e.get("type_exemplaire") or None, statut=e.get("statut") or None,
                    pret_possible=int(pret) if pret in ("0", "1") else None, reservable=int(resa) if resa in ("0", "1") else None,
                    date_acquisition=e.get("date_acquisition") or None, prix=e.get("prix") or None, note=e.get("note") or None,
                    note_interne=e.get("note_interne") or None, code_statistique=e.get("code_statistique") or None,
                    origine_acquisition=e.get("proprietaire") or None, code_gestion=e.get("code_gestion") or None,
                    numero_inventaire=e.get("numero_inventaire") or None, tomaison=e.get("tomaison") or None,
                    zone_locale_1=e.get("zone_locale_1") or None, zone_locale_2=e.get("zone_locale_2") or None,
                    zone_locale_3=e.get("zone_locale_3") or None, date_derniere_circulation=e.get("date_derniere_circulation") or None,
                    termes=termes, champs_locaux=locaux)
        elif self.p.manifest.get("exemplaires_en_995") or not self.p.manifest.get("comptages", {}).get("exemplaires"):
            correspondance = dict(self.r.get("exemplaires_995") or {})
            correspondance.update(self.p.manifest.get("correspondance_995") or {})
            yield from self.p.exemplaires_995(correspondance)

    def decision_collision(self, entite: str, source_id: str, valeur: str, cible_id: int, base_cible, meme: bool | None = None):
        """Rend la valeur à écrire, ou None si la ligne attend une décision ou a été écartée."""
        politique = self.r["collisions"]["code_barres" if entite == "code_barres" else "numero_carte"]
        cur = self.conn.cursor()
        cur.execute("SELECT decision, nouvelle_valeur FROM reprise_collisions WHERE base_id=%s AND entite=%s AND source_id=%s",
                    (self.base["id"], entite, source_id))
        ligne = cur.fetchone()
        if not ligne:
            cur.execute("INSERT INTO reprise_collisions (base_id, base_code, entite, valeur, source_id, cible_id, base_cible, "
                        "meme_identite, decision, decide_par, decide_le) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (self.base["id"], self.base["code"], entite, valeur[:100], source_id, cible_id, base_cible,
                         None if meme is None else int(meme), "prefixer" if politique == "prefixer" else None,
                         "réglage de la campagne" if politique == "prefixer" else None,
                         datetime.datetime.now() if politique == "prefixer" else None))
            self.conn.commit()
            decision, nouvelle = ("prefixer" if politique == "prefixer" else None), None
        else:
            decision, nouvelle = ligne
            if decision is None and politique == "prefixer":
                decision = "prefixer"
        cur.close()
        if decision == "prefixer":
            return f"{self.prefixe}-{valeur}"
        if decision == "nouvelle_valeur":
            return nouvelle
        return None

    def _motif_collision(self, entite: str, source_id: str, valeur: str) -> tuple[str, str]:
        cur = self.conn.cursor()
        cur.execute("SELECT decision FROM reprise_collisions WHERE base_id=%s AND entite=%s AND source_id=%s",
                    (self.base["id"], entite, source_id))
        ligne = cur.fetchone()
        cur.close()
        nom = "code-barres" if entite == "code_barres" else "numéro de carte"
        if ligne and ligne[0] == "ecarter":
            return "collision_ecartee", f"{nom} « {valeur} » déjà pris : ligne écartée par décision"
        if ligne and ligne[0] == "meme_compte":
            return "collision_meme_compte", f"{nom} « {valeur} » déjà pris : rattaché au compte existant par décision"
        return "collision", f"{nom} « {valeur} » déjà pris : décision attendue au relevé des collisions"

    def _base_de(self, entite_map: str, cible_id: int):
        cur = self.conn.cursor()
        cur.execute("SELECT base FROM migration_map WHERE entite=%s AND target_id=%s LIMIT 1", (entite_map, cible_id))
        ligne = cur.fetchone()
        cur.close()
        return ligne[0] if ligne else None

    def etape_exemplaires(self) -> None:
        v = self.volumes["exemplaires"]
        cur = self.conn.cursor()
        vus = set()
        for rang, ex in enumerate(self._iter_exemplaires(), start=1):
            v["source"] += 1
            if rang % 200 == 0:
                self.progres("exemplaires", rang)
            sid = str(ex.source_id or "").strip()
            code_barres = (ex.code_barres or "").strip()
            if not code_barres:
                self.anomalie("rejet", "exemplaires", sid, "sans_code_barres", "exemplaire sans code-barres")
                continue
            if sid in vus:
                self.anomalie("rejet", "exemplaires", sid, "identifiant_double", "identifiant d'exemplaire présent deux fois dans le paquet")
                continue
            vus.add(sid)
            cle = self.cle("i", sid)
            if _mapped(self.conn, "exemplaire", cle):
                v["existants"] += 1
                continue
            notice_id = _mapped(self.conn, "notice", self.cle(ex.notice_source_id)) if ex.notice_source_id else None
            if not notice_id:
                self.anomalie("rejet", "exemplaires", code_barres, "notice_introuvable",
                              f"exemplaire orphelin : notice d'origine « {ex.notice_source_id or '—'} » absente de la reprise")
                continue
            statut_source = ex.statut
            statut = self.correspondance("statut_exemplaire", statut_source, "disponible" if not statut_source else None)
            if statut not in STATUTS_EXEMPLAIRE:
                self.anomalie("rejet", "exemplaires", code_barres, "statut_inconnu",
                              f"statut « {statut_source} » sans correspondance : à régler dans la famille statut_exemplaire")
                continue
            # Collision : code-barres déjà porté par un autre exemplaire, de cette base ou d'une autre.
            ecrit = code_barres
            cur.execute("SELECT id FROM exemplaires WHERE code_barres=%s LIMIT 1", (code_barres,))
            pris = cur.fetchone()
            if pris:
                ecrit = self.decision_collision("code_barres", sid, code_barres, pris[0], self._base_de("exemplaire", pris[0]))
                if not ecrit:
                    code, motif = self._motif_collision("code_barres", sid, code_barres)
                    self.anomalie("rejet", "exemplaires", code_barres, code, motif)
                    continue
                cur.execute("SELECT id FROM exemplaires WHERE code_barres=%s LIMIT 1", (ecrit,))
                if cur.fetchone():
                    self.anomalie("rejet", "exemplaires", code_barres, "collision", f"code-barres de remplacement « {ecrit} » déjà pris")
                    continue
            site_id = self.site(ex.site_code)
            numero = _mapped(self.conn, "fascicule", self.cle("f", ex.fascicule_source_id)) if ex.fascicule_source_id else None
            if ex.fascicule_source_id and not numero:
                self.anomalie("rejet", "exemplaires", code_barres, "fascicule_introuvable",
                              f"fascicule d'origine « {ex.fascicule_source_id} » absent de la reprise")
                continue
            if numero and not ex.tomaison:
                cur.execute("SELECT label FROM periodiques_numeros WHERE id=%s", (numero,))
                libelle = cur.fetchone()
                ex.tomaison = (libelle[0] or "")[:50] if libelle else None
            ex.code_barres, ex.statut = ecrit, statut
            ex.section = self.correspondance("section", ex.section, ex.section)
            type_cote = ex.cote_type or self.correspondance("type_cote", ex.type_exemplaire) or self.correspondance("type_cote", ex.section)
            ex.cote_type = type_cote
            ex.type_exemplaire = self.correspondance("type_exemplaire", ex.type_exemplaire, ex.type_exemplaire)
            if ecrit != code_barres:
                ex.champs_locaux = {**(ex.champs_locaux or {}), "Code-barres d'origine": code_barres}
            arbre = self.localisation(site_id, ex.localisation_code, ex.localisation_libelle)
            try:
                ident = loaders.load_exemplaire(self.conn, ex, notice_id, loc_map=arbre, site_id=site_id, cle=cle,
                                                numero_periodique_id=numero)
            except Exception as e:
                self.conn.rollback()
                self.anomalie("rejet", "exemplaires", code_barres, "refus_base", f"refus de la base : {str(e)[:300]}")
                continue
            _map(self.conn, "exemplaire_item", self.cle("cb", code_barres), ident)
            for thesaurus, terme in ex.termes:
                cur.execute("INSERT IGNORE INTO exemplaire_thesaurus (exemplaire_id, terme_id) VALUES (%s,%s)",
                            (ident, self.terme(thesaurus, terme)))
            self.conn.commit()
            v["charges"] += 1
        cur.close()

    # ── Lecteurs ──────────────────────────────────────────────────────────────

    def _type_abonnement(self, nom) -> int | None:
        nom = (nom or "").strip()
        if not nom:
            return None
        nom = self.correspondance("type_abonnement", nom, nom)
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM types_abonnement WHERE nom=%s LIMIT 1", (nom,))
        ligne = cur.fetchone()
        if ligne:
            cur.close()
            return ligne[0]
        cur.execute("INSERT INTO types_abonnement (nom) VALUES (%s)", (nom[:100],))
        ident = cur.lastrowid
        self.conn.commit()
        cur.close()
        _map(self.conn, "type_abonnement", loaders._cle(self.cle("ta", nom)), ident)
        self.avertir_une_fois("usagers", f"abonnement {nom}", "abonnement_cree",
                              f"type d'abonnement « {nom} » créé avec les quotas par défaut : à vérifier à l'écran")
        return ident

    def etape_usagers(self) -> None:
        v = self.volumes["usagers"]
        cur = self.conn.cursor()
        vus = set()
        for rang, u in enumerate(self.p.lignes("usagers.csv"), start=1):
            v["source"] += 1
            sid = u.get("source_id") or u.get("numero_carte")
            carte = u.get("numero_carte") or ""
            if not sid:
                self.anomalie("rejet", "usagers", f"ligne {rang} : {u.get('nom', '')}", "sans_numero_carte",
                              "lecteur sans identifiant ni numéro de carte")
                continue
            if sid in vus:
                self.anomalie("rejet", "usagers", sid, "identifiant_double", "identifiant de lecteur présent deux fois dans le paquet")
                continue
            vus.add(sid)
            cle = self.cle(sid)
            if _mapped(self.conn, "usager", cle):
                v["existants"] += 1
                continue
            if not (u.get("nom") or u.get("raison_sociale")):
                self.anomalie("rejet", "usagers", carte or sid, "sans_nom", "lecteur sans nom")
                continue
            ecrit = carte or f"{self.prefixe}-{sid}"
            if not carte:
                self.anomalie("avertissement", "usagers", sid, "sans_carte", f"lecteur sans numéro de carte : numéro {ecrit} attribué")
            naissance = u.get("date_naissance") or (f"{u['annee_naissance']}-01-01" if str(u.get("annee_naissance") or "").isdigit() else "")
            cur.execute("SELECT id, nom, prenom, date_naissance FROM usagers WHERE numero=%s LIMIT 1", (ecrit,))
            pris = cur.fetchone()
            if pris:
                meme = _plier(pris[1]) == _plier(u.get("nom")) and _plier(pris[2]) == _plier(u.get("prenom"))
                remplacement = self.decision_collision("numero_carte", sid, carte, pris[0], self._base_de("usager", pris[0]), meme)
                decision = self._decision("numero_carte", sid)
                if decision == "meme_compte":
                    _map(self.conn, "usager", cle, pris[0])
                    _map(self.conn, "usager_carte", self.cle("carte", carte), pris[0])
                    self._inscription(pris[0], u)
                    v["rapprochees"] += 1
                    continue
                if not remplacement:
                    code, motif = self._motif_collision("numero_carte", sid, carte)
                    self.anomalie("rejet", "usagers", carte, code, motif)
                    continue
                ecrit = remplacement
            categorie = u.get("categorie")
            type_usager = u.get("type_usager") or self.correspondance("type_usager", categorie, "individuel")
            statut = u.get("statut_lecteur")
            actif = self.correspondance("actif_lecteur", statut)
            actif = int(actif) if str(actif or "").isdigit() else (int(u["actif"]) if u.get("actif") in ("0", "1") else 1)
            locaux = {}
            if u.get("champs_locaux"):
                try:
                    locaux = json.loads(u["champs_locaux"])
                except ValueError:
                    locaux = {"Champs locaux d'origine": u["champs_locaux"]}
            if u.get("telephone2"):
                locaux["Second téléphone"] = u["telephone2"]
            if statut:
                locaux["Statut d'origine"] = statut
            if categorie:
                locaux["Catégorie d'origine"] = categorie
            if ecrit != carte and carte:
                locaux["Numéro de carte d'origine"] = carte
            if u.get("annee_naissance") and not u.get("date_naissance"):
                locaux["Date de naissance"] = "année seule dans la source, 1er janvier écrit par convention"
            abonnement = self._type_abonnement(self.correspondance("categorie", categorie) or u.get("type_abonnement") or categorie)
            sexe = self.correspondance("sexe", u.get("sexe"), u.get("sexe"))
            site_id = self.site(u.get("site_code"))
            pivot = UsagerPivot(
                source_id=cle, numero_carte=ecrit, nom=(u.get("nom") or u.get("raison_sociale")), prenom=u.get("prenom") or None,
                email=u.get("email") or None, type_usager=type_usager,
                raison_sociale=u.get("raison_sociale") or (u.get("nom") if type_usager == "collectivite" else None),
                date_naissance=naissance or None, sexe=sexe or None, telephone=u.get("telephone") or None,
                adresse=u.get("adresse") or None, complement=u.get("complement") or None,
                code_postal=u.get("code_postal") or None, ville=u.get("ville") or None, pays=u.get("pays") or None,
                csp=self.correspondance("csp", u.get("csp"), u.get("csp")) or None, code_quartier=u.get("code_quartier") or None,
                etablissement=u.get("etablissement") or None, classe=u.get("classe") or None, type_abonnement_id=abonnement,
                date_inscription=u.get("date_inscription") or None, date_expiration=u.get("date_expiration") or None,
                actif=actif, accept_mail=int(u["accept_mail"]) if u.get("accept_mail") in ("0", "1") else None,
                accept_sms=int(u["accept_sms"]) if u.get("accept_sms") in ("0", "1") else None,
                note=u.get("note") or None, champs_locaux=locaux)
            try:
                ident = loaders.load_usager(self.conn, pivot, site_id=site_id, cle=cle)
            except Exception as e:
                self.conn.rollback()
                self.anomalie("rejet", "usagers", carte or sid, "refus_base", f"refus de la base : {str(e)[:300]}")
                continue
            if carte:
                _map(self.conn, "usager_carte", self.cle("carte", carte), ident)
            self._inscription(ident, u, site_id, abonnement)
            v["charges"] += 1
        cur.close()

    def _decision(self, entite: str, source_id: str):
        cur = self.conn.cursor()
        cur.execute("SELECT decision FROM reprise_collisions WHERE base_id=%s AND entite=%s AND source_id=%s",
                    (self.base["id"], entite, source_id))
        ligne = cur.fetchone()
        cur.close()
        return ligne[0] if ligne else None

    def _inscription(self, usager_id: int, u: dict, site_id: int | None = None, abonnement: int | None = None) -> None:
        """L'échéance vit par site : une fusion ultérieure des comptes la garde lieu par lieu."""
        site_id = site_id or self.site(u.get("site_code"))
        if abonnement is None:
            abonnement = self._type_abonnement(u.get("type_abonnement") or u.get("categorie"))
        cur = self.conn.cursor()
        cur.execute("INSERT INTO usager_inscriptions (usager_id, site_id, type_abonnement_id, date_inscription, date_expiration, origine) "
                    "VALUES (%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE date_expiration=GREATEST(COALESCE(date_expiration,'1000-01-01'), "
                    "COALESCE(VALUES(date_expiration),'1000-01-01'))",
                    (usager_id, site_id, abonnement, _date(u.get("date_inscription")), _date(u.get("date_expiration")), self.base["code"]))
        self.conn.commit()
        cur.close()

    # ── Résolutions communes aux transactions ─────────────────────────────────

    def _cible_lecteur(self, ligne: dict) -> tuple[int | None, str]:
        sid, carte = ligne.get("usager_source_id"), ligne.get("numero_carte_usager")
        if sid:
            ident = _mapped(self.conn, "usager", self.cle(sid))
            if ident:
                return ident, self.cle(sid)
        if carte:
            ident = _mapped(self.conn, "usager_carte", self.cle("carte", carte))
            if ident:
                return ident, self.cle("carte", carte)
        return None, ""

    def _motif_lecteur(self, ligne: dict) -> tuple[str, str]:
        sid, carte = ligne.get("usager_source_id") or "", ligne.get("numero_carte_usager") or ""
        cur = self.conn.cursor()
        cur.execute("SELECT 1 FROM reprise_collisions WHERE base_id=%s AND entite='numero_carte' AND (source_id=%s OR valeur=%s) "
                    "AND (decision IS NULL OR decision='ecarter') LIMIT 1", (self.base["id"], sid or carte, carte or sid))
        en_collision = cur.fetchone()
        cur.close()
        if en_collision:
            return "lecteur_en_collision", f"lecteur « {carte or sid} » en collision de numéro de carte : décision attendue"
        return "lecteur_introuvable", f"lecteur « {carte or sid or '—'} » absent de la reprise"

    def _cible_exemplaire(self, ligne: dict) -> tuple[int | None, str]:
        sid, cb = ligne.get("exemplaire_source_id"), ligne.get("code_barres_exemplaire")
        if sid:
            ident = _mapped(self.conn, "exemplaire", self.cle("i", sid))
            if ident:
                return ident, self.cle("i", sid)
        if cb:
            ident = _mapped(self.conn, "exemplaire_item", self.cle("cb", cb))
            if ident:
                return ident, self.cle("cb", cb)
        return None, ""

    # ── Prêts, réservations, historique, amendes ──────────────────────────────

    def etape_prets(self) -> None:
        v = self.volumes["prets"]
        for ligne in self.p.lignes("prets_en_cours.csv"):
            v["source"] += 1
            nom = ligne.get("code_barres_exemplaire") or ligne.get("exemplaire_source_id") or ligne.get("source_id")
            cle = self.cle("p", nom)
            if _mapped(self.conn, "pret", cle):
                v["existants"] += 1
                continue
            exemplaire, _ = self._cible_exemplaire(ligne)
            if not exemplaire:
                self.anomalie("rejet", "prets", nom, "exemplaire_introuvable", f"prêt d'un exemplaire « {nom} » absent de la reprise")
                continue
            lecteur, _ = self._cible_lecteur(ligne)
            if not lecteur:
                code, motif = self._motif_lecteur(ligne)
                self.anomalie("rejet", "prets", nom, code, motif)
                continue
            pivot = PretPivot(exemplaire_code_barres=nom, usager_source_id="", date_pret=ligne.get("date_pret"),
                              date_retour_prevue=ligne.get("date_retour_prevue"),
                              nb_prolongations=int(ligne["nb_prolongations"]) if str(ligne.get("nb_prolongations") or "").isdigit() else 0)
            try:
                loaders.load_pret_complet(self.conn, cle, exemplaire, lecteur, pivot, self.site(ligne.get("site_code")))
                v["charges"] += 1
            except DonneeSourceIncomplete as motif:
                self.anomalie("rejet", "prets", nom, "incomplet", str(motif))

    def etape_reservations(self) -> None:
        v = self.volumes["reservations"]
        for ligne in self.p.lignes("reservations.csv"):
            v["source"] += 1
            nom = ligne.get("source_id") or f"{ligne.get('numero_carte_usager')}/{ligne.get('notice_source_id')}"
            cle_map = loaders._cle(self.cle("r", nom))
            if _mapped(self.conn, "reservation", cle_map):
                v["existants"] += 1
                continue
            lecteur, cle_lecteur = self._cible_lecteur(ligne)
            if not lecteur:
                code, motif = self._motif_lecteur(ligne)
                self.anomalie("rejet", "reservations", nom, code, motif)
                continue
            # Le lecteur rapproché par sa carte passe par la même table : on la lui donne sous la clé attendue.
            if not _mapped(self.conn, "usager", cle_lecteur):
                _map(self.conn, "usager", cle_lecteur, lecteur)
            exemplaire, cle_exemplaire = self._cible_exemplaire(ligne)
            if ligne.get("code_barres_exemplaire") and not exemplaire:
                self.anomalie("avertissement", "reservations", nom, "exemplaire_attribue_absent",
                              f"exemplaire attribué « {ligne['code_barres_exemplaire']} » absent : réservation reprise sur la notice")
            priorite = int(ligne["priorite"]) if str(ligne.get("priorite") or "").isdigit() else None
            notice_id = _mapped(self.conn, "notice", self.cle(ligne.get("notice_source_id"))) if ligne.get("notice_source_id") else None
            if priorite is not None and notice_id:
                # Sur une notice fusionnée, deux files se rejoignent : le second arrivé prend la fin.
                cur = self.conn.cursor()
                cur.execute("SELECT 1 FROM reservations WHERE notice_id=%s AND priorite=%s AND statut NOT IN ('annulee','expiree','honoree') LIMIT 1",
                            (notice_id, priorite))
                if cur.fetchone():
                    priorite = None
                cur.close()
            cur_locaux = {}
            pivot = ReservationPivot(
                source_id=self.cle("r", nom), usager_source_id=cle_lecteur,
                notice_source_id=self.cle(ligne.get("notice_source_id")) if ligne.get("notice_source_id") else None,
                exemplaire_source_id=cle_exemplaire or None, statut=ligne.get("statut") or None, priorite=priorite,
                date_resa=ligne.get("date_resa") or None, date_disponible=ligne.get("date_disponible") or None,
                date_expiration=ligne.get("date_expiration") or None, notes=ligne.get("note") or None, champs_locaux=cur_locaux)
            try:
                ident = loaders.load_reservation(self.conn, pivot, site_id=self.site(ligne.get("site_code")))
            except DonneeSourceIncomplete as motif:
                self.anomalie("rejet", "reservations", nom, "incomplet", str(motif))
                continue
            cur = self.conn.cursor()
            cur.execute("SELECT statut, exemplaire_id FROM reservations WHERE id=%s", (ident,))
            statut, ex_resa = cur.fetchone()
            if statut == "disponible" and ex_resa:
                cur.execute("UPDATE exemplaires SET statut='reservee' WHERE id=%s AND statut='disponible'", (ex_resa,))
            cur.execute("SELECT COUNT(*) FROM migration_map WHERE entite='reservation' AND target_id=%s", (ident,))
            if cur.fetchone()[0] > 1:
                self.anomalie("avertissement", "reservations", nom, "demande_reunie",
                              f"même lecteur et même document qu'une autre demande : réunie à la réservation n° {ident}")
            self.conn.commit()
            cur.close()
            v["charges"] += 1

    def _retention_mois(self) -> int:
        cur = self.conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='retention_prets_mois'")
        ligne = cur.fetchone()
        cur.close()
        return int(ligne[0]) if ligne and str(ligne[0]).strip().isdigit() else 2

    def etape_historique(self) -> None:
        """Historique des prêts : la même rétention que la purge du produit.

        L'identité du lecteur ne reste liée au prêt que si le lecteur l'a demandé, ou tant que
        le prêt est plus récent que la rétention réglée (`retention_prets_mois`). Au-delà, le
        mouvement est repris anonyme : il compte dans l'activité sans rien dire de personne.
        Le dernier emprunteur n'est qu'une identité : passé la rétention, il n'est pas écrit.
        """
        v = self.volumes["historique"]
        h = self.r["historique"]
        depuis = (h.get("depuis") or "").strip()
        limite = datetime.date.today() - datetime.timedelta(days=30 * self._retention_mois())
        for rang, ligne in enumerate(self.p.lignes("historique_prets.csv"), start=1):
            v["source"] += 1
            nature = ligne.get("nature") or "pret"
            nom = ligne.get("source_id") or f"{ligne.get('code_barres_exemplaire')}#{rang}"
            cle = loaders._cle(self.cle("h", nom))
            if _mapped(self.conn, "pret", cle):
                v["existants"] += 1
                continue
            date_pret, date_retour = _date(ligne.get("date_pret")), _date(ligne.get("date_retour"))
            reference = date_retour or date_pret
            if not reference:
                self.anomalie("rejet", "historique", nom, "sans_date", "mouvement sans date exploitable")
                continue
            if depuis and reference < depuis:
                v["hors_periode"] += 1
                continue
            if nature != "dernier_emprunteur" and not (date_pret and date_retour):
                self.anomalie("rejet", "historique", nom, "sans_date", "prêt archivé sans date d'emprunt ou de retour")
                continue
            exemplaire, cle_ex = self._cible_exemplaire(ligne)
            if not exemplaire:
                self.anomalie("rejet", "historique", nom, "exemplaire_introuvable", "exemplaire du mouvement absent de la reprise")
                continue
            conserver = _vrai(ligne.get("conserver_lecteur"))
            dans_retention = datetime.date.fromisoformat(reference) >= limite and h.get("reprendre_lecteur", True)
            lecteur, cle_lecteur = (None, "")
            if conserver or dans_retention:
                lecteur, cle_lecteur = self._cible_lecteur(ligne)
                if (ligne.get("usager_source_id") or ligne.get("numero_carte_usager")) and not lecteur:
                    v["lecteur_absent"] += 1
            if nature == "dernier_emprunteur" and not lecteur:
                v["hors_retention"] += 1
                continue
            site_id = self.site(ligne.get("site_code"))
            cur = self.conn.cursor()
            note = "Reprise : date de retour inconnue, date du dernier prêt reportée" if nature == "dernier_emprunteur" else None
            colonnes, marques, valeurs = loaders.pret_caracterisation.complement_insert(self.conn, lecteur, date_pret)
            prolongations = int(ligne["nb_prolongations"]) if str(ligne.get("nb_prolongations") or "").isdigit() else 0
            cur.execute("INSERT INTO prets (exemplaire_id, usager_id, site_pret_id, site_retour_id, date_pret, date_retour_prevue, "
                        f"date_retour_effective, statut, nb_prolongations, retour_reclame, sur_place, note{colonnes}) "
                        f"VALUES (%s,%s,%s,%s,%s,%s,%s,'rendu',%s,0,0,%s{marques})",
                        [exemplaire, lecteur, site_id, site_id, date_pret, reference, reference, prolongations, note] + valeurs)
            pret_id = cur.lastrowid
            if conserver and lecteur:
                # La purge épargne les prêts des lecteurs qui ont demandé à garder leur historique.
                cur.execute("UPDATE usagers SET opt_suggestions=1 WHERE id=%s", (lecteur,))
            if nature != "dernier_emprunteur":
                cur.execute("UPDATE exemplaires SET nb_prets_total=COALESCE(nb_prets_total,0)+1, date_derniere_circulation="
                            "GREATEST(COALESCE(date_derniere_circulation,'1000-01-01'),%s) WHERE id=%s", (date_pret, exemplaire))
            self.conn.commit()
            cur.close()
            _map(self.conn, "pret", cle, pret_id)
            if nature != "dernier_emprunteur":
                for genre, quand in (("pret", date_pret), ("retour", date_retour)):
                    loaders.load_evenement_circulation(self.conn, EvenementCirculationPivot(
                        exemplaire_source_id=cle_ex, type_evenement=genre, date_evenement=quand,
                        usager_source_id=cle_lecteur or None, source_id=self.cle("h", nom, genre)), site_id=site_id)
            v["charges"] += 1

    def etape_amendes(self) -> None:
        v = self.volumes["amendes"]
        cur = self.conn.cursor()
        for rang, ligne in enumerate(self.p.lignes("amendes.csv"), start=1):
            v["source"] += 1
            nom = ligne.get("source_id") or f"{ligne.get('numero_carte_usager')}#{rang}"
            cle = loaders._cle(self.cle("a", nom))
            if _mapped(self.conn, "amende", cle):
                v["existants"] += 1
                continue
            lecteur, _ = self._cible_lecteur(ligne)
            if not lecteur:
                code, motif = self._motif_lecteur(ligne)
                self.anomalie("rejet", "amendes", nom, code, motif)
                continue
            montant = loaders._prix(ligne.get("montant"))
            if montant is None:
                self.anomalie("rejet", "amendes", nom, "montant_illisible", f"montant illisible : {ligne.get('montant') or '—'}")
                continue
            note = " ; ".join(x for x in (ligne.get("motif"), f"Date d'origine : {ligne['date_creation']}" if ligne.get("date_creation") else "",
                                          f"Exemplaire : {ligne['code_barres_exemplaire']}" if ligne.get("code_barres_exemplaire") else "") if x)
            cur.execute("INSERT INTO amendes (usager_id, jours_retard, montant, statut, note) VALUES (%s,0,%s,'en_cours',%s)",
                        (lecteur, montant, note or None))
            ident = cur.lastrowid
            self.conn.commit()
            _map(self.conn, "amende", cle, ident)
            v["charges"] += 1
        cur.close()

    # ── Autorités et contrôle ─────────────────────────────────────────────────

    def etape_autorites(self) -> None:
        if not self.r["autorites"].get("deriver", True):
            return
        from services import autorites_backfill
        bilan = autorites_backfill.backfill(self.conn, base=self.base["code"],
                                            marqueurs_rameau=self.r["autorites"].get("rameau_marqueurs"))
        v = self.volumes["autorites"]
        v["zones_traitees"] = bilan["zones_traitees"]
        v["creees"] = bilan["autorites_creees"]
        v["liens"] = bilan["liens"]

    def etape_controle(self) -> list[dict]:
        """Vérifie en base chaque lien attendu de cette base. Rien ne vient des compteurs de
        l'exécution : un contrôle qui relirait ce que le chargeur croit avoir fait ne prouverait rien."""
        code = self.base["code"]
        cur = self.conn.cursor()

        def nombre(sql, *params):
            cur.execute(sql, params)
            ligne = cur.fetchone()
            return int(ligne[0] or 0) if ligne else 0

        controles = []

        def lien(libelle: str, total: int, orphelins: int):
            controles.append({"lien": libelle, "attendus": total, "etablis": total - orphelins, "manquants": orphelins,
                              "ok": orphelins == 0})

        m = "FROM migration_map m "
        ou = "WHERE m.base=%s AND m.entite=%s"
        lien("Notice reprise présente au catalogue", nombre(f"SELECT COUNT(*) {m}{ou}", code, "notice"),
             nombre(f"SELECT COUNT(*) {m}LEFT JOIN notices n ON n.id=m.target_id {ou} AND n.id IS NULL", code, "notice"))
        lien("Exemplaire rattaché à une notice", nombre(f"SELECT COUNT(*) {m}{ou}", code, "exemplaire"),
             nombre(f"SELECT COUNT(*) {m}LEFT JOIN exemplaires e ON e.id=m.target_id LEFT JOIN notices n ON n.id=e.notice_id "
                    f"{ou} AND n.id IS NULL", code, "exemplaire"))
        lien("Fascicule rattaché à son abonnement et à son titre", nombre(f"SELECT COUNT(*) {m}{ou}", code, "fascicule"),
             nombre(f"SELECT COUNT(*) {m}LEFT JOIN periodiques_numeros f ON f.id=m.target_id "
                    f"LEFT JOIN periodiques_abonnements a ON a.id=f.abonnement_id LEFT JOIN notices n ON n.id=a.notice_id "
                    f"{ou} AND n.id IS NULL", code, "fascicule"))
        attendus_ex = sum(1 for e in self.p.lignes("exemplaires.csv") if e.get("fascicule_source_id"))
        etablis_ex = nombre(f"SELECT COUNT(*) {m}JOIN exemplaires e ON e.id=m.target_id "
                            f"JOIN periodiques_numeros f ON f.id=e.numero_periodique_id {ou}", code, "exemplaire")
        rejets_ex = self._rejets_fascicule()
        lien("Exemplaire de fascicule rattaché au fascicule", attendus_ex, max(attendus_ex - etablis_ex - rejets_ex, 0))
        lien("Prêt rattaché à un exemplaire", nombre(f"SELECT COUNT(*) {m}{ou}", code, "pret"),
             nombre(f"SELECT COUNT(*) {m}LEFT JOIN prets p ON p.id=m.target_id LEFT JOIN exemplaires e ON e.id=p.exemplaire_id "
                    f"{ou} AND e.id IS NULL", code, "pret"))
        lien("Prêt en cours rattaché à un lecteur",
             nombre(f"SELECT COUNT(*) {m}JOIN prets p ON p.id=m.target_id {ou} AND p.statut='en_cours'", code, "pret"),
             nombre(f"SELECT COUNT(*) {m}JOIN prets p ON p.id=m.target_id LEFT JOIN usagers u ON u.id=p.usager_id "
                    f"{ou} AND p.statut='en_cours' AND u.id IS NULL", code, "pret"))
        lien("Prêt en cours : exemplaire à l'état prêté",
             nombre(f"SELECT COUNT(*) {m}JOIN prets p ON p.id=m.target_id {ou} AND p.statut='en_cours'", code, "pret"),
             nombre(f"SELECT COUNT(*) {m}JOIN prets p ON p.id=m.target_id JOIN exemplaires e ON e.id=p.exemplaire_id "
                    f"{ou} AND p.statut='en_cours' AND e.statut<>'pretee'", code, "pret"))
        lien("Réservation rattachée à un lecteur et une notice", nombre(f"SELECT COUNT(*) {m}{ou}", code, "reservation"),
             nombre(f"SELECT COUNT(*) {m}LEFT JOIN reservations r ON r.id=m.target_id LEFT JOIN usagers u ON u.id=r.usager_id "
                    f"LEFT JOIN notices n ON n.id=r.notice_id {ou} AND (u.id IS NULL OR n.id IS NULL)", code, "reservation"))
        lien("Lecteur porteur de son inscription par site", nombre(f"SELECT COUNT(DISTINCT m.target_id) {m}{ou}", code, "usager"),
             nombre(f"SELECT COUNT(DISTINCT m.target_id) {m}LEFT JOIN usager_inscriptions i ON i.usager_id=m.target_id {ou} AND i.id IS NULL", code, "usager"))
        if self.r["autorites"].get("deriver", True):
            from services import autorites_backfill
            codes = ",".join(f"'{c}'" for c in autorites_backfill.TYPE_BY_TAG)
            sans_vedette = ("NOT EXISTS (SELECT 1 FROM sous_zones s WHERE s.zone_id=z.id AND s.code='a' AND TRIM(s.valeur)<>'')")
            lien("Zone d'auteur ou de sujet liée à son autorité",
                 nombre(f"SELECT COUNT(DISTINCT z.id) {m}JOIN zones z ON z.notice_id=m.target_id {ou} AND z.code IN ({codes}) AND NOT {sans_vedette}", code, "notice"),
                 nombre(f"SELECT COUNT(DISTINCT z.id) {m}JOIN zones z ON z.notice_id=m.target_id "
                        f"LEFT JOIN zone_autorite_links l ON l.zone_id=z.id {ou} AND z.code IN ({codes}) AND NOT {sans_vedette} AND l.id IS NULL", code, "notice"))
        cur.close()

        # Rapprochement source et cible, catégorie par catégorie, contre le paquet relu.
        rapprochement = []
        for entite, c in self.volumes.items():
            if "source" not in c:
                continue
            traites = sum(c[k] for k in ("charges", "existants", "rapprochees", "rejets", "hors_periode", "hors_retention"))
            rapprochement.append({"entite": entite, "source": c["source"], "traites": traites, "ecart": c["source"] - traites})
        for entite, nom in (("usagers", "usagers.csv"), ("prets", "prets_en_cours.csv"), ("reservations", "reservations.csv"),
                            ("fascicules", "fascicules.csv"), ("exemplaires", "exemplaires.csv")):
            attendu = (self.p.manifest.get("comptages") or {}).get(nom.rsplit(".", 1)[0])
            if attendu is not None and entite in self.volumes and self.volumes[entite]["source"] != attendu:
                rapprochement.append({"entite": f"{entite} (manifeste)", "source": attendu,
                                      "traites": self.volumes[entite]["source"], "ecart": attendu - self.volumes[entite]["source"]})
        self.rapprochement = rapprochement
        return controles

    def _rejets_fascicule(self) -> int:
        self.vider_tampon()
        cur = self.conn.cursor()
        cur.execute("SELECT source_id FROM reprise_anomalies WHERE compte_rendu_id=%s AND nature='rejet' AND entite='exemplaires'", (self.cr,))
        rejetes = {r[0] for r in cur.fetchall()}
        cur.close()
        return sum(1 for e in self.p.lignes("exemplaires.csv") if e.get("fascicule_source_id") and e.get("code_barres") in rejetes)


def executer(conn, base: dict, mode: str, lance_par: str, etapes=None, interroger=None, progres=None) -> int:
    """Joue une base de bout en bout et conserve son compte rendu. Rend le n° du compte rendu."""
    r = module_reglages.lire(conn)
    cur = conn.cursor()
    cur.execute("INSERT INTO reprise_comptes_rendus (base_id, base_code, mode, lance_par, paquet_empreinte) VALUES (%s,%s,%s,%s,%s)",
                (base["id"], base["code"], mode, lance_par, base.get("paquet_empreinte")))
    cr = cur.lastrowid
    conn.commit()
    jeton = loaders.base_courante.set(base["code"])
    try:
        with Paquet(base["paquet_chemin"]) as p:
            reprise = Reprise(conn, base, r, cr, p, interroger=interroger, progres=progres)
            for etape in (etapes or ETAPES):
                reprise.progres(etape, 0)
                if etape == "controle":
                    continue
                getattr(reprise, f"etape_{etape}")()
                reprise.vider_tampon()
            controles = reprise.etape_controle()
            reprise.vider_tampon()
            volumes = {k: dict(v) for k, v in reprise.volumes.items()}
            ecarts = [x for x in reprise.rapprochement if x["ecart"]]
            ko = [c for c in controles if not c["ok"]]
            cur.execute("SELECT COUNT(*) FROM reprise_anomalies WHERE compte_rendu_id=%s AND nature='rejet'", (cr,))
            rejets = cur.fetchone()[0]
            statut = "ecart" if (ecarts or ko) else ("termine_avec_rejets" if rejets else "termine")
            cur.execute("UPDATE reprise_comptes_rendus SET statut=%s, volumes=%s, controles=%s, fin=NOW() WHERE id=%s",
                        (statut, json.dumps(volumes, ensure_ascii=False),
                         json.dumps({"liens": controles, "rapprochement": reprise.rapprochement}, ensure_ascii=False), cr))
            conn.commit()
    except Exception as e:
        conn.rollback()
        logger.exception("[reprise] base %s", base["code"])
        cur.execute("UPDATE reprise_comptes_rendus SET statut='echec', message=%s, fin=NOW() WHERE id=%s", (str(e)[:1000], cr))
        conn.commit()
        raise
    finally:
        loaders.base_courante.reset(jeton)
        cur.close()
    return cr


# ── Reprise à blanc : vider une base pour la rejouer ──────────────────────────

_ORDRE_VIDAGE = (
    ("amende", "amendes"), ("circulation", "circulation_log"), ("reservation", "reservations"), ("pret", "prets"),
    ("exemplaire", "exemplaires"), ("fascicule", "periodiques_numeros"), ("etat_collection", "periodiques_etat_collection"),
    ("abonnement", "periodiques_abonnements"), ("usager", "usagers"),
)


def vider(conn, base: dict) -> dict:
    """Retire ce que cette base a écrit, d'après la table de correspondance et elle seule.

    Une ligne qu'aucune correspondance ne désigne n'est jamais touchée. Une notice, un
    abonnement ou un lecteur partagés avec une autre base restent. Les décisions de collision
    et les comptes rendus restent aussi : le rejeu suivant applique les mêmes décisions.
    """
    if base.get("cloturee"):
        raise ValueError("Cette base est close : sa reprise définitive ne se vide plus.")
    code = base["code"]
    cur = conn.cursor()
    bilan = {}

    def partage(entite, cible):
        cur.execute("SELECT 1 FROM migration_map WHERE entite=%s AND target_id=%s AND (base IS NULL OR base<>%s) LIMIT 1",
                    (entite, cible, code))
        return bool(cur.fetchone())

    for entite, table in _ORDRE_VIDAGE:
        cur.execute("SELECT DISTINCT target_id FROM migration_map WHERE base=%s AND entite=%s", (code, entite))
        cibles = [r[0] for r in cur.fetchall()]
        retires = 0
        for cible in cibles:
            if partage(entite, cible):
                continue
            if table == "usagers":
                cur.execute("DELETE FROM prets WHERE usager_id=%s AND statut='rendu' AND id IN "
                            "(SELECT target_id FROM (SELECT target_id FROM migration_map WHERE base=%s AND entite='pret') t)", (cible, code))
            cur.execute(f"DELETE FROM {table} WHERE id=%s", (cible,))
            retires += cur.rowcount
        bilan[entite] = retires
        conn.commit()

    cur.execute("SELECT DISTINCT target_id FROM migration_map WHERE base=%s AND entite='notice'", (code,))
    notices = [r[0] for r in cur.fetchall()]
    retirees = 0
    for notice_id in notices:
        if partage("notice", notice_id):
            # La notice reste pour une autre base : on enlève seulement la trace de provenance de celle-ci.
            cur.execute("DELETE z FROM zones z JOIN sous_zones s ON s.zone_id=z.id WHERE z.notice_id=%s AND z.code='035' AND s.valeur LIKE %s",
                        (notice_id, f"{base['prefixe']}:%"))
            continue
        cur.execute("SELECT 1 FROM exemplaires WHERE notice_id=%s LIMIT 1", (notice_id,))
        if cur.fetchone():
            continue  # un exemplaire saisi depuis la reprise protège sa notice
        cur.execute("DELETE FROM notices WHERE id=%s", (notice_id,))
        retirees += cur.rowcount
    bilan["notice"] = retirees
    cur.execute("DELETE FROM reprise_cles_notices WHERE base_id=%s", (base["id"],))
    cur.execute("SELECT source_id, target_id FROM migration_map WHERE base=%s AND entite='autorite'", (code,))
    for source_autorite, autorite_id in cur.fetchall():
        cur.execute("DELETE FROM autorites WHERE id=%s AND NOT EXISTS (SELECT 1 FROM zone_autorite_links l WHERE l.autorite_id=%s)",
                    (autorite_id, autorite_id))
        if cur.rowcount:
            continue
        # Une autre base s'en sert encore : elle en hérite, et son propre vidage la retirera.
        cur.execute("SELECT m.base FROM zone_autorite_links l JOIN zones z ON z.id=l.zone_id JOIN migration_map m "
                    "ON m.entite='notice' AND m.target_id=z.notice_id WHERE l.autorite_id=%s AND m.base<>%s LIMIT 1", (autorite_id, code))
        heritiere = cur.fetchone()
        if heritiere:
            cur.execute("UPDATE migration_map SET base=%s WHERE entite='autorite' AND source_id=%s", (heritiere[0], source_autorite))
    # Œuvres et expressions : retirées quand plus aucune notice ni expression d'une autre base ne s'y rattache.
    cur.execute("SELECT DISTINCT target_id FROM migration_map WHERE base=%s AND entite='oeuvre' "
                "ORDER BY target_id DESC", (code,))
    for (oeuvre_id,) in cur.fetchall():
        if partage("oeuvre", oeuvre_id):
            continue
        cur.execute("DELETE FROM autorites WHERE id=%s AND NOT EXISTS (SELECT 1 FROM notice_oeuvre n WHERE "
                    "n.autorite_id=%s OR n.expression_id=%s) AND NOT EXISTS (SELECT 1 FROM (SELECT oeuvre_id FROM autorites) e "
                    "WHERE e.oeuvre_id=%s) AND NOT EXISTS (SELECT 1 FROM zone_autorite_links l WHERE l.autorite_id=%s)",
                    (oeuvre_id, oeuvre_id, oeuvre_id, oeuvre_id, oeuvre_id))
    cur.execute("SELECT DISTINCT target_id FROM migration_map WHERE base=%s AND entite='terme'", (code,))
    for (terme_id,) in cur.fetchall():
        if not partage("terme", terme_id):
            cur.execute("DELETE FROM thesaurus_termes WHERE id=%s AND NOT EXISTS (SELECT 1 FROM exemplaire_thesaurus e WHERE e.terme_id=%s) "
                        "AND NOT EXISTS (SELECT 1 FROM (SELECT parent_id FROM thesaurus_termes) p WHERE p.parent_id=%s)",
                        (terme_id, terme_id, terme_id))
    cur.execute("SELECT target_id FROM migration_map WHERE base=%s AND entite='type_abonnement'", (code,))
    for (abonnement_id,) in cur.fetchall():
        if not partage("type_abonnement", abonnement_id):
            cur.execute("DELETE FROM types_abonnement WHERE id=%s AND NOT EXISTS (SELECT 1 FROM usagers u WHERE u.type_abonnement_id=%s)",
                        (abonnement_id, abonnement_id))
    cur.execute("SELECT target_id FROM migration_map WHERE base=%s AND entite='thesaurus'", (code,))
    for (thesaurus_id,) in cur.fetchall():
        if not partage("thesaurus", thesaurus_id):
            cur.execute("DELETE FROM thesaurus WHERE id=%s AND NOT EXISTS (SELECT 1 FROM thesaurus_termes t WHERE t.thesaurus_id=%s)",
                        (thesaurus_id, thesaurus_id))
    cur.execute("DELETE FROM migration_map WHERE base=%s", (code,))
    conn.commit()
    cur.close()
    try:
        import search_sync
        for notice_id in notices:
            try:
                search_sync.delete_notice(notice_id)
            except Exception:
                break
    except ImportError:
        pass
    return bilan
