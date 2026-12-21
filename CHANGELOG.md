# Changelog

Alle nennenswerten Änderungen an ThreatLake. Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionen nach [Semantic Versioning](https://semver.org/lang/de/).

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
  (`docs/security.md`), `SECURITY.md`, ADR-008 bis ADR-010, Drehbuch für das Demo-Video

[1.0.0]: https://github.com/SJDSTO/threatlake/releases/tag/v1.0.0
