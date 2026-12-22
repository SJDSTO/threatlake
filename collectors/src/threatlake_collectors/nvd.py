from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from .base import Collector
from .http import RateLimiter, get_json, make_client

NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
PAGE_SIZE = 2000
MAX_WINDOW = timedelta(days=120)  # die NVD erlaubt höchstens 120 Tage je Änderungsfenster


class CveRecord(BaseModel):
    cve_id: str
    published: datetime
    last_modified: datetime
    vuln_status: str | None
    description: str | None
    cvss_score: float | None
    cvss_severity: str | None
    cvss_vector: str | None
    products: list[tuple[str, str, str]]  # (vendor, product, cpe)


def _utc(value: str) -> str:
    # NVD liefert UTC-Zeitstempel ohne Zeitzone
    return value if value.endswith("Z") or "+" in value[10:] else value + "Z"


def _best_metric(metrics: dict) -> dict | None:
    for key in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30"):
        entries = metrics.get(key) or []
        primary = next((m for m in entries if m.get("type") == "Primary"), None)
        if primary or entries:
            return primary or entries[0]
    return None


def parse_cve(cve: dict) -> CveRecord:
    m = _best_metric(cve.get("metrics", {}))
    data = m["cvssData"] if m else {}
    desc = next((d["value"] for d in cve.get("descriptions", []) if d.get("lang") == "en"), None)
    products: set[tuple[str, str, str]] = set()
    for conf in cve.get("configurations", []):
        for node in conf.get("nodes", []):
            for match in node.get("cpeMatch", []):
                if match.get("vulnerable"):
                    parts = match["criteria"].split(":")  # cpe:2.3:a:vendor:product:…
                    if len(parts) > 4:
                        products.add((parts[3], parts[4], match["criteria"]))
    return CveRecord(
        cve_id=cve["id"],
        published=_utc(cve["published"]),
        last_modified=_utc(cve["lastModified"]),
        vuln_status=cve.get("vulnStatus"),
        description=desc,
        cvss_score=data.get("baseScore"),
        cvss_severity=data.get("baseSeverity") or (m or {}).get("baseSeverity"),
        cvss_vector=data.get("vectorString"),
        products=sorted(products),
    )


UPSERT_CVE = """
INSERT INTO cve (cve_id, published, last_modified, vuln_status, description,
                 cvss_score, cvss_severity, cvss_vector, updated_at)
VALUES (%(cve_id)s, %(published)s, %(last_modified)s, %(vuln_status)s, %(description)s,
        %(cvss_score)s, %(cvss_severity)s, %(cvss_vector)s, now())
ON CONFLICT (cve_id) DO UPDATE SET
    published = EXCLUDED.published, last_modified = EXCLUDED.last_modified,
    vuln_status = EXCLUDED.vuln_status, description = EXCLUDED.description,
    cvss_score = EXCLUDED.cvss_score, cvss_severity = EXCLUDED.cvss_severity,
    cvss_vector = EXCLUDED.cvss_vector, updated_at = now()
WHERE cve.last_modified IS DISTINCT FROM EXCLUDED.last_modified
   OR cve.cvss_score IS DISTINCT FROM EXCLUDED.cvss_score
"""


class NvdCollector(Collector):
    source = "nvd"

    def __init__(self, settings, conn, bronze=None, since: datetime | None = None):
        super().__init__(settings, conn, bronze)
        self.since = since
        key = settings.nvd_api_key
        self.client = make_client({"apiKey": key} if key else None)
        self.limiter = RateLimiter(45 if key else 4, 30)  # Puffer unter 50 bzw. 5 pro 30 s

    def fetch(self) -> Iterator[tuple[CveRecord, dict]]:
        if self.since is None:
            yield from self._pages({})
            return
        start, end = self.since, datetime.now(UTC)
        while start < end:
            stop = min(start + MAX_WINDOW, end)
            yield from self._pages(
                {
                    "lastModStartDate": start.isoformat(timespec="milliseconds"),
                    "lastModEndDate": stop.isoformat(timespec="milliseconds"),
                }
            )
            start = stop

    def _pages(self, params: dict) -> Iterator[tuple[CveRecord, dict]]:
        index = 0
        while True:
            self.limiter.wait()
            data = get_json(
                self.client, NVD_URL, params={**params, "startIndex": index, "resultsPerPage": PAGE_SIZE}
            )
            items = data.get("vulnerabilities", [])
            for item in items:
                yield parse_cve(item["cve"]), item["cve"]
            index += len(items)
            total = data["totalResults"]
            if index >= total:
                break
            if not items:
                # Nicht als Erfolg werten: sonst setzt der nächste Lauf hinter der Lücke an
                raise RuntimeError(f"NVD lieferte eine leere Seite nach {index} von {total} CVEs")

    def store(self, batch: list[CveRecord]) -> None:
        assert self.conn is not None  # noqa: S101
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.executemany(UPSERT_CVE, [r.model_dump(exclude={"products"}) for r in batch])
            cur.execute("DELETE FROM cve_product WHERE cve_id = ANY(%s)", ([r.cve_id for r in batch],))
            cur.executemany(
                "INSERT INTO cve_product (cve_id, vendor, product, cpe) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT DO NOTHING",
                [(r.cve_id, v, p, c) for r in batch for (v, p, c) in r.products],
            )
