import httpx
import pytest
import respx

from threatlake_collectors.epss import EPSS_URL, EpssCollector
from threatlake_collectors.kev import KEV_URL, KevCollector
from threatlake_collectors.threatfox import THREATFOX_URL, ThreatFoxCollector

from .conftest import load


@respx.mock
def test_kev_parses_catalog(settings):
    respx.get(KEV_URL).mock(return_value=httpx.Response(200, json=load("kev.json")))
    records = [r for r, _ in KevCollector(settings, conn=None).fetch()]
    assert records[0].cve_id == "CVE-2024-3400"
    assert records[1].ransomware_use == "Known"
    assert str(records[0].date_added) == "2024-04-12"


@respx.mock
def test_epss_values_arrive_as_text_and_are_converted(settings, monkeypatch):
    ids = [f"CVE-2024-{i:04d}" for i in range(150)]
    monkeypatch.setattr(EpssCollector, "cve_ids", lambda self: ids)
    route = respx.get(EPSS_URL).mock(return_value=httpx.Response(200, json=load("epss.json")))
    collector = EpssCollector(settings, conn=None)
    collector.pause = 0
    records = [r for r, _ in collector.fetch()]
    assert route.call_count == 2  # 150 CVEs in Blöcken zu 100
    assert records[0].score == pytest.approx(0.94383)
    assert EpssCollector.record_id(records[0]) == "CVE-2024-3400@2026-12-18"


@respx.mock
def test_threatfox_parses_iocs(settings):
    route = respx.post(THREATFOX_URL).mock(return_value=httpx.Response(200, json=load("threatfox.json")))
    records = [r for r, _ in ThreatFoxCollector(settings, conn=None, days=3).fetch()]
    assert route.calls[0].request.headers["Auth-Key"] == "test-key"
    assert route.calls[0].request.read() == b'{"query":"get_iocs","days":3}'
    first, second, _ = records
    assert first.type == "ip:port" and first.malware_family == "Cobalt Strike"
    assert first.first_seen.isoformat() == "2026-12-17T08:15:02+00:00"
    assert second.tags == []  # ThreatFox liefert null statt leerer Liste


@respx.mock
def test_threatfox_no_result_is_not_an_error(settings):
    respx.post(THREATFOX_URL).mock(return_value=httpx.Response(200, json={"query_status": "no_result"}))
    assert list(ThreatFoxCollector(settings, conn=None).fetch()) == []


def test_threatfox_requires_key(settings):
    settings.abusech_auth_key = None
    with pytest.raises(RuntimeError, match="ABUSECH_AUTH_KEY"):
        list(ThreatFoxCollector(settings, conn=None).fetch())


def test_threatfox_days_are_clamped(settings):
    assert ThreatFoxCollector(settings, conn=None, days=30).days == 7
