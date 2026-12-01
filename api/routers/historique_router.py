"""Consultation de l'historique du catalogue : notices bibliographiques et
autorités.

Trois entrées, qui répondent à trois questions distinctes :

- « qu'est-il arrivé à cette notice ? » depuis la fiche ;
- « qu'a fait cette personne ? » depuis l'écran d'interrogation ;
- « qui intervient sur le catalogue ? » pour alimenter les filtres.

La trace elle-même est écrite ailleurs, au fil des modifications
(`services/historique_catalogage.py`). Ce module ne fait que la relire.
"""
from fastapi import APIRouter, Depends, Query
from typing import Optional

from db import get_db
from auth import get_current_user
from services import historique_catalogage as hist

router = APIRouter(prefix="/api/historique", tags=["historique-catalogage"])


@router.get("/notice/{notice_id}", summary="Historique d'une notice",
            description="Interventions successives sur une notice bibliographique : "
                        "création, modifications champ par champ, suppression, fusion, import.")
def historique_notice(notice_id: int, limit: int = Query(200, ge=1, le=1000),
                      offset: int = Query(0, ge=0),
                      conn=Depends(get_db), _=Depends(get_current_user)):
    return hist.historique_notice(conn, notice_id, limit=limit, offset=offset)


@router.get("/autorite/{autorite_id}", summary="Historique d'une autorité",
            description="Interventions successives sur une notice d'autorité.")
def historique_autorite(autorite_id: int, limit: int = Query(200, ge=1, le=1000),
                        offset: int = Query(0, ge=0),
                        conn=Depends(get_db), _=Depends(get_current_user)):
    return hist.historique_autorite(conn, autorite_id, limit=limit, offset=offset)


@router.get("/recherche", summary="Interroger l'historique du catalogue",
            description="Recherche les interventions par intervenant, action, champ, période "
                        "ou contenu. Répond à la question « quelles notices cette personne "
                        "a-t-elle modifiées, et qu'y a-t-elle changé ? ».")
def rechercher(entite: str = Query("notice", pattern="^(notice|autorite)$"),
               agent: Optional[str] = None,
               action: Optional[str] = None,
               champ: Optional[str] = None,
               du: Optional[str] = None,
               au: Optional[str] = None,
               entite_id: Optional[int] = None,
               texte: Optional[str] = None,
               limit: int = Query(200, ge=1, le=1000),
               offset: int = Query(0, ge=0),
               conn=Depends(get_db), _=Depends(get_current_user)):
    return hist.rechercher(conn, entite=entite, agent=agent, action=action, champ=champ,
                           du=du, au=au, notice_id=entite_id, texte=texte,
                           limit=limit, offset=offset)


@router.get("/intervenants", summary="Personnes intervenues sur le catalogue",
            description="Liste des intervenants avec leur nombre d'interventions et la date "
                        "de la dernière, pour alimenter le filtre de l'écran d'interrogation.")
def intervenants(entite: str = Query("notice", pattern="^(notice|autorite)$"),
                 conn=Depends(get_db), _=Depends(get_current_user)):
    return hist.intervenants(conn, entite=entite)
