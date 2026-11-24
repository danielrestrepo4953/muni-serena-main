#!/usr/bin/env bash
#
# Respaldo diario de SGR La Serena.
# - Base de datos MariaDB/MySQL (o SQLite en desarrollo).
# - Directorio media/.
# - Cifrado opcional con OpenSSL y subida opcional a S3.
#
# Variables de entorno recomendadas (en /etc/sgr-backup.env, permisos 600):
#   SGR_BASE_DIR=/var/www/muni-serena
#   SGR_BACKUP_DIR=/var/backups/sgr
#   SGR_BACKUP_KEY_FILE=/etc/sgr-backup.key
#   SGR_BACKUP_S3_BUCKET=s3://mi-bucket/sgr
#   SGR_BACKUP_RETENTION_DAYS=14
#
set -euo pipefail
umask 077

BASE_DIR="${SGR_BASE_DIR:-/var/www/muni-serena}"
BACKUP_DIR="${SGR_BACKUP_DIR:-/var/backups/sgr}"
RETENTION_DAYS="${SGR_BACKUP_RETENTION_DAYS:-14}"
STAMP="$(date -u +%Y%m%d_%H%M%S)"
HOST="$(hostname -s 2>/dev/null || echo sgr)"

mkdir -p "$BACKUP_DIR"

leer_env() {
    local clave="$1"
    local archivo="$BASE_DIR/.env"
    [[ -f "$archivo" ]] || return 0
    grep -E "^${clave}=" "$archivo" | head -n 1 | cut -d= -f2- \
        | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//"
}

DB_ENGINE="$(leer_env DB_ENGINE)"
DB_NAME="$(leer_env DB_NAME)"
DB_USER="$(leer_env DB_USER)"
DB_PASSWORD="$(leer_env DB_PASSWORD)"
DB_HOST="$(leer_env DB_HOST)"
DB_PORT="$(leer_env DB_PORT)"

DB_ENGINE="${DB_ENGINE:-sqlite}"
DB_NAME="${DB_NAME:-sgr_laserena}"
DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-3306}"

log() {
    echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"
    logger -t sgr-backup "$*" 2>/dev/null || true
}

cifrar() {
    local origen="$1"
    local destino="$2"
    if [[ -n "${SGR_BACKUP_KEY_FILE:-}" ]]; then
        openssl enc -aes-256-cbc -pbkdf2 -salt \
            -in "$origen" -out "$destino" \
            -pass "file:${SGR_BACKUP_KEY_FILE}"
        rm -f "$origen"
        echo "$destino"
    else
        echo "$origen"
    fi
}

log "Iniciando respaldo en $BACKUP_DIR"

if [[ "$DB_ENGINE" == "sqlite" ]]; then
    DB_FILE="$BASE_DIR/db.sqlite3"
    if [[ ! -f "$DB_FILE" ]]; then
        log "ERROR: no existe $DB_FILE"
        exit 1
    fi
    DUMP="$BACKUP_DIR/sgr_${HOST}_${STAMP}.sqlite3.gz"
    gzip -9 -c "$DB_FILE" > "$DUMP"
else
    CNF="$(mktemp)"
    chmod 600 "$CNF"
    trap 'rm -f "$CNF"' EXIT
    printf '[client]\nuser=%s\npassword=%s\nhost=%s\nport=%s\n' \
        "$DB_USER" "$DB_PASSWORD" "$DB_HOST" "$DB_PORT" > "$CNF"
    DUMP="$BACKUP_DIR/sgr_${HOST}_${STAMP}.sql.gz"
    mysqldump --defaults-extra-file="$CNF" \
        --single-transaction --quick --routines --triggers \
        --default-character-set=utf8mb4 "$DB_NAME" | gzip -9 > "$DUMP"
fi

DUMP="$(cifrar "$DUMP" "${DUMP}.enc")"
sha256sum "$DUMP" > "${DUMP}.sha256"
log "Base de datos respaldada: $DUMP"

if [[ -d "$BASE_DIR/media" ]]; then
    MEDIA="$BACKUP_DIR/sgr_media_${HOST}_${STAMP}.tar.gz"
    tar -czf "$MEDIA" -C "$BASE_DIR" media
    MEDIA="$(cifrar "$MEDIA" "${MEDIA}.enc")"
    sha256sum "$MEDIA" > "${MEDIA}.sha256"
    log "MEDIA respaldado: $MEDIA"
fi

if [[ -n "${SGR_BACKUP_S3_BUCKET:-}" ]]; then
    if command -v aws >/dev/null 2>&1; then
        aws s3 cp "$BACKUP_DIR" "${SGR_BACKUP_S3_BUCKET%/}/" \
            --recursive --exclude "*" --include "*_${STAMP}*"
        log "Respaldo subido a ${SGR_BACKUP_S3_BUCKET}"
    else
        log "ADVERTENCIA: aws CLI no disponible; respaldo solo local"
    fi
fi

find "$BACKUP_DIR" -type f -mtime +"$RETENTION_DAYS" -delete
log "Respaldo finalizado; retención ${RETENTION_DAYS} días"
