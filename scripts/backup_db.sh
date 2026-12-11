#!/usr/bin/env bash
set -euo pipefail

BACKEND_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MATHGRAPH_ROOT="$(cd "${BACKEND_ROOT}/.." && pwd)"
DB_NAME="${DB_NAME:-math_graph}"
DB_USER="${DB_USER:-${USER:-postgres}}"
BACKUP_DIR="${BACKUP_DIR:-${MATHGRAPH_ROOT}/_archive/database-snapshots/Annexe math_graph}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
PURGE_OLD_BACKUPS="${PURGE_OLD_BACKUPS:-false}"

if ! [[ "${RETENTION_DAYS}" =~ ^[1-9][0-9]*$ ]]; then
    echo "RETENTION_DAYS doit être un entier strictement positif." >&2
    exit 2
fi

if ! command -v pg_dump >/dev/null 2>&1; then
    echo "pg_dump est introuvable. Ajoute PostgreSQL au PATH puis réessaie." >&2
    exit 127
fi

mkdir -p "${BACKUP_DIR}"
DATE="$(date +"%Y-%m-%d_%H-%M-%S")"
DEST_FILE="${BACKUP_DIR}/backup_${DB_NAME}_${DATE}.sql"

echo "[$(date)] Sauvegarde de ${DB_NAME} vers ${DEST_FILE}..."
pg_dump -U "${DB_USER}" -d "${DB_NAME}" -F p -f "${DEST_FILE}"
echo "[$(date)] Sauvegarde réussie : ${DEST_FILE}"

# La purge est désactivée par défaut. L'activer explicitement avec
# PURGE_OLD_BACKUPS=true après avoir vérifié BACKUP_DIR et RETENTION_DAYS.
if [[ "${PURGE_OLD_BACKUPS}" == "true" ]]; then
    echo "[$(date)] Purge explicite des sauvegardes de plus de ${RETENTION_DAYS} jours."
    find "${BACKUP_DIR}" -type f -name "backup_${DB_NAME}_*.sql" \
        -mtime "+${RETENTION_DAYS}" -print -delete
fi
