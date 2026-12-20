#!/usr/bin/env bash
# Baut API- und Collector-Image für die Architektur der VM und speichert sie als Dateien.
# Die Rolle "deploy" lädt sie in k3s, so braucht die VM keine Container-Registry.
# (Alternative: Images aus GHCR, siehe infra/ansible/group_vars/all.yml)
set -euo pipefail
cd "$(dirname "$0")/../.."

case "$(uname -m)" in
  arm64|aarch64) platform=linux/arm64 ;;
  *)             platform=linux/amd64 ;;
esac
out=infra/ansible/files/images
mkdir -p "$out"

docker build --platform "$platform" -t threatlake-api:local api
docker build --platform "$platform" -f collectors/Dockerfile -t threatlake-collectors:local .
docker save -o "$out/threatlake-api.tar" threatlake-api:local
docker save -o "$out/threatlake-collectors.tar" threatlake-collectors:local
ls -lh "$out"
