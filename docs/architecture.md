# Architektur

ThreatLake sammelt öffentliche Sicherheitsdaten, legt sie historisiert in einem Data Lake ab und macht sie
über eine REST-API und eine Volltextsuche abfragbar.

```mermaid
flowchart LR
  NVD[NVD CVE API] --> C[Python-Collector]
  KEV[CISA KEV] --> C
  EPSS[FIRST EPSS] --> C
  TF[abuse.ch ThreatFox] --> C
  C -- Upsert --> P[(PostgreSQL<br/>Stammdaten, Lauf-Protokoll)]
  C -- Rohdaten, 1 Append je Lauf --> B[(Iceberg bronze<br/>SeaweedFS + Lakekeeper)]
  B -- MERGE via Trino --> S[(silver)] --> G[(gold)]
  P -- Indexer --> O[(OpenSearch<br/>Aliase iocs, cves)]
  P --> A[REST-API<br/>Java 25, Spring Boot]
  O --> A
  S --> T[Trino] --> A
  G --> T
  A --> U[Nutzer: Swagger UI, curl]
```

## Speicher und ihre Aufgaben

| Speicher | Rolle | Warum |
|---|---|---|
| PostgreSQL | Quelle der Wahrheit für die API | Transaktionen, Constraints, schnelle Einzelabfragen |
| Iceberg-Lake (bronze → silver → gold) | vollständige Historie | Time Travel, Schema-Evolution, günstige Analysen mit Trino (ADR-001, ADR-002) |
| OpenSearch | abgeleiteter Suchindex | Teilstring- und unscharfe Suche, jederzeit neu aufbaubar (ADR-003) |

## Datenfluss eines Laufs (`make ingest`)

1. `threatlake run all` holt NVD (inkrementell seit dem letzten erfolgreichen Lauf), KEV, EPSS und ThreatFox.
   Jeder Datensatz wird mit pydantic geprüft und per Upsert in PostgreSQL geschrieben; das Rohobjekt geht
   unverändert in `lake.bronze.raw_records`. Jeder Lauf steht in `ingest_run`.
2. `threatlake lake transform` führt `lake/sql/*.sql` mit Trino aus: `MERGE` von Bronze nach Silver
   (nur Zeilen, die neuer sind als der letzte übernommene Lauf) und `CREATE OR REPLACE` der Gold-Tabellen.
3. `threatlake index` überträgt neue und geänderte Datensätze nach OpenSearch (Hochwassermarke in `index_state`).

## Die drei Leitfragen

| Frage | Endpunkt | Speicher |
|---|---|---|
| Welche aktiv ausgenutzten Schwachstellen betreffen Hersteller X, sortiert nach Ausnutzungswahrscheinlichkeit? | `GET /api/v1/vendors/{vendor}/exploited` | PostgreSQL (`kev`, `epss_latest`, `cve_product`) |
| Ist diese IP, Domain oder dieser Hash als Indikator bekannt, und zu welcher Malware-Familie gehört er? | `GET /api/v1/iocs/lookup?value=…`, unscharf: `GET /api/v1/iocs/search?q=…` | PostgreSQL, OpenSearch |
| Wie hat sich die Zahl kritischer CVEs pro Monat entwickelt, und wie sah der Datenstand vor 30 Tagen aus? | `GET /api/v1/stats/cves-per-month?severity=CRITICAL[&asOf=2026-11-18]` | Trino: `gold.cves_per_month`, mit `asOf` Time Travel auf `silver.cve` |

## Netz und Adressen

Im Compose-Netz heißen die Dienste `postgres`, `seaweedfs:8333`, `lakekeeper:8181`, `trino:8080` und
`opensearch:9200`; vom Rechner aus sind sie unter `localhost` erreichbar (Trino auf Port 8088, damit 8080
für die API frei bleibt). Alle Ports sind nur an `127.0.0.1` gebunden.
Der Lake-Katalog nennt den Objektspeicher so, wie Lakekeeper ihn sieht (`http://seaweedfs:8333`); läuft der
Collector auf dem Rechner, ersetzt er die Adresse durch `S3_ENDPOINT` (Standard `http://localhost:8333`).
