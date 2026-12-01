"""Habillage HTML des courriels de notification.

Pourquoi ce fichier existe. Les modèles de notification sont saisis en texte
brut dans l'écran d'administration, et c'est voulu : un bibliothécaire doit
pouvoir corriger une lettre de rappel sans écrire de balise. Le message qui
partait ensuite arrivait tel quel, sans logo, sans nom d'établissement en
en-tête et sans pied de page, ce qui le rend difficile à distinguer d'un
courrier indésirable. L'habillage se fabrique donc ici, au moment de l'envoi,
à partir du même texte : le modèle reste lisible et modifiable, l'apparence est
tenue par le logiciel.

Le repli en texte simple n'est pas une option de repli tardif : le message part
toujours en ``multipart/alternative`` avec la version texte en premier. Un
client de messagerie configuré pour n'afficher que le texte, un lecteur
d'écran ou une passerelle qui refuse le HTML reçoivent le corps d'origine,
inchangé. C'est l'ordre des parties qui le garantit : la norme veut que le
client affiche la dernière version qu'il sait rendre.

Le logo et les couleurs ne sont pas redemandés ici. Ils sont lus dans les
paramètres de personnalisation déjà en place — ceux qui habillent le catalogue
public — pour qu'un changement de charte se fasse en un seul endroit.
"""

import html
import re
import time

# Paramètres lus dans « parametres_globaux ». Aucun n'est propre au courriel
# sauf l'interrupteur : le reste est la charte du catalogue public.
CLES_CHARTE = (
    "nom_bibliotheque",
    "logo_url",
    "couleur_primaire",
    "couleur_accent",
    "footer_html",
    "url_publique",
    "courriel_habillage_html",
)

COULEUR_PAR_DEFAUT = "#1D6A96"

# La charte change rarement et un traitement de relances envoie des centaines de
# messages d'affilée : une lecture par message ferait autant d'allers-retours
# inutiles vers la base. Soixante secondes suffisent pour qu'une modification
# faite dans l'écran d'administration se voie sans redémarrage.
_DUREE_CACHE_S = 60
_cache = {"expire": 0.0, "valeur": None}


def lire_charte(conn) -> dict:
    """Charte d'habillage, telle qu'elle est réglée dans la personnalisation."""
    valeurs = {}
    try:
        cur = conn.cursor()
        marques = ",".join(["%s"] * len(CLES_CHARTE))
        cur.execute(
            f"SELECT cle, valeur FROM parametres_globaux WHERE cle IN ({marques})",
            list(CLES_CHARTE),
        )
        for ligne in cur.fetchall():
            cle, valeur = (ligne["cle"], ligne["valeur"]) if isinstance(ligne, dict) else (ligne[0], ligne[1])
            valeurs[cle] = valeur or ""
        cur.close()
    except Exception:
        # Une charte illisible ne doit jamais empêcher un rappel de partir :
        # on retombe sur le texte simple plutôt que d'échouer l'envoi.
        return {"actif": False}

    actif = (valeurs.get("courriel_habillage_html", "true") or "true").strip().lower() not in ("false", "0", "non")
    couleur = (valeurs.get("couleur_primaire") or "").strip() or COULEUR_PAR_DEFAUT
    return {
        "actif": actif,
        "nom": (valeurs.get("nom_bibliotheque") or "").strip(),
        "logo_url": (valeurs.get("logo_url") or "").strip(),
        "couleur": couleur,
        "couleur_accent": (valeurs.get("couleur_accent") or "").strip() or couleur,
        "footer_html": (valeurs.get("footer_html") or "").strip(),
        "url_publique": (valeurs.get("url_publique") or "").strip(),
    }


def charte_en_cache():
    """Charte encore valide, ou None s'il faut la relire.

    Sert à `notification_service`, qui ouvre sa propre connexion : lui laisser
    interroger le cache d'abord évite une connexion par message pendant un lot
    de relances.
    """
    if _cache["valeur"] is not None and time.monotonic() < _cache["expire"]:
        return _cache["valeur"]
    return None


def charte_courante(conn) -> dict:
    """Charte mise en cache pour la durée d'un lot d'envois."""
    en_cache = charte_en_cache()
    if en_cache is not None:
        return en_cache
    valeur = lire_charte(conn)
    _cache["valeur"] = valeur
    _cache["expire"] = time.monotonic() + _DUREE_CACHE_S
    return valeur


def vider_cache():
    """Force la relecture de la charte — appelé après un enregistrement."""
    _cache["valeur"] = None
    _cache["expire"] = 0.0


_URL = re.compile(r"(https?://[^\s<>\"']+)")


def _lier_urls(fragment_echappe: str) -> str:
    """Rend cliquables les adresses présentes dans le texte du modèle."""
    return _URL.sub(r'<a href="\1" style="color:inherit;">\1</a>', fragment_echappe)


def corps_en_html(texte: str) -> str:
    """Transpose le corps saisi en texte vers un corps HTML équivalent.

    La règle est volontairement pauvre, parce que le modèle est écrit par un
    agent et non par un intégrateur : une ligne vide sépare deux paragraphes,
    une ligne qui commence par un tiret devient un élément de liste, tout le
    reste est du texte échappé. Aucune balise saisie dans le modèle n'est
    interprétée : le texte est échappé avant toute mise en forme, sans quoi un
    modèle mal recopié pourrait injecter du balisage dans le message.
    """
    lignes = (texte or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    morceaux = []
    paragraphe = []
    liste = []

    def fermer_paragraphe():
        if paragraphe:
            contenu = _lier_urls("<br>".join(html.escape(l) for l in paragraphe))
            morceaux.append(
                '<p style="margin:0 0 14px 0;font-size:15px;line-height:1.55;color:#1f2937;">'
                f"{contenu}</p>"
            )
            paragraphe.clear()

    def fermer_liste():
        if liste:
            elements = "".join(
                '<li style="margin:0 0 6px 0;font-size:15px;line-height:1.5;color:#1f2937;">'
                f"{_lier_urls(html.escape(l))}</li>"
                for l in liste
            )
            morceaux.append(
                f'<ul style="margin:0 0 14px 0;padding-left:20px;">{elements}</ul>'
            )
            liste.clear()

    for ligne in lignes:
        nue = ligne.strip()
        if not nue:
            fermer_paragraphe()
            fermer_liste()
            continue
        if nue.startswith(("- ", "• ", "* ")):
            fermer_paragraphe()
            liste.append(nue[2:].strip())
            continue
        fermer_liste()
        paragraphe.append(nue)

    fermer_paragraphe()
    fermer_liste()
    return "".join(morceaux)


def _entete(charte: dict, titre_echappe: str) -> str:
    """En-tête au logo de l'établissement, ou à son nom quand il n'y a pas de logo."""
    if charte.get("logo_url"):
        marque = (
            f'<img src="{html.escape(charte["logo_url"], quote=True)}" '
            f'alt="{html.escape(charte.get("nom") or "Bibliothèque", quote=True)}" '
            'style="max-height:52px;max-width:260px;border:0;display:block;">'
        )
    else:
        marque = (
            '<span style="font-size:19px;font-weight:700;color:#ffffff;">'
            f'{html.escape(charte.get("nom") or "Bibliothèque")}</span>'
        )
    return (
        f'<tr><td style="background:{charte["couleur"]};padding:22px 28px;">'
        f"{marque}"
        f'<div style="margin-top:10px;font-size:13px;color:rgba(255,255,255,.85);">{titre_echappe}</div>'
        "</td></tr>"
    )


def _pied(charte: dict) -> str:
    """Pied de page : identité, lien vers le catalogue, mentions libres."""
    blocs = []
    if charte.get("nom"):
        blocs.append(f'<strong>{html.escape(charte["nom"])}</strong>')
    if charte.get("url_publique"):
        url = html.escape(charte["url_publique"], quote=True)
        blocs.append(
            f'<a href="{url}" style="color:{charte["couleur_accent"]};text-decoration:none;">'
            f"{html.escape(charte['url_publique'])}</a>"
        )
    blocs.append("Message envoyé automatiquement, merci de ne pas y répondre.")
    libre = f'<div style="margin-top:10px;">{charte["footer_html"]}</div>' if charte.get("footer_html") else ""
    return (
        '<tr><td style="background:#f6f7f9;border-top:1px solid #e5e7eb;padding:18px 28px;'
        'font-size:12px;line-height:1.6;color:#6b7280;">'
        + " · ".join(blocs)
        + libre
        + "</td></tr>"
    )


def habiller(sujet: str, corps_texte: str, charte: dict) -> str:
    """Document HTML complet prêt à partir en partie « text/html »."""
    titre = html.escape(sujet or "")
    return (
        "<!DOCTYPE html>\n"
        '<html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{titre}</title></head>"
        '<body style="margin:0;padding:0;background:#eef0f3;">'
        # Une table plutôt qu'une grille : les clients de messagerie de bureau
        # ne rendent pas les mises en page modernes de façon fiable.
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="background:#eef0f3;padding:24px 12px;"><tr><td align="center">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" '
        'style="width:600px;max-width:100%;background:#ffffff;border-radius:12px;'
        'overflow:hidden;font-family:Helvetica,Arial,sans-serif;">'
        + _entete(charte, titre)
        + '<tr><td style="padding:26px 28px 12px 28px;">'
        + corps_en_html(corps_texte)
        + "</td></tr>"
        + _pied(charte)
        + "</table></td></tr></table></body></html>"
    )
