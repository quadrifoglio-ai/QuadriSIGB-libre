"""Zones locales de l'exemplaire : trois champs que l'établissement nomme lui-même.

Aucun modèle de données ne prévoit tout. Une bibliothèque universitaire suit le
programme d'enseignement qui a justifié un achat, une autre marque les documents
d'un legs, une troisième distingue ses exemplaires de concours. Ces besoins ne
valent que chez elles et ne justifient pas une colonne de plus dans le produit.

Trois zones sont donc réservées d'avance sur l'exemplaire. L'administrateur leur
donne un nom et la liste des valeurs qu'il accepte ; l'agent choisit dans cette
liste. Le passage par une liste fermée n'est pas une contrainte gratuite : un
champ libre se remplit en quelques mois de variantes orthographiques qui rendent
la facette de recherche et le tri des exports inutilisables.

Les trois lignes de définition existent dès l'installation, inactives. Une zone
inactive ne s'affiche nulle part : ni dans la fiche, ni en recherche, ni dans le
choix des colonnes d'export.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from db import get_db
from auth import get_current_user, require_module_admin

router = APIRouter(prefix="/api/zones-locales-exemplaire", tags=["zones_locales"])

NUMEROS = (1, 2, 3)


class ZoneIn(BaseModel):
    libelle: str = Field("", max_length=80)
    aide: str = Field("", max_length=255)
    actif: bool = False


class ValeurIn(BaseModel):
    valeur: str = Field(..., min_length=1, max_length=120)
    ordre: int = 0
    actif: bool = True


def _numero_valide(numero: int) -> int:
    if numero not in NUMEROS:
        raise HTTPException(404, "Zone locale inconnue : les zones vont de 1 à 3")
    return numero


def _zones(cur, actives_seulement: bool) -> list[dict]:
    """Définitions des trois zones, chacune avec ses valeurs autorisées."""
    sql = "SELECT numero, libelle, aide, actif FROM exemplaire_zones_locales"
    if actives_seulement:
        sql += " WHERE actif=1"
    cur.execute(sql + " ORDER BY numero")
    zones = [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
    for zone in zones:
        cur.execute(
            "SELECT id, valeur, ordre, actif FROM exemplaire_zones_locales_valeurs "
            "WHERE zone_numero=%s" + (" AND actif=1" if actives_seulement else "") +
            " ORDER BY ordre, valeur",
            (zone["numero"],))
        zone["valeurs"] = [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
        zone["actif"] = bool(zone["actif"])
    return zones


@router.get("", summary="Zones locales de l'exemplaire",
            description="Nom, aide de saisie et valeurs autorisées des trois zones locales. "
                        "Par défaut, seules les zones activées par l'établissement sont rendues.")
def lister(actives_seulement: bool = True, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    zones = _zones(cur, actives_seulement)
    cur.close()
    return zones


@router.put("/{numero}", summary="Nommer ou activer une zone locale",
            description="Donne son nom à une zone locale et l'active. Une zone désactivée "
                        "disparaît de la fiche d'exemplaire sans que les valeurs déjà saisies "
                        "soient effacées.")
def modifier(numero: int, body: ZoneIn, conn=Depends(get_db),
             _=Depends(require_module_admin("catalogage"))):
    _numero_valide(numero)
    if body.actif and not body.libelle.strip():
        raise HTTPException(400, "Une zone activée doit porter un nom")
    cur = conn.cursor()
    cur.execute("UPDATE exemplaire_zones_locales SET libelle=%s, aide=%s, actif=%s WHERE numero=%s",
                (body.libelle.strip(), body.aide.strip(), int(body.actif), numero))
    conn.commit()
    cur.close()
    return {"numero": numero, "libelle": body.libelle.strip(),
            "aide": body.aide.strip(), "actif": body.actif}


@router.post("/{numero}/valeurs", status_code=201, summary="Ajouter une valeur autorisée")
def ajouter_valeur(numero: int, body: ValeurIn, conn=Depends(get_db),
                   _=Depends(require_module_admin("catalogage"))):
    _numero_valide(numero)
    cur = conn.cursor()
    cur.execute("SELECT id FROM exemplaire_zones_locales_valeurs "
                "WHERE zone_numero=%s AND valeur=%s", (numero, body.valeur.strip()))
    if cur.fetchone():
        cur.close()
        raise HTTPException(400, "Cette valeur figure déjà dans la zone")
    cur.execute("INSERT INTO exemplaire_zones_locales_valeurs (zone_numero, valeur, ordre, actif) "
                "VALUES (%s,%s,%s,%s)", (numero, body.valeur.strip(), body.ordre, int(body.actif)))
    nouvel_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": nouvel_id, "zone_numero": numero, "valeur": body.valeur.strip(),
            "ordre": body.ordre, "actif": body.actif}


@router.put("/valeurs/{valeur_id}", summary="Modifier une valeur autorisée")
def modifier_valeur(valeur_id: int, body: ValeurIn, conn=Depends(get_db),
                    _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("SELECT zone_numero FROM exemplaire_zones_locales_valeurs WHERE id=%s", (valeur_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Valeur introuvable")
    cur.execute("UPDATE exemplaire_zones_locales_valeurs SET valeur=%s, ordre=%s, actif=%s WHERE id=%s",
                (body.valeur.strip(), body.ordre, int(body.actif), valeur_id))
    conn.commit()
    cur.close()
    return {"id": valeur_id, "valeur": body.valeur.strip(), "ordre": body.ordre, "actif": body.actif}


@router.delete("/valeurs/{valeur_id}", summary="Retirer une valeur autorisée",
               description="Le retrait est refusé tant que des exemplaires portent la valeur : "
                           "les désigner permet de les corriger avant de supprimer.")
def supprimer_valeur(valeur_id: int, conn=Depends(get_db),
                     _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("SELECT zone_numero, valeur FROM exemplaire_zones_locales_valeurs WHERE id=%s",
                (valeur_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Valeur introuvable")
    numero, valeur = ligne[0], ligne[1]
    cur.execute(f"SELECT COUNT(*) FROM exemplaires WHERE zone_locale_{numero}=%s", (valeur,))
    employee = cur.fetchone()[0]
    if employee:
        cur.close()
        raise HTTPException(400, f"{employee} exemplaire(s) portent cette valeur — "
                                 f"corrigez-les d'abord, ou désactivez la valeur")
    cur.execute("DELETE FROM exemplaire_zones_locales_valeurs WHERE id=%s", (valeur_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.get("/{numero}/usage", summary="Emploi d'une zone locale",
            description="Décompte des exemplaires par valeur, pour vérifier qu'une zone sert "
                        "avant de la remanier.")
def usage(numero: int, conn=Depends(get_db), _=Depends(get_current_user)):
    _numero_valide(numero)
    cur = conn.cursor()
    cur.execute(f"SELECT zone_locale_{numero} AS valeur, COUNT(*) AS nb FROM exemplaires "
                f"WHERE zone_locale_{numero} IS NOT NULL AND zone_locale_{numero} <> '' "
                f"GROUP BY zone_locale_{numero} ORDER BY nb DESC")
    lignes = [{"valeur": r[0], "nb": r[1]} for r in cur.fetchall()]
    cur.close()
    return lignes
