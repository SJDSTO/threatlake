# ThreatLake

[![ci](https://github.com/SJDSTO/threatlake/actions/workflows/ci.yml/badge.svg)](https://github.com/SJDSTO/threatlake/actions/workflows/ci.yml) [![build](https://github.com/SJDSTO/threatlake/actions/workflows/build.yml/badge.svg)](https://github.com/SJDSTO/threatlake/actions/workflows/build.yml) [![Release](https://img.shields.io/github/v/release/SJDSTO/threatlake?label=Release)](https://github.com/SJDSTO/threatlake/releases) [![Lizenz](https://img.shields.io/badge/Lizenz-Apache--2.0-blue)](LICENSE)

Datenplattform für Bedrohungsinformationen: CVEs, aktiv ausgenutzte Schwachstellen,
Ausnutzungswahrscheinlichkeit und Indikatoren an einem Ort, per REST-API, Volltextsuche und SQL abfragbar.

ThreatLake sammelt öffentliche Sicherheitsdaten aus NVD, CISA KEV, FIRST EPSS und abuse.ch ThreatFox,
speichert sie geprüft und ohne Duplikate in PostgreSQL, historisiert sie in einem Data Lake auf Apache Iceberg
und macht sie über eine Weboberfläche, eine REST-API und OpenSearch durchsuchbar. Alles läuft lokal auf
einem Rechner mit Docker, ohne Cloud-Konto und ohne laufende Kosten.

## Was es kann

ThreatLake beantwortet drei Fragen, für die man sonst vier Webseiten und eine Tabellenkalkulation braucht:

1. **Welche aktiv ausgenutzten Schwachstellen betreffen Hersteller X, sortiert nach Ausnutzungswahrscheinlichkeit?**
   KEV sagt, *dass* eine Lücke ausgenutzt wird, EPSS, *wie wahrscheinlich* es in den nächsten 30 Tagen ist.
2. **Ist diese IP, Domain oder dieser Datei-Hash als Indikator bekannt, und zu welcher Malware-Familie gehört er?**
   Eine IP trifft auch `IP:Port`, eine Domain auch URLs darauf, und die Suche verzeiht Tippfehler („lokbit“ findet LockBit).
3. **Wie hat sich die Zahl kritischer CVEs pro Monat entwickelt, und wie sah der Datenstand vor 30 Tagen aus?**
   Iceberg Time Travel zeigt, was ThreatLake an einem früheren Tag wusste.

![Überblick der Weboberfläche](docs/img/ueberblick.png)

## Architektur

```mermaid
flowchart LR
  Q[NVD · KEV · EPSS · ThreatFox] --> C[Python-Collector]
  C --> P[(PostgreSQL)]
  C --> B[(Iceberg bronze)] --> S[(silver / gold)]
  P --> O[(OpenSearch)]
  P --> A[REST-API + Weboberfläche]
  O --> A
  S --> T[Trino] --> A
  A --> U[Nutzer]
```

Python-Collector holen die Daten aus vier öffentlichen Quellen, prüfen jeden Datensatz und schreiben ihn
zweimal: aktuell und ohne Duplikate nach PostgreSQL und unverändert als Rohdaten in die Bronze-Schicht des
Iceberg-Lakes. Trino baut daraus bereinigte Silver- und auswertbare Gold-Tabellen; jeder Lauf ist ein
Snapshot, zu dem man zurückspringen kann. Ein Indexer überträgt CVEs und Indikatoren nach OpenSearch für die
unscharfe Volltextsuche. Eine Spring-Boot-API beantwortet die Fragen aus der jeweils passenden Quelle:
schnelle Abfragen aus PostgreSQL, Suche aus OpenSearch, Statistik und Zeitreise aus Trino. Dieselben
Container laufen mit Docker Compose oder als Helm-Chart auf k3s.

Mehr dazu in [docs/architecture.md](docs/architecture.md) und, in einfachen Worten, in
[docs/komponenten.md](docs/komponenten.md).

| Ordner | Inhalt |
|---|---|
| `collectors/` | Python 3.12+: Collector, Lake-Writer (PyIceberg), Indexer, CLI `threatlake` |
| `api/` | Java 25, Spring Boot 4.2: REST-API, Flyway-Migrationen unter `src/main/resources/db/migration`, Weboberfläche unter `src/main/resources/static` (ohne Build-Schritt und ohne CDN) |
| `lake/sql/` | Trino-SQL für Silver, Gold und Wartung; `lake/queries/` Beispielabfragen und Time Travel |
| `search/` | OpenSearch-Mappings und Beispielabfragen |
| `deploy/compose/` | Docker Compose für den lokalen Betrieb |
| `deploy/helm/threatlake/` | Helm-Chart für Kubernetes (k3s): Datendienste, API, Collector als CronJobs, Ingress, NetworkPolicies |
| `infra/ansible/` | Ansible-Rollen `common`, `hardening`, `k3s`, `deploy` für einen Ubuntu-Server (lokal: Multipass-VM) |
| `infra/local-vm/` | Multipass-VM als lokaler „Server“ |
| `infra/terraform/` | optional: Cloud-Server bei Hetzner als Code (lokal nicht nötig) |
| `.github/` | CI (Tests, Lint, Secret-Scan, Helm-Testlauf), Image-Build mit Trivy, Releases, Dependabot |

## Schnellstart

Voraussetzungen: Docker mit Compose, [uv](https://docs.astral.sh/uv/), rund 8 GB freier Arbeitsspeicher für Docker. Für die Tests der API zusätzlich Java 25.

```bash
git clone https://github.com/SJDSTO/threatlake.git && cd threatlake
make env       # legt .env mit Zufallswerten an
#   danach in .env eintragen: NVD_API_KEY und ABUSECH_AUTH_KEY (beide kostenlos, siehe unten)
make up        # startet PostgreSQL, SeaweedFS, Lakekeeper, Trino, OpenSearch und die API, richtet den Lake ein
make nvd-full  # einmalig: alle rund 300.000 CVEs laden (mit API-Key ca. 15 Minuten)
make ingest    # KEV, EPSS, ThreatFox und NVD-Änderungen holen, Silver/Gold bauen, Suchindex füllen
```

Danach:

- Weboberfläche: <http://localhost:8080> – Überblick, die drei Fragen mit Formularen, CVE-Details, Zeitreise und ein Glossar. Jedes **?** öffnet eine Erklärung des Begriffs daneben.
- Swagger UI: <http://localhost:8080/swagger-ui.html>
- Trino-CLI: `make trino`
- Alle Befehle: `make help`

`make ingest` regelmäßig laufen lassen (z. B. stündlich per cron): ThreatFox liefert höchstens 7 Tage, ältere Einträge hält nur ThreatLake selbst. Nach einer Pause holt der nächste Lauf bis zu 7 Tage nach. Ohne `ABUSECH_AUTH_KEY` überspringt `run all` ThreatFox mit einer Warnung.

Die Collector laufen auch als Container: `docker compose -f deploy/compose/docker-compose.yml --env-file .env run --rm collectors run all`.

`make up` richtet auch eine tägliche Sicherung nach `~/ThreatLake-Backups` ein, `make restore` holt sie zurück
(siehe [docs/backup.md](docs/backup.md)).

Auf Wunsch meldet ThreatLake per E-Mail, wenn eine Lücke deiner Hersteller neu als ausgenutzt gilt. `make settings`
öffnet die Seite dafür (siehe [docs/benachrichtigungen.md](docs/benachrichtigungen.md)).

Bei Problemen hilft das [Runbook](docs/runbook.md).

## Beispiele

### Die drei Fragen per REST-API

```bash
# 1) Aktiv ausgenutzte Schwachstellen eines Herstellers, nach EPSS sortiert
curl -s 'localhost:8080/api/v1/vendors/Microsoft/exploited?size=10'

# 2) Ist dieser Indikator bekannt? Eine IP trifft auch IP:Port, eine Domain auch URLs darauf.
curl -s 'localhost:8080/api/v1/iocs/lookup?value=203.0.113.45'
curl -s 'localhost:8080/api/v1/iocs/search?q=lokbit'          # unscharf: findet LockBit

# 3) Kritische CVEs pro Monat – heute und mit dem Datenstand vor 30 Tagen (Iceberg Time Travel)
curl -s 'localhost:8080/api/v1/stats/cves-per-month?severity=CRITICAL'
curl -s "localhost:8080/api/v1/stats/cves-per-month?severity=CRITICAL&asOf=$(date -u -v-30d +%F)"   # macOS
curl -s "localhost:8080/api/v1/stats/cves-per-month?severity=CRITICAL&asOf=$(date -u -d '-30 days' +%F)"  # Linux
```

Weitere Endpunkte: `GET /api/v1/overview` (Kennzahlen für die Weboberfläche), `GET /api/v1/cves` (Filter `vendor`, `severity`, `kev`, `minEpss`, `sort`), `GET /api/v1/cves/{id}`, `GET /api/v1/cves/{id}/epss-history`, `GET /api/v1/cves/search?q=`, `GET /api/v1/stats/lake-snapshots`, `GET /api/v1/admin/ingest-runs` (nur mit Header `X-API-Key`). Fehler kommen einheitlich als Problem Details (RFC 9457). Indikatoren gibt die API entschärft aus (`hxxp://`, `[.]`).

Weitere Endpunkte: `GET /api/v1/overview` (Kennzahlen für die Weboberfläche), `GET /api/v1/cves` (Filter `vendor`, `severity`, `kev`, `minEpss`, `sort`), `GET /api/v1/cves/{id}`, `GET /api/v1/cves/{id}/epss-history`, `GET /api/v1/cves/search?q=`, `GET /api/v1/stats/lake-snapshots`, `GET /api/v1/admin/ingest-runs` (nur mit Header `X-API-Key`). Fehler kommen einheitlich als Problem Details (RFC 9457). Indikatoren gibt die API entschärft aus (`hxxp://`, `[.]`).

### SQL in PostgreSQL

„Top 10 der ausgenutzten CVEs nach EPSS“:

```sql
SELECT k.cve_id, k.vendor, k.product, c.cvss_score, e.score AS epss, k.date_added
FROM kev k
JOIN cve c USING (cve_id)
JOIN epss_latest e USING (cve_id)
ORDER BY e.score DESC
LIMIT 10;
```

### Trino und Time Travel im Lake

```bash
make trino     # öffnet die Trino-CLI mit dem Katalog "lake"
```

```sql
-- Welche Datenstände (Snapshots) gibt es?
SELECT snapshot_id, committed_at, operation
FROM lake.silver."cve$snapshots"
ORDER BY committed_at DESC;

-- Kritische CVEs pro Monat, wie ThreatLake sie vor 30 Tagen kannte
SELECT CAST(date_trunc('month', published) AS date) AS month, count(*) AS cves
FROM lake.silver.cve FOR TIMESTAMP AS OF current_timestamp - INTERVAL '30' DAY
WHERE cvss_severity = 'CRITICAL'
GROUP BY 1 ORDER BY 1 DESC;
```

Weitere Abfragen: [lake/queries/examples.sql](lake/queries/examples.sql) und
[lake/queries/time_travel.sql](lake/queries/time_travel.sql).

## Betrieb auf Kubernetes und einem Server

ThreatLake läuft bewusst lokal (ADR-007). Für den Betrieb wie in Produktion gibt es zwei Wege, beide ohne
Cloud-Konto: k3s in Docker auf dem Mac und eine Ubuntu-VM, die Ansible wie einen echten Server einrichtet.

```bash
# Kubernetes lokal (k3s in Docker), Voraussetzung: brew install k3d helm kubectl
make down          # Compose-Stack stoppen, damit Port 8080 frei ist
make k3d-up        # Cluster anlegen
make k3d-images    # Images bauen und in den Cluster laden
make helm-install  # Helm-Chart installieren -> http://localhost:8080
make k8s-run JOB=kev

# "Server" lokal: Ubuntu-VM mit Multipass, eingerichtet mit Ansible
make vm-up && make vm-images && make ansible
```

| Thema | Anleitung |
|---|---|
| Helm-Chart auf k3d | [docs/kubernetes-lokal.md](docs/kubernetes-lokal.md) |
| Multipass-VM mit Ansible, später eigener Server | [docs/server-lokal.md](docs/server-lokal.md) |
| Workflows, GHCR, Releases | [docs/ci-cd.md](docs/ci-cd.md) |
| Sicherung und Wiederherstellung | [docs/backup.md](docs/backup.md) |
| E-Mail-Benachrichtigungen | [docs/benachrichtigungen.md](docs/benachrichtigungen.md) |
| Betrieb und Fehlersuche | [docs/runbook.md](docs/runbook.md) |

Jeder Push auf `main` baut geprüfte Multi-Arch-Images (`ghcr.io/sjdsto/threatlake-api` und
`-collectors`), jeder Tag `v*` zusätzlich ein GitHub-Release mit gepacktem Helm-Chart.
Ein eigener Server ist vorbereitet (`infra/terraform/`, optional), wird für den Betrieb aber nicht gebraucht.

## Sicherheit

ThreatLake speichert feindliche Daten und hält Zugangsdaten zu vier Diensten. Das
[Sicherheitskonzept](docs/security.md) ordnet jeder STRIDE-Kategorie eine konkrete Maßnahme zu, etwa
API-Key mit Vergleich in konstanter Zeit, nur an `127.0.0.1` gebundene Ports, NetworkPolicies, Container
ohne root mit schreibgeschütztem Dateisystem, Trivy und auf Commit-SHA gepinnte Actions.
Sicherheitslücken bitte vertraulich melden, siehe [SECURITY.md](SECURITY.md).

## Entscheidungen

| ADR | Entscheidung in einem Satz |
|---|---|
| [001](docs/adr/001-iceberg-als-lake-format.md) | Apache Iceberg als Tabellenformat, weil es Time Travel und Schema-Evolution ohne Spark bietet. |
| [002](docs/adr/002-lakekeeper-und-time-travel.md) | Lakekeeper als REST-Katalog; Time Travel auf der Silver-Schicht, damit Datenstände vergleichbar bleiben. |
| [003](docs/adr/003-postgresql-und-opensearch.md) | PostgreSQL für exakte, schnelle Abfragen und OpenSearch für unscharfe Volltextsuche nebeneinander. |
| [004](docs/adr/004-jdbcclient-statt-jpa.md) | JdbcClient statt JPA in der API, weil die Abfragen SQL-lastig und rein lesend sind. |
| [005](docs/adr/005-k3s-statt-verwaltetem-kubernetes.md) | k3s statt EKS/AKS/GKE: lokal ohne Kosten, später auf einem einzelnen eigenen Server. |
| [006](docs/adr/006-eigene-templates-statt-operatoren.md) | Eigene Helm-Templates statt Operatoren und fremder Sub-Charts, damit alles nachvollziehbar bleibt. |
| [007](docs/adr/007-lokal-zuerst.md) | Lokal zuerst: Multipass-VM mit Ansible statt Cloud-Server. |
| [008](docs/adr/008-seaweedfs-statt-minio.md) | SeaweedFS statt MinIO als S3-Speicher, wegen Lizenz und Zukunft der freien Version. |
| [009](docs/adr/009-geheimnisse.md) | Geheimnisse nie im Repo: `.env` lokal, Kubernetes-Secret mit Zufallswerten oder `existingSecret`. |
| [010](docs/adr/010-monorepo.md) | Ein Repo für alle Bausteine, damit eine Änderung ein Pull Request und eine Version ist. |

## Entwicklung

```bash
make test      # Python (pytest, respx, Testcontainers) und Java (JUnit, Testcontainers, JaCoCo)
make lint      # Ruff
```

Unit-Tests rufen nie die echten APIs auf, sondern nutzen aufgezeichnete Antworten aus `collectors/tests/fixtures`. Integrationstests starten PostgreSQL und Trino per Testcontainers und brauchen Docker.

## Datenquellen und Nutzungsbedingungen

ThreatLake verarbeitet nur öffentlich publizierte Daten und führt keine aktiven Scans durch. Indikatoren sind feindliche Daten: der Collector ruft nie eine URL oder Domain aus einem Feed auf, er speichert sie nur als Text.

| Quelle | Inhalt | Zugang | Abruf | Nutzungsbedingungen |
|---|---|---|---|---|
| [NVD CVE API 2.0](https://nvd.nist.gov/developers/vulnerabilities) | CVEs mit CVSS und betroffenen Produkten (CPE) | kostenloser Key ([beantragen](https://nvd.nist.gov/developers/request-an-api-key)); ohne Key 5 Anfragen je 30 s | alle 2 h | [NVD Terms of Use](https://nvd.nist.gov/developers/terms-of-use): Hinweis „This product uses the NVD API but is not endorsed or certified by the NVD.“ |
| [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | aktiv ausgenutzte Schwachstellen | kein Key | täglich | gemeinfrei (US-Regierung); Spiegel auf GitHub über `KEV_URL` möglich |
| [FIRST EPSS](https://www.first.org/epss/) | Ausnutzungswahrscheinlichkeit je CVE (30 Tage) | kein Key | täglich | frei nutzbar, Quellenangabe erbeten (siehe [first.org/epss](https://www.first.org/epss/)) |
| [abuse.ch ThreatFox](https://threatfox.abuse.ch/) | Indikatoren (IP:Port, Domain, URL, Hash) mit Malware-Familie | kostenloser Auth-Key ([auth.abuse.ch](https://auth.abuse.ch/)) | stündlich | [abuse.ch Terms of Use](https://abuse.ch/terms-of-use/) |

EPSS wird zunächst für alle KEV-Einträge und für CVEs der letzten 12 Monate mit CVSS ab 7 geholt (einstellbar über `EPSS_RECENT_MONTHS` und `EPSS_MIN_CVSS`).

## Versionen

Änderungen stehen im [CHANGELOG](CHANGELOG.md), Downloads und Helm-Chart unter
[Releases](https://github.com/SJDSTO/threatlake/releases). ThreatLake folgt [Semantic Versioning](https://semver.org/lang/de/).

## Lizenz

Apache-2.0, siehe [LICENSE](LICENSE). This product uses the NVD API but is not endorsed or certified by the NVD.
