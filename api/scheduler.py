"""Tâches planifiées QuadriSIGB — APScheduler (AsyncIOScheduler)."""
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
import logging
import os

scheduler = AsyncIOScheduler()


# Verrou d'unicité du planificateur. Sous plusieurs processus de service, chaque
# processus lancerait sa propre copie des tâches : un lecteur en retard recevrait
# autant de relances que de processus. Le premier qui obtient le verrou nommé de
# la base tient le planificateur ; les autres servent les requêtes sans planifier.
# La connexion reste ouverte tout le temps du processus : MariaDB libère le
# verrou dès qu'elle se ferme, et un autre processus le reprend.
_verrou_conn = None


def _prendre_le_verrou() -> bool:
    """Rend vrai si ce processus doit tenir le planificateur."""
    global _verrou_conn
    if os.getenv("SCHEDULER_VERROU", "1") != "1":
        return True
    try:
        from db import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT GET_LOCK('quadrisigb_scheduler', 0)")
        obtenu = (cur.fetchone() or [0])[0] == 1
        cur.close()
        if obtenu:
            _verrou_conn = conn          # gardée ouverte : le verrou tient avec elle
        else:
            conn.close()
        return obtenu
    except Exception as e:
        logger.warning("[scheduler] verrou indisponible (%s) : planificateur démarré", e)
        return True


logger = logging.getLogger("scheduler")


def _run_mailing_reprise():
    try:
        from services.mailing import reprendre_en_cours
        reprendre_en_cours()
    except Exception as e:
        logger.error(f"[scheduler] reprise du mailing : {e}")


def _run_retours_courriel():
    try:
        from services.notification_service import relever_boite_retours
        relever_boite_retours()
    except Exception as e:
        logger.error(f"[scheduler] retours de courriel : {e}")


def _run_purge_inactifs():
    try:
        from services.notification_service import get_db_conn
        from services.fiche_lecteur import purger_inactifs
        conn = get_db_conn()
        try:
            logger.info(f"[scheduler] comptes inactifs : {purger_inactifs(conn)}")
        finally:
            conn.close()
    except Exception as e:
        logger.error(f"[scheduler] comptes inactifs : {e}")


def _run_notifications():
    try:
        from services.notification_service import process_all
        result = process_all(simulate=False)
        logger.info(f"[scheduler] notifications: {result}")
    except Exception as e:
        logger.error(f"[scheduler] erreur notifications: {e}")


def _run_anonymisation():
    """Retire le nom de l'emprunteur du journal de circulation passé la rétention.

    Le journal garde la trace de ce qui est arrivé à un exemplaire ; passé la
    durée réglée, il n'a plus besoin de dire à qui. La durée est un paramètre :
    un établissement qui doit conserver davantage, ou moins, n'a pas à toucher au
    code.
    """
    try:
        from db import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='retention_journal_mois'")
        row = cur.fetchone()
        mois = int(row[0]) if row and str(row[0]).strip().isdigit() else 3
        cur.execute("""
            UPDATE circulation_log
            SET usager_id = NULL, usager_nom = '[anonymise]', anonymise = 1
            WHERE anonymise = 0 AND created_at < DATE_SUB(NOW(), INTERVAL %s MONTH)
        """, (mois,))
        count = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        if count > 0:
            logger.info(f"[scheduler] anonymisation du journal : {count} entrée(s) "
                        f"anonymisée(s) (rétention {mois} mois)")
    except Exception as e:
        logger.error(f"[scheduler] erreur anonymisation: {e}")


def _run_anonymisation_prets():
    """Efface le lien entre un prêt rendu et son emprunteur, passé la rétention.

    Les lecteurs qui ont demandé à garder leur historique en sont exclus. La
    caractérisation de l'emprunteur est relevée juste avant l'effacement pour les
    lignes qui ne la portent pas encore : une fois le lien coupé, plus rien ne
    permettrait de la retrouver, et la statistique de l'année serait perdue.
    """
    try:
        from db import get_db_connection
        from services import pret_caracterisation
        conn = get_db_connection()
        pret_caracterisation.remplir_retroactivement(conn)
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='retention_prets_mois'")
        row = cur.fetchone()
        mois = int(row[0]) if row and str(row[0]).strip().isdigit() else 2
        cur.execute("""
            UPDATE prets
            SET usager_id = NULL
            WHERE statut = 'rendu'
              AND date_retour_effective < DATE_SUB(NOW(), INTERVAL %s MONTH)
              AND usager_id IS NOT NULL
              AND usager_id NOT IN (SELECT id FROM usagers WHERE opt_suggestions = 1)
        """, (mois,))
        count = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        if count > 0:
            logger.info(f"[scheduler] anonymisation prêts : {count} prêts anonymisés (rétention {mois} mois)")
    except Exception as e:
        logger.error(f"[scheduler] erreur anonymisation prêts : {e}")


def _cron_suggestions():
    """Détection batch des nouvelles séries pour les suggestions."""
    try:
        from services.suggestion_service import process_recent_notices
        total = process_recent_notices(hours=24)
        if total > 0:
            logger.info(f"[scheduler] suggestions séries : {total} suggestion(s)")
    except Exception as e:
        logger.error(f"[scheduler] erreur suggestions : {e}")


def _cron_veille_newsletter(frequence: str):
    """Envoi du digest de veille pour la fréquence donnée."""
    def _job():
        try:
            from db import get_db_connection
            from services.veille_newsletter import send_digest
            conn = get_db_connection()
            stats = send_digest(frequence, conn)
            conn.close()
            logger.info(f"[scheduler] newsletter veille {frequence}: {stats}")
        except Exception as e:
            logger.error(f"[scheduler] erreur newsletter veille {frequence}: {e}")
    return _job


def _run_verif_liens_856():
    """Vérifie chaque semaine que les liens 856 du catalogue répondent encore.

    Chaque lien pointe vers un site extérieur, et le vérifier suppose de le
    joindre : c'est la seule tâche planifiée qui sorte du réseau de
    l'établissement. Le paramètre `verif_liens_856_actif` permet de l'arrêter,
    par exemple là où la politique de sécurité interdit toute connexion sortante
    depuis le serveur. La vérification reste alors lançable à la demande depuis
    l'écran des liens cassés.
    """
    try:
        from db import get_db_connection
        from services.liens_dam import verifier_liens
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='verif_liens_856_actif'")
        ligne = cur.fetchone()
        cur.close()
        if ligne and str(ligne[0]) == "0":
            conn.close()
            logger.info("[scheduler] vérification liens 856 désactivée par paramètre")
            return
        res = verifier_liens(conn)
        conn.close()
        logger.info(f"[scheduler] vérification liens 856 : {res}")
    except Exception as e:
        logger.error(f"[scheduler] erreur vérification liens 856 : {e}")


def _run_oai_harvest():
    """Moissonne les sources OAI actives dont la fréquence est échue."""
    try:
        from db import get_db_connection
        from services.oai_harvest import harvest_source
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM oai_sources WHERE actif=1 AND frequence_jours>0 "
            "AND (dernier_moisson IS NULL OR dernier_moisson < DATE_SUB(NOW(), INTERVAL frequence_jours DAY))"
        )
        cols = [d[0] for d in cur.description]
        sources = [dict(zip(cols, r)) for r in cur.fetchall()]
        cur.close()
        for src in sources:
            res = harvest_source(conn, src)
            c2 = conn.cursor()
            c2.execute(
                "UPDATE oai_sources SET dernier_moisson=NOW(), notices_importees=notices_importees+%s WHERE id=%s",
                (res["imported"], src["id"]),
            )
            conn.commit(); c2.close()
        conn.close()
        if sources:
            logger.info(f"[scheduler] moissonnage OAI : {len(sources)} source(s)")
    except Exception as e:
        logger.error(f"[scheduler] erreur moissonnage OAI: {e}")


def _run_verification_autorites():
    """Relit à la BnF les autorités dont la vérification a vieilli, selon le réglage de la console
    de reprise. Fréquence à zéro : rien ne part. Une panne de la BnF laisse le lot à la nuit suivante."""
    try:
        from db import get_db_connection
        from migration import autorites_lot, reglages, schema
        conn = get_db_connection()
        schema.assurer(conn)
        r = reglages.lire(conn)["verification_autorites"]
        jours = int(r.get("frequence_jours") or 0)
        if jours > 0:
            bilan = autorites_lot.actualiser(conn, limite=int(r.get("lot") or 2000), plus_vieilles_que_jours=jours)
            logger.info(f"[scheduler] vérification des autorités : {bilan['traitees']} lue(s), "
                        f"{len(bilan['vedettes_modifiees'])} vedette(s) modifiée(s)")
        conn.close()
    except Exception as e:
        logger.error(f"[scheduler] erreur de vérification des autorités : {e}")


def _run_pnb_sync():
    """Synchronisation quotidienne du catalogue PNB (flux ONIX Dilicom incrémental)."""
    try:
        from datetime import date
        from db import get_db_connection
        import services.pnb_service as pnb
        from services.pnb_prets import integrer_titre_onix
        conn = get_db_connection()
        cfg = pnb.get_config(conn)
        if cfg.get("pnb_actif") != "1" or not (cfg.get("pnb_gln") and cfg.get("pnb_password")):
            conn.close()
            return
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='pnb_last_sync'")
        row = cur.fetchone()
        since = row[0] if row and row[0] else None
        cur.close()
        n = 0
        for url in pnb.get_notices(conn, since=since):
            try:
                xml = pnb.download_onix(conn, url)
            except pnb.PnbError:
                continue
            for produit in pnb.parse_onix(xml):
                if integrer_titre_onix(conn, produit) in ("cree", "maj"):
                    n += 1
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO parametres_globaux (cle, valeur) VALUES ('pnb_last_sync', %s) "
            "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)",
            (date.today().isoformat(),),
        )
        conn.commit()
        cur.close()
        conn.close()
        if n:
            logger.info(f"[scheduler] PNB sync : {n} titre(s) numérique(s)")
        # Les licences acquises suivent le catalogue : ligne de commande, crédit, fin des droits.
        from services import pnb_prets
        conn = get_db_connection()
        try:
            pnb_prets.actualiser_offres(conn)
        except Exception as e:
            logger.error(f"[scheduler] PNB offres : {e}")
        finally:
            conn.close()
    except Exception as e:
        logger.error(f"[scheduler] erreur PNB sync : {e}")


def _run_pnb_echeances():
    """Clôt les prêts numériques échus : le compteur de licences suit l'extinction chez le lecteur."""
    try:
        from db import get_db_connection
        from services import pnb_prets
        conn = get_db_connection()
        try:
            n = pnb_prets.expirer(conn)
        finally:
            conn.close()
        if n:
            logger.info(f"[scheduler] PNB : {n} prêt(s) numérique(s) échu(s)")
    except Exception as e:
        logger.error(f"[scheduler] erreur PNB échéances : {e}")


def _run_rapports_planifies():
    """Rapports d'analyse programmés : exécute les planifications dues à cette heure."""
    try:
        from datetime import datetime
        from db import get_db_connection
        from routers.analyse_router import executer_planification
        now = datetime.now()
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM rapport_planifications WHERE actif=1 AND heure=%s", (now.hour,))
        planifs = cur.fetchall()
        cur.close()
        for p in planifs:
            lr = p.get("last_run_at")
            freq, jour = p["frequence"], p.get("jour")
            if freq == "quotidien":
                due = (lr is None or lr.date() < now.date())
            elif freq == "hebdomadaire":
                due = (now.isoweekday() == (jour or 1)) and (lr is None or lr.date() < now.date())
            elif freq == "mensuel":
                due = (now.day == (jour or 1)) and (lr is None or (lr.year, lr.month) != (now.year, now.month))
            else:
                due = False
            if not due:
                continue
            try:
                n = executer_planification(conn, p)
                c = conn.cursor()
                c.execute("UPDATE rapport_planifications SET last_run_at=NOW(), derniere_erreur=NULL WHERE id=%s", (p["id"],))
                conn.commit(); c.close()
                logger.info(f"[scheduler] rapport planifié #{p['id']} envoyé ({n} lignes)")
            except Exception as e:
                c = conn.cursor()
                c.execute("UPDATE rapport_planifications SET derniere_erreur=%s WHERE id=%s", (str(e)[:500], p["id"]))
                conn.commit(); c.close()
                logger.error(f"[scheduler] rapport planifié #{p['id']} échec : {e}")
        conn.close()
    except Exception as e:
        logger.error(f"[scheduler] erreur rapports planifiés : {e}")


def _run_exports_programmes():
    """Exports automatiques programmés : rejoue les modèles dus et les envoie par courriel."""
    try:
        from datetime import datetime
        from db import get_db_connection
        from services.export_runner import executer_export
        now = datetime.now()
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM exports_programmes WHERE actif=1")
        progs = cur.fetchall()
        cur.close()
        for p in progs:
            lr = p.get("last_run")
            freq = p["frequence"]
            if freq == "quotidien":
                due = (lr is None or lr.date() < now.date())
            elif freq == "hebdomadaire":
                due = (now.isoweekday() == 1) and (lr is None or lr.date() < now.date())
            elif freq == "mensuel":
                due = (now.day == 1) and (lr is None or (lr.year, lr.month) != (now.year, now.month))
            else:
                due = False
            if not due:
                continue
            ok, message = executer_export(conn, p)
            c = conn.cursor()
            if ok:
                c.execute("UPDATE exports_programmes SET last_run=NOW(), derniere_erreur=NULL WHERE id=%s", (p["id"],))
                logger.info(f"[scheduler] export programmé #{p['id']} : {message}")
            else:
                c.execute("UPDATE exports_programmes SET derniere_erreur=%s WHERE id=%s", (message, p["id"]))
                logger.error(f"[scheduler] export programmé #{p['id']} échec : {message}")
            conn.commit(); c.close()
        conn.close()
    except Exception as e:
        logger.error(f"[scheduler] erreur exports programmés : {e}")


def _run_acces_expires():
    """Désactive les comptes agents dont l'accès a expiré."""
    try:
        from db import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("UPDATE utilisateurs SET actif=0 "
                    "WHERE actif=1 AND date_expiration_acces IS NOT NULL AND date_expiration_acces < CURDATE()")
        n = cur.rowcount
        conn.commit(); cur.close(); conn.close()
        if n:
            logger.info(f"[scheduler] {n} compte(s) agent désactivé(s) pour accès expiré")
    except Exception as e:
        logger.error(f"[scheduler] erreur accès expirés : {e}")


def _run_rappels_evenements():
    """Rappels avant événement : relance par courriel les inscrits des événements proches."""
    try:
        from datetime import datetime, timedelta
        from db import get_db_connection
        from routers.action_culturelle_router import envoyer_rappels_evenement
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='ac_rappel_jours_avant'")
        r = cur.fetchone()
        try:
            jours = int(r[0]) if r and r[0] is not None else 2
        except (TypeError, ValueError):
            jours = 2
        # Événements à venir dans la fenêtre [maintenant, maintenant + jours]
        now = datetime.now()
        limite = now + timedelta(days=jours)
        cur.execute("SELECT id FROM ac_evenements WHERE statut='publie' "
                    "AND date_debut BETWEEN %s AND %s", (now, limite))
        eids = [row[0] for row in cur.fetchall()]
        cur.close()
        total = 0
        for eid in eids:
            res = envoyer_rappels_evenement(conn, eid, force=False)
            total += res.get("envoyes", 0)
        conn.close()
        if total:
            logger.info(f"[scheduler] rappels événements : {total} courriel(s) envoyé(s)")
    except Exception as e:
        logger.error(f"[scheduler] erreur rappels événements : {e}")


def _run_guichet_alertes():
    """Alerte l'astreinte à l'approche d'une échéance de correction."""
    try:
        from db import get_db_connection
        from services import guichet
        conn = get_db_connection()
        try:
            guichet.alertes_d_echeance(conn)
        finally:
            conn.close()
    except Exception as e:
        logger.error(f"[scheduler] alertes du guichet : {e}")


def _run_arrivees_transit():
    """Clôt les transits arrivés, quand le réseau a demandé l'arrivée sans validation manuelle."""
    try:
        from db import get_db_connection
        from services import navette
        conn = get_db_connection()
        try:
            navette.arrivees_echues(conn)
        finally:
            conn.close()
    except Exception as e:
        logger.error(f"[scheduler] arrivées de la navette : {e}")


def _run_rapport_suivi():
    """Envoie le rapport de suivi au début de chaque période, si l'administration l'a demandé."""
    try:
        from db import get_db_connection
        from services import rapport_suivi
        conn = get_db_connection()
        try:
            rapport_suivi.envoi_periodique(conn)
        finally:
            conn.close()
    except Exception as e:
        logger.error(f"[scheduler] rapport de suivi : {e}")


def _run_reversibilite_purge():
    """Retire du serveur les archives de réversibilité arrivées à leur terme."""
    try:
        from db import get_db_connection
        from services import reversibilite
        conn = get_db_connection()
        try:
            reversibilite.purger(conn)
        finally:
            conn.close()
    except Exception as e:
        logger.error(f"[scheduler] purge des archives de réversibilité : {e}")


def _run_siem_eval():
    """Évaluation périodique du moteur de supervision de sécurité.
    Robuste : les erreurs internes sont déjà captées règle par règle par le
    service ; on protège en plus l'appel global."""
    try:
        from services import siem_service
        bilan = siem_service.evaluer(notifier=True)
        if bilan.get("nouvelles"):
            logger.info(f"[scheduler] SIEM : {bilan['nouvelles']} nouvelle(s) alerte(s) — {bilan['par_regle']}")
    except Exception as e:
        logger.error(f"[scheduler] erreur évaluation SIEM : {e}")


def _run_bouquets_maj():
    """Rafraîchissement quotidien des bouquets depuis la base de connaissance nationale.

    Une base de connaissance ne vaut qu'à jour : un bouquet dont le périmètre a
    changé la veille doit être exact le lendemain, sinon le lecteur clique sur
    un titre auquel la bibliothèque n'a plus accès. Le rafraîchissement ne porte
    que sur les bouquets venus de la base nationale dont la mise à jour automatique
    est demandée : un bouquet chargé par fichier n'a pas de source à interroger, et un
    bouquet dont la bibliothèque a décoché l'option reste figé volontairement.

    Chaque bouquet est traité indépendamment : l'échec de l'un, par exemple si la
    base nationale ne publie plus ce paquet, n'interrompt pas les autres. Le
    différentiel préserve comme toujours le rattachement aux notices, la sélection
    et les champs locaux.
    """
    try:
        from db import get_db_connection
        from services.modules import module_actif
        from services import ressources_electroniques as re_svc
        conn = get_db_connection()
        try:
            if not module_actif(conn, "ressources_electroniques"):
                return
            cur = conn.cursor(dictionary=True)
            cur.execute("""SELECT id, identifiant FROM re_bouquets
                           WHERE origine = 'bacon' AND maj_automatique = 1
                           ORDER BY id""")
            bouquets = cur.fetchall()
            cur.close()
            for b in bouquets:
                try:
                    re_svc.importer_depuis_bacon(conn, b["identifiant"],
                                                 acteur="planificateur")
                except Exception as e:
                    print(f"[bouquets] {b['identifiant']} : {e}")
            if bouquets:
                print(f"[bouquets] {len(bouquets)} bouquet(s) rafraîchi(s)")
        finally:
            conn.close()
    except Exception as e:
        print(f"[bouquets] erreur : {e}")


def start():
    if not _prendre_le_verrou():
        logger.info("[scheduler] un autre processus tient le planificateur : "
                    "celui-ci sert les requêtes sans planifier")
        return
    # Supervision de sécurité : évaluation périodique du moteur de détection.
    # Intervalle paramétrable (défaut 60 s) ; désactivable via SIEM_EVAL_SECONDES=0.
    _siem_secondes = int(os.getenv("SIEM_EVAL_SECONDES", "60"))
    if _siem_secondes > 0:
        scheduler.add_job(_run_siem_eval, IntervalTrigger(seconds=_siem_secondes),
                          id="siem_eval", replace_existing=True, max_instances=1,
                          coalesce=True)
    scheduler.add_job(_run_guichet_alertes, CronTrigger(minute="*/5"),
                      id="guichet_alertes", replace_existing=True)
    scheduler.add_job(_run_arrivees_transit, CronTrigger(minute="*/15"),
                      id="arrivees_transit", replace_existing=True, max_instances=1, coalesce=True)
    scheduler.add_job(_run_rapport_suivi, CronTrigger(day=1, hour=6, minute=40),
                      id="rapport_suivi", replace_existing=True)
    scheduler.add_job(_run_reversibilite_purge, CronTrigger(hour=3, minute=50),
                      id="reversibilite_purge", replace_existing=True)
    scheduler.add_job(_run_rapports_planifies, CronTrigger(minute=5),
                      id="rapports_planifies", replace_existing=True)
    scheduler.add_job(_run_exports_programmes, CronTrigger(hour=6, minute=20),
                      id="exports_programmes", replace_existing=True)
    scheduler.add_job(_run_rappels_evenements, CronTrigger(hour=9, minute=0),
                      id="rappels_evenements", replace_existing=True)
    scheduler.add_job(_run_acces_expires, CronTrigger(hour=1, minute=0),
                      id="acces_expires", replace_existing=True)
    scheduler.add_job(_run_batch_jobs, CronTrigger(minute="*/5"),
                      id="batch_jobs", replace_existing=True)
    scheduler.add_job(_run_traitements_recurrents, CronTrigger(minute="*/5"),
                      id="traitements_recurrents", replace_existing=True)
    scheduler.add_job(_run_historique_stats, CronTrigger(hour=2, minute=40),
                      id="historique_stats", replace_existing=True)
    # Réindexations demandées par une modification d'autorité ou par un changement
    # des règles de regroupement : à la minute, pour qu'un catalogueur voie son
    # travail se répercuter sans avoir à réclamer une réindexation générale.
    scheduler.add_job(_run_file_reindexation, CronTrigger(minute="*"),
                      id="file_reindexation", replace_existing=True, max_instances=1)
    scheduler.add_job(_run_nouveautes, CronTrigger(hour=2, minute=30),
                      id="nouveautes", replace_existing=True)
    # Tôt le matin, pour que les exemplaires rentrés d'exposition figurent à leur
    # rayon dès l'ouverture.
    scheduler.add_job(_run_localisations_temporaires, CronTrigger(hour=2, minute=40),
                      id="localisations_temporaires", replace_existing=True)
    scheduler.add_job(_run_oai_harvest, CronTrigger(hour=5, minute=0),
                      id="oai_harvest", replace_existing=True)
    scheduler.add_job(_run_verification_autorites, CronTrigger(hour=3, minute=20),
                      id="verification_autorites", replace_existing=True)
    scheduler.add_job(_run_pnb_sync, CronTrigger(hour=5, minute=30),
                      id="pnb_sync", replace_existing=True)
    scheduler.add_job(_run_pnb_echeances, CronTrigger(minute="*/15"),
                      id="pnb_echeances", replace_existing=True)
    # Base de connaissance des ressources électroniques — chaque nuit à 4h45,
    # avant le moissonnage OAI, pour que la journée démarre à jour.
    scheduler.add_job(_run_bouquets_maj, CronTrigger(hour=4, minute=45),
                      id="bouquets_maj", replace_existing=True)
    scheduler.add_job(_run_verif_liens_856, CronTrigger(day_of_week="sun", hour=4, minute=30),
                      id="verif_liens_856", replace_existing=True)
    scheduler.add_job(_run_notifications, CronTrigger(hour=8, minute=0),
                      id="notifications_daily", replace_existing=True)
    scheduler.add_job(_run_mailing_reprise, CronTrigger(minute="*/5"),
                      id="mailing_reprise", replace_existing=True)
    scheduler.add_job(_run_retours_courriel, CronTrigger(minute=40),
                      id="retours_courriel", replace_existing=True)
    scheduler.add_job(_run_purge_inactifs, CronTrigger(hour=3, minute=45),
                      id="purge_inactifs", replace_existing=True)
    # Anonymisation RGPD — chaque nuit à 3h00
    scheduler.add_job(_run_anonymisation, CronTrigger(hour=3, minute=0),
                      id="anonymisation_rgpd", replace_existing=True)
    # Anonymisation prêts — chaque nuit à 3h15
    scheduler.add_job(_run_anonymisation_prets, CronTrigger(hour=3, minute=15),
                      id="anonymisation_prets", replace_existing=True)
    scheduler.add_job(_cron_expirees, CronTrigger(hour=7, minute=45),
                      id="expirees_resa", replace_existing=True)
    scheduler.add_job(_cron_desherbage, CronTrigger(hour=3, minute=30),
                      id="desherbage", replace_existing=True)
    scheduler.add_job(_cron_semantic, CronTrigger(hour=4, minute=0),
                      id="semantic_reindex", replace_existing=True)
    # Reco collaborative co-emprunt — chaque nuit à 4h45
    scheduler.add_job(_cron_reco_collaborative, CronTrigger(hour=4, minute=45),
                      id="reco_collaborative", replace_existing=True)
    # Suggestions séries — chaque matin à 6h00
    scheduler.add_job(_cron_suggestions, CronTrigger(hour=6, minute=0),
                      id="suggestions_series", replace_existing=True)
    # Newsletter veille : quotidien 06h00, hebdo lundi 06h30, mensuel 1er 07h00
    scheduler.add_job(_cron_veille_newsletter("quotidien"),
                      CronTrigger(hour=6, minute=0),
                      id="veille_newsletter_quoti", replace_existing=True)
    scheduler.add_job(_cron_veille_newsletter("hebdomadaire"),
                      CronTrigger(day_of_week="mon", hour=6, minute=30),
                      id="veille_newsletter_hebdo", replace_existing=True)
    scheduler.add_job(_cron_veille_newsletter("mensuel"),
                      CronTrigger(day=1, hour=7, minute=0),
                      id="veille_newsletter_mensuel", replace_existing=True)
    scheduler.start()
    logger.info(
        "[scheduler] démarré — supervision sécurité (SIEM) toutes les %ss, "
        "expirees 07h45, notifications 08h00, anonymisation RGPD 03h00, "
        "anonymisation prêts 03h15, désherbage 03h30, sémantique 04h00, suggestions 06h00, "
        "newsletter veille quoti 06h00 / hebdo lundi 06h30 / mensuel 1er 07h00",
        _siem_secondes,
    )


def _cron_expirees():
    """Traitement des réservations expirées — passage au suivant."""
    try:
        from db import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("""
            SELECT id, notice_id, exemplaire_id FROM reservations
            WHERE statut='disponible' AND date_expiration < NOW()
        """)
        expirees = cur.fetchall()
        from datetime import datetime, timedelta
        from routers.reservations_router import _get_duree_expiration, _reequilibrer_priorites
        for resa in expirees:
            cur.execute("UPDATE reservations SET statut='expiree' WHERE id=%s", (resa["id"],))
            cur.execute("""
                SELECT id FROM reservations
                WHERE notice_id=%s AND statut='en_attente'
                ORDER BY priorite, date_resa LIMIT 1
            """, (resa["notice_id"],))
            suivant = cur.fetchone()
            if suivant and resa["exemplaire_id"]:
                duree = _get_duree_expiration(conn)
                now = datetime.now()
                cur.execute("""
                    UPDATE reservations SET statut='disponible', exemplaire_id=%s,
                        date_disponible=%s, date_expiration=%s WHERE id=%s
                """, (resa["exemplaire_id"], now, now + timedelta(days=duree), suivant["id"]))
            elif resa["exemplaire_id"]:
                cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s AND statut='reservee'",
                            (resa["exemplaire_id"],))
            _reequilibrer_priorites(cur, conn, resa["notice_id"])
        conn.commit()
        cur.close()
        conn.close()
        if expirees:
            logger.info(f"[scheduler] réservations expirées : {len(expirees)} traitées")
    except Exception as e:
        logger.error(f"[scheduler] erreur expirees : {e}")


def _cron_desherbage():
    """Calcul nocturne des scores de désherbage."""
    try:
        from db import get_db_connection
        conn = get_db_connection()
        from routers.desherbage_router import calculer_scores
        nb = calculer_scores(conn)
        conn.close()
        logger.info(f"[scheduler] désherbage : {nb} scores calculés")
    except Exception as e:
        logger.error(f"[scheduler] erreur désherbage : {e}")


def _cron_reco_collaborative():
    """Précalcul nocturne des recommandations collaboratives par co-emprunt."""
    try:
        from db import get_db_connection
        from services.reco_collaborative import rebuild
        conn = get_db_connection()
        n = rebuild(conn)
        conn.close()
        logger.info(f"[scheduler] reco co-emprunts : {n} paires")
    except Exception as e:
        logger.error(f"[scheduler] erreur reco co-emprunts : {e}")


def _cron_semantic():
    """Réindexation nocturne de la recherche sémantique."""
    try:
        import semantic_search
        if not semantic_search.is_available():
            return
        from db import get_db_connection
        conn = get_db_connection()
        nb = semantic_search.reindex_all(conn)
        conn.close()
        logger.info(f"[scheduler] sémantique : {nb} notices indexées")
    except Exception as e:
        logger.error(f"[scheduler] erreur sémantique : {e}")


def _run_traitements_recurrents():
    """Transmet aux corrections planifiées les traitements récurrents arrivés à échéance."""
    try:
        from db import get_db_connection
        from routers.catalogue_outils_router import planifier_traitements_dus
        conn = get_db_connection()
        planifier_traitements_dus(conn)
        conn.close()
    except Exception as e:
        logger.error(f"[scheduler] traitements récurrents : {e}")


def _run_historique_stats():
    """Fige les compteurs du mois courant et du mois précédent."""
    try:
        from datetime import date
        from db import get_db_connection
        from routers.catalogue_outils_router import photographier_mois
        conn = get_db_connection()
        auj = date.today()
        photographier_mois(conn, auj.year, auj.month)
        prec = (auj.year - 1, 12) if auj.month == 1 else (auj.year, auj.month - 1)
        photographier_mois(conn, prec[0], prec[1])
        conn.close()
    except Exception as e:
        logger.error(f"[scheduler] historique des statistiques : {e}")


def _run_batch_jobs():
    """Exécute les corrections en masse planifiées arrivées à échéance.
    Limité aux actions scalaires (statut, localisation, section, type, prêtable…)."""
    try:
        import json
        from db import get_db_connection
        from fastapi import HTTPException
        from routers.paniers_router import SCALAR_ACTIONS
        from services import perimetre
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM batch_jobs WHERE statut='en_attente' AND date_execution<=NOW() "
                    "ORDER BY date_execution LIMIT 50")
        jobs = cur.fetchall()
        for job in jobs:
            cur2 = conn.cursor()
            spec = SCALAR_ACTIONS.get((job["type_entite"], job["action"]))
            if not spec:
                cur2.execute("UPDATE batch_jobs SET statut='erreur', rapport=%s WHERE id=%s",
                             (json.dumps({"erreur": "action non planifiable"}), job["id"]))
                conn.commit(); cur2.close(); continue
            tab, col, pkey = spec
            cur.execute("SELECT item_id FROM panier_items WHERE panier_id=%s", (job["panier_id"],))
            ids = [r["item_id"] for r in cur.fetchall()]
            # La correction s'exécute avec le compte qui l'a planifiée, tel qu'il est maintenant :
            # il a pu être désactivé, et le panier ou ses droits ont pu changer depuis.
            try:
                sites_agent = perimetre.sites_du_proprietaire(conn, job.get("user_id"))
                params = json.loads(job["params"] or "{}")
                if not isinstance(params, dict):
                    raise HTTPException(400, "Paramètres du traitement illisibles")
                valeur = params.get(pkey)
                perimetre.refuser_lot_hors_perimetre(conn, None, job["type_entite"], ids, sites_agent)
                if job["type_entite"] == "exemplaire" and job["action"] == "set_site":
                    valeur = perimetre.site_cible(conn, None, valeur, sites_agent)
            except HTTPException as refus:
                cur2.execute("UPDATE batch_jobs SET statut='erreur', rapport=%s WHERE id=%s",
                             (json.dumps({"erreur": refus.detail}), job["id"]))
                conn.commit(); cur2.close(); continue
            affected = 0
            if ids:
                ph = ",".join(["%s"] * len(ids))
                cur2.execute(f"UPDATE {tab} SET {col}=%s WHERE id IN ({ph})", [valeur] + ids)
                affected = cur2.rowcount
            rapport = {"total": len(ids), "modifies": affected, "non_modifies": max(0, len(ids) - affected)}
            cur2.execute("UPDATE batch_jobs SET statut='fait', rapport=%s WHERE id=%s",
                         (json.dumps(rapport), job["id"]))
            conn.commit(); cur2.close()
        cur.close(); conn.close()
        if jobs:
            logger.info(f"[scheduler] batch_jobs : {len(jobs)} correction(s) planifiée(s) exécutée(s)")
    except Exception as e:
        logger.error(f"[scheduler] erreur batch_jobs : {e}")


def _run_file_reindexation():
    """Vide la file de réindexation : autorités modifiées, règles de regroupement.

    Le traitement se fait ici et non dans la requête qui l'a provoqué : une
    autorité très employée porte des milliers de notices, et un changement de
    règle en touche autant que le catalogue en compte.
    """
    try:
        from db import get_db_connection
        from services import file_reindexation
        conn = get_db_connection()
        try:
            rendus = file_reindexation.traiter_si_libre(conn, maximum=3)
        finally:
            conn.close()
        if rendus:
            logger.info(f"[scheduler] réindexation : {len(rendus)} tâche(s) traitée(s)")
    except Exception as e:
        logger.error(f"[scheduler] erreur file de réindexation : {e}")


def _run_nouveautes():
    """Lève automatiquement le statut « nouveauté » des exemplaires dont la date
    de fin est dépassée."""
    try:
        from db import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("UPDATE exemplaires SET nouveaute=0 "
                    "WHERE nouveaute=1 AND nouveaute_fin IS NOT NULL AND nouveaute_fin < CURDATE()")
        n = cur.rowcount
        conn.commit(); cur.close(); conn.close()
        if n:
            logger.info(f"[scheduler] nouveautés levées : {n}")
    except Exception as e:
        logger.error(f"[scheduler] erreur nouveautés : {e}")


def _run_localisations_temporaires():
    """Ramène à leur rayon les exemplaires dont le séjour provisoire est terminé."""
    try:
        from db import get_db_connection
        from services import localisation_temporaire
        conn = get_db_connection()
        try:
            nombre = localisation_temporaire.liberer_echues(conn)
        finally:
            conn.close()
        if nombre:
            logger.info(f"[scheduler] localisations temporaires échues : {nombre}")
    except Exception as e:
        logger.error(f"[scheduler] erreur localisations temporaires : {e}")


def shutdown():
    # Les processus qui n'ont pas obtenu le verrou n'ont jamais démarré le
    # planificateur : leur arrêt levait une erreur au moment de fermer le service.
    if not scheduler.running:
        return
    scheduler.shutdown(wait=False)
