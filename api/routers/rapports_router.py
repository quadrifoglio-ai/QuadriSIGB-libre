"""
Rapports statistiques mensuels — génération PDF téléchargeable.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from datetime import date
from db import get_db
from auth import get_current_user
from services.rapport_mensuel import generate_rapport_mensuel
# rapport_mensuel_pdf tire matplotlib (~60 Mo résidents) : importé dans la route,
# pas au chargement du module, pour ne pas le payer sur chaque démarrage d'API.


router = APIRouter(prefix="/api/rapports", tags=["rapports"])


@router.get("/mensuel", summary="Générer le rapport mensuel au format PDF",
    description="Génère un rapport mensuel PDF exportable directement. Sans site_id : rapport consolidé du réseau (comportement par défaut). Avec site_id : rapport scopé à ce site unique.")
def telecharger_rapport_mensuel(
    annee: int = Query(..., ge=2000, le=2100),
    mois: int = Query(..., ge=1, le=12),
    site_id: int = Query(None, description="Optionnel. Si omis, rapport consolidé du réseau."),
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    today = date.today()
    if (annee, mois) > (today.year, today.month):
        raise HTTPException(400, "Mois futur non disponible.")

    try:
        rapport = generate_rapport_mensuel(conn, annee, mois, site_id=site_id)
    except ValueError as e:
        raise HTTPException(400, str(e))

    from services.rapport_mensuel_pdf import rapport_to_pdf_bytes
    pdf_bytes = rapport_to_pdf_bytes(rapport, conn)
    scope_suffix = f"-site{site_id}" if site_id else "-reseau"
    filename = f"rapport-mensuel-{annee:04d}-{mois:02d}{scope_suffix}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
