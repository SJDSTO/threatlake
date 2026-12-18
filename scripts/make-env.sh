#!/usr/bin/env bash
# Erzeugt .env aus .env.example und füllt leere Geheimnisse mit Zufallswerten.
# API-Keys für NVD und abuse.ch trägst du danach selbst ein.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .env ]]; then
  echo ".env existiert schon, nichts geändert." >&2
  exit 0
fi
rand() { openssl rand -hex "${1:-24}"; }
pg=$(rand)
sed \
  -e "s|^POSTGRES_PASSWORD=$|POSTGRES_PASSWORD=${pg}|" \
  -e "s|^OPENSEARCH_PASSWORD=$|OPENSEARCH_PASSWORD=Tl-$(rand 16)-Os9!|" \
  -e "s|^LAKEKEEPER_ENCRYPTION_KEY=$|LAKEKEEPER_ENCRYPTION_KEY=$(rand 32)|" \
  -e "s|^S3_SECRET_KEY=$|S3_SECRET_KEY=$(rand)|" \
  -e "s|^ADMIN_API_KEY=$|ADMIN_API_KEY=$(rand)|" \
  -e "s|CHANGE_ME|${pg}|" \
  .env.example > .env
chmod 600 .env
echo ".env angelegt. Trage NVD_API_KEY und ABUSECH_AUTH_KEY ein (siehe README)."
