"""Banc : la gestion d'un abonnement à la veille passe par un lien signé envoyé à l'abonné.

Une adresse seule ne donne ni le statut d'un abonnement ni le portail Stripe ; la
réponse à la demande de lien ne dit pas si l'adresse est abonnée ; les erreurs ne
renvoient aucun texte interne. Joué sans base ni Stripe : la connexion et le
service de paiement sont remplacés par des doublures.
"""
import os
import sys

os.environ.setdefault("SECRET_KEY", "banc-veille-lien-abonne-" + "x" * 32)
sys.path.insert(0, os.path.dirname(__file__))

import types

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Le module de base ouvre une connexion dès son chargement : on le remplace avant
# l'import des routes, comme le banc de l'index de la veille.
sys.modules.setdefault("db", types.SimpleNamespace(get_db_connection=lambda: None,
                                                   get_db=lambda: None))
from db import get_db  # noqa: E402
from routers import veille_router  # noqa: E402
from services import notification_service, rate_limit, veille_stripe  # noqa: E402

ABONNE = "abonne@exemple.org"


class _Curseur:
    def __init__(self, abonnes):
        self.abonnes, self.ligne = abonnes, None

    def execute(self, sql, args=()):
        email = args[0] if args else None
        self.ligne = (1,) if email in self.abonnes else None

    def fetchone(self):
        return self.ligne

    def close(self):
        pass


class _Connexion:
    def __init__(self, abonnes):
        self.abonnes = abonnes

    def cursor(self, dictionary=False):
        return _Curseur(self.abonnes)

    def close(self):
        pass


@pytest.fixture
def client(monkeypatch):
    envois = []
    app = FastAPI()
    app.include_router(veille_router.public_router)
    app.dependency_overrides[get_db] = lambda: _Connexion({ABONNE})
    # La tâche d'envoi, lancée après la réponse, ouvre sa propre connexion.
    monkeypatch.setattr(sys.modules["db"], "get_db_connection", lambda: _Connexion({ABONNE}))
    monkeypatch.setattr(veille_stripe, "is_active", lambda conn: True)
    monkeypatch.setattr(veille_stripe, "_public_base", lambda: "https://sigb.exemple")
    monkeypatch.setattr(notification_service, "send_email",
                        lambda to, sujet, corps, **k: envois.append((to, corps)) or None)
    monkeypatch.setattr(veille_stripe, "create_portal_session",
                        lambda conn, email: {"url": f"https://stripe.exemple/portail/{email}"})
    monkeypatch.setattr(veille_stripe, "get_status_for_email",
                        lambda conn, email: {"tier": "abonne", "offre": None, "current_period_end": None})
    monkeypatch.setattr(rate_limit, "check", lambda *a, **k: None)
    monkeypatch.setattr(rate_limit, "check_cle", lambda *a, **k: None)
    c = TestClient(app)
    c.envois = envois
    return c


def _jeton_envoye(client):
    corps = client.envois[-1][1]
    return corps.split("jeton=", 1)[1].split()[0]


def test_meme_reponse_abonne_ou_non_et_lien_au_seul_abonne(client):
    r1 = client.post("/api/public/veille/portal", json={"email": ABONNE})
    r2 = client.post("/api/public/veille/portal", json={"email": "inconnu@exemple.org"})
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == r2.json()
    assert [to for to, _ in client.envois] == [ABONNE]


def test_la_demande_de_lien_ne_renvoie_aucune_url(client):
    r = client.post("/api/public/veille/portal", json={"email": ABONNE})
    assert "url" not in r.json() and "stripe" not in r.text.lower()


def test_le_lien_ouvre_statut_et_portail_de_l_abonne(client):
    client.post("/api/public/veille/portal", json={"email": ABONNE})
    jeton = _jeton_envoye(client)
    s = client.post("/api/public/veille/mon-statut", json={"jeton": jeton})
    assert s.status_code == 200 and s.json()["email"] == ABONNE
    p = client.post("/api/public/veille/portal/ouvrir", json={"jeton": jeton})
    assert p.status_code == 200 and p.json()["url"].endswith(ABONNE)


@pytest.mark.parametrize("jeton", ["", "abc", "a.b", "faux.jeton.de.trop"])
def test_un_jeton_faux_est_refuse(client, jeton):
    assert client.post("/api/public/veille/mon-statut", json={"jeton": jeton}).status_code == 401
    assert client.post("/api/public/veille/portal/ouvrir", json={"jeton": jeton}).status_code == 401


def test_un_jeton_echu_est_refuse(client):
    vieux = veille_stripe.jeton_abonne(ABONNE, maintenant=1_000_000)
    assert client.post("/api/public/veille/mon-statut", json={"jeton": vieux}).status_code == 401


def test_l_adresse_seule_ne_donne_plus_le_statut(client):
    r = client.post("/api/public/veille/mon-statut", json={"email": ABONNE})
    assert r.status_code == 422
    assert client.get("/api/public/veille/mon-statut", params={"email": ABONNE}).status_code == 405


def test_une_panne_du_portail_ne_divulgue_rien(client, monkeypatch):
    def panne(conn, email):
        raise RuntimeError("sk_live_SECRET clé refusée par Stripe")
    monkeypatch.setattr(veille_stripe, "create_portal_session", panne)
    jeton = veille_stripe.jeton_abonne(ABONNE)
    r = client.post("/api/public/veille/portal/ouvrir", json={"jeton": jeton})
    assert r.status_code == 502
    assert r.json()["detail"] == "Le service de paiement est momentanément indisponible."


def test_offre_sans_prix_stripe_ne_montre_pas_la_consigne_d_administration(client, monkeypatch):
    def offre_sans_prix(conn, offre_id, email):
        raise ValueError("Cette offre n'est pas encore disponible au paiement.")
    monkeypatch.setattr(veille_stripe, "create_checkout_session", offre_sans_prix)
    r = client.post("/api/public/veille/checkout", json={"email": ABONNE, "offre_id": 1})
    assert r.status_code == 400 and "stripe_price_id" not in r.text and "admin" not in r.text


def test_signature_de_webhook_fausse_sans_detail_stripe(client, monkeypatch):
    def refus(conn, payload, sig):
        raise ValueError("Signature invalide.")
    monkeypatch.setattr(veille_stripe, "handle_webhook", refus)
    r = client.post("/api/public/veille/stripe-webhook", content=b"{}", headers={"stripe-signature": "t=1,v1=x"})
    assert r.status_code == 400 and r.json()["detail"] == "Signature invalide."



def test_la_route_rend_la_main_sans_chercher_l_abonne_ni_envoyer(client, monkeypatch):
    """La recherche de l'abonné et l'envoi partent en tâche après la réponse : la durée
    de la réponse ne dépend pas de l'adresse."""
    from fastapi import BackgroundTasks

    def interdit(*a, **k):
        raise AssertionError("travail fait pendant la requête")
    monkeypatch.setattr(veille_stripe, "a_un_client_stripe", interdit)
    monkeypatch.setattr(notification_service, "send_email", interdit)
    taches = BackgroundTasks()
    for adresse in (ABONNE, "inconnu@exemple.org"):
        r = veille_router.public_customer_portal(veille_router.PortalIn(email=adresse), taches, _rl=None)
        assert r["envoye"] is True
    assert [(t.func, t.args) for t in taches.tasks] == [
        (veille_router._envoyer_lien_abonne, (ABONNE,)),
        (veille_router._envoyer_lien_abonne, ("inconnu@exemple.org",)),
    ]
