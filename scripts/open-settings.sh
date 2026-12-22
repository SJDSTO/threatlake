#!/usr/bin/env bash
# Öffnet die Einstellungen der Weboberfläche. Der Browser bekommt nicht den Admin-Schlüssel, sondern einen
# Zugang, der nach einer Stunde verfällt.  Üblicher Aufruf: make settings
set -euo pipefail
cd "$(dirname "$0")/.."
base="${THREATLAKE_URL:-http://localhost:8080}"
key="$(sed -n 's/^ADMIN_API_KEY=//p' .env 2>/dev/null | tail -1)"
[[ -n "$key" ]] || { echo "ADMIN_API_KEY fehlt in der .env (siehe make env)." >&2; exit 1; }

# Schlüssel über stdin, damit er nicht in der Prozessliste steht
if ! answer="$(printf 'X-API-Key: %s\n' "$key" | curl -fsS -X POST -H @- "$base/api/v1/admin/session")"; then
  echo "ThreatLake antwortet nicht wie erwartet. Läuft es in der aktuellen Version? Sonst: make up" >&2
  exit 1
fi
token="$(printf '%s' "$answer" | sed -n 's/.*"token":"\([^"]*\)".*/\1/p')"
[[ -n "$token" ]] || { echo "Unerwartete Antwort der API." >&2; exit 1; }

url="$base/#notify?zugang=$token"
if command -v open >/dev/null; then open "$url"
elif command -v xdg-open >/dev/null; then xdg-open "$url"
else echo "Im Browser öffnen: $url"; exit 0
fi
echo "Einstellungen im Browser geöffnet, eine Stunde lang freigeschaltet."
