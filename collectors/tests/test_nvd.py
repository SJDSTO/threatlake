from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from threatlake_collectors.nvd import NVD_URL, NvdCollector, parse_cve

from .conftest import load


def items():
    return [v["cve"] for v in load("nvd_page.json")["vulnerabilities"]]


def test_parse_cve_extracts_fields():
    rec = parse_cve(items()[0])
    assert rec.cve_id == "CVE-2024-3400"
    assert rec.published == datetime(2024, 4, 12, 8, 15, 6, 230000, tzinfo=UTC)  # NVD-Zeit ist UTC
    assert rec.cvss_score == 10.0
    assert rec.cvss_severity == "CRITICAL"
    assert rec.description.startswith("A command injection")  # englische Beschreibung
    assert rec.products == [
        ("paloaltonetworks", "pan-os", "cpe:2.3:o:paloaltonetworks:pan-os:10.2.0:*:*:*:*:*:*:*")
    ]


def test_parse_cve_without_metrics():
    rec = parse_cve(items()[-1])
    assert rec.cvss_score is None and rec.cvss_severity is None
    assert rec.products == []
    assert rec.vuln_status == "Received"


def test_parse_cve_prefers_cvss4():
    raw = items()[0]
    raw["metrics"]["cvssMetricV40"] = [
        {
            "type": "Secondary",
            "cvssData": {"baseScore": 9.3, "baseSeverity": "CRITICAL", "vectorString": "CVSS:4.0/x"},
        }
    ]
    assert parse_cve(raw).cvss_score == 9.3


@respx.mock
def test_full_load_pages_through_all_results(settings):
    page = load("nvd_page.json")
    vulns = page["vulnerabilities"]
    first = {**page, "totalResults": len(vulns), "vulnerabilities": vulns[:4]}
    second = {**page, "totalResults": len(vulns), "startIndex": 4, "vulnerabilities": vulns[4:]}
    route = respx.get(NVD_URL).mock(
        side_effect=[httpx.Response(200, json=first), httpx.Response(200, json=second)]
    )
    collector = NvdCollector(settings, conn=None)
    ids = [rec.cve_id for rec, _raw in collector.fetch()]
    assert len(ids) == len(vulns)
    assert route.calls[1].request.url.params["startIndex"] == "4"


@respx.mock
def test_incremental_run_splits_into_120_day_windows(settings):
    route = respx.get(NVD_URL).mock(
        return_value=httpx.Response(200, json={"totalResults": 0, "vulnerabilities": []})
    )
    since = datetime.now(UTC) - timedelta(days=200)
    collector = NvdCollector(settings, conn=None, since=since)
    collector.limiter.max_calls = 100
    assert list(collector.fetch()) == []
    assert route.call_count == 2
    assert "lastModStartDate" in route.calls[0].request.url.params


def test_api_key_raises_rate_limit(settings):
    settings.nvd_api_key = "abc"
    collector = NvdCollector(settings, conn=None)
    assert collector.limiter.max_calls == 45
    assert collector.client.headers["apiKey"] == "abc"


@respx.mock
def test_empty_page_before_the_end_is_an_error(settings):
    page = load("nvd_page.json")
    respx.get(NVD_URL).mock(
        side_effect=[
            httpx.Response(200, json={**page, "totalResults": 5000}),
            httpx.Response(200, json={"totalResults": 5000, "vulnerabilities": []}),
        ]
    )
    with pytest.raises(RuntimeError, match="leere Seite nach 7 von 5000"):
        list(NvdCollector(settings, conn=None).fetch())
