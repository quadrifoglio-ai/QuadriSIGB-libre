"""Agent conversationnel du catalogue et exposition aux agents externes.

Deux portes vers le même fonds. La première est celle du lecteur, qui pose une
question en langage courant depuis le catalogue public. La seconde est celle d'un
agent conversationnel extérieur, celui de l'université ou d'une composante, qui
découvre les outils disponibles et les appelle par le protocole de contexte
applicatif.

Les deux s'appuient sur les mêmes recherches et sur la même règle : ce qui est
répondu vient des collections, avec ses sources, ou n'est pas répondu.
"""

import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from auth import get_current_user
from db import get_db
from services import agent_documentaire as agent
from services import mcp

router = APIRouter(prefix="/api/assistant", tags=["assistant"])
public_router = APIRouter(prefix="/api/public/assistant", tags=["assistant"])


class Question(BaseModel):
    question: str = Field(..., max_length=500)
    langue: Optional[str] = Field(None, pattern="^(fr|en)$")


def _chercher_catalogue(conn, requete: str, limite: int = 5,
                        disponible_seulement: bool = False) -> list:
    """Documents du catalogue, avec leur disponibilité réelle."""
    import search_sync

    try:
        brut = search_sync.get_index().search(requete or "", {
            "filter": 'statut = "valide"', "limit": max(1, min(limite, 20))})
        hits = brut.get("hits", [])
    except Exception:
        return []

    identifiants = [h["id"] for h in hits]
    disponibles = {}
    if identifiants:
        cur = conn.cursor(dictionary=True)
        marques = ",".join(["%s"] * len(identifiants))
        cur.execute(f"""SELECT notice_id, COUNT(*) AS total,
                               SUM(statut='disponible' AND pret_possible=1) AS libres
                        FROM exemplaires WHERE notice_id IN ({marques})
                        GROUP BY notice_id""", identifiants)
        disponibles = {r["notice_id"]: r for r in cur.fetchall()}
        cur.close()

    sources = []
    for h in hits:
        etat = disponibles.get(h["id"]) or {}
        libres = int(etat.get("libres") or 0)
        if disponible_seulement and libres <= 0:
            continue
        sources.append({
            "id": h["id"], "titre": h.get("titre") or "Sans titre",
            "auteur": h.get("auteur"), "annee": h.get("annee"),
            "extrait": h.get("_fulltext", "")[:400],
            "disponibilite": (f"{libres} exemplaire(s) disponible(s)" if libres
                              else "Tous les exemplaires sont empruntés" if etat
                              else "Document sans exemplaire"),
            "lien": f"/catalogue/{h['id']}",
        })
    return sources


def _chercher_articles(requete: str, limite: int = 5,
                       accessible_seulement: bool = False) -> list:
    from services import index_central_moteur as moteur

    try:
        resultat = moteur.rechercher(requete, page=1, par_page=max(1, min(limite, 20)),
                                     accessible_seulement=accessible_seulement)
    except Exception:
        return []
    return [{
        "id": r.get("id"), "titre": r.get("titre"),
        "auteur": ", ".join((r.get("auteurs") or [])[:2]),
        "annee": r.get("annee"), "revue": r.get("revue"),
        "extrait": r.get("resume") or "",
        "disponibilite": ("Accessible par nos abonnements" if r.get("acces")
                          else "Disponible en libre accès" if r.get("libre_acces")
                          else "Hors de nos abonnements"),
        "lien": f"/articles/{r.get('id')}",
    } for r in resultat.get("resultats", [])]


def _informations_pratiques(conn) -> list:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom, adresse, code_postal, ville, telephone, email "
                "FROM sites WHERE actif = 1 ORDER BY nom")
    sites = cur.fetchall()
    cur.close()
    return [{"titre": s["nom"],
             "extrait": " ".join(str(v) for v in (s.get("adresse"), s.get("code_postal"),
                                                  s.get("ville")) if v),
             "disponibilite": s.get("telephone") or s.get("email") or "",
             "lien": "/bibliotheque"} for s in sites]


def _ressources_en_ligne(conn, discipline: str = "", limite: int = 10) -> list:
    cur = conn.cursor(dictionary=True)
    conditions = ["b.statut = 'actif'"]
    valeurs = []
    if discipline:
        conditions.append("b.nom LIKE %s")
        valeurs.append(f"%{discipline}%")
    try:
        cur.execute("SELECT b.id, b.nom, b.nom_affiche, f.nom AS fournisseur "
                    "FROM re_bouquets b LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id "
                    "WHERE " + " AND ".join(conditions) + " ORDER BY b.nom LIMIT %s",
                    valeurs + [max(1, min(limite, 50))])
        lignes = cur.fetchall()
    except Exception:
        lignes = []
    cur.close()
    return [{"titre": l.get("nom_affiche") or l.get("nom"),
             "extrait": l.get("fournisseur") or "",
             "disponibilite": "Accessible depuis le catalogue",
             "lien": "/ressources-en-ligne"} for l in lignes]


def _sources_pour(conn, question: str) -> list:
    """Cherche là où l'intention de la question conduit."""
    quoi = agent.intention(question)
    requete = agent.termes(question)
    if quoi == "article":
        return _chercher_articles(requete)
    if quoi == "ressource":
        return _ressources_en_ligne(conn, requete)
    if quoi == "pratique":
        return _informations_pratiques(conn)
    return _chercher_catalogue(conn, requete)


def _rediger_avec_modele(question: str, sources: list, langue: str) -> Optional[str]:
    """Demande au modèle de langue de rédiger, s'il y en a un de configuré.

    L'absence de modèle n'est pas une panne : la réponse structurée prend le
    relais. Une réponse qui ne cite pas les extraits est écartée, parce qu'elle a
    toutes les chances d'avoir été composée de mémoire.
    """
    base = os.getenv("ASSISTANT_MODELE_URL", "").strip()
    if not base:
        return None
    import httpx

    corps = {
        "model": os.getenv("ASSISTANT_MODELE_NOM", "mistral"),
        "prompt": agent.invite_du_modele(question, sources, langue=langue),
        "stream": False,
        "options": {"temperature": 0.1},
    }
    try:
        reponse = httpx.post(base.rstrip("/") + "/api/generate", json=corps, timeout=30)
        reponse.raise_for_status()
        texte = (reponse.json() or {}).get("response", "")
    except Exception:
        return None
    return texte if agent.reponse_du_modele_valide(texte, sources) else None


@public_router.post("/question")
def repondre(demande: Question, conn=Depends(get_db)):
    """Répond à une question du lecteur, en citant ses sources ou en s'abstenant."""
    langue = demande.langue or agent.langue_de(demande.question)
    sources = _sources_pour(conn, demande.question)

    redigee = _rediger_avec_modele(demande.question, sources, langue) if sources else None
    if redigee:
        return {"reponse": redigee, "sources": sources[:5], "abstention": False,
                "langue": langue, "redaction": "modele"}

    resultat = agent.composer_reponse(demande.question, sources, langue=langue)
    return {**resultat, "langue": langue, "redaction": "structuree"}


# ── Porte de l'agent professionnel ────────────────────────────────────────────

@router.get("/etat", summary="L'agent conversationnel est-il ouvert à cet agent ?",
            description="Renvoie l'état effectif pour le compte connecté : la fonction "
                        "peut être éteinte par l'agent lui-même dans ses préférences.")
def etat_pour_agent(conn=Depends(get_db), utilisateur=Depends(get_current_user)):
    from services import preferences_agent
    return {"actif": preferences_agent.autorise(conn, utilisateur, "assistant")}


@router.post("/question", summary="Poser une question depuis l'interface professionnelle",
             description="Même moteur que la porte du lecteur : la réponse ne sort que "
                         "des notices et des articles retrouvés, avec leurs sources.")
def repondre_agent(demande: Question, conn=Depends(get_db), utilisateur=Depends(get_current_user)):
    """Porte professionnelle de l'agent conversationnel.

    Elle existe séparément de celle du lecteur pour une raison : c'est ici que
    se lit la préférence du compte. Un agent qui a éteint la fonction reçoit un
    refus explicite plutôt qu'une réponse vide, de sorte que l'interface puisse
    lui rappeler où la rallumer.
    """
    from services import preferences_agent
    if not preferences_agent.autorise(conn, utilisateur, "assistant"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Agent conversationnel éteint pour ce compte — Préférences du compte.")
    return repondre(demande, conn)


@public_router.get("/capacites")
def capacites():
    """Ce que l'agent sait faire, et ce qu'il ne fera pas.

    Cette adresse existe pour que l'interface puisse afficher au lecteur ce qu'il
    peut demander, plutôt que de le laisser deviner devant un champ vide.
    """
    return {
        "langues": list(agent.LANGUES),
        "domaines": [
            {"cle": "document", "libelle": "Trouver un livre ou un document du catalogue"},
            {"cle": "article", "libelle": "Trouver un article ou un chapitre"},
            {"cle": "ressource", "libelle": "Savoir à quelles ressources en ligne nous donnons accès"},
            {"cle": "pratique", "libelle": "Horaires, adresses et conditions d'accès"},
        ],
        "limites": [
            "L'agent ne répond que sur les collections et les services de la bibliothèque.",
            "Il cite ses sources et s'abstient lorsqu'il n'en trouve pas.",
            "Il n'accède à aucune donnée de compte de lecteur.",
        ],
    }


# ── Exposition aux agents externes ────────────────────────────────────────────

def _executer_outil(conn, nom: str, arguments: dict) -> dict:
    limite = int(arguments.get("limite") or 10)
    if nom == "rechercher_catalogue":
        sources = _chercher_catalogue(conn, arguments.get("requete", ""), limite,
                                      bool(arguments.get("disponible_seulement")))
    elif nom == "rechercher_articles":
        sources = _chercher_articles(arguments.get("requete", ""), limite,
                                     bool(arguments.get("accessible_seulement")))
    elif nom == "ressources_en_ligne":
        sources = _ressources_en_ligne(conn, arguments.get("discipline", ""), limite)
    elif nom == "informations_pratiques":
        sources = _informations_pratiques(conn)
    elif nom == "notice":
        from routers.notices import fetch_notice
        notice = fetch_notice(conn, int(arguments.get("identifiant") or 0))
        if not notice:
            return mcp.resultat_outil([mcp.texte("Notice introuvable.")], erreur=True)
        return mcp.resultat_outil([mcp.texte(str(notice))])
    else:
        return mcp.resultat_outil([mcp.texte(f"Outil non implémenté : {nom}")], erreur=True)

    if not sources:
        return mcp.resultat_outil([mcp.texte("Aucun résultat.")])
    lignes = [f"{s.get('titre')} · {s.get('auteur') or ''} {s.get('annee') or ''} · "
              f"{s.get('disponibilite') or ''} · {s.get('lien') or ''}" for s in sources]
    return mcp.resultat_outil([mcp.texte("\n".join(lignes))])


@router.post("/mcp")
async def contexte_applicatif(request: Request, conn=Depends(get_db)):
    """Point d'entrée du protocole de contexte applicatif, pour les agents externes.

    L'accès est réservé aux applications porteuses d'une clé, comme le reste de
    l'interface applicative, et les outils exposés ne portent que sur des données
    publiques.
    """
    requete = await request.json()
    messages = requete if isinstance(requete, list) else [requete]
    reponses = [mcp.traiter(m, lambda nom, args: _executer_outil(conn, nom, args))
                for m in messages]
    reponses = [r for r in reponses if r is not None]
    if not reponses:
        return {}
    return reponses if isinstance(requete, list) else reponses[0]
