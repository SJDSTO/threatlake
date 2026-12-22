# Changelog

Alle nennenswerten Änderungen an ThreatLake. Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionen nach [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

### Neu
- E-Mail bei neuen aktiv ausgenutzten Lücken der eigenen Hersteller. Der neue Compose-Dienst `notify` ruft den
  KEV-Katalog dafür stündlich ab. Anleitung in `docs/benachrichtigungen.md`; bringt die Migration `V5` mit
- Geschützte Seite „Benachrichtigungen“ in der Weboberfläche: Hersteller auswählen, Postfach eintragen, Testmail
  senden. `make settings` öffnet sie; das Mail-Passwort liegt verschlüsselt in der Datenbank
- Die Weboberfläche liefert eine Content Security Policy aus, die fremde Skripte verbietet
- Tägliche Sicherung von PostgreSQL, Iceberg-Katalog und Lake-Dateien nach `~/ThreatLake-Backups`; bisher war
  nur ein `pg_dump` ohne den Lake beschrieben. Neue Befehle: `make backup`, `backup-list`, `backup-verify` und
  `restore`, Anleitung in `docs/backup.md`
- CI spielt Datenverlust und Wiederherstellung mit dem echten Compose-Stack durch
- `threatlake index --recreate` baut den Suchindex von Grund auf neu

## [1.0.1] – 2026-12-22

Korrigiert Fehler, durch die Daten unbemerkt fehlten oder sich widersprachen.

### Update von 1.0.0
1. `make up` ausführen (bzw. `make k3d-images helm-install`), damit die Migration `V4` läuft.
2. Einmal `make nvd-full` und danach `make ingest`: Das ergänzt fehlende CVEs im Lake und gleicht die
   Schweregrade an. Verpasste KEV-Einträge und EPSS-Werte holt der Suchindex dabei von selbst nach.

### Behoben
- Suchindex: neue KEV-Einträge und EPSS-Werte wurden oft nie übertragen, weil ihr Fachdatum als Marke galt
- Lake: Lief die Transformation während eines großen NVD-Laufs, fehlten danach CVEs in Silver
- Lake: Die Transformation brach nach einem vollständigen NVD-Lauf ab, weil Trino der Speicher ausging
- Lake: Silver und PostgreSQL wählen jetzt dieselbe CVSS-Bewertung („Primary“ zuerst)
- API: `asOf` mit dem heutigen Tag liefert den aktuellen Stand statt 503; spätere Zeitpunkte ergeben 400
- NVD: Eine leere Seite vor dem Ende lässt den Lauf scheitern, statt eine Lücke als Erfolg zu verbuchen
- NVD: `--since` brach mit einem Fehler ab; Läufe, die eine Lücke offen lassen, zählen nicht als Aufsetzpunkt
- ThreatFox: Nach einer Pause holt der nächste Lauf bis zu 7 Tage nach, statt nur einen
- Weboberfläche: Die Statusanzeige funktioniert auch hinter dem Ingress auf Kubernetes

### Tests
- Silver-SQL läuft in den Tests gegen ein echtes Trino, der Indexer gegen eine echte PostgreSQL

## [1.0.0] – 2026-12-21

Erstes stabiles Release. ThreatLake läuft vollständig lokal mit Docker Compose oder als Helm-Chart auf k3s.

### Daten
- Collector für NVD CVE API 2.0 (Erstbefüllung und Änderungen), CISA KEV, FIRST EPSS und abuse.ch ThreatFox
  mit Validierung, Rate-Limits und Backoff; jeder Lauf protokolliert in `ingest_run` (#17)
- PostgreSQL als aktueller Datenstand ohne Duplikate, Schema per Flyway (#17)
- Data Lake auf Apache Iceberg mit Lakekeeper und SeaweedFS: Bronze (Rohdaten), Silver, Gold; Time Travel
  und Wartung über Trino (#17)
- Volltextsuche mit OpenSearch, unscharf und mit IP-/Domain-Erkennung für Indikatoren (#17)

### API und Oberfläche
- REST-API (Java 25, Spring Boot 4.2) mit je einem Endpunkt für die drei Kernfragen, Swagger UI,
  Problem Details (RFC 9457), Admin-Endpunkte nur mit API-Key, entschärfte Indikatoren (#17)
- Weboberfläche unter `localhost:8080` mit Überblick, Formularen für die drei Fragen, CVE-Details,
  Zeitreise und Glossar; jedes **?** erklärt einen Begriff (#18)

### Betrieb und Automatisierung
- GitHub Actions: Tests, Lint, Gitleaks, Helm-Testlauf auf k3d, ein Pflicht-Check `ci-ok` (#3, #19)
- Multi-Arch-Images in GHCR mit SBOM, Provenance und Trivy-Scan; Release-Workflow mit Helm-Chart (#19)
- Helm-Chart für k3s mit NetworkPolicies, Container ohne root und Collector als CronJobs (#19)
- Ansible-Rollen für einen gehärteten Ubuntu-Server, lokal als Multipass-VM; Terraform optional (#19)

### Dokumentation
- README mit Schnellstart, Beispielen und Entscheidungen; Sicherheitskonzept mit STRIDE-Bedrohungsmodell
  (`docs/security.md`), `SECURITY.md` und ADR-008 bis ADR-010

[1.0.1]: https://github.com/SJDSTO/threatlake/releases/tag/v1.0.1
[1.0.0]: https://github.com/SJDSTO/threatlake/releases/tag/v1.0.0
