"""Der Indexer gegen eine echte PostgreSQL; OpenSearch ist durch ein Wörterbuch ersetzt."""

from datetime import UTC, date, datetime

import pytest

from threatlake_collectors import indexer
from threatlake_collectors.epss import EpssCollector, EpssRecord
from threatlake_collectors.kev import KevCollector, KevRecord
from threatlake_collectors.nvd import NvdCollector, parse_cve

from .conftest import load

pytestmark = pytest.mark.integration


@pytest.fixture
def search(monkeypatch):
    docs: dict[str, dict] = {}

    def bulk(_client, actions, chunk_size):
        actions = list(actions)
        docs.update({a["_id"]: a["_source"] for a in actions})
        return len(actions), []

    monkeypatch.setattr(indexer, "client", lambda settings: None)
    monkeypatch.setattr(indexer, "ensure_index", lambda *args: None)
    monkeypatch.setattr(indexer.helpers, "bulk", bulk)
    return docs


def kev(**changes) -> KevRecord:
    values = {"cve_id": "CVE-2024-3400", "vendor": "Palo Alto Networks", "product": "PAN-OS"}
    return KevRecord(**{**values, "date_added": date(2024, 4, 12), **changes})


def test_new_kev_entry_and_epss_value_reach_the_index(settings, conn, search):
    conn.execute("TRUNCATE cve, kev, epss, index_state CASCADE")
    NvdCollector(settings, conn).store([parse_cve(load("nvd_page.json")["vulnerabilities"][0]["cve"])])
    indexer.index(conn, settings, "cves")
    assert search["CVE-2024-3400"]["kev"] is False

    # Beide Fachdaten liegen vor der Marke des Indexers, geschrieben wird aber erst jetzt
    KevCollector(settings, conn).store([kev()])
    today = datetime.now(UTC).date()
    score = EpssRecord(cve="CVE-2024-3400", epss=0.97, percentile=0.99, date=today)
    EpssCollector(settings, conn).store([score])
    indexer.index(conn, settings, "cves")
    assert search["CVE-2024-3400"]["kev"] is True
    assert search["CVE-2024-3400"]["epss"] == pytest.approx(0.97)


def test_unchanged_kev_entries_are_not_touched(settings, conn):
    conn.execute("TRUNCATE kev")

    def stamp():
        return conn.execute("SELECT updated_at FROM kev").fetchone()[0]

    collector = KevCollector(settings, conn)
    collector.store([kev()])
    first = stamp()
    collector.store([kev()])
    assert stamp() == first
    collector.store([kev(ransomware_use="Known")])
    assert stamp() > first
