# ADR-007: Lokal zuerst – Multipass-VM statt Cloud-Server

Status: angenommen
Datum: 2026-12-20

## Kontext
Phase 7 automatisiert Server und Installation. Der Plan sah dafür einen Hetzner-Server vor, der stundenweise
Geld kostet. ThreatLake soll aber vollständig lokal laufen, bis es fertig ist; danach wird es selbst gehostet.

## Entscheidung
Eine Ubuntu-VM mit Multipass auf dem Mac übernimmt die Rolle des Servers. Sie bekommt per cloud-init
denselben Benutzer `deploy` wie ein Cloud-Server, und Ansible richtet sie mit denselben Rollen ein
(`common`, `hardening`, `k3s`, `deploy`). Images kommen als Datei vom Mac, eine Registry ist nicht nötig.
Der Terraform-Code für Hetzner liegt bei, wird in CI nur mit `validate` geprüft und ist für den lokalen
Betrieb nicht erforderlich.

## Alternativen
- Hetzner-Server nur für Demos: echte öffentliche Adresse, aber Kosten und Konto nötig
- Vagrant mit VirtualBox: auf Macs mit Apple-Chip eingeschränkt
- Ansible direkt gegen den k3d-Cluster: zeigt keine Linux-Härtung

## Konsequenzen
+ Keine Kosten, kein Cloud-Konto, alles reproduzierbar auf einem Rechner
+ Wechsel auf einen eigenen Server: nur die IP im Inventar ändern
- Keine öffentliche Demo-Adresse, bis ein Server dazukommt
- Let's Encrypt funktioniert lokal nicht; TLS ist im Chart vorbereitet (`ingress.tls`)
