"""
Intégration Stripe pour le paywall de la veille.

Couvre la création des sessions Checkout, la mise à jour des souscriptions
en base à partir des webhooks Stripe, et la résolution du statut effectif
d'un email (anonyme / freemium / abonné actif).

Configuration : variables d'environnement
- STRIPE_SECRET_KEY : sk_test_… (mode test) ou sk_live_… (production)
- STRIPE_WEBHOOK_SECRET : whsec_… (signature des webhooks)
- PUBLIC_BASE_URL : utilisé pour construire les URLs de retour Checkout

Le paywall est inactif tant que stripe_actif=0 dans parametres_globaux.
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import hmac
import logging
import os
import time
from typing import Optional

logger = logging.getLogger("veille_stripe")

# Lien de gestion de l'abonnement : l'adresse seule n'ouvre rien. Le serveur envoie à
# l'abonné un lien signé, valable trente minutes, qui seul donne son statut et ouvre
# le portail Stripe à son nom.
DUREE_LIEN_ABONNE_S = 30 * 60
_DOMAINE_LIEN = b"veille-abonne:"


def _cle_lien() -> bytes:
    # Même clé que les jetons de session (éphémère en développement), sous un domaine propre.
    from auth import SECRET_KEY
    return _DOMAINE_LIEN + str(SECRET_KEY).encode()


def _b64(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).decode().rstrip("=")


def _deb64(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def jeton_abonne(email: str, maintenant: Optional[float] = None) -> str:
    """Signe l'adresse et l'échéance du lien."""
    echeance = int((maintenant or time.time()) + DUREE_LIEN_ABONNE_S)
    charge = f"{email.lower().strip()}|{echeance}".encode()
    signature = hmac.new(_cle_lien(), charge, hashlib.sha256).digest()
    return f"{_b64(charge)}.{_b64(signature)}"


def email_du_jeton(jeton: str, maintenant: Optional[float] = None) -> Optional[str]:
    """Rend l'adresse d'un jeton intact et non échu, sinon None."""
    try:
        charge_b64, signature_b64 = (jeton or "").split(".", 1)
        charge, signature = _deb64(charge_b64), _deb64(signature_b64)
    except (ValueError, TypeError):
        return None
    attendue = hmac.new(_cle_lien(), charge, hashlib.sha256).digest()
    if not hmac.compare_digest(attendue, signature):
        return None
    try:
        email, echeance = charge.decode().rsplit("|", 1)
        if int(echeance) < (maintenant or time.time()):
            return None
    except (ValueError, UnicodeDecodeError):
        return None
    return email


def a_un_client_stripe(conn, email: str) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM veille_souscriptions WHERE email=%s AND stripe_customer_id IS NOT NULL LIMIT 1",
                (email,))
    trouve = cur.fetchone() is not None
    cur.close()
    return trouve


def statut_du_paiement(conn, session_id: str) -> dict:
    """Statut de l'abonné d'une session Checkout, connu par l'identifiant secret de la session."""
    stripe = _stripe()
    if stripe is None or not str(session_id).startswith("cs_"):
        return {"tier": "inconnu"}
    session = stripe.checkout.Session.retrieve(session_id)
    details = session.get("customer_details") or {}
    email = (details.get("email") or session.get("customer_email") or "").lower().strip()
    if not email:
        return {"tier": "inconnu"}
    return {"tier": get_status_for_email(conn, email)["tier"]}


def _stripe():
    """Retourne le module stripe configuré, ou None si STRIPE_SECRET_KEY manquante."""
    key = os.getenv("STRIPE_SECRET_KEY", "").strip()
    if not key:
        return None
    try:
        import stripe as stripe_lib
    except ImportError:
        logger.error("[stripe] librairie stripe non installée")
        return None
    stripe_lib.api_key = key
    return stripe_lib


def _public_base() -> str:
    return (os.getenv("PUBLIC_BASE_URL") or "").rstrip("/")


def is_active(conn) -> bool:
    """Vrai si stripe_actif=1 ET clé secrète configurée."""
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='stripe_actif'")
    row = cur.fetchone()
    cur.close()
    return (row and row[0] == "1") and bool(os.getenv("STRIPE_SECRET_KEY", "").strip())


def list_offres_publiques(conn) -> list[dict]:
    """Retourne les offres actives, classées par ordre."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, code, nom, description, prix_centimes, devise, periodicite, "
        "stripe_price_id, ordre FROM veille_offres "
        "WHERE actif=1 ORDER BY ordre ASC, prix_centimes ASC"
    )
    rows = cur.fetchall()
    cur.close()
    return rows


def create_checkout_session(conn, offre_id: int, customer_email: str) -> dict:
    """Crée une session Stripe Checkout en mode subscription.
    Retourne {url, session_id} à renvoyer au frontend pour redirection."""
    stripe = _stripe()
    if stripe is None:
        raise RuntimeError("Stripe non configuré (STRIPE_SECRET_KEY manquante)")
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, code, nom, prix_centimes, devise, periodicite, stripe_price_id "
        "FROM veille_offres WHERE id=%s AND actif=1", (offre_id,)
    )
    offre = cur.fetchone()
    cur.close()
    if not offre:
        raise ValueError("Offre introuvable ou inactive")
    if not offre.get("stripe_price_id"):
        logger.warning("[stripe] offre %s sans stripe_price_id : à renseigner dans l'administration",
                       offre["code"])
        raise ValueError(
            "Cette offre n'est pas encore disponible au paiement."
        )

    base = _public_base()
    success_url = (f"{base}/veille/checkout/success?session_id={{CHECKOUT_SESSION_ID}}"
                   if base else "/veille/checkout/success?session_id={CHECKOUT_SESSION_ID}")
    cancel_url = (f"{base}/veille/tarifs?status=canceled"
                  if base else "/veille/tarifs?status=canceled")

    session = stripe.checkout.Session.create(
        mode="subscription",
        customer_email=customer_email,
        line_items=[{"price": offre["stripe_price_id"], "quantity": 1}],
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={"offre_id": str(offre_id), "offre_code": offre["code"]},
        client_reference_id=customer_email,
        allow_promotion_codes=True,
    )
    return {"url": session.url, "session_id": session.id}


def create_portal_session(conn, email: str) -> dict:
    """Crée une session Stripe Customer Portal pour qu'un abonné puisse gérer
    son abonnement (changer de moyen de paiement, résilier, télécharger ses
    factures)."""
    stripe = _stripe()
    if stripe is None:
        raise RuntimeError("Stripe non configuré")
    cur = conn.cursor()
    cur.execute(
        "SELECT stripe_customer_id FROM veille_souscriptions "
        "WHERE email=%s AND stripe_customer_id IS NOT NULL "
        "ORDER BY id DESC LIMIT 1",
        (email,)
    )
    row = cur.fetchone()
    cur.close()
    if not row or not row[0]:
        raise ValueError("Aucune souscription Stripe associée à cet email")
    base = _public_base()
    return_url = f"{base}/veille/mon-abonnement" if base else "/veille/mon-abonnement"
    session = stripe.billing_portal.Session.create(
        customer=row[0],
        return_url=return_url,
    )
    return {"url": session.url}


def _ts_to_dt(ts: Optional[int]) -> Optional[_dt.datetime]:
    if ts is None:
        return None
    return _dt.datetime.fromtimestamp(int(ts), tz=_dt.timezone.utc).replace(tzinfo=None)


def upsert_souscription(conn, sub_data: dict, email: Optional[str] = None) -> None:
    """Insert ou met à jour une ligne veille_souscriptions à partir d'un objet
    subscription Stripe. Idempotent."""
    sub_id = sub_data.get("id")
    if not sub_id:
        return
    customer_id = sub_data.get("customer")
    statut = sub_data.get("status", "incomplete")
    cap_end_ts = sub_data.get("current_period_end")
    started_ts = sub_data.get("start_date") or sub_data.get("created")
    cancel_at_period_end = 1 if sub_data.get("cancel_at_period_end") else 0

    # Récupérer l'email si non fourni : via customer Stripe
    if not email and customer_id:
        stripe = _stripe()
        if stripe:
            try:
                cus = stripe.Customer.retrieve(customer_id)
                email = cus.get("email")
            except Exception as e:
                logger.warning("[stripe] impossible de récupérer l'email du customer %s : %s", customer_id, e)

    if not email:
        logger.warning("[stripe] souscription %s sans email — ignorée", sub_id)
        return

    # Identifier l'offre via le price_id
    offre_id = None
    items = sub_data.get("items", {}).get("data", [])
    if items:
        price_id = items[0].get("price", {}).get("id")
        if price_id:
            cur = conn.cursor()
            cur.execute("SELECT id FROM veille_offres WHERE stripe_price_id=%s", (price_id,))
            row = cur.fetchone()
            cur.close()
            if row:
                offre_id = row[0]

    cur = conn.cursor()
    cur.execute(
        """INSERT INTO veille_souscriptions
           (email, offre_id, stripe_customer_id, stripe_subscription_id,
            statut, date_debut, current_period_end, cancel_at_period_end)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
           ON DUPLICATE KEY UPDATE
             email = VALUES(email),
             offre_id = VALUES(offre_id),
             stripe_customer_id = VALUES(stripe_customer_id),
             statut = VALUES(statut),
             current_period_end = VALUES(current_period_end),
             cancel_at_period_end = VALUES(cancel_at_period_end)""",
        (email.lower().strip(), offre_id, customer_id, sub_id,
         statut, _ts_to_dt(started_ts), _ts_to_dt(cap_end_ts), cancel_at_period_end)
    )
    conn.commit()
    cur.close()


def get_status_for_email(conn, email: str) -> dict:
    """Retourne {tier: 'anonyme'|'freemium'|'abonne', offre, current_period_end}.
    'freemium' = email connu mais pas d'abonnement actif. 'abonne' = au moins
    une souscription en statut active ou trialing avec current_period_end
    dans le futur."""
    if not email:
        return {"tier": "anonyme", "offre": None, "current_period_end": None}
    em = email.lower().strip()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT s.statut, s.current_period_end, s.cancel_at_period_end,
                  o.id AS offre_id, o.code AS offre_code, o.nom AS offre_nom
           FROM veille_souscriptions s
           LEFT JOIN veille_offres o ON o.id = s.offre_id
           WHERE s.email = %s
             AND s.statut IN ('active', 'trialing')
             AND (s.current_period_end IS NULL OR s.current_period_end > NOW())
           ORDER BY s.current_period_end DESC LIMIT 1""",
        (em,)
    )
    row = cur.fetchone()
    cur.close()
    if row:
        return {
            "tier": "abonne",
            "offre": {"id": row["offre_id"], "code": row["offre_code"],
                      "nom": row["offre_nom"]} if row.get("offre_id") else None,
            "current_period_end": row["current_period_end"].isoformat() if row.get("current_period_end") else None,
            "cancel_at_period_end": bool(row.get("cancel_at_period_end")),
        }
    # Email connu mais sans abonnement actif → freemium (s'il a une ligne historique)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM veille_souscriptions WHERE email=%s", (em,))
    n = cur.fetchone()[0]
    cur.close()
    return {"tier": "freemium" if n > 0 else "anonyme", "offre": None, "current_period_end": None}


def handle_webhook(conn, payload: bytes, signature: str) -> dict:
    """Vérifie la signature et traite l'event Stripe. Retourne le type traité."""
    stripe = _stripe()
    if stripe is None:
        raise RuntimeError("Stripe non configuré")
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    if not secret:
        raise RuntimeError("STRIPE_WEBHOOK_SECRET non configuré")
    try:
        event = stripe.Webhook.construct_event(payload, signature, secret)
    except Exception as e:
        logger.warning("[stripe] événement refusé, signature invalide (%s)", e)
        raise ValueError("Signature invalide.")

    etype = event["type"]
    obj = event["data"]["object"]

    if etype in (
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
    ):
        upsert_souscription(conn, obj)
    elif etype == "checkout.session.completed":
        # La session contient l'email et le subscription id
        email = obj.get("customer_email") or obj.get("client_reference_id")
        sub_id = obj.get("subscription")
        if sub_id:
            try:
                sub = stripe.Subscription.retrieve(sub_id)
                upsert_souscription(conn, sub, email=email)
            except Exception as e:
                logger.error("[stripe] retrieve subscription %s : %s", sub_id, e)
    # Autres events (invoice.paid, payment_failed) : on ne fait rien pour l'instant.
    return {"type": etype, "handled": True}
