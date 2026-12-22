#!/usr/bin/env bash
# Prüft eine laufende ThreatLake-Installation von außen (über den Ingress).
#   scripts/smoke-test.sh http://localhost:8080
set -euo pipefail
BASE="${1:-http://localhost:8080}"

status() { curl -s -o /dev/null -w '%{http_code}' "$BASE$1"; }

# Der Ingress braucht nach dem Start ein paar Sekunden, bis er die API kennt
for _ in $(seq 1 60); do
  [[ "$(status /)" == "200" ]] && break
  sleep 5
done

fail=0
check() {  # check <Pfad> <erwarteter Status> <Beschreibung>
  local got
  got="$(status "$1")"
  if [[ "$got" == "$2" ]]; then
    echo "ok    $1 -> $got  ($3)"
  else
    echo "FEHLER $1 -> $got, erwartet $2  ($3)"
    fail=1
  fi
}

check /                    200 "Weboberfläche"
check /assets/app.js       200 "Statische Dateien"
check "/api/v1/cves?size=1" 200 "API liest aus PostgreSQL"
check /api/v1/overview     200 "Kennzahlen und Statusanzeige der Oberfläche"
check /v3/api-docs         200 "OpenAPI-Beschreibung"
check /actuator/health     404 "Actuator ist von außen nicht erreichbar"
check /api/v1/admin/ingest-runs 403 "Admin-Endpunkt nur mit API-Key"
check /api/v1/admin/notifications 403 "Benachrichtigungen nur mit Zugang"
exit "$fail"
