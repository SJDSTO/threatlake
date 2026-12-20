# Die Bausteine für Betrieb und Automatisierung – einfach erklärt

ThreatLake selbst (Collector, Datenbanken, Lake, Suche, API) läuft schon mit Docker Compose. Die Phasen 5
bis 7 beantworten eine andere Frage: **Wie kommt das Programm zuverlässig, geprüft und wiederholbar auf einen
Rechner, ohne dass jemand von Hand Befehle tippt?**

Ein Vergleich hilft: ThreatLake ist ein Restaurant.

| Baustein | Im Restaurant | In ThreatLake |
|---|---|---|
| Docker-Image | ein fertig vorbereitetes, versiegeltes Gericht | API und Collector samt allem, was sie zum Laufen brauchen |
| CI/CD (GitHub Actions) | die Qualitätskontrolle in der Küche | prüft jeden Code-Stand und baut die Images automatisch |
| GHCR | das Kühlhaus | Lager für die fertigen Images |
| Kubernetes / k3s | der Küchenchef | startet alles, startet Abgestürztes neu, verteilt Speicher |
| Helm | die Rezeptmappe | beschreibt in einer Datei, was wie laufen soll |
| Ansible | die Checkliste zum Einrichten der Küche | richtet einen Linux-Server ein, immer gleich |
| Terraform | der Mietvertrag für das Gebäude | bestellt einen Server bei einem Cloud-Anbieter |

## 1. CI/CD auf GitHub – „Bauen, testen, veröffentlichen“

**Was es ist.** CI heißt *Continuous Integration*, CD *Continuous Delivery*. GitHub Actions führt bei
bestimmten Ereignissen (Pull Request, Merge, Tag) automatisch Skripte auf Servern von GitHub aus.

**Was es in ThreatLake macht.**

| Workflow | Wann | Was |
|---|---|---|
| `ci` | jeder Pull Request und jeder Push auf `main` | Ruff, Secret-Scan (gitleaks), Python- und Java-Tests, Compose-Prüfung, Helm-Lint, ein **kompletter Testlauf des Helm-Charts auf k3d**, Terraform- und Ansible-Prüfung |
| `build` | Pull Request (nur bauen), `main` und Tags (bauen und veröffentlichen) | Docker-Images für API und Collector, für Intel/AMD (amd64) und Apple-Chip/ARM (arm64), Sicherheits-Scan mit **Trivy**, Upload nach **GHCR** |
| `release` | Tag `v1.2.3` | GitHub-Release mit Release Notes und gepacktem Helm-Chart |
| Dependabot | wöchentlich | Pull Requests für neue Versionen von Bibliotheken, Images und Actions |

**Warum nötig.** Ohne CI merkt man Fehler erst, wenn etwas kaputt ist. Mit CI kann ein Pull Request mit
rotem Test nicht gemergt werden, und jedes Image ist nachweislich aus geprüftem Code gebaut. Trivy findet
bekannte Lücken in den Images, bevor sie jemand nutzt. Für eine Stelle in der IT-Sicherheit zeigt das:
*Sicherheit ist Teil des Prozesses, nicht ein Schritt am Ende.*

**Begriffe.**
- **Docker-Image**: ein Paket aus Programm, Laufzeit (Java bzw. Python) und Bibliotheken. Läuft überall gleich.
- **GHCR** (GitHub Container Registry): Ablage für Images unter `ghcr.io/sjdsto/threatlake-api`.
- **Multi-Arch**: dasselbe Image für zwei Prozessorarten; dein Mac nutzt arm64, viele Server amd64.

## 2. Kubernetes mit k3s und Helm – „Die Plattform betreiben“

**Was es ist.**
- **Kubernetes** ist ein Betriebssystem für Container. Du sagst, *was* laufen soll („eine API, eine
  Datenbank mit 5 GB Speicher, jede Stunde ein Collector-Lauf“), Kubernetes sorgt dafür, *dass* es läuft.
  Stürzt etwas ab, startet es neu.
- **k3s** ist ein vollwertiges, aber schlankes Kubernetes in einer einzigen Datei. Ideal für einen Server
  oder einen Laptop.
- **k3d** startet k3s in Docker. So hast du auf dem Mac in einer Minute einen echten Cluster.
- **Helm** ist der Paketmanager für Kubernetes. Ein **Chart** ist eine Vorlage mit allen Bausteinen; über
  **Values** (`values.yaml`) stellst du sie ein, z. B. Speichergrößen oder Zeitpläne.

**Was es in ThreatLake macht.** Der Chart `deploy/helm/threatlake` beschreibt die ganze Plattform:

| Teil | Kubernetes-Objekt | Aufgabe |
|---|---|---|
| PostgreSQL, SeaweedFS, OpenSearch | StatefulSet mit Volume | Daten, die einen Neustart überleben |
| Lakekeeper, Trino, API | Deployment | Dienste ohne eigene Daten, beliebig neu startbar |
| Collector (NVD, KEV, EPSS, ThreatFox, Index, Transform, Wartung) | CronJob | regelmäßige Läufe nach Zeitplan, ersetzt `cron` + `make ingest` |
| Lake-Einrichtung | Job (Helm-Hook) | Bucket, Warehouse und Bronze-Tabelle nach jeder Installation |
| Zugang von außen | Ingress (Traefik) | nur Weboberfläche, API und Swagger; Datenbanken bleiben intern |
| Netzregeln | NetworkPolicies | jeder Dienst ist nur für die Dienste erreichbar, die ihn brauchen |
| Passwörter | Secret | beim ersten Installieren zufällig erzeugt |

**Warum nötig.** Docker Compose ist für einen Entwickler-Laptop gemacht. Kubernetes bringt, was im Betrieb
zählt: automatische Neustarts, Gesundheitsprüfungen, Zeitpläne, Netztrennung, Grenzen für Speicher und CPU
und Updates ohne Handarbeit (`helm upgrade`). Derselbe Chart läuft auf dem Laptop (k3d), in einer VM und
später auf einem Server.

## 3. Ansible und Terraform – „Server und Installation automatisieren“

**Was es ist.**
- **Ansible** verbindet sich per SSH mit einem Linux-Rechner und bringt ihn in einen beschriebenen Zustand:
  Updates, Firewall, SSH-Härtung, k3s, ThreatLake. Die Beschreibung (`infra/ansible`) ist lesbar wie eine
  Checkliste. Ansible ist **idempotent**: Ein zweiter Lauf ändert nichts mehr (`changed=0`).
- **Terraform** beschreibt Infrastruktur bei einem Cloud-Anbieter (Server, Firewall, SSH-Schlüssel) als Code.
  `terraform apply` bestellt sie, `terraform destroy` löscht alles wieder.

**Was es in ThreatLake macht.**

| Rolle (Ansible) | Aufgabe |
|---|---|
| `common` | Systemupdates, Grundpakete, Zeitzone, Kernel-Einstellung für OpenSearch |
| `hardening` | SSH nur mit Schlüssel und ohne root, Firewall (ufw) mit nur 22/80/443, fail2ban, automatische Sicherheitsupdates |
| `k3s` | k3s und Helm in festen Versionen installieren |
| `deploy` | Images laden und den Helm-Chart ausrollen |

**Warum nötig.** Einen Server von Hand einzurichten dauert Stunden und gelingt nie zweimal gleich. Mit
Ansible ist er in Minuten fertig, gehärtet und dokumentiert, und jede Änderung ist im Git-Verlauf sichtbar.
Terraform macht dasselbe für die Bestellung des Servers: Ein Befehl erzeugt ihn, einer räumt alles ab, damit
keine Kosten weiterlaufen.

## Was läuft wo?

| | Läuft lokal auf dem Mac | Braucht einen Cloud-Server |
|---|---|---|
| CI/CD | läuft auf GitHub, kostenlos für öffentliche Repos | nein |
| k3s + Helm | ja, mit k3d (`make k3d-up`) | nein |
| Ansible | ja, gegen eine Ubuntu-VM mit Multipass (`make vm-up`) | nein |
| Terraform | Code prüfen ja (`make infra-plan`), Server anlegen nein | ja, nur für `terraform apply` |

Der Cloud-Server ist bewusst **noch nicht** Teil des Projekts. Wenn ThreatLake fertig ist, ersetzt ein
eigener Server die Multipass-VM: dieselben Ansible-Rollen, derselbe Chart. Terraform bestellt ihn auf Wunsch
bei Hetzner; für einen selbst gehosteten Server genügt es, seine IP in `infra/ansible/inventory.ini`
einzutragen.

## Weiterlesen

- [Kubernetes lokal mit k3d](kubernetes-lokal.md)
- [Server lokal: Multipass-VM mit Ansible](server-lokal.md)
- [CI/CD im Detail](ci-cd.md)
- [Runbook für den Betrieb](runbook.md)
