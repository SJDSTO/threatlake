#cloud-config
# Wie beim Cloud-Server (infra/terraform/main.tf): Benutzer "deploy" mit deinem SSH-Schlüssel.
# So arbeitet Ansible von Anfang an ohne root, und die Härtung sperrt dich nicht aus.
users:
  - default
  - name: deploy
    groups: sudo
    shell: /bin/bash
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    ssh_authorized_keys:
      - __SSH_PUBLIC_KEY__
package_update: true
packages: [python3]
