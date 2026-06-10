#!/usr/bin/env bash
# Daily SQLite backup. Run via cron or manually.
#   bash scripts/backup.sh

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB_FILE="$PROJECT_DIR/instance/bonus_tracker.db"
BACKUP_DIR="$PROJECT_DIR/backups"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_DIR"

if [[ ! -f "$DB_FILE" ]]; then
    echo "Database not found at $DB_FILE — nothing to back up."
    exit 0
fi

# SQLite-native dump (safer than file copy if a write is in progress)
sqlite3 "$DB_FILE" ".backup $BACKUP_DIR/bonus_tracker_${TIMESTAMP}.db"

echo "Backed up to: $BACKUP_DIR/bonus_tracker_${TIMESTAMP}.db"

# Keep last 30 backups, delete the rest
cd "$BACKUP_DIR"
ls -t bonus_tracker_*.db 2>/dev/null | tail -n +31 | xargs -r rm
