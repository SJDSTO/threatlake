# Drehbuch für das Demo-Video (3 bis 5 Minuten)

Ziel: Ein Fremder versteht in zwei Minuten, was ThreatLake kann, und sieht, dass es wirklich läuft.
Aufnahme auf dem Mac mit **Cmd + Shift + 5** („Ganzen Bildschirm aufnehmen“ oder einen Ausschnitt),
Terminal mit großer Schrift, Browser im Vollbild. Vorher einmal `make up && make ingest` laufen lassen,
damit Daten da sind.

| Zeit | Bild | Was du sagst |
|---|---|---|
| 0:00 | README auf GitHub | „Sicherheitsdaten sind über vier Quellen verstreut. ThreatLake holt sie an einen Ort und beantwortet drei Fragen.“ |
| 0:20 | Architekturbild im README | Collector → PostgreSQL und Iceberg-Lake → OpenSearch und Trino → API. Ein Satz pro Pfeil. |
| 0:50 | Terminal: `make up`, dann `make ps` (im Zeitraffer schneiden) | „Alles läuft lokal in Docker, ohne Cloud-Konto.“ Optional: `make k3d-up && make helm-install`, dann `kubectl get pods`. |
| 1:30 | Weboberfläche `localhost:8080`, Überblick, ein **?** anklicken | Kennzahlen und Erklärungen zeigen. |
| 2:00 | Frage 1: Hersteller „Microsoft“, nach EPSS sortiert | „KEV sagt, dass ausgenutzt wird, EPSS, wie wahrscheinlich.“ Eine CVE öffnen, EPSS-Verlauf zeigen. |
| 2:40 | Frage 2: Suche nach `lokbit` (mit Tippfehler) | Treffer zu LockBit; Indikatoren werden entschärft angezeigt (`hxxp://`, `[.]`). |
| 3:10 | Frage 3: kritische CVEs pro Monat, dann Zeitreise auf „vor 30 Tagen“ | „Iceberg Time Travel zeigt, was ThreatLake damals wusste.“ |
| 3:40 | Swagger UI: `GET /api/v1/cves?kev=true&minEpss=0.5` ausführen | Alles ist auch per API abfragbar. |
| 4:00 | `make trino`, Abfrage aus `lake/queries/time_travel.sql` | Dasselbe direkt in SQL. |
| 4:20 | GitHub: Pull Request mit grünem `ci-ok`, Seite „Releases“ mit v1.0.0 | „Jede Änderung wird getestet, jedes Release baut geprüfte Images und einen Helm-Chart.“ |
| 4:40 | README, Abschnitt Schnellstart | „Mit vier Befehlen läuft es auch bei dir.“ |

Tipps: Benachrichtigungen ausschalten (Fokus „Nicht stören“), `.env` nie ins Bild, und für Frage 3 vorher
mindestens zwei Ingest-Läufe an verschiedenen Tagen haben, sonst gibt es keinen älteren Snapshot.
Das fertige Video als MP4 in ein GitHub-Release oder auf YouTube laden und im README unter „Was es kann“ verlinken.
