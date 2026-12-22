#!/usr/bin/env bash
# Probe für den Ernstfall: Daten laden, sichern, ALLES löschen, wiederherstellen, vergleichen.
# Löscht die Volumes des Compose-Stacks und läuft deshalb nur in der CI (CI=true), nie auf echten Daten.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "${CI:-}" == true ]] || { echo "Löscht alle ThreatLake-Daten; nur für die CI gedacht." >&2; exit 1; }
export RESTORE_YES=1
export KEV_URL=https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json
compose() { docker compose -f deploy/compose/docker-compose.yml --env-file .env "$@"; }
tl() { (cd collectors && uv run threatlake "$@"); }
trino() { compose exec -T trino trino --catalog lake --execute "$1" 2>/dev/null; }
pg() { compose exec -T postgres psql -U threatlake -Atc "$1"; }
latest() { make -s backup-list | awk 'END {print $1}'; }
expect() {  # expect <Beschreibung> <erwartet> <tatsächlich>
  [[ -n "$2" && "$2" == "$3" ]] || { echo "FEHLER $1: erwartet '$2', erhalten '$3'"; exit 1; }
  echo "ok    $1: $3"
}

make up
compose up -d --wait --no-deps notify       # Dienst startet, ruft KEV ab und meldet sich gesund
compose stop backup notify                  # die Probe sichert und sammelt zu festen Zeitpunkten selbst
tl run kev && tl lake transform
pg "INSERT INTO cve (cve_id, published, last_modified, description) SELECT cve_id, now(), now(), 'Test' FROM kev"
make backup
first="$(latest)"
kev="$(pg 'SELECT count(*) FROM kev')"
bronze="$(trino 'SELECT count(*) FROM bronze.raw_records')"
snapshot="$(trino 'SELECT snapshot_id FROM silver."kev$snapshots" ORDER BY committed_at DESC LIMIT 1' | tr -d '"')"
silver="$(trino 'SELECT count(*) FROM silver.kev')"

# Zweiter Stand: mehr Rohdaten, Silver leer, eine Zeile weniger in PostgreSQL
tl run kev
trino 'DELETE FROM silver.kev'
pg "DELETE FROM kev WHERE cve_id = (SELECT min(cve_id) FROM kev)"
make backup
second="$(latest)"
bronze2="$(trino 'SELECT count(*) FROM bronze.raw_records')"
make backup-verify

echo "--- Totalverlust: alle Volumes löschen, dann neueste Sicherung einspielen"
make clean
make restore
expect "PostgreSQL"        "$((kev - 1))" "$(pg 'SELECT count(*) FROM kev')"
expect "Bronze"            "\"${bronze2//\"/}\"" "$(trino 'SELECT count(*) FROM bronze.raw_records')"
expect "Zeitreise"         "$silver" "$(trino "SELECT count(*) FROM silver.kev FOR VERSION AS OF $snapshot")"
expect "Suchindex"         "$(pg 'SELECT count(*) FROM cve')" \
  "$(compose exec -T opensearch sh -c 'curl -sk -u "admin:$OPENSEARCH_INITIAL_ADMIN_PASSWORD" https://localhost:9200/cves/_count' | sed 's/.*"count":\([0-9]*\).*/\1/')"
tl run kev                                  # Schreiben funktioniert nach der Wiederherstellung

echo "--- Älteren Stand $first über laufende Daten einspielen"
[[ "$first" != "$second" ]]
make restore BACKUP="$first"
expect "PostgreSQL (alt)"  "$kev"    "$(pg 'SELECT count(*) FROM kev')"
expect "Bronze (alt)"      "$bronze" "$(trino 'SELECT count(*) FROM bronze.raw_records')"
expect "Silver (alt)"      "$silver" "$(trino 'SELECT count(*) FROM silver.kev')"
echo "Alle Prüfungen bestanden."
