"""Complétion d'adresse pour les écrans professionnels.

Même principe que la route publique : l'appel au service de normalisation part du
serveur, jamais du navigateur de l'agent. Voir `services/adresses.py` pour les
deux réglages qui pilotent la fonction.
"""
from fastapi import APIRouter, Depends, Query

from auth import get_current_user
from db import get_db
from services import adresses

router = APIRouter(prefix="/api/adresses", tags=["adresses"])


@router.get("/completer", summary="Propositions d'adresses",
    description="Normalise une adresse en cours de saisie (rue, code postal, commune).")
def completer(
    q: str = Query("", max_length=200, description="Adresse en cours de saisie"),
    limit: int = Query(5, ge=1, le=10),
    type: str = Query("housenumber", description="Granularité attendue : housenumber, street, municipality"),
    _user=Depends(get_current_user),
    conn=Depends(get_db),
):
    return adresses.completer(conn, q, limite=limit, type_adresse=type or None)


@router.get("/completer/etat", summary="La complétion d'adresse est-elle active ?",
    description="Permet aux écrans de saisie de masquer la zone de propositions "
                "quand la bibliothèque a coupé la fonction.")
def etat(_user=Depends(get_current_user), conn=Depends(get_db)):
    return {"active": adresses.est_active(conn)}
