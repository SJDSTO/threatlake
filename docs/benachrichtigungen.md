# Benachrichtigungen per E-Mail

ThreatLake schickt dir eine E-Mail, sobald eine Lücke deiner Hersteller neu im KEV-Katalog der CISA steht,
also nachweislich ausgenutzt wird. Das gilt für den Betrieb mit Docker Compose.

## Einrichten

```bash
make up         # startet auch den Mail-Dienst
make settings   # öffnet die Seite „Benachrichtigungen“ im Browser
```

Dort Hersteller ankreuzen, Postfach eintragen und **Speichern und Testmail senden** klicken.

| Anbieter | Was du vorher brauchst |
|---|---|
| Gmail | Bestätigung in zwei Schritten und ein [App-Passwort](https://support.google.com/accounts/answer/185833) |
| iCloud | ein [app-spezifisches Passwort](https://support.apple.com/en-us/102525) |
| GMX, WEB.DE | in den Einstellungen des Postfachs POP3 oder IMAP freischalten ([GMX](https://hilfe.gmx.net/pop-imap/imap/imap-serverdaten.html), [WEB.DE](https://hilfe.web.de/pop-imap/pop3/serverdaten.html)) |
| andere | SMTP-Server und Port, 587 für STARTTLS oder 465 für TLS |

## Was gemeldet wird

- Der Dienst `notify` ruft den KEV-Katalog stündlich ab, auch wenn keine E-Mail eingerichtet ist. Schläft der
  Rechner oder ist Docker aus, holt er das nach, sobald ThreatLake wieder läuft.
- Mehrere neue Lücken kommen gesammelt in einer E-Mail. Enthalten sind Produkt, Schweregrad, EPSS-Wert und ob
  Ransomware-Gruppen die Lücke nutzen. Ganz neue CVEs haben manchmal noch keine Bewertung.
- Gemeldet wird, was ab dem Einschalten dazukommt. Alte Einträge bleiben still, auch die eines Herstellers, den
  du später ergänzt.
- Jede Lücke kommt nur einmal. Ausnahme: Nach `make restore` kann eine Meldung doppelt kommen, wenn sie erst
  nach der Sicherung verschickt wurde.
- In den Lake gelangen neue Einträge wie bisher mit `make ingest`.

## Wie die Angaben geschützt sind

- **Zugang:** Die Seite öffnet sich nur mit `make settings` oder dem `ADMIN_API_KEY` aus der `.env`. Der Browser
  bekommt nicht den Schlüssel, sondern einen Zugang, der nach einer Stunde verfällt und nur in diesem Tab gilt.
- **Mail-Passwort:** Es steht verschlüsselt (AES-256-GCM) in der Datenbank. Der Schlüssel dafür entsteht aus dem
  `ADMIN_API_KEY` und liegt nicht in der Datenbank. Die API gibt das Passwort nie wieder heraus.
- **Umleiten geht nicht:** Das Passwort gilt nur für den Server und die Adresse, mit denen es gespeichert wurde.
  Wer eines davon ändert, muss es neu eintragen.
- **Versand:** nur über TLS mit geprüftem Zertifikat.
- **Grenze:** Wer die `.env` und die Datenbank lesen kann, kommt an das Passwort. Beides steckt auch in den
  [Sicherungen](backup.md). Nimm deshalb ein App-Passwort, das du beim Anbieter einzeln sperren kannst.

Nach einem neuen `ADMIN_API_KEY` ist das gespeicherte Passwort nicht mehr lesbar. Die Seite weist darauf hin,
trage es dann einfach neu ein. Gefundene Lücken gehen dabei nicht verloren.

## Wenn keine E-Mail kommt

| Prüfen | Bedeutung |
|---|---|
| Seite „Benachrichtigungen“ | zeigt, ob der Mail-Dienst läuft und woran der letzte Versand scheiterte |
| Spam-Ordner | die erste E-Mail landet manchmal dort |
| `make ps` | `notify` ist `unhealthy`, wenn der Abruf überfällig ist oder eine Meldung nicht rausgeht |
| `docker compose -f deploy/compose/docker-compose.yml --env-file .env logs notify` | Fehler im Detail; der nächste Versuch folgt nach 30 Minuten oder sofort nach dem Speichern |
