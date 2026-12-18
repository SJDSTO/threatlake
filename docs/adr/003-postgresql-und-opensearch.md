# ADR-003: PostgreSQL und OpenSearch nebeneinander

Status: angenommen
Datum: 2026-12-18

## Kontext
Die API muss exakt nachschlagen (Ist IP X bekannt?), filtern (KEV, EPSS, Hersteller) und unscharf suchen
(Teilstrings in Domains, Tippfehler in Malware-Familien, Volltext in CVE-Beschreibungen).

## Entscheidung
PostgreSQL ist die Quelle der Wahrheit mit Transaktionen und Constraints und bedient alle exakten Abfragen.
OpenSearch ist ein abgeleiteter Index, den der Indexer aus PostgreSQL füllt. API und Indexer sprechen nur
mit den Aliasen `iocs` und `cves`; Mappings liegen versioniert in `search/mappings` (`dynamic: strict`).
Ein Mapping-Wechsel läuft über einen neuen Index (`iocs-v2`), Reindex und atomaren Alias-Wechsel.

## Konsequenzen
+ Jeder Speicher macht, was er gut kann; der Suchindex lässt sich jederzeit neu aufbauen (`threatlake index --full`)
- Doppelte Daten, Verzögerung bis zur Suche (bis zum nächsten Indexer-Lauf), ein Dienst mehr
- Wildcards mit führendem Stern sind teuer; bei vielen Daten wäre ein N-Gramm-Analyzer der nächste Schritt
