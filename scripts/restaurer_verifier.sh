#!/bin/bash
##############################################################################
# QuadriSIGB — restauration + vérification d'intégrité d'une sauvegarde
#
# Prend une sauvegarde chiffrée produite par backup_chiffre.sh :
#   - vérifie son empreinte SHA-256 (.sha256) ;
#   - la déchiffre (age ou gpg selon l'extension) puis la décompresse ;
#   - la restaure dans une base CIBLE ISOLÉE (paramètres distincts de la
#     production : on n'écrase JAMAIS la prod depuis ce script) ;
#   - vérifie l'intégrité : liste des tables + nombre de lignes par table,
#     et compare aux valeurs attendues si un fichier de référence est fourni ;
#   - produit un RAPPORT horodaté (markdown).
#
# ---------------------------------------------------------------------------
# Variables d'environnement — CIBLE de restauration (distincte de la prod)
#   TARGET_CONTAINER      conteneur Docker MariaDB cible (défaut: vide).
#                         Si vide, connexion réseau via TARGET_HOST/TARGET_PORT.
#   TARGET_HOST           hôte MariaDB cible (défaut: 127.0.0.1)
#   TARGET_PORT           port MariaDB cible (défaut: 3307)
#   TARGET_DB             base cible (défaut: quadrisigb_restore_test)
#   TARGET_USER           utilisateur (défaut: root)
#   TARGET_PASS           (REQUIS) mot de passe de la base cible
#
#   Déchiffrement (selon l'extension du fichier) :
#   BACKUP_PASSPHRASE     passphrase gpg (fichiers .gpg)
#   BACKUP_AGE_IDENTITY   fichier d'identité age (clé privée, fichiers .age)
#
#   Sortie / référence :
#   REPORT_DIR            répertoire des rapports (défaut: ./rapports_restauration)
#   EXPECTED_COUNTS       (option) fichier "table<TAB>nb_lignes" de référence
#                         (attendu). Généré automatiquement côté source lors
#                         d'un drill ; sinon la vérification est descriptive.
#
# Usage :
#   TARGET_PASS='...' BACKUP_PASSPHRASE='...' \
#     ./restaurer_verifier.sh /var/backups/quadrisigb/qsigb-YYYYMMDD-HHMMSS.sql.gz.gpg
##############################################################################

set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Usage : $0 <fichier_sauvegarde_chiffree>" >&2
  exit 64
fi

BACKUP_FILE="$1"
[ -f "$BACKUP_FILE" ] || { echo "ERREUR : fichier introuvable : $BACKUP_FILE" >&2; exit 66; }

TARGET_CONTAINER="${TARGET_CONTAINER:-}"
TARGET_HOST="${TARGET_HOST:-127.0.0.1}"
TARGET_PORT="${TARGET_PORT:-3307}"
TARGET_DB="${TARGET_DB:-quadrisigb_restore_test}"
TARGET_USER="${TARGET_USER:-root}"
: "${TARGET_PASS:?TARGET_PASS manquant (mot de passe de la base cible de restauration)}"

REPORT_DIR="${REPORT_DIR:-./rapports_restauration}"
EXPECTED_COUNTS="${EXPECTED_COUNTS:-}"
mkdir -p "$REPORT_DIR"

TS_UTC="$(date -u +%Y%m%d-%H%M%S)"
REPORT_FILE="${REPORT_DIR}/rapport_restauration_${TS_UTC}.md"
WORK_DIR="$(mktemp -d)"
cleanup() { rm -rf "$WORK_DIR"; }
trap cleanup EXIT

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" >&2; }

# --- Garde-fou anti-écrasement production ----------------------------------
# Refus explicite si la cible ressemble à la base de production.
if [ "$TARGET_DB" = "quadrisigb_db" ] && [ "$TARGET_CONTAINER" = "quadrisigb-db" ]; then
  echo "ERREUR : cible = base de PRODUCTION (quadrisigb-db/quadrisigb_db). Refus." >&2
  echo "Indiquez une base cible ISOLÉE (TARGET_CONTAINER / TARGET_DB distincts)." >&2
  exit 65
fi

# --- 1) Vérification de l'empreinte SHA-256 --------------------------------
SHA_FILE="${BACKUP_FILE}.sha256"
SHA_OK="non"
EXPECTED_SHA=""
ACTUAL_SHA="$(sha256sum "$BACKUP_FILE" | cut -d' ' -f1)"
if [ -f "$SHA_FILE" ]; then
  EXPECTED_SHA="$(cut -d' ' -f1 "$SHA_FILE")"
  if [ "$EXPECTED_SHA" = "$ACTUAL_SHA" ]; then
    SHA_OK="oui"
    log "SHA-256 vérifié : OK ($ACTUAL_SHA)"
  else
    log "SHA-256 INVALIDE : attendu=$EXPECTED_SHA calculé=$ACTUAL_SHA"
  fi
else
  log "AVERTISSEMENT : pas de fichier .sha256 à côté ; empreinte non vérifiable."
fi

# --- 2) Déchiffrement + décompression --------------------------------------
PLAIN_SQL="${WORK_DIR}/restore.sql"
case "$BACKUP_FILE" in
  *.age)
    command -v age >/dev/null 2>&1 || { echo "ERREUR : age requis pour un fichier .age" >&2; exit 69; }
    : "${BACKUP_AGE_IDENTITY:?BACKUP_AGE_IDENTITY manquant (clé privée age)}"
    log "Déchiffrement age…"
    age -d -i "$BACKUP_AGE_IDENTITY" "$BACKUP_FILE" | gunzip -c > "$PLAIN_SQL"
    ;;
  *.gpg)
    command -v gpg >/dev/null 2>&1 || { echo "ERREUR : gpg requis pour un fichier .gpg" >&2; exit 69; }
    : "${BACKUP_PASSPHRASE:?BACKUP_PASSPHRASE manquant (déchiffrement gpg)}"
    log "Déchiffrement gpg AES256…"
    gpg --batch --yes --decrypt --passphrase-fd 3 --output - 3<<<"$BACKUP_PASSPHRASE" \
        "$BACKUP_FILE" 2>/dev/null | gunzip -c > "$PLAIN_SQL"
    ;;
  *)
    echo "ERREUR : extension non reconnue (attendu .age ou .gpg) : $BACKUP_FILE" >&2
    exit 67
    ;;
esac

if [ ! -s "$PLAIN_SQL" ]; then
  echo "ERREUR : déchiffrement/décompression a produit un fichier SQL vide." >&2
  exit 1
fi
PLAIN_SIZE=$(stat -c%s "$PLAIN_SQL")
log "SQL déchiffré : ${PLAIN_SIZE} octets"

# --- Fabrique de la commande mysql (cible) ---------------------------------
mysql_target() {
  # Lit une requête sur stdin, l'exécute sur la base cible.
  if [ -n "$TARGET_CONTAINER" ] && docker inspect "$TARGET_CONTAINER" >/dev/null 2>&1; then
    docker exec -i -e MYSQL_PWD="$TARGET_PASS" "$TARGET_CONTAINER" \
      mysql -u"$TARGET_USER" "$@"
  else
    MYSQL_PWD="$TARGET_PASS" mysql -h"$TARGET_HOST" -P"$TARGET_PORT" \
      -u"$TARGET_USER" "$@"
  fi
}

# --- 3) Restauration dans la base cible isolée -----------------------------
log "Préparation de la base cible isolée : ${TARGET_DB}"
echo "DROP DATABASE IF EXISTS \`${TARGET_DB}\`; CREATE DATABASE \`${TARGET_DB}\` CHARACTER SET utf8mb4;" \
  | mysql_target

log "Restauration en cours…"
t0=$(date +%s)
mysql_target "$TARGET_DB" < "$PLAIN_SQL"
t1=$(date +%s)
RESTORE_SECONDS=$((t1 - t0))
log "Restauration terminée en ${RESTORE_SECONDS} s."

# --- 4) Vérification d'intégrité : tables + comptages ----------------------
COUNTS_ACTUAL="${WORK_DIR}/counts_actual.tsv"
: > "$COUNTS_ACTUAL"

# Liste des tables de base (hors vues).
mapfile -t TABLES < <(
  echo "SELECT table_name FROM information_schema.tables \
        WHERE table_schema='${TARGET_DB}' AND table_type='BASE TABLE' \
        ORDER BY table_name;" \
  | mysql_target -N 2>/dev/null
)

TABLE_COUNT=${#TABLES[@]}
TOTAL_ROWS=0
for t in "${TABLES[@]}"; do
  [ -n "$t" ] || continue
  n=$(echo "SELECT COUNT(*) FROM \`${t}\`;" | mysql_target -N "$TARGET_DB" 2>/dev/null)
  n=${n:-0}
  printf '%s\t%s\n' "$t" "$n" >> "$COUNTS_ACTUAL"
  TOTAL_ROWS=$((TOTAL_ROWS + n))
done
log "Tables restaurées : ${TABLE_COUNT}  —  total lignes : ${TOTAL_ROWS}"

# --- Comparaison à la référence (si fournie) -------------------------------
COMPARE_MODE="descriptif (aucune référence fournie)"
MISMATCHES=0
VERDICT_INTEGRITY="à confirmer"
if [ -n "$EXPECTED_COUNTS" ] && [ -f "$EXPECTED_COUNTS" ]; then
  COMPARE_MODE="comparaison aux comptages de référence : $(basename "$EXPECTED_COUNTS")"
  # Toute table de référence dont le comptage diffère (ou absente) = écart.
  while IFS=$'\t' read -r et en; do
    [ -n "$et" ] || continue
    an=$(awk -F'\t' -v t="$et" '$1==t{print $2}' "$COUNTS_ACTUAL")
    an=${an:-ABSENTE}
    if [ "$an" != "$en" ]; then
      MISMATCHES=$((MISMATCHES + 1))
      log "ÉCART : table ${et} attendu=${en} restauré=${an}"
    fi
  done < "$EXPECTED_COUNTS"
  if [ "$MISMATCHES" -eq 0 ]; then
    VERDICT_INTEGRITY="CONFORME (tous les comptages coïncident)"
  else
    VERDICT_INTEGRITY="NON CONFORME (${MISMATCHES} écart(s))"
  fi
fi

# --- Verdict global --------------------------------------------------------
GLOBAL="RÉUSSI"
if [ -f "$SHA_FILE" ] && [ "$SHA_OK" != "oui" ]; then GLOBAL="ÉCHOUÉ"; fi
if [ "$TABLE_COUNT" -eq 0 ]; then GLOBAL="ÉCHOUÉ"; fi
if [ "$MISMATCHES" -ne 0 ]; then GLOBAL="ÉCHOUÉ"; fi

# --- 5) Rapport markdown ---------------------------------------------------
{
  echo "# Rapport de restauration et vérification — QuadriSIGB"
  echo
  echo "- Date (UTC) : $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "- Fichier source : \`$(basename "$BACKUP_FILE")\`"
  echo "- Taille du fichier chiffré : $(stat -c%s "$BACKUP_FILE") octets"
  echo "- Empreinte SHA-256 attendue : \`${EXPECTED_SHA:-non fournie}\`"
  echo "- Empreinte SHA-256 recalculée : \`${ACTUAL_SHA}\`"
  echo "- Empreinte vérifiée : **${SHA_OK}**"
  echo "- Taille du dump SQL déchiffré : ${PLAIN_SIZE} octets"
  echo "- Base cible (isolée) : \`${TARGET_DB}\`"
  echo "- Durée de restauration : ${RESTORE_SECONDS} s"
  echo "- Tables restaurées : ${TABLE_COUNT}"
  echo "- Total lignes restaurées : ${TOTAL_ROWS}"
  echo "- Mode de vérification : ${COMPARE_MODE}"
  echo "- Intégrité des comptages : ${VERDICT_INTEGRITY}"
  echo
  echo "## Verdict : ${GLOBAL}"
  echo
  echo "## Comptage par table (base restaurée)"
  echo
  if [ -n "$EXPECTED_COUNTS" ] && [ -f "$EXPECTED_COUNTS" ]; then
    echo "| Table | Attendu (source) | Restauré | Concordance |"
    echo "|---|---:|---:|:--:|"
    while IFS=$'\t' read -r t n; do
      [ -n "$t" ] || continue
      en=$(awk -F'\t' -v tt="$t" '$1==tt{print $2}' "$EXPECTED_COUNTS")
      en=${en:-—}
      mark="OK"
      if [ "$en" != "—" ] && [ "$en" != "$n" ]; then mark="ÉCART"; fi
      printf '| %s | %s | %s | %s |\n' "$t" "$en" "$n" "$mark"
    done < "$COUNTS_ACTUAL"
  else
    echo "| Table | Lignes restaurées |"
    echo "|---|---:|"
    while IFS=$'\t' read -r t n; do
      [ -n "$t" ] || continue
      printf '| %s | %s |\n' "$t" "$n"
    done < "$COUNTS_ACTUAL"
  fi
} > "$REPORT_FILE"

log "Rapport écrit : ${REPORT_FILE}"
echo "$REPORT_FILE"

[ "$GLOBAL" = "RÉUSSI" ] || exit 1
