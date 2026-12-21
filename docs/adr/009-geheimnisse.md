# ADR-009: Geheimnisse nie im Repo – .env lokal, Kubernetes-Secret im Cluster

Status: angenommen
Datum: 2026-12-21

## Kontext
ThreatLake braucht Passwörter (PostgreSQL, SeaweedFS, OpenSearch), den Admin-API-Key und die Keys für NVD
und abuse.ch. Das Repo ist öffentlich lesbar gedacht; ein einziger eingecheckter Key wäre dauerhaft in der
Git-Historie.

## Entscheidung
- Lokal: `make env` erzeugt `.env` aus `.env.example` mit Zufallswerten; `.env` steht in `.gitignore`.
- Kubernetes: Ohne Vorgabe erzeugt der Helm-Chart beim ersten Installieren Zufallswerte und behält sie bei
  jedem Upgrade. Mit `secrets.existingSecret` nutzt er ein vorhandenes Secret, z. B. aus Sealed Secrets oder
  einem externen Tresor.
- CI: Gitleaks prüft jeden Pull Request; GitHub-Actions-Secrets nur, wo ein Workflow sie wirklich braucht.

## Alternativen
- Sealed Secrets fest einbauen: Geheimnisse versioniert im Repo, aber ein zusätzlicher Controller und ein
  Schlüssel, den man sichern muss – für einen einzelnen lokalen Cluster zu viel
- SOPS mit age: ähnlich, braucht Schlüsselverwaltung auf jedem Rechner
- Externer Tresor (Vault, 1Password): sinnvoll für Teams, für ein Ein-Personen-Projekt Overhead

## Konsequenzen
+ Kein Geheimnis im Repo, frischer Klon bekommt automatisch eigene, starke Werte
+ Der Weg zu Sealed Secrets bleibt offen (`existingSecret`), ohne den Chart zu ändern
- Geheimnisse im Cluster sind nur Base64; wer `kubectl get secret` darf, kann sie lesen
- Wer `.env` verliert, muss Passwörter neu setzen (bei frischen Daten unproblematisch)
