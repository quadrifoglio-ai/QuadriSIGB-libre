"""Enseignement supérieur : usages des ressources électroniques et catalogue collectif.

Ces adresses n'existent que si le module « Enseignement supérieur » est actif.
La garde est posée sur le routeur entier et non route par route, pour qu'une
route ajoutée demain soit protégée sans qu'on ait à y penser : une médiathèque de
lecture publique ne voit ni l'écran, ni l'entrée de menu, ni l'adresse.

Le module dépend des ressources électroniques, et cette dépendance a un sens
concret ici : sans base de connaissance des bouquets, un relevé d'usage n'est
qu'une liste de titres consultés, impossible à rapporter à ce que l'établissement
paie. C'est le rapprochement des deux qui produit le coût par usage.

Deux circuits y vivent. Le premier moissonne les relevés d'usage normalisés chez
les éditeurs. Le second suit les échanges avec le catalogue collectif national :
rapport quotidien des notices qui ne sont pas passées, reprise d'une notice après
correction, et contrôle des identifiants du réseau présents dans la base locale.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from auth import get_current_user, require_module_admin
from services import (edi, entites_relations, esr_identites, esr_licences, esr_sudoc,
                      esr_usages, sudoc, supann, sushi)
from services.modules import exige_module

MODULE = "enseignement_superieur"

router = APIRouter(
    prefix="/api/esr",
    tags=["enseignement-superieur"],
    dependencies=[Depends(exige_module(MODULE))],
)

admin_esr = require_module_admin(MODULE)


class CompteSushi(BaseModel):
    nom: str = Field(..., max_length=200)
    url_base: str = Field(..., max_length=500,
                          description="Adresse du service SUSHI de la plateforme")
    fournisseur_id: Optional[int] = None
    customer_id: str = Field("", max_length=200)
    requestor_id: str = Field("", max_length=200)
    api_key: str = Field("", max_length=200)
    plateforme: str = Field("", max_length=120)
    actif: bool = True


class CompteSushiModifie(BaseModel):
    nom: Optional[str] = Field(None, max_length=200)
    url_base: Optional[str] = Field(None, max_length=500)
    fournisseur_id: Optional[int] = None
    customer_id: Optional[str] = Field(None, max_length=200)
    requestor_id: Optional[str] = Field(None, max_length=200)
    api_key: Optional[str] = Field(None, max_length=200,
                                   description="Laissé vide, le jeton en place est conservé")
    plateforme: Optional[str] = Field(None, max_length=120)
    actif: Optional[bool] = None


class Collecte(BaseModel):
    rapports: List[str] = Field(default_factory=lambda: ["tr_j1"])
    debut: str = Field(..., pattern=r"^\d{4}-\d{2}$", description="Mois de début, AAAA-MM")
    fin: str = Field(..., pattern=r"^\d{4}-\d{2}$", description="Mois de fin, AAAA-MM")


# ── Points de collecte ────────────────────────────────────────────────────────

@router.get("/sushi/comptes")
def lister_comptes(user=Depends(get_current_user)):
    """Points de collecte déclarés. Les jetons ne ressortent jamais en clair."""
    return {"comptes": esr_usages.comptes(), "rapports": sushi.RAPPORTS}


@router.post("/sushi/comptes", status_code=201)
def creer_compte(demande: CompteSushi, user=Depends(admin_esr)):
    return {"id": esr_usages.creer_compte(demande.model_dump())}


@router.put("/sushi/comptes/{identifiant}")
def modifier_compte(identifiant: int, demande: CompteSushiModifie, user=Depends(admin_esr)):
    donnees = {k: v for k, v in demande.model_dump().items() if v is not None}
    if not esr_usages.modifier_compte(identifiant, donnees):
        raise HTTPException(404, "Point de collecte introuvable ou rien à modifier.")
    return {"message": "Point de collecte mis à jour."}


@router.delete("/sushi/comptes/{identifiant}")
def supprimer_compte(identifiant: int, user=Depends(admin_esr)):
    if not esr_usages.supprimer_compte(identifiant):
        raise HTTPException(404, "Point de collecte introuvable.")
    return {"message": "Point de collecte supprimé, avec les relevés qu'il portait."}


@router.post("/sushi/comptes/{identifiant}/collecter")
def collecter(identifiant: int, demande: Collecte, user=Depends(admin_esr)):
    """Moissonne les rapports demandés sur la période et range les relevés.

    Remoissonner une période déjà collectée corrige les valeurs au lieu de les
    additionner : la clé d'unicité porte sur le compte, le rapport, le mois, le
    titre et la métrique.
    """
    inconnus = [r for r in demande.rapports if r.lower() not in sushi.RAPPORTS]
    if inconnus:
        raise HTTPException(400, f"Rapport inconnu : {', '.join(inconnus)}.")
    try:
        return esr_usages.collecter(identifiant, [r.lower() for r in demande.rapports],
                                    f"{demande.debut}-01", f"{demande.fin}-28")
    except ValueError as e:
        raise HTTPException(404, str(e))


# ── Synthèses ─────────────────────────────────────────────────────────────────

@router.get("/usages/annees")
def annees(user=Depends(get_current_user)):
    return {"annees": esr_usages.annees_disponibles()}


@router.get("/usages/titres")
def usages_par_titre(annee: Optional[int] = None,
                     rapport: str = Query("TR_J1"),
                     metrique: str = Query(sushi.METRIQUE_DE_REFERENCE),
                     compte_id: Optional[int] = None,
                     limite: int = Query(100, ge=1, le=1000),
                     user=Depends(get_current_user)):
    return {"titres": esr_usages.synthese_par_titre(
        annee=annee, rapport=rapport, metrique=metrique,
        compte_id=compte_id, limite=limite), "metrique": metrique}


@router.get("/usages/mois")
def usages_par_mois(annee: Optional[int] = None,
                    rapport: str = Query("TR_J1"),
                    metrique: str = Query(sushi.METRIQUE_DE_REFERENCE),
                    compte_id: Optional[int] = None,
                    user=Depends(get_current_user)):
    return {"mois": esr_usages.synthese_par_mois(
        annee=annee, rapport=rapport, metrique=metrique, compte_id=compte_id)}


@router.get("/usages/cout-par-usage")
def cout_par_usage(annee: Optional[int] = None,
                   metrique: str = Query(sushi.METRIQUE_DE_REFERENCE),
                   user=Depends(get_current_user)):
    """Coût d'une consultation, bouquet par bouquet.

    Le nombre de titres rapprochés accompagne chaque ligne : un coût calculé sur
    trois titres sur deux cents n'est pas une mesure de l'ensemble, et l'écran
    doit pouvoir le dire.
    """
    return {"bouquets": esr_usages.cout_par_usage(annee=annee, metrique=metrique)}


@router.get("/usages/export.csv")
def exporter_usages(annee: Optional[int] = None,
                    rapport: str = Query("TR_J1"),
                    metrique: str = Query(sushi.METRIQUE_DE_REFERENCE),
                    compte_id: Optional[int] = None,
                    user=Depends(get_current_user)):
    """Relevés au format tableur, pour une transmission à la tutelle ou à l'ABES."""
    import csv
    import io

    lignes = esr_usages.synthese_par_titre(annee=annee, rapport=rapport, metrique=metrique,
                                           compte_id=compte_id, limite=1000)
    tampon = io.StringIO()
    plume = csv.writer(tampon, delimiter=";")
    plume.writerow(["Titre", "ISSN", "ISBN", "Éditeur", "Plateforme", metrique])
    for l in lignes:
        plume.writerow([l["titre"], l["issn"], l["isbn"], l["editeur"], l["plateforme"],
                        l["total"]])
    return Response(
        content="﻿" + tampon.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition":
                 f'attachment; filename="usages_{rapport}_{annee or ""}.csv"'})


# ── Circuit avec le catalogue collectif ───────────────────────────────────────

class ZonesProtegees(BaseModel):
    zones: List[str] = Field(..., description="Codes de zones, tranches admises : 92X")


class Bibliotheque(BaseModel):
    rcr: str = Field(..., max_length=20, description="Numéro de la bibliothèque")
    nom: str = Field(..., max_length=200)
    site_id: Optional[int] = None


class NoticeAControler(BaseModel):
    zones: List[dict] = Field(..., description="Zones de la notice, telles qu'à la saisie")


@router.get("/sudoc/zones-protegees")
def lire_zones_protegees(user=Depends(get_current_user)):
    """Zones locales préservées lors des mises à jour venues du réseau."""
    configurees = esr_sudoc.zones_protegees_configurees()
    return {"zones": configurees, "developpees": sorted(sudoc.zones_protegees(configurees)),
            "defaut": list(sudoc.ZONES_LOCALES_DEFAUT)}


@router.put("/sudoc/zones-protegees")
def ecrire_zones_protegees(demande: ZonesProtegees, user=Depends(admin_esr)):
    return {"zones": esr_sudoc.enregistrer_zones_protegees(demande.zones)}


@router.get("/sudoc/bibliotheques")
def lister_bibliotheques(user=Depends(get_current_user)):
    """Correspondance entre numéro de bibliothèque et nom, pour le rapport."""
    return {"bibliotheques": esr_sudoc.bibliotheques()}


@router.post("/sudoc/bibliotheques", status_code=201)
def declarer_bibliotheque(demande: Bibliotheque, user=Depends(admin_esr)):
    esr_sudoc.enregistrer_bibliotheque(demande.rcr, demande.nom, demande.site_id)
    return {"message": "Bibliothèque enregistrée."}


@router.delete("/sudoc/bibliotheques/{identifiant}")
def retirer_bibliotheque(identifiant: int, user=Depends(admin_esr)):
    if not esr_sudoc.supprimer_bibliotheque(identifiant):
        raise HTTPException(404, "Bibliothèque introuvable.")
    return {"message": "Bibliothèque retirée."}


@router.post("/sudoc/importer")
async def importer_lot(fichier: UploadFile = File(...),
                       source: str = Query("reseau", max_length=40),
                       user=Depends(admin_esr)):
    """Intègre un lot de notices reçu du catalogue collectif.

    Chaque notice met à jour la notice locale correspondante sans emporter ses
    zones locales, et ce qui ne passe pas devient une ligne du rapport du jour,
    avec son motif et de quoi la reprendre.
    """
    contenu = await fichier.read()
    if not contenu:
        raise HTTPException(400, "Fichier vide.")
    return esr_sudoc.importer_lot(contenu, nom_fichier=fichier.filename or "",
                                  source=source)


@router.get("/sudoc/rapport")
def rapport_du_jour(jour: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
                    inclure_corriges: bool = False,
                    user=Depends(get_current_user)):
    """Rapport d'import, groupé par cause de rejet.

    Le regroupement par cause est ce qui le rend exploitable : dix notices
    rejetées pour la même raison se corrigent d'un geste.
    """
    from datetime import date as _date
    jour_demande = _date.fromisoformat(jour) if jour else None
    return esr_sudoc.rapport(jour_demande, inclure_corriges=inclure_corriges)


@router.get("/sudoc/rapport/jours")
def jours_disponibles(user=Depends(get_current_user)):
    return {"jours": esr_sudoc.jours_avec_rapport()}


@router.post("/sudoc/echecs/{identifiant}/relancer")
def relancer_notice(identifiant: int, user=Depends(admin_esr)):
    """Reprend la notice au réseau et refusionne, zones locales préservées."""
    try:
        return esr_sudoc.relancer(identifiant)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.post("/sudoc/echecs/{identifiant}/classer")
def classer_echec(identifiant: int, user=Depends(admin_esr)):
    """Marque une ligne comme traitée sans passer par une reprise automatique."""
    if not esr_sudoc.marquer_corrige(identifiant):
        raise HTTPException(404, "Ligne du rapport introuvable.")
    return {"message": "Ligne classée."}


@router.get("/sudoc/controle-identifiants")
def controler_identifiants(limite: int = Query(200, ge=1, le=1000),
                           user=Depends(get_current_user)):
    """Doublons d'identifiant et identifiants mal formés dans la base locale."""
    return esr_sudoc.controle_des_identifiants(limite)


@router.post("/sudoc/controler-notice")
def controler_notice(demande: NoticeAControler, user=Depends(get_current_user)):
    """Contrôle une notice avant enregistrement, à la saisie comme à l'import.

    La forme de l'identifiant du catalogue collectif est vérifiée sans tolérance,
    et les identifiants de la zone 035 sont rendus dans l'ordre où ils doivent
    être écrits, celui du réseau en tête.
    """
    return sudoc.controler_notice(demande.zones, esr_sudoc.zones_protegees_configurees())


# ── Données d'identité venues de l'annuaire ───────────────────────────────────

class ReglageIdentites(BaseModel):
    correspondances: Optional[dict] = Field(
        None, description="Champ du compte -> attribut d'annuaire")
    champs_locaux: Optional[dict] = Field(
        None, description="Champ de statistique -> {libelle, attribut, aide}")


class AttributsDEssai(BaseModel):
    attributs: dict = Field(..., description="Attributs d'un compte d'essai")


class Versement(BaseModel):
    comptes: List[dict] = Field(..., description="Comptes, tels que l'annuaire les rend")
    duree_defaut: Optional[int] = Field(
        None, ge=1, le=3650,
        description="Durée en jours appliquée quand l'annuaire ne donne pas de terme")


@router.get("/identites/reglage")
def lire_reglage_identites(user=Depends(get_current_user)):
    """Correspondances en vigueur et attributs attendus de l'annuaire."""
    r = esr_identites.reglage()
    r["attributs_attendus"] = supann.attributs_attendus(r["correspondances"],
                                                        r["champs_locaux"])
    r["populations"] = supann.POPULATIONS
    return r


@router.put("/identites/reglage")
def ecrire_reglage_identites(demande: ReglageIdentites, user=Depends(admin_esr)):
    return esr_identites.enregistrer_reglage(demande.correspondances, demande.champs_locaux)


@router.post("/identites/simuler")
def simuler_compte(demande: AttributsDEssai, user=Depends(get_current_user)):
    """Montre le compte que produirait ce jeu d'attributs, sans rien écrire.

    À employer avant de brancher l'annuaire : la liste des attributs attendus mais
    absents dit exactement ce qu'il faut demander à la direction des systèmes
    d'information.
    """
    return esr_identites.simuler(demande.attributs)


@router.post("/identites/verser")
def verser_comptes(demande: Versement, user=Depends(admin_esr)):
    """Verse un lot de comptes. Met à jour l'existant, ne supprime jamais.

    Un compte absent du lot est signalé mais conservé : un export incomplet ne
    doit pas fermer des comptes valides.
    """
    return esr_identites.verser(demande.comptes, duree_defaut=demande.duree_defaut)


@router.get("/identites/statistiques")
def statistiques_identites(cle: str = Query("categorie_population", max_length=60),
                           user=Depends(get_current_user)):
    return {"cle": cle, "effectifs": esr_identites.statistiques(cle),
            "cles": esr_identites.cles_disponibles()}


@router.get("/identites/usagers/{usager_id}")
def champs_locaux_usager(usager_id: int, user=Depends(get_current_user)):
    """Champs de statistique d'un compte, pour la fiche du lecteur."""
    return {"champs": esr_identites.champs_locaux_du_compte(usager_id)}


# ── Commandes : message au fournisseur, bon au système financier ──────────────

class CommandeEDI(BaseModel):
    commande: dict = Field(..., description="Commande telle que l'application la connaît")
    emetteur: str = Field(..., max_length=40, description="Identifiant de l'établissement")
    destinataire: str = Field(..., max_length=40, description="Identifiant du fournisseur")


class ReponseFournisseur(BaseModel):
    message: str = Field(..., description="Message reçu du fournisseur")


class Annulation(CommandeEDI):
    motif: str = Field("", max_length=350)


@router.post("/commandes/message")
def composer_message(demande: CommandeEDI, user=Depends(get_current_user)):
    """Compose le message de commande normalisé à transmettre au fournisseur."""
    return {"message": edi.message_commande(demande.commande,
                                            emetteur=demande.emetteur,
                                            destinataire=demande.destinataire)}


@router.post("/commandes/annulation")
def composer_annulation(demande: Annulation, user=Depends(get_current_user)):
    """Compose l'annulation d'une commande déjà transmise, motif compris."""
    return {"message": edi.message_annulation(demande.commande, emetteur=demande.emetteur,
                                              destinataire=demande.destinataire,
                                              motif=demande.motif)}


@router.post("/commandes/reponse")
def lire_reponse_fournisseur(demande: ReponseFournisseur, user=Depends(get_current_user)):
    """Lit une réponse de fournisseur : acceptée, modifiée, rejetée, et pourquoi.

    Un code de réponse inconnu n'est pas rangé de force dans une case connue : il
    ressort tel quel, avec le statut « à examiner ». Prendre un refus pour un
    accord coûterait une commande.
    """
    return edi.lire_reponse(demande.message)


@router.post("/commandes/bon-financier")
def bon_financier(demande: CommandeEDI, exercice: Optional[int] = None,
                  user=Depends(get_current_user)):
    """Pièce destinée au système financier de l'établissement.

    La création y reste semi-automatique : le système produit la pièce, un agent
    la valide dans son outil.
    """
    return edi.bon_pour_le_systeme_financier(demande.commande, exercice=exercice)


@router.post("/commandes/bon-financier.csv")
def bon_financier_tableur(demande: CommandeEDI, exercice: Optional[int] = None,
                          user=Depends(get_current_user)):
    bon = edi.bon_pour_le_systeme_financier(demande.commande, exercice=exercice)
    return Response(content="\ufeff" + edi.bon_en_tableur(bon),
                    media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition":
                             f'attachment; filename="bon_{bon["numero_commande"]}.csv"'})


# ── Export au modèle entités-relations ────────────────────────────────────────

@router.get("/entites-relations/notice/{notice_id}")
def entites_d_une_notice(notice_id: int, forme: str = Query("json", pattern="^(json|rdf)$"),
                         base: str = Query("", max_length=200),
                         user=Depends(get_current_user)):
    """Projette une notice en œuvre, réalisation, édition matérielle et exemplaires."""
    from db import get_db_connection
    from routers.notices import fetch_notice

    conn = get_db_connection()
    try:
        notice = fetch_notice(conn, notice_id)
        # Sans racine imposée par l'appelant, on prend celle du produit : les
        # identifiants portent alors le domaine de l'établissement.
        racine = base or entites_relations.base_reglee(conn)
    finally:
        conn.close()
    if not notice:
        raise HTTPException(404, "Notice introuvable.")

    entites = entites_relations.entites_depuis_notice(notice)
    if forme == "rdf":
        contenu = entites_relations.en_rdf_xml(entites, racine)
        return Response(content=contenu, media_type="application/rdf+xml; charset=utf-8")
    return {"entites": entites,
            "objets": entites_relations.en_json_ld(entites, racine),
            "base": racine}


@router.get("/entites-relations/apercu")
def apercu_entites(limite: int = Query(200, ge=1, le=2000),
                   user=Depends(get_current_user)):
    """Mesure ce que le modèle donnerait sur le catalogue : œuvres et regroupements.

    C'est le jalon qui manque le plus souvent à une feuille de route : savoir, sur
    son propre catalogue, combien d'éditions se regrouperaient effectivement sous
    une même œuvre. La mesure est bornée et l'annonce.
    """
    from db import get_db_connection
    from routers.notices import fetch_notice

    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM notices WHERE statut = 'valide' ORDER BY id LIMIT %s",
                    (limite,))
        identifiants = [r[0] for r in cur.fetchall()]
        cur.close()
        projections = []
        for identifiant in identifiants:
            notice = fetch_notice(conn, identifiant)
            if notice:
                projections.append(entites_relations.entites_depuis_notice(notice))
    finally:
        conn.close()

    resultat = entites_relations.regrouper_par_oeuvre(projections)
    resultat["notices_examinees"] = len(projections)
    resultat["borne"] = limite
    return resultat


# ── Licences nationales ───────────────────────────────────────────────────────

@router.get("/licences-nationales")
def lister_corpus(user=Depends(get_current_user)):
    """Corpus acquis par licence nationale et part déjà visible au catalogue."""
    return {"corpus": esr_licences.corpus()}


@router.post("/licences-nationales/{bouquet_id}/signaler")
def signaler_corpus(bouquet_id: int, limite: int = Query(500, ge=1, le=5000),
                    user=Depends(admin_esr)):
    """Crée les notices manquantes, sans passer par une commande.

    Le traitement est borné et renvoie le reste à faire : un corpus porte parfois
    des dizaines de milliers de titres, et une opération sans fin ne laisserait
    aucune prise.
    """
    try:
        return esr_licences.signaler(bouquet_id, limite=limite)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.delete("/licences-nationales/{bouquet_id}/signalement")
def retirer_signalement(bouquet_id: int, user=Depends(admin_esr)):
    """Retire les notices que le signalement a créées, et elles seules.

    Une notice reprise par la bibliothèque — enrichie ou porteuse d'un exemplaire —
    est conservée : elle lui appartient désormais.
    """
    return esr_licences.retirer(bouquet_id)
