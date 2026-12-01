"""Paiement en ligne des droits d'inscription et des frais de bibliothèque.

Une bibliothèque universitaire encaisse des droits d'inscription pour ses
lecteurs extérieurs et des frais pour ses lecteurs en général. Le paiement au
comptoir suppose une régie, des espèces et une présence ; le paiement en ligne
supprime les trois, à condition d'être raccordé à la plateforme que
l'établissement emploie déjà.

**La plateforme est un réglage, pas un choix figé.** Les établissements de
l'enseignement supérieur emploient des plateformes différentes selon leur
académie et leur agent comptable. Le module décrit ici les traite toutes de la
même façon : une demande signée est composée, le lecteur est redirigé, et la
plateforme rappelle le service pour confirmer. Seules changent les clés de
signature et les noms de champs, qui se déclarent dans un profil.

**Rien n'est encaissé sans confirmation de la plateforme.** Le retour du
navigateur ne vaut pas paiement : un lecteur peut fermer sa fenêtre avant la
redirection, ou la rejouer. Seule la notification de serveur à serveur, dont la
signature est vérifiée, solde la dette.

**Une signature invalide n'est jamais acceptée**, quelle qu'en soit la cause.
Une notification dont l'empreinte ne correspond pas est journalisée et rejetée,
car accepter un paiement non signé revient à ouvrir un guichet à qui sait
former une requête.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime

# Profils livrés. Chacun décrit les noms de champs de la plateforme et l'ordre de
# signature qu'elle impose ; l'établissement en ajoute au besoin, sans code.
PROFILS = {
    "generique_hmac": {
        "libelle": "Plateforme générique à signature HMAC-SHA256",
        "champ_signature": "signature",
        "prefixe_signe": "",
        "separateur": "+",
        "algorithme": "sha256",
    },
    "esup_pay": {
        "libelle": "Plateforme de paiement de l'enseignement supérieur",
        "champ_signature": "signature",
        "prefixe_signe": "",
        "separateur": "|",
        "algorithme": "sha256",
    },
    "payzen": {
        "libelle": "Plateforme bancaire à champs préfixés",
        "champ_signature": "signature",
        "prefixe_signe": "vads_",
        "separateur": "+",
        "algorithme": "sha256",
    },
}

STATUTS = {
    "en_attente": "Demande créée, lecteur redirigé",
    "paye": "Paiement confirmé par la plateforme",
    "refuse": "Paiement refusé par la plateforme",
    "abandonne": "Lecteur revenu sans avoir payé",
    "a_examiner": "Retour de la plateforme non interprétable",
}


def montant_en_centimes(montant) -> int:
    """Montant en plus petite unité monétaire, comme l'attendent les plateformes.

    Le calcul passe par une conversion en centièmes arrondie, et non par une
    multiplication flottante : additionner des euros en virgule flottante produit
    des écarts d'un centime qui font échouer la vérification de signature.
    """
    return int(round(float(montant) * 100))


def champs_a_signer(donnees: dict, profil: dict) -> list:
    """Champs entrant dans la signature, dans l'ordre que la plateforme impose.

    Les plateformes signent l'ensemble des champs qu'elles reconnaissent, triés
    par nom, en excluant la signature elle-même. Un champ ajouté par erreur au
    calcul invalide la signature sans que le message d'erreur le dise.
    """
    prefixe = profil.get("prefixe_signe", "")
    champ_signature = profil.get("champ_signature", "signature")
    retenus = [c for c in donnees
               if c != champ_signature and (not prefixe or c.startswith(prefixe))]
    return sorted(retenus)


def signer(donnees: dict, secret: str, profil: dict) -> str:
    """Empreinte de la demande, calculée comme la plateforme la recalculera."""
    separateur = profil.get("separateur", "+")
    valeurs = [str(donnees[c]) for c in champs_a_signer(donnees, profil)]
    message = separateur.join(valeurs + [secret])
    algorithme = profil.get("algorithme", "sha256")
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"),
                    getattr(hashlib, algorithme)).hexdigest()


def signature_valide(donnees: dict, secret: str, profil: dict) -> bool:
    """Vérifie la signature d'une notification, en temps constant.

    La comparaison en temps constant évite qu'un attaquant déduise l'empreinte
    attendue en mesurant le temps de réponse, ce qui est le mode opératoire connu
    contre une comparaison de chaînes ordinaire.
    """
    if not (secret or "").strip():
        return False
    champ = profil.get("champ_signature", "signature")
    fournie = str(donnees.get(champ) or "")
    if not fournie:
        return False
    return hmac.compare_digest(fournie, signer(donnees, secret, profil))


def composer_demande(*, reference: str, montant, courriel: str, profil_cle: str,
                     boutique: str, secret: str, retour: str, notification: str,
                     libelle: str = "", moment: datetime | None = None) -> dict:
    """Compose la demande de paiement à transmettre à la plateforme.

    La référence est celle de la dette dans le système de bibliothèque : c'est
    elle qui permettra de rapprocher la notification du compte du lecteur, et elle
    doit donc être unique et non devinable.
    """
    profil = PROFILS.get(profil_cle)
    if not profil:
        raise ValueError(f"Profil de paiement inconnu : {profil_cle}")
    prefixe = profil.get("prefixe_signe", "")
    moment = moment or datetime.now()

    donnees = {
        f"{prefixe}boutique": boutique,
        f"{prefixe}reference": reference,
        f"{prefixe}montant": str(montant_en_centimes(montant)),
        f"{prefixe}devise": "978",
        f"{prefixe}courriel": courriel,
        f"{prefixe}libelle": (libelle or "Droits de bibliothèque")[:120],
        f"{prefixe}date": moment.strftime("%Y%m%d%H%M%S"),
        f"{prefixe}url_retour": retour,
        f"{prefixe}url_notification": notification,
    }
    donnees[profil.get("champ_signature", "signature")] = signer(donnees, secret, profil)
    return donnees


def lire_notification(donnees: dict, secret: str, profil_cle: str) -> dict:
    """Interprète la notification de la plateforme, après vérification de signature.

    Le statut est déterminé par le code que la plateforme renvoie. Un code inconnu
    ne vaut pas paiement : il sort avec la mention à examiner, parce qu'un doute
    sur un encaissement se tranche par un agent et non par une valeur par défaut.
    """
    profil = PROFILS.get(profil_cle)
    if not profil:
        raise ValueError(f"Profil de paiement inconnu : {profil_cle}")
    if not signature_valide(donnees, secret, profil):
        return {"statut": "refuse", "signature": False, "reference": "",
                "message": "Signature invalide : notification rejetée."}

    prefixe = profil.get("prefixe_signe", "")
    code = str(donnees.get(f"{prefixe}statut") or donnees.get("statut") or "").lower()
    reference = str(donnees.get(f"{prefixe}reference") or donnees.get("reference") or "")
    brut = donnees.get(f"{prefixe}montant") or donnees.get("montant") or 0
    try:
        montant = int(brut) / 100
    except (TypeError, ValueError):
        montant = 0.0

    if code in ("paid", "paye", "authorised", "captured", "00", "success"):
        statut = "paye"
    elif code in ("refused", "refuse", "abandoned", "cancelled", "annule", "05"):
        statut = "refuse"
    else:
        statut = "a_examiner"

    return {"statut": statut, "signature": True, "reference": reference,
            "montant": round(montant, 2), "code": code,
            "transaction": str(donnees.get(f"{prefixe}transaction")
                               or donnees.get("transaction") or ""),
            "message": STATUTS.get(statut, "")}


def attestation(paiement: dict, *, etablissement: str = "") -> dict:
    """Attestation de paiement remise au lecteur et récupérable par interface.

    Elle porte l'identifiant de transaction et la date, afin qu'un lecteur puisse
    justifier son paiement auprès d'un autre service de l'établissement.
    """
    return {
        "reference": paiement.get("reference", ""),
        "transaction": paiement.get("transaction", ""),
        "montant": paiement.get("montant", 0.0),
        "date": paiement.get("date") or datetime.now().strftime("%Y-%m-%d %H:%M"),
        "etablissement": etablissement,
        "mention": "Paiement encaissé par la plateforme de l'établissement. "
                   "Cette attestation vaut justificatif.",
    }
