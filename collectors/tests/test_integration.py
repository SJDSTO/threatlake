"""Integration gegen eine echte PostgreSQL im Container: Schema aus den Flyway-Migrationen,
alle Collector mit aufgezeichneten Antworten, zweiter Lauf ohne Duplikate."""

import shutil

import httpx
import psycopg
import pytest
import respx

from threatlake_collectors.epss import EPSS_URL, EpssCollector
from threatlake_collectors.kev import KEV_URL, KevCollector
from threatlake_collectors.nvd import NVD_URL, NvdCollector
from threatlake_collectors.threatfox import THREATFOX_URL, ThreatFoxCollector

from .conftest import MIGRATIONS, load

pytestmark = pytest.mark.integration


def docker_available() -> bool:
    if not shutil.which("docker"):
        return False
    try:
        import docker

        docker.from_env().ping()
        return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def conn():
    if not docker_available():
        pytest.skip("Docker nicht verfügbar")
    try:
        from testcontainers.community.postgres import PostgresContainer
    except ImportError:
        from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:17", driver=None) as pg:
        with psycopg.connect(pg.get_connection_url(), autocommit=True) as c:
            for f in sorted(MIGRATIONS.glob("V*.sql"), key=lambda p: int(p.name[1:].split("__")[0])):
                c.execute(f.read_text())
            yield c


def run_all(settings, conn):
    with respx.mock:
        respx.get(NVD_URL).mock(return_value=httpx.Response(200, json=load("nvd_page.json")))
        respx.get(settings.kev_url).mock(return_value=httpx.Response(200, json=load("kev.json")))
        respx.get(EPSS_URL).mock(return_value=httpx.Response(200, json=load("epss.json")))
        respx.post(THREATFOX_URL).mock(return_value=httpx.Response(200, json=load("threatfox.json")))
        NvdCollector(settings, conn).run()
        KevCollector(settings, conn).run()
        epss = EpssCollector(settings, conn)
        epss.pause = 0
        epss.run()
        ThreatFoxCollector(settings, conn).run()


def count(conn, table):
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # noqa: S608


def test_collectors_fill_tables_and_are_idempotent(settings, conn):
    assert settings.kev_url == KEV_URL
    run_all(settings, conn)
    first = {t: count(conn, t) for t in ("cve", "cve_product", "kev", "epss", "ioc")}
    assert first == {"cve": 7, "cve_product": 7, "kev": 5, "epss": 5, "ioc": 3}

    run_all(settings, conn)
    second = {t: count(conn, t) for t in first}
    assert second == first  # keine Duplikate

    runs = conn.execute("SELECT source, status, records FROM ingest_run ORDER BY id").fetchall()
    assert len(runs) == 8
    assert all(status == "ok" for _, status, _ in runs)


def test_question_one_exploited_by_vendor_sorted_by_epss(conn):
    rows = conn.execute(
        """
        SELECT k.cve_id FROM kev k JOIN epss_latest e USING (cve_id)
        WHERE lower(k.vendor) = 'microsoft' ORDER BY e.score DESC
        """
    ).fetchall()
    assert [r[0] for r in rows] == ["CVE-2024-21413", "CVE-2024-21412"]


def test_failed_run_is_logged(settings, conn):
    with respx.mock:
        respx.get(settings.kev_url).mock(return_value=httpx.Response(404))
        with pytest.raises(httpx.HTTPStatusError):
            KevCollector(settings, conn).run()
    status, error = conn.execute(
        "SELECT status, error FROM ingest_run WHERE source = 'kev' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert status == "failed" and "404" in error
