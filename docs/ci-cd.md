# CI/CD

Drei Workflows unter `.github/workflows/` und Dependabot. Aktionen von Drittanbietern sind auf einen
Commit-SHA gepinnt, weil sich Tags nachträglich verschieben lassen (Angriffsweg über die Lieferkette).
Dependabot aktualisiert die SHAs.

## `ci.yml` – jeder Pull Request

```mermaid
flowchart LR
  ch[changes<br/>Pfadfilter] --> co[collectors]
  ch --> api
  ch --> cmp[compose]
  ch --> helm[helm<br/>Lint + k3d-Testlauf]
  ch --> inf[infra<br/>Terraform + Ansible]
  lint[lint<br/>Ruff + gitleaks] --> ok[ci-ok]
  co --> ok
  api --> ok
  cmp --> ok
  helm --> ok
  inf --> ok
```

- Ein Pfadfilter überspringt Jobs, die eine Änderung nicht betrifft.
- **`ci-ok`** ist der einzige Pflicht-Check. Er ist grün, wenn kein Job fehlgeschlagen ist; übersprungene
  Jobs zählen als bestanden. So bleibt kein Pull Request „ausstehend“ hängen.
- Der Job **`helm`** spielt den lokalen Ablauf aus [kubernetes-lokal.md](kubernetes-lokal.md) auf dem Runner
  nach: k3d-Cluster, Images bauen, Chart installieren, Smoke-Test über den Ingress, ein Index-Lauf und eine
  Probe, dass PostgreSQL für fremde Pods gesperrt ist.

**Branch-Regel einrichten** (einmal, unter Settings → Rules → Rulesets): für `main` „Require status checks
to pass“ mit dem Check `ci-ok`. Die alten Checks `lint` und `test` gibt es nicht mehr.

## `build.yml` – Images

| Ereignis | Ergebnis |
|---|---|
| Pull Request | amd64-Image bauen und mit Trivy prüfen, nichts veröffentlichen |
| Push auf `main` | `ghcr.io/sjdsto/threatlake-api` und `-collectors` für amd64 und arm64, Tags `main` und Commit-SHA, mit SBOM und Provenance |
| Tag `v1.2.3` | zusätzlich die Tags `1.2.3` und `1.2` |

Trivy schreibt einen Bericht (CRITICAL und HIGH) ins Log und lässt den Job bei kritischen Lücken scheitern,
für die es schon eine Korrektur gibt.

**Pakete öffentlich machen** (einmal nach dem ersten Lauf auf `main`): GitHub → dein Profil → Packages →
`threatlake-api` → Package settings → Change visibility → Public; ebenso `threatlake-collectors`. Dann kann
jeder Cluster die Images ohne Anmeldung ziehen.

## `release.yml` – Releases

```bash
git checkout main && git pull
git tag -a v1.0.0 -m "ThreatLake 1.0"
git push origin v1.0.0
```

Der Workflow erzeugt ein GitHub-Release mit Notes aus den PR-Titeln und hängt den Helm-Chart an, dessen
Image-Tag auf die Version zeigt. Saubere PR-Titel nach Conventional Commits (`feat:`, `fix:`, `ci:`) zahlen
sich hier aus.

## Dependabot

Wöchentliche Pull Requests für Python (uv), Java (Maven), Docker-Basis-Images und GitHub Actions, monatlich
für Terraform-Provider. Kleine Updates kommen gebündelt in einem PR pro Ökosystem.
