"""Annuaires LDAP et Active Directory : connexion des agents et, sur option, des lecteurs.

Le SIGB ne recopie pas l'annuaire. À chaque connexion, il cherche la personne dans
l'annuaire avec le compte de service, vérifie son mot de passe par une liaison à son
propre nom, lit ses groupes, puis crée ou met à jour le compte local qui porte ses
droits. Le compte local reste la seule source que lit le reste du produit : une panne
de l'annuaire ne peut donc ni ouvrir ni élargir un accès.

Réglages : clés `ldap_*` de `parametres_globaux`, saisies à l'écran Administration →
Annuaire. Le mot de passe du compte de service est chiffré au repos (`secret_box`) et ne
ressort jamais de l'API. La correspondance des groupes vers les profils nommés
d'habilitation vit dans la table `ldap_correspondances`.

Protections :
- seules les liaisons chiffrées sont admises, LDAPS ou StartTLS, certificat vérifié par
  défaut ;
- un mot de passe vide est refusé avant tout échange, car il produirait une liaison
  anonyme que de nombreux annuaires acceptent ;
- l'identifiant saisi est échappé selon la RFC 4515 avant d'entrer dans un filtre ;
- la recherche doit rendre exactement une entrée : un filtre trop large ne choisit pas
  au hasard la personne à connecter ;
- un compte se rattache par l'identifiant immuable de l'entrée (entryUUID, objectGUID),
  comparé à l'octet près, jamais par son nom distinctif ni par son adresse : le nom
  distinctif change à chaque renommage et se compare mal, il ne sert qu'à l'affichage.
"""
from __future__ import annotations

import json
import secrets
import ssl
from typing import Optional

import secret_box

MASQUE = "••••••"

# Valeurs proposées au premier démarrage. L'établissement les modifie à l'écran ; aucune
# n'est lue ailleurs que dans `reglages()`.
PARAMETRES = [
    ("ldap_actif", "0", "Connexion des agents par l'annuaire LDAP ou Active Directory (0/1)"),
    ("ldap_type", "ldap", "Nature de l'annuaire : ldap ou active_directory"),
    ("ldap_serveur", "", "Nom ou adresse du serveur d'annuaire"),
    ("ldap_port", "636", "Port du serveur d'annuaire (636 en LDAPS, 389 en StartTLS)"),
    ("ldap_securite", "ldaps", "Chiffrement de la liaison : ldaps ou starttls"),
    ("ldap_verifier_certificat", "1", "Vérifier le certificat du serveur d'annuaire (0/1)"),
    ("ldap_ca_pem", "", "Certificat de l'autorité qui signe celui du serveur, au format PEM"),
    ("ldap_delai_secondes", "8", "Délai d'attente d'une réponse de l'annuaire, en secondes"),
    ("ldap_base_dn", "", "Base de recherche des agents"),
    ("ldap_bind_dn", "", "Compte de service qui cherche les personnes dans l'annuaire"),
    ("ldap_bind_password", "", "Mot de passe du compte de service (chiffré)"),
    ("ldap_filtre_utilisateur", "(&(objectClass=inetOrgPerson)(uid={login}))",
     "Filtre de recherche d'un agent ; {login} reçoit l'identifiant saisi, échappé"),
    ("ldap_attr_login", "uid", "Attribut qui porte l'identifiant de connexion"),
    ("ldap_attr_identifiant", "entryUUID",
     "Attribut immuable qui rattache une personne à son compte : entryUUID (OpenLDAP) ou objectGUID (Active Directory)"),
    ("ldap_attr_nom", "sn", "Attribut du nom"),
    ("ldap_attr_prenom", "givenName", "Attribut du prénom"),
    ("ldap_attr_email", "mail", "Attribut de l'adresse de courriel"),
    ("ldap_attr_groupes", "memberOf", "Attribut de l'entrée qui liste ses groupes ; vide : recherche des groupes"),
    ("ldap_base_groupes", "", "Base de recherche des groupes, quand l'entrée ne les liste pas"),
    ("ldap_filtre_groupes", "(&(objectClass=groupOfNames)(member={dn}))",
     "Filtre de recherche des groupes d'une personne ; {dn} et {login} sont échappés"),
    ("ldap_creer_comptes", "1", "Créer le compte local à la première connexion (0/1)"),
    ("ldap_maj_droits", "1", "Recopier à chaque connexion les droits du profil correspondant aux groupes (0/1)"),
    ("ldap_profil_defaut", "", "Code du profil attribué quand aucun groupe ne correspond ; vide : connexion refusée"),
    ("ldap_comptes_locaux", "1", "Les comptes créés dans le SIGB, sans annuaire, gardent leur connexion locale (0/1)"),
    ("ldap_repli_injoignable", "0", "Annuaire injoignable : admettre le dernier mot de passe accepté par l'annuaire (0/1)"),
    ("ldap_rattacher_existants", "0", "Rattacher à l'annuaire un compte local de même identifiant (0/1)"),
    ("ldap_lecteurs_actif", "0", "Connexion des lecteurs au portail par l'annuaire (0/1)"),
    ("ldap_lecteurs_base_dn", "", "Base de recherche des lecteurs ; vide : celle des agents"),
    ("ldap_lecteurs_filtre", "(&(objectClass=inetOrgPerson)(uid={login}))",
     "Filtre de recherche d'un lecteur ; {login} reçoit l'identifiant saisi, échappé"),
    ("ldap_lecteurs_attr_carte", "employeeNumber", "Attribut qui porte le numéro de carte du lecteur"),
    ("ldap_lecteurs_creer", "0", "Inscrire le lecteur inconnu à sa première connexion (0/1)"),
    ("ldap_lecteurs_rattacher_courriel", "0",
     "Rattacher par son courriel un lecteur que ni son entrée ni sa carte ne désignent (0/1) ; jamais une fiche déjà liée"),
    ("ldap_lecteurs_site_id", "", "Bibliothèque d'inscription d'un lecteur créé par l'annuaire"),
    ("ldap_lecteurs_abonnement_id", "", "Type d'abonnement d'un lecteur créé par l'annuaire"),
]

# Valeurs proposées à l'écran quand l'administrateur choisit Active Directory.
MODELE_ACTIVE_DIRECTORY = {
    "ldap_filtre_utilisateur": "(&(objectCategory=person)(objectClass=user)(sAMAccountName={login}))",
    "ldap_attr_login": "sAMAccountName",
    "ldap_attr_identifiant": "objectGUID",
    "ldap_attr_groupes": "memberOf",
    "ldap_lecteurs_filtre": "(&(objectCategory=person)(objectClass=user)(sAMAccountName={login}))",
}

CLES = {cle for cle, _, _ in PARAMETRES}
BOOLEENS = {"ldap_actif", "ldap_verifier_certificat", "ldap_creer_comptes", "ldap_maj_droits",
            "ldap_comptes_locaux", "ldap_repli_injoignable", "ldap_rattacher_existants",
            "ldap_lecteurs_actif", "ldap_lecteurs_creer", "ldap_lecteurs_rattacher_courriel"}
SECRETS = {"ldap_bind_password"}


class AnnuaireErreur(Exception):
    """Erreur de l'annuaire. `nature` : injoignable, configuration, refus, inconnu, ambigu."""

    def __init__(self, nature: str, message: str):
        super().__init__(message)
        self.nature = nature
        self.message = message


# ── Échappement (RFC 4515) ────────────────────────────────────────────────────

def echapper_filtre(valeur: str) -> str:
    """Échappe une valeur avant de la placer dans un filtre de recherche.

    La RFC 4515 impose l'échappement de l'astérisque, des parenthèses, de la barre
    oblique inverse et du caractère nul. Sans lui, un identifiant « * » rendrait tout
    l'annuaire et « x)(uid=* » réécrirait le filtre.
    """
    sortie = []
    for caractere in str(valeur):
        if caractere in "*()\\\x00":
            sortie.append("\\%02x" % ord(caractere))
        else:
            sortie.append(caractere)
    return "".join(sortie)


def construire_filtre(modele: str, **valeurs) -> str:
    """Remplace {login} ou {dn} dans un filtre réglé, chaque valeur échappée."""
    filtre = modele or ""
    for nom, valeur in valeurs.items():
        filtre = filtre.replace("{" + nom + "}", echapper_filtre(valeur or ""))
    if not (filtre.startswith("(") and filtre.endswith(")")):
        raise AnnuaireErreur("configuration", "Le filtre de recherche doit être entouré de parenthèses.")
    return filtre


# ── Réglages ──────────────────────────────────────────────────────────────────

def reglages(conn) -> dict:
    """Réglages en clair, secret déchiffré : réservé au code serveur."""
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'ldap\\_%'")
    lus = {cle: (valeur or "") for cle, valeur in cur.fetchall()}
    cur.close()
    sortie = {cle: lus.get(cle, defaut) for cle, defaut, _ in PARAMETRES}
    sortie["ldap_bind_password"] = secret_box.dechiffrer_pour("ldap_bind_password", sortie["ldap_bind_password"])
    return sortie


def reglages_publics(conn) -> dict:
    """Réglages tels que l'écran les reçoit : le secret n'en sort jamais."""
    brut = reglages(conn)
    sortie = {cle: (brut[cle] == "1" if cle in BOOLEENS else brut[cle]) for cle in CLES - SECRETS}
    sortie["ldap_bind_password"] = MASQUE if brut["ldap_bind_password"] else ""
    sortie["secret_defini"] = bool(brut["ldap_bind_password"])
    return sortie


# Réglages qui désignent le serveur auquel le compte de service remet son mot de passe.
CLES_DESTINATION = ("ldap_serveur", "ldap_port", "ldap_securite", "ldap_verifier_certificat", "ldap_ca_pem",
                    "ldap_bind_dn")
MESSAGE_SECRET_A_RESSAISIR = ("Le serveur, son certificat ou le compte de service changent : ressaisissez le mot de "
                              "passe du compte de service. Le mot de passe enregistré n'est remis qu'au serveur "
                              "pour lequel il a été saisi.")


_VRAI = {"1", "true", "oui"}
_FAUX = {"0", "false", "non", ""}


def normaliser(cle: str, valeur) -> str:
    """Forme stockée d'un réglage non secret. Seule règle, pour l'écriture comme pour la comparaison.

    Un booléen non reconnu est refusé : le ramener à « 0 » changerait en silence un réglage de
    sécurité, la vérification du certificat par exemple.
    """
    if cle in BOOLEENS:
        if valeur is True or valeur is False:
            return "1" if valeur else "0"
        texte = "" if valeur is None else str(valeur).strip().lower()
        if texte in _VRAI:
            return "1"
        if texte in _FAUX:
            return "0"
        raise AnnuaireErreur("configuration", f"Valeur non reconnue pour {cle} : oui ou non attendu.")
    return "" if valeur is None else str(valeur).strip()


def destination_changee(avant: dict, apres: dict) -> list:
    """Réglages de destination qui diffèrent entre deux jeux de réglages, comparés sous leur forme stockée."""
    return [cle for cle in CLES_DESTINATION if normaliser(cle, avant.get(cle)) != normaliser(cle, apres.get(cle))]


def secret_saisi(valeurs: dict) -> bool:
    """Le mot de passe du compte de service figure en clair dans la saisie, ni masque ni vide."""
    valeur = valeurs.get("ldap_bind_password")
    return valeur not in (None, "", MASQUE)


def enregistrer(conn, valeurs: dict) -> list:
    """Écrit les réglages reçus. Le masque ou une valeur absente laisse le secret en place.

    Le secret enregistré ne suit jamais un changement de serveur : sans quoi l'administrateur
    qui remplace l'adresse par celle d'un serveur à lui recevrait le mot de passe à la connexion
    suivante, sans l'avoir jamais lu.
    """
    if valeurs.get("ldap_bind_password") not in (None, MASQUE):
        try:
            secret_box.controler_saisie(str(valeurs.get("ldap_bind_password")))
        except secret_box.SecretRefuse as e:
            raise AnnuaireErreur("configuration", str(e))
    avant = reglages(conn)
    # Le contrôle porte sur les valeurs telles qu'elles seront écrites.
    apres = {**avant, **{c: normaliser(c, v) for c, v in valeurs.items() if c in CLES and c not in SECRETS}}
    if avant["ldap_bind_password"] and destination_changee(avant, apres) and not secret_saisi(valeurs) \
            and valeurs.get("ldap_bind_password") != "":
        raise AnnuaireErreur("configuration", MESSAGE_SECRET_A_RESSAISIR)
    cur = conn.cursor()
    modifies = []
    for cle, valeur in valeurs.items():
        if cle not in CLES:
            continue
        if cle in SECRETS:
            if valeur in (None, MASQUE):
                continue
            texte = secret_box.chiffrer_pour("ldap_bind_password", str(valeur))
        else:
            texte = apres[cle]
        if cle == "ldap_securite" and texte not in ("ldaps", "starttls"):
            raise AnnuaireErreur("configuration", "Seules les liaisons chiffrées sont admises : LDAPS ou StartTLS.")
        if cle == "ldap_type" and texte not in ("ldap", "active_directory"):
            raise AnnuaireErreur("configuration", "Nature d'annuaire inconnue.")
        if cle in ("ldap_port", "ldap_delai_secondes") and texte and not texte.isdigit():
            raise AnnuaireErreur("configuration", "Le port et le délai s'écrivent en chiffres.")
        description = next(d for c, _, d in PARAMETRES if c == cle)
        cur.execute("INSERT INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, texte, description))
        modifies.append(cle)
    conn.commit()
    cur.close()
    return modifies


# ── Liaison ───────────────────────────────────────────────────────────────────

def _ldap3():
    try:
        import ldap3  # noqa: WPS433 — import différé : le produit démarre sans la bibliothèque
        return ldap3
    except ImportError:
        raise AnnuaireErreur("configuration", "La bibliothèque ldap3 n'est pas installée sur le serveur.")


def _serveur(cfg: dict):
    ldap3 = _ldap3()
    hote = (cfg.get("ldap_serveur") or "").strip()
    if not hote:
        raise AnnuaireErreur("configuration", "Aucun serveur d'annuaire n'est renseigné.")
    securite = cfg.get("ldap_securite") or "ldaps"
    if securite not in ("ldaps", "starttls"):
        raise AnnuaireErreur("configuration", "Seules les liaisons chiffrées sont admises : LDAPS ou StartTLS.")
    try:
        port = int(cfg.get("ldap_port") or (636 if securite == "ldaps" else 389))
        delai = max(1, min(60, int(cfg.get("ldap_delai_secondes") or 8)))
    except ValueError:
        raise AnnuaireErreur("configuration", "Le port et le délai s'écrivent en chiffres.")
    verifier = cfg.get("ldap_verifier_certificat", "1") != "0"
    ca = (cfg.get("ldap_ca_pem") or "").strip() or None
    tls = ldap3.Tls(validate=ssl.CERT_REQUIRED if verifier else ssl.CERT_NONE,
                    version=ssl.PROTOCOL_TLS_CLIENT, ca_certs_data=ca)
    serveur = ldap3.Server(hote, port=port, use_ssl=(securite == "ldaps"), tls=tls,
                           connect_timeout=delai, get_info=ldap3.NONE)
    return serveur, securite, delai


def _lier(cfg: dict, dn: str, mot_de_passe: str):
    """Ouvre une liaison chiffrée et s'authentifie. Rend la connexion ouverte."""
    ldap3 = _ldap3()
    if not mot_de_passe:
        # Une liaison simple sans mot de passe est une liaison anonyme : elle « réussit ».
        raise AnnuaireErreur("refus", "Mot de passe vide refusé.")
    serveur, securite, delai = _serveur(cfg)
    connexion = ldap3.Connection(serveur, user=dn, password=mot_de_passe, auto_bind=ldap3.AUTO_BIND_NONE,
                                 receive_timeout=delai, read_only=True, raise_exceptions=False,
                                 authentication=ldap3.SIMPLE)
    try:
        connexion.open()
        if securite == "starttls" and not connexion.start_tls():
            raise AnnuaireErreur("injoignable", "Le serveur a refusé le passage en StartTLS.")
        lie = connexion.bind()
    except AnnuaireErreur:
        raise
    except ldap3.core.exceptions.LDAPSocketOpenError as e:
        raise AnnuaireErreur("injoignable", f"Annuaire injoignable : {_court(e)}")
    except ldap3.core.exceptions.LDAPStartTLSError as e:
        raise AnnuaireErreur("injoignable", f"Échec du chiffrement StartTLS : {_court(e)}")
    except ldap3.core.exceptions.LDAPException as e:
        raise AnnuaireErreur("injoignable", f"Erreur de l'annuaire : {_court(e)}")
    except (OSError, ssl.SSLError) as e:
        raise AnnuaireErreur("injoignable", f"Annuaire injoignable : {_court(e)}")
    if not lie:
        resultat = connexion.result or {}
        try:
            connexion.unbind()
        except Exception:
            pass
        if resultat.get("result") == 49:   # invalidCredentials, compte AD désactivé ou expiré compris
            raise AnnuaireErreur("refus", "Identifiants refusés par l'annuaire.")
        raise AnnuaireErreur("injoignable", f"Liaison refusée : {resultat.get('description') or 'motif inconnu'}")
    return connexion


def _court(erreur) -> str:
    return str(erreur).replace("\n", " ")[:200]


def _valeurs(entree, attribut: str) -> list:
    if not attribut:
        return []
    try:
        brut = entree["attributes"].get(attribut)
    except (KeyError, AttributeError):
        return []
    if brut is None:
        return []
    if isinstance(brut, (list, tuple)):
        return [str(v) for v in brut if v not in (None, "")]
    return [str(brut)] if brut != "" else []


def identifiant_immuable(entree, attribut: str) -> str:
    """Valeur de l'identifiant immuable de l'entrée, sous une forme texte stable.

    objectGUID arrive en seize octets : il est rendu sous la forme canonique d'un UUID, octets
    ordonnés comme Active Directory les affiche. entryUUID arrive déjà en texte. Une valeur
    absente rend la chaîne vide, et la connexion est alors refusée par l'appelant.
    """
    import uuid as _uuid
    if not attribut:
        return ""
    brut = None
    for nom, valeurs in (entree.get("raw_attributes") or {}).items():
        if nom.lower() == attribut.lower() and valeurs:
            brut = valeurs[0]
            break
    if brut in (None, b"", ""):
        return ""
    if isinstance(brut, str):
        return brut.strip()
    if len(brut) == 16 and attribut.lower() == "objectguid":
        return str(_uuid.UUID(bytes_le=bytes(brut)))
    try:
        texte = bytes(brut).decode("ascii").strip()
        if texte.isprintable():
            return texte
    except UnicodeDecodeError:
        pass
    return bytes(brut).hex()


def _premiere(entree, attribut: str) -> str:
    valeurs = _valeurs(entree, attribut)
    return valeurs[0] if valeurs else ""


def _chercher_personne(cfg: dict, service, base: str, modele: str, login: str, attributs: list) -> dict:
    ldap3 = _ldap3()
    filtre = construire_filtre(modele, login=login)
    if not base:
        raise AnnuaireErreur("configuration", "Aucune base de recherche n'est renseignée.")
    service.search(base, filtre, search_scope=ldap3.SUBTREE, attributes=[a for a in attributs if a],
                   size_limit=2)
    entrees = [e for e in (service.response or []) if e.get("type") == "searchResEntry"]
    if not entrees:
        raise AnnuaireErreur("inconnu", "Personne inconnue de l'annuaire.")
    if len(entrees) > 1:
        raise AnnuaireErreur("ambigu", "Le filtre désigne plusieurs personnes : connexion refusée.")
    return entrees[0]


def _groupes(cfg: dict, service, entree, login: str) -> list:
    ldap3 = _ldap3()
    groupes = list(_valeurs(entree, cfg.get("ldap_attr_groupes") or ""))
    base = (cfg.get("ldap_base_groupes") or "").strip()
    if base and cfg.get("ldap_filtre_groupes"):
        filtre = construire_filtre(cfg["ldap_filtre_groupes"], dn=entree["dn"], login=login)
        service.search(base, filtre, search_scope=ldap3.SUBTREE, attributes=["cn"], size_limit=500)
        groupes += [e["dn"] for e in (service.response or []) if e.get("type") == "searchResEntry"]
    vus, propre = set(), []
    for g in groupes:
        if g.lower() not in vus:
            vus.add(g.lower())
            propre.append(g)
    return propre


def authentifier(cfg: dict, login: str, mot_de_passe: str, *, lecteur: bool = False) -> dict:
    """Cherche la personne avec le compte de service, puis la lie avec son mot de passe.

    Rend {dn, login, nom, prenom, email, groupes, carte}. Lève AnnuaireErreur.
    """
    login = (login or "").strip()
    if not login or not mot_de_passe:
        raise AnnuaireErreur("refus", "Identifiant ou mot de passe vide refusé.")
    if len(login) > 256 or len(mot_de_passe) > 1024:
        raise AnnuaireErreur("refus", "Identifiant ou mot de passe trop long.")
    attr_carte = cfg.get("ldap_lecteurs_attr_carte") or ""
    attr_id = (cfg.get("ldap_attr_identifiant") or "").strip()
    if not attr_id:
        raise AnnuaireErreur("configuration", "L'attribut de l'identifiant immuable n'est pas réglé.")
    attributs = [cfg.get("ldap_attr_login"), cfg.get("ldap_attr_nom"), cfg.get("ldap_attr_prenom"),
                 cfg.get("ldap_attr_email"), cfg.get("ldap_attr_groupes"), attr_id] + ([attr_carte] if lecteur else [])
    if lecteur:
        base = (cfg.get("ldap_lecteurs_base_dn") or "").strip() or (cfg.get("ldap_base_dn") or "").strip()
        modele = cfg.get("ldap_lecteurs_filtre") or ""
    else:
        base, modele = (cfg.get("ldap_base_dn") or "").strip(), cfg.get("ldap_filtre_utilisateur") or ""
    if not cfg.get("ldap_bind_dn") or not cfg.get("ldap_bind_password"):
        raise AnnuaireErreur("configuration", "Le compte de service de l'annuaire n'est pas renseigné.")
    service = _lier(cfg, cfg["ldap_bind_dn"], cfg["ldap_bind_password"])
    try:
        entree = _chercher_personne(cfg, service, base, modele, login, attributs)
        groupes = [] if lecteur else _groupes(cfg, service, entree, login)
    finally:
        try:
            service.unbind()
        except Exception:
            pass
    # La liaison au nom de la personne passe avant tout contrôle qui lui est propre : tant que son
    # mot de passe n'est pas vérifié, rien ne doit distinguer une entrée d'une autre.
    personne = _lier(cfg, entree["dn"], mot_de_passe)
    try:
        personne.unbind()
    except Exception:
        pass
    uid = identifiant_immuable(entree, attr_id)
    if not uid or len(uid) > 64:
        raise AnnuaireErreur("sans_identifiant",
                             f"L'annuaire ne renvoie pas d'identifiant immuable ({attr_id}) pour cette personne.")
    return {
        "uid": uid,
        "dn": entree["dn"],
        "login": _premiere(entree, cfg.get("ldap_attr_login")) or login,
        "nom": _premiere(entree, cfg.get("ldap_attr_nom")),
        "prenom": _premiere(entree, cfg.get("ldap_attr_prenom")),
        "email": _premiere(entree, cfg.get("ldap_attr_email")),
        "groupes": groupes,
        "carte": _premiere(entree, attr_carte) if lecteur else "",
    }


def tester(cfg: dict, login: str = "", mot_de_passe: str = "") -> list:
    """Essai pas à pas, pour l'écran d'administration. Rend la liste des étapes et leur sort."""
    etapes = []

    def noter(nom, ok, detail=""):
        etapes.append({"etape": nom, "ok": ok, "detail": detail})
        return ok

    try:
        service = _lier(cfg, cfg.get("ldap_bind_dn") or "", cfg.get("ldap_bind_password") or "")
    except AnnuaireErreur as e:
        noter("Liaison chiffrée du compte de service", False, e.message)
        return etapes
    noter("Liaison chiffrée du compte de service", True,
          f"{cfg.get('ldap_securite')} sur {cfg.get('ldap_serveur')}:{cfg.get('ldap_port')}")
    try:
        if not login:
            ldap3 = _ldap3()
            service.search(cfg.get("ldap_base_dn") or "", "(objectClass=*)", search_scope=ldap3.BASE,
                           attributes=[], size_limit=1)
            noter("Lecture de la base de recherche", bool(service.response),
                  cfg.get("ldap_base_dn") or "base vide")
            return etapes
        attributs = [cfg.get("ldap_attr_login"), cfg.get("ldap_attr_nom"), cfg.get("ldap_attr_prenom"),
                     cfg.get("ldap_attr_email"), cfg.get("ldap_attr_groupes"), cfg.get("ldap_attr_identifiant")]
        try:
            entree = _chercher_personne(cfg, service, cfg.get("ldap_base_dn") or "",
                                        cfg.get("ldap_filtre_utilisateur") or "", login, attributs)
        except AnnuaireErreur as e:
            noter("Recherche de la personne", False, e.message)
            return etapes
        noter("Recherche de la personne", True, entree["dn"])
        attr_id = (cfg.get("ldap_attr_identifiant") or "").strip()
        uid = identifiant_immuable(entree, attr_id) if attr_id else ""
        noter("Identifiant immuable", bool(uid), f"{attr_id} = {uid}" if uid else
              f"l'attribut {attr_id or '(non réglé)'} est absent : la connexion serait refusée")
        groupes = _groupes(cfg, service, entree, login)
        noter("Lecture des groupes", True, ", ".join(groupes) if groupes else "aucun groupe")
    finally:
        try:
            service.unbind()
        except Exception:
            pass
    if mot_de_passe:
        try:
            _lier(cfg, entree["dn"], mot_de_passe).unbind()
            noter("Vérification du mot de passe", True, "liaison au nom de la personne acceptée")
        except AnnuaireErreur as e:
            noter("Vérification du mot de passe", False, e.message)
    return etapes


# ── Rattachement d'une fiche à une entrée de l'annuaire ──────────────────────

TABLES_RATTACHEES = ("utilisateurs", "usagers")


class RefusRattachement(Exception):
    """La fiche ne peut pas être rattachée à cette entrée. `motif` va au journal, jamais à l'écran."""

    def __init__(self, motif: str, fiche_id: Optional[int] = None):
        super().__init__(motif)
        self.motif = motif
        self.fiche_id = fiche_id


def fiche_rattachee(cur, table: str, uid: str, candidates: list) -> tuple:
    """Fiche d'agent ou de lecteur qui revient à l'entrée d'identifiant `uid`. Rend (id, à_lier).

    1. La fiche qui porte déjà cet identifiant, comparé à l'octet près.
    2. À défaut, la première des `candidates`, retenues par la règle de l'appelant (identifiant
       de connexion admis par l'administrateur, numéro de carte, courriel admis), et seulement
       si elle n'a jamais été liée : ni identifiant ni nom distinctif, et origine locale pour un
       compte d'agent. Une fiche liée à un autre identifiant, ou qui porte un nom distinctif sans
       identifiant, n'est jamais reprise : seul l'administrateur la rattache, depuis l'écran.
    Rend (None, False) sans fiche ; lève RefusRattachement quand une candidate est déjà prise.
    """
    if table not in TABLES_RATTACHEES:
        raise ValueError(table)
    cur.execute(f"SELECT id, ldap_uid FROM {table} WHERE ldap_uid=%s LIMIT 2", (uid,))
    exacte = next((l for l in cur.fetchall() if l[1] == uid), None)
    if exacte:
        return exacte[0], False
    origine = ", origine_authentification" if table == "utilisateurs" else ", 'local'"
    for fiche_id in candidates:
        if fiche_id is None:
            continue
        cur.execute(f"SELECT ldap_uid, ldap_dn{origine} FROM {table} WHERE id=%s", (fiche_id,))
        ligne = cur.fetchone()
        if not ligne:
            continue
        uid_stocke, dn_stocke, origine_fiche = ligne
        if uid_stocke is not None:
            raise RefusRattachement("fiche liée à un autre identifiant de l'annuaire", fiche_id)
        if dn_stocke is not None or (origine_fiche or "local") != "local":
            raise RefusRattachement("fiche déjà rattachée sans identifiant : rattachement par l'administrateur", fiche_id)
        return fiche_id, True
    return None, False


def lier_fiche(cur, table: str, fiche_id: int, uid: str, dn: str) -> bool:
    """Pose l'identifiant sur une fiche jamais liée, ou le confirme. Rend False si elle a été prise entre-temps."""
    if table not in TABLES_RATTACHEES:
        raise ValueError(table)
    try:
        cur.execute(f"UPDATE {table} SET ldap_uid=%s, ldap_dn=%s WHERE id=%s "
                    "AND ((ldap_uid IS NULL AND ldap_dn IS NULL) OR ldap_uid=%s)",
                    (uid, (dn or "")[:500], fiche_id, uid))
    except Exception:
        return False
    if cur.rowcount == 1:
        return True
    cur.execute(f"SELECT ldap_uid FROM {table} WHERE id=%s", (fiche_id,))
    ligne = cur.fetchone()
    return bool(ligne) and ligne[0] == uid


# ── Correspondance des groupes vers les profils ───────────────────────────────

def _cn(dn: str) -> str:
    premier = (dn or "").split(",", 1)[0]
    return premier.split("=", 1)[1].strip() if "=" in premier else premier.strip()


def profil_des_groupes(conn, groupes: list, profil_defaut: str = "") -> Optional[dict]:
    """Profil nommé de la première correspondance active, par priorité croissante.

    Une correspondance désigne un groupe par son nom distinctif complet ou par son seul
    nom commun (cn) ; la comparaison ignore la casse, comme l'annuaire.
    """
    noms = {g.lower() for g in groupes} | {_cn(g).lower() for g in groupes}
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT c.groupe, c.priorite, p.* FROM ldap_correspondances c "
                "JOIN profils_habilitation p ON p.id=c.profil_id "
                "WHERE c.actif=1 AND p.actif=1 ORDER BY c.priorite ASC, c.id ASC")
    trouve = next((ligne for ligne in cur.fetchall() if (ligne["groupe"] or "").strip().lower() in noms), None)
    if not trouve and profil_defaut:
        cur.execute("SELECT * FROM profils_habilitation WHERE code=%s AND actif=1", (profil_defaut,))
        trouve = cur.fetchone()
    cur.close()
    if not trouve:
        return None
    return {"id": trouve["id"], "code": trouve["code"], "nom": trouve["nom"], "role": trouve["role"],
            "permissions": _json(trouve.get("permissions"), {}), "sites_access": _json(trouve.get("sites_access"), [])}


def _json(valeur, defaut):
    if valeur in (None, ""):
        return defaut
    if isinstance(valeur, (dict, list)):
        return valeur
    try:
        return json.loads(valeur)
    except (TypeError, ValueError):
        return defaut


def hash_inutilisable() -> str:
    """Empreinte d'un mot de passe que personne ne connaît : le compte ne s'ouvre que par l'annuaire."""
    from auth import hash_password
    return hash_password(secrets.token_urlsafe(32))


# ── Lecteurs ──────────────────────────────────────────────────────────────────

def lecteurs_actifs(conn) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('ldap_actif','ldap_lecteurs_actif')")
    valeurs = dict(cur.fetchall())
    cur.close()
    return valeurs.get("ldap_lecteurs_actif") == "1" and valeurs.get("ldap_actif") == "1"


def lecteur_par_annuaire(conn, identifiant: str, mot_de_passe: str, ip=None) -> Optional[dict]:
    """Lecteur authentifié par l'annuaire, ou None si l'annuaire ne le connaît pas.

    Le lecteur est retrouvé par l'identifiant immuable déjà lié à sa fiche, puis par le numéro
    de carte que porte l'attribut réglé ; par son courriel seulement si l'administrateur l'admet.
    Inconnu de la base, il est inscrit si le réglage le demande, dans la bibliothèque et sous
    l'abonnement choisis à l'écran. Un refus de mot de passe
    lève AnnuaireErreur(refus) ; une panne, AnnuaireErreur(injoignable).
    """
    from services import audit_service
    from services import cartes_lecteur
    if not mot_de_passe:
        raise AnnuaireErreur("refus", "Mot de passe vide refusé.")
    cfg = reglages(conn)
    try:
        personne = authentifier(cfg, identifiant, mot_de_passe, lecteur=True)
    except AnnuaireErreur as e:
        if e.nature in ("inconnu", "ambigu", "sans_identifiant"):
            return None
        raise
    # Règle commune aux agents et aux lecteurs (`fiche_rattachee`) : l'identifiant immuable
    # d'abord ; à défaut, une fiche jamais liée, retenue par le numéro de carte, puis par le
    # courriel si l'administrateur l'admet et qu'une seule fiche porte l'adresse.
    uid = personne["uid"]
    colonnes = "u.id, u.numero, u.nom, u.prenom, u.email, u.actif, u.ldap_uid"
    cur = conn.cursor()
    candidates = []
    if personne["carte"]:
        cur.execute(f"SELECT u.id FROM usagers u WHERE {cartes_lecteur.condition_numero('u')} LIMIT 1",
                    (personne["carte"],) * 3)
        candidates += [l[0] for l in cur.fetchall()]
    if personne["email"] and cfg.get("ldap_lecteurs_rattacher_courriel") == "1":
        cur.execute("SELECT id FROM usagers WHERE email=%s AND email<>'' LIMIT 2", (personne["email"],))
        partagees = [l[0] for l in cur.fetchall()]
        # Deux fiches partagent l'adresse : aucune n'est choisie au hasard.
        if len(partagees) == 1:
            candidates += partagees
    try:
        fiche_id, a_lier = fiche_rattachee(cur, "usagers", uid, candidates)
        if fiche_id and a_lier and not lier_fiche(cur, "usagers", fiche_id, uid, personne["dn"]):
            raise RefusRattachement("fiche prise par une connexion concurrente", fiche_id)
        conn.commit()
    except RefusRattachement as refus:
        conn.rollback()
        cur.close()
        audit_service.journaliser(personne["login"], "auth.ldap.echec", cible=f"usager:{refus.fiche_id}", ip=ip,
                                  details={"motif": refus.motif, "lecteur": True, "dn": personne["dn"]})
        raise AnnuaireErreur("refus", "Fiche de lecteur non rattachable à cette entrée de l'annuaire.")
    cur.close()
    cur = conn.cursor(dictionary=True)
    ligne = None
    if fiche_id:
        cur.execute(f"SELECT {colonnes} FROM usagers u WHERE u.id=%s", (fiche_id,))
        ligne = cur.fetchone()
    if not ligne and cfg.get("ldap_lecteurs_creer") == "1" and personne["carte"]:
        site = int(cfg["ldap_lecteurs_site_id"]) if (cfg.get("ldap_lecteurs_site_id") or "").isdigit() else None
        abonnement = int(cfg["ldap_lecteurs_abonnement_id"]) if (cfg.get("ldap_lecteurs_abonnement_id") or "").isdigit() else None
        if len(personne["carte"]) > 50:
            cur.close()
            raise AnnuaireErreur("refus", "Numéro de carte de l'annuaire trop long pour le SIGB.")
        try:
            cur.execute("INSERT INTO usagers (numero, nom, prenom, email, site_id, type_abonnement_id, actif, date_inscription, "
                        "ldap_uid, ldap_dn) VALUES (%s,%s,%s,%s,%s,%s,1,CURDATE(),%s,%s)",
                        (personne["carte"], (personne["nom"] or personne["login"])[:100], (personne["prenom"] or "")[:100],
                         (personne["email"] or None), site, abonnement, uid, personne["dn"][:500]))
        except Exception:
            conn.rollback()
            cur.close()
            raise AnnuaireErreur("refus", "Cette entrée de l'annuaire est déjà liée à une autre fiche.")
        conn.commit()
        cur.execute("SELECT id, numero, nom, prenom, email, actif, ldap_uid FROM usagers WHERE id=%s", (cur.lastrowid,))
        ligne = cur.fetchone()
        audit_service.journaliser(personne["login"], "auth.ldap.creation", cible=f"usager:{ligne['id']}", ip=ip,
                                  details={"lecteur": True, "dn": personne["dn"]})
    cur.close()
    if not ligne:
        audit_service.journaliser(personne["login"], "auth.ldap.echec", cible=personne["login"], ip=ip,
                                  details={"motif": "lecteur de l'annuaire sans inscription", "lecteur": True})
        return None
    audit_service.journaliser(personne["login"], "auth.ldap.ok", cible=f"usager:{ligne['id']}", ip=ip,
                              details={"lecteur": True})
    return ligne
