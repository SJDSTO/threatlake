"""Sicherung und Wiederherstellung: PostgreSQL, Iceberg-Katalog und Lake-Dateien als ein Stand.

Der Katalog (Datenbank ``lakekeeper``) zeigt auf Dateien im Objektspeicher; nur zusammen ergeben beide einen
lesbaren Lake. Deshalb gilt eine Sicherung erst, wenn sich der Katalog währenddessen nicht verändert hat.

Aufbau des Sicherungsordners::

    sets/<Zeitpunkt>/threatlake.dump   Datenbank der API (pg_dump, Format custom)
                     lakekeeper.dump   Iceberg-Katalog
                     env               Kopie der .env; ohne LAKEKEEPER_ENCRYPTION_KEY ist der Katalog wertlos
                     manifest.json     Prüfsummen, Tabellenstände und Liste der Lake-Dateien
    objects/ab/<sha256>                Lake-Dateien, von allen Sicherungen gemeinsam genutzt

Iceberg überschreibt nie eine Datei. Jede Sicherung kopiert daher nur neue Dateien und ist trotzdem
vollständig.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess  # noqa: S404
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

import psycopg
import structlog
from psycopg import sql
from pyarrow import fs

from .settings import Settings

log = structlog.get_logger()

NAME_FORMAT = "%Y-%m-%dT%H%M%SZ"
NAME_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{6}Z")
CHUNK = 1024 * 1024
LOCK_ID = 7_283_001  # Kennung für pg_advisory_lock: höchstens eine Sicherung gleichzeitig
FREE_RESERVE = 1024**3  # so viel Platz soll nach der Sicherung mindestens frei bleiben
# Mit diesen Werten verschlüsselt bzw. speichert der Katalog seine Zugangsdaten
KEYS_BOUND_TO_CATALOG = ("LAKEKEEPER_ENCRYPTION_KEY", "S3_ACCESS_KEY", "S3_SECRET_KEY")


class BackupError(RuntimeError):
    """Sicherung oder Wiederherstellung nicht möglich; die Meldung ist für Menschen gedacht."""


# --- Sicherungsordner -------------------------------------------------------------------------


def parse_name(name: str) -> datetime:
    return datetime.strptime(name, NAME_FORMAT).replace(tzinfo=UTC)


def sets_dir(root: Path) -> Path:
    return root / "sets"


def object_path(root: Path, digest: str) -> Path:
    return root / "objects" / digest[:2] / digest


def list_sets(root: Path) -> list[str]:
    """Namen aller fertigen Sicherungen, älteste zuerst."""
    if not sets_dir(root).is_dir():
        return []
    return sorted(p.name for p in sets_dir(root).iterdir() if NAME_PATTERN.fullmatch(p.name))


def resolve(root: Path, name: str) -> str:
    names = list_sets(root)
    if not names:
        raise BackupError(f"Keine Sicherung in {root} gefunden")
    if name == "latest":
        return names[-1]
    if name not in names:
        raise BackupError(f"Sicherung {name} gibt es nicht. Vorhanden: {', '.join(names)}")
    return name


def read_manifest(root: Path, name: str) -> dict:
    return json.loads((sets_dir(root) / name / "manifest.json").read_text())


def sha256_file(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


# --- Lake-Dateien -----------------------------------------------------------------------------


def lake_files(source: fs.FileSystem, bucket: str) -> list[fs.FileInfo]:
    infos = source.get_file_info(fs.FileSelector(bucket, recursive=True))
    return sorted((i for i in infos if i.type == fs.FileType.File), key=lambda i: i.path)


def _store_object(source: fs.FileSystem, path: str, root: Path) -> str:
    """Kopiert eine Datei unter ihrer Prüfsumme in den Sicherungsordner."""
    tmp = root / "objects" / f".tmp-{os.getpid()}"
    digest = hashlib.sha256()
    with source.open_input_stream(path) as src, tmp.open("wb") as dst:
        while chunk := src.read(CHUNK):
            digest.update(chunk)
            dst.write(chunk)
    target = object_path(root, digest.hexdigest())
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp.replace(target)
    return digest.hexdigest()


def copy_lake(source: fs.FileSystem, bucket: str, root: Path, known: dict[str, dict]) -> dict[str, dict]:
    """Sichert alle Dateien des Buckets. ``known`` sind Einträge früherer Sicherungen; unveränderte Dateien
    (gleicher Name, Größe und Zeit) werden nicht erneut kopiert."""
    (root / "objects").mkdir(parents=True, exist_ok=True)
    result: dict[str, dict] = {}
    todo: list[tuple[str, dict]] = []
    for info in lake_files(source, bucket):
        key = info.path.removeprefix(f"{bucket}/")
        entry = {"size": info.size, "mtime_ns": info.mtime_ns}
        old = known.get(key)
        if (
            old
            and {k: old[k] for k in entry} == entry
            and object_path(root, old["sha256"]).is_file()
            and object_path(root, old["sha256"]).stat().st_size == info.size
        ):
            result[key] = old
        else:
            todo.append((key, entry))

    needed = sum(entry["size"] for _, entry in todo)
    free = shutil.disk_usage(root).free
    if needed + FREE_RESERVE > free:
        raise BackupError(
            f"Zu wenig Speicherplatz: {human(needed)} nötig, {human(free)} frei "
            f"(mindestens {human(FREE_RESERVE)} bleiben reserviert)"
        )
    for key, entry in todo:
        entry["sha256"] = _store_object(source, f"{bucket}/{key}", root)
        result[key] = entry
    log.info("lake_copied", new=len(todo), new_bytes=needed, total=len(result))
    return result


def upload_lake(target: fs.FileSystem, bucket: str, root: Path, files: dict[str, dict]) -> int:
    """Spielt fehlende Dateien in den Bucket zurück; vorhandene bleiben unberührt."""
    present = {i.path.removeprefix(f"{bucket}/"): i.size for i in lake_files(target, bucket)}
    count = 0
    for key, entry in files.items():
        if present.get(key) == entry["size"]:
            continue
        with (
            object_path(root, entry["sha256"]).open("rb") as src,
            target.open_output_stream(f"{bucket}/{key}") as dst,
        ):
            shutil.copyfileobj(src, dst, CHUNK)
        count += 1
    return count


def referenced_files(table) -> set[str]:
    """Alle Dateien, die eine Iceberg-Tabelle für ihren heutigen und ihre früheren Stände braucht."""
    paths = {table.metadata_location}
    seen: set[str] = set()
    for snapshot in table.metadata.snapshots:
        paths.add(snapshot.manifest_list)
        for manifest in snapshot.manifests(table.io):
            if manifest.manifest_path in seen:
                continue
            seen.add(manifest.manifest_path)
            paths.add(manifest.manifest_path)
            for entry in manifest.fetch_manifest_entry(table.io, discard_deleted=True):
                paths.add(entry.data_file.file_path)
    return paths


def load_tables(settings: Settings) -> dict:
    from .lake import _local_io, catalog

    cat = catalog(settings)
    return {
        ".".join(ident): _local_io(cat.load_table(ident), settings)
        for namespace in cat.list_namespaces()
        for ident in cat.list_tables(namespace)
    }


def table_state(tables: dict) -> dict[str, str]:
    """Stand des Katalogs: jede Änderung an einer Tabelle ergibt eine neue Metadaten-Datei."""
    return {name: table.metadata_location for name, table in sorted(tables.items())}


def missing_files(tables: dict, bucket: str, files: dict[str, dict]) -> list[str]:
    prefix = re.compile(rf"^s3[an]?://{re.escape(bucket)}/")
    needed = {prefix.sub("", path) for table in tables.values() for path in referenced_files(table)}
    return sorted(needed - files.keys())


# --- PostgreSQL -------------------------------------------------------------------------------


def database_url(settings: Settings, database: str) -> str:
    return urlunsplit(urlsplit(settings.database_url)._replace(path=f"/{database}"))


def databases(settings: Settings) -> dict[str, str]:
    """Dateiname der Sicherung -> Name der Datenbank."""
    main = urlsplit(settings.database_url).path.lstrip("/")
    return {"threatlake.dump": main, "lakekeeper.dump": settings.lakekeeper_database}


def _pg(tool: str, settings: Settings, database: str, *args: str) -> None:
    url = urlsplit(settings.database_url)
    env = {
        **os.environ,
        "PGHOST": url.hostname or "localhost",
        "PGPORT": str(url.port or 5432),
        "PGUSER": unquote(url.username or ""),
        "PGPASSWORD": unquote(url.password or ""),  # über die Umgebung, nicht in der Prozessliste sichtbar
    }
    try:
        subprocess.run(  # noqa: S603
            [tool, f"--dbname={database}", *args], env=env, check=True, capture_output=True, text=True
        )
    except FileNotFoundError as e:
        raise BackupError(f"{tool} fehlt; bitte im Container ausführen (make backup)") from e
    except subprocess.CalledProcessError as e:
        raise BackupError(f"{tool} für {database} fehlgeschlagen: {e.stderr.strip()}") from e


def _admin(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(database_url(settings, "postgres"), autocommit=True)


@contextmanager
def exclusive(settings: Settings) -> Iterator[None]:
    """Sicherung und Wiederherstellung nie gleichzeitig, auch nicht aus zwei Containern."""
    with _admin(settings) as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_ID,)).fetchone()[0]:
            raise BackupError("Es läuft schon eine Sicherung oder Wiederherstellung")
        yield


def restore_databases(settings: Settings, folder: Path) -> None:
    """Spielt beide Datenbanken erst vollständig neben die alten ein und tauscht sie dann aus.
    Scheitert das Einspielen, sind die bisherigen Daten unverändert."""
    names = databases(settings)

    def ident(name: str, suffix: str = "") -> sql.Identifier:
        return sql.Identifier(name + suffix)

    with _admin(settings) as conn:

        def execute(query: str, *idents: sql.Identifier) -> None:
            conn.execute(sql.SQL(query).format(*idents))

        existing = {row[0] for row in conn.execute("SELECT datname FROM pg_database")}
        leftovers = [f"{db}_alt" for db in names.values() if f"{db}_alt" in existing]
        if leftovers:
            raise BackupError(
                f"Datenbank {', '.join(leftovers)} stammt aus einer abgebrochenen Wiederherstellung. "
                "Bitte prüfen und umbenennen oder löschen."
            )
        for file, db in names.items():
            execute("DROP DATABASE IF EXISTS {}", ident(db, "_neu"))
            execute("CREATE DATABASE {}", ident(db, "_neu"))
            _pg("pg_restore", settings, f"{db}_neu", "--no-owner", "--exit-on-error", str(folder / file))
        for db in names.values():
            conn.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = ANY(%s)",
                ([db, f"{db}_neu"],),
            )
            if db in existing:
                execute("ALTER DATABASE {} RENAME TO {}", ident(db), ident(db, "_alt"))
            execute("ALTER DATABASE {} RENAME TO {}", ident(db, "_neu"), ident(db))
        for db in names.values():
            execute("DROP DATABASE IF EXISTS {}", ident(db, "_alt"))


# --- Aufbewahrung -----------------------------------------------------------------------------


def sets_to_keep(names: list[str], latest: int, daily: int, weekly: int, monthly: int) -> set[str]:
    """Die letzten Sicherungen und dazu die neueste je Tag, Woche und Monat; die allerneueste bleibt immer."""
    newest_first = sorted(names, reverse=True)
    keep = set(newest_first[: max(1, latest)])
    for count, bucket in ((daily, "%Y-%m-%d"), (weekly, "%G-%V"), (monthly, "%Y-%m")):
        periods: dict[str, str] = {}
        for name in newest_first:
            periods.setdefault(parse_name(name).strftime(bucket), name)
        keep.update(list(periods.values())[:count])
    return keep


def prune(root: Path, settings: Settings) -> list[str]:
    """Löscht abgelaufene Sicherungen und danach Lake-Dateien, die keine Sicherung mehr braucht."""
    names = list_sets(root)
    keep = sets_to_keep(
        names,
        settings.backup_latest,
        settings.backup_daily,
        settings.backup_weekly,
        settings.backup_monthly,
    )
    # Zuerst alle Listen lesen: Ist eine beschädigt, bricht das hier ab, bevor etwas gelöscht wird.
    used = {f["sha256"] for name in keep for f in read_manifest(root, name)["files"].values()}
    removed = [name for name in names if name not in keep]
    for name in removed:
        shutil.rmtree(sets_dir(root) / name)
    for path in (root / "objects").glob("*/*"):
        if path.name not in used:
            path.unlink()
    if removed:
        log.info("backups_pruned", removed=removed)
    return removed


# --- Abläufe ----------------------------------------------------------------------------------


def human(size: float) -> str:
    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def create(settings: Settings, attempts: int = 5, pause: float = 30) -> str:
    """Erstellt eine Sicherung und räumt alte auf. Liefert den Namen der neuen Sicherung."""
    from .lake import s3_filesystem

    root = settings.backup_dir
    if not root.is_dir():
        raise BackupError(f"Sicherungsordner {root} fehlt")
    sets_dir(root).mkdir(exist_ok=True)
    source = s3_filesystem(settings)
    with exclusive(settings):
        for stale in [*sets_dir(root).glob(".tmp-*"), *(root / "objects").glob(".tmp-*")]:
            shutil.rmtree(stale) if stale.is_dir() else stale.unlink()
        known: dict[str, dict] = {}
        for name in list_sets(root):
            known.update(read_manifest(root, name)["files"])

        started = datetime.now(UTC)
        folder = sets_dir(root) / f".tmp-{started.strftime(NAME_FORMAT)}"
        folder.mkdir(mode=0o700)
        for attempt in range(1, attempts + 1):
            started = datetime.now(UTC)
            before = table_state(load_tables(settings))
            for file, database in databases(settings).items():
                _pg("pg_dump", settings, database, "--format=custom", f"--file={folder / file}")
            try:
                files = copy_lake(source, settings.lake_bucket, root, known)
                tables = load_tables(settings)
                stable = table_state(tables) == before
            except FileNotFoundError:  # die Wartung hat eine Datei zwischen Auflisten und Kopieren entfernt
                stable = False
            else:
                known.update(files)
            if stable:
                break
            log.warning("lake_changed_during_backup", attempt=attempt)
            if attempt < attempts:
                time.sleep(pause)
        else:
            shutil.rmtree(folder)
            raise BackupError("Der Lake hat sich bei jedem Versuch verändert (läuft gerade ein Collector?)")

        missing = missing_files(tables, settings.lake_bucket, files)
        if missing:
            log.error("lake_files_missing", count=len(missing), examples=missing[:5])
        if settings.backup_env_file and settings.backup_env_file.is_file():
            env_copy = folder / "env"
            env_copy.touch(mode=0o600)
            env_copy.write_bytes(settings.backup_env_file.read_bytes())
        manifest = {
            "version": 1,
            "created_at": started.isoformat(),
            "tables": before,
            "missing": missing,
            "dumps": {
                p.name: {"size": p.stat().st_size, "sha256": sha256_file(p)} for p in sorted(folder.iterdir())
            },
            "files": files,
        }
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=1))
        name = started.strftime(NAME_FORMAT)
        folder.rename(sets_dir(root) / name)
        log.info("backup_created", name=name, files=len(files))
        prune(root, settings)
    return name


def verify(root: Path, name: str) -> list[str]:
    """Liest eine Sicherung vollständig und vergleicht jede Prüfsumme. Liefert die gefundenen Fehler."""
    manifest = read_manifest(root, name)
    expected = {sets_dir(root) / name / file: d["sha256"] for file, d in manifest["dumps"].items()}
    expected |= {object_path(root, f["sha256"]): f["sha256"] for f in manifest["files"].values()}
    problems = [f"Lake-Datei fehlte schon beim Sichern: {key}" for key in manifest["missing"]]
    for path, digest in expected.items():
        if not path.is_file():
            problems.append(f"fehlt: {path.relative_to(root)}")
        elif sha256_file(path) != digest:
            problems.append(f"beschädigt: {path.relative_to(root)}")
    return problems


def _env_values(path: Path) -> dict[str, str]:
    pairs = (line.split("=", 1) for line in path.read_text().splitlines() if re.match(r"\w+=", line))
    return {key: value.strip() for key, value in pairs}


def check_keys(saved: Path, current: Path | None) -> None:
    """Der gesicherte Katalog lässt sich nur mit den Schlüsseln von damals lesen."""
    if not saved.is_file() or current is None or not current.is_file():
        return
    old, new = _env_values(saved), _env_values(current)
    changed = [key for key in KEYS_BOUND_TO_CATALOG if old.get(key) != new.get(key)]
    if changed:
        raise BackupError(
            f"{', '.join(changed)} in der .env passt nicht zur Sicherung. "
            f"Zuerst die gesicherte Datei {saved.parent.name}/env als .env übernehmen."
        )


def restore(settings: Settings, name: str) -> dict:
    """Ersetzt Datenbank und Katalog durch die Sicherung und ergänzt fehlende Lake-Dateien.
    API, Lakekeeper und Trino müssen dabei gestoppt sein (siehe ``scripts/restore.sh``)."""
    from .lake import ensure_bucket, s3_filesystem

    root = settings.backup_dir
    folder = sets_dir(root) / name
    check_keys(folder / "env", settings.backup_env_file)
    damaged = [p for p in verify(root, name) if not p.startswith("Lake-Datei fehlte")]
    if damaged:
        raise BackupError("Sicherung ist nicht vollständig lesbar:\n" + "\n".join(damaged[:20]))
    manifest = read_manifest(root, name)
    with exclusive(settings):
        ensure_bucket(settings)
        uploaded = upload_lake(s3_filesystem(settings), settings.lake_bucket, root, manifest["files"])
        restore_databases(settings, folder)
    log.info("backup_restored", name=name, uploaded=uploaded, files=len(manifest["files"]))
    return manifest


def check_restored(settings: Settings, name: str) -> list[str]:
    """Vergleicht den laufenden Lake mit der Sicherung: gleiche Tabellenstände, alle Dateien vorhanden."""
    from .lake import s3_filesystem

    manifest = read_manifest(settings.backup_dir, name)
    tables = load_tables(settings)
    state = table_state(tables)
    problems = [
        f"Tabelle {table}: anderer Stand als in der Sicherung"
        for table in sorted(state.keys() | manifest["tables"].keys())
        if state.get(table) != manifest["tables"].get(table)
    ]
    bucket = settings.lake_bucket
    present = {i.path.removeprefix(f"{bucket}/"): {} for i in lake_files(s3_filesystem(settings), bucket)}
    problems += [f"Lake-Datei fehlt: {key}" for key in missing_files(tables, bucket, present)]
    return problems


def is_due(root: Path, every: timedelta, now: datetime) -> bool:
    names = list_sets(root)
    return not names or now - parse_name(names[-1]) >= every


def serve(settings: Settings, poll: float = 300, retry: float = 3600) -> None:
    """Sichert, sobald die letzte Sicherung zu alt ist. Fragt alle paar Minuten nach der Uhrzeit, statt lange
    zu schlafen: So holt ein aufgeklapptes Notebook eine verpasste Sicherung gleich nach."""
    every = timedelta(hours=settings.backup_every_hours)
    log.info("backup_service_started", every_hours=settings.backup_every_hours)
    while True:
        wait = poll
        if is_due(settings.backup_dir, every, datetime.now(UTC)):
            try:
                create(settings)
            except Exception as e:
                log.error("backup_failed", error=str(e), retry_in_seconds=retry)
                wait = retry
        time.sleep(wait)
