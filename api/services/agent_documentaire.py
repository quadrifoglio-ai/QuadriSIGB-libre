"""Agent conversationnel de la bibliothèque : répondre en citant, ou s'abstenir.

Un lecteur qui pose une question en langage courant attend une réponse, non une
liste de résultats. L'agent décrit ici lit la question, décide où chercher,
rassemble des extraits, et compose une réponse fondée sur ces seuls extraits.

**Aucune réponse n'est produite sans source.** Lorsque la recherche ne rapporte
rien d'exploitable, l'agent le dit et propose une reformulation ou le service
compétent. Une réponse inventée sur un catalogue est pire qu'une absence de
réponse, parce qu'un lecteur qui se déplace pour un ouvrage qui n'existe pas ne
revient pas.

**Les sources sont citées et cliquables.** Chaque affirmation renvoie à la notice
ou à la page dont elle provient, de sorte que le lecteur vérifie sans nous croire
sur parole.

**Le modèle de langue est facultatif.** Quand l'établissement en met un à
disposition, il sert à rédiger la réponse à partir des extraits retrouvés, sans
jamais y ajouter de connaissance propre. Quand il n'y en a pas, l'agent compose
une réponse structurée à partir des mêmes extraits : la fonction reste utile, elle
est seulement moins fluide. Cette conception évite qu'une panne de modèle prive le
lecteur du service.
"""

from __future__ import annotations

import re
import unicodedata

LANGUES = ("fr", "en")

# Intentions reconnues, avec les indices qui les révèlent. La liste est courte à
# dessein : mieux vaut trois intentions sûres qu'une douzaine approximatives.
INTENTIONS = {
    "document": ("livre", "ouvrage", "document", "manuel", "roman", "titre", "auteur",
                 "book", "author", "title"),
    "article": ("article", "revue", "publication", "doi", "journal", "paper", "étude"),
    "ressource": ("base de données", "ressource en ligne", "abonnement", "accès en ligne",
                  "database", "e-book", "livre numérique"),
    "pratique": ("horaire", "ouvert", "ouverture", "adresse", "inscription", "emprunter",
                 "prêt", "carte", "opening", "hours", "borrow"),
    "aide": ("comment", "aide", "help", "je ne trouve", "problème"),
}

MOTS_VIDES = {"le", "la", "les", "un", "une", "des", "de", "du", "et", "ou", "a", "à",
              "je", "vous", "sur", "pour", "avec", "dans", "est", "sont", "quel",
              "quelle", "quels", "quelles", "cherche", "trouver", "voudrais", "the",
              "of", "and", "for", "in", "on", "is", "are", "i", "want", "find"}


def _sans_accent(valeur: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", valeur or "")
                   if not unicodedata.combining(c))


def langue_de(question: str) -> str:
    """Langue de la question, entre les deux que l'agent parle.

    La détection reste sommaire et le revendique : elle compte des mots
    grammaticaux propres à chaque langue. Une erreur de détection ne dégrade que
    la langue de la réponse, jamais son exactitude.
    """
    mots = set(re.findall(r"[a-zà-ÿ']+", (question or "").lower()))
    indices_fr = {"le", "la", "les", "des", "je", "vous", "où", "quel", "est-ce",
                  "livre", "bibliothèque", "horaires"}
    indices_en = {"the", "a", "do", "you", "where", "which", "is", "book", "library",
                  "opening"}
    return "en" if len(mots & indices_en) > len(mots & indices_fr) else "fr"


def intention(question: str) -> str:
    """Où chercher, à partir de ce que la question laisse voir.

    À défaut d'indice, la recherche porte sur le catalogue, qui est ce qu'un
    lecteur interroge le plus souvent.
    """
    texte = _sans_accent((question or "").lower())
    scores = {}
    for cle, indices in INTENTIONS.items():
        scores[cle] = sum(1 for i in indices if _sans_accent(i) in texte)
    meilleure = max(scores, key=lambda c: scores[c])
    return meilleure if scores[meilleure] else "document"


def termes(question: str) -> str:
    """Termes de recherche extraits de la question, mots grammaticaux retirés.

    Interroger un moteur avec la question entière dilue le poids des mots qui
    portent le sens ; les retirer améliore sensiblement le rappel.
    """
    mots = re.findall(r"[\wà-ÿ'-]+", (question or "").lower())
    retenus = [m for m in mots if m not in MOTS_VIDES and len(m) > 2]
    return " ".join(retenus) or (question or "").strip()


def _extrait(valeur: str, longueur: int = 240) -> str:
    texte = re.sub(r"\s+", " ", str(valeur or "")).strip()
    return texte if len(texte) <= longueur else texte[:longueur].rsplit(" ", 1)[0] + "…"


def composer_reponse(question: str, sources: list, *, langue: str = "fr") -> dict:
    """Compose une réponse à partir des seules sources retrouvées.

    C'est la voie employée lorsque aucun modèle de langue n'est configuré, et
    c'est aussi le repli lorsque le modèle ne répond pas. La réponse énumère ce
    qui a été trouvé, dans l'ordre du moteur, en citant chaque source.
    """
    if not sources:
        return {"reponse": _sans_source(langue), "sources": [], "abstention": True}

    debut = ("Voici ce que le catalogue de la bibliothèque contient sur votre question."
             if langue == "fr" else
             "Here is what the library catalogue holds on your question.")
    lignes = [debut, ""]
    for rang, source in enumerate(sources[:5], start=1):
        titre = source.get("titre") or source.get("nom") or "Sans titre"
        details = " · ".join(str(v) for v in (source.get("auteur"), source.get("annee"),
                                              source.get("revue")) if v)
        lignes.append(f"{rang}. {titre}" + (f" — {details}" if details else ""))
        if source.get("extrait"):
            lignes.append(f"   {_extrait(source['extrait'])}")
        if source.get("disponibilite"):
            lignes.append(f"   {source['disponibilite']}")
    lignes.append("")
    lignes.append("Chaque référence renvoie à sa notice complète."
                  if langue == "fr" else "Each reference links to its full record.")
    return {"reponse": "\n".join(lignes), "sources": sources[:5], "abstention": False}


def _sans_source(langue: str) -> str:
    if langue == "en":
        return ("I could not find anything in the library's collections that answers this "
                "question. You may rephrase it with other words, ask for a document "
                "through interlibrary loan, or suggest a purchase.")
    return ("Je n'ai rien trouvé dans les collections de la bibliothèque qui réponde à "
            "cette question. Vous pouvez la reformuler avec d'autres mots, demander le "
            "document par le prêt entre bibliothèques, ou proposer un achat.")


def invite_du_modele(question: str, sources: list, *, langue: str = "fr") -> str:
    """Consigne transmise au modèle de langue, lorsqu'il y en a un.

    Elle est stricte sur un point : le modèle rédige à partir des extraits fournis
    et n'ajoute rien. Un modèle qui complète de lui-même produit des références
    plausibles et fausses, défaut connu et rédhibitoire sur un catalogue.
    """
    extraits = "\n".join(
        f"[{i}] {s.get('titre') or ''} · {s.get('auteur') or ''} · {s.get('annee') or ''}\n"
        f"    {_extrait(s.get('extrait') or s.get('resume') or '', 400)}"
        for i, s in enumerate(sources[:6], start=1))
    consigne_fr = (
        "Tu es l'assistant d'une bibliothèque universitaire. Réponds à la question en "
        "t'appuyant EXCLUSIVEMENT sur les extraits numérotés ci-dessous. Cite le numéro "
        "de chaque extrait employé, sous la forme [1]. Si les extraits ne permettent pas "
        "de répondre, dis-le et propose de reformuler ou de passer par le prêt entre "
        "bibliothèques. N'ajoute aucune référence qui ne figure pas dans les extraits.")
    consigne_en = (
        "You are the assistant of a university library. Answer using ONLY the numbered "
        "excerpts below. Cite the number of each excerpt used, as [1]. If the excerpts "
        "do not allow an answer, say so and suggest rephrasing or using interlibrary "
        "loan. Never add a reference that is not in the excerpts.")
    consigne = consigne_en if langue == "en" else consigne_fr
    return f"{consigne}\n\nQuestion : {question}\n\nExtraits :\n{extraits}\n"


def reponse_du_modele_valide(reponse: str, sources: list) -> bool:
    """Vérifie qu'une réponse rédigée par un modèle cite bien les extraits fournis.

    Une réponse sans aucune citation a toutes les chances d'avoir été composée de
    mémoire par le modèle plutôt qu'à partir des extraits, et elle est écartée au
    profit de la réponse structurée. Le contrôle est grossier et suffisant.
    """
    if not reponse or not reponse.strip():
        return False
    citations = {int(n) for n in re.findall(r"\[(\d+)\]", reponse)}
    if not citations:
        return False
    return all(1 <= n <= max(1, len(sources)) for n in citations)
