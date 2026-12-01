"""Index central de découverte : recherche publique et administration de l'index.

Deux routeurs, parce que les deux publics n'ont rien à voir. Le premier est ouvert
au lecteur, qui cherche un article sans avoir de compte ; le second est réservé à
l'administration du module, qui conduit les ingestions et surveille l'avancement.

Les deux sont gardés par le module « Index central de découverte ». Quand il est
éteint, ces adresses n'existent pas : c'est une garde de routeur et non de route,
pour qu'une route ajoutée demain soit protégée sans qu'on ait à y penser. Une
médiathèque de lecture publique qui n'a pas activé le module ne voit donc ni
l'écran, ni l'entrée de menu, ni l'adresse.

L'index dit ce qui existe, il ne décide pas de l'accès : le rattachement d'un
résultat aux bouquets souscrits est calculé par le module des ressources
électroniques, dont celui-ci dépend.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from services import rate_limit
from pydantic import BaseModel, Field

from auth import get_current_user, require_module_admin
from services import decouverte
from services import index_central as ic
from services import index_central_moissons as moissons
from services import index_central_moteur as moteur
from services import index_central_moteurs as moteurs
from services import veille_index
from services.modules import exige_module

MODULE = "index_central"

router = APIRouter(
    prefix="/api/index-central",
    tags=["index-central"],
    dependencies=[Depends(exige_module(MODULE))],
)

public_router = APIRouter(
    prefix="/api/public/index-central",
    tags=["index-central"],
    dependencies=[Depends(exige_module(MODULE))],
)

admin_index = require_module_admin(MODULE)

# Une page de résultats reste bornée : au-delà, l'affichage cesse d'être lisible
# et la charge du moteur croît sans profit pour le lecteur.
PAR_PAGE_MAX = 100


# ── Recherche, côté lecteur ───────────────────────────────────────────────────

@public_router.get("/recherche")
def recherche_publique(q: str = Query("", description="Termes recherchés"),
                       facette: Optional[List[str]] = Query(None, description="champ:valeur"),
                       page: int = Query(1, ge=1),
                       par_page: int = Query(20, ge=1, le=PAR_PAGE_MAX),
                       tri: str = Query("", description="annee ou cite_par"),
                       accessible_seulement: bool = Query(False)):
    """Cherche dans l'index et rattache à chaque résultat ses accès réels."""
    return moteur.rechercher(q, filtres=moteur.filtres_depuis_facettes(facette), page=page,
                             par_page=par_page, tri=tri,
                             accessible_seulement=accessible_seulement)


@public_router.get("/recherche-unifiee")
def recherche_unifiee(q: str = Query("", description="Termes recherchés"),
                      annee: Optional[List[str]] = Query(None, description="Facette commune"),
                      langue: Optional[List[str]] = Query(None, description="Facette commune"),
                      facette: Optional[List[str]] = Query(None, description="champ:valeur, index seul"),
                      page: int = Query(1, ge=1),
                      par_page: int = Query(10, ge=1, le=PAR_PAGE_MAX),
                      portee: str = Query("tout", pattern="^(tout|catalogue|index)$"),
                      tri: str = Query("", description="annee ou cite_par, sur l'index seul"),
                      accessible_seulement: bool = Query(False)):
    """Interroge d'une même requête le catalogue local et l'index central.

    Les deux ensembles sont renvoyés séparément, avec leur total : les scores de
    deux moteurs ne se comparent pas, et le lecteur distingue de toute façon ce
    que la bibliothèque détient de ce qui existe. L'année et la langue sont des
    facettes communes et filtrent les deux fonds à la fois.
    """
    return decouverte.rechercher(q, annees=annee, langues=langue,
                                 facettes_index=moteur.filtres_depuis_facettes(facette),
                                 page=page, par_page=par_page, portee=portee, tri=tri,
                                 accessible_seulement=accessible_seulement)


@public_router.get("/reference/{identifiant}")
def reference_publique(identifiant: str):
    """Une référence par son adresse pérenne, avec sa citation et ses accès."""
    doc = moteur.reference(identifiant)
    if not doc:
        raise HTTPException(404, "Référence introuvable dans l'index central.")
    return doc


@public_router.get("/facettes")
def facettes_disponibles():
    """Vocabulaire des facettes, pour que l'écran n'ait pas à le deviner."""
    return {"facettes": moteur.FACETTES, "triables": moteur.TRIABLES}


# ── Veille du lecteur sur les nouveautés ──────────────────────────────────────

class Veille(BaseModel):
    courriel: str = Field(..., max_length=200)
    libelle: str = Field("", max_length=200, description="Nom donné par le lecteur")
    requete: str = Field("", max_length=500)
    facettes: List[str] = Field(default_factory=list, description="champ:valeur")
    frequence: str = Field("hebdomadaire", pattern="^(hebdomadaire|mensuelle)$")


@public_router.post("/veille", status_code=201)
def creer_veille(demande: Veille, _rl=Depends(rate_limit.limiter("index_central_veille", max_calls=5, window_s=3600))):
    """Enregistre une recherche à surveiller et renvoie le jeton d'arrêt.

    Aucun compte n'est demandé : une adresse suffit, et le jeton rendu permet au
    lecteur d'arrêter sa veille depuis n'importe quel message reçu.
    """
    try:
        return veille_index.creer(courriel=demande.courriel, libelle=demande.libelle,
                                  requete=demande.requete, facettes=demande.facettes,
                                  frequence=demande.frequence)
    except ValueError as e:
        raise HTTPException(400, str(e))


@public_router.delete("/veille/{jeton}")
def arreter_veille(jeton: str):
    """Arrête une veille par son jeton, sans authentification."""
    if not veille_index.arreter(jeton):
        raise HTTPException(404, "Cette veille n'existe pas ou est déjà arrêtée.")
    return {"message": "Veille arrêtée. Vous ne recevrez plus de message à ce sujet."}


# ── Administration de l'index ─────────────────────────────────────────────────

class Ingestion(BaseModel):
    chantier: str = Field("general", max_length=64,
                          description="Périmètre d'ingestion, un point de reprise par chantier")
    source: str = Field("openalex", max_length=32,
                        description="Source moissonnée, ou « toutes » pour les cinq")
    filtre: str = Field("", max_length=500,
                        description="Filtre de la source désignée, dans la syntaxe de celle-ci")
    filtres: dict = Field(default_factory=dict,
                          description="Filtre par source, lu quand l'ingestion vise les cinq")
    lots: int = Field(5, ge=1, le=200)
    par_lot: int = Field(200, ge=10, le=200)
    courriel: str = Field("", max_length=120,
                          description="Adresse annoncée à la source, qui donne droit à une file rapide")


class Enrichissement(BaseModel):
    champs: dict = Field(..., description="Champs locaux à appliquer à la référence")


class Moteur(BaseModel):
    moteur: str = Field(..., description="Moteur d'indexation retenu")


@router.get("/etat")
def etat_de_l_index(user=Depends(get_current_user)):
    """Avancement des chantiers, moteur actif et volume indexé."""
    return {
        "moteur": moteurs.nom_backend(),
        "documents": moteurs.moteur().compter(),
        "chantiers": moteur.etat(),
        "facettes": moteur.FACETTES,
    }


@router.get("/moteurs")
def moteurs_disponibles(user=Depends(get_current_user)):
    """Moteurs d'indexation livrés, avec ce qui distingue chacun et le moteur actif."""
    actif = moteurs.nom_backend()
    return {
        "actif": actif,
        "moteurs": [{"cle": cle, **moteurs.DESCRIPTIONS[cle]} for cle in moteurs.BACKENDS],
    }


@router.put("/moteur")
def choisir_moteur(demande: Moteur, user=Depends(admin_index)):
    """Retient un moteur d'indexation pour l'index central.

    Chaque moteur tient son propre index : après une bascule, l'index du nouveau
    moteur est vide tant qu'il n'a pas été créé puis alimenté. Les points de
    reprise des chantiers sont conservés, l'ingestion reprend donc où elle en
    était plutôt que de tout recommencer.
    """
    try:
        retenu = moteurs.definir_backend(demande.moteur)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "moteur": retenu,
        "message": f"Moteur retenu : {moteurs.DESCRIPTIONS[retenu]['libelle']}. "
                   "Créez l'index puis relancez les chantiers d'ingestion ; les "
                   "points de reprise sont conservés.",
    }


@router.post("/configurer")
def configurer_index(user=Depends(admin_index)):
    """Crée l'index et applique ses réglages sur le moteur actif. Sans effet s'il existe."""
    return moteurs.moteur().configurer()


@router.get("/sources")
def sources_moissonnees(user=Depends(get_current_user)):
    """Sources ouvertes que l'ingestion sait moissonner, avec leur apport et leur syntaxe.

    Le poids départage deux sources qui décrivent la même référence : la plus
    lourde l'emporte sur les champs renseignés des deux côtés, toute source
    pouvant combler un champ vide. L'exemple de filtre est donné parce qu'aucune
    des cinq interfaces ne partage la syntaxe d'une autre.
    """
    return {
        "sources": [{
            "cle": cle,
            "libelle": ic.SOURCES[cle]["libelle"],
            "poids": ic.SOURCES[cle]["poids"],
            "note": ic.SOURCES[cle]["note"],
            "filtre_exemple": moissons.EXEMPLES_FILTRE.get(cle, ""),
            "par_lot_conseille": moissons.LOT_CONSEILLE.get(cle, 100),
        } for cle in moteur.SOURCES_MOISSONNABLES],
        "toutes": moteur.TOUTES,
    }


@router.post("/ingerer")
def ingerer(demande: Ingestion, user=Depends(admin_index)):
    """Ingère quelques lots, en reprenant au dernier point de reprise du chantier.

    Chaque source garde son point de reprise : viser « toutes » revient à conduire
    cinq chantiers du même périmètre, chacun à son avancement.
    """
    try:
        return moteur.ingerer(chantier=demande.chantier, source=demande.source,
                              filtre=demande.filtre, filtres=demande.filtres,
                              lots=demande.lots, par_lot=demande.par_lot,
                              courriel=demande.courriel)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/chantiers/{chantier}/reprendre-a-zero")
def remettre_a_zero(chantier: str,
                    source: str = Query("", description="Source visée ; vide pour les cinq"),
                    user=Depends(admin_index)):
    """Efface le point de reprise d'un chantier, sans toucher aux documents déjà indexés.

    Sans source, le périmètre entier repart du début sur les cinq sources.
    """
    moteur.remettre_a_zero(chantier, source=source)
    return {"chantier": chantier, "source": source,
            "message": "Point de reprise effacé. La prochaine ingestion repartira "
                       "du début de la source."}


@router.post("/vider")
def vider_index(user=Depends(admin_index)):
    """Vide l'index de ses documents. Les points de reprise sont effacés avec eux."""
    moteurs.moteur().vider()
    for c in moteur.etat():
        moteur.remettre_a_zero(c["perimetre"])
    return {"message": "Index vidé et points de reprise effacés."}


@router.get("/veilles")
def lister_veilles(user=Depends(get_current_user)):
    """Veilles enregistrées par les lecteurs, avec leur cadence et leur activité."""
    return {"veilles": veille_index.lister()}


@router.post("/veilles/executer")
def executer_veilles(veille_id: Optional[int] = Query(None, description="Forcer une seule veille"),
                     user=Depends(admin_index)):
    """Passe les veilles dues et envoie ce qui a du nouveau.

    Sans identifiant, seules les veilles échues sont traitées ; avec, la veille
    désignée est exécutée même si son délai n'est pas écoulé, ce qui permet de
    vérifier un envoi devant l'écran.
    """
    return veille_index.executer(forcer_id=veille_id)


@router.delete("/veilles/{identifiant}")
def supprimer_veille(identifiant: int, user=Depends(admin_index)):
    if not veille_index.supprimer(identifiant):
        raise HTTPException(404, "Veille introuvable.")
    return {"message": "Veille supprimée."}


@router.put("/reference/{identifiant}")
def enrichir_reference(identifiant: str, demande: Enrichissement,
                       user=Depends(admin_index)):
    """Applique un enrichissement local, qui survit aux réingestions ultérieures."""
    doc = moteur.enrichir(identifiant, demande.champs)
    if not doc:
        raise HTTPException(404, "Référence introuvable dans l'index central.")
    return doc
