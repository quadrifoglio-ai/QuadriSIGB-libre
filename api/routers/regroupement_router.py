"""Réglages du regroupement par œuvre et suivi de la file de réindexation.

Le catalogue public rassemble les éditions d'un même texte sous une seule
entrée. Les règles qui décident de ce rapprochement se règlent ici, et tout
changement de règle entraîne le recalcul de la clé d'œuvre sur l'ensemble du
catalogue : la demande est déposée dans la file, que le planificateur vide.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from auth import get_current_user, require_admin_general
from db import get_db
from services import entites_relations, file_reindexation, regroupement
from services.work_key import MODES_PROVENANCE, REGLES_DEFAUT

router = APIRouter(prefix="/api/regroupement", tags=["regroupement"])


def _identifiant(user) -> Optional[int]:
    """Identifiant numérique de l'agent, quand le jeton en porte un."""
    if not isinstance(user, dict):
        return None
    try:
        return int(user.get("sub") or user.get("id"))
    except (TypeError, ValueError):
        return None


class ReglesIn(BaseModel):
    actif: bool = True
    titre_uniforme_prioritaire: bool = True
    auteur_obligatoire: bool = True
    retirer_articles_initiaux: bool = True
    provenance: str = "ignoree"
    provenances_isolees: List[str] = []
    types_doc_exclus: List[str] = []


@router.get("/regles", summary="Règles de regroupement des éditions sous une œuvre",
            description="Règles en vigueur, valeurs par défaut, agences de catalogage "
                        "rencontrées dans le catalogue et types de document disponibles.")
def lire_regles(conn=Depends(get_db), _=Depends(get_current_user)):
    return {
        "regles": regroupement.charger(conn),
        "defauts": REGLES_DEFAUT,
        "modes_provenance": list(MODES_PROVENANCE),
        "provenances": regroupement.provenances_du_catalogue(conn),
        "types_doc": regroupement.types_de_document(conn),
        "base_entites": entites_relations.base_reglee(conn),
    }


@router.put("/regles", summary="Enregistrer les règles de regroupement",
            description="Enregistre les règles et dépose une demande de réindexation "
                        "complète : la clé d'œuvre de chaque notice est recalculée, et "
                        "les entités Œuvre du fichier d'autorité sont reconstruites.")
def ecrire_regles(corps: ReglesIn, conn=Depends(get_db), user=Depends(require_admin_general)):
    regles = regroupement.enregistrer(conn, corps.model_dump())
    tache_id = file_reindexation.deposer(
        conn, "regles_regroupement",
        libelle="Changement des règles de regroupement par œuvre",
        demande_par=_identifiant(user))
    return {"regles": regles, "tache_id": tache_id,
            "message": "Règles enregistrées. La réindexation du catalogue est en file "
                       "d'attente ; elle démarre dans la minute."}


@router.get("/file", summary="File de réindexation",
            description="Demandes de réindexation déposées par une modification "
                        "d'autorité ou par un changement de règles de regroupement.")
def lire_file(limite: int = 20, conn=Depends(get_db), _=Depends(get_current_user)):
    return file_reindexation.etat(conn, limite=limite)


@router.post("/file/traiter", summary="Traiter la file sans attendre le planificateur",
             description="Lance immédiatement le traitement des demandes en attente, "
                         "dans un fil séparé. Sans effet si un traitement court déjà.")
def traiter_file(maximum: int = 3, _=Depends(require_admin_general)):
    lance = file_reindexation.lancer_en_arriere_plan(maximum=maximum)
    return {"lance": lance,
            "message": "Traitement lancé." if lance
                       else "Un traitement est déjà en cours ; la file sera vidée."}


@router.post("/reindexer-autorite/{autorite_id}",
             summary="Réindexer les notices reliées à une autorité",
             description="Dépose une demande de réindexation pour une autorité donnée. "
                         "Le dépôt est automatique lors d'une modification ; cette route "
                         "sert à rejouer un traitement.")
def reindexer_autorite(autorite_id: int, conn=Depends(get_db),
                       user=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT forme_retenue FROM autorites WHERE id=%s", (autorite_id,))
    ligne = cur.fetchone()
    cur.close()
    forme = ligne[0] if ligne else ""
    tache_id = file_reindexation.deposer_pour_autorite(
        conn, autorite_id, libelle=forme or f"Autorité {autorite_id}",
        demande_par=_identifiant(user))
    return {"tache_id": tache_id, "autorite_id": autorite_id}


class ApercuIn(BaseModel):
    """Notice fictive servant à éprouver les règles avant de les enregistrer."""
    auteur: Optional[str] = None
    titre_uniforme: Optional[str] = None
    titre_propre: Optional[str] = None
    provenance: Optional[str] = None
    type_doc: Optional[str] = None


class SimulationIn(BaseModel):
    regles: ReglesIn
    notices: List[ApercuIn] = []


@router.post("/simuler", summary="Éprouver des règles sur des exemples",
             description="Calcule la clé d'œuvre de quelques notices d'exemple avec les "
                         "règles proposées, sans rien enregistrer ni réindexer.")
def simuler(corps: SimulationIn, _=Depends(get_current_user)):
    from services.work_key import calculer_cle
    regles = corps.regles.model_dump()
    resultats = []
    for notice in corps.notices:
        cle = calculer_cle(auteur=notice.auteur, titre_uniforme=notice.titre_uniforme,
                           titre_propre=notice.titre_propre, provenance=notice.provenance,
                           type_doc=notice.type_doc, regles=regles)
        resultats.append({**notice.model_dump(), "cle": cle,
                          "regroupee": cle is not None})
    groupes: dict = {}
    for resultat in resultats:
        if resultat["cle"]:
            groupes.setdefault(resultat["cle"], 0)
            groupes[resultat["cle"]] += 1
    return {"resultats": resultats, "nb_groupes": len(groupes),
            "nb_isolees": sum(1 for r in resultats if not r["cle"])}
