"""
Porte-monnaie usager — mouvements, crédit/débit, configuration.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user

router = APIRouter(prefix="/api", tags=["portefeuille"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class MouvementIn(BaseModel):
    montant: float
    motif: str = "Encaissement"


# ── Config toggle ─────────────────────────────────────────────────────────────

@router.get("/portefeuille/config")
def portefeuille_config(conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='portefeuille_actif'")
    row = cur.fetchone()
    cur.close()
    actif = row[0] in ("1", "true") if row else False
    return {"actif": actif}


# ── Solde + mouvements ────────────────────────────────────────────────────────

@router.get("/usagers/{usager_id}/portefeuille")
def get_portefeuille(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT solde_portefeuille FROM usagers WHERE id=%s", (usager_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(404, "Usager introuvable")
    solde = float(row[0])
    cur.execute("""
        SELECT id, type, montant, motif, reference_id, agent_login, created_at
        FROM portefeuille_mouvements
        WHERE usager_id=%s
        ORDER BY created_at DESC
        LIMIT 50
    """, (usager_id,))
    cols = ["id", "type", "montant", "motif", "reference_id", "agent_login", "created_at"]
    mouvements = []
    for r in cur.fetchall():
        d = dict(zip(cols, r))
        d["montant"] = float(d["montant"])
        if d["created_at"]:
            d["created_at"] = str(d["created_at"])
        mouvements.append(d)
    cur.close()
    return {"solde": solde, "mouvements": mouvements}


# ── Crédit ────────────────────────────────────────────────────────────────────

@router.post("/usagers/{usager_id}/portefeuille/credit")
def credit_portefeuille(usager_id: int, body: MouvementIn, conn=Depends(get_db), current=Depends(get_current_user)):
    if body.montant <= 0:
        raise HTTPException(400, "Le montant doit être positif")
    cur = conn.cursor()
    cur.execute("SELECT id FROM usagers WHERE id=%s", (usager_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Usager introuvable")
    cur.execute(
        "UPDATE usagers SET solde_portefeuille = solde_portefeuille + %s WHERE id=%s",
        (body.montant, usager_id)
    )
    cur.execute(
        """INSERT INTO portefeuille_mouvements (usager_id, type, montant, motif, agent_login)
           VALUES (%s, 'credit', %s, %s, %s)""",
        (usager_id, body.montant, body.motif, current.get("login"))
    )
    conn.commit()
    cur.execute("SELECT solde_portefeuille FROM usagers WHERE id=%s", (usager_id,))
    solde = float(cur.fetchone()[0])
    cur.close()
    return {"solde": solde}


# ── Débit ─────────────────────────────────────────────────────────────────────

@router.post("/usagers/{usager_id}/portefeuille/debit")
def debit_portefeuille(usager_id: int, body: MouvementIn, conn=Depends(get_db), current=Depends(get_current_user)):
    if body.montant <= 0:
        raise HTTPException(400, "Le montant doit être positif")
    cur = conn.cursor()
    cur.execute("SELECT id FROM usagers WHERE id=%s", (usager_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Usager introuvable")
    cur.execute(
        "UPDATE usagers SET solde_portefeuille = solde_portefeuille - %s WHERE id=%s",
        (body.montant, usager_id)
    )
    cur.execute(
        """INSERT INTO portefeuille_mouvements (usager_id, type, montant, motif, agent_login)
           VALUES (%s, 'debit', %s, %s, %s)""",
        (usager_id, body.montant, body.motif, current.get("login"))
    )
    conn.commit()
    cur.execute("SELECT solde_portefeuille FROM usagers WHERE id=%s", (usager_id,))
    solde = float(cur.fetchone()[0])
    cur.close()
    return {"solde": solde}


# ── Helper pour enregistrer un mouvement depuis d'autres modules ──────────────

def log_mouvement(cur, usager_id: int, type_mv: str, montant: float, motif: str,
                  reference_id: int = None, agent_login: str = None):
    """Insère un mouvement dans portefeuille_mouvements. Appelé depuis amendes.py etc."""
    cur.execute(
        """INSERT INTO portefeuille_mouvements (usager_id, type, montant, motif, reference_id, agent_login)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (usager_id, type_mv, abs(montant), motif, reference_id, agent_login)
    )


# ── Paiement en ligne des droits et des frais ─────────────────────────────────

# Le paiement en ligne supprime la régie, les espèces et la présence au comptoir,
# à condition d'être raccordé à la plateforme que l'établissement emploie déjà.
# Rien n'est soldé sur le retour du navigateur : seule la notification de serveur
# à serveur, dont la signature est vérifiée, éteint la dette.

class DemandePaiement(BaseModel):
    usager_id: int
    montant: float
    libelle: str = "Droits de bibliothèque"


def _config_paiement(conn) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'paiement_%'")
    valeurs = {r["cle"]: r["valeur"] for r in cur.fetchall()}
    cur.close()
    return {
        "actif": valeurs.get("paiement_actif") == "1",
        "profil": valeurs.get("paiement_profil") or "generique_hmac",
        "boutique": valeurs.get("paiement_boutique") or "",
        "secret": valeurs.get("paiement_secret") or "",
        "url_retour": valeurs.get("paiement_url_retour") or "",
        "url_notification": valeurs.get("paiement_url_notification") or "",
        "url_plateforme": valeurs.get("paiement_url_plateforme") or "",
    }


@router.get("/paiement/config")
def lire_config_paiement(conn=Depends(get_db), _=Depends(get_current_user)):
    """Réglage du paiement en ligne. Le secret ne ressort jamais en clair."""
    from services import paiement

    config = _config_paiement(conn)
    config["secret_present"] = bool(config.pop("secret", ""))
    config["profils"] = {c: p["libelle"] for c, p in paiement.PROFILS.items()}
    return config


@router.post("/paiement/demande")
def creer_demande_paiement(body: DemandePaiement, conn=Depends(get_db),
                           _=Depends(get_current_user)):
    """Compose la demande signée à transmettre à la plateforme de paiement."""
    from services import paiement

    config = _config_paiement(conn)
    if not config["actif"] or not config["secret"]:
        raise HTTPException(400, "Le paiement en ligne n'est pas configuré.")
    if body.montant <= 0:
        raise HTTPException(400, "Le montant doit être positif.")

    cur = conn.cursor()
    cur.execute("SELECT numero, email FROM usagers WHERE id=%s", (body.usager_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Compte de lecteur introuvable.")
    numero, courriel = ligne
    cur.execute("INSERT INTO portefeuille_mouvements (usager_id, type, montant, motif, statut) "
                "VALUES (%s,'credit',%s,%s,'en_attente')",
                (body.usager_id, body.montant, body.libelle))
    conn.commit()
    reference = f"BIB-{cur.lastrowid}-{numero}"
    cur.close()

    demande = paiement.composer_demande(
        reference=reference, montant=body.montant, courriel=courriel or "",
        profil_cle=config["profil"], boutique=config["boutique"],
        secret=config["secret"], retour=config["url_retour"],
        notification=config["url_notification"], libelle=body.libelle)
    return {"url": config["url_plateforme"], "champs": demande, "reference": reference}


@router.post("/paiement/notification")
async def notification_paiement(request: Request, conn=Depends(get_db)):
    """Reçoit la confirmation de la plateforme et solde la dette, si la signature tient.

    Cette adresse est appelée par la plateforme et non par un navigateur : elle
    n'exige pas de session, et c'est précisément pourquoi la vérification de
    signature y est la seule barrière. Une notification non signée est journalisée
    et rejetée.
    """
    from services import paiement

    config = _config_paiement(conn)
    # Sans secret, n'importe qui calcule la signature : la route reste fermée.
    if not (config["secret"] or "").strip():
        raise HTTPException(403, "Le paiement en ligne n'est pas configuré.")
    donnees = dict((await request.form()) or {})
    if not donnees:
        donnees = await request.json()
    lu = paiement.lire_notification(donnees, config["secret"], config["profil"])

    cur = conn.cursor()
    if lu["statut"] == "paye" and lu["reference"].startswith("BIB-"):
        try:
            mouvement_id = int(lu["reference"].split("-")[1])
        except (IndexError, ValueError):
            mouvement_id = 0
        if mouvement_id:
            cur.execute("UPDATE portefeuille_mouvements SET statut='paye' WHERE id=%s",
                        (mouvement_id,))
            conn.commit()
    cur.close()
    return {"recu": True, "statut": lu["statut"], "signature": lu["signature"]}


@router.get("/paiement/attestation/{reference}")
def attestation_paiement(reference: str, conn=Depends(get_db), _=Depends(get_current_user)):
    """Attestation de paiement, avec identifiant de transaction et date."""
    from services import paiement

    try:
        mouvement_id = int(reference.split("-")[1])
    except (IndexError, ValueError):
        raise HTTPException(400, "Référence de paiement mal formée.")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, montant, motif, statut, created_at FROM portefeuille_mouvements "
                "WHERE id=%s", (mouvement_id,))
    mouvement = cur.fetchone()
    cur.close()
    if not mouvement or mouvement["statut"] != "paye":
        raise HTTPException(404, "Aucun paiement confirmé pour cette référence.")
    return paiement.attestation({
        "reference": reference, "transaction": reference,
        "montant": float(mouvement["montant"]),
        "date": str(mouvement["created_at"])[:16]})
