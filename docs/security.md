# Sicherheitskonzept

ThreatLake verarbeitet öffentliche Daten, ist aber selbst ein Ziel: Es speichert feindliche Indikatoren,
hält Zugangsdaten zu vier Datendiensten und läuft später auf einem eigenen Server. Dieses Dokument zeigt,
wovor sich das Projekt schützt und wo die Maßnahmen im Code stehen.

## Was schützenswert ist

| Gut | Warum |
|---|---|
| Datenbestand (PostgreSQL, Iceberg-Lake) | Grundlage jeder Antwort; Manipulation führt zu falschen Prioritäten |
| Geheimnisse (Passwörter, API-Keys) | Zugriff auf alle Datendienste bzw. die Quell-APIs |
| Verfügbarkeit von API und Suche | ohne sie ist ThreatLake nutzlos |
| Nutzer der Weboberfläche | Indikatoren sind bösartige URLs und Domains |

## Vertrauensgrenzen

```mermaid
flowchart LR
  Q[Öffentliche Feeds<br/>nicht vertrauenswürdig] -->|HTTPS| C[Collector]
  subgraph intern[Internes Netz: Compose bzw. Cluster]
    C --> P[(PostgreSQL)] & L[(Lake)] & O[(OpenSearch)]
    A[API] --> P & O & T[Trino] --> L
  end
  N[Nutzer / Browser] -->|nur Port 8080 bzw. Ingress| A
```

Alles links vom Collector und rechts von der API ist nicht vertrauenswürdig. Die Datendienste sind nie
direkt von außen erreichbar.

## Bedrohungsmodell nach STRIDE

| Bedrohung | Beispiel | Maßnahme in ThreatLake | Wo |
|---|---|---|---|
| **S**poofing | Fremder ruft Admin-Endpunkte auf | Header `X-API-Key`, Vergleich in konstanter Zeit (`MessageDigest.isEqual`); alles außer `GET /api/v1/**`, Weboberfläche, Swagger und Health ist verboten (`denyAll`) | `api/.../config/ApiKeyFilter.java`, `SecurityConfig.java` |
| **S**poofing | Fremde Webseite oder anderer Nutzer ändert die Benachrichtigungen | Zugang nur mit Admin-Schlüssel oder daraus ausgestellter Sitzung (HMAC, eine Stunde gültig, nicht verlängerbar); eigener Header statt Cookie, deshalb kein CSRF; Content Security Policy ohne fremde Skripte | `SessionTokens.java`, `ApiKeyFilter.java`, `SecurityConfig.java` |
| **T**ampering | Manipuliertes Container-Image oder manipulierte Action | Images nur aus der eigenen Pipeline mit SBOM und Provenance; Trivy bricht bei kritischen Lücken ab; alle Actions auf Commit-SHA gepinnt; Dependabot | `.github/workflows/build.yml`, `ci.yml`, `.github/dependabot.yml` |
| **T**ampering | Feed liefert kaputte oder bösartige Daten | Pydantic-Validierung jedes Datensatzes; Rohdaten unverändert in Bronze, damit sich alles nachvollziehen und neu berechnen lässt | `collectors/`, `lake/sql/` |
| **R**epudiation | Unklar, wann welche Daten kamen | Tabelle `ingest_run` je Abruf (Quelle, Zeit, Anzahl, Fehler); Iceberg-Snapshots mit Time Travel; Git-Historie und Pflicht-Check `ci-ok` für jede Änderung | `V1__init.sql`, ADR-002 |
| **I**nformation Disclosure | Datenbank aus dem Internet erreichbar | Compose bindet alle Ports nur an `127.0.0.1`; im Cluster NetworkPolicies mit „alles verboten“ als Grundregel; auf dem Server ufw mit nur SSH, HTTP und HTTPS | `deploy/compose/docker-compose.yml`, `templates/networkpolicies.yaml`, `infra/ansible/roles/hardening` |
| **I**nformation Disclosure | Key landet im Repo | `.env` in `.gitignore`, Zufallswerte per `make env`, Gitleaks in jedem Pull Request | ADR-009, `ci.yml` |
| **I**nformation Disclosure | Mail-Passwort gelangt aus der Datenbank oder an einen fremden Server | AES-256-GCM mit einem Schlüssel aus `ADMIN_API_KEY`, gebunden an Server und Adresse; API gibt es nie zurück; Rolle `tl_read` sieht die Tabelle nicht; Versand nur mit TLS | `PasswordCipher.java`, `notify.py`, `V5__notifications.sql` |
| **D**enial of Service | Teure Suchanfragen in Schleife | Seitenlimits (`size` höchstens 200, `page` höchstens 10.000); Nutzer-Wildcards werden entfernt; Trino-Ergebnisse 10 Minuten im Cache; Ressourcenlimits je Pod | `CveController.java`, `SearchService.java`, `CacheConfig.java`, `values.yaml` |
| **D**enial of Service | Quelle sperrt ThreatLake wegen zu vieler Anfragen | Rate-Limits der Quellen eingehalten, exponentielles Backoff bei 429/5xx | `collectors/.../http.py` |
| **E**levation of Privilege | Ausbruch aus dem Container | Images laufen als Nutzer 10001; im Cluster `runAsNonRoot`, schreibgeschütztes Dateisystem, `allowPrivilegeEscalation: false`, alle Capabilities entzogen, Seccomp `RuntimeDefault` | `api/Dockerfile`, `collectors/Dockerfile`, `templates/_helpers.tpl` |
| **E**levation of Privilege | Übernahme des Servers per SSH | nur Schlüssel, kein Passwort, kein Root-Login; fail2ban; automatische Sicherheitsupdates | `infra/ansible/roles/common`, `hardening` |

## Sicherungen

Jede Sicherung enthält eine Kopie der `.env`, weil der Katalog ohne seinen Schlüssel unlesbar ist. Der Ordner
enthält damit auch alles, um ein gespeichertes Mail-Passwort zu entschlüsseln. Er
ist nur für den eigenen Benutzer lesbar (`chmod 700`), aber nicht verschlüsselt; siehe [backup.md](backup.md).

## Umgang mit feindlichen Indikatoren

- Der Collector ruft **nie** eine URL, Domain oder IP aus einem Feed auf; Indikatoren sind nur Text.
- Die API gibt Indikatoren entschärft aus (`hxxp://`, `evil[.]example`), damit niemand sie aus Versehen
  anklickt (`api/.../ioc/Defang.java`). Die Weboberfläche maskiert alle Werte aus der API (`esc()` in `assets/app.js`) und macht Indikatoren nie zu Links.
- ThreatLake führt keine aktiven Scans durch und verarbeitet nur öffentlich publizierte Daten.

## Bekannte Grenzen

- Lesende Endpunkte sind ohne Anmeldung offen. Für ein öffentliches Deployment gehört ein
  Reverse Proxy mit Anmeldung oder eine IP-Freigabe davor.
- Kein Rate-Limit in der API selbst; auf einem Server übernimmt das der Ingress (Traefik-Middleware).
- Kubernetes-Secrets sind nur Base64-kodiert. Wer im Namespace Secrets lesen darf, sieht die Passwörter.
  Für mehr Schutz `secrets.existingSecret` mit Sealed Secrets oder einem Tresor nutzen (ADR-009).
- Images sind nicht signiert. Ein nächster Schritt wäre cosign mit keyless Signatur im Build-Workflow.
- Intern spricht die API mit OpenSearch per HTTPS mit selbstsigniertem Zertifikat, mit PostgreSQL und Trino
  unverschlüsselt im internen Netz.

## Sicherheitslücke melden

Bitte keine öffentlichen Issues für Sicherheitslücken. Nutze stattdessen
[„Report a vulnerability“](https://github.com/SJDSTO/threatlake/security/advisories/new) im Reiter
Security des Repos. Siehe auch [SECURITY.md](../SECURITY.md).
