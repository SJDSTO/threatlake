from datetime import datetime
from pathlib import Path

import psycopg
import structlog
import typer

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

# Reihenfolge zählt: EPSS braucht die CVE- und KEV-Liste
COLLECTORS = {
    "nvd": NvdCollector,
    "kev": KevCollector,
    "epss": EpssCollector,
    "threatfox": ThreatFoxCollector,
}
log = structlog.get_logger()


@app.callback()
def main() -> None:
    """Datenquellen abrufen und speichern."""


def last_success(conn: psycopg.Connection, source: str) -> datetime | None:
    row = conn.execute(
        "SELECT max(started_at) FROM ingest_run WHERE source = %s AND status = 'ok'", (source,)
    ).fetchone()
    return row[0] if row else None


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
    days: int = typer.Option(1, help="ThreatFox: IOCs der letzten 1 bis 7 Tage"),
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
                if name == "nvd":
                    if full:
                        start = None
                    else:
                        start = since or last_success(conn, "nvd")
                    NvdCollector(settings, conn, bronze, since=start).run()
                elif name == "threatfox":
                    ThreatFoxCollector(settings, conn, bronze, days=days).run()
                else:
                    COLLECTORS[name](settings, conn, bronze).run()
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
) -> None:
    """Neue Datensätze aus PostgreSQL nach OpenSearch übertragen."""
    from .indexer import INDEXES, index

    names = list(INDEXES) if name == "all" else [name]
    settings = Settings()
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        for n in names:
            if n not in INDEXES:
                raise typer.BadParameter(f"Unbekannter Index: {n}")
            typer.echo(f"{n}: {index(conn, settings, n, full=full)} Dokumente")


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
