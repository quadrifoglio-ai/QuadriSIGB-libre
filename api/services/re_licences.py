"""Contrats d'abonnement des ressources électroniques : termes et accès simultanés.

Une ressource électronique s'accompagne d'un contrat qui dit deux choses que la
liste de titres ne dit pas : ce qu'on a le droit de faire du texte, et combien de
lecteurs peuvent s'y trouver en même temps. Ces deux informations sont demandées
tous les jours au service de documentation électronique, et jusqu'ici elles
vivaient dans un fichier bureautique posé sur un disque partagé.

Deux entrées alimentent la même table. La saisie, pour la bibliothèque qui tient
son contrat sur une feuille de papier. L'import ONIX-PL, pour celle dont
l'éditeur publie ses termes dans le format d'échange prévu pour cela. Le modèle
est le même dans les deux cas : une licence rattachée au bouquet, et une ligne
par terme.

**La limite d'accès simultanés décrit le contrat, elle ne bride rien.** C'est le
nombre de lecteurs que l'éditeur autorise à consulter la ressource en même temps.
L'application l'affiche et la transmet avec l'accès ; elle ne refuse aucune
connexion en son nom, parce que le décompte réel se fait chez l'éditeur et que
nous ne l'observons pas. Prétendre l'appliquer reviendrait à fermer la porte à un
lecteur que l'éditeur aurait laissé entrer.

**Une seule licence fait foi à un instant donné.** Un abonnement reconduit trois
fois produit trois licences, avec trois périodes. Celle qui s'applique est celle
dont la période couvre le jour même ; à défaut, aucune. Une licence encore à
l'état de projet ne s'applique jamais : elle décrit une négociation en cours.
"""

from __future__ import annotations

import json
from datetime import date

from services import onixpl

SECTIONS = {
    "usage": "Usages autorisés",
    "fourniture": "Conditions de fourniture",
    "acces_perenne": "Accès après la fin du contrat",
    "paiement": "Conditions financières",
    "general": "Clauses générales",
}

STATUTS_TERME = {
    "permis": "Permis",
    "interdit": "Interdit",
    "sans_objet": "Sans objet",
    "silence": "Le contrat est muet",
    "a_verifier": "À vérifier",
}

STATUTS_LICENCE = ("projet", "en_vigueur", "echue")

# Licence qui fait foi pour un bouquet, en SQL : la même règle que
# ``licence_en_vigueur`` ci-dessous, écrite pour être glissée dans les requêtes
# du résolveur. La recopier dans chaque requête serait le moyen le plus sûr de
# les voir diverger.
SQL_ACCES_SIMULTANES = """
    (SELECT l.acces_simultanes FROM re_licences l
      WHERE l.bouquet_id = b.id AND l.statut <> 'projet'
        AND (l.date_debut IS NULL OR l.date_debut <= CURDATE())
        AND (l.date_fin   IS NULL OR l.date_fin   >= CURDATE())
      ORDER BY (l.date_debut IS NULL), l.date_debut DESC, l.id DESC LIMIT 1)
"""


# ── Décisions, sans base ──────────────────────────────────────────────────────

def licence_en_vigueur(licences: list, aujourdhui: date | None = None):
    """Licence qui s'applique aujourd'hui parmi celles d'un bouquet, ou None.

    Une licence à l'état de projet ne compte pas. Parmi celles dont la période
    couvre le jour, la plus récemment entrée en vigueur l'emporte : c'est celle
    que la reconduction vient de signer.
    """
    jour = aujourdhui or date.today()
    candidates = []
    for licence in licences or []:
        if (licence.get("statut") or "en_vigueur") == "projet":
            continue
        debut, fin = _jour(licence.get("date_debut")), _jour(licence.get("date_fin"))
        if debut and debut > jour:
            continue
        if fin and fin < jour:
            continue
        candidates.append(licence)
    if not candidates:
        return None
    return sorted(candidates,
                  key=lambda l: (_jour(l.get("date_debut")) or date.min,
                                 l.get("id") or 0))[-1]


def _jour(valeur):
    if not valeur:
        return None
    if isinstance(valeur, date):
        return valeur
    texte = str(valeur)[:10]
    try:
        return date(int(texte[0:4]), int(texte[5:7]), int(texte[8:10]))
    except (ValueError, IndexError):
        return None


def libelle_acces_simultanes(nombre) -> str | None:
    """Phrase affichée pour la limite d'accès simultanés du contrat.

    Rend None quand le contrat ne dit rien : une phrase qui annoncerait
    « non précisé » à chaque accès encombrerait l'écran du lecteur sans lui
    apprendre quoi que ce soit.
    """
    if nombre is None:
        return None
    nombre = int(nombre)
    if nombre <= 0:
        return "Accès simultanés illimités par le contrat"
    if nombre == 1:
        return "1 accès simultané autorisé par le contrat"
    return f"{nombre} accès simultanés autorisés par le contrat"


def resume(licence: dict, termes: list) -> str:
    """Phrase de tête d'une licence : ce qu'elle autorise en un coup d'œil."""
    permis = sum(1 for t in termes if t.get("statut") == "permis")
    interdits = sum(1 for t in termes if t.get("statut") == "interdit")
    a_verifier = sum(1 for t in termes
                     if t.get("statut") in ("a_verifier", "silence"))
    morceaux = [f"{len(termes)} terme{'s' if len(termes) > 1 else ''}",
                f"{permis} permis", f"{interdits} interdit{'s' if interdits > 1 else ''}"]
    if a_verifier:
        morceaux.append(f"{a_verifier} à vérifier")
    limite = libelle_acces_simultanes(licence.get("acces_simultanes"))
    if limite:
        morceaux.append(limite.lower())
    return " · ".join(morceaux)


# ── Lectures ──────────────────────────────────────────────────────────────────

_COLONNES = ("id", "bouquet_id", "nom", "reference", "statut", "date_debut",
             "date_fin", "acces_simultanes", "acces_simultanes_origine", "origine",
             "fichier", "importe_le", "notes", "created_at", "updated_at")


def _propre(ligne: dict) -> dict:
    for cle in ("date_debut", "date_fin", "importe_le", "created_at", "updated_at"):
        if ligne.get(cle) is not None:
            ligne[cle] = str(ligne[cle])
    if ligne.get("acces_simultanes") is not None:
        ligne["acces_simultanes"] = int(ligne["acces_simultanes"])
    ligne["acces_simultanes_libelle"] = libelle_acces_simultanes(
        ligne.get("acces_simultanes"))
    return ligne


def lister(conn, bouquet_id: int) -> list:
    """Licences d'un bouquet, la plus récente d'abord, avec leur nombre de termes."""
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT {', '.join('l.' + c for c in _COLONNES)},
                           (SELECT COUNT(*) FROM re_licence_termes t
                             WHERE t.licence_id = l.id) AS nb_termes
                    FROM re_licences l WHERE l.bouquet_id = %s
                    ORDER BY (l.date_debut IS NULL), l.date_debut DESC, l.id DESC""",
                (bouquet_id,))
    lignes = [_propre(r) for r in cur.fetchall()]
    cur.close()
    en_vigueur = licence_en_vigueur(lignes)
    for ligne in lignes:
        ligne["en_vigueur"] = bool(en_vigueur and ligne["id"] == en_vigueur["id"])
        ligne["nb_termes"] = int(ligne.get("nb_termes") or 0)
    return lignes


def fiche(conn, licence_id: int) -> dict | None:
    """Licence complète : sa description, ses termes, le rapport du dernier import."""
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT {', '.join(_COLONNES)}, rapport FROM re_licences WHERE id = %s",
                (licence_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        return None
    rapport = ligne.pop("rapport", None)
    if isinstance(rapport, (str, bytes)):
        try:
            rapport = json.loads(rapport)
        except (ValueError, TypeError):
            rapport = None
    cur.execute("""SELECT id, section, usage_code, usage_libelle, reconnu, statut,
                          statut_code, statut_libelle, utilisateur, condition_texte,
                          quantite_type, quantite_valeur, position
                   FROM re_licence_termes WHERE licence_id = %s
                   ORDER BY section, position, id""", (licence_id,))
    termes = cur.fetchall()
    cur.close()
    for terme in termes:
        terme["reconnu"] = bool(terme.get("reconnu"))
        terme["section_libelle"] = SECTIONS.get(terme["section"], terme["section"])
        terme["statut_affiche"] = (terme.get("statut_libelle")
                                   or STATUTS_TERME.get(terme["statut"], terme["statut"]))
    licence = _propre(ligne)
    return {**licence, "termes": termes, "rapport": rapport,
            "resume": resume(licence, termes)}


def acces_simultanes_du_bouquet(conn, bouquet_id: int):
    """Limite d'accès simultanés qui s'applique aujourd'hui à ce bouquet, ou None."""
    en_vigueur = licence_en_vigueur(lister(conn, bouquet_id))
    return en_vigueur.get("acces_simultanes") if en_vigueur else None


# ── Écritures ─────────────────────────────────────────────────────────────────

def creer(conn, bouquet_id: int, donnees: dict) -> int:
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO re_licences
             (bouquet_id, nom, reference, statut, date_debut, date_fin,
              acces_simultanes, acces_simultanes_origine, origine, notes)
           VALUES (%s,%s,%s,%s,%s,%s,%s,'saisie','saisie',%s)""",
        (bouquet_id, (donnees.get("nom") or "Licence")[:300],
         (donnees.get("reference") or "")[:200],
         donnees.get("statut") or "en_vigueur",
         donnees.get("date_debut") or None, donnees.get("date_fin") or None,
         donnees.get("acces_simultanes"), donnees.get("notes")))
    conn.commit()
    identifiant = cur.lastrowid
    cur.close()
    return identifiant


def modifier(conn, licence_id: int, donnees: dict) -> bool:
    """Met à jour une licence. Une valeur absente de la demande n'est pas touchée.

    Le nombre d'accès simultanés modifié à la main passe en origine « saisie » :
    un prochain import ONIX-PL ne doit pas écraser sans le dire une correction
    faite après lecture du contrat signé.
    """
    champs, valeurs = [], []
    for cle, taille in (("nom", 300), ("reference", 200), ("notes", None)):
        if cle in donnees:
            valeur = donnees[cle] or ""
            champs.append(f"{cle} = %s")
            valeurs.append(valeur[:taille] if taille else valeur)
    if donnees.get("statut") in STATUTS_LICENCE:
        champs.append("statut = %s")
        valeurs.append(donnees["statut"])
    for cle in ("date_debut", "date_fin"):
        if cle in donnees:
            champs.append(f"{cle} = %s")
            valeurs.append(donnees[cle] or None)
    if "acces_simultanes" in donnees:
        champs.append("acces_simultanes = %s")
        valeurs.append(donnees["acces_simultanes"])
        champs.append("acces_simultanes_origine = 'saisie'")
    if not champs:
        return False
    cur = conn.cursor()
    cur.execute(f"UPDATE re_licences SET {', '.join(champs)} WHERE id = %s",
                valeurs + [licence_id])
    conn.commit()
    touchees = cur.rowcount
    cur.close()
    return touchees > 0


def supprimer(conn, licence_id: int) -> bool:
    cur = conn.cursor()
    cur.execute("DELETE FROM re_licences WHERE id = %s", (licence_id,))
    conn.commit()
    touchees = cur.rowcount
    cur.close()
    return touchees > 0


def importer_onixpl(conn, bouquet_id: int, contenu, *, nom_fichier: str = "",
                    licence_id: int | None = None) -> dict:
    """Range les termes d'un fichier ONIX-PL dans une licence du bouquet.

    Les termes viennent du fichier et sont remplacés à chaque import, comme les
    titres d'un bouquet le sont par le fichier du fournisseur : garder les
    anciens à côté des nouveaux produirait un contrat qui dit une chose et son
    contraire.

    Ce que la bibliothèque a saisi à la main survit. Un nombre d'accès simultanés
    corrigé après lecture du contrat signé n'est pas écrasé par le fichier, et le
    rapport dit que le fichier proposait une autre valeur.

    Lève ValueError quand le fichier n'est pas lisible : le message porte la
    raison, et l'écran l'affiche tel quel.
    """
    lecture = onixpl.lire(contenu, nom_fichier=nom_fichier)
    if not lecture["lisible"]:
        raise ValueError(lecture["message"])

    lu = lecture["licence"]
    rapport = dict(lecture["rapport"])
    alertes = list(rapport.get("alertes") or [])

    cur = conn.cursor(dictionary=True)
    existante = None
    if licence_id:
        cur.execute("SELECT * FROM re_licences WHERE id = %s AND bouquet_id = %s",
                    (licence_id, bouquet_id))
        existante = cur.fetchone()
        if not existante:
            cur.close()
            raise ValueError("Licence introuvable pour ce bouquet.")
    cur.close()

    limite = lu.get("acces_simultanes")
    origine_limite = "onixpl"
    saisie = (int(existante["acces_simultanes"])
              if existante and existante.get("acces_simultanes_origine") == "saisie"
              and existante.get("acces_simultanes") is not None else None)
    if saisie is not None and (limite is None or int(limite) != saisie):
        # La valeur saisie a été relevée sur le contrat signé, qui fait foi. Le
        # rapport dit ce que le fichier proposait, faute de quoi l'écart entre
        # les deux resterait invisible.
        alertes.append({
            "message": (f"le fichier annonce {limite} accès simultanés, la valeur "
                        f"saisie ({saisie}) est conservée") if limite is not None else
                       (f"le fichier ne dit rien des accès simultanés, la valeur "
                        f"saisie ({saisie}) est conservée"),
            "occurrences": 1})
        limite, origine_limite = saisie, "saisie"
    elif saisie is not None:
        origine_limite = "saisie"
    rapport["alertes"] = alertes

    nom = (lu.get("nom") or existante and existante.get("nom")
           or nom_fichier or "Licence importée")[:300]
    cur = conn.cursor()
    if existante:
        cur.execute(
            """UPDATE re_licences SET nom = %s, reference = %s, date_debut = %s,
                   date_fin = %s, acces_simultanes = %s, acces_simultanes_origine = %s,
                   origine = 'onixpl', fichier = %s, importe_le = NOW(), rapport = %s
               WHERE id = %s""",
            (nom, (lu.get("reference") or existante.get("reference") or "")[:200],
             lu.get("date_debut") or existante.get("date_debut") or None,
             lu.get("date_fin") or existante.get("date_fin") or None,
             limite, origine_limite, nom_fichier[:300],
             json.dumps(rapport, ensure_ascii=False), existante["id"]))
        identifiant = existante["id"]
        cur.execute("DELETE FROM re_licence_termes WHERE licence_id = %s", (identifiant,))
    else:
        cur.execute(
            """INSERT INTO re_licences
                 (bouquet_id, nom, reference, statut, date_debut, date_fin,
                  acces_simultanes, acces_simultanes_origine, origine, fichier,
                  importe_le, rapport)
               VALUES (%s,%s,%s,'en_vigueur',%s,%s,%s,%s,'onixpl',%s,NOW(),%s)""",
            (bouquet_id, nom, (lu.get("reference") or "")[:200],
             lu.get("date_debut") or None, lu.get("date_fin") or None,
             limite, origine_limite, nom_fichier[:300],
             json.dumps(rapport, ensure_ascii=False)))
        identifiant = cur.lastrowid

    cur.executemany(
        """INSERT INTO re_licence_termes
             (licence_id, section, usage_code, usage_libelle, reconnu, statut,
              statut_code, statut_libelle, utilisateur, condition_texte,
              quantite_type, quantite_valeur, position)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        [(identifiant, t["section"], t["usage_code"][:120], t["usage_libelle"][:200],
          1 if t["reconnu"] else 0, t["statut"], t["statut_code"][:60],
          t["statut_libelle"][:120], t["utilisateur"][:200], t["condition_texte"],
          t["quantite_type"][:120], t["quantite_valeur"][:60], t["position"])
         for t in lecture["termes"]])
    conn.commit()
    cur.close()

    return {"licence_id": identifiant, "bouquet_id": bouquet_id,
            "acces_simultanes": limite,
            "acces_simultanes_libelle": libelle_acces_simultanes(limite),
            "termes": len(lecture["termes"]), "rapport": rapport,
            "message": _message_import(len(lecture["termes"]), rapport, limite)}


def _message_import(nb_termes: int, rapport: dict, limite) -> str:
    """Compte rendu d'import, écrit pour être lu par un bibliothécaire."""
    phrases = [f"{nb_termes} terme{'s' if nb_termes > 1 else ''} de licence "
               f"enregistré{'s' if nb_termes > 1 else ''}"]
    non_reconnus = int(rapport.get("non_reconnus") or 0)
    if non_reconnus:
        phrases.append(f"{non_reconnus} usage{'s' if non_reconnus > 1 else ''} hors "
                       f"vocabulaire, conservé{'s' if non_reconnus > 1 else ''} sous "
                       f"le libellé du fichier")
    rejets = len(rapport.get("rejets") or [])
    if rejets:
        phrases.append(f"{rejets} clause{'s' if rejets > 1 else ''} sans type "
                       f"d'usage, écartée{'s' if rejets > 1 else ''}")
    libelle = libelle_acces_simultanes(limite)
    if libelle:
        phrases.append(libelle.lower())
    return ", ".join(phrases) + "."
