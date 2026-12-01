#!/bin/bash
##############################################################################
# QuadriSIGB — watcher de demande de clone côté hôte
#
# À installer dans le crontab de l'hôte de PROD, exécution chaque minute :
#   * * * * * /home/olivier/quadrisigb/scripts/clone_trigger_watcher.sh >/dev/null 2>&1
#
# Surveille le fichier preprod_state/refresh_request (écrit par l'API quand
# un admin clique sur « rafraîchir maintenant »). Si présent : consomme et
# lance clone_to_preprod.sh.
##############################################################################

set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/home/olivier/quadrisigb}"
TRIGGER="${INSTALL_DIR}/preprod_state/refresh_request"
SCRIPT="${INSTALL_DIR}/scripts/clone_to_preprod.sh"

[ -f "$TRIGGER" ] || exit 0

# Lecture + suppression atomique pour éviter les doubles consommations
TRIGGERED_BY=$(head -c 200 "$TRIGGER" 2>/dev/null || echo "unknown")
rm -f "$TRIGGER"

export TRIGGERED_BY
"$SCRIPT"
