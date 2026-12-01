"""Du bouquet à la ligne de commande : ce que la base de connaissance engage.

La base de connaissance décrit ce que la bibliothèque donne à lire ; le module
des acquisitions décrit ce qu'elle dépense. Les deux se rejoignent au moment du
renouvellement d'un abonnement électronique, et jusqu'ici il fallait ressaisir à
la main, dans la commande, ce que la fiche du bouquet portait déjà : le
fournisseur, l'intitulé, le coût annuel, l'exercice. Une ressaisie est une source
d'écarts, et un écart entre la description et l'engagement se paie à la clôture.

Trois choix méritent d'être expliqués.

**L'objet commandé est le bouquet lui-même.** La notice d'acquisition créée porte
donc l'identifiant du bouquet, et une seule notice existe par bouquet : un
abonnement reconduit cinq années de suite produit cinq lignes de commande, pas
cinq descriptions concurrentes du même produit. L'exercice, lui, vit sur la
ligne, parce que c'est l'engagement qui est daté et non la ressource.

**Le rattachement se lit dans les deux sens.** Depuis la commande, la ligne
nomme le bouquet qu'elle finance et y conduit ; depuis la fiche du bouquet, la
liste de ses lignes de commande dit qui l'a payé, sur quel exercice et pour quel
montant. Aucune des deux vues n'est reconstituée par rapprochement de libellés.

**L'engagement emprunte le circuit ordinaire, sans mécanique parallèle.** La
ligne écrite ici est une ligne de commande comme les autres : son montant net est
calculé par la base, et le suivi budgétaire le compte comme engagé dès que le bon
part chez le fournisseur, selon la même règle que pour un livre imprimé. La ligne
de crédit désignée par l'acquéreur ne change pas ce calcul, elle dit seulement sur
quelle enveloppe de l'exercice l'imputation se fait plutôt que de la laisser
déduire des critères.

**Un corpus acquis pour tous ne se commande pas.** Une licence nationale et une
ressource en libre accès n'appellent aucune dépense : leur ouvrir une ligne de
commande reviendrait à fabriquer des pièces comptables pour un engagement qui
n'existe pas, et à fausser autant l'engagé que le réalisé. La fonction refuse ces
deux modes d'acquisition, et dit pourquoi plutôt que de se taire.
"""

from __future__ import annotations

from datetime import date
from typing import Optional

from services.acquisitions import prochain_numero_commande

# Formats de date lisibles par un acquéreur : la ligne de commande part chez un
# fournisseur, et une date au format des bases de données n'y a pas sa place.
_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet",
         "août", "septembre", "octobre", "novembre", "décembre")


class SansDepense(Exception):
    """Le mode d'acquisition du bouquet exclut toute commande."""


# Modes d'acquisition qui ne donnent lieu à aucun engagement, et la phrase que
# l'acquéreur doit lire. Le texte nomme le circuit de remplacement : refuser sans
# dire où aller laisserait la personne devant un mur.
SANS_COMMANDE = {
    "licence_nationale":
        "Ce bouquet est acquis par licence nationale : l'établissement y a droit "
        "sans avoir rien commandé, et lui ouvrir une ligne de commande "
        "fabriquerait une pièce comptable pour une dépense qui n'existe pas. "
        "Ses titres entrent au catalogue par le signalement des corpus, dans les "
        "circuits de l'enseignement supérieur.",
    "libre_acces":
        "Ce bouquet est en libre accès : il n'y a aucune dépense à engager, donc "
        "aucune ligne de commande à ouvrir. Activez-le sur sa fiche pour le rendre "
        "visible aux lecteurs.",
}


# ── Décisions, sans base ──────────────────────────────────────────────────────

def motif_de_refus(bouquet: dict) -> Optional[str]:
    """Phrase expliquant pourquoi ce bouquet ne se commande pas, ou None."""
    return SANS_COMMANDE.get((bouquet or {}).get("acquisition"))


def intitule(bouquet: dict) -> str:
    """Ce que la ligne de commande doit nommer.

    L'intitulé affiché aux lecteurs prime sur celui de la base nationale : c'est
    celui sous lequel la bibliothèque connaît la ressource, et donc celui que le
    fournisseur reconnaîtra sur le bon.
    """
    bouquet = bouquet or {}
    return (bouquet.get("nom_affiche") or bouquet.get("nom") or "").strip() \
        or f"Bouquet {bouquet.get('identifiant') or bouquet.get('id') or ''}".strip()


def _date_lisible(valeur) -> str:
    """Date écrite en toutes lettres, ou chaîne vide si elle ne se lit pas."""
    texte = str(valeur or "")[:10]
    if len(texte) < 10 or texte[4] != "-" or texte[7] != "-":
        return ""
    try:
        an, mois, jour = int(texte[:4]), int(texte[5:7]), int(texte[8:10])
        return f"{jour}{'er' if jour == 1 else ''} {_MOIS[mois - 1]} {an}"
    except (ValueError, IndexError):
        return ""


def periode_abonnement(bouquet: dict) -> str:
    """Période couverte par l'abonnement, telle qu'elle figurera sur la ligne.

    C'est la première chose que le fournisseur vérifie sur un bon de
    reconduction, et la première que l'acquéreur cherche à la clôture pour savoir
    si la dépense relève de l'exercice.
    """
    debut = _date_lisible((bouquet or {}).get("date_debut"))
    fin = _date_lisible((bouquet or {}).get("date_fin"))
    if debut and fin:
        return f"du {debut} au {fin}"
    if debut:
        return f"à partir du {debut}"
    if fin:
        return f"jusqu'au {fin}"
    return "période non précisée"


def libelle_titres_retenus(nombre: Optional[int]) -> str:
    """Ce que la ligne dit du volume commandé.

    Le nombre de titres retenus est ce qui distingue deux bons pour un même
    bouquet : une sélection de quarante titres et une acquisition de la totalité
    ne se négocient pas au même prix, et la ligne doit dire lequel des deux a été
    commandé.
    """
    if nombre is None:
        return "nombre de titres non connu"
    if nombre <= 0:
        return "aucun titre retenu"
    return f"{nombre} titre{'s' if nombre > 1 else ''} retenu{'s' if nombre > 1 else ''}"


def description_de_ligne(bouquet: dict, nb_titres: Optional[int]) -> str:
    """Description portée par la notice d'acquisition du bouquet.

    Elle réunit ce que la fiche sait et que la commande devrait sinon ressaisir :
    l'intitulé, l'identifiant dans la base de connaissance, la période
    d'abonnement et le nombre de titres retenus.
    """
    libelle = intitule(bouquet)
    identifiant = (bouquet or {}).get("identifiant") or ""
    tete = f"Bouquet « {libelle} » de la base de connaissance"
    if identifiant:
        tete += f" ({identifiant})"
    return (f"{tete}. Abonnement {periode_abonnement(bouquet)}, "
            f"{libelle_titres_retenus(nb_titres)}.")


def exercice_par_defaut(bouquet: dict, aujourdhui: Optional[date] = None) -> int:
    """Exercice budgétaire proposé pour l'engagement.

    La date de début de l'abonnement le donne quand elle est renseignée : un
    abonnement qui court à partir de janvier prochain s'engage sur l'exercice
    suivant, et non sur celui du jour où l'on prépare le bon. À défaut, l'année
    en cours.
    """
    debut = (bouquet or {}).get("date_debut")
    if debut:
        texte = str(debut)[:4]
        if texte.isdigit():
            return int(texte)
    return (aujourdhui or date.today()).year


def montant_par_defaut(bouquet: dict) -> Optional[float]:
    """Coût annuel saisi sur la fiche, ou None s'il n'y en a pas.

    Un coût absent n'est pas un coût nul : la ligne est créée quand même, à zéro,
    et le compte rendu dit qu'elle reste à compléter. Refuser la création
    obligerait à repasser par la fiche du bouquet pour une donnée que
    l'acquéreur a souvent sous les yeux, dans le devis du fournisseur.
    """
    cout = (bouquet or {}).get("cout_annuel")
    return None if cout is None else float(cout)


def reference_de_ligne(numero_bon: str, ligne_id: int) -> str:
    """Numéro sous lequel la ligne se retrouve : celui du bon, puis le sien."""
    return f"{numero_bon}/{ligne_id}"


def message_de_creation(reference: str, libelle: str, *, a_completer: bool,
                        montant: float = 0.0, exercice: int = 0,
                        enveloppe: str = "") -> str:
    """Phrase rendue à l'écran, et journalisée telle quelle."""
    imputation = f" sur la ligne de crédit « {enveloppe} »" if enveloppe else ""
    if a_completer:
        return (f"La ligne de commande n° {reference} pour le bouquet "
                f"« {libelle} » a été créée{imputation} et reste à compléter : "
                f"aucun coût annuel n'est saisi sur la fiche du bouquet.")
    return (f"La ligne de commande n° {reference} pour le bouquet « {libelle} » "
            f"a été créée pour {montant:.2f} € au titre de l'exercice "
            f"{exercice}{imputation}.")


def motif_de_refus_enveloppe(enveloppe: Optional[dict], exercice: int) -> Optional[str]:
    """Phrase expliquant pourquoi cette ligne de crédit ne peut pas recevoir
    l'engagement, ou None.

    Deux refus, et un seul principe : l'engagement doit se retrouver là où on
    ira le chercher. Une ligne d'un autre exercice le ferait disparaître de
    l'année engagée ; une ligne qui en porte d'autres le ferait disparaître de
    l'agrégation, l'exécution se calculant sur les lignes terminales.
    """
    if enveloppe is None:
        return "Ligne de crédit introuvable."
    if int(enveloppe.get("annee") or 0) != int(exercice):
        return (f"La ligne de crédit « {enveloppe.get('nom')} » appartient à "
                f"l'exercice {enveloppe.get('annee')}, et l'engagement est demandé "
                f"sur {exercice}. Choisissez une ligne du même exercice.")
    if enveloppe.get("nb_filles"):
        return (f"La ligne de crédit « {enveloppe.get('nom')} » en regroupe "
                f"d'autres : l'exécution se calcule sur les lignes terminales, et "
                f"un engagement porté ici ne serait compté nulle part. Choisissez "
                f"l'une des lignes qu'elle regroupe.")
    return None


# ── Lectures ──────────────────────────────────────────────────────────────────

def lire_bouquet(conn, bouquet_id: int) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT b.*, f.nom AS fournisseur_nom, f.contact AS fournisseur_contact,
                  f.url_administration AS fournisseur_url,
                  f.acq_fournisseur_id AS fournisseur_acquisitions_id
           FROM re_bouquets b
           LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id
           WHERE b.id = %s""", (bouquet_id,))
    bouquet = cur.fetchone()
    cur.close()
    if not bouquet:
        raise ValueError("Bouquet introuvable.")
    return bouquet


def lignes_du_bouquet(conn, bouquet_id: int) -> list:
    """Lignes de commande qui ont financé ce bouquet, la plus récente d'abord.

    C'est le sens « bouquet vers commandes » du rattachement : la fiche dit qui a
    payé, sur quel exercice et pour quel montant, sans qu'on ait à chercher dans
    les bons du fournisseur.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT l.id AS ligne_id, l.commande_id, l.exercice, l.quantite,
                  l.prix_unitaire, l.remise_pct, l.montant_net, l.statut,
                  l.enveloppe_id, e.nom AS enveloppe_nom,
                  c.numero, c.statut AS commande_statut, c.date_commande,
                  c.archivee, f.nom AS fournisseur_nom
           FROM acq_lignes_commande l
           JOIN acq_notices n ON n.id = l.acq_notice_id
           JOIN acq_commandes c ON c.id = l.commande_id
           JOIN acq_fournisseurs f ON f.id = c.fournisseur_id
           LEFT JOIN poldoc_enveloppes e ON e.id = l.enveloppe_id
           WHERE n.re_bouquet_id = %s
           ORDER BY l.exercice DESC, l.id DESC""", (bouquet_id,))
    lignes = cur.fetchall()
    cur.close()
    for l in lignes:
        for cle in ("prix_unitaire", "remise_pct", "montant_net"):
            if l.get(cle) is not None:
                l[cle] = float(l[cle])
        if l.get("date_commande") is not None:
            l["date_commande"] = str(l["date_commande"])
        l["archivee"] = bool(l.get("archivee"))
        l["reference"] = reference_de_ligne(l["numero"], l["ligne_id"])
    return lignes


def _fournisseur_deja_connu(conn, bouquet: dict) -> Optional[dict]:
    """Fournisseur d'acquisition correspondant au fournisseur du bouquet.

    Le rapprochement se fait d'abord sur le lien enregistré, puis sur le nom
    exact. Aucun rapprochement approximatif : deux fournisseurs dont les noms se
    ressemblent ne sont pas le même compte, et une commande adressée au mauvais
    est plus coûteuse à défaire qu'à ne pas faire.
    """
    cur = conn.cursor(dictionary=True)
    lie = bouquet.get("fournisseur_acquisitions_id")
    if lie:
        cur.execute("SELECT id, nom FROM acq_fournisseurs WHERE id = %s AND actif = 1",
                    (lie,))
        trouve = cur.fetchone()
        if trouve:
            cur.close()
            return trouve
    nom = (bouquet.get("fournisseur_nom") or "").strip()
    if nom:
        cur.execute("SELECT id, nom FROM acq_fournisseurs WHERE nom = %s AND actif = 1 "
                    "ORDER BY id LIMIT 1", (nom,))
        trouve = cur.fetchone()
        if trouve:
            cur.close()
            return trouve
    cur.close()
    return None


def fournisseur_acquisitions(conn, bouquet: dict,
                             fournisseur_id: Optional[int] = None) -> dict:
    """Compte fournisseur du module des acquisitions à porter sur le bon.

    Trois cas. L'acquéreur a désigné un compte, et c'est celui-là — la base de
    connaissance nomme parfois un diffuseur là où la facture vient d'un
    groupement, et l'acquéreur doit pouvoir trancher lui-même.
    Sinon le compte déjà rapproché du fournisseur du bouquet. Sinon un compte est
    créé à partir de la fiche fournisseur de la base de connaissance, et le lien
    est enregistré pour que le prochain renouvellement le retrouve.
    """
    cur = conn.cursor(dictionary=True)
    if fournisseur_id:
        cur.execute("SELECT id, nom FROM acq_fournisseurs WHERE id = %s AND actif = 1",
                    (fournisseur_id,))
        choisi = cur.fetchone()
        cur.close()
        if not choisi:
            raise ValueError("Fournisseur d'acquisition introuvable ou désactivé.")
        _memoriser_lien(conn, bouquet, choisi["id"])
        return {**choisi, "cree": False}
    cur.close()

    connu = _fournisseur_deja_connu(conn, bouquet)
    if connu:
        _memoriser_lien(conn, bouquet, connu["id"])
        return {**connu, "cree": False}

    nom = (bouquet.get("fournisseur_nom") or "").strip()
    if not nom:
        raise ValueError(
            "Ce bouquet n'a pas de fournisseur. Renseignez-le sur sa fiche, ou "
            "choisissez le fournisseur d'acquisition à qui adresser le bon.")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO acq_fournisseurs (nom, contact, notes) VALUES (%s, %s, %s)",
        (nom, (bouquet.get("fournisseur_contact") or "")[:255],
         "Compte ouvert depuis la base de connaissance des ressources électroniques."))
    conn.commit()
    nouveau = cur.lastrowid
    cur.close()
    _memoriser_lien(conn, bouquet, nouveau)
    return {"id": nouveau, "nom": nom, "cree": True}


def _memoriser_lien(conn, bouquet: dict, acq_fournisseur_id: int) -> None:
    """Retient quel compte d'acquisition sert pour ce fournisseur de bouquets."""
    if not bouquet.get("fournisseur_id"):
        return
    if bouquet.get("fournisseur_acquisitions_id") == acq_fournisseur_id:
        return
    cur = conn.cursor()
    cur.execute("UPDATE re_fournisseurs SET acq_fournisseur_id = %s WHERE id = %s",
                (acq_fournisseur_id, bouquet["fournisseur_id"]))
    conn.commit()
    cur.close()
    bouquet["fournisseur_acquisitions_id"] = acq_fournisseur_id


def titres_retenus(conn, bouquet_id: int) -> int:
    """Nombre de titres que la bibliothèque a retenus dans ce bouquet.

    C'est ce qui est commandé, et non ce que le fournisseur propose : un bouquet
    acheté au titre ne se paie pas sur son catalogue complet. Les titres retirés
    de la liste du fournisseur sont donc exclus, les titres non sélectionnés
    aussi.
    """
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM re_titres "
                "WHERE bouquet_id = %s AND retire = 0 AND selectionne = 1",
                (bouquet_id,))
    nombre = cur.fetchone()[0]
    cur.close()
    return int(nombre or 0)


def _notice_du_bouquet(conn, bouquet: dict, nb_titres: Optional[int] = None) -> int:
    """Notice d'acquisition décrivant le bouquet, créée une seule fois.

    Elle est mise à jour à chaque reconduction plutôt que dupliquée : l'intitulé,
    le prix affiché, la période d'abonnement et le nombre de titres retenus
    suivent la fiche, et la liste des notices d'acquisition ne se remplit pas
    d'une entrée par exercice pour un même abonnement.
    """
    libelle = intitule(bouquet)
    editeur = (bouquet.get("fournisseur_nom") or "")[:255]
    prix = montant_par_defaut(bouquet)
    description = description_de_ligne(bouquet, nb_titres)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM acq_notices WHERE re_bouquet_id = %s ORDER BY id LIMIT 1",
                (bouquet["id"],))
    existante = cur.fetchone()
    cur.close()

    cur = conn.cursor()
    if existante:
        cur.execute("UPDATE acq_notices SET titre = %s, editeur = %s, prix_public = %s, "
                    "notes = %s WHERE id = %s",
                    (libelle[:500], editeur, prix, description, existante["id"]))
        conn.commit()
        cur.close()
        return existante["id"]
    cur.execute(
        """INSERT INTO acq_notices
             (titre, editeur, prix_public, type_doc, notes, re_bouquet_id)
           VALUES (%s, %s, %s, 'ressource_electronique', %s, %s)""",
        (libelle[:500], editeur, prix, description, bouquet["id"]))
    conn.commit()
    identifiant = cur.lastrowid
    cur.close()
    return identifiant


def lignes_de_credit(conn, exercice: int) -> list:
    """Lignes de crédit sur lesquelles l'engagement peut être imputé.

    Seules les lignes terminales sont proposées. Une ligne qui en regroupe
    d'autres tient son exécution de ses filles, et un engagement porté sur elle
    ne serait compté nulle part : mieux vaut ne pas l'offrir que d'avoir à
    l'expliquer après coup.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT e.id, e.nom, e.annee, e.montant_cible, e.devise
                   FROM poldoc_enveloppes e
                   WHERE e.annee = %s
                     AND NOT EXISTS (SELECT 1 FROM poldoc_enveloppes f
                                      WHERE f.parent_id = e.id)
                   ORDER BY e.nom""", (exercice,))
    lignes = cur.fetchall()
    cur.close()
    for ligne in lignes:
        if ligne.get("montant_cible") is not None:
            ligne["montant_cible"] = float(ligne["montant_cible"])
    return lignes


def _enveloppe(conn, enveloppe_id: int) -> Optional[dict]:
    """Ligne de crédit et le nombre de lignes qu'elle regroupe."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT e.id, e.nom, e.annee, e.devise,
                          (SELECT COUNT(*) FROM poldoc_enveloppes f
                            WHERE f.parent_id = e.id) AS nb_filles
                   FROM poldoc_enveloppes e WHERE e.id = %s""", (enveloppe_id,))
    ligne = cur.fetchone()
    cur.close()
    if ligne:
        ligne["nb_filles"] = int(ligne.get("nb_filles") or 0)
    return ligne


def _bon_de_commande(conn, commande_id: Optional[int], fournisseur: dict,
                     libelle: str, acteur: str) -> dict:
    """Bon sur lequel écrire la ligne : celui qu'on désigne, ou un nouveau.

    Un bon déjà envoyé n'accepte plus de ligne : le fournisseur a reçu une pièce,
    et la compléter après coup produirait deux versions d'un même bon. Un bon
    adressé à un autre fournisseur est refusé pour la même raison de fond, une
    commande n'ayant qu'un destinataire.
    """
    if commande_id:
        cur = conn.cursor(dictionary=True)
        cur.execute("""SELECT c.id, c.numero, c.statut, c.archivee, c.fournisseur_id,
                              f.nom AS fournisseur_nom
                       FROM acq_commandes c
                       JOIN acq_fournisseurs f ON f.id = c.fournisseur_id
                       WHERE c.id = %s""", (commande_id,))
        bon = cur.fetchone()
        cur.close()
        if not bon:
            raise ValueError("Bon de commande introuvable.")
        if bon["statut"] != "brouillon" or bon["archivee"]:
            raise ValueError(
                f"Le bon {bon['numero']} n'est plus en brouillon : une ligne ne "
                f"s'y ajoute plus. Créez un nouveau bon.")
        if bon["fournisseur_id"] != fournisseur["id"]:
            raise ValueError(
                f"Le bon {bon['numero']} est adressé à {bon['fournisseur_nom']} : "
                f"une ressource fournie par {fournisseur['nom']} ne peut pas y "
                f"figurer. Choisissez un autre bon, ou laissez-en créer un.")
        return {"id": bon["id"], "numero": bon["numero"], "cree": False}

    cur = conn.cursor()
    numero = prochain_numero_commande(cur)
    cur.execute(
        """INSERT INTO acq_commandes (fournisseur_id, numero, notes, created_by)
           VALUES (%s, %s, %s, %s)""",
        (fournisseur["id"], numero,
         f"Bon ouvert depuis la base de connaissance pour le bouquet « {libelle} ».",
         acteur[:100]))
    conn.commit()
    identifiant = cur.lastrowid
    cur.close()
    return {"id": identifiant, "numero": numero, "cree": True}


# ── Préparation et création ───────────────────────────────────────────────────

def preparer(conn, bouquet_id: int, exercice: Optional[int] = None) -> dict:
    """Ce qu'il faut savoir avant d'engendrer la ligne, sans rien créer.

    L'écran a besoin de quatre choses : si la commande a lieu d'être, ce que la
    ligne portera par défaut, sur quel bon elle peut aller et sur quelle ligne de
    crédit elle s'imputera. Les bons proposés sont les brouillons du fournisseur
    pressenti, parce qu'un bouquet se joint souvent au bon en cours de
    préparation pour le même éditeur ; les lignes de crédit sont celles de
    l'exercice proposé.
    """
    bouquet = lire_bouquet(conn, bouquet_id)
    refus = motif_de_refus(bouquet)
    connu = None if refus else _fournisseur_deja_connu(conn, bouquet)

    bons = []
    if connu:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """SELECT c.id, c.numero, c.date_commande,
                      (SELECT COUNT(*) FROM acq_lignes_commande l
                        WHERE l.commande_id = c.id) AS nb_lignes
               FROM acq_commandes c
               WHERE c.fournisseur_id = %s AND c.statut = 'brouillon' AND c.archivee = 0
               ORDER BY c.id DESC LIMIT 50""", (connu["id"],))
        bons = cur.fetchall()
        cur.close()
        for b in bons:
            if b.get("date_commande") is not None:
                b["date_commande"] = str(b["date_commande"])

    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom FROM acq_fournisseurs WHERE actif = 1 ORDER BY nom")
    fournisseurs = cur.fetchall()
    cur.close()

    # L'exercice demandé prime sur celui que la fiche laisse deviner : les lignes
    # de crédit proposées doivent être celles de l'année sur laquelle l'acquéreur
    # engage, sans quoi il choisirait dans une liste qui lui sera refusée.
    exercice = int(exercice) if exercice else exercice_par_defaut(bouquet)
    nb_titres = titres_retenus(conn, bouquet_id)
    return {
        "bouquet_id": bouquet_id,
        "intitule": intitule(bouquet),
        "acquisition": bouquet.get("acquisition"),
        "possible": refus is None,
        "motif": refus,
        "fournisseur_nom": bouquet.get("fournisseur_nom"),
        # Compte d'acquisition pressenti. Nul quand aucun ne correspond encore :
        # il sera ouvert à la création, à partir de la fiche fournisseur.
        "fournisseur": connu,
        "fournisseurs": fournisseurs,
        "exercice": exercice,
        "montant": montant_par_defaut(bouquet),
        "periode": periode_abonnement(bouquet),
        "nb_titres_retenus": nb_titres,
        "titres_retenus_libelle": libelle_titres_retenus(nb_titres),
        "description": description_de_ligne(bouquet, nb_titres),
        "lignes_de_credit": lignes_de_credit(conn, exercice),
        "bons_ouverts": bons,
        "lignes": lignes_du_bouquet(conn, bouquet_id),
    }


def engendrer_ligne(conn, bouquet_id: int, *, commande_id: Optional[int] = None,
                    fournisseur_id: Optional[int] = None,
                    exercice: Optional[int] = None,
                    montant: Optional[float] = None,
                    enveloppe_id: Optional[int] = None,
                    remise_pct: float = 0.0, acteur: str = "") -> dict:
    """Ouvre une ligne de commande à partir d'un bouquet.

    Tout ce que la fiche porte est repris : le fournisseur, l'intitulé, le coût
    annuel, la période d'abonnement, le nombre de titres retenus et l'exercice
    déduit de la date de début. L'acquéreur peut redresser chacune de ces
    valeurs, la fiche n'étant pas toujours à jour du devis reçu.

    L'engagement suit le chemin de toutes les autres commandes : la ligne est
    écrite dans `acq_lignes_commande`, son montant net est calculé par la base,
    et le suivi budgétaire le compte comme engagé dès que le bon part chez le
    fournisseur. Rien n'est calculé ici en propre. La ligne de crédit, quand elle
    est désignée, dit seulement sur laquelle des enveloppes de l'exercice
    l'imputation se fait.
    """
    bouquet = lire_bouquet(conn, bouquet_id)
    refus = motif_de_refus(bouquet)
    if refus:
        raise SansDepense(refus)

    libelle = intitule(bouquet)
    an = int(exercice) if exercice else exercice_par_defaut(bouquet)
    enveloppe = None
    if enveloppe_id:
        enveloppe = _enveloppe(conn, int(enveloppe_id))
        motif = motif_de_refus_enveloppe(enveloppe, an)
        if motif:
            raise ValueError(motif)

    fournisseur = fournisseur_acquisitions(conn, bouquet, fournisseur_id)
    bon = _bon_de_commande(conn, commande_id, fournisseur, libelle, acteur)
    nb_titres = titres_retenus(conn, bouquet_id)
    notice_id = _notice_du_bouquet(conn, bouquet, nb_titres)

    prix = montant_par_defaut(bouquet) if montant is None else float(montant)
    a_completer = not prix

    cur = conn.cursor()
    cur.execute(
        """INSERT INTO acq_lignes_commande
             (commande_id, acq_notice_id, quantite, prix_unitaire, remise_pct,
              exercice, enveloppe_id)
           VALUES (%s, %s, 1, %s, %s, %s, %s)""",
        (bon["id"], notice_id, prix or 0, remise_pct or 0, an,
         enveloppe["id"] if enveloppe else None))
    conn.commit()
    ligne_id = cur.lastrowid
    cur.close()

    reference = reference_de_ligne(bon["numero"], ligne_id)
    return {
        "ligne_id": ligne_id,
        "commande_id": bon["id"],
        "numero": bon["numero"],
        "reference": reference,
        "bon_cree": bon["cree"],
        "acq_notice_id": notice_id,
        "fournisseur_id": fournisseur["id"],
        "fournisseur_nom": fournisseur["nom"],
        "fournisseur_cree": fournisseur.get("cree", False),
        "exercice": an,
        "montant": float(prix or 0),
        "periode": periode_abonnement(bouquet),
        "nb_titres_retenus": nb_titres,
        "enveloppe_id": enveloppe["id"] if enveloppe else None,
        "enveloppe_nom": enveloppe["nom"] if enveloppe else None,
        "a_completer": a_completer,
        "message": message_de_creation(reference, libelle, a_completer=a_completer,
                                       montant=float(prix or 0), exercice=an,
                                       enveloppe=enveloppe["nom"] if enveloppe else ""),
    }
