"""Modules optionnels : registre, état d'activation, garde d'API.

QuadriSIGB s'adresse à des bibliothèques de natures différentes. Certaines
fonctions n'ont de sens que pour une partie d'entre elles : une médiathèque de
lecture publique n'a pas de notices à écrire dans le catalogue collectif de
l'enseignement supérieur, et une bibliothèque universitaire n'a pas besoin du
portage à domicile. Plutôt que de livrer à tous des écrans sans objet, ces
fonctions sont regroupées en **modules optionnels, éteints par défaut**.

Trois principes gouvernent ce fichier.

**On ferme l'API, pas seulement le menu.** Masquer une entrée de menu sans
fermer la route laisserait le module accessible à qui connaît l'adresse : ce
serait un décor. Tout routeur appartenant à un module porte donc la
dépendance ``exige_module``, qui répond 404 quand le module est éteint. Le 404
plutôt que le 403 est délibéré : un module éteint n'existe pas, il n'a pas à
révéler son existence.

**L'état vit dans la base, pas dans l'environnement.** Un module s'active depuis
l'interface d'administration, sans redémarrage et sans intervention sur le
serveur. La clé est une ligne de ``parametres_globaux``, lue à chaque requête ;
le coût est une lecture indexée sur clé primaire.

**Le registre est la seule source de vérité.** Un module se déclare ici, avec ce
qu'il ouvre et ce qu'il exige. L'écran d'administration, la documentation en
ligne et les gardes lisent tous ``MODULES`` : rien à tenir à jour en double.
"""

from fastapi import Depends, HTTPException, status

from db import get_db

# Préfixe des clés dans parametres_globaux. Toute clé commençant par ce préfixe
# est traitée comme un module par l'écran d'administration.
PREFIXE = "module_"


class Module:
    """Déclaration d'un module optionnel.

    cle          identifiant technique, sans le préfixe (ex. « ressources_electroniques »)
    nom          intitulé affiché à l'administrateur
    resume       une phrase : ce que le module apporte
    apporte      liste des fonctions ouvertes, telles qu'un bibliothécaire les nomme
    prerequis    clés d'autres modules à activer d'abord
    public       True si le module modifie aussi le catalogue public, et pas
                 seulement l'interface professionnelle. Sert à prévenir
                 l'administrateur que l'activation se verra des lecteurs.
    """

    def __init__(self, cle, nom, resume, apporte, prerequis=(), public=False):
        self.cle = cle
        self.nom = nom
        self.resume = resume
        self.apporte = list(apporte)
        self.prerequis = list(prerequis)
        self.public = public

    @property
    def cle_parametre(self):
        return PREFIXE + self.cle

    def en_dict(self, actif, prerequis_manquants=()):
        return {
            "cle": self.cle,
            "cle_parametre": self.cle_parametre,
            "nom": self.nom,
            "resume": self.resume,
            "apporte": self.apporte,
            "prerequis": self.prerequis,
            "public": self.public,
            "actif": actif,
            "prerequis_manquants": list(prerequis_manquants),
        }


MODULES = [
    Module(
        cle="ressources_electroniques",
        nom="Ressources électroniques",
        resume=(
            "Décrire, activer et donner accès aux abonnements numériques : bouquets de "
            "revues et de livres, licences, résolveur de liens."
        ),
        apporte=[
            "Base de connaissance des bouquets, alimentée par les fichiers KBART",
            "Chargement des bouquets publiés par BACON et suivi de leurs mises à jour",
            "Activation d'un bouquet, avec période d'essai et dates de début et de fin",
            "Sélection de titres à l'intérieur d'un bouquet, par fichier ou à l'unité",
            "Champs locaux attachés à un bouquet, conservés lors des mises à jour",
            "Comparaison de deux bouquets, pour préparer un renouvellement",
            "Ouverture d'une ligne de commande depuis un bouquet, sur un bon existant ou nouveau",
            "Résolveur de liens : conduire le lecteur du signalement au texte intégral",
            "Liste alphabétique et liste thématique des ressources dans le catalogue public",
        ],
        public=True,
    ),
    Module(
        cle="index_central",
        nom="Index central de découverte",
        resume=(
            "Chercher à l'article et au chapitre dans un index de plusieurs centaines de "
            "millions de références, à côté du catalogue local."
        ),
        apporte=[
            "Index des références savantes, construit sur des métadonnées ouvertes",
            "Recherche unique sur le catalogue local et l'index, avec facettes communes",
            "Adresse pérenne pour chaque référence de l'index",
            "Enrichissement de l'index par les données locales de l'établissement",
            "Filtre « ce à quoi nous avons accès », calculé depuis les bouquets activés",
            "Veille thématique sur les nouveautés de l'index",
        ],
        prerequis=["ressources_electroniques"],
        public=True,
    ),
    Module(
        cle="enseignement_superieur",
        nom="Enseignement supérieur",
        resume=(
            "Les circuits propres aux bibliothèques universitaires : catalogue collectif, "
            "fédération d'identité, mesure des usages, chaîne financière."
        ),
        apporte=[
            "Écriture vers le catalogue collectif : exemplarisation et champs locaux protégés",
            "Corpus des licences nationales et signalement sans commande",
            "Fédération d'identité pour les personnels et les étudiants",
            "Mesure des usages des ressources électroniques et rapports normalisés",
            "Échanges avec le système financier de l'établissement",
            "Exports au modèle entités-relations pour la transition bibliographique",
        ],
        prerequis=["ressources_electroniques"],
    ),
]

PAR_CLE = {m.cle: m for m in MODULES}


# ── Lecture de l'état ─────────────────────────────────────────────────────────

def etat_modules(conn) -> dict:
    """Renvoie {cle: bool} pour tous les modules déclarés.

    Un module absent de parametres_globaux est considéré éteint : une base
    antérieure à l'introduction des modules ne voit donc rien apparaître.
    """
    cur = conn.cursor()
    cur.execute(
        "SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE %s",
        (PREFIXE + "%",),
    )
    brut = {c: (v or "").strip().lower() == "true" for c, v in cur.fetchall()}
    cur.close()
    return {m.cle: brut.get(m.cle_parametre, False) for m in MODULES}


def module_actif(conn, cle: str) -> bool:
    """Un module n'est actif que si ses prérequis le sont aussi.

    Sans cette règle en cascade, éteindre « Ressources électroniques » laisserait
    l'index central branché sur une base de connaissance devenue inaccessible,
    et le catalogue public afficherait des liens d'accès sans objet.
    """
    etat = etat_modules(conn)
    return _actif_avec_prerequis(cle, etat, set())


def _actif_avec_prerequis(cle, etat, vus):
    if cle in vus:          # garde-fou : une déclaration circulaire ne doit pas boucler
        return False
    vus.add(cle)
    if not etat.get(cle, False):
        return False
    mod = PAR_CLE.get(cle)
    if mod is None:
        return False
    return all(_actif_avec_prerequis(p, etat, vus) for p in mod.prerequis)


def prerequis_manquants(cle: str, etat: dict) -> list:
    """Prérequis éteints, pour expliquer à l'administrateur pourquoi ça ne s'ouvre pas."""
    mod = PAR_CLE.get(cle)
    if mod is None:
        return []
    return [p for p in mod.prerequis if not etat.get(p, False)]


# ── Garde d'API ───────────────────────────────────────────────────────────────

def exige_module(cle: str):
    """Dépendance FastAPI fermant un routeur quand le module est éteint.

        router = APIRouter(dependencies=[Depends(exige_module("ressources_electroniques"))])

    Posée sur le routeur entier plutôt que sur chaque route, pour qu'une route
    ajoutée plus tard soit gardée sans qu'on ait à y penser.
    """
    if cle not in PAR_CLE:
        raise ValueError(f"Module inconnu : {cle!r}. Le déclarer dans MODULES.")

    def _garde(conn=Depends(get_db)):
        if not module_actif(conn, cle):
            # 404 et non 403 : un module éteint n'existe pas et n'annonce pas son existence.
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ressource introuvable.",
            )
        return True

    return _garde
