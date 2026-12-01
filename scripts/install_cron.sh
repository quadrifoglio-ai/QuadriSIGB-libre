#!/bin/bash
##############################################################################
# QuadriSIGB — installation du cron de watcher côté hôte de PROD
#
# À lancer une fois sur le serveur de production, sous l'utilisateur qui
# détient le déploiement (typiquement olivier). Idempotent : ré-installe
# l'entrée sans dupliquer.
#
# Pose un seul cron : watcher de demande de clone (déclenché depuis l'UI
# admin). Le clonage est uniquement manuel — pas de rafraîchissement
# automatique, pour ne pas écraser une recette ou une préparation de
# formation en cours côté client.
##############################################################################

set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/home/olivier/quadrisigb}"
WATCHER="${INSTALL_DIR}/scripts/clone_trigger_watcher.sh"
TAG="# QUADRISIGB-PREPROD-CLONE"

[ -x "$WATCHER" ] || { echo "Watcher manquant: $WATCHER"; exit 1; }

CURRENT=$(crontab -l 2>/dev/null || true)
KEPT=$(echo "$CURRENT" | grep -v "$TAG" || true)

NEW="$KEPT
* * * * * INSTALL_DIR=$INSTALL_DIR $WATCHER >/dev/null 2>&1 $TAG"

echo "$NEW" | crontab -
echo "Cron installé :"
crontab -l | grep "$TAG"
