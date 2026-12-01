"""Le lecteur au guichet et sur le portail : échéances par site, responsables, champs de la fiche,
préférences, courriel par modèle, liste des emprunts, dates de retour, animations, dépôts."""
from __future__ import annotations

import io
import json
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from auth import get_current_user, require_module_admin, require_admin_general
from db import get_db
from routers.opac import get_current_patron
from services import fiche_lecteur, perimetre, notification_service as notif
from services import guichet_lecteur as guichet

router = APIRouter(tags=["lecteurs"])


def _propre(lignes):
    return [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in lignes]


def _usager(cur, usager_id):
    cur.execute("SELECT * FROM usagers WHERE id=%s", (usager_id,))
    ligne = cur.fetchone()
    if not ligne:
        raise HTTPException(404, "Usager introuvable")
    return ligne


def _site_ou_404(cur, site_id):
    cur.execute("SELECT id FROM sites WHERE id=%s", (site_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Bibliothèque introuvable")


# ── Inscriptions par site ────────────────────────────────────────────────────

class InscriptionIn(BaseModel):
    site_id: int
    type_abonnement_id: Optional[int] = None
    date_inscription: Optional[date] = None
    date_expiration: date


@router.post("/api/reseau/usagers/{usager_id}/inscriptions", status_code=201, summary="Inscrire un lecteur dans une bibliothèque")
def ajouter_inscription(usager_id: int, body: InscriptionIn, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor(dictionary=True)
    _usager(cur, usager_id)
    _site_ou_404(cur, body.site_id)
    cur.execute("SELECT id FROM usager_inscriptions WHERE usager_id=%s AND site_id=%s", (usager_id, body.site_id))
    if cur.fetchone():
        cur.close()
        raise HTTPException(409, "Ce lecteur est déjà inscrit dans cette bibliothèque : modifiez son échéance")
    cur.execute("INSERT INTO usager_inscriptions (usager_id, site_id, type_abonnement_id, date_inscription, date_expiration, origine) "
                "VALUES (%s,%s,%s,%s,%s,'guichet')",
                (usager_id, body.site_id, body.type_abonnement_id, body.date_inscription or date.today(), body.date_expiration))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@router.put("/api/reseau/usagers/{usager_id}/inscriptions/{inscription_id}", summary="Modifier une inscription par site")
def modifier_inscription(usager_id: int, inscription_id: int, body: InscriptionIn, conn=Depends(get_db),
                         user=Depends(require_module_admin("usagers"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT site_id FROM usager_inscriptions WHERE id=%s AND usager_id=%s", (inscription_id, usager_id))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Inscription introuvable")
    perimetre.exiger_site(conn, user, ligne["site_id"])
    perimetre.exiger_site(conn, user, body.site_id)
    _site_ou_404(cur, body.site_id)
    cur.execute("UPDATE usager_inscriptions SET site_id=%s, type_abonnement_id=%s, date_inscription=%s, date_expiration=%s WHERE id=%s",
                (body.site_id, body.type_abonnement_id, body.date_inscription, body.date_expiration, inscription_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/api/reseau/usagers/{usager_id}/inscriptions/{inscription_id}", status_code=204, summary="Retirer une inscription par site")
def retirer_inscription(usager_id: int, inscription_id: int, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT site_id FROM usager_inscriptions WHERE id=%s AND usager_id=%s", (inscription_id, usager_id))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Inscription introuvable")
    perimetre.exiger_site(conn, user, ligne["site_id"])
    cur.execute("DELETE FROM usager_inscriptions WHERE id=%s", (inscription_id,))
    conn.commit()
    cur.close()


@router.get("/api/usagers/{usager_id}/alertes", summary="Alertes à montrer à l'ouverture du dossier")
def alertes_dossier(usager_id: int, site_id: Optional[int] = None, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    _usager(cur, usager_id)
    alertes = guichet.alertes_lecteur(cur, usager_id, site_id)
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='circulation_signal_sonore'")
    ligne = cur.fetchone()
    alertes["signal_sonore"] = (ligne or {}).get("valeur", "true") != "false"
    cur.close()
    for cle in ("marqueurs", "messages"):
        alertes[cle] = _propre(alertes[cle])
    return alertes


# ── Responsables ─────────────────────────────────────────────────────────────

class ResponsableIn(BaseModel):
    responsable_id: int
    lien: Optional[str] = None
    destinataire_avis: bool = True


@router.get("/api/usagers/{usager_id}/responsables", summary="Responsables d'un lecteur et lecteurs dont il répond")
def lister_responsables(usager_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    # L'autre bout du lien est un lecteur à part entière : il obéit à la même visibilité que sa fiche.
    filtre, valeurs = perimetre.clause_usagers(perimetre.sites_usagers(conn, user))
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT r.id, r.responsable_id, r.lien, r.destinataire_avis, u.numero, u.nom, u.prenom, u.email "
                f"FROM usager_responsables r JOIN usagers u ON u.id=r.responsable_id WHERE r.usager_id=%s AND {filtre} ORDER BY r.id",
                [usager_id] + valeurs)
    responsables = cur.fetchall()
    cur.execute("SELECT r.id, r.usager_id, r.lien, u.numero, u.nom, u.prenom FROM usager_responsables r "
                f"JOIN usagers u ON u.id=r.usager_id WHERE r.responsable_id=%s AND {filtre} ORDER BY u.nom",
                [usager_id] + valeurs)
    a_charge = cur.fetchall()
    cur.close()
    return {"responsables": responsables, "a_charge": a_charge}


@router.post("/api/usagers/{usager_id}/responsables", status_code=201, summary="Déclarer un responsable")
def ajouter_responsable(usager_id: int, body: ResponsableIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    if body.responsable_id == usager_id:
        raise HTTPException(400, "Un lecteur ne peut pas être son propre responsable")
    cur = conn.cursor(dictionary=True)
    _usager(cur, usager_id)
    # La garde ne voit que le lecteur de l'adresse. Le lecteur nommé dans le corps doit être visible
    # de cet agent, sans quoi le lien ouvrirait sa fiche. La réponse ne révèle pas s'il existe.
    filtre, valeurs = perimetre.clause_usagers(perimetre.sites_usagers(conn, user))
    cur.execute(f"SELECT u.id FROM usagers u WHERE u.id=%s AND {filtre}", [body.responsable_id] + valeurs)
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Usager introuvable")
    cur.execute("INSERT INTO usager_responsables (usager_id, responsable_id, lien, destinataire_avis) VALUES (%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE lien=VALUES(lien), destinataire_avis=VALUES(destinataire_avis)",
                (usager_id, body.responsable_id, body.lien, int(body.destinataire_avis)))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/api/usagers/{usager_id}/responsables/{lien_id}", status_code=204, summary="Retirer un responsable")
def retirer_responsable(usager_id: int, lien_id: int, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM usager_responsables WHERE id=%s AND usager_id=%s", (lien_id, usager_id))
    conn.commit()
    cur.close()


def _famille(cur, usager_id) -> list:
    """Le lecteur, son compte maître, les comptes rattachés et les liens de responsabilité."""
    cur.execute("SELECT compte_maitre_id FROM usagers WHERE id=%s", (usager_id,))
    ligne = cur.fetchone()
    maitre = (ligne or {}).get("compte_maitre_id") or usager_id
    cur.execute("""SELECT id FROM usagers WHERE id=%s OR compte_maitre_id=%s
                   UNION SELECT usager_id FROM usager_responsables WHERE responsable_id IN (%s,%s)
                   UNION SELECT responsable_id FROM usager_responsables WHERE usager_id=%s""",
                (maitre, maitre, maitre, usager_id, usager_id))
    return sorted({l["id"] for l in cur.fetchall()} | {usager_id})


# ── Liste des emprunts ───────────────────────────────────────────────────────

def _emprunts(conn, usager_id):
    cur = conn.cursor(dictionary=True)
    fiche = _usager(cur, usager_id)
    cur.execute("""SELECT p.id, p.date_pret, p.date_retour_prevue, e.code_barres, e.cote, s.nom AS site_nom,
                   (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                    WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
                   FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id LEFT JOIN sites s ON s.id=p.site_pret_id
                   WHERE p.usager_id=%s AND p.statut='en_cours' ORDER BY p.date_retour_prevue""", (usager_id,))
    prets = cur.fetchall()
    cur.close()
    return fiche, prets


def _texte_emprunts(fiche, prets) -> str:
    lignes = [f"Emprunts de {fiche.get('prenom') or ''} {fiche.get('nom') or ''}, carte {fiche.get('numero')}".replace("  ", " "),
              f"Édité le {date.today():%d/%m/%Y}", ""]
    for p in prets:
        lignes.append(f"- {p['titre'] or 'Document'}" + (f" ({p['cote']})" if p["cote"] else "") +
                      f" : à rendre le {p['date_retour_prevue']:%d/%m/%Y}")
    lignes += ["", f"{len(prets)} document(s) en cours."]
    return "\n".join(lignes)


@router.get("/api/usagers/{usager_id}/emprunts/liste", summary="Liste des emprunts en texte ou en PDF")
def liste_emprunts(usager_id: int, format: str = Query("pdf", pattern="^(pdf|txt)$"), conn=Depends(get_db), _=Depends(get_current_user)):
    fiche, prets = _emprunts(conn, usager_id)
    texte = _texte_emprunts(fiche, prets)
    if format == "txt":
        return Response(content=texte.encode("utf-8"), media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="emprunts_{fiche["numero"]}.txt"'})
    pdf = notif.generate_pdf(texte, fiche, notif.mise_en_page_courrier(conn))
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="emprunts_{fiche["numero"]}.pdf"'})


class EnvoiListeIn(BaseModel):
    canal: str  # email ou sms


@router.post("/api/usagers/{usager_id}/emprunts/envoyer", summary="Envoyer la liste des emprunts par courriel ou par SMS")
def envoyer_liste(usager_id: int, body: EnvoiListeIn, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    if body.canal not in ("email", "sms"):
        raise HTTPException(400, "Canal inconnu")
    fiche, prets = _emprunts(conn, usager_id)
    if not prets:
        raise HTTPException(400, "Ce lecteur n'a aucun emprunt en cours")
    ctx = {**notif._ctx_base(fiche, notif._nom_etablissement(conn)),
           "liste_documents": "\n".join(f"  - {p['titre'] or 'Document'} : à rendre le {p['date_retour_prevue']:%d/%m/%Y}" for p in prets),
           "nb_documents": len(prets), "date_retour": f"{prets[0]['date_retour_prevue']:%d/%m/%Y}"}
    gabarit = notif._get_template(conn, "liste_emprunts", body.canal, 1)
    if not gabarit:
        raise HTTPException(400, "Aucun modèle pour ce canal")
    corps = notif.render(gabarit["corps"], ctx)
    if body.canal == "email":
        if not fiche.get("email"):
            raise HTTPException(400, "Ce lecteur n'a pas d'adresse de courriel")
        sujet = notif.render(gabarit.get("sujet") or "La liste de vos emprunts", ctx)
        erreur = notif.send_email(fiche["email"], sujet, corps)
        destinataire = fiche["email"]
    else:
        if not fiche.get("telephone"):
            raise HTTPException(400, "Ce lecteur n'a pas de numéro de téléphone")
        sujet = None
        erreur = notif.send_sms(fiche["telephone"], corps, notif._get_sms_config(conn))
        destinataire = fiche["telephone"]
    notif._log(conn, "liste_emprunts", body.canal, 1, usager_id, "erreur" if erreur else "envoye", destinataire,
               erreur=erreur, destinataire_id=usager_id, sujet=sujet)
    if erreur:
        raise HTTPException(502, f"L'envoi a échoué : {erreur}")
    return {"ok": True, "destinataire": destinataire}


# ── Date de retour : un document, tous, toute la famille ─────────────────────

class DateRetourIn(BaseModel):
    portee: str = "tous"   # un, tous, famille
    nouvelle_date: date
    pret_id: Optional[int] = None


@router.post("/api/usagers/{usager_id}/date-retour", summary="Modifier une date de retour : un document, tous, ou la famille")
def changer_date_retour(usager_id: int, body: DateRetourIn, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    from routers.circulation import _prochain_jour_ouverture
    if body.portee not in ("un", "tous", "famille"):
        raise HTTPException(400, "Portée inconnue")
    if body.nouvelle_date < date.today():
        raise HTTPException(400, "La nouvelle date est déjà passée")
    cur = conn.cursor(dictionary=True)
    _usager(cur, usager_id)
    comptes = _famille(cur, usager_id) if body.portee == "famille" else [usager_id]
    # Une carte fermée ne change pas de date ici, comme à la prolongation. Seul le report général
    # d'une fermeture de bibliothèque (/api/circulation/reporter-retours) touche tous les prêts.
    cartes_fermees = []
    for compte in list(comptes):
        motif = guichet.motif_prolongation_refusee(cur, compte)
        if motif:
            cartes_fermees.append({"usager_id": compte, "motif": motif})
            comptes.remove(compte)
    if cartes_fermees and body.portee != "famille":
        cur.close()
        raise HTTPException(409, f"{cartes_fermees[0]['motif']} : la date de retour ne change pas.")
    if not comptes:
        cur.close()
        return {"modifies": [], "hors_perimetre": 0, "comptes": [], "cartes_fermees": cartes_fermees}
    marques = ",".join(["%s"] * len(comptes))
    sql = (f"SELECT p.id, COALESCE(p.site_pret_id, e.site_id) AS site_id FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id "
           f"WHERE p.statut='en_cours' AND p.usager_id IN ({marques})")
    valeurs = list(comptes)
    if body.portee == "un":
        if not body.pret_id:
            cur.close()
            raise HTTPException(400, "Précisez le prêt")
        sql += " AND p.id=%s"
        valeurs.append(body.pret_id)
    cur.execute(sql, valeurs)
    prets = cur.fetchall()
    sites = perimetre.sites_du_compte(conn, user)
    modifies, hors_perimetre = [], 0
    for pret in prets:
        # Un prêt relève de la bibliothèque qui l'a consenti : les autres restent à la leur.
        if sites is not None and pret["site_id"] not in sites:
            hors_perimetre += 1
            continue
        jour = _prochain_jour_ouverture(pret["site_id"] or 1, body.nouvelle_date, conn)
        cur.execute("UPDATE prets SET date_retour_prevue=%s WHERE id=%s", (jour, pret["id"]))
        modifies.append({"pret_id": pret["id"], "date_retour_prevue": str(jour)})
    conn.commit()
    cur.close()
    return {"modifies": modifies, "hors_perimetre": hors_perimetre, "comptes": comptes, "cartes_fermees": cartes_fermees}


# ── Courriel par modèle et historique des envois ─────────────────────────────

class CourrielIn(BaseModel):
    sujet: str
    corps: str


@router.post("/api/usagers/{usager_id}/courriel", summary="Écrire au lecteur depuis sa fiche")
def ecrire_au_lecteur(usager_id: int, body: CourrielIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    from services.mailing import assainir, ligne_seule, texte_depuis_html, personnaliser
    cur = conn.cursor(dictionary=True)
    fiche = _usager(cur, usager_id)
    cur.close()
    if not fiche.get("email"):
        raise HTTPException(400, "Ce lecteur n'a pas d'adresse de courriel")
    if not body.sujet.strip() or not body.corps.strip():
        raise HTTPException(422, "Le sujet et le message sont obligatoires")
    sujet = ligne_seule(personnaliser(body.sujet, fiche, notif._nom_etablissement(conn)))
    html = assainir(personnaliser(body.corps, fiche, notif._nom_etablissement(conn), en_html=True))
    erreur = notif.send_email(fiche["email"], sujet, texte_depuis_html(html), html=html)
    notif._log(conn, "courriel_lecteur", "email", 1, usager_id, "erreur" if erreur else "envoye", fiche["email"],
               erreur=erreur, destinataire_id=usager_id, sujet=sujet)
    if erreur:
        raise HTTPException(502, f"L'envoi a échoué : {erreur}")
    return {"ok": True}


@router.get("/api/usagers/{usager_id}/communications", summary="Messages adressés à ce lecteur")
def communications(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type, canal, niveau, statut, destinataire, sujet, message_erreur, date_envoi, non_distribue_le "
                "FROM notification_log WHERE usager_id=%s ORDER BY date_envoi DESC, id DESC LIMIT 100", (usager_id,))
    lignes = _propre(cur.fetchall())
    cur.close()
    return lignes


# ── Animations depuis la fiche ───────────────────────────────────────────────

@router.get("/api/usagers/{usager_id}/animations", summary="Animations à venir et inscriptions du lecteur")
def animations_lecteur(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT i.id, i.evenement_id, i.nb_places, i.statut, e.titre, e.date_debut FROM ac_inscriptions i
                   JOIN ac_evenements e ON e.id=i.evenement_id WHERE i.usager_id=%s ORDER BY e.date_debut DESC LIMIT 50""", (usager_id,))
    inscrit = _propre(cur.fetchall())
    cur.execute("""SELECT e.id, e.titre, e.date_debut, e.capacite,
                   (SELECT COALESCE(SUM(i.nb_places),0) FROM ac_inscriptions i WHERE i.evenement_id=e.id AND i.statut='inscrit') AS inscrits
                   FROM ac_evenements e WHERE e.statut='publie' AND e.date_debut >= NOW() ORDER BY e.date_debut LIMIT 50""")
    a_venir = _propre(cur.fetchall())
    cur.close()
    return {"inscriptions": inscrit, "a_venir": a_venir}


# ── Réglages de la fiche ─────────────────────────────────────────────────────

class ChampIn(BaseModel):
    code: Optional[str] = None
    libelle: str
    genre: str = "texte"
    valeurs: list[str] = []
    obligatoire: bool = False
    visible: bool = True
    onglet: str = "identite"
    position: int = 100
    actif: bool = True


@router.get("/api/fiche-lecteur/champs", summary="Champs de la fiche lecteur")
def champs_fiche(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    lignes = fiche_lecteur.lister(cur)
    cur.close()
    return lignes


@router.post("/api/fiche-lecteur/champs", status_code=201, summary="Ajouter un champ à la fiche")
def ajouter_champ(body: ChampIn, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    if not fiche_lecteur.code_valide(body.code or ""):
        raise HTTPException(422, "Code : lettres minuscules, chiffres et tirets bas, à partir de deux caractères")
    if body.genre not in fiche_lecteur.GENRES or body.onglet not in fiche_lecteur.ONGLETS:
        raise HTTPException(422, "Genre ou onglet inconnu")
    if body.genre == "liste" and not [v for v in body.valeurs if v.strip()]:
        raise HTTPException(422, "Une liste fermée demande au moins une valeur")
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM usager_champs WHERE code=%s", (body.code,))
    if cur.fetchone():
        cur.close()
        raise HTTPException(409, "Ce code existe déjà")
    cur.execute("INSERT INTO usager_champs (code, libelle, genre, valeurs, obligatoire, visible, onglet, position, actif) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (body.code, body.libelle, body.genre, json.dumps(body.valeurs, ensure_ascii=False), int(body.obligatoire),
                 int(body.visible), body.onglet, body.position, int(body.actif)))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@router.put("/api/fiche-lecteur/champs/{champ_id}", summary="Modifier un champ de la fiche")
def modifier_champ(champ_id: int, body: ChampIn, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT systeme FROM usager_champs WHERE id=%s", (champ_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Champ introuvable")
    if ligne["systeme"]:
        # Le genre et le rangement d'un champ du socle suivent la table des lecteurs.
        cur.execute("UPDATE usager_champs SET libelle=%s, obligatoire=%s, visible=%s, position=%s WHERE id=%s",
                    (body.libelle, int(body.obligatoire), int(body.visible), body.position, champ_id))
    else:
        if body.genre not in fiche_lecteur.GENRES or body.onglet not in fiche_lecteur.ONGLETS:
            cur.close()
            raise HTTPException(422, "Genre ou onglet inconnu")
        cur.execute("UPDATE usager_champs SET libelle=%s, genre=%s, valeurs=%s, obligatoire=%s, visible=%s, onglet=%s, position=%s, actif=%s WHERE id=%s",
                    (body.libelle, body.genre, json.dumps(body.valeurs, ensure_ascii=False), int(body.obligatoire),
                     int(body.visible), body.onglet, body.position, int(body.actif), champ_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/api/fiche-lecteur/champs/{champ_id}", status_code=204, summary="Retirer un champ ajouté")
def retirer_champ(champ_id: int, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor()
    cur.execute("SELECT systeme FROM usager_champs WHERE id=%s", (champ_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Champ introuvable")
    if ligne[0]:
        cur.close()
        raise HTTPException(400, "Un champ du socle ne se retire pas : masquez-le")
    cur.execute("DELETE FROM usager_champs_valeurs WHERE champ_id=%s", (champ_id,))
    cur.execute("DELETE FROM usager_champs WHERE id=%s", (champ_id,))
    conn.commit()
    cur.close()


class CspIn(BaseModel):
    code: str
    libelle: str
    position: int = 100
    actif: bool = True


@router.get("/api/fiche-lecteur/csp", summary="Catégories socioprofessionnelles")
def lister_csp(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT code, libelle, position, actif FROM referentiel_csp ORDER BY position, code")
    lignes = cur.fetchall()
    cur.close()
    return lignes


@router.put("/api/fiche-lecteur/csp", summary="Ajouter ou modifier une catégorie")
def enregistrer_csp(body: CspIn, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    if not body.code.strip() or not body.libelle.strip():
        raise HTTPException(422, "Le code et le libellé sont obligatoires")
    cur = conn.cursor()
    cur.execute("INSERT INTO referentiel_csp (code, libelle, position, actif) VALUES (%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE libelle=VALUES(libelle), position=VALUES(position), actif=VALUES(actif)",
                (body.code.strip(), body.libelle.strip(), body.position, int(body.actif)))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Comptes inactifs ─────────────────────────────────────────────────────────

@router.get("/api/fiche-lecteur/inactifs", summary="Comptes qu'atteindrait le délai de conservation")
def comptes_inactifs(mois: Optional[int] = None, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    reglage = int(guichet.reglage(cur, "rgpd_purge_inactifs_mois", "0") or 0)
    cur.close()
    effectif = mois if mois is not None else reglage
    if effectif <= 0:
        return {"mois": reglage, "effectif": 0, "comptes": []}
    return {"mois": reglage, "effectif": effectif, "comptes": fiche_lecteur.inactifs(conn, effectif, limite=200)}


class AnonymiserIn(BaseModel):
    usager_ids: list[int]
    mois: int


@router.post("/api/fiche-lecteur/inactifs/anonymiser", summary="Anonymiser les comptes inactifs choisis")
def anonymiser_inactifs(body: AnonymiserIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    if body.mois <= 0:
        raise HTTPException(400, "Le délai doit être positif")
    eligibles = {c["id"] for c in fiche_lecteur.inactifs(conn, body.mois, limite=100000)}
    faits = 0
    for identifiant in body.usager_ids:
        # Le contrôle se refait : un lecteur revenu depuis l'aperçu ne perd pas son compte.
        if identifiant in eligibles:
            fiche_lecteur.anonymiser(conn, identifiant)
            faits += 1
    return {"anonymises": faits}


# ── Dépôts temporaires ───────────────────────────────────────────────────────

class DepotIn(BaseModel):
    site_depot_id: int
    localisation: Optional[str] = None
    date_fin: Optional[date] = None
    duree_pret_jours: Optional[int] = None


@router.post("/api/exemplaires/{exemplaire_id}/depot", summary="Déposer un document dans une autre bibliothèque")
def deposer(exemplaire_id: int, body: DepotIn, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT statut, site_id, code_barres, notice_id FROM exemplaires WHERE id=%s", (exemplaire_id,))
    ex = cur.fetchone()
    if not ex:
        cur.close()
        raise HTTPException(404, "Exemplaire introuvable")
    if ex["statut"] not in ("disponible", "en_depot"):
        cur.close()
        raise HTTPException(400, f"Seul un document disponible peut partir en dépôt (statut : {ex['statut']})")
    if body.site_depot_id == ex["site_id"]:
        cur.close()
        raise HTTPException(400, "Le lieu de dépôt doit différer de la bibliothèque d'appartenance")
    _site_ou_404(cur, body.site_depot_id)
    cur.execute("UPDATE exemplaires SET depot_site_id=%s, depot_fin=%s, depot_duree_pret_jours=%s, "
                "localisation_temporaire=%s, localisation_temporaire_fin=%s, statut='en_depot' WHERE id=%s",
                (body.site_depot_id, body.date_fin, body.duree_pret_jours, body.localisation, body.date_fin, exemplaire_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/api/exemplaires/{exemplaire_id}/depot", summary="Clore un dépôt : le document repart chez lui")
def clore_depot(exemplaire_id: int, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    from routers.circulation import _creer_transit
    cur = conn.cursor()
    cur.execute("SELECT depot_site_id, site_id, code_barres, notice_id, statut FROM exemplaires WHERE id=%s", (exemplaire_id,))
    ligne = cur.fetchone()
    if not ligne or not ligne[0]:
        cur.close()
        raise HTTPException(404, "Aucun dépôt en cours pour cet exemplaire")
    depot, site, code, notice, statut = ligne
    cur.execute("UPDATE exemplaires SET depot_site_id=NULL, depot_fin=NULL, depot_duree_pret_jours=NULL, "
                "localisation_temporaire=NULL, localisation_temporaire_fin=NULL WHERE id=%s", (exemplaire_id,))
    transit = None
    if statut == "en_depot":
        transit = _creer_transit(cur, exemplaire_id, notice, code, depot, site)
    conn.commit()
    cur.close()
    return {"ok": True, "transit": transit}


@router.get("/api/circulation/depots", summary="Documents en dépôt")
def lister_depots(conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    sites = perimetre.sites_du_compte(conn, user)
    filtre = "1=1"
    valeurs = []
    if sites is not None:
        marques = ",".join(["%s"] * len(sites))
        filtre = f"(e.site_id IN ({marques}) OR e.depot_site_id IN ({marques}))"
        valeurs = list(sites) * 2
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT e.id, e.code_barres, e.cote, e.statut, e.depot_fin, e.depot_duree_pret_jours, e.localisation_temporaire,
                    s.nom AS site_appartenance, d.nom AS site_depot,
                    (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                     WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
                    FROM exemplaires e LEFT JOIN sites s ON s.id=e.site_id LEFT JOIN sites d ON d.id=e.depot_site_id
                    WHERE e.depot_site_id IS NOT NULL AND {filtre} ORDER BY e.depot_fin IS NULL, e.depot_fin LIMIT 500""", valeurs)
    lignes = _propre(cur.fetchall())
    cur.close()
    return lignes


class DepotCodeIn(DepotIn):
    codes_barres: list[str]


@router.post("/api/circulation/depots", summary="Déposer plusieurs documents d'un coup")
def deposer_lot(body: DepotCodeIn, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    sites = perimetre.sites_du_compte(conn, user)
    resultats = []
    cur = conn.cursor(dictionary=True)
    for code in [c.strip() for c in body.codes_barres if c.strip()]:
        cur.execute("SELECT id, site_id FROM exemplaires WHERE code_barres=%s", (code,))
        ex = cur.fetchone()
        if not ex:
            resultats.append({"code_barres": code, "ok": False, "detail": "Code-barres inconnu"})
            continue
        if sites is not None and ex["site_id"] not in sites:
            resultats.append({"code_barres": code, "ok": False, "detail": "Ce document relève d'une autre bibliothèque"})
            continue
        try:
            deposer(ex["id"], DepotIn(site_depot_id=body.site_depot_id, localisation=body.localisation, date_fin=body.date_fin,
                                      duree_pret_jours=body.duree_pret_jours), conn, user)
            resultats.append({"code_barres": code, "ok": True, "detail": "Déposé"})
        except HTTPException as e:
            resultats.append({"code_barres": code, "ok": False, "detail": e.detail})
    cur.close()
    return resultats


def _message_lisible(conn, user, site_id, message):
    """Le titre et le statut valent pour tout le réseau. Le message reste un texte libre, qui peut
    nommer un lecteur : hors de la bibliothèque du document, il ne se consulte pas à froid."""
    sites = perimetre.sites_du_compte(conn, user)
    return message if sites is None or site_id in sites else None


@router.get("/api/circulation/exemplaire/{code_barres}", summary="Document retrouvé par son code-barres")
def exemplaire_par_code(code_barres: str, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    # Le catalogue est commun : un guichet reçoit légitimement le document d'une autre bibliothèque.
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT e.id, e.notice_id, e.code_barres, e.statut, e.site_id, e.message_circulation,
                   (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                    WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
                   FROM exemplaires e WHERE e.code_barres=%s""", (code_barres,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Code-barres inconnu")
    ligne["message_circulation"] = _message_lisible(conn, user, ligne["site_id"], ligne["message_circulation"])
    return ligne


class MessageDocumentIn(BaseModel):
    message: Optional[str] = None


@router.put("/api/exemplaires/{exemplaire_id}/message-circulation", summary="Message à afficher au prêt et au retour")
def message_document(exemplaire_id: int, body: MessageDocumentIn, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    cur = conn.cursor()
    cur.execute("SELECT site_id FROM exemplaires WHERE id=%s", (exemplaire_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Exemplaire introuvable")
    # La garde centrale laisse passer un exemplaire sans bibliothèque ; ici, il vaut pour le réseau.
    perimetre.exiger_site_de_l_objet(conn, user, ligne[0])
    cur.execute("UPDATE exemplaires SET message_circulation=%s WHERE id=%s", ((body.message or "").strip()[:500] or None, exemplaire_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.get("/api/exemplaires/{exemplaire_id}/message-circulation", summary="Message du document")
def lire_message_document(exemplaire_id: int, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    cur = conn.cursor()
    cur.execute("SELECT message_circulation, site_id FROM exemplaires WHERE id=%s", (exemplaire_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Exemplaire introuvable")
    return {"message": _message_lisible(conn, user, ligne[1], ligne[0])}


# ── Portail : avis et préférences du lecteur ─────────────────────────────────

@router.get("/api/public/mon-compte/avis", summary="Avis à montrer au lecteur sur son compte")
def avis_lecteur(patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    avis = []
    cur.execute("SELECT COUNT(*) AS n, MIN(date_retour_prevue) AS d FROM prets WHERE usager_id=%s AND statut='en_cours' AND date_retour_prevue<CURDATE()", (usager_id,))
    ligne = cur.fetchone()
    if ligne["n"]:
        avis.append({"genre": "retard", "gravite": "alerte", "texte": f"{ligne['n']} document(s) en retard, à rendre depuis le {ligne['d']:%d/%m/%Y}."})
    cur.execute("SELECT r.date_expiration, s.nom AS site, (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id "
                "WHERE z.notice_id=r.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre "
                "FROM reservations r LEFT JOIN sites s ON s.id=r.site_id WHERE r.usager_id=%s AND r.statut='disponible'", (usager_id,))
    for r in cur.fetchall():
        limite = f" jusqu'au {r['date_expiration']:%d/%m/%Y}" if r["date_expiration"] else ""
        avis.append({"genre": "reservation", "gravite": "info", "texte": f"Votre réservation « {r['titre'] or 'document'} » vous attend à {r['site'] or 'la bibliothèque'}{limite}."})
    delai = int(guichet.reglage(cur, "usager_alerte_renouvellement_jours", "30") or 0)
    cur.execute("SELECT u.date_expiration, u.site_id, s.nom FROM usagers u LEFT JOIN sites s ON s.id=u.site_id WHERE u.id=%s", (usager_id,))
    fiche = cur.fetchone()
    cur.execute("SELECT i.date_expiration, i.site_id, s.nom FROM usager_inscriptions i LEFT JOIN sites s ON s.id=i.site_id WHERE i.usager_id=%s", (usager_id,))
    inscriptions = cur.fetchall()
    echeances = [(l["date_expiration"], l["nom"]) for l in inscriptions if l["date_expiration"]]
    # La fiche vaut pour son site tant qu'aucune inscription n'y porte une échéance propre.
    if fiche and fiche["date_expiration"] and fiche["site_id"] not in {l["site_id"] for l in inscriptions}:
        echeances.append((fiche["date_expiration"], fiche["nom"] if inscriptions else None))
    for fin, site in echeances:
        jours = (fin - date.today()).days
        lieu = f" à {site}" if site else ""
        if jours < 0:
            avis.append({"genre": "cotisation", "gravite": "alerte", "texte": f"Votre inscription{lieu} a pris fin le {fin:%d/%m/%Y}. Pensez à la renouveler."})
        elif jours <= delai:
            avis.append({"genre": "cotisation", "gravite": "info", "texte": f"Votre inscription{lieu} prend fin le {fin:%d/%m/%Y}. Pensez à la renouveler."})
    cur.execute("SELECT COALESCE(SUM(montant),0) AS total FROM amendes WHERE usager_id=%s AND statut='en_cours'", (usager_id,))
    total = float(cur.fetchone()["total"] or 0)
    if total:
        avis.append({"genre": "penalite", "gravite": "alerte", "texte": f"Pénalités de retard à régler : {total:.2f} €.".replace(".", ",", 1)})
    cur.close()
    return avis


class PreferencesIn(BaseModel):
    accept_mail: bool = True
    accept_sms: bool = True
    accept_courrier: bool = True
    accept_newsletter: bool = True


@router.get("/api/public/mon-compte/canaux", summary="Préférences de communication du lecteur")
def lire_preferences(patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT accept_mail, accept_sms, accept_courrier, accept_newsletter FROM usagers WHERE id=%s", (patron["sub"],))
    ligne = cur.fetchone() or {}
    ouvert = guichet.reglage(cur, "reservation_sur_suggestion", "false") == "true"
    cur.close()
    return {**{k: bool(v) for k, v in ligne.items()}, "reservation_sur_suggestion": ouvert}


@router.put("/api/public/mon-compte/canaux", summary="Modifier ses préférences de communication")
def ecrire_preferences(body: PreferencesIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("UPDATE usagers SET accept_mail=%s, accept_sms=%s, accept_courrier=%s, accept_newsletter=%s WHERE id=%s",
                (int(body.accept_mail), int(body.accept_sms), int(body.accept_courrier), int(body.accept_newsletter), patron["sub"]))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/api/public/mon-compte/reservations/{resa_id}", summary="Annuler sa réservation depuis le portail")
def annuler_ma_reservation(resa_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    from routers.reservations_router import alerter_annulation, _reequilibrer_priorites
    cur = conn.cursor()
    cur.execute("SELECT usager_id, statut, notice_id, exemplaire_id FROM reservations WHERE id=%s", (resa_id,))
    ligne = cur.fetchone()
    if not ligne or ligne[0] != int(patron["sub"]):
        cur.close()
        raise HTTPException(404, "Réservation introuvable")
    if ligne[1] not in ("en_attente", "disponible", "suspendue", "en_transit"):
        cur.close()
        raise HTTPException(400, "Cette réservation est déjà close")
    cur.execute("UPDATE reservations SET statut='annulee', date_annulation=NOW() WHERE id=%s", (resa_id,))
    alerter_annulation(cur, resa_id, ligne[3], ligne[2], "lecteur")
    conn.commit()
    _reequilibrer_priorites(cur, conn, ligne[2])
    cur.close()
    return {"ok": True}
