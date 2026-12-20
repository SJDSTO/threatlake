# Server lokal: Multipass-VM mit Ansible

Phase 7 automatisiert die Einrichtung eines Linux-Servers. Statt einen Cloud-Server zu mieten, übernimmt eine
Ubuntu-VM auf deinem Mac seine Rolle. Ansible behandelt sie genau wie einen echten Server: Wenn ThreatLake
später auf einem eigenen Server läuft, ändert sich nur die IP im Inventar.

```mermaid
flowchart LR
  M[Mac: make vm-images] -->|Images als Datei| A[Ansible]
  A -->|SSH als deploy| V[Ubuntu-VM]
  V --> C[common: Updates]
  C --> H[hardening: SSH, ufw, fail2ban]
  H --> K[k3s + Helm]
  K --> D[deploy: Helm-Chart]
```

## Voraussetzungen

```bash
brew install --cask multipass
brew install ansible
ls ~/.ssh/id_ed25519.pub || ssh-keygen -t ed25519   # SSH-Schlüssel für den Benutzer deploy
```

Die VM bekommt 4 CPU-Kerne, 10 GB Arbeitsspeicher und 40 GB Platte (änderbar, siehe `infra/local-vm/vm-up.sh`).

## Ablauf

```bash
make vm-up         # Ubuntu 24.04 anlegen; cloud-init legt den Benutzer deploy mit deinem Schlüssel an
make vm-images     # API- und Collector-Image bauen und als .tar unter infra/ansible/files/images ablegen
export NVD_API_KEY=… ABUSECH_AUTH_KEY=…   # optional
make ansible       # härten, k3s installieren, ThreatLake ausrollen (10–15 Minuten)
make ansible       # zweiter Lauf: das Ziel ist changed=0
```

Danach öffnest du `http://<IP der VM>/` (die IP zeigt `make vm-up` bzw. `multipass list`).

## Was Ansible tut

| Rolle | Aufgaben |
|---|---|
| `common` | `apt dist-upgrade`, Grundpakete, Zeitzone, `vm.max_map_count` für OpenSearch |
| `hardening` | SSH nur mit Schlüssel, kein root-Login; ufw: eingehend alles zu außer 22, 80, 443 und den k3s-Netzen; fail2ban; automatische Sicherheitsupdates |
| `k3s` | k3s und Helm in festen Versionen, kubeconfig nach `~/.kube/threatlake-vm.yaml` |
| `deploy` | Images in k3s importieren (nur wenn sie sich geändert haben), Chart kopieren, `helm upgrade --install` |

Statt eigener Images kann die VM die Images aus GHCR ziehen: in
[infra/ansible/group_vars/all.yml](../infra/ansible/group_vars/all.yml) `deploy_image_source: registry`
setzen (die GHCR-Pakete müssen dafür öffentlich sein).

## Auf die VM zugreifen

```bash
ssh deploy@<IP>
sudo k3s kubectl -n threatlake get pods

# Vom Mac aus über einen SSH-Tunnel (Port 6443 bleibt in der Firewall zu)
ssh -fNL 6443:127.0.0.1:6443 deploy@<IP>
KUBECONFIG=~/.kube/threatlake-vm.yaml kubectl -n threatlake get pods
```

## Idempotenz und Prüfung

```bash
make ansible-check   # ansible-lint (Profil production) und Syntax-Check; läuft auch in CI
```

Meldet der zweite Lauf noch `changed`, ist eine Aufgabe nicht idempotent. Ausnahme: `apt dist-upgrade`
meldet eine Änderung, wenn zwischen zwei Läufen neue Updates erschienen sind.

## Aufräumen

```bash
make vm-down   # VM und alle Daten löschen
```

## Später: ein echter Server

- **Eigener Server**: IP und Benutzer in `infra/ansible/inventory.ini` eintragen (Vorlage:
  `inventory.example.ini`), optional `deploy_host` mit deinem Domainnamen. Dann `make ansible`.
- **Cloud-Server bei Hetzner**: `infra/terraform` bestellt Server, Firewall und SSH-Schlüssel und schreibt das
  Inventar. Das ist optional und kostet Geld; lokal prüfst du den Code ohne Konto mit `make infra-plan`.
  Für HTTPS mit Let's Encrypt kommen dann cert-manager und `ingress.tls` im Chart dazu.
