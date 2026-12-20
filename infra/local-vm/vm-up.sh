#!/usr/bin/env bash
# Legt eine Ubuntu-VM mit Multipass an: der "Server" für Phase 7, nur eben auf deinem Mac.
# Danach richtet "make ansible" die VM genauso ein wie später einen echten Server.
#
#   brew install --cask multipass
#   make vm-up               # oder: VM_MEMORY=12G make vm-up
set -euo pipefail
cd "$(dirname "$0")"

VM_NAME="${VM_NAME:-threatlake}"
VM_CPUS="${VM_CPUS:-4}"
VM_MEMORY="${VM_MEMORY:-10G}"   # der ganze Stack braucht rund 7 GB
VM_DISK="${VM_DISK:-40G}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519.pub}"

command -v multipass >/dev/null || { echo "Multipass fehlt: brew install --cask multipass" >&2; exit 1; }
if [[ ! -f "$SSH_KEY" ]]; then
  echo "Kein SSH-Schlüssel unter $SSH_KEY. Anlegen mit: ssh-keygen -t ed25519" >&2
  exit 1
fi

if multipass info "$VM_NAME" >/dev/null 2>&1; then
  echo "VM $VM_NAME existiert schon."
else
  cloud_init="$(mktemp)"
  trap 'rm -f "$cloud_init"' EXIT
  key="$(cat "$SSH_KEY")"
  sed "s|__SSH_PUBLIC_KEY__|${key}|" cloud-init.yaml.tpl > "$cloud_init"
  multipass launch 24.04 --name "$VM_NAME" --cpus "$VM_CPUS" --memory "$VM_MEMORY" \
    --disk "$VM_DISK" --cloud-init "$cloud_init" --timeout 600
fi

ip="$(multipass info "$VM_NAME" | awk '/IPv4/ {print $2; exit}')"
cat > ../ansible/inventory.ini <<INV
# Erzeugt von infra/local-vm/vm-up.sh – nicht einchecken
[k3s]
${VM_NAME} ansible_host=${ip} ansible_user=deploy

[k3s:vars]
deploy_host=${ip}
INV
chmod 600 ../ansible/inventory.ini

echo
echo "VM bereit: ${ip}"
echo "  SSH:     ssh deploy@${ip}"
echo "  Weiter:  make vm-images && make ansible"
