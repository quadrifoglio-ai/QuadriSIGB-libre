"""
Rapprochement des comptes lecteurs : détection des doublons à l'inscription.

Pourquoi ce service : un même lecteur se réinscrit souvent sans se souvenir
qu'il possède déjà une carte (changement de nom, inscription faite par un
parent, passage d'un site à l'autre du réseau). Sans contrôle, l'établissement
se retrouve avec deux comptes qui portent chacun une partie des prêts, des
amendes et des marqueurs.

Le contrôle AVERTIT, il ne bloque pas : l'agent d'accueil voit les comptes
proches et décide lui-même s'il s'agit du même lecteur (auquel cas il fusionne)
ou d'un homonyme (auquel cas il crée le compte). Un contrôle bloquant serait
ingérable au guichet, ne serait-ce qu'à cause des vrais homonymes.

Le rapprochement porte sur les deux signatures qui identifient un lecteur :
  - la combinaison nom + prénom + date de naissance ;
  - l'adresse électronique.
Il est insensible à la casse et aux accents, ainsi qu'aux traits d'union,
apostrophes et espaces internes : « Le Fèvre », « LEFEVRE » et « Le-Fevre »
doivent se rapprocher.
"""
import re
import unicodedata
from datetime import date, datetime

# Colonnes remontées pour chaque compte proche : de quoi permettre à l'agent de
# trancher sans ouvrir la fiche (numéro de carte, contact, validité).
COLS_CANDIDAT = ["id", "numero", "type_usager", "nom", "prenom", "date_naissance",
                 "email", "telephone", "code_postal", "ville",
                 "date_inscription", "date_expiration", "actif", "fusionne_dans_id"]

# Niveaux de rapprochement, du plus au moins probant. L'ordre sert au tri.
NIVEAUX = ["certain", "probable", "possible"]


def normaliser(valeur) -> str:
    """Forme comparable d'un libellé : accents retirés, casse abaissée,
    séparateurs internes supprimés.

    Les séparateurs (espace, trait d'union, apostrophe, point) sont retirés et
    non pas remplacés par un espace, afin que « Le Fèvre » et « Lefèvre »
    produisent la même clé. C'est cette même clé qui est comparée côté base,
    d'où la symétrie du contrôle.
    """
    if valeur is None:
        return ""
    s = unicodedata.normalize("NFD", str(valeur))
    # Catégorie Mn = marque diacritique : on la supprime après décomposition.
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.lower()
    s = re.sub(r"[\s\-_'’`.]+", "", s)
    return s


def _sql_cle(colonne: str) -> str:
    """Expression SQL produisant la même clé que `normaliser()` côté base.

    La collation `utf8mb4_general_ci` ignore la casse et les accents latins ;
    le CONVERT évite l'erreur « illegal mix of collations » si la colonne est
    restée dans un jeu de caractères plus ancien. Les séparateurs sont retirés
    par REPLACE, faute de fonction de translittération en MariaDB.
    """
    e = f"CONVERT(COALESCE({colonne},'') USING utf8mb4) COLLATE utf8mb4_general_ci"
    for sep in ("' '", "'-'", "'_'", "''''", "'.'"):
        e = f"REPLACE({e}, {sep}, '')"
    # L'apostrophe typographique n'est pas dans la table de repli de la
    # collation : elle est retirée explicitement.
    return f"REPLACE({e}, '’', '')"


def _to_date(v):
    """Date comparable, que la valeur vienne de la base (date) ou du JSON (texte)."""
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def evaluer(candidat: dict, nom: str, prenom, date_naissance, email) -> tuple:
    """Qualifie un compte candidat face aux informations saisies.

    Renvoie (niveau, motifs). Le niveau distingue le doublon quasi certain de
    l'homonymie, parce que les deux appellent des gestes différents : fusionner
    dans un cas, créer le compte dans l'autre.
    """
    motifs = []
    niveau = None

    meme_nom = normaliser(candidat.get("nom")) == normaliser(nom) and normaliser(nom) != ""
    meme_prenom = normaliser(candidat.get("prenom")) == normaliser(prenom)
    dn_saisie = _to_date(date_naissance)
    dn_candidat = _to_date(candidat.get("date_naissance"))

    if email and normaliser(candidat.get("email")) == normaliser(email):
        niveau = "certain"
        motifs.append("Adresse électronique identique")

    if meme_nom and meme_prenom:
        if dn_saisie and dn_candidat and dn_saisie == dn_candidat:
            niveau = "certain"
            motifs.append("Nom, prénom et date de naissance identiques")
        elif dn_saisie and dn_candidat and dn_saisie != dn_candidat:
            # Deux dates de naissance renseignées et différentes : très
            # probablement deux personnes distinctes qui portent le même nom.
            niveau = niveau or "possible"
            motifs.append("Homonyme — date de naissance différente")
        else:
            # Date de naissance absente d'un côté : impossible de trancher,
            # l'agent doit regarder.
            niveau = niveau or "probable"
            motifs.append("Nom et prénom identiques, date de naissance non renseignée")
    elif meme_nom and not motifs:
        niveau = "possible"
        motifs.append("Nom identique")

    return niveau, motifs


def rapprocher(conn, nom, prenom=None, date_naissance=None, email=None,
               exclure_id=None, limite: int = 20) -> dict:
    """Cherche les comptes lecteurs proches des informations saisies.

    La pré-sélection est faite en base (clé de nom ou adresse électronique),
    puis chaque candidat est qualifié en Python : la base sert à réduire le
    volume, la règle métier reste lisible et testable ici.
    """
    nom = (nom or "").strip()
    prenom = (prenom or "").strip() if prenom else ""
    email = (email or "").strip() if email else ""
    if not nom and not email:
        return {"total": 0, "items": [], "certain": False, "limite": limite}

    cle_nom = normaliser(nom)
    cle_email = normaliser(email)

    conditions, vals = [], []
    if cle_nom:
        conditions.append(f"{_sql_cle('nom')} = %s")
        vals.append(cle_nom)
    if cle_email:
        conditions.append(f"{_sql_cle('email')} = %s")
        vals.append(cle_email)

    where = "(" + " OR ".join(conditions) + ")"
    if exclure_id:
        # Sur une modification de fiche, le compte modifié n'est pas son doublon.
        where += " AND id <> %s"
        vals.append(exclure_id)
    # Un compte déjà absorbé par une fusion n'a plus à être proposé.
    where += " AND fusionne_dans_id IS NULL"

    # Le tri est fait en base et non après coup : sur un nom très porté, la
    # limite couperait sinon la liste avant que le vrai doublon n'apparaisse.
    # Les comptes qui partagent l'adresse électronique, puis le prénom, puis la
    # date de naissance remontent donc en tête.
    tri, tri_vals = [], []
    if cle_email:
        tri.append(f"CASE WHEN {_sql_cle('email')} = %s THEN 0 ELSE 1 END")
        tri_vals.append(cle_email)
    if normaliser(prenom):
        tri.append(f"CASE WHEN {_sql_cle('prenom')} = %s THEN 0 ELSE 1 END")
        tri_vals.append(normaliser(prenom))
    if _to_date(date_naissance):
        tri.append("CASE WHEN date_naissance = %s THEN 0 ELSE 1 END")
        tri_vals.append(_to_date(date_naissance))
    tri += ["actif DESC", "nom", "prenom"]

    cur = conn.cursor()
    cur.execute(
        f"SELECT {','.join(COLS_CANDIDAT)} FROM usagers WHERE {where} "
        f"ORDER BY {', '.join(tri)} LIMIT %s",
        vals + tri_vals + [max(1, limite) + 1],
    )
    lignes = cur.fetchall()
    cur.close()

    # On demande une ligne de plus que la limite pour savoir honnêtement si la
    # liste est tronquée, sans faire un second COUNT.
    tronque = len(lignes) > limite
    lignes = lignes[:limite]

    items = []
    for ligne in lignes:
        c = dict(zip(COLS_CANDIDAT, ligne))
        for k, v in c.items():
            if isinstance(v, (date, datetime)):
                c[k] = v.isoformat()
        niveau, motifs = evaluer(c, nom, prenom, date_naissance, email)
        if not niveau:
            continue
        c["niveau"] = niveau
        c["motifs"] = motifs
        items.append(c)

    items.sort(key=lambda c: (NIVEAUX.index(c["niveau"]), c.get("nom") or ""))
    return {
        "total": len(items),
        "items": items,
        "certain": any(c["niveau"] == "certain" for c in items),
        "tronque": tronque,
        "limite": limite,
    }
