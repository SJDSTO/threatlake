"""Führt lake/sql mit einem echten Trino aus (Iceberg mit Katalog und Dateien im Container)."""

import json
from datetime import UTC, datetime, timedelta

import pytest
import trino

from threatlake_collectors.lake import default_sql_dir, run_transforms
from threatlake_collectors.nvd import parse_cve

from .conftest import docker_available

pytestmark = pytest.mark.integration

CATALOG = """connector.name=iceberg
iceberg.catalog.type=TESTING_FILE_METASTORE
hive.metastore.catalog.dir=local:///metastore
fs.native-local.enabled=true
local.location=/tmp
"""
T0 = datetime(2026, 12, 21, 12, tzinfo=UTC)


@pytest.fixture(scope="module")
def lake(tmp_path_factory):
    if not docker_available():
        pytest.skip("Docker nicht verfügbar")
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.waiting_utils import wait_for_logs

    catalog = tmp_path_factory.mktemp("trino") / "lake.properties"
    catalog.write_text(CATALOG)
    catalog.chmod(0o644)
    container = (
        DockerContainer("trinodb/trino:484")
        .with_exposed_ports(8080)
        .with_volume_mapping(str(catalog), "/etc/trino/catalog/lake.properties", "ro")
    )
    with container as c:
        wait_for_logs(c, "SERVER STARTED", timeout=120)
        host, port = c.get_container_host_ip(), int(c.get_exposed_port(8080))
        connection = trino.dbapi.connect(host=host, port=port, user="test", catalog="lake")

        def sql(statement, params=None):
            cursor = connection.cursor()
            cursor.execute(statement, params) if params else cursor.execute(statement)
            return cursor.fetchall()

        sql("CREATE SCHEMA lake.bronze")
        sql(
            "CREATE TABLE lake.bronze.raw_records (ingested_at timestamp(6) with time zone, "
            "source varchar, record_id varchar, payload varchar)"
        )
        sql.url = f"http://{host}:{port}"
        yield sql


def metric(kind, score, severity):
    return {"type": kind, "cvssData": {"baseScore": score, "baseSeverity": severity, "vectorString": "v"}}


def cve(number, metrics):
    return {
        "id": f"CVE-2026-{number}",
        "published": "2026-11-05T10:00:00.000",
        "lastModified": "2026-12-20T10:00:00.000",
        "vulnStatus": "Analyzed",
        "descriptions": [{"lang": "en", "value": "Test"}],
        "metrics": metrics,
    }


def test_silver_rates_cves_like_postgres_and_repairs_old_rows(lake, settings):
    settings.trino_url = lake.url
    secondary, primary = metric("Secondary", 9.8, "CRITICAL"), metric("Primary", 7.5, "HIGH")
    raws = [
        cve(1001, {"cvssMetricV31": [secondary, primary]}),
        cve(1002, {"cvssMetricV31": [secondary]}),
        cve(1003, {"cvssMetricV31": [primary], "cvssMetricV40": [metric("Secondary", 9.3, "CRITICAL")]}),
        cve(1004, {"cvssMetricV40": [], "cvssMetricV30": [primary]}),
        cve(1005, {}),
    ]

    def ingest(at):
        for raw in raws:
            lake(
                "INSERT INTO lake.bronze.raw_records "
                "VALUES (CAST(? AS timestamp(6) with time zone), 'nvd', ?, ?)",
                (at.strftime("%Y-%m-%d %H:%M:%S.%f UTC"), raw["id"], json.dumps(raw)),
            )
        run_transforms(settings, default_sql_dir())

    def silver():
        return dict(
            (row[0], (row[1], row[2]))
            for row in lake("SELECT cve_id, cvss_score, cvss_severity FROM lake.silver.cve")
        )

    expected = {r.cve_id: (r.cvss_score, r.cvss_severity) for r in map(parse_cve, raws)}
    ingest(T0)
    assert silver() == expected

    # Zeile aus v1.0.0 mit falscher Bewertung: ein erneuter Abruf korrigiert sie ohne neue NVD-Änderung
    lake(
        "UPDATE lake.silver.cve SET cvss_score = 9.8, cvss_severity = 'CRITICAL' "
        "WHERE cve_id = 'CVE-2026-1001'"
    )
    ingest(T0 + timedelta(hours=1))
    assert silver() == expected


def test_silver_keeps_one_row_per_cve_with_its_latest_state(lake, settings):
    settings.trino_url = lake.url
    at = T0 + timedelta(days=1)
    old = cve(2001, {"cvssMetricV31": [metric("Primary", 5.0, "MEDIUM")]})
    new = cve(2001, {"cvssMetricV31": [metric("Primary", 8.1, "HIGH")]})
    twice = cve(2002, {"cvssMetricV31": [metric("Primary", 7.5, "HIGH")]})
    # 2001 kommt in zwei Läufen vor, 2002 doppelt mit demselben Zeitstempel
    for raw, stamp in [(new, at + timedelta(hours=1)), (old, at), (twice, at), (twice, at)]:
        lake(
            "INSERT INTO lake.bronze.raw_records "
            "VALUES (CAST(? AS timestamp(6) with time zone), 'nvd', ?, ?)",
            (stamp.strftime("%Y-%m-%d %H:%M:%S.%f UTC"), raw["id"], json.dumps(raw)),
        )
    run_transforms(settings, default_sql_dir())
    run_transforms(settings, default_sql_dir())

    rows = lake(
        "SELECT cve_id, cvss_score FROM lake.silver.cve "
        "WHERE cve_id IN ('CVE-2026-2001', 'CVE-2026-2002') ORDER BY cve_id"
    )
    assert [tuple(row) for row in rows] == [("CVE-2026-2001", 8.1), ("CVE-2026-2002", 7.5)]
