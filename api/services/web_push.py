"""Notifications web push : chiffrement du message (RFC 8291) et identification du serveur (RFC 8292).

Le navigateur du lecteur fournit, à l'abonnement, l'adresse de son service de
notification et deux clés. Le serveur chiffre le message pour ce seul navigateur :
le service qui le transporte n'en lit pas le contenu.
"""
import base64
import hashlib
import hmac
import json
import os
import time
from urllib.parse import urlparse

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import secret_box


def _b64(donnees: bytes) -> str:
    return base64.urlsafe_b64encode(donnees).rstrip(b"=").decode()


def _deb64(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def _hkdf(sel: bytes, materiau: bytes, info: bytes, longueur: int) -> bytes:
    cle = hmac.new(sel, materiau, hashlib.sha256).digest()
    return hmac.new(cle, info + b"\x01", hashlib.sha256).digest()[:longueur]


def chiffrer(message: bytes, cle_p256dh: str, cle_auth: str) -> bytes:
    """Corps d'une notification au format aes128gcm."""
    publique_lecteur = _deb64(cle_p256dh)
    secret_auth = _deb64(cle_auth)
    cle_lecteur = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), publique_lecteur)
    privee = ec.generate_private_key(ec.SECP256R1())
    publique = privee.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    partage = privee.exchange(ec.ECDH(), cle_lecteur)
    ikm = _hkdf(secret_auth, partage, b"WebPush: info\x00" + publique_lecteur + publique, 32)
    sel = os.urandom(16)
    cle = _hkdf(sel, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(sel, ikm, b"Content-Encoding: nonce\x00", 12)
    chiffre = AESGCM(cle).encrypt(nonce, message + b"\x02", None)
    entete = sel + (4096).to_bytes(4, "big") + bytes([len(publique)]) + publique
    return entete + chiffre


def _generer_cles():
    privee = ec.generate_private_key(ec.SECP256R1())
    valeur = privee.private_numbers().private_value.to_bytes(32, "big")
    publique = privee.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return _b64(valeur), _b64(publique)


def cles_serveur(conn) -> tuple:
    """Clés VAPID du serveur, créées à la première demande et conservées chiffrées."""
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux "
                "WHERE cle IN ('web_push_vapid_secret','web_push_vapid_publique')")
    reglages = dict(cur.fetchall())
    if not reglages.get("web_push_vapid_secret"):
        privee, publique = _generer_cles()
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
                    ("web_push_vapid_secret", secret_box.encrypt(privee), "Clé privée d'identification web push"))
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
                    ("web_push_vapid_publique", publique, "Clé publique d'identification web push"))
        conn.commit()
        cur.execute("SELECT cle, valeur FROM parametres_globaux "
                    "WHERE cle IN ('web_push_vapid_secret','web_push_vapid_publique')")
        reglages = dict(cur.fetchall())
    cur.close()
    return secret_box.decrypt(reglages["web_push_vapid_secret"]), reglages["web_push_vapid_publique"]


def _jeton_vapid(endpoint: str, privee: str, contact: str) -> str:
    adresse = urlparse(endpoint)
    entete = _b64(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    corps = _b64(json.dumps({"aud": f"{adresse.scheme}://{adresse.netloc}",
                             "exp": int(time.time()) + 12 * 3600,
                             "sub": contact}).encode())
    cle = ec.derive_private_key(int.from_bytes(_deb64(privee), "big"), ec.SECP256R1())
    r, s = utils.decode_dss_signature(
        cle.sign(f"{entete}.{corps}".encode(), ec.ECDSA(hashes.SHA256())))
    return f"{entete}.{corps}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def envoyer(conn, usager_id: int, titre: str, corps: str, lien: str = "/mon-compte") -> dict:
    """Envoie une notification à tous les appareils du lecteur.

    Un abonnement que le service déclare caduc (404 ou 410) est retiré : le navigateur
    l'a abandonné et il ne servira plus.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, endpoint, cle_p256dh, cle_auth FROM usager_push_abonnements WHERE usager_id=%s",
                (usager_id,))
    abonnements = cur.fetchall()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='web_push_contact'")
    ligne = cur.fetchone()
    cur.close()
    bilan = {"envoyes": 0, "echecs": 0, "retires": 0}
    if not abonnements:
        return bilan
    contact = (ligne or {}).get("valeur") or "mailto:contact@exemple.invalid"
    if not contact.startswith(("mailto:", "https:")):
        contact = f"mailto:{contact}"
    privee, publique = cles_serveur(conn)
    message = json.dumps({"titre": titre, "corps": corps, "lien": lien}).encode()
    for abo in abonnements:
        try:
            reponse = httpx.post(abo["endpoint"], content=chiffrer(message, abo["cle_p256dh"], abo["cle_auth"]),
                                 headers={"Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream",
                                          "TTL": "86400", "Urgency": "normal",
                                          "Authorization": f"vapid t={_jeton_vapid(abo['endpoint'], privee, contact)}, k={publique}"},
                                 timeout=10)
        except Exception:
            bilan["echecs"] += 1
            continue
        c2 = conn.cursor()
        if reponse.status_code in (404, 410):
            c2.execute("DELETE FROM usager_push_abonnements WHERE id=%s", (abo["id"],))
            bilan["retires"] += 1
        elif reponse.status_code < 300:
            c2.execute("UPDATE usager_push_abonnements SET dernier_envoi=NOW() WHERE id=%s", (abo["id"],))
            bilan["envoyes"] += 1
        else:
            bilan["echecs"] += 1
        conn.commit()
        c2.close()
    return bilan
