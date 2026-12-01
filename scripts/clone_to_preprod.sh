#!/bin/bash
##############################################################################
# QuadriSIGB — clonage prod → préprod
#
# À exécuter depuis le serveur de PRODUCTION. Pousse un dump MariaDB et le
# dossier uploads/ vers le serveur de préprod, puis redémarre l'API préprod.
#
# Variables d'environnement requises (cf. .env.clone du serveur prod) :
#   PREPROD_HOST          ex: preprod.sigb.client.fr ou IP
#   PREPROD_SSH_USER      ex: olivier
#   PREPROD_SSH_KEY       ex: /home/olivier/.ssh/preprod_clone
#   PREPROD_DEPLOY_DIR    ex: /home/olivier/quadrisigb
#
# Variables locales (lues depuis docker-compose.yml ou .env de la prod) :
#   DB_PASS               mot de passe root MariaDB
#
# Le clone est pseudonymisé aussitôt restauré (services/pseudonymisation.py).
# Sécurité : un seul clone à la fois (flock). Sortie en JSON sur stdout pour
# l'endpoint admin qui appelle ce script.
##############################################################################

set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/home/olivier/quadrisigb}"
STATE_DIR="${INSTALL_DIR}/preprod_state"
LOCK_FILE="${STATE_DIR}/clone.lock"
RUNNING_FLAG="${STATE_DIR}/clone_running"
LAST_CLONE_AT="${STATE_DIR}/last_clone_at"
LAST_CLONE_RESULT="${STATE_DIR}/last_clone_result"

mkdir -p "$STATE_DIR"

LOG_DIR="/var/log/quadrisigb"
if ! mkdir -p "$LOG_DIR" 2>/dev/null; then
  LOG_DIR="$STATE_DIR"
fi
LOG_FILE="${LOG_DIR}/quadrisigb-clone_$(date +%Y%m%d_%H%M%S).log"

# Lecture du .env du déploiement prod
if [ -f "${INSTALL_DIR}/.env" ]; then
  set -a; . "${INSTALL_DIR}/.env"; set +a
fi
if [ -f "${INSTALL_DIR}/.env.clone" ]; then
  set -a; . "${INSTALL_DIR}/.env.clone"; set +a
fi

: "${PREPROD_HOST:?PREPROD_HOST manquant (cf. .env.clone)}"
: "${PREPROD_SSH_USER:?PREPROD_SSH_USER manquant}"
: "${PREPROD_SSH_KEY:?PREPROD_SSH_KEY manquant}"
: "${PREPROD_DEPLOY_DIR:?PREPROD_DEPLOY_DIR manquant}"
: "${DB_PASS:?DB_PASS manquant}"

SSH_OPTS="-i ${PREPROD_SSH_KEY} -o StrictHostKeyChecking=accept-new -o BatchMode=yes"
SSH="ssh ${SSH_OPTS} ${PREPROD_SSH_USER}@${PREPROD_HOST}"

emit_json() {
  local status="$1" message="$2" duration="${3:-0}"
  local triggered_by="${TRIGGERED_BY:-cli}"
  printf '{"status":"%s","message":"%s","duration_s":%s,"triggered_by":"%s","log":"%s"}\n' \
    "$status" "$message" "$duration" "$triggered_by" "$LOG_FILE" \
    | tee "$LAST_CLONE_RESULT"
}

run_clone() {
  local t0=$(date +%s)
  exec >> "$LOG_FILE" 2>&1
  echo "=== Clone démarré $(date -Iseconds) (trigger=${TRIGGERED_BY:-cli}) ==="
  date -Iseconds > "$RUNNING_FLAG"
  trap 'rm -f "$RUNNING_FLAG"' EXIT

  local DUMP_LOCAL="/tmp/quadrisigb_dump_$$.sql.gz"
  local DUMP_REMOTE="/tmp/quadrisigb_dump_in.sql.gz"

  echo "→ Dump MariaDB prod"
  docker exec quadrisigb-db sh -c \
    "mysqldump -uroot -p'${DB_PASS}' --single-transaction --quick --routines --triggers quadrisigb_db" \
    | gzip > "$DUMP_LOCAL"

  local DUMP_SIZE=$(stat -c%s "$DUMP_LOCAL")
  echo "  dump = ${DUMP_SIZE} octets"

  echo "→ Transfert dump → préprod"
  scp ${SSH_OPTS} "$DUMP_LOCAL" "${PREPROD_SSH_USER}@${PREPROD_HOST}:${DUMP_REMOTE}"

  echo "→ Restore DB côté préprod"
  $SSH "cd ${PREPROD_DEPLOY_DIR} && \
        gunzip -c ${DUMP_REMOTE} | docker exec -i quadrisigb-db \
          mysql -uroot -p'${DB_PASS}' quadrisigb_db && \
        rm -f ${DUMP_REMOTE}"

  # Le clone sert à la recette et à la formation : aucun vrai lecteur n'y reste. Un échec
  # arrête le clonage ici (set -e), avant le redémarrage de l'API préprod.
  echo "→ Pseudonymisation du clone"
  $SSH "cd ${PREPROD_DEPLOY_DIR} && \
        docker compose -f docker-compose.yml -f docker-compose.preprod.yml \
        exec -T -e QSIGB_ENV=preprod api python -m services.pseudonymisation --confirmer"

  echo "→ Sync uploads → préprod"
  rsync -az --delete -e "ssh ${SSH_OPTS}" \
    "${INSTALL_DIR}/uploads/" \
    "${PREPROD_SSH_USER}@${PREPROD_HOST}:${PREPROD_DEPLOY_DIR}/uploads/"

  echo "→ Restart API préprod"
  $SSH "cd ${PREPROD_DEPLOY_DIR} && \
        docker compose -f docker-compose.yml -f docker-compose.preprod.yml \
        restart api"

  rm -f "$DUMP_LOCAL"

  local t1=$(date +%s)
  local duration=$((t1 - t0))
  echo "=== Clone terminé $(date -Iseconds) (${duration}s) ==="
  echo "$duration" > "${LOCK_FILE}.duration"
}

# Lock : un seul clone simultané
exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  emit_json "busy" "Un clone est déjà en cours" 0
  exit 2
fi

t0=$(date +%s)
if run_clone; then
  duration=$(( $(date +%s) - t0 ))
  date -Iseconds > "$LAST_CLONE_AT"
  emit_json "ok" "Clonage réussi, lecteurs pseudonymisés" "$duration"
else
  duration=$(( $(date +%s) - t0 ))
  emit_json "error" "Échec du clonage — voir log" "$duration"
  exit 1
fi
