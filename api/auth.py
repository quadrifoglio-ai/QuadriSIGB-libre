import os, re, bcrypt, hashlib, json, secrets, logging, time
from datetime import date
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from db import get_db

# SECRET_KEY : aucune valeur par défaut connue (un secret en dur permettrait de forger des jetons).
# En production, la variable d'environnement est obligatoire et le démarrage échoue si elle manque.
# En dev/test (QSIGB_ENV=dev|test|local), une clé éphémère aléatoire est générée — jamais une valeur fixe.
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    if os.getenv("QSIGB_ENV", "").lower() in ("dev", "test", "local"):
        SECRET_KEY = secrets.token_urlsafe(48)
        logging.warning("SECRET_KEY non défini : clé éphémère générée (dev/test). NE PAS utiliser en production.")
    else:
        raise RuntimeError(
            "SECRET_KEY doit être défini (variable d'environnement). "
            "Aucune valeur par défaut n'est admise en production."
        )
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 12

# Finalités des jetons signés par SECRET_KEY. Seul TYPE_AGENT ouvre les fonctions professionnelles.
TYPE_AGENT = "agent"
TYPE_LECTEUR = "patron"
TYPE_REINITIALISATION = "pin_reset"
# Passage vers un module ouvert dans un cadre : l'adresse du cadre porte ce jeton, jamais celui de la
# session. Il dit qui arrive, vit une minute et n'ouvre aucune route du SIGB.
TYPE_PONT_MODULE = "pont_module"
DUREE_PONT_SECONDES = 60

# Durée pendant laquelle un processus se souvient de l'état d'un compte d'agent, en secondes.
# La lecture porte sur la clé primaire ; ce délai borne aussi le retard d'une désactivation
# sur les processus qui ne l'ont pas traitée eux-mêmes. 0 : relecture à chaque appel.
try:
    RELECTURE_COMPTE_S = max(0, int(os.getenv("QSIGB_RELECTURE_COMPTE_S", "30")))
except ValueError:
    RELECTURE_COMPTE_S = 30
_comptes_lus: dict = {}

# Politique de mot de passe (comptes professionnels)
PASSWORD_MIN_LENGTH = 12


def validate_password_strength(plain: str) -> None:
    """Vérifie la robustesse d'un mot de passe choisi. Lève une 400 si insuffisant.
    Règle : au moins 12 caractères et 3 des 4 classes (minuscule, majuscule, chiffre, caractère spécial)."""
    if not plain or len(plain) < PASSWORD_MIN_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mot de passe trop court (minimum {PASSWORD_MIN_LENGTH} caractères).",
        )
    classes = sum(bool(re.search(p, plain)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    if classes < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mot de passe trop simple : combiner au moins 3 types parmi minuscules, "
                   "majuscules, chiffres et caractères spéciaux.",
        )

# auto_error=False : on gère l'erreur manuellement pour supporter aussi X-API-Key
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

MODULES = ["catalogage", "circulation", "usagers", "periodiques", "rfid", "parametres", "planning", "action_culturelle", "materiel", "site_public", "portail_redaction", "portail_validation", "acquisitions"]


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()

def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())

def create_token(data: dict) -> str:
    """Signe un jeton d'agent : la marque de type accompagne désormais toute émission."""
    payload = data.copy()
    payload.setdefault("type", TYPE_AGENT)
    payload["exp"] = datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRE_HOURS)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def creer_jeton_pont(login: str, role: str, nom: str, prenom: str) -> str:
    """Signe le jeton court qu'un module décode avec la clé partagée. Ni identifiant, ni droits."""
    return jwt.encode({
        "type": TYPE_PONT_MODULE, "login": login, "role": role, "nom": nom, "prenom": prenom,
        "exp": datetime.now(timezone.utc) + timedelta(seconds=DUREE_PONT_SECONDES),
    }, SECRET_KEY, algorithm=ALGORITHM)


def jeton_pont_de_l_agent(user: dict, conn) -> dict:
    """Rend le jeton de passage de l'agent connecté : une clé d'API ne franchit aucun pont."""
    if user.get("api_key"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ce passage est réservé à un agent connecté.")
    cur = conn.cursor()
    cur.execute("SELECT login, role, nom, prenom FROM utilisateurs WHERE id=%s", (int(user["sub"]),))
    ligne = cur.fetchone()
    cur.close()
    login, role, nom, prenom = ligne if ligne else (user.get("login"), user.get("role"), user.get("nom"), user.get("prenom"))
    return {"jeton": creer_jeton_pont(login or "", role or "", nom or "", prenom or ""), "expire_dans": DUREE_PONT_SECONDES}


def _lire_signature(token: str) -> dict:
    """Unique décodage de nos jetons : signature et expiration, sans exception. Lève JWTError."""
    return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])


def est_jeton_agent(profil: dict) -> bool:
    """Liste d'autorisation : tout ce qui ne ressemble pas exactement à un jeton d'agent est refusé.

    Un jeton émis avant l'apparition de la marque n'a aucun type : il reste admis jusqu'à son
    expiration, au plus douze heures, à condition de porter toute la structure qu'on lui signait.
    """
    genre = profil.get("type")
    if genre not in (TYPE_AGENT, None):
        return False
    identifiant, login, role = profil.get("sub"), profil.get("login"), profil.get("role")
    if not (isinstance(identifiant, str) and identifiant.isdigit()):
        return False
    if not (isinstance(login, str) and login and isinstance(role, str) and role):
        return False
    return genre == TYPE_AGENT or isinstance(profil.get("permissions"), dict)


def _refus_jeton(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def decode_token(token: str) -> dict:
    """Rend le profil d'un jeton d'agent ; tout autre jeton lève une erreur 401."""
    try:
        profil = _lire_signature(token)
    except JWTError:
        raise _refus_jeton("Token invalide ou expire")
    if not est_jeton_agent(profil):
        raise _refus_jeton("Ce jeton n'ouvre pas les fonctions professionnelles")
    return profil


def decode_jeton_de_type(token: str, genre: str) -> dict:
    """Rend la charge d'un jeton de lecteur ou de réinitialisation. Lève JWTError sinon."""
    charge = _lire_signature(token)
    if charge.get("type") != genre:
        raise JWTError("Type de jeton inattendu")
    return charge


def oublier_compte(identifiant=None) -> None:
    """Efface la mémoire courte, pour un compte ou pour tous, après une modification."""
    if identifiant is None:
        _comptes_lus.clear()
    else:
        _comptes_lus.pop(int(identifiant), None)


def _lire_compte(identifiant: int, conn):
    cur = conn.cursor()
    cur.execute("SELECT actif, date_expiration_acces FROM utilisateurs WHERE id=%s", (identifiant,))
    ligne = cur.fetchone()
    cur.close()
    return ligne


def compte_ouvert(identifiant: int, conn=None) -> bool:
    """Dit si le compte existe, reste actif et n'a pas passé sa date d'expiration."""
    memoire = _comptes_lus.get(identifiant)
    if memoire and time.monotonic() - memoire[1] < RELECTURE_COMPTE_S:
        return memoire[0]
    if conn is not None:
        ligne = _lire_compte(identifiant, conn)
    else:
        generateur = get_db()
        try:
            ligne = _lire_compte(identifiant, next(generateur))
        finally:
            generateur.close()
    ouvert = bool(ligne and ligne[0] and not (isinstance(ligne[1], date) and ligne[1] < date.today()))
    _comptes_lus[identifiant] = (ouvert, time.monotonic())
    return ouvert


def profil_agent(token: str, conn=None) -> dict:
    """Le seul chemin d'identification d'un agent : jeton d'agent valable, compte ouvert en base."""
    profil = decode_token(token)
    if not compte_ouvert(int(profil["sub"]), conn):
        raise _refus_jeton("Ce compte n'est plus ouvert")
    return profil


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()

def _verify_api_key(key: str, conn) -> dict:
    if not key.startswith("qsigb_") or len(key) < 12:
        raise HTTPException(status_code=401, detail="Clé API invalide")
    prefix = key[:12]
    key_hash = _sha256(key)
    cur = conn.cursor()
    cur.execute(
        "SELECT id, nom, permissions, actif, reseau_entier, sites_access FROM api_keys "
        "WHERE key_prefix=%s AND key_hash=%s",
        (prefix, key_hash),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(status_code=401, detail="Clé API introuvable")
    if not row[3]:
        cur.close()
        raise HTTPException(status_code=403, detail="Clé API désactivée")
    cur.execute("UPDATE api_keys SET last_used_at=NOW() WHERE id=%s", (row[0],))
    conn.commit()
    cur.close()
    perms = json.loads(row[2] or "{}")
    # On retourne un profil compatible avec le reste du code (role, permissions…)
    return {
        "sub": f"apikey:{row[0]}",
        "login": f"apikey:{row[1]}",
        "role": "api",
        "permissions": perms,
        "nom": row[1],
        "prenom": "",
        "api_key": True,
        "reseau_entier": bool(row[4]),
        "sites_access": row[5],
    }


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    conn=Depends(get_db),
):
    api_key = request.headers.get("X-API-Key")
    if api_key:
        return _verify_api_key(api_key, conn)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Non authentifié — fournir un Bearer token ou une clé X-API-Key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return profil_agent(token, conn)


def get_current_user_optional(
    request: Request,
    token: str = Depends(oauth2_scheme),
    conn=Depends(get_db),
):
    """Identifie l'appelant s'il est authentifié, renvoie None sinon, sans jamais
    refuser la requête. Sert aux routes déjà ouvertes dont on veut désormais
    connaître l'auteur — l'historique de catalogage — sans en durcir l'accès au
    passage, ce qui casserait les intégrations existantes."""
    try:
        return get_current_user(request, token, conn)
    except HTTPException:
        return None


def require_admin_general(user=Depends(get_current_user)):
    if user.get("role") not in ("admin_general", "demo"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Droits administrateur general requis",
        )
    return user


def require_module_admin(module: str):
    def _check(user=Depends(get_current_user)):
        if user.get("role") in ("admin_general", "demo"):
            return user
        if not user.get("permissions", {}).get(module):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Droits admin module '{module}' requis",
            )
        return user
    return _check
