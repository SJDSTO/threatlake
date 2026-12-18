# ADR-004: JdbcClient statt JPA in der API

Status: angenommen
Datum: 2026-12-18

## Kontext
Die API liest nur. Ihre Abfragen sind Joins über `cve`, `kev`, `epss_latest` und `cve_product` mit
optionalen Filtern; das Schema kommt ausschließlich aus Flyway.

## Entscheidung
Spring `JdbcClient` mit handgeschriebenem SQL und Records statt JPA-Entities. Optionale Filter werden als
feste SQL-Fragmente angehängt, Werte immer als Parameter gebunden; Sortierungen kommen aus einem Enum.
Trino bekommt einen eigenen `JdbcClient`, der bewusst kein Spring-Bean ist, damit die
PostgreSQL-Verbindung automatisch konfiguriert bleibt.

## Konsequenzen
+ Kein ORM-Mapping für eine Nur-Lese-API, SQL ist direkt sichtbar und testbar
+ Keine Typ-Probleme mit leeren Parametern in nativen Abfragen (kein `CAST(:p AS text) IS NULL` nötig)
- Mapping von Ergebniszeilen auf Records per Hand
