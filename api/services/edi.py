"""Échanges de commande : message normalisé vers les fournisseurs, bon vers la finance.

Une bibliothèque universitaire commande à des libraires qui attendent un message
structuré, et rend compte à un système financier qui attend autre chose. Ce
module produit les deux, et lit les réponses des fournisseurs.

**Le message de commande suit la norme des échanges commerciaux.** Sa structure
est fixe : une enveloppe, un en-tête de message, l'identification des parties, la
devise, puis une ligne par article, et des compteurs de contrôle. Un libraire qui
reçoit un message hors norme le rejette sans le lire ; il n'y a donc pas de place
pour l'à-peu-près.

**Les réponses sont lues avec tolérance, mais sans deviner.** Un code inconnu
n'est pas rangé de force dans une case connue : il est remonté tel quel, avec son
libellé d'origine, pour que l'acquéreur voie ce que le fournisseur a réellement
répondu. Prendre un refus pour un accord coûterait une commande.

**Le bon destiné au système financier n'est pas un message de commande.** Il porte
l'engagement, l'imputation budgétaire et les montants, c'est-à-dire ce dont un
service financier a besoin pour créer sa propre pièce. La création reste
semi-automatique : le système produit la pièce, un agent la valide.
"""

from __future__ import annotations

import re
from datetime import date, datetime

# Séparateurs de la norme. Ils sont fixes, et la chaîne de service qui les
# annonce ouvre tout message.
SEP_DONNEE = "+"
SEP_COMPOSANT = ":"
FIN_SEGMENT = "'"

# Fonctions de message d'une réponse à commande, telles que la norme les code.
# Un code absent de cette table est remonté tel quel plutôt que rangé de force.
FONCTIONS_REPONSE = {
    "29": {"cle": "acceptee", "libelle": "Commande acceptée sans modification"},
    "4": {"cle": "modifiee", "libelle": "Commande acceptée avec modification"},
    "27": {"cle": "rejetee", "libelle": "Commande rejetée"},
    "9": {"cle": "accusee", "libelle": "Accusé de réception"},
}


def _echapper(valeur) -> str:
    """Neutralise les caractères qui structurent le message.

    Un titre contenant une apostrophe fermerait un segment au milieu d'une ligne
    et rendrait le message illisible pour le fournisseur : le caractère de
    libération de la norme est donc posé devant.
    """
    texte = str(valeur or "")
    for caractere in ("?", FIN_SEGMENT, SEP_DONNEE, SEP_COMPOSANT):
        texte = texte.replace(caractere, "?" + caractere)
    return texte


def _segment(*elements) -> str:
    """Assemble un segment : les listes deviennent des composants."""
    morceaux = []
    for element in elements:
        if isinstance(element, (list, tuple)):
            morceaux.append(SEP_COMPOSANT.join(_echapper(e) for e in element))
        else:
            morceaux.append(_echapper(element))
    return SEP_DONNEE.join(morceaux) + FIN_SEGMENT


def _horodatage(moment: datetime | None = None) -> tuple:
    moment = moment or datetime.now()
    return moment.strftime("%y%m%d"), moment.strftime("%H%M")


def message_commande(commande: dict, *, emetteur: str, destinataire: str,
                     reference_echange: str = "1", moment: datetime | None = None) -> str:
    """Compose le message de commande à transmettre au fournisseur.

    La commande est décrite comme l'application la connaît : un numéro, une date,
    une devise et des lignes portant un identifiant de produit, une quantité et un
    prix. Les identifiants des parties sont ceux que le fournisseur a attribués.
    """
    jour, heure = _horodatage(moment)
    lignes = commande.get("lignes") or []
    date_commande = str(commande.get("date") or date.today().isoformat()).replace("-", "")

    segments = [
        _segment("UNB", ["UNOC", "3"], [emetteur, "14"], [destinataire, "14"],
                 [jour, heure], reference_echange),
        _segment("UNH", "1", ["ORDERS", "D", "96A", "UN", "EAN008"]),
        _segment("BGM", ["220", "", "", "Commande"], commande.get("numero", ""), "9"),
        _segment("DTM", ["137", date_commande, "102"]),
    ]
    if commande.get("date_livraison_souhaitee"):
        souhaitee = str(commande["date_livraison_souhaitee"]).replace("-", "")
        segments.append(_segment("DTM", ["2", souhaitee, "102"]))

    segments += [
        _segment("NAD", "BY", [emetteur, "", "9"]),
        _segment("NAD", "SU", [destinataire, "", "9"]),
        _segment("CUX", ["2", commande.get("devise", "EUR"), "9"]),
    ]

    total = 0.0
    for rang, ligne in enumerate(lignes, start=1):
        identifiant = (ligne.get("isbn") or ligne.get("ean") or ligne.get("reference") or "")
        segments.append(_segment("LIN", str(rang), "", [identifiant, "EN"]))
        if ligne.get("reference_fournisseur"):
            segments.append(_segment("PIA", "5", [ligne["reference_fournisseur"], "SA"]))
        if ligne.get("titre"):
            segments.append(_segment("IMD", "F", "", ["", "", "", ligne["titre"][:70]]))
        quantite = int(ligne.get("quantite") or 1)
        segments.append(_segment("QTY", ["21", str(quantite)]))
        if ligne.get("prix_unitaire") is not None:
            prix = float(ligne["prix_unitaire"])
            segments.append(_segment("PRI", ["AAA", f"{prix:.2f}"]))
            total += prix * quantite
        if ligne.get("imputation"):
            segments.append(_segment("RFF", ["ADE", ligne["imputation"]]))

    segments += [
        _segment("UNS", "S"),
        _segment("CNT", ["2", str(len(lignes))]),
        _segment("MOA", ["86", f"{total:.2f}"]),
    ]
    # Le compteur de segments du message compte tout sauf l'enveloppe.
    nb_segments = len(segments) - 1 + 1
    segments.append(_segment("UNT", str(nb_segments), "1"))
    segments.append(_segment("UNZ", "1", reference_echange))
    return "\n".join(segments)


def _decouper(message: str) -> list:
    """Découpe un message en segments, en respectant le caractère de libération."""
    segments, courant, libere = [], [], False
    for caractere in message.replace("\r", "").replace("\n", ""):
        if libere:
            courant.append(caractere)
            libere = False
            continue
        if caractere == "?":
            libere = True
            courant.append(caractere)
            continue
        if caractere == FIN_SEGMENT:
            segments.append("".join(courant).strip())
            courant = []
            continue
        courant.append(caractere)
    if "".join(courant).strip():
        segments.append("".join(courant).strip())
    return [s for s in segments if s]


def _elements(segment: str) -> list:
    """Éléments d'un segment, composants compris, caractère de libération retiré."""
    bruts, courant, libere = [], [], False
    for caractere in segment:
        if libere:
            courant.append(caractere)
            libere = False
            continue
        if caractere == "?":
            libere = True
            continue
        if caractere == SEP_DONNEE:
            bruts.append("".join(courant))
            courant = []
            continue
        courant.append(caractere)
    bruts.append("".join(courant))
    return [b.split(SEP_COMPOSANT) for b in bruts]


def lire_reponse(message: str) -> dict:
    """Lit une réponse de fournisseur : sort acceptée, modifiée, rejetée, et pourquoi.

    Le motif est repris tel que le fournisseur l'écrit. Une réponse dont le code
    est inconnu n'est pas rangée de force : elle sort avec son code brut et le
    statut « à examiner », de sorte qu'un acquéreur la regarde au lieu de la
    croire traitée.
    """
    segments = _decouper(message)
    resultat = {"commande": "", "statut": "a_examiner", "libelle": "",
                "code": "", "motifs": [], "lignes": []}

    ligne_courante = None
    for segment in segments:
        elements = _elements(segment)
        etiquette = elements[0][0] if elements and elements[0] else ""

        if etiquette == "BGM":
            resultat["commande"] = elements[2][0] if len(elements) > 2 else ""
            code = elements[3][0] if len(elements) > 3 else ""
            resultat["code"] = code
            connue = FONCTIONS_REPONSE.get(code)
            if connue:
                resultat["statut"] = connue["cle"]
                resultat["libelle"] = connue["libelle"]
            else:
                resultat["libelle"] = f"Réponse de code {code or 'absent'}, à examiner"

        elif etiquette == "LIN":
            ligne_courante = {"rang": elements[1][0] if len(elements) > 1 else "",
                              "identifiant": elements[3][0] if len(elements) > 3 else "",
                              "quantite": None, "motifs": []}
            resultat["lignes"].append(ligne_courante)

        elif etiquette == "QTY" and ligne_courante is not None:
            valeurs = elements[1] if len(elements) > 1 else []
            if len(valeurs) > 1 and valeurs[1].strip():
                try:
                    ligne_courante["quantite"] = int(float(valeurs[1]))
                except ValueError:
                    pass

        elif etiquette == "FTX":
            texte = " ".join(v for e in elements[4:] for v in e if v).strip()
            if not texte and len(elements) > 3:
                texte = " ".join(v for v in elements[3] if v).strip()
            if texte:
                if ligne_courante is not None:
                    ligne_courante["motifs"].append(texte)
                else:
                    resultat["motifs"].append(texte)

    return resultat


# ── Factures reçues du fournisseur ────────────────────────────────────────────

# Qualificatifs de montant employés par les factures, au sens de la norme.
MONTANTS = {
    "77": "total_ttc", "79": "total_lignes", "125": "total_ht",
    "124": "tva", "128": "a_payer", "131": "remise", "203": "montant_ligne",
}

# Une facture d'avoir se distingue de la facture ordinaire par sa fonction de
# message ; la confondre avec une facture inverserait le sens du montant.
TYPES_FACTURE = {
    "380": {"cle": "facture", "libelle": "Facture", "sens": 1},
    "381": {"cle": "avoir", "libelle": "Avoir", "sens": -1},
    "383": {"cle": "facture_complementaire", "libelle": "Facture complémentaire", "sens": 1},
    "384": {"cle": "facture_rectificative", "libelle": "Facture rectificative", "sens": 1},
}


def lire_facture(message: str) -> dict:
    """Lit une facture reçue du fournisseur et la rapporte à sa commande.

    Le sens du montant est déterminé par le type de document et non par le signe
    des valeurs : un avoir se présente avec des montants positifs, et le prendre
    pour une facture doublerait la dépense au lieu de la réduire.

    Un type inconnu ressort tel quel, avec le statut « à examiner » : nous ne
    rangeons pas de force une pièce comptable dans une catégorie commode.
    """
    segments = _decouper(message)
    resultat = {"numero": "", "type": "a_examiner", "libelle": "", "code": "",
                "sens": 1, "date": "", "commande": "", "devise": "EUR",
                "montants": {}, "lignes": [], "messages": []}

    ligne_courante = None
    for segment in segments:
        elements = _elements(segment)
        etiquette = elements[0][0] if elements and elements[0] else ""

        if etiquette == "BGM":
            code = elements[1][0] if len(elements) > 1 else ""
            resultat["code"] = code
            resultat["numero"] = elements[2][0] if len(elements) > 2 else ""
            connu = TYPES_FACTURE.get(code)
            if connu:
                resultat.update(type=connu["cle"], libelle=connu["libelle"], sens=connu["sens"])
            else:
                resultat["libelle"] = f"Pièce de type {code or 'absent'}, à examiner"

        elif etiquette == "DTM":
            valeurs = elements[1] if len(elements) > 1 else []
            if len(valeurs) > 1 and valeurs[0] == "137":
                resultat["date"] = valeurs[1]

        elif etiquette == "RFF":
            valeurs = elements[1] if len(elements) > 1 else []
            # ON désigne le numéro de commande de l'acheteur.
            if len(valeurs) > 1 and valeurs[0] in ("ON", "CT"):
                resultat["commande"] = valeurs[1]
            elif ligne_courante is not None and len(valeurs) > 1 and valeurs[0] == "ON":
                ligne_courante["commande"] = valeurs[1]

        elif etiquette == "CUX":
            valeurs = elements[1] if len(elements) > 1 else []
            if len(valeurs) > 1:
                resultat["devise"] = valeurs[1]

        elif etiquette == "LIN":
            ligne_courante = {"rang": elements[1][0] if len(elements) > 1 else "",
                              "identifiant": elements[3][0] if len(elements) > 3 else "",
                              "quantite": None, "prix_unitaire": None, "montant": None}
            resultat["lignes"].append(ligne_courante)

        elif etiquette == "QTY" and ligne_courante is not None:
            valeurs = elements[1] if len(elements) > 1 else []
            if len(valeurs) > 1:
                try:
                    ligne_courante["quantite"] = int(float(valeurs[1]))
                except ValueError:
                    pass

        elif etiquette == "PRI" and ligne_courante is not None:
            valeurs = elements[1] if len(elements) > 1 else []
            if len(valeurs) > 1:
                try:
                    ligne_courante["prix_unitaire"] = float(valeurs[1])
                except ValueError:
                    pass

        elif etiquette == "MOA":
            valeurs = elements[1] if len(elements) > 1 else []
            if len(valeurs) > 1:
                try:
                    montant = float(valeurs[1])
                except ValueError:
                    continue
                cle = MONTANTS.get(valeurs[0])
                if ligne_courante is not None and valeurs[0] == "203":
                    ligne_courante["montant"] = montant
                elif cle:
                    resultat["montants"][cle] = montant

        elif etiquette == "FTX":
            texte = " ".join(v for e in elements[4:] for v in e if v).strip()
            if texte:
                resultat["messages"].append(texte)

    return resultat


def rapprocher_facture(facture: dict, commande: dict, *, tolerance: float = 0.01) -> dict:
    """Rapproche une facture de sa commande et dit où sont les écarts.

    Le rapprochement porte sur le total et sur chaque ligne. Un écart n'est pas
    une erreur en soi, une remise de fin d'année ou un frais de port pouvant
    l'expliquer, mais il doit être vu par un agent avant paiement plutôt que
    découvert au moment de la clôture de l'exercice.
    """
    lignes_commande = {str(l.get("isbn") or l.get("ean") or l.get("reference") or ""): l
                       for l in commande.get("lignes") or []}
    attendu = sum(float(l.get("prix_unitaire") or 0) * int(l.get("quantite") or 1)
                  for l in commande.get("lignes") or [])
    facture_ht = facture.get("montants", {}).get(
        "total_ht", facture.get("montants", {}).get("total_lignes", 0.0))

    ecarts = []
    for ligne in facture.get("lignes") or []:
        reference = str(ligne.get("identifiant") or "")
        origine = lignes_commande.get(reference)
        if not origine:
            ecarts.append({"identifiant": reference, "motif": "ligne_hors_commande",
                           "message": "Cette ligne ne figure pas sur la commande."})
            continue
        if ligne.get("quantite") is not None and int(origine.get("quantite") or 1) != ligne["quantite"]:
            ecarts.append({"identifiant": reference, "motif": "quantite",
                           "attendu": int(origine.get("quantite") or 1),
                           "recu": ligne["quantite"]})
        if ligne.get("prix_unitaire") is not None:
            prix = float(origine.get("prix_unitaire") or 0)
            if abs(prix - ligne["prix_unitaire"]) > tolerance:
                ecarts.append({"identifiant": reference, "motif": "prix",
                               "attendu": prix, "recu": ligne["prix_unitaire"]})

    manquantes = [r for r in lignes_commande
                  if r and r not in {str(l.get("identifiant") or "")
                                     for l in facture.get("lignes") or []}]

    return {
        "commande": commande.get("numero", ""),
        "facture": facture.get("numero", ""),
        "sens": facture.get("sens", 1),
        "montant_commande": round(attendu, 2),
        "montant_facture": round(facture_ht * facture.get("sens", 1), 2),
        "ecart_total": round(facture_ht * facture.get("sens", 1) - attendu, 2),
        "ecarts": ecarts,
        "lignes_non_facturees": manquantes,
        "conforme": not ecarts and abs(facture_ht - attendu) <= tolerance,
    }


def bon_pour_le_systeme_financier(commande: dict, *, exercice: int | None = None) -> dict:
    """Pièce destinée au système financier de l'établissement.

    Elle ne remplace pas le message envoyé au libraire : le fournisseur attend une
    commande, le service financier attend un engagement. Les deux partent du même
    enregistrement mais ne portent pas les mêmes informations.

    La création reste semi-automatique : la pièce est produite ici, un agent la
    valide dans son outil. Aucun engagement ne part sans un accord humain.
    """
    lignes = commande.get("lignes") or []
    total_ht = sum(float(l.get("prix_unitaire") or 0) * int(l.get("quantite") or 1)
                   for l in lignes)
    taux = float(commande.get("taux_tva") or 0)

    return {
        "exercice": exercice or int(str(commande.get("date") or date.today().isoformat())[:4]),
        "numero_commande": commande.get("numero", ""),
        "date": str(commande.get("date") or date.today().isoformat()),
        "fournisseur": {
            "code": commande.get("fournisseur_code", ""),
            "nom": commande.get("fournisseur_nom", ""),
            "siret": commande.get("fournisseur_siret", ""),
        },
        "imputation": commande.get("imputation", ""),
        "centre_de_cout": commande.get("centre_de_cout", ""),
        "devise": commande.get("devise", "EUR"),
        "montant_ht": round(total_ht, 2),
        "taux_tva": taux,
        "montant_ttc": round(total_ht * (1 + taux / 100), 2),
        "lignes": [{
            "rang": rang,
            "designation": (l.get("titre") or l.get("reference") or "")[:200],
            "identifiant": l.get("isbn") or l.get("ean") or "",
            "quantite": int(l.get("quantite") or 1),
            "prix_unitaire_ht": round(float(l.get("prix_unitaire") or 0), 2),
            "montant_ht": round(float(l.get("prix_unitaire") or 0) * int(l.get("quantite") or 1), 2),
            "imputation": l.get("imputation") or commande.get("imputation", ""),
        } for rang, l in enumerate(lignes, start=1)],
    }


def bon_en_tableur(bon: dict) -> str:
    """Le même bon au format tableur, pour les services qui l'attendent ainsi."""
    import csv
    import io

    tampon = io.StringIO()
    plume = csv.writer(tampon, delimiter=";")
    plume.writerow(["Exercice", "Commande", "Date", "Fournisseur", "Imputation",
                    "Rang", "Désignation", "Identifiant", "Quantité",
                    "Prix unitaire HT", "Montant HT"])
    for ligne in bon["lignes"]:
        plume.writerow([bon["exercice"], bon["numero_commande"], bon["date"],
                        bon["fournisseur"]["nom"], ligne["imputation"], ligne["rang"],
                        ligne["designation"], ligne["identifiant"], ligne["quantite"],
                        f"{ligne['prix_unitaire_ht']:.2f}", f"{ligne['montant_ht']:.2f}"])
    return tampon.getvalue()


def message_annulation(commande: dict, *, emetteur: str, destinataire: str,
                       motif: str = "", moment: datetime | None = None) -> str:
    """Annulation d'une commande déjà transmise.

    Les annulations partent par le même canal que les commandes : c'est le même
    message, avec la fonction qui dit l'annulation et le motif en clair.
    """
    jour, heure = _horodatage(moment)
    segments = [
        _segment("UNB", ["UNOC", "3"], [emetteur, "14"], [destinataire, "14"],
                 [jour, heure], "1"),
        _segment("UNH", "1", ["ORDERS", "D", "96A", "UN", "EAN008"]),
        _segment("BGM", ["220", "", "", "Annulation"], commande.get("numero", ""), "1"),
        _segment("DTM", ["137", date.today().strftime("%Y%m%d"), "102"]),
        _segment("NAD", "BY", [emetteur, "", "9"]),
        _segment("NAD", "SU", [destinataire, "", "9"]),
    ]
    if motif:
        segments.append(_segment("FTX", "AAI", "", "", motif[:350]))
    segments.append(_segment("UNT", str(len(segments)), "1"))
    segments.append(_segment("UNZ", "1", "1"))
    return "\n".join(segments)


def numero_de_commande(message: str) -> str:
    """Numéro porté par un message, sans en lire le reste."""
    trouve = re.search(r"BGM\+[^+]*\+([^+']+)", message or "")
    return trouve.group(1) if trouve else ""
