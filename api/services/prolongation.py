"""Prolongation d'un prêt depuis le compte du lecteur, selon les règles des bibliothécaires."""
from datetime import date, timedelta


def _reglage(cur, cle, defaut="1"):
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    return ligne[0] if ligne and ligne[0] is not None else defaut


def prolonger(conn, pret_id: int) -> dict:
    """Prolonge un prêt et rend {ok, motif, nouvelle_date}.

    Les refus ne lèvent pas d'exception : une prolongation groupée doit traiter chaque
    prêt et dire au lecteur, ligne par ligne, ce qui a réussi et pourquoi le reste a échoué.
    """
    from routers.circulation import _prochain_jour_ouverture, _log_event
    from services import cartes_lecteur, guichet_lecteur, regles_pret

    cur = conn.cursor()
    cur.execute("""SELECT p.statut, p.date_retour_prevue, p.nb_prolongations, e.type_doc, COALESCE(p.site_pret_id, e.site_id),
                          ta.type_usager, COALESCE(ta.duree_prolongation_jours, 14), e.notice_id,
                          p.exemplaire_id, e.code_barres, p.usager_id, u.nom, u.prenom, e.section, e.fonds_id
                   FROM prets p
                   JOIN exemplaires e ON e.id = p.exemplaire_id
                   JOIN usagers u ON u.id = p.usager_id
                   LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id
                   WHERE p.id = %s""", (pret_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        return {"ok": False, "motif": "Prêt introuvable."}
    (statut, retour, nb, type_doc, site_id, type_usager, duree_abo, notice_id,
     exemplaire_id, code, usager_id, nom, prenom, section, fonds_id) = ligne
    if statut != "en_cours":
        cur.close()
        return {"ok": False, "motif": "Ce prêt n'est plus en cours."}
    fermeture = guichet_lecteur.motif_prolongation_refusee(cur, usager_id)
    if fermeture:
        cur.close()
        return {"ok": False, "motif": f"{fermeture} : adressez-vous à la bibliothèque."}

    # Même règle qu'à la banque de prêt : celle de la bibliothèque qui a prêté, avec l'abonnement
    # de la carte que le lecteur y détient.
    abonnement_id = cartes_lecteur.abonnement_applicable(cur, usager_id, site_id)
    cur.execute("SELECT duree_prolongation_jours FROM types_abonnement WHERE id=%s", (abonnement_id,))
    abonnement = cur.fetchone()
    if abonnement and abonnement[0]:
        duree_abo = abonnement[0]
    regle = regles_pret.resoudre(cur, site_id, type_doc, type_usager, section=section,
                                 fonds_id=fonds_id, type_abonnement_id=abonnement_id)
    duree = regle["duree_prolongation_jours"] if regle else duree_abo
    plafond = regle["nb_prolongations_max"] if regle else None
    if plafond is not None and (nb or 0) >= plafond:
        cur.close()
        return {"ok": False, "motif": f"Nombre maximum de prolongations atteint ({plafond})."}
    if _reglage(cur, "prolongation_retard_interdite", "0") == "1" and retour and retour < date.today():
        cur.close()
        return {"ok": False, "motif": "Ce document est en retard : rapportez-le à la bibliothèque."}
    if _reglage(cur, "prolongation_reservation_interdite", "1") == "1":
        cur.execute("SELECT 1 FROM reservations WHERE notice_id=%s AND statut='en_attente' AND usager_id<>%s LIMIT 1",
                    (notice_id, usager_id))
        if cur.fetchone():
            cur.close()
            return {"ok": False, "motif": "Un autre lecteur a réservé ce document."}

    nouvelle = _prochain_jour_ouverture(site_id, (retour or date.today()) + timedelta(days=duree), conn)
    cur.execute("UPDATE prets SET date_retour_prevue=%s, nb_prolongations=COALESCE(nb_prolongations,0)+1 WHERE id=%s",
                (nouvelle, pret_id))
    conn.commit()
    cur.close()
    _log_event(conn, exemplaire_id, notice_id, code, "prolongation", usager_id=usager_id,
               usager_nom=f"{prenom or ''} {nom or ''}".strip(), site_id=site_id,
               details={"ancienne_date": str(retour), "nouvelle_date": str(nouvelle), "pret_id": pret_id,
                        "origine": "compte lecteur"})
    return {"ok": True, "nouvelle_date": str(nouvelle)}
