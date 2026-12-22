import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import structlog
import typer

from .base import Collector
from .epss import EpssCollector
from .kev import KevCollector
from .nvd import NvdCollector
from .settings import Settings
from .threatfox import ThreatFoxCollector

app = typer.Typer(
    help="ThreatLake: öffentliche Sicherheitsdaten sammeln, im Lake ablegen, durchsuchbar machen."
)
lake_app = typer.Typer(help="Data Lake (Iceberg, Lakekeeper, Trino)")
app.add_typer(lake_app, name="lake")
backup_app = typer.Typer(help="Sicherung von PostgreSQL, Iceberg-Katalog und Lake-Dateien")
app.add_typer(backup_app, name="backup")
notify_app = typer.Typer(help="E-Mail bei neuen ausgenutzten Lücken der eigenen Hersteller")
app.add_typer(notify_app, name="notify")

# Reihenfolge zählt: EPSS braucht die CVE- und KEV-Liste
COLLECTORS = {
    "nvd": NvdCollector,
    "kev": KevCollector,
    "epss": EpssCollector,
    "threatfox": ThreatFoxCollector,
}
THREATFOX_MAX_DAYS = 7
log = structlog.get_logger()


@app.callback()
def main() -> None:
    """Datenquellen abrufen und speichern."""


def last_success(conn: psycopg.Connection, source: str) -> datetime | None:
    row = conn.execute(
        "SELECT max(started_at) FROM ingest_run WHERE source = %s AND status = 'ok' AND NOT partial",
        (source,),
    ).fetchone()
    return row[0] if row else None


def threatfox_days(last: datetime | None, now: datetime) -> int:
    """Tage, die die Zeit seit dem letzten erfolgreichen Lauf abdecken (Quelle: höchstens 7)."""
    if last is None:
        return THREATFOX_MAX_DAYS
    needed = math.ceil((now - last + timedelta(hours=1)) / timedelta(days=1))  # eine Stunde Reserve
    if needed > THREATFOX_MAX_DAYS:
        log.warning("threatfox_gap", last_success=last.isoformat(), max_days=THREATFOX_MAX_DAYS)
    return max(1, min(needed, THREATFOX_MAX_DAYS))


def make_collector(
    name: str,
    settings: Settings,
    conn: psycopg.Connection,
    bronze=None,
    full: bool = False,
    since: datetime | None = None,
    days: int | None = None,
) -> Collector:
    """Collector mit dem passenden Zeitraum. Läufe, die eine Lücke offen lassen, gelten als ``partial``."""
    last = last_success(conn, name)
    if name == "nvd":
        if since is not None and since.tzinfo is None:
            since = since.replace(tzinfo=UTC)
        nvd = NvdCollector(settings, conn, bronze, since=None if full else since or last)
        nvd.partial = nvd.since is not None and (last is None or nvd.since > last)
        return nvd
    if name == "threatfox":
        needed = threatfox_days(last, datetime.now(UTC))
        threatfox = ThreatFoxCollector(settings, conn, bronze, days=needed if days is None else days)
        threatfox.partial = threatfox.days < needed
        return threatfox
    return COLLECTORS[name](settings, conn, bronze)


def _bronze(settings: Settings):
    if not settings.lake_enabled:
        return None
    from .lake import BronzeWriter, bronze_table

    return BronzeWriter(bronze_table(settings), settings.bronze_flush_rows)


@app.command()
def run(
    source: str = typer.Argument(help="nvd, kev, epss, threatfox oder all"),
    full: bool = typer.Option(False, help="NVD komplett neu laden (Erstbefüllung)"),
    since: datetime | None = typer.Option(None, help="NVD-Änderungen ab diesem Zeitpunkt (UTC)"),
    days: int | None = typer.Option(
        None, help="ThreatFox: IOCs der letzten 1 bis 7 Tage (Standard: seit dem letzten Lauf)"
    ),
    skip_missing_keys: bool = typer.Option(
        True, help="ThreatFox überspringen, wenn ABUSECH_AUTH_KEY fehlt (nur bei 'all')"
    ),
) -> None:
    """Einen oder alle Collector starten."""
    names = list(COLLECTORS) if source == "all" else [source]
    unknown = [n for n in names if n not in COLLECTORS]
    if unknown:
        raise typer.BadParameter(f"Unbekannte Quelle: {', '.join(unknown)}")
    settings = Settings()
    failed: list[str] = []
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        for name in names:
            if (
                name == "threatfox"
                and source == "all"
                and skip_missing_keys
                and not settings.abusech_auth_key
            ):
                log.warning("skipped", source=name, reason="ABUSECH_AUTH_KEY fehlt")
                continue
            bronze = _bronze(settings)
            try:
                make_collector(name, settings, conn, bronze, full=full, since=since, days=days).run()
            except Exception:
                if source != "all":
                    raise
                failed.append(name)  # ein Fehler stoppt nicht die übrigen Quellen
    if failed:
        typer.echo(f"Fehlgeschlagen: {', '.join(failed)}", err=True)
        raise typer.Exit(1)


@app.command("index")
def index_cmd(
    name: str = typer.Argument("all", help="iocs, cves oder all"),
    full: bool = typer.Option(False, help="Alles neu übertragen statt nur Änderungen"),
    recreate: bool = typer.Option(False, help="Index vorher löschen und neu anlegen"),
) -> None:
    """Neue Datensätze aus PostgreSQL nach OpenSearch übertragen."""
    from .indexer import INDEXES, index

    names = list(INDEXES) if name == "all" else [name]
    settings = Settings()
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        for n in names:
            if n not in INDEXES:
                raise typer.BadParameter(f"Unbekannter Index: {n}")
            typer.echo(f"{n}: {index(conn, settings, n, full=full, recreate=recreate)} Dokumente")


@lake_app.command("init")
def lake_init() -> None:
    """Bucket, Lakekeeper-Warehouse und Bronze-Tabelle anlegen (idempotent)."""
    from .lake import bronze_table, ensure_bucket, ensure_warehouse

    settings = Settings()
    ensure_bucket(settings)
    ensure_warehouse(settings)
    table = bronze_table(settings)
    typer.echo(f"Bronze-Tabelle bereit: {table.name()}")


@lake_app.command("transform")
def lake_transform(
    sql_dir: Path = typer.Option(None, help="Ordner mit den SQL-Dateien (Standard: lake/sql)"),
) -> None:
    """Silver- und Gold-Tabellen mit Trino aus Bronze bauen."""
    from .lake import default_sql_dir, run_transforms

    count = run_transforms(Settings(), sql_dir or default_sql_dir())
    typer.echo(f"{count} SQL-Anweisungen ausgeführt")


@lake_app.command("maintain")
def lake_maintain(
    sql_dir: Path = typer.Option(None, help="Ordner mit den SQL-Dateien (Standard: lake/sql)"),
) -> None:
    """Wartung: kleine Dateien zusammenfassen, alte Snapshots und verwaiste Dateien entfernen."""
    from .lake import default_sql_dir, run_transforms

    count = run_transforms(Settings(), sql_dir or default_sql_dir(), pattern="maintenance.sql")
    typer.echo(f"{count} Wartungsschritte ausgeführt")


LATEST = typer.Argument("latest", help="Name der Sicherung, z. B. 2026-12-22T090000Z")


def _fail(message: str) -> typer.Exit:
    typer.echo(message, err=True)
    return typer.Exit(1)


@backup_app.command("create")
def backup_create() -> None:
    """Jetzt sichern."""
    from .backup import BackupError, create

    try:
        typer.echo(f"Sicherung {create(Settings())} erstellt")
    except BackupError as e:
        raise _fail(f"Sicherung fehlgeschlagen: {e}") from e


@backup_app.command("serve")
def backup_serve() -> None:
    """Dauerhaft laufen und regelmäßig sichern (Dienst "backup" in Docker Compose)."""
    from .backup import serve

    serve(Settings())


@backup_app.command("list")
def backup_list() -> None:
    """Vorhandene Sicherungen anzeigen."""
    from .backup import human, list_sets, read_manifest

    root = Settings().backup_dir
    for name in list_sets(root):
        manifest = read_manifest(root, name)
        size = sum(f["size"] for part in ("dumps", "files") for f in manifest[part].values())
        note = f"  ACHTUNG: {len(manifest['missing'])} Lake-Dateien fehlten" if manifest["missing"] else ""
        typer.echo(
            f"{name}  {human(size):>8}  {len(manifest['tables'])} Tabellen, "
            f"{len(manifest['files'])} Lake-Dateien{note}"
        )


@backup_app.command("verify")
def backup_verify(name: str = LATEST) -> None:
    """Alle Prüfsummen einer Sicherung nachrechnen."""
    from .backup import BackupError, resolve, verify

    root = Settings().backup_dir
    try:
        name = resolve(root, name)
    except BackupError as e:
        raise _fail(str(e)) from e
    if problems := verify(root, name):
        raise _fail("\n".join(problems))
    typer.echo(f"Sicherung {name} ist vollständig und unbeschädigt")


@backup_app.command("status")
def backup_status() -> None:
    """Fehler, wenn die letzte Sicherung überfällig ist (Healthcheck des Dienstes)."""
    from .backup import is_due, list_sets

    settings = Settings()
    overdue = is_due(settings.backup_dir, timedelta(hours=2 * settings.backup_every_hours), datetime.now(UTC))
    last = (list_sets(settings.backup_dir) or ["keine"])[-1]
    if overdue:
        raise _fail(f"Überfällig, letzte Sicherung: {last}")
    typer.echo(f"Letzte Sicherung: {last}")


@backup_app.command("restore")
def backup_restore(
    name: str = LATEST,
    yes: bool = typer.Option(False, "--yes", help="Ohne Rückfrage; ersetzt den aktuellen Datenstand"),
) -> None:
    """Datenstand aus einer Sicherung zurückholen (üblicher Weg: make restore)."""
    from .backup import BackupError, resolve, restore

    settings = Settings()
    try:
        name = resolve(settings.backup_dir, name)
        if not yes:
            typer.confirm(f"Aktuellen Datenstand durch die Sicherung {name} ersetzen?", abort=True)
        restore(settings, name)
    except BackupError as e:
        raise _fail(f"Wiederherstellung fehlgeschlagen: {e}") from e
    typer.echo(f"Sicherung {name} eingespielt")


@backup_app.command("check")
def backup_check(name: str = LATEST) -> None:
    """Nach der Wiederherstellung: stimmt der laufende Lake mit der Sicherung überein?"""
    from .backup import check_restored, resolve

    settings = Settings()
    name = resolve(settings.backup_dir, name)
    if problems := check_restored(settings, name):
        raise _fail("\n".join(problems))
    typer.echo(f"Lake entspricht der Sicherung {name}")


@notify_app.command("serve")
def notify_serve() -> None:
    """Dauerhaft laufen: KEV stündlich abrufen und Neues melden (Dienst "notify" in Docker Compose)."""
    from .notify import serve

    serve(Settings())


@notify_app.command("test")
def notify_test() -> None:
    """Testmail senden und die Schreibweise der Hersteller prüfen."""
    from .notify import NotifyError, send_test

    settings = Settings()
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        try:
            typer.echo(send_test(conn, settings))
        except NotifyError as e:
            raise _fail(str(e)) from e


@notify_app.command("vendors")
def notify_vendors() -> None:
    """Alle Hersteller im KEV-Katalog mit der Zahl ihrer Einträge anzeigen."""
    with psycopg.connect(Settings().database_url, autocommit=True) as conn:
        for vendor, count in conn.execute("SELECT vendor, count(*) FROM kev GROUP BY 1 ORDER BY 2 DESC, 1"):
            typer.echo(f"{count:>5}  {vendor}")


@notify_app.command("status")
def notify_status() -> None:
    """Fehler, wenn Abruf oder Versand hängt (Healthcheck des Dienstes)."""
    from .notify import problems

    settings = Settings()
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        if found := problems(conn, settings, datetime.now(UTC)):
            raise _fail("; ".join(found))
    typer.echo("In Ordnung")
