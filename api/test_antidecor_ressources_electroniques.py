"""Contrôle anti-décor : toute route exposée doit être atteignable depuis un écran.

Compare par SEGMENTS et non par chaîne littérale, parce que les appels du front
construisent les chemins avec des variables : `/api/re/bouquets/${bid}/titres`.
"""
import re, pathlib, sys

ROUTEUR = "api/routers/ressources_electroniques_router.py"
RACINE = pathlib.Path(__file__).resolve().parent.parent
ECRANS = ["frontend/src/pages/RessourcesElectroniques.tsx",
          "frontend/src/pages/RessourceElectronique.tsx",
          "frontend/src/pages/PublicRessourcesEnLigne.tsx",
          "frontend/src/pages/PublicNoticeFiche.tsx",
          "frontend/src/pages/NoticeEditor.tsx"]
# Routes d'interopérabilité : leur interface n'est pas un écran mais une adresse
# communiquée à un tiers. Elles doivent être documentées, pas cliquables.
INTEROP = {"/api/public/re/resolveur"}

src = (RACINE / ROUTEUR).read_text(encoding="utf-8")
routes = set()
for m in re.finditer(r'@(router|public_router)\.(get|post|put|delete)\("([^"]*)"', src):
    prefixe = "/api/re" if m.group(1) == "router" else "/api/public/re"
    routes.add((m.group(2), prefixe + m.group(3)))

front = "".join((RACINE / f).read_text(encoding="utf-8") for f in ECRANS)
# Chemins appelés par le front, variables neutralisées
appels = set()
for m in re.finditer(r"['\"`](/api/(?:public/)?re[^'\"`]*)['\"`]", front):
    chemin = re.sub(r"\$\{[^}]*\}", "*", m.group(1))
    appels.add(tuple(s for s in chemin.split("/") if s))

def atteignable(chemin):
    attendu = [s for s in re.sub(r"\{[^}]+\}", "*", chemin).split("/") if s]
    for appel in appels:
        if len(appel) != len(attendu):
            continue
        if all(a == b or a == "*" or b == "*" for a, b in zip(appel, attendu)):
            return True
    return False

manquantes = [f"{v.upper():6} {c}" for v, c in sorted(routes)
              if c not in INTEROP and not atteignable(c)]
print(f"{len(routes)} routes exposées, dont {len(INTEROP)} d'interopérabilité")
if manquantes:
    print("SANS CHEMIN D'ACCÈS DANS UN ÉCRAN :")
    for m in manquantes: print("  ", m)
    sys.exit(1)
print("toutes les routes utilisables sont atteignables depuis un écran")
