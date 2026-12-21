#!/usr/bin/env bash
set -euo pipefail

CONTAINER_NAME="${1:-cloudforge-postgres-1}"
DB_NAME="${POSTGRES_DB:-cloudforge}"
DB_USER="${POSTGRES_USER:-cloudforge}"
BACKUP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/backups"
RETAIN_COUNT="${RETAIN_COUNT:-7}"

mkdir -p "$BACKUP_DIR"
OUT_FILE="$BACKUP_DIR/cloudforge_$(date +%Y%m%d_%H%M%S).sql"

docker exec "$CONTAINER_NAME" pg_dump -U "$DB_USER" -d "$DB_NAME" --clean --if-exists > "$OUT_FILE"

ls -1t "$BACKUP_DIR"/cloudforge_*.sql | tail -n +"$((RETAIN_COUNT + 1))" | xargs -r rm -f
echo "Backup concluído: $OUT_FILE"
