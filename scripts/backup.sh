#!/usr/bin/env sh
set -eu
mkdir -p data/backups
stamp=$(date +%Y%m%d-%H%M%S)
case "${DATABASE_URL:-sqlite:///./inventory.db}" in
  sqlite:///*) cp "${DATABASE_URL#sqlite:///}" "data/backups/inventory-$stamp.db" ;;
  postgresql*) pg_dump "$DATABASE_URL" > "data/backups/inventory-$stamp.sql" ;;
  *) echo "不支持的 DATABASE_URL" >&2; exit 1 ;;
esac

