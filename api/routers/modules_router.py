"""Administration des modules optionnels.

Deux routes seulement : lire l'état des modules, l'un après l'autre l'activer ou
l'éteindre. Le registre des modules et la règle d'activation en cascade vivent
dans ``services/modules.py`` ; ce fichier n'y ajoute que le contrôle des droits,
l'écriture du paramètre et la trace d'audit.

Toute bascule est journalisée : activer un module change ce que voient les
lecteurs du catalogue public, cela doit rester explicable après coup.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from auth import get_current_user, require_admin_general
from db import get_db
from services import audit_service
from services.modules import (
    MODULES,
    PAR_CLE,
    etat_modules,
    module_actif,
    prerequis_manquants,
)

router = APIRouter(prefix="/api/modules", tags=["modules"])


class BasculeIn(BaseModel):
    actif: bool


@router.get("")
def lister_modules(conn=Depends(get_db), _=Depends(require_admin_general)):
    """État de tous les modules déclarés, avec ce que chacun ouvre.

    L'écran d'administration et la documentation en ligne lisent cette route :
    la liste des fonctions apportées n'est écrite qu'une fois, dans le registre.
    """
    etat = etat_modules(conn)
    return [
        m.en_dict(etat.get(m.cle, False), prerequis_manquants(m.cle, etat))
        for m in MODULES
    ]


@router.get("/actifs")
def modules_actifs(conn=Depends(get_db), _=Depends(get_current_user)):
    """État seul, lisible par tout agent connecté.

    L'interface professionnelle en a besoin pour n'afficher que les écrans des
    modules ouverts. La route d'administration, elle, reste réservée : le détail
    de ce qu'un module non souscrit apporterait n'a pas à circuler.
    """
    # État EFFECTIF, prérequis compris : c'est ce que la garde d'API applique.
    # Renvoyer l'état brut ferait apparaître un écran dont les routes répondent 404.
    return {m.cle: module_actif(conn, m.cle) for m in MODULES}


@router.put("/{cle}")
def basculer_module(
    cle: str,
    body: BasculeIn,
    request: Request,
    conn=Depends(get_db),
    user=Depends(require_admin_general),
):
    """Active ou éteint un module.

    Deux garde-fous, qui évitent les états incohérents :

    - on n'active pas un module dont un prérequis est éteint ;
    - on n'éteint pas un module dont un autre module actif dépend.

    Dans les deux cas, le message dit quoi faire d'abord, plutôt que de refuser
    sans expliquer.
    """
    mod = PAR_CLE.get(cle)
    if mod is None:
        raise HTTPException(404, "Module inconnu.")

    etat = etat_modules(conn)

    if body.actif:
        manquants = prerequis_manquants(cle, etat)
        if manquants:
            noms = ", ".join(PAR_CLE[p].nom for p in manquants)
            raise HTTPException(
                409,
                f"Activez d'abord le module suivant : {noms}. "
                f"« {mod.nom} » s'appuie dessus.",
            )
    else:
        dependants = [
            autre.nom
            for autre in MODULES
            if cle in autre.prerequis and etat.get(autre.cle, False)
        ]
        if dependants:
            raise HTTPException(
                409,
                f"Éteignez d'abord le module suivant : {', '.join(dependants)}. "
                f"Il s'appuie sur « {mod.nom} ».",
            )

    cur = conn.cursor()
    cur.execute(
        "INSERT INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s) "
        "ON DUPLICATE KEY UPDATE valeur = VALUES(valeur)",
        (mod.cle_parametre, "true" if body.actif else "false",
         f"Module optionnel — {mod.nom}"),
    )
    conn.commit()
    cur.close()

    audit_service.journaliser(
        user.get("login") or user.get("sub") or "inconnu",
        "modules.activation" if body.actif else "modules.extinction",
        cible=mod.cle_parametre,
        ip=audit_service.client_ip(request),
        details={"module": mod.nom, "visible_du_public": mod.public},
    )

    etat = etat_modules(conn)
    return mod.en_dict(etat.get(cle, False), prerequis_manquants(cle, etat))
