from datetime import UTC, datetime, timedelta

import pytest
from pyarrow import fs

from threatlake_collectors import backup


@pytest.fixture
def lake(tmp_path):
    """Ein Ordner anstelle des Objektspeichers."""
    (tmp_path / "s3" / "warehouse" / "silver").mkdir(parents=True)
    (tmp_path / "s3" / "warehouse" / "silver" / "a.parquet").write_bytes(b"alpha")
    (tmp_path / "s3" / "warehouse" / "b.parquet").write_bytes(b"beta")
    root = tmp_path / "backups"
    root.mkdir()
    return fs.SubTreeFileSystem(str(tmp_path / "s3"), fs.LocalFileSystem()), tmp_path / "s3/warehouse", root


@pytest.fixture(autouse=True)
def no_reserve(monkeypatch):
    monkeypatch.setattr(backup, "FREE_RESERVE", 0)


def write_set(root, name, files, missing=()):
    folder = backup.sets_dir(root) / name
    folder.mkdir(parents=True)
    dump = folder / "threatlake.dump"
    dump.write_bytes(b"dump")
    manifest = {
        "tables": {},
        "missing": list(missing),
        "dumps": {dump.name: {"size": 4, "sha256": backup.sha256_file(dump)}},
        "files": files,
    }
    (folder / "manifest.json").write_text(backup.json.dumps(manifest))


def test_copy_is_incremental_and_upload_restores_everything(lake):
    s3, bucket, root = lake
    first = backup.copy_lake(s3, "warehouse", root, {})
    assert set(first) == {"silver/a.parquet", "b.parquet"}

    # Unverändertes wird nicht noch einmal gelesen: Eine Leseoperation würde hier scheitern
    (bucket / "c.parquet").write_bytes(b"gamma")
    (bucket / "b.parquet").chmod(0)
    second = backup.copy_lake(s3, "warehouse", root, first)
    assert second["b.parquet"] == first["b.parquet"]
    assert len(list((root / "objects").glob("*/*"))) == 3

    for path in list(bucket.rglob("*.parquet")):
        path.unlink()
    (bucket / "silver").rmdir()
    (bucket / "silver").mkdir()  # S3 kennt keine Ordner, das lokale Dateisystem schon
    assert backup.upload_lake(s3, "warehouse", root, second) == 3
    assert (bucket / "silver/a.parquet").read_bytes() == b"alpha"
    assert backup.upload_lake(s3, "warehouse", root, second) == 0


def test_damaged_object_is_copied_again(lake):
    s3, _, root = lake
    files = backup.copy_lake(s3, "warehouse", root, {})
    backup.object_path(root, files["b.parquet"]["sha256"]).write_bytes(b"x")
    backup.copy_lake(s3, "warehouse", root, files)
    assert backup.object_path(root, files["b.parquet"]["sha256"]).read_bytes() == b"beta"


def test_copy_refuses_to_fill_the_disk(lake, monkeypatch):
    s3, _, root = lake
    monkeypatch.setattr(backup, "FREE_RESERVE", 1 << 60)
    with pytest.raises(backup.BackupError, match="Speicherplatz"):
        backup.copy_lake(s3, "warehouse", root, {})


def test_verify_finds_missing_and_damaged_files(lake):
    s3, _, root = lake
    files = backup.copy_lake(s3, "warehouse", root, {})
    write_set(root, "2026-12-22T090000Z", files)
    assert backup.verify(root, "2026-12-22T090000Z") == []

    backup.object_path(root, files["b.parquet"]["sha256"]).write_bytes(b"BETA")
    backup.object_path(root, files["silver/a.parquet"]["sha256"]).unlink()
    problems = "\n".join(backup.verify(root, "2026-12-22T090000Z"))
    assert "beschädigt: objects/" in problems and "fehlt: objects/" in problems


def test_retention_keeps_days_weeks_and_months():
    start = datetime(2026, 1, 1, 9, tzinfo=UTC)
    names = [(start + timedelta(days=d)).strftime(backup.NAME_FORMAT) for d in range(356)]
    names.append("2026-12-22T100000Z")  # zweite Sicherung am letzten Tag
    kept = sorted(backup.sets_to_keep(names, latest=1, daily=7, weekly=4, monthly=12))
    assert "2026-12-22T100000Z" in kept and "2026-12-22T090000Z" not in kept
    assert "2026-12-16T090000Z" in kept and "2026-12-14T090000Z" not in kept
    assert "2026-12-13T090000Z" in kept  # Sonntag, letzte Sicherung ihrer Woche
    assert "2026-01-31T090000Z" in kept and "2026-06-30T090000Z" in kept
    assert backup.sets_to_keep(names, 0, 0, 0, 0) == {"2026-12-22T100000Z"}
    assert "2026-12-22T090000Z" in backup.sets_to_keep(names, 3, 7, 4, 12)


def test_prune_removes_only_unreferenced_objects(lake, settings):
    s3, bucket, root = lake
    old = backup.copy_lake(s3, "warehouse", root, {})
    (bucket / "b.parquet").unlink()
    new = backup.copy_lake(s3, "warehouse", root, old)
    write_set(root, "2026-12-21T090000Z", old)
    write_set(root, "2026-12-22T090000Z", new)
    settings.backup_latest = 1
    settings.backup_daily, settings.backup_weekly, settings.backup_monthly = 1, 1, 1

    assert backup.prune(root, settings) == ["2026-12-21T090000Z"]
    assert not backup.object_path(root, old["b.parquet"]["sha256"]).exists()
    assert backup.verify(root, "2026-12-22T090000Z") == []


def test_prune_deletes_nothing_when_a_manifest_is_unreadable(lake, settings):
    s3, _, root = lake
    files = backup.copy_lake(s3, "warehouse", root, {})
    write_set(root, "2026-12-22T090000Z", files)
    (backup.sets_dir(root) / "2026-12-22T090000Z/manifest.json").write_text("{")
    with pytest.raises(ValueError):
        backup.prune(root, settings)
    assert len(list((root / "objects").glob("*/*"))) == 2


def test_restore_needs_the_keys_of_the_catalog(tmp_path):
    saved, current = tmp_path / "env", tmp_path / ".env"
    saved.write_text("LAKEKEEPER_ENCRYPTION_KEY=a\nS3_SECRET_KEY=s\nNVD_API_KEY=1\n")
    current.write_text("LAKEKEEPER_ENCRYPTION_KEY=a\nS3_SECRET_KEY=s\nNVD_API_KEY=2\n")
    backup.check_keys(saved, current)
    current.write_text("LAKEKEEPER_ENCRYPTION_KEY=b\nS3_SECRET_KEY=s\n")
    with pytest.raises(backup.BackupError, match="LAKEKEEPER_ENCRYPTION_KEY"):
        backup.check_keys(saved, current)


def test_due_after_interval(tmp_path):
    now = datetime(2026, 12, 22, 9, tzinfo=UTC)
    assert backup.is_due(tmp_path, timedelta(hours=24), now)
    (tmp_path / "sets/2026-12-21T100000Z").mkdir(parents=True)
    (tmp_path / "sets/.tmp-2026-12-22T080000Z").mkdir()  # abgebrochene Sicherung zählt nicht
    assert not backup.is_due(tmp_path, timedelta(hours=24), now)
    assert backup.is_due(tmp_path, timedelta(hours=23), now)


def test_resolve_names(tmp_path):
    with pytest.raises(backup.BackupError, match="Keine Sicherung"):
        backup.resolve(tmp_path, "latest")
    (tmp_path / "sets/2026-12-21T100000Z").mkdir(parents=True)
    assert backup.resolve(tmp_path, "latest") == "2026-12-21T100000Z"
    with pytest.raises(backup.BackupError, match="gibt es nicht"):
        backup.resolve(tmp_path, "../..")
