# Kubernetes lokal mit k3d

Der ganze Stack läuft als Helm-Chart in einem k3s-Cluster auf deinem Mac. k3d startet k3s in Docker,
Traefik (Ingress) ist schon dabei. Kosten: keine.

## Voraussetzungen

```bash
brew install k3d helm kubectl k9s   # k9s ist optional: Übersicht im Terminal
```

- Docker Desktop läuft und hat **mindestens 10 GB Arbeitsspeicher** (Einstellungen → Resources).
  Trino und OpenSearch sind die großen Posten; mit weniger Speicher siehe „Wenig Arbeitsspeicher“ unten.
- Port 8080 ist frei. Läuft noch der Compose-Stack, vorher `make down`.

## Starten

```bash
make k3d-up        # Cluster "threatlake" anlegen, Port 8080 -> Ingress
make k3d-images    # API- und Collector-Image bauen und in den Cluster laden
make helm-install  # Chart installieren und warten, bis alle Pods bereit sind (beim ersten Mal 5–10 Minuten)
```

`make helm-install` liest `NVD_API_KEY` und `ABUSECH_AUTH_KEY` aus `.env`, falls vorhanden. Alle Passwörter
erzeugt der Chart selbst und legt sie im Secret `threatlake-secrets` ab.

Danach:

- Weboberfläche: <http://localhost:8080>
- Swagger UI: <http://localhost:8080/swagger-ui.html>
- Prüfen: `scripts/smoke-test.sh http://localhost:8080`

```bash
kubectl -n threatlake get pods          # alle Pods "Running", Jobs "Completed"
k9s -n threatlake                       # dasselbe interaktiv
```

## Daten laden

Lokal sind die CronJobs angehalten (`collectors.suspend: true` in `values-local.yaml`), damit der Laptop
nicht ständig arbeitet. Läufe startest du von Hand:

```bash
make k8s-run JOB=kev         # CISA KEV
make k8s-run JOB=nvd         # beim ersten Mal alle CVEs (mit API-Key ca. 15 Minuten)
make k8s-run JOB=epss
make k8s-run JOB=threatfox   # braucht ABUSECH_AUTH_KEY
make k8s-run JOB=transform   # Silver/Gold mit Trino bauen
make k8s-run JOB=index       # Suchindex füllen

kubectl -n threatlake logs -f -l threatlake.io/job=nvd --tail=100
```

Automatisch sammeln: `make helm-install HELM_EXTRA_ARGS="--set collectors.suspend=false"`.

## Ändern und aktualisieren

```bash
make k3d-images && kubectl -n threatlake rollout restart deployment/threatlake-api   # neuer Code
make helm-install HELM_EXTRA_ARGS="--set trino.heap=2G"                              # andere Werte
```

Alle Einstellungen stehen kommentiert in [deploy/helm/threatlake/values.yaml](../deploy/helm/threatlake/values.yaml).

## Aufräumen

```bash
helm -n threatlake uninstall threatlake   # Anwendung entfernen, Volumes und Secret bleiben
make k3d-down                             # Cluster samt allen Daten löschen
```

## Was der Chart enthält

| Datei unter `templates/` | Inhalt |
|---|---|
| `postgres.yaml`, `seaweedfs.yaml`, `opensearch.yaml` | StatefulSets mit Volume (k3s: `local-path`) |
| `lakekeeper.yaml` | Iceberg-Katalog; ein Init-Container migriert sein Schema |
| `trino.yaml` | Einzelknoten-Trino mit dem Katalog `lake` |
| `api.yaml` | REST-API mit Startup-, Readiness- und Liveness-Probe, schreibgeschütztes Dateisystem |
| `collector-cronjobs.yaml` | ein CronJob je Eintrag unter `collectors.jobs` |
| `lake-init-job.yaml` | Helm-Hook nach jeder Installation: Bucket, Warehouse, Bronze-Tabelle |
| `ingress.yaml` | Traefik-Ingress nur für `/`, `/assets`, `/api`, Swagger; `/actuator` bleibt intern |
| `networkpolicies.yaml` | alles verboten außer den Pfeilen im Architekturbild |
| `secrets.yaml` | Zufallspasswörter, bleiben bei Upgrades gleich |

Alle eigenen Container laufen ohne root, ohne Capabilities und mit `seccompProfile: RuntimeDefault`.

## Stolpersteine

- **Pods bleiben „Pending“ oder werden mit `OOMKilled` beendet**: zu wenig Speicher für Docker Desktop.
- **Wenig Arbeitsspeicher**: mit den kleineren CI-Werten installieren:
  `make helm-install HELM_EXTRA_ARGS="-f deploy/helm/threatlake/values-ci.yaml"`. Für die
  Silver-Transformation über alle NVD-CVEs reicht das nicht; dafür braucht Trino rund 3 GB Heap.
- **`ErrImageNeverPull`**: die Images fehlen im Cluster, `make k3d-images` ausführen.
- **OpenSearch startet nicht (`max virtual memory areas vm.max_map_count`)**: Docker Desktop setzt den Wert
  normalerweise richtig. Sonst `--set opensearch.sysctlInitContainer=true`.
- **Port 8080 belegt**: `make k3d-up K3D_PORT=8090` und die Adressen entsprechend anpassen.
