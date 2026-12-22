from pyiceberg.catalog.sql import SqlCatalog

from threatlake_collectors.lake import (
    BRONZE_TABLE,
    ICEBERG_SCHEMA,
    PARTITION_SPEC,
    BronzeWriter,
    default_sql_dir,
    split_sql,
)


def make_table(tmp_path):
    catalog = SqlCatalog("test", uri=f"sqlite:///{tmp_path}/catalog.db", warehouse=f"file://{tmp_path}")
    catalog.create_namespace("bronze")
    return catalog.create_table(BRONZE_TABLE, schema=ICEBERG_SCHEMA, partition_spec=PARTITION_SPEC)


def test_bronze_writer_appends_in_batches_and_keeps_history(tmp_path):
    table = make_table(tmp_path)
    writer = BronzeWriter(table, flush_rows=2)
    for i in range(3):
        writer.add("kev", f"CVE-2024-{i}", {"cveID": f"CVE-2024-{i}", "nested": {"ä": i}})
    writer.flush()
    assert writer.written == 3
    snapshots = table.snapshots()
    assert len(snapshots) == 2  # ein Append bei 2 Zeilen, einer beim Abschluss
    rows = table.scan().to_arrow()
    assert rows.num_rows == 3
    assert any('"ä":0' in p for p in rows.column("payload").to_pylist())  # UTF-8 bleibt erhalten
    # Time Travel: der erste Snapshot kennt nur zwei Zeilen
    assert table.scan(snapshot_id=snapshots[0].snapshot_id).to_arrow().num_rows == 2


def test_flush_without_rows_writes_nothing(tmp_path):
    table = make_table(tmp_path)
    BronzeWriter(table).flush()
    assert table.snapshots() == []


def test_split_sql_ignores_comments_and_empty_statements():
    text = "-- Kommentar; mit Semikolon\nCREATE SCHEMA a;\n\nSELECT 1;\n"
    assert split_sql(text) == ["CREATE SCHEMA a", "SELECT 1"]


def test_all_lake_sql_files_parse():
    files = sorted(default_sql_dir().glob("*.sql"))
    assert len(files) >= 7
    for f in files:
        assert split_sql(f.read_text()), f.name


def test_every_append_gets_a_newer_timestamp(tmp_path):
    """Silver übernimmt nur neuere Zeilen: zwei Schreibvorgänge eines Laufs dürfen nie gleich alt sein."""
    table = make_table(tmp_path)
    writer = BronzeWriter(table, flush_rows=2)
    for i in range(6):
        writer.add("nvd", f"CVE-2024-{i}", {"id": i})
    rows = table.scan().to_arrow().to_pylist()
    stamps = {}
    for row in rows:
        stamps.setdefault(row["ingested_at"], []).append(row["record_id"])
    assert len(rows) == 6
    assert [sorted(stamps[s]) for s in sorted(stamps)] == [
        ["CVE-2024-0", "CVE-2024-1"],
        ["CVE-2024-2", "CVE-2024-3"],
        ["CVE-2024-4", "CVE-2024-5"],
    ]
