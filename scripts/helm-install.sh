#!/usr/bin/env bash
# Installiert oder aktualisiert ThreatLake im aktuellen Kubernetes-Kontext (lokal: k3d).
# API-Keys für NVD und abuse.ch kommen aus .env, falls vorhanden. Alle Passwörter erzeugt
# der Chart selbst und legt sie im Secret threatlake-secrets ab.
#   scripts/helm-install.sh [zusätzliche helm-Argumente]
set -euo pipefail
cd "$(dirname "$0")/.."

CHART=deploy/helm/threatlake
NAMESPACE="${NAMESPACE:-threatlake}"

args=()
if [[ -f .env ]]; then
  # nur die beiden Schlüssel lesen, nicht die ganze Datei ausführen
  nvd="$(grep -E '^NVD_API_KEY=' .env | cut -d= -f2- || true)"
  abusech="$(grep -E '^ABUSECH_AUTH_KEY=' .env | cut -d= -f2- || true)"
  [[ -n "$nvd" ]] && args+=(--set-string "secrets.nvdApiKey=$nvd")
  [[ -n "$abusech" ]] && args+=(--set-string "secrets.abusechAuthKey=$abusech")
fi

helm upgrade --install threatlake "$CHART" \
  --namespace "$NAMESPACE" --create-namespace \
  -f "$CHART/values-local.yaml" \
  ${args[@]+"${args[@]}"} "$@" \
  --wait --timeout 20m

kubectl -n "$NAMESPACE" get pods
