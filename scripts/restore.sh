#!/usr/bin/env bash
# Holt PostgreSQL, Iceberg-Katalog und Lake-Dateien aus einer Sicherung zurück und baut den Suchindex neu.
# Üblicher Aufruf:  make restore                               (neueste Sicherung)
#                   make restore BACKUP=2026-12-22T090000Z     (bestimmte Sicherung, siehe make backup-list)
# Ohne Rückfrage:   RESTORE_YES=1 make restore
set -euo pipefail
cd "$(dirname "$0")/.."
name="${1:-latest}"
compose() { docker compose -f deploy/compose/docker-compose.yml --env-file .env "$@"; }
tl() { compose run --rm --no-deps backup "$@"; }

if [[ "$name" == latest ]]; then
  # Namen festhalten: Bis zum Ende muss es dieselbe Sicherung bleiben
  name="$(compose run --rm --no-deps -T backup backup list | awk 'END {print $1}')"
  [[ -n "$name" ]] || { echo "Keine Sicherung gefunden." >&2; exit 1; }
fi
tl backup verify "$name"                    # vor jeder Änderung: gibt es sie, ist sie unbeschädigt?
if [[ "${RESTORE_YES:-}" != 1 ]]; then
  read -r -p "Aktuellen Datenstand durch die Sicherung $name ersetzen? [j/N] " answer
  [[ "$answer" == [jJ]* ]] || { echo "Abgebrochen."; exit 1; }
fi

compose up -d --wait postgres seaweedfs opensearch
compose run --rm flyway                     # legt auf einem leeren System die Datenbankrollen an
# Nichts darf schreiben oder die alten Datenbanken offen halten, während sie ausgetauscht werden
compose stop backup notify api trino lakekeeper
if ! tl backup restore "$name" --yes; then
  echo "Starte die Dienste mit den bisherigen Daten wieder." >&2
  compose up -d api trino lakekeeper backup notify
  exit 1
fi
compose run --rm flyway                     # hebt eine ältere Sicherung auf das heutige Schema
compose up -d --wait lakekeeper trino
tl backup check "$name"
tl index --recreate
compose up -d --wait api
compose up -d --no-deps backup notify
echo "Fertig: ThreatLake läuft mit dem Stand $name."
