# Runbook

Gilt für jeden k3s-Cluster mit ThreatLake: k3d auf dem Mac, die Multipass-VM oder später einen Server.
Auf der VM bzw. dem Server `sudo k3s kubectl` statt `kubectl` verwenden.

## Läuft alles?

```bash
kubectl -n threatlake get pods                     # alles Running bzw. Completed
kubectl -n threatlake get cronjobs                 # Zeitpläne, letzter Lauf
kubectl -n threatlake get jobs --sort-by=.status.startTime | tail
scripts/smoke-test.sh http://localhost:8080        # von außen prüfen
```

Nur auf der VM bzw. dem Server:

```bash
systemctl status k3s
journalctl -u k3s --since "1 hour ago"
df -h /var/lib/rancher                             # Platz für die Volumes
sudo ufw status verbose
sudo fail2ban-client status sshd
```

## Letzte Collector-Läufe

```bash
kubectl -n threatlake logs -l threatlake.io/job=nvd --tail=50
ADMIN_KEY=$(kubectl -n threatlake get secret threatlake-secrets -o jsonpath='{.data.ADMIN_API_KEY}' | base64 -d)
curl -s -H "X-API-Key: $ADMIN_KEY" http://localhost:8080/api/v1/admin/ingest-runs
```

## Etwas ist ausgefallen

| Symptom | Prüfen | Abhilfe |
|---|---|---|
| Pod `CrashLoopBackOff` | `kubectl -n threatlake logs <pod> --previous` | Ursache im Log; oft Speicher (`OOMKilled` in `kubectl describe pod`) |
| API nicht bereit | `kubectl -n threatlake describe pod -l app.kubernetes.io/name=api` | Readiness hängt an PostgreSQL; zuerst die Datenbank prüfen |
| Collector-Job schlägt fehl | Logs des Jobs | Quelle nicht erreichbar oder API-Key fehlt; Job erneut starten: `make k8s-run JOB=…` |
| Suche leer | `make k8s-run JOB=index` | Index ist abgeleitet und jederzeit neu aufbaubar |
| Lake-Abfragen scheitern | Logs von `threatlake-lake-init` und Trino | `helm upgrade` startet die Lake-Einrichtung erneut |

## Datenbank sichern und wiederherstellen

Mit Docker Compose sichert ThreatLake Datenbank, Katalog und Lake von selbst, siehe [backup.md](backup.md).
Im Cluster gibt es das noch nicht. Diese Befehle sichern **nur** den aktuellen Datenstand der API:

```bash
kubectl -n threatlake exec threatlake-postgres-0 -- pg_dump -U threatlake -Fc threatlake > backup.dump
kubectl -n threatlake exec -i threatlake-postgres-0 -- pg_restore -U threatlake -d threatlake --clean < backup.dump
```

Nicht enthalten sind der Lake (SeaweedFS) und sein Katalog (Datenbank `lakekeeper`), also die Zeitreise und die
Rohdaten. Beide sind nur gemeinsam brauchbar; den Katalog allein zu sichern hilft nicht.

## Schlüssel tauschen

```bash
kubectl -n threatlake patch secret threatlake-secrets --type merge \
  -p "{\"stringData\":{\"ADMIN_API_KEY\":\"$(openssl rand -hex 32)\"}}"
kubectl -n threatlake rollout restart deployment/threatlake-api
```

Danach das Mail-Passwort unter „Benachrichtigungen“ neu eintragen: Es ist mit diesem Schlüssel verschlüsselt.

Datenbank- und Speicherpasswörter nicht auf diese Weise ändern: PostgreSQL, SeaweedFS und OpenSearch haben
sie beim ersten Start übernommen.
