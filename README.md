# threatlake

Threat-Intelligence-Datenplattform: sammelt Schwachstellen- und Bedrohungsdaten aus öffentlichen Quellen (NVD, CISA KEV, EPSS, abuse.ch ThreatFox), speichert sie geprüft und ohne Duplikate in PostgreSQL und historisiert in einem Data Lake auf Apache Iceberg und macht sie per REST-API und Volltextsuche abfragbar.

ThreatLake beantwortet Fragen wie:

- Welche aktiv ausgenutzten Schwachstellen betreffen Hersteller X, sortiert nach Ausnutzungswahrscheinlichkeit?
- Ist diese IP, Domain oder dieser Datei-Hash als Indikator bekannt, und zu welcher Malware-Familie gehört er?
- Wie hat sich die Zahl kritischer CVEs pro Monat entwickelt, und wie sah der Datenstand vor 30 Tagen aus?

> Status: v0.1 – Collector, PostgreSQL, Iceberg-Lake mit Trino, OpenSearch und REST-API laufen lokal mit Docker Compose. Kubernetes, Terraform und Ansible folgen (Phasen 6 und 7, siehe [Issues](https://github.com/SJDSTO/threatlake/issues)).

## Architektur

```mermaid
flowchart LR
  Q[NVD · KEV · EPSS · ThreatFox] --> C[Python-Collector]
  C --> P[(PostgreSQL)]
  C --> B[(Iceberg bronze)] --> S[(silver / gold)]
  P --> O[(OpenSearch)]
  P --> A[REST-API]
  O --> A
  S --> T[Trino] --> A
```

- Überblick und Datenfluss: [docs/architecture.md](docs/architecture.md)
- Architekturentscheidungen: [docs/adr/](docs/adr/)

| Ordner | Inhalt |
|---|---|
| `collectors/` | Python 3.12+: Collector, Lake-Writer (PyIceberg), Indexer, CLI `threatlake` |
| `api/` | Java 25, Spring Boot 4.2: REST-API, Flyway-Migrationen unter `src/main/resources/db/migration`, Weboberfläche unter `src/main/resources/static` (ohne Build-Schritt und ohne CDN) |
| `lake/sql/` | Trino-SQL für Silver, Gold und Wartung; `lake/queries/` Beispielabfragen und Time Travel |
| `search/` | OpenSearch-Mappings und Beispielabfragen |
| `deploy/compose/` | Docker Compose für den lokalen Betrieb |

## Schnellstart

Voraussetzungen: Docker mit Compose, [uv](https://docs.astral.sh/uv/), rund 8 GB freier Arbeitsspeicher für Docker. Für die Tests der API zusätzlich Java 25.

```bash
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

`make ingest` regelmäßig laufen lassen (z. B. stündlich per cron): ThreatFox liefert höchstens 7 Tage, ältere Einträge hält nur ThreatLake selbst. Ohne `ABUSECH_AUTH_KEY` überspringt `run all` ThreatFox mit einer Warnung.

Die Collector laufen auch als Container: `docker compose -f deploy/compose/docker-compose.yml --env-file .env run --rm collectors run all`.

## Die drei Fragen per API

```bash
# 1) Aktiv ausgenutzte Schwachstellen eines Herstellers, nach EPSS sortiert
curl -s 'localhost:8080/api/v1/vendors/Microsoft/exploited?size=10'

# 2) Ist dieser Indikator bekannt? Eine IP trifft auch IP:Port, eine Domain auch URLs darauf.
curl -s 'localhost:8080/api/v1/iocs/lookup?value=203.0.113.45'
curl -s 'localhost:8080/api/v1/iocs/search?q=lokbit'          # unscharf: findet LockBit

# 3) Kritische CVEs pro Monat – heute und mit dem Datenstand vor 30 Tagen (Iceberg Time Travel)
curl -s 'localhost:8080/api/v1/stats/cves-per-month?severity=CRITICAL'
curl -s "localhost:8080/api/v1/stats/cves-per-month?severity=CRITICAL&asOf=$(date -u -d '-30 days' +%F)"
```

Weitere Endpunkte: `GET /api/v1/overview` (Kennzahlen für die Weboberfläche), `GET /api/v1/cves` (Filter `vendor`, `severity`, `kev`, `minEpss`, `sort`), `GET /api/v1/cves/{id}`, `GET /api/v1/cves/{id}/epss-history`, `GET /api/v1/cves/search?q=`, `GET /api/v1/stats/lake-snapshots`, `GET /api/v1/admin/ingest-runs` (nur mit Header `X-API-Key`). Fehler kommen einheitlich als Problem Details (RFC 9457). Indikatoren gibt die API entschärft aus (`hxxp://`, `[.]`).

Beispiel für SQL direkt in PostgreSQL, „Top 10 der ausgenutzten CVEs nach EPSS“:

```sql
SELECT k.cve_id, k.vendor, k.product, c.cvss_score, e.score AS epss, k.date_added
FROM kev k
JOIN cve c USING (cve_id)
JOIN epss_latest e USING (cve_id)
ORDER BY e.score DESC
LIMIT 10;
```

Weitere Lake-Abfragen stehen in [lake/queries/examples.sql](lake/queries/examples.sql) und [lake/queries/time_travel.sql](lake/queries/time_travel.sql).

## Entwicklung

```bash
make test      # Python (pytest, respx, Testcontainers) und Java (JUnit, Testcontainers, JaCoCo)
make lint      # Ruff
```

Unit-Tests rufen nie die echten APIs auf, sondern nutzen aufgezeichnete Antworten aus `collectors/tests/fixtures`. Integrationstests starten PostgreSQL per Testcontainers und brauchen Docker.

## Datenquellen und Nutzungsbedingungen

ThreatLake verarbeitet nur öffentlich publizierte Daten und führt keine aktiven Scans durch. Indikatoren sind feindliche Daten: der Collector ruft nie eine URL oder Domain aus einem Feed auf, er speichert sie nur als Text.

| Quelle | Inhalt | Zugang | Abruf | Nutzungsbedingungen |
|---|---|---|---|---|
| [NVD CVE API 2.0](https://nvd.nist.gov/developers/vulnerabilities) | CVEs mit CVSS und betroffenen Produkten (CPE) | kostenloser Key ([beantragen](https://nvd.nist.gov/developers/request-an-api-key)); ohne Key 5 Anfragen je 30 s | alle 2 h | [NVD Terms of Use](https://nvd.nist.gov/developers/terms-of-use): Hinweis „This product uses the NVD API but is not endorsed or certified by the NVD.“ |
| [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | aktiv ausgenutzte Schwachstellen | kein Key | täglich | gemeinfrei (US-Regierung); Spiegel auf GitHub über `KEV_URL` möglich |
| [FIRST EPSS](https://www.first.org/epss/) | Ausnutzungswahrscheinlichkeit je CVE (30 Tage) | kein Key | täglich | frei nutzbar, Quellenangabe erbeten (siehe [first.org/epss](https://www.first.org/epss/)) |
| [abuse.ch ThreatFox](https://threatfox.abuse.ch/) | Indikatoren (IP:Port, Domain, URL, Hash) mit Malware-Familie | kostenloser Auth-Key ([auth.abuse.ch](https://auth.abuse.ch/)) | stündlich | [abuse.ch Terms of Use](https://abuse.ch/terms-of-use/) |

EPSS wird zunächst für alle KEV-Einträge und für CVEs der letzten 12 Monate mit CVSS ab 7 geholt (einstellbar über `EPSS_RECENT_MONTHS` und `EPSS_MIN_CVSS`).

## Roadmap

Phasen und Aufgaben stehen als Issues mit den Labels `phase-0` bis `phase-8` im Repo. Nächste Schritte: vollständige CI/CD-Pipeline mit Images in GHCR und Trivy (Phase 5), Helm-Chart für k3s (Phase 6), Terraform und Ansible (Phase 7).

## Lizenz

Apache-2.0, siehe [LICENSE](LICENSE).
