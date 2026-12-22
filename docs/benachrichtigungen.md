# Benachrichtigungen per E-Mail

ThreatLake schickt dir eine E-Mail, sobald eine Lücke deiner Hersteller neu im KEV-Katalog der CISA steht,
also nachweislich ausgenutzt wird. Das gilt für den Betrieb mit Docker Compose.

## Einrichten

1. **Postfach vorbereiten.** Bei Gmail muss die Bestätigung in zwei Schritten aktiv sein. Danach unter
   <https://myaccount.google.com/apppasswords> ein App-Passwort anlegen. Das normale Passwort funktioniert nicht.
2. **In die `.env` eintragen:**

   ```bash
   NOTIFY_VENDORS=Microsoft,Apple,Google
   NOTIFY_EMAIL_TO=du@example.com
   SMTP_USER=du@gmail.com
   SMTP_PASSWORD=abcdefghijklmnop
   ```

   Anderer Anbieter: zusätzlich `SMTP_HOST` und `SMTP_PORT` setzen (587 für STARTTLS, 465 für TLS).
   Zeichen wie `$` oder `#` im Passwort gehen nur in einfachen Anführungszeichen: `SMTP_PASSWORD='…'`.
3. **Prüfen und starten:**

   ```bash
   make notify-test   # schickt eine Testmail und warnt bei unbekannten Herstellern
   make notify-on     # übernimmt die neuen Einstellungen
   ```

Die Schreibweise der Hersteller zeigt `make notify-vendors`, Groß- und Kleinschreibung ist egal. `*` steht für alle.

## Was gemeldet wird

- Der Dienst `notify` ruft den KEV-Katalog stündlich ab, auch ohne eingerichtete E-Mail. Schläft der Rechner
  oder ist Docker aus, holt er das nach, sobald ThreatLake wieder läuft.
- Mehrere neue Lücken kommen gesammelt in einer E-Mail. Enthalten sind Produkt, Schweregrad, EPSS-Wert und ob
  Ransomware-Gruppen die Lücke nutzen. Ganz neue CVEs haben manchmal noch keine Bewertung.
- Was beim ersten Lauf schon im Katalog steht, gilt als bekannt. Dasselbe gilt für alte Einträge eines
  Herstellers, den du später ergänzt.
- Jede Lücke kommt nur einmal. Ausnahme: Nach `make restore` kann eine Meldung doppelt kommen, wenn sie erst
  nach der Sicherung verschickt wurde.
- In den Lake gelangen neue Einträge wie bisher mit `make ingest`.

## Wenn keine E-Mail kommt

| Prüfen | Bedeutung |
|---|---|
| `make notify-test` | nennt fehlende Einträge und Fehler bei der Anmeldung |
| `make ps` | `notify` ist `unhealthy`, wenn der Abruf überfällig ist oder eine Meldung nicht rausgeht |
| `docker compose -f deploy/compose/docker-compose.yml --env-file .env logs notify` | Fehler im Detail; nach einem Fehler folgt der nächste Versuch nach 30 Minuten |
