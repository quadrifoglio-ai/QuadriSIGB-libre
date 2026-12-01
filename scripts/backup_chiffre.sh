#!/bin/bash
##############################################################################
# QuadriSIGB — sauvegarde de PRODUCTION chiffrée, à rétention
#
# Sauvegarde quotidienne, qualité exploitation :
#   - mysqldump cohérent (--single-transaction --quick --routines
#     --triggers --events) de la base MariaDB de production ;
#   - compression gzip ;
#   - CHIFFREMENT applicatif du dump (age si disponible, sinon
#     gpg --symmetric --cipher-algo AES256) ;
#   - condensé SHA-256 du fichier chiffré écrit à côté (.sha256) ;
#   - nom de fichier horodaté UTC ;
#   - rotation / rétention (N jours, défaut 15) ;
#   - journal d'exécution horodaté.
#
# Aucun secret n'est écrit en dur. La passphrase / clé est lue depuis
# l'environnement (voir « Variables » ci-dessous).
#
# ---------------------------------------------------------------------------
# Variables d'environnement
#   DB_PASS               (REQUIS) mot de passe MariaDB
#   DB_CONTAINER          conteneur Docker MariaDB (défaut: quadrisigb-db).
#                         Si vide, connexion réseau via DB_HOST/DB_PORT.
#   DB_HOST               hôte MariaDB si pas de conteneur (défaut: 127.0.0.1)
#   DB_PORT               port MariaDB si pas de conteneur (défaut: 3306)
#   DB_NAME               base à sauvegarder (défaut: quadrisigb_db)
#   DB_USER               utilisateur MariaDB (défaut: root)
#   BACKUP_DIR            répertoire des sauvegardes (défaut: /var/backups/quadrisigb)
#   BACKUP_RETENTION_DAYS jours de rétention (défaut: 15)
#
#   Chiffrement — deux méthodes possibles (age prioritaire s'il est présent) :
#   BACKUP_AGE_RECIPIENT  clé publique age (age1...) -> chiffrement asymétrique age
#   BACKUP_PASSPHRASE     passphrase symétrique -> chiffrement gpg AES256
#                         (REQUIS si age/BACKUP_AGE_RECIPIENT indisponible)
#
# ---------------------------------------------------------------------------
# Installation cron (sauvegarde quotidienne à 02h30, journal dédié) :
#   30 2 * * *  DB_PASS='...' BACKUP_PASSPHRASE='...' \
#     BACKUP_DIR=/var/backups/quadrisigb \
#     /home/olivier/quadrisigb/scripts/backup_chiffre.sh >> \
#     /var/log/quadrisigb/backup.cron.log 2>&1
#
#   En production, préférer un fichier d'environnement à droits 600 chargé
#   par le cron (EnvironmentFile systemd ou `. /etc/quadrisigb/backup.env`)
#   plutôt que des secrets dans la crontab.
##############################################################################

set -euo pipefail

# --- Paramètres -------------------------------------------------------------
DB_CONTAINER="${DB_CONTAINER-quadrisigb-db}"
DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-3306}"
DB_NAME="${DB_NAME:-quadrisigb_db}"
DB_USER="${DB_USER:-root}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/quadrisigb}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-15}"

: "${DB_PASS:?DB_PASS manquant (mot de passe MariaDB)}"

TS_UTC="$(date -u +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"

LOG_DIR="${BACKUP_LOG_DIR:-/var/log/quadrisigb}"
if ! mkdir -p "$LOG_DIR" 2>/dev/null; then
  LOG_DIR="$BACKUP_DIR"
fi
LOG_FILE="${LOG_DIR}/backup_${TS_UTC}.log"

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" | tee -a "$LOG_FILE" ; }

# --- Choix de la méthode de chiffrement ------------------------------------
# age (asymétrique) prioritaire s'il est installé ET qu'un destinataire est
# fourni ; sinon repli sur gpg symmetric AES256 avec passphrase.
ENC_METHOD=""
if command -v age >/dev/null 2>&1 && [ -n "${BACKUP_AGE_RECIPIENT:-}" ]; then
  ENC_METHOD="age"
  FILE_EXT="sql.gz.age"
elif command -v gpg >/dev/null 2>&1; then
  ENC_METHOD="gpg"
  FILE_EXT="sql.gz.gpg"
  : "${BACKUP_PASSPHRASE:?BACKUP_PASSPHRASE manquant (chiffrement gpg AES256) et age indisponible}"
else
  echo "ERREUR : ni age ni gpg disponibles pour le chiffrement." >&2
  exit 3
fi

OUT_FILE="${BACKUP_DIR}/qsigb-${TS_UTC}.${FILE_EXT}"
SHA_FILE="${OUT_FILE}.sha256"

# --- Fabrique de la commande mysqldump -------------------------------------
DUMP_OPTS="--single-transaction --quick --routines --triggers --events"

run_dump() {
  # Émet le dump SQL sur stdout.
  if [ -n "$DB_CONTAINER" ] && docker inspect "$DB_CONTAINER" >/dev/null 2>&1; then
    # Le mot de passe transite par une variable d'environnement du conteneur,
    # jamais en argument de ligne de commande (pas visible dans `ps`).
    docker exec -e MYSQL_PWD="$DB_PASS" "$DB_CONTAINER" \
      mysqldump -u"$DB_USER" $DUMP_OPTS "$DB_NAME"
  else
    MYSQL_PWD="$DB_PASS" mysqldump -h"$DB_HOST" -P"$DB_PORT" \
      -u"$DB_USER" $DUMP_OPTS "$DB_NAME"
  fi
}

encrypt_stream() {
  # Chiffre stdin -> stdout selon la méthode retenue.
  if [ "$ENC_METHOD" = "age" ]; then
    age -r "$BACKUP_AGE_RECIPIENT"
  else
    gpg --batch --yes --symmetric --cipher-algo AES256 \
        --passphrase-fd 3 --output - 3<<<"$BACKUP_PASSPHRASE"
  fi
}

# --- Sauvegarde -------------------------------------------------------------
t0=$(date +%s)
log "=== Sauvegarde QuadriSIGB démarrée ==="
log "Base=${DB_NAME}  source=$( [ -n "$DB_CONTAINER" ] && echo "conteneur ${DB_CONTAINER}" || echo "${DB_HOST}:${DB_PORT}" )"
log "Méthode de chiffrement=${ENC_METHOD}  destination=${OUT_FILE}"

# Pipeline dump | gzip | chiffrement. On protège le pipe pour détecter tout
# échec d'un maillon (pipefail est actif).
set -o pipefail
if ! run_dump | gzip -c | encrypt_stream > "$OUT_FILE"; then
  log "ÉCHEC de la sauvegarde (voir ci-dessus)."
  rm -f "$OUT_FILE"
  exit 1
fi

if [ ! -s "$OUT_FILE" ]; then
  log "ÉCHEC : fichier de sauvegarde vide."
  rm -f "$OUT_FILE"
  exit 1
fi

# --- Empreinte SHA-256 ------------------------------------------------------
( cd "$BACKUP_DIR" && sha256sum "$(basename "$OUT_FILE")" > "$(basename "$SHA_FILE")" )
SIZE_BYTES=$(stat -c%s "$OUT_FILE")
SHA_HEX=$(cut -d' ' -f1 "$SHA_FILE")

log "Sauvegarde écrite : ${OUT_FILE}"
log "Taille=${SIZE_BYTES} octets"
log "SHA-256=${SHA_HEX}"

# --- Rotation / rétention ---------------------------------------------------
log "Rétention : suppression des sauvegardes de plus de ${BACKUP_RETENTION_DAYS} jours."
DELETED=0
while IFS= read -r -d '' f; do
  rm -f -- "$f" "${f}.sha256"
  log "  supprimé (ancien) : $(basename "$f")"
  DELETED=$((DELETED+1))
done < <(find "$BACKUP_DIR" -maxdepth 1 -type f -name 'qsigb-*.sql.gz.*' \
           ! -name '*.sha256' -mtime "+${BACKUP_RETENTION_DAYS}" -print0)
log "Rotation : ${DELETED} sauvegarde(s) ancienne(s) supprimée(s)."

t1=$(date +%s)
log "=== Sauvegarde terminée en $((t1 - t0)) s — SUCCÈS ==="

# Résumé machine sur stdout (utile pour supervision / cron).
printf 'OK file=%s size=%s sha256=%s duration_s=%s\n' \
  "$OUT_FILE" "$SIZE_BYTES" "$SHA_HEX" "$((t1 - t0))"
