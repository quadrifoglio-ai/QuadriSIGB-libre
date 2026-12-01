"""Prêt numérique en bibliothèque : prêt, retour anticipé, quotas, licences, expiration.

Le catalogue des titres acquis arrive par le flux ONIX (`pnb_service`). Ce module tient le
reste du circuit : le lecteur emprunte depuis le portail, le SIGB vérifie ses droits et les
licences, demande au hub la licence de lecture, puis compte le prêt jusqu'à son retour
anticipé ou à son échéance.

Deux modes, réglés à l'écran du prêt numérique :
- « dilicom » : le hub Dilicom du réseau, avec son GLN et son mot de passe. Les chemins des
  opérations et le nom du champ qui porte le lien de téléchargement se règlent aussi, pour
  suivre la spécification que Dilicom remet à chaque collectivité contractante ;
- « demonstration » : un hub fictif, sans échange réseau, qui rend des liens en example.org.
  Il sert à la formation et à la démonstration, jamais à un prêt réel.

Seule la bibliothèque désignée prête des livres numériques : ses exemplaires numériques
portent les licences, et l'inscription du lecteur dans cette bibliothèque peut être exigée.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Optional

import httpx

from services import pnb_service

PARAMETRES = [
    ("pnb_mode", "dilicom", "Hub du prêt numérique : dilicom (réel) ou demonstration (fictif, sans échange)"),
    ("pnb_site_id", "", "Bibliothèque qui prête les livres numériques et porte leurs licences"),
    ("pnb_exiger_inscription_site", "1", "Le lecteur doit être inscrit dans la bibliothèque qui prête (0/1)"),
    ("pnb_quota_simultanes", "3", "Prêts numériques en cours au plus par lecteur"),
    ("pnb_quota_mensuel", "6", "Prêts numériques au plus par lecteur sur un mois glissant"),
    ("pnb_duree_jours", "21", "Durée d'un prêt numérique, en jours"),
    ("pnb_types_abonnement", "", "Types d'abonnement admis, numéros séparés par des virgules ; vide : tous"),
    ("pnb_acces", "DOWNLOAD", "Mode d'accès demandé au hub : DOWNLOAD ou STREAMING"),
    ("pnb_localisation", "EX_SITU", "Lieu de lecture déclaré au hub : EX_SITU ou IN_SITU"),
    ("pnb_retour_reprise_minutes", "10", "Minutes avant de retenter un retour resté en cours chez le hub"),
    ("pnb_chemin_pret", "json/loanBook", "Opération de prêt du hub, relative à l'adresse de l'API"),
    ("pnb_chemin_retour", "json/endLoan", "Opération de retour anticipé du hub"),
    ("pnb_chemin_offres", "json/getOffers", "Opération qui liste les offres acquises et leurs licences"),
    ("pnb_champ_lien", "link", "Champ de la réponse de prêt qui porte le lien de téléchargement (chemin pointé)"),
]

MODES = ("dilicom", "demonstration")
# En démonstration, le lien mène à une page du SIGB qui explique ce que ferait le vrai lien : un
# lien vers un domaine fictif laisserait le lecteur, ou l'acheteur, devant un site introuvable.
DEMONSTRATION_LIEN = "/api/public/pnb/demonstration/{pret}"


class RefusPret(Exception):
    """Refus métier, lisible par le lecteur."""


class RefusDuHub(pnb_service.PnbError):
    """Le hub a répondu et refusé l'opération : aucune licence n'a été délivrée."""


def reglages(conn) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'pnb\\_%'")
    lus = {cle: (valeur or "") for cle, valeur in cur.fetchall()}
    cur.close()
    sortie = {cle: lus.get(cle, defaut) for cle, defaut, _ in PARAMETRES}
    sortie.update({cle: valeur for cle, valeur in lus.items() if cle not in sortie})
    return pnb_service.dechiffrer(sortie)


def _entier(valeur, defaut: int) -> int:
    try:
        return int(str(valeur).strip())
    except (TypeError, ValueError):
        return defaut


def site_preteur(cfg: dict) -> Optional[int]:
    valeur = (cfg.get("pnb_site_id") or "").strip()
    return int(valeur) if valeur.isdigit() else None


def actif(cfg: dict) -> bool:
    return cfg.get("pnb_actif") == "1"


# ── Hub ───────────────────────────────────────────────────────────────────────

def _chemin(objet, chemin: str):
    for morceau in (chemin or "").split("."):
        if not morceau:
            continue
        if isinstance(objet, list):
            objet = objet[int(morceau)] if morceau.isdigit() and int(morceau) < len(objet) else None
        elif isinstance(objet, dict):
            objet = objet.get(morceau)
        else:
            return None
    return objet


def _appel_hub(cfg: dict, operation: str, params: dict) -> dict:
    base, auth = pnb_service._client(cfg)
    url = f"{base}{pnb_service.API_PREFIX}/{operation.lstrip('/')}"
    try:
        r = httpx.get(url, params=params, auth=auth, timeout=30)
    except httpx.RequestError as e:
        raise pnb_service.PnbError(f"Hub injoignable : {str(e)[:200]}")
    if r.status_code != 200:
        raise pnb_service.PnbError(f"Le hub a répondu {r.status_code} à {operation}")
    try:
        donnees = r.json()
    except ValueError:
        raise pnb_service.PnbError(f"Réponse illisible du hub à {operation}")
    statut = donnees.get("returnStatus")
    if statut and statut not in ("OK", "WARNING"):
        raise RefusDuHub(f"Le hub refuse : {donnees.get('returnMessage') or statut}")
    return donnees


def demander_licence(cfg: dict, ex: dict, pret_ref: str, fin: datetime) -> str:
    """Demande au hub la licence de lecture d'un prêt. Rend le lien de téléchargement."""
    if cfg.get("pnb_mode") == "demonstration":
        return DEMONSTRATION_LIEN.format(pret=pret_ref)
    params = {
        "glnContractor": (cfg.get("pnb_gln") or "").strip(),
        "orderLineId": ex.get("pnb_order_line_id") or "",
        "ean13": ex.get("code_barres") or "",
        "accessMedium": cfg.get("pnb_acces") or "DOWNLOAD",
        "localization": cfg.get("pnb_localisation") or "EX_SITU",
        "loanEndDate": fin.strftime("%Y-%m-%dT%H:%M:%S"),
        "loanId": pret_ref,
    }
    if ex.get("pnb_gln_distributeur"):
        params["glnDistributor"] = ex["pnb_gln_distributeur"]
    reponse = _appel_hub(cfg, cfg.get("pnb_chemin_pret") or "json/loanBook", params)
    lien = _chemin(reponse, cfg.get("pnb_champ_lien") or "link")
    if not lien or not isinstance(lien, str):
        raise pnb_service.PnbError("Le hub n'a pas rendu de lien de téléchargement.")
    # Le lien devient un bouton du portail : seule une adresse https y entre, jamais javascript:.
    if not lien.strip().lower().startswith("https://"):
        raise pnb_service.PnbError(f"Le hub a rendu un lien qui n'est pas en https : {lien[:80]}")
    return lien.strip()


def restituer_licence(cfg: dict, pret: dict) -> None:
    if cfg.get("pnb_mode") == "demonstration" or pret.get("mode") == "demonstration":
        return
    _appel_hub(cfg, cfg.get("pnb_chemin_retour") or "json/endLoan", {
        "glnContractor": (cfg.get("pnb_gln") or "").strip(),
        "orderLineId": pret.get("order_line_id") or "",
        "loanId": pret["reference"],
    })


def lire_offres(cfg: dict) -> list:
    """Offres acquises : [{ean13, order_line_id, simultanes, prets_restants, fin_droits, gln_distributeur}]."""
    if cfg.get("pnb_mode") == "demonstration":
        return []
    reponse = _appel_hub(cfg, cfg.get("pnb_chemin_offres") or "json/getOffers",
                         {"glnContractor": (cfg.get("pnb_gln") or "").strip()})
    lignes = (reponse.get("offers") or reponse.get("orderLines") or reponse.get("offerLines") or [])
    sortie = []
    for ligne in lignes if isinstance(lignes, list) else []:
        ean = str(ligne.get("ean13") or ligne.get("ean") or "").strip()
        if not ean:
            continue
        sortie.append({
            "ean13": ean,
            "order_line_id": str(ligne.get("orderLineId") or ligne.get("id") or ""),
            "simultanes": _entier(ligne.get("nbSimultaneousUsers") or ligne.get("simultaneousUsers"), 0) or None,
            "prets_restants": _entier(ligne.get("nbLoansRemaining") or ligne.get("loansRemaining"), -1),
            "fin_droits": str(ligne.get("endOfRightsDate") or ligne.get("rightsEndDate") or "")[:10] or None,
            "gln_distributeur": str(ligne.get("glnDistributor") or ""),
        })
    return sortie


# ── Droits du lecteur ─────────────────────────────────────────────────────────

def _inscrit_au_site(cur, usager_id: int, site_id: int) -> bool:
    cur.execute("SELECT 1 FROM usagers WHERE id=%s AND site_id=%s "
                "UNION SELECT 1 FROM usager_cartes WHERE usager_id=%s AND site_id=%s AND actif=1 "
                "AND (date_expiration IS NULL OR date_expiration >= CURDATE()) "
                "UNION SELECT 1 FROM usager_inscriptions WHERE usager_id=%s AND site_id=%s "
                "AND (date_expiration IS NULL OR date_expiration >= CURDATE()) LIMIT 1",
                (usager_id, site_id) * 3)
    return cur.fetchone() is not None


def droits(conn, usager_id: int, cfg: Optional[dict] = None) -> dict:
    """Ce que le lecteur peut emprunter maintenant, et pourquoi pas s'il ne le peut."""
    from routers.amendes import check_suspension_active
    from services import guichet_lecteur
    cfg = cfg or reglages(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, actif, date_expiration, type_abonnement_id FROM usagers WHERE id=%s", (usager_id,))
    lecteur = cur.fetchone()
    cur.execute("SELECT COUNT(*) AS n FROM prets_numeriques WHERE usager_id=%s "
                "AND statut IN ('en_cours','retour_en_cours')", (usager_id,))
    en_cours = cur.fetchone()["n"]
    cur.execute("SELECT COUNT(*) AS n FROM prets_numeriques WHERE usager_id=%s AND statut<>'echec' "
                "AND date_pret >= NOW() - INTERVAL 30 DAY", (usager_id,))
    ce_mois = cur.fetchone()["n"]
    simultanes = _entier(cfg.get("pnb_quota_simultanes"), 3)
    mensuel = _entier(cfg.get("pnb_quota_mensuel"), 6)
    motif = None
    site = site_preteur(cfg)
    if not actif(cfg):
        motif = "Le prêt de livres numériques n'est pas ouvert."
    elif not lecteur or not lecteur["actif"]:
        motif = "Votre compte n'est pas actif."
    elif lecteur["date_expiration"] and lecteur["date_expiration"] < date.today():
        motif = "Votre inscription a expiré : renouvelez-la pour emprunter."
    elif site is None:
        motif = "La bibliothèque qui prête les livres numériques n'est pas désignée."
    elif cfg.get("pnb_exiger_inscription_site") == "1" and not _inscrit_au_site(cur, usager_id, site):
        cur.execute("SELECT nom FROM sites WHERE id=%s", (site,))
        nom = (cur.fetchone() or {}).get("nom") or "la bibliothèque qui les prête"
        motif = f"Les livres numériques sont prêtés aux lecteurs inscrits à {nom}."
    if motif is None:
        types = [t.strip() for t in (cfg.get("pnb_types_abonnement") or "").split(",") if t.strip()]
        if types and str(lecteur["type_abonnement_id"] or "") not in types:
            motif = "Votre abonnement ne comprend pas le prêt de livres numériques."
    if motif is None:
        suspension = check_suspension_active(cur, usager_id)
        if suspension:
            motif = f"Compte suspendu jusqu'au {suspension['date_fin']}."
    if motif is None:
        motif = guichet_lecteur.motif_blocage(cur, usager_id)
    if motif is None and en_cours >= simultanes:
        motif = f"Vous avez déjà {en_cours} livre(s) numérique(s) en prêt, le maximum est de {simultanes}."
    if motif is None and ce_mois >= mensuel:
        motif = f"Vous avez emprunté {ce_mois} livre(s) numérique(s) en trente jours, le maximum est de {mensuel}."
    cur.close()
    return {"ouvert": actif(cfg), "autorise": motif is None, "motif": motif, "en_cours": en_cours, "quota_simultanes": simultanes,
            "sur_trente_jours": ce_mois, "quota_mensuel": mensuel,
            "duree_jours": _entier(cfg.get("pnb_duree_jours"), 21), "mode": cfg.get("pnb_mode") or "dilicom"}


# ── Prêt et retour ────────────────────────────────────────────────────────────

def _exemplaire(cur, exemplaire_id: int, verrou: bool = False) -> Optional[dict]:
    cur.execute("SELECT id, notice_id, code_barres, site_id, format_exemplaire, statut, nb_licences, "
                "licences_utilisees, pnb_order_line_id, pnb_prets_restants, pnb_fin_droits, pnb_gln_distributeur, "
                "note_interne FROM exemplaires WHERE id=%s" + (" FOR UPDATE" if verrou else ""), (exemplaire_id,))
    return cur.fetchone()


def est_pnb(ex: dict) -> bool:
    return bool(ex) and ex.get("format_exemplaire") == "numerique" and (
        bool(ex.get("pnb_order_line_id")) or (ex.get("note_interne") or "").startswith("PNB"))


def emprunter(conn, usager_id: int, exemplaire_id: int) -> dict:
    cfg = reglages(conn)
    # Transaction neuve, puis verrou sur la fiche du lecteur : deux emprunts simultanés du même
    # lecteur se suivent, et le second compte le premier dans ses quotas.
    conn.commit()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM usagers WHERE id=%s FOR UPDATE", (usager_id,))
    cur.fetchall()
    etat = droits(conn, usager_id, cfg)
    if not etat["autorise"]:
        conn.rollback(); cur.close()
        raise RefusPret(etat["motif"])
    # Le verrou de ligne sérialise deux emprunts simultanés du même titre : la seconde demande
    # lit le compteur de licences après la première.
    ex = _exemplaire(cur, exemplaire_id, verrou=True)
    if not est_pnb(ex):
        conn.rollback(); cur.close()
        raise RefusPret("Ce document n'est pas un livre numérique prêté par la bibliothèque.")
    if ex["site_id"] != site_preteur(cfg):
        conn.rollback(); cur.close()
        raise RefusPret("Ce livre numérique n'appartient pas à la bibliothèque qui prête les livres numériques.")
    cur.execute("SELECT id FROM prets_numeriques WHERE usager_id=%s AND exemplaire_id=%s AND statut='en_cours'",
                (usager_id, exemplaire_id))
    if cur.fetchone():
        conn.rollback(); cur.close()
        raise RefusPret("Vous avez déjà ce livre en prêt.")
    if ex["pnb_fin_droits"] and ex["pnb_fin_droits"] < date.today():
        conn.rollback(); cur.close()
        raise RefusPret("Les droits de prêt de ce titre ont expiré.")
    if ex["pnb_prets_restants"] is not None and ex["pnb_prets_restants"] <= 0:
        conn.rollback(); cur.close()
        raise RefusPret("Le crédit de prêts de ce titre est épuisé.")
    if ex["nb_licences"] and (ex["licences_utilisees"] or 0) >= ex["nb_licences"]:
        conn.rollback(); cur.close()
        raise RefusPret("Toutes les licences de ce titre sont en prêt : réessayez plus tard.")
    duree = etat["duree_jours"]
    debut = datetime.now().replace(microsecond=0)
    fin = debut + timedelta(days=duree)
    if ex["pnb_fin_droits"]:
        fin = min(fin, datetime.combine(ex["pnb_fin_droits"], datetime.max.time()).replace(microsecond=0))
    reference = uuid.uuid4().hex
    mode = cfg.get("pnb_mode") if cfg.get("pnb_mode") in MODES else "dilicom"
    try:
        lien = demander_licence(cfg, ex, reference, fin)
    except (pnb_service.PnbError, pnb_service.PnbNotConfigured) as e:
        conn.rollback()
        erreur = str(e)[:300]
        if not isinstance(e, (RefusDuHub, pnb_service.PnbNotConfigured)):
            erreur += _rendre_licence_orpheline(cfg, ex, reference, mode)
        cur.execute("INSERT INTO prets_numeriques (exemplaire_id, notice_id, usager_id, site_id, ean13, order_line_id, "
                    "reference, date_pret, date_fin, statut, mode, erreur) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'echec',%s,%s)",
                    (ex["id"], ex["notice_id"], usager_id, ex["site_id"], ex["code_barres"], ex["pnb_order_line_id"],
                     reference, debut, fin, mode, erreur[:500]))
        conn.commit(); cur.close()
        raise RefusPret("Le service de prêt numérique n'a pas délivré la licence. Réessayez plus tard.")
    try:
        cur.execute("INSERT INTO prets_numeriques (exemplaire_id, notice_id, usager_id, site_id, ean13, order_line_id, "
                    "reference, date_pret, date_fin, statut, mode, lien, acces) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'en_cours',%s,%s,%s)",
                    (ex["id"], ex["notice_id"], usager_id, ex["site_id"], ex["code_barres"], ex["pnb_order_line_id"],
                     reference, debut, fin, mode, lien, cfg.get("pnb_acces") or "DOWNLOAD"))
        pret_id = cur.lastrowid
        cur.execute("UPDATE exemplaires SET licences_utilisees=COALESCE(licences_utilisees,0)+1, "
                    "pnb_prets_restants=CASE WHEN pnb_prets_restants IS NULL THEN NULL ELSE pnb_prets_restants-1 END "
                    "WHERE id=%s", (ex["id"],))
        conn.commit()
    except Exception:
        # Le hub a délivré la licence, mais le prêt n'est pas écrit : elle lui revient.
        conn.rollback(); cur.close()
        _rendre_licence_orpheline(cfg, ex, reference, mode)
        raise
    cur.close()
    return lire(conn, pret_id)


def _rendre_licence_orpheline(cfg: dict, ex: dict, reference: str, mode: str) -> str:
    """Rend au hub une licence qu'il a pu délivrer sans que le SIGB enregistre le prêt.

    Délai dépassé, réponse illisible, lien refusé, écriture du prêt en échec : le hub a peut-être
    ouvert le prêt. Sans retour, la licence resterait prise chez lui jusqu'à l'échéance alors
    que le SIGB la croit libre. Rend le complément du message d'erreur.
    """
    if mode == "demonstration":
        return ""
    try:
        restituer_licence(cfg, {"order_line_id": ex.get("pnb_order_line_id"), "reference": reference, "mode": mode})
        return " ; licence rendue au hub"
    except Exception as e:  # le hub ne connaît pas ce prêt, ou reste injoignable
        import logging
        logging.getLogger(__name__).warning("PNB : licence du prêt %s non rendue au hub : %s", reference, e)
        return f" ; retour au hub impossible : {str(e)[:150]}"


def _liberer(cur, exemplaire_id: int) -> None:
    cur.execute("UPDATE exemplaires SET licences_utilisees=GREATEST(COALESCE(licences_utilisees,0)-1,0) WHERE id=%s",
                (exemplaire_id,))


def rendre(conn, pret_id: int, usager_id: Optional[int] = None, par: str = "lecteur") -> dict:
    """Retour anticipé : le hub reprend la licence, le titre redevient empruntable.

    Deux retours simultanés du même prêt ne restituent la licence qu'une fois : le premier
    gagne le passage de « en_cours » à « retour_en_cours » par une écriture conditionnelle,
    le second lit l'état changé et reçoit un refus. La licence se restitue chez le hub après ce
    passage ; si le hub échoue, le prêt revient à « en_cours » sans que rien ait été libéré.
    """
    cfg = reglages(conn)
    conn.commit()  # transaction neuve : la lecture verrouillée part de l'état validé
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM prets_numeriques WHERE id=%s FOR UPDATE", (pret_id,))
    pret = cur.fetchone()
    if not pret or (usager_id is not None and pret["usager_id"] != usager_id):
        conn.rollback(); cur.close()
        raise LookupError("Prêt introuvable")
    cur.execute("UPDATE prets_numeriques SET statut='retour_en_cours', retour_demande_le=NOW(), rendu_par=%s "
                "WHERE id=%s AND statut='en_cours'", (par, pret_id))
    if cur.rowcount != 1:
        conn.rollback(); cur.close()
        raise RefusPret("Ce prêt est déjà rendu ou en cours de retour.")
    conn.commit()
    try:
        restituer_licence(cfg, pret)
    except Exception as e:  # délai réseau, réponse illisible, refus : le prêt revient à son état
        cur.execute("UPDATE prets_numeriques SET statut='en_cours', retour_demande_le=NULL, erreur=%s "
                    "WHERE id=%s AND statut='retour_en_cours'", (f"retour refusé par le hub : {e}"[:500], pret_id))
        conn.commit(); cur.close()
        import logging
        logging.getLogger(__name__).warning("PNB : retour du prêt %s non restitué au hub : %s", pret_id, e)
        raise RefusPret("Le service de prêt numérique n'a pas repris la licence. Réessayez dans quelques minutes.")
    cur.execute("UPDATE prets_numeriques SET statut='rendu', date_retour=NOW() "
                "WHERE id=%s AND statut='retour_en_cours'", (pret_id,))
    if cur.rowcount == 1:
        _liberer(cur, pret["exemplaire_id"])
    conn.commit()
    cur.close()
    return lire(conn, pret_id)


def reprendre_retours(conn) -> int:
    """Reprend les retours restés en cours : arrêt du processus, panne du hub au mauvais moment.

    Un retour en cours depuis plus que le délai réglé est retenté chez le hub ; réussi, il
    libère la licence. Passée la date de fin du prêt, la licence s'est éteinte d'elle-même :
    le prêt se clôt en échu et libère la licence, que le hub ait répondu ou non.
    """
    cfg = reglages(conn)
    delai = max(1, _entier(cfg.get("pnb_retour_reprise_minutes"), 10))
    conn.commit()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM prets_numeriques WHERE statut='retour_en_cours' "
                "AND (retour_demande_le IS NULL OR retour_demande_le < NOW() - INTERVAL %s MINUTE OR date_fin < NOW())",
                (delai,))
    bloques = cur.fetchall()
    repris = 0
    for pret in bloques:
        echu = pret["date_fin"] < datetime.now()
        try:
            restituer_licence(cfg, pret)
            final = "rendu"
        except Exception as e:
            if not echu:
                cur.execute("UPDATE prets_numeriques SET retour_demande_le=NOW(), erreur=%s WHERE id=%s "
                            "AND statut='retour_en_cours'", (f"reprise du retour : {e}"[:500], pret["id"]))
                conn.commit()
                continue
            final = "expire"
        cur.execute("UPDATE prets_numeriques SET statut=%s, date_retour=LEAST(NOW(), date_fin) "
                    "WHERE id=%s AND statut='retour_en_cours'", (final, pret["id"]))
        if cur.rowcount == 1:
            _liberer(cur, pret["exemplaire_id"])
            repris += 1
        conn.commit()
    cur.close()
    return repris


def expirer(conn, reprendre: bool = True) -> int:
    """Clôt les prêts échus : la licence s'éteint d'elle-même chez le lecteur, le compteur suit.

    `reprendre` retente aussi chez le hub les retours restés en cours. Seule la tâche planifiée
    le demande : une page du portail ou de l'espace professionnel n'attend jamais le hub.
    """
    if reprendre:
        reprendre_retours(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, exemplaire_id FROM prets_numeriques WHERE statut='en_cours' AND date_fin < NOW()")
    echus = cur.fetchall()
    for pret in echus:
        cur.execute("UPDATE prets_numeriques SET statut='expire', date_retour=date_fin WHERE id=%s AND statut='en_cours'",
                    (pret["id"],))
        if cur.rowcount:
            _liberer(cur, pret["exemplaire_id"])
    conn.commit()
    cur.close()
    return len(echus)


def actualiser_offres(conn) -> dict:
    """Recopie sur les exemplaires numériques les licences acquises : ligne de commande, crédit, échéance."""
    cfg = reglages(conn)
    site = site_preteur(cfg)
    cur = conn.cursor(dictionary=True)
    maj = 0
    if cfg.get("pnb_mode") == "demonstration":
        # Offres fictives : deux lecteurs simultanés, trente prêts, droits sur deux ans.
        cur.execute("UPDATE exemplaires SET pnb_order_line_id=COALESCE(pnb_order_line_id, CONCAT('DEMO-', id)), "
                    "nb_licences=COALESCE(nb_licences, 2), pnb_prets_restants=COALESCE(pnb_prets_restants, 30), "
                    "pnb_fin_droits=COALESCE(pnb_fin_droits, CURDATE() + INTERVAL 2 YEAR)"
                    + (", site_id=%s" if site else "") +
                    " WHERE format_exemplaire='numerique' AND note_interne LIKE 'PNB%%'", (site,) if site else ())
        maj = cur.rowcount
    else:
        for offre in lire_offres(cfg):
            cur.execute("UPDATE exemplaires SET pnb_order_line_id=%s, nb_licences=COALESCE(%s, nb_licences), "
                        "pnb_prets_restants=%s, pnb_fin_droits=%s, pnb_gln_distributeur=NULLIF(%s,'')"
                        + (", site_id=%s" if site else "") +
                        # Seul un exemplaire PNB reçoit la licence : une ressource numérique hors PNB
                        # qui porte le même EAN en code-barres ne devient pas un livre prêté par le hub.
                        " WHERE code_barres=%s AND format_exemplaire='numerique' "
                        "AND (pnb_order_line_id IS NOT NULL OR note_interne LIKE 'PNB%%')",
                        (offre["order_line_id"] or None, offre["simultanes"],
                         None if offre["prets_restants"] < 0 else offre["prets_restants"],
                         offre["fin_droits"], offre["gln_distributeur"], *((site,) if site else ()), offre["ean13"]))
            maj += cur.rowcount
    conn.commit()
    cur.close()
    return {"exemplaires_mis_a_jour": maj, "mode": cfg.get("pnb_mode")}


# ── Catalogue : exemplaires numériques ───────────────────────────────────────
#
# Un titre acquis chez Dilicom devient un exemplaire numérique, dont l'EAN sert de code-barres.
# Deux voies y mènent : la synchronisation ONIX, qui fabrique une notice minimale quand l'EAN est
# inconnu, et le rattachement fait par un bibliothécaire sur une notice déjà au catalogue, par
# exemple une notice dérivée de la BnF. Les deux passent par `inscrire_exemplaire`. À la
# synchronisation suivante, le titre retrouve son exemplaire par l'EAN et le met à jour : la notice
# choisie par le bibliothécaire reste celle du titre.

class RefusRattachement(Exception):
    """Rattachement ou détachement refusé, motif lisible par le bibliothécaire."""

    def __init__(self, message: str, code: int = 409):
        super().__init__(message)
        self.code = code


def cle_ean_valide(ean: str) -> bool:
    """EAN-13 : treize chiffres, dont le dernier est la clé de contrôle (pondération 1-3)."""
    if not isinstance(ean, str) or len(ean) != 13 or not ean.isdigit():
        return False
    somme = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(ean[:12]))
    return (10 - somme % 10) % 10 == int(ean[12])


def ean_depuis_isbn(texte: Optional[str]) -> Optional[str]:
    """EAN-13 lu dans une zone de notice : ISBN-13 ou EAN avec tirets, ou ISBN-10 converti en 978."""
    brut = "".join(c for c in (texte or "").upper() if c.isdigit() or c == "X")
    if len(brut) == 13 and cle_ean_valide(brut):
        return brut
    if len(brut) == 10 and brut[:9].isdigit():
        somme = sum(int(c) * (10 - i) for i, c in enumerate(brut[:9]))
        cle = (11 - somme % 11) % 11
        if brut[9] == ("X" if cle == 10 else str(cle)):
            base = "978" + brut[:9]
            somme = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(base))
            return base + str((10 - somme % 10) % 10)
    return None


def ean_de_la_notice(cur, notice_id: int) -> Optional[str]:
    """EAN que porte la notice : zone 073 (EAN) d'abord, puis zone 010 (ISBN)."""
    cur.execute("SELECT z.code, sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' "
                "WHERE z.notice_id=%s AND z.code IN ('073','010') "
                "ORDER BY z.code DESC, z.position, sz.position", (notice_id,))
    for ligne in cur.fetchall():
        valeur = ligne["valeur"] if isinstance(ligne, dict) else ligne[1]
        ean = ean_depuis_isbn(valeur)
        if ean:
            return ean
    return None


def _note_pnb(gln_distributeur: Optional[str]) -> str:
    # Le préfixe « PNB » désigne l'exemplaire au portail, au prêt et à l'actualisation des offres.
    return f"PNB Dilicom; gln_distributeur={gln_distributeur or ''}"


def inscrire_exemplaire(cur, notice_id: int, ean: str, titre: Optional[dict] = None,
                        site_id: Optional[int] = None) -> int:
    """Crée l'exemplaire numérique PNB d'une notice. Seule voie d'insertion, ONIX ou rattachement."""
    titre = titre or {}
    cur.execute(
        "INSERT INTO exemplaires "
        "(notice_id, code_barres, type_doc, format_exemplaire, statut, pret_possible, "
        " reservable, nb_licences, licences_utilisees, drm_type, note_interne, site_id, pnb_gln_distributeur) "
        "VALUES (%s,%s,'numerique','numerique','disponible',1,0,%s,0,%s,%s,%s,NULLIF(%s,''))",
        (notice_id, ean, titre.get("nb_licences"), titre.get("drm_type"),
         _note_pnb(titre.get("gln_distributor")), site_id or 1, titre.get("gln_distributor") or ""),
    )
    return cur.lastrowid


def exemplaire_par_ean(cur, ean: str) -> Optional[dict]:
    cur.execute("SELECT id, notice_id, format_exemplaire, note_interne, pnb_order_line_id "
                "FROM exemplaires WHERE code_barres=%s LIMIT 1", (ean,))
    return cur.fetchone()


def integrer_titre_onix(conn, p: dict, _reprise: bool = False) -> str:
    """Titre du flux ONIX : met à jour l'exemplaire qui porte son EAN, sinon crée notice et exemplaire.

    Renvoie « cree », « maj » ou « ignore ». Un EAN déjà rattaché à une notice du catalogue,
    par la synchronisation ou par un bibliothécaire, ne fabrique jamais une seconde notice.
    """
    ean = ean_depuis_isbn(p.get("ean13")) or (p.get("ean13") or "").strip()
    if not ean:
        return "ignore"
    cur = conn.cursor(dictionary=True)
    existant = exemplaire_par_ean(cur, ean)
    if existant:
        if not est_pnb(existant):
            cur.close()
            # Exemplaire imprimé ou ressource numérique hors PNB qui porte ce code-barres : la
            # synchronisation n'en fait pas un livre numérique prêté par le hub.
            return "ignore"
        cur.execute("UPDATE exemplaires SET nb_licences=COALESCE(%s, nb_licences), drm_type=COALESCE(%s, drm_type), "
                    "note_interne=%s, pnb_gln_distributeur=COALESCE(NULLIF(%s,''), pnb_gln_distributeur) WHERE id=%s",
                    (p.get("nb_licences"), p.get("drm_type"), _note_pnb(p.get("gln_distributor")),
                     p.get("gln_distributor") or "", existant["id"]))
        conn.commit()
        cur.close()
        return "maj"

    # Titre inconnu : notice numérique minimale (UNIMARC)
    try:
        notice_id = _creer_notice_onix(cur, ean, p)
        inscrire_exemplaire(cur, notice_id, ean, p, site_preteur(reglages(conn)))
        conn.commit()
    except Exception as e:
        conn.rollback(); cur.close()
        # Un bibliothécaire a rattaché l'EAN entre la lecture et l'insertion : la notice
        # minimale disparaît avec la transaction, et le titre met à jour l'exemplaire rattaché.
        if getattr(e, "errno", None) == 1062 and not _reprise:
            return integrer_titre_onix(conn, p, _reprise=True)
        raise
    cur.close()
    _indexer_notice_onix(notice_id, p, conn)
    return "cree"


def _creer_notice_onix(cur, ean: str, p: dict) -> int:
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('numerique','valide')")
    notice_id = cur.lastrowid

    def zone(code, sous):
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,' ',' ',99)",
                    (notice_id, code))
        zid = cur.lastrowid
        rang = 0
        for sz_code, valeur in sous:
            if valeur:
                cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)",
                            (zid, sz_code, valeur, rang))
                rang += 1

    zone("010", [("a", ean)])
    zone("200", [("a", p.get("titre") or "[Sans titre]"), ("f", p.get("auteur"))])
    if p.get("editeur"):
        zone("210", [("c", p.get("editeur"))])
    # Le genre du message ONIX alimente la zone de forme : il devient filtrable au catalogue.
    for genre in p.get("genres") or []:
        zone("608", [("a", genre)])
    return notice_id


def _indexer_notice_onix(notice_id: int, p: dict, conn) -> None:
    try:  # indexation au mieux : la notice reste au catalogue si le moteur est absent
        import search_sync
        nf = {
            "id": notice_id, "type_doc": "numerique", "statut": "valide",
            "zones": [
                {"code": "200", "ind1": " ", "ind2": " ", "position": 99,
                 "sous_zones": [{"code": "a", "valeur": p.get("titre") or ""},
                                {"code": "f", "valeur": p.get("auteur") or ""}]},
            ] + [{"code": "608", "ind1": " ", "ind2": " ", "position": 99,
                  "sous_zones": [{"code": "a", "valeur": g}]} for g in p.get("genres") or []],
        }
        cur2 = conn.cursor(dictionary=True)
        cur2.execute("SELECT zone_code, sous_zone_code, facet_key FROM search_facets WHERE actif=1")
        facettes = cur2.fetchall()
        cur2.close()
        search_sync.index_notice(nf, facettes)
    except Exception:
        pass


def _exemplaires_pnb(cur, notice_id: int) -> list:
    cur.execute("SELECT e.id, e.code_barres AS ean13, e.site_id, s.nom AS site_nom, e.nb_licences, "
                "e.licences_utilisees, e.pnb_order_line_id, e.pnb_prets_restants, e.pnb_fin_droits, e.drm_type, "
                "(SELECT COUNT(*) FROM prets_numeriques p WHERE p.exemplaire_id=e.id "
                " AND p.statut IN ('en_cours','retour_en_cours')) AS prets_en_cours "
                "FROM exemplaires e LEFT JOIN sites s ON s.id=e.site_id "
                "WHERE e.notice_id=%s AND e.format_exemplaire='numerique' "
                "AND (e.pnb_order_line_id IS NOT NULL OR e.note_interne LIKE 'PNB%%') ORDER BY e.id", (notice_id,))
    lignes = cur.fetchall()
    for l in lignes:
        if l.get("pnb_fin_droits"):
            l["pnb_fin_droits"] = str(l["pnb_fin_droits"])
    return lignes


def livre_numerique_de_la_notice(conn, notice_id: int) -> dict:
    """Ce que l'écran « Livre numérique PNB » de la notice affiche : exemplaires et EAN proposé."""
    cfg = reglages(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM notices WHERE id=%s", (notice_id,))
    if not cur.fetchone():
        cur.close()
        raise RefusRattachement("Notice introuvable.", 404)
    exemplaires = _exemplaires_pnb(cur, notice_id)
    propose = ean_de_la_notice(cur, notice_id)
    site = site_preteur(cfg)
    site_nom = None
    if site:
        cur.execute("SELECT nom FROM sites WHERE id=%s", (site,))
        site_nom = (cur.fetchone() or {}).get("nom")
    cur.close()
    if propose and any(e["ean13"] == propose for e in exemplaires):
        propose = None
    return {"notice_id": notice_id, "exemplaires": exemplaires, "ean_propose": propose,
            "site_preteur": site, "site_preteur_nom": site_nom, "mode": cfg.get("pnb_mode") or "dilicom"}


def rattacher(conn, notice_id: int, ean_saisi: str) -> dict:
    """Crée sur une notice existante l'exemplaire numérique PNB d'un titre acquis chez Dilicom."""
    ean = "".join(c for c in (ean_saisi or "") if c not in " -")
    if not (len(ean) == 13 and ean.isdigit()):
        raise RefusRattachement("L'EAN s'écrit en treize chiffres.", 400)
    if not cle_ean_valide(ean):
        raise RefusRattachement(f"L'EAN {ean} est invalide : sa clé de contrôle ne correspond pas.", 400)
    site = site_preteur(reglages(conn))
    if site is None:
        raise RefusRattachement("Désignez d'abord la bibliothèque qui prête les livres numériques, "
                                "à l'écran du prêt numérique.", 400)
    conn.commit()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM notices WHERE id=%s FOR UPDATE", (notice_id,))
    if not cur.fetchone():
        conn.rollback(); cur.close()
        raise RefusRattachement("Notice introuvable.", 404)
    existant = exemplaire_par_ean(cur, ean)
    if existant:
        conn.rollback(); cur.close()
        if not est_pnb(existant):
            raise RefusRattachement(f"L'EAN {ean} sert déjà de code-barres à un exemplaire de la notice "
                                    f"{existant['notice_id']}, qui n'est pas un livre numérique PNB.")
        if existant["notice_id"] == notice_id:
            raise RefusRattachement(f"L'EAN {ean} est déjà rattaché à cette notice.")
        raise RefusRattachement(f"L'EAN {ean} est déjà rattaché à la notice {existant['notice_id']} : "
                                "détachez-le d'abord de celle-ci.")
    try:
        exemplaire_id = inscrire_exemplaire(cur, notice_id, ean, None, site)
        conn.commit()
    except Exception as e:
        conn.rollback(); cur.close()
        # Deux rattachements simultanés du même EAN : l'unicité du code-barres tranche.
        if getattr(e, "errno", None) == 1062:
            raise RefusRattachement(f"L'EAN {ean} vient d'être rattaché à une autre notice.")
        raise
    cur.close()
    return {"exemplaire_id": exemplaire_id, "notice_id": notice_id, "ean13": ean, "site_id": site}


def detacher(conn, exemplaire_id: int) -> dict:
    """Retire l'exemplaire numérique PNB d'une notice ; la notice et l'historique des prêts restent."""
    conn.commit()
    cur = conn.cursor(dictionary=True)
    ex = _exemplaire(cur, exemplaire_id, verrou=True)
    if not est_pnb(ex):
        conn.rollback(); cur.close()
        raise RefusRattachement("Exemplaire numérique PNB introuvable.", 404)
    cur.execute("SELECT COUNT(*) AS n FROM prets_numeriques WHERE exemplaire_id=%s "
                "AND statut IN ('en_cours','retour_en_cours')", (exemplaire_id,))
    en_cours = cur.fetchone()["n"]
    if en_cours:
        conn.rollback(); cur.close()
        raise RefusRattachement(f"{en_cours} prêt(s) en cours sur ce titre : détachez-le après leur retour.")
    cur.execute("DELETE FROM exemplaires WHERE id=%s", (exemplaire_id,))
    conn.commit()
    cur.close()
    return {"exemplaire_id": exemplaire_id, "notice_id": ex["notice_id"], "ean13": ex["code_barres"]}


def pret_de_demonstration(conn, reference: str) -> Optional[dict]:
    """Prêt de démonstration en cours, retrouvé par sa référence : sert la page de son lien."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT p.date_fin, (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' "
                " WHERE z.notice_id=p.notice_id AND z.code='200' ORDER BY z.position, sz.position LIMIT 1) AS titre "
                "FROM prets_numeriques p WHERE p.reference=%s AND p.mode='demonstration' AND p.statut='en_cours'",
                (reference,))
    ligne = cur.fetchone()
    cur.close()
    return ligne


def lire(conn, pret_id: int) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT p.id, p.exemplaire_id, p.notice_id, p.usager_id, p.site_id, p.ean13, p.date_pret, p.date_fin, "
                "p.date_retour, p.statut, p.mode, p.lien, p.acces, "
                "(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' "
                " WHERE z.notice_id=p.notice_id AND z.code='200' ORDER BY z.position, sz.position LIMIT 1) AS titre "
                "FROM prets_numeriques p WHERE p.id=%s", (pret_id,))
    ligne = cur.fetchone()
    cur.close()
    return _format(ligne) if ligne else {}


def _format(ligne: dict) -> dict:
    for cle in ("date_pret", "date_fin", "date_retour"):
        if ligne.get(cle):
            ligne[cle] = ligne[cle].isoformat(sep=" ") if hasattr(ligne[cle], "isoformat") else str(ligne[cle])
    if ligne.get("statut") != "en_cours":
        ligne.pop("lien", None)
    return ligne


def prets_du_lecteur(conn, usager_id: int, tous: bool = False) -> list:
    expirer(conn, reprendre=False)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM prets_numeriques WHERE usager_id=%s AND statut<>'echec'"
                + ("" if tous else " AND statut='en_cours'") + " ORDER BY date_pret DESC LIMIT 200", (usager_id,))
    ids = [l["id"] for l in cur.fetchall()]
    cur.close()
    return [lire(conn, i) for i in ids]
