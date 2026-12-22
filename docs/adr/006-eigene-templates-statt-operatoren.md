# ADR-006: Eigene Templates statt Operatoren und fremder Sub-Charts

Status: angenommen
Datum: 2026-12-20

## Kontext
Der Chart muss PostgreSQL, SeaweedFS, Lakekeeper, Trino und OpenSearch mitbringen. Der Projektplan nennt den
CloudNativePG-Operator und die Charts der jeweiligen Projekte. Jede dieser Abhängigkeiten bringt eigene
Values-Schlüssel, CRDs und Versionssprünge mit und muss einmal pro Cluster vorab installiert werden.

## Entscheidung
Alle Bausteine sind eigene, kurze Templates im Chart `threatlake` (StatefulSet bzw. Deployment, Service,
ConfigMap) mit denselben Einstellungen wie in Docker Compose. Ein `helm install` genügt; der Chart hat keine
Abhängigkeiten und keine CRDs.

## Alternativen
- CloudNativePG für PostgreSQL: Backups, Failover und Rollen als Code; lohnt sich bei mehreren Knoten
  oder echten Nutzern und kann später `postgres.yaml` ersetzen
- Offizielle Charts für OpenSearch, Trino, SeaweedFS: mehr Optionen, aber viel Konfiguration für einen
  Einzelknoten und Abhängigkeit von fremden Values-Strukturen

## Konsequenzen
+ Jede Zeile ist lesbar und im Review prüfbar; NetworkPolicies und Sicherheitskontexte sind einheitlich
+ Läuft offline, ohne vorher installierte Operatoren, auch im CI-Runner
- Kein automatisches Backup im Cluster, kein Failover; das Runbook beschreibt `pg_dump`
- Updates der Datendienste per Image-Tag in `values.yaml`, nicht über Operatoren
