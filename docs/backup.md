# Sicherung und Wiederherstellung

NVD, KEV und EPSS lassen sich jederzeit neu abrufen. Zwei Dinge gibt es nur einmal: ThreatFox-Indikatoren,
die älter als 7 Tage sind, und die früheren Datenstände im Lake (Zeitreise). Dafür ist die Sicherung da.

Sie gilt für den Betrieb mit Docker Compose. Für Kubernetes siehe [Runbook](runbook.md).

## Was von selbst passiert

`make up` startet den Dienst `backup`. Er sichert sofort und danach alle 24 Stunden nach
`~/ThreatLake-Backups`. War der Rechner aus oder zugeklappt, holt er die Sicherung nach, sobald ThreatLake
wieder läuft. Nach einem Neustart des Rechners also `make up` ausführen, ohne laufenden Stack gibt es weder
neue Daten noch neue Sicherungen.

Aufbewahrt werden die letzten 3 Sicherungen und zusätzlich die jeweils neueste der letzten 7 Tage, 4 Wochen
und 12 Monate, an denen gesichert wurde. Ältere löscht der Dienst selbst.

| Befehl | Zweck |
|---|---|
| `make backup` | sofort sichern, z. B. vor einem Update |
| `make backup-list` | vorhandene Sicherungen anzeigen |
| `make backup-verify` | Prüfsummen der neuesten Sicherung nachrechnen |
| `make restore` | neueste Sicherung zurückholen (fragt vorher nach) |
| `make restore BACKUP=2026-12-22T090000Z` | bestimmte Sicherung zurückholen |
| `make ps` | Dienst `backup` ist `unhealthy`, wenn die letzte Sicherung älter als 48 Stunden ist |

## Auf eine externe Platte sichern

Der Standardordner liegt auf derselben Platte wie ThreatLake. Er hilft gegen gelöschte Volumes, kaputte
Daten und misslungene Updates, **nicht** gegen einen Defekt oder Verlust des Rechners. Dafür muss der Ordner
woanders liegen oder mitgesichert werden, z. B. durch Time Machine. Anderer Ordner in der `.env`:

```bash
BACKUP_DIR=/Volumes/MeinePlatte/ThreatLake-Backups
```

Danach `make backup-on`. Vorhandene Sicherungen lassen sich verschieben, der Ordner ist in sich vollständig.

## Wiederherstellen

```bash
make restore
```

Das Skript prüft zuerst die Sicherung, stoppt API, Lakekeeper und Trino, ergänzt fehlende Lake-Dateien,
tauscht beide Datenbanken aus, vergleicht den Lake mit der Sicherung und baut den Suchindex neu. Schlägt das
Einspielen fehl, bleiben die bisherigen Datenbanken unverändert. Alles, was nach der Sicherung dazukam, ist
danach weg; `make ingest` holt den aktuellen Stand der Quellen nach.

Auf einem neuen Rechner zuerst die gesicherte Konfiguration übernehmen:

```bash
git clone https://github.com/SJDSTO/threatlake.git && cd threatlake
cp ~/ThreatLake-Backups/sets/<Zeitpunkt>/env .env
make restore
```

## Was in einer Sicherung steckt

```text
ThreatLake-Backups/
  sets/<Zeitpunkt in UTC>/
    threatlake.dump     Datenbank der API (pg_dump)
    lakekeeper.dump     Iceberg-Katalog: welche Dateien zu welchem Datenstand gehören
    env                 Kopie der .env
    manifest.json       Prüfsummen, Tabellenstände, Liste der Lake-Dateien
  objects/              Lake-Dateien, von allen Sicherungen gemeinsam genutzt
```

- **Zusammengehörig:** Katalog und Dateien ergeben nur gemeinsam einen lesbaren Lake. Verändert sich der Lake
  während der Sicherung, beginnt sie von vorn. Danach prüft sie, ob jede Datei vorhanden ist, die der Katalog
  für heutige und frühere Stände braucht.
- **Sparsam:** Iceberg überschreibt keine Dateien, deshalb kopiert jede Sicherung nur neue.
- **Vertraulich:** `env` enthält Passwörter und API-Keys, denn ohne `LAKEKEEPER_ENCRYPTION_KEY` ist der Katalog
  nicht lesbar. Den Ordner nicht unverschlüsselt weitergeben oder hochladen.
- **Nicht enthalten:** OpenSearch. Der Suchindex entsteht aus PostgreSQL neu.

Die CI spielt den Ernstfall durch (`scripts/backup-test.sh`): sichern, alle Volumes löschen, wiederherstellen,
Zahlen, Zeitreise und Suchindex vergleichen.
