# ADR-010: Ein Repo für Collector, API, Lake, Deployment und Infrastruktur

Status: angenommen
Datum: 2026-12-21

## Kontext
ThreatLake besteht aus Python-Collectorn, einer Java-API, Trino-SQL, OpenSearch-Mappings, einem Helm-Chart
und Ansible-Rollen. Diese Teile ändern sich oft gemeinsam: ein neues Feld betrifft Collector, Migration,
Lake-SQL, Suchindex und API in einem Zug.

## Entscheidung
Alles liegt in einem Repo mit je einem Ordner pro Baustein (`collectors/`, `api/`, `lake/`, `search/`,
`deploy/`, `infra/`). Ein `Makefile` im Wurzelordner ist der gemeinsame Einstieg. CI prüft alle Teile in
einem Lauf und meldet das Ergebnis als einen Pflicht-Check `ci-ok`. Ein Tag versioniert alles gemeinsam.

## Alternativen
- Zwei Repos (Daten / API): klarere Grenzen, aber Änderungen über beide Repos und abgestimmte Versionen
- Ein Repo je Dienst: üblich in großen Teams, für eine Person nur Verwaltungsaufwand

## Konsequenzen
+ Eine Änderung ist ein Pull Request, eine Version, ein Release
+ Ein frischer Klon enthält alles, was der Schnellstart braucht
- CI läuft für jeden Pull Request über alle Teile (durch Pfadfilter und Cache abgemildert)
- Zwei Sprachen und Werkzeugketten in einem Repo (uv und Maven)
