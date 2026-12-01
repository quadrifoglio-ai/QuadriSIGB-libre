#!/bin/bash
# Télécharge les listes de blocage de l'université Toulouse Capitole, publiées par catégorie.
#   sudo ./maj-listes.sh adult malware phishing …
# Les catégories se lisent dans QuadriKiosk, onglet Droits. À lancer chaque semaine par cron.
set -euo pipefail

SOURCE="${SOURCE:-https://dsi.ut-capitole.fr/blacklists/download}"
DOSSIER="${DOSSIER:-/var/lib/quadrikiosk/listes}"
[ $# -gt 0 ] || { echo "Indiquez au moins une catégorie." >&2; exit 2; }
install -d "$DOSSIER"
ECHECS=0

for categorie in "$@"; do
  case "$categorie" in *[!a-z0-9_-]*) echo "Catégorie refusée : $categorie" >&2; exit 2 ;; esac
  TRAVAIL="$(mktemp -d)"
  if curl -fsSL --retry 2 -m 300 "$SOURCE/$categorie.tar.gz" -o "$TRAVAIL/liste.tar.gz" \
      && tar -xzf "$TRAVAIL/liste.tar.gz" -C "$TRAVAIL" \
      && FICHIER="$(find "$TRAVAIL" -type f -name domains | head -n 1)" && [ -n "$FICHIER" ]; then
    install -d "$DOSSIER/$categorie"
    install -m 0644 "$FICHIER" "$DOSSIER/$categorie/domains"
    echo "$categorie : $(wc -l < "$DOSSIER/$categorie/domains") domaines"
  else
    echo "Échec du téléchargement : $categorie (la liste précédente reste en place)" >&2
    ECHECS=1
  fi
  rm -rf "$TRAVAIL"
done
exit "$ECHECS"
