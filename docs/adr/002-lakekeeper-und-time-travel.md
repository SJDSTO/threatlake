# ADR-002: Lakekeeper als REST-Katalog, Time Travel auf Silver

Status: angenommen
Datum: 2026-12-18

## Kontext
ADR-001 legt Iceberg als Tabellenformat fest. Dafür braucht es einen Katalog, den PyIceberg (Collector)
und Trino (Transformation, API) gemeinsam nutzen, und einen Weg, frühere Datenstände abzufragen
("Wie sah der Datenstand vor 30 Tagen aus?").

## Entscheidung
- **Katalog:** Lakekeeper (Iceberg-REST-Katalog) mit eigener Datenbank in der vorhandenen PostgreSQL.
  Der Collector legt Bucket und Warehouse beim ersten `threatlake lake init` selbst an.
- **Zugangsdaten:** Remote Signing und STS sind aus; Collector und Trino schreiben mit eigenen
  S3-Schlüsseln. Für eine einzelne Instanz ist das einfacher; in einer Mehrbenutzer-Umgebung wären
  vergebene Zugangsdaten (vended credentials) der nächste Schritt.
- **Schichten:** Bronze ist eine einzige Tabelle `bronze.raw_records` (Rohtext als JSON, partitioniert nach
  Quelle und Tag). Silver und Gold baut Trino mit SQL aus `lake/sql`.
- **Time Travel:** auf `silver.cve` mit `FOR TIMESTAMP AS OF`. `expire_snapshots` hält Silver 90 Tage vor,
  Bronze 7 Tage (die Rohdaten selbst bleiben erhalten, nur alte Metadaten-Versionen verschwinden).

## Schema-Evolution
`ALTER TABLE lake.silver.cve ADD COLUMN cwe varchar` ändert nur die Metadaten; vorhandene Parquet-Dateien
werden nicht neu geschrieben. Alte Snapshots lesen die neue Spalte als `NULL`, weil Iceberg Spalten über
IDs statt über Namen zuordnet.

## Konsequenzen
+ Ein Katalog für alle Engines, Time Travel ohne eigene Historientabellen
+ Bronze erlaubt jederzeit, Silver und Gold neu aufzubauen
- Ein Dienst mehr; die Lakekeeper-Version muss zur Trino- und PyIceberg-Version passen
- Container-Images von Lakekeeper liegen auf quay.io (Spiegel: `vakamo/lakekeeper` auf Docker Hub)
