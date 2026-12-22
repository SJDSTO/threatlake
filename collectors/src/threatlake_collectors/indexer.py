"""Indexer: überträgt neue und geänderte Datensätze aus PostgreSQL nach OpenSearch.

PostgreSQL bleibt die Quelle der Wahrheit; die Indizes lassen sich jederzeit neu aufbauen.
API und Indexer sprechen nur mit den Aliasen ``iocs`` und ``cves``.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import structlog
from opensearchpy import OpenSearch, helpers

from .settings import Settings

log = structlog.get_logger()

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# updated_at ist der Beginn der Transaktion. Schreibt ein Collector noch, während der Indexer liest, liegt
# seine Zeile später knapp vor der Marke. Die Überlappung fängt das auf; doppelt übertragen ist harmlos.
OVERLAP = timedelta(minutes=5)

IOC_SQL = """
SELECT source, source_id, type, value, threat_type, malware_family, confidence,
       first_seen, last_seen, tags, updated_at AS marker
FROM ioc WHERE updated_at > %s
ORDER BY updated_at
"""

# Änderungsmarke einer CVE: eigene Änderung, Aufnahme in KEV oder neuer EPSS-Wert
CVE_SQL = """
WITH changed AS (
    SELECT c.cve_id,
           greatest(c.updated_at, k.updated_at, e.updated_at) AS marker
    FROM cve c
    LEFT JOIN kev k ON k.cve_id = c.cve_id
    LEFT JOIN epss_latest e ON e.cve_id = c.cve_id
)
SELECT c.cve_id, c.published, c.last_modified, c.description, c.cvss_score::float AS cvss_score,
       c.cvss_severity, e.score::float AS epss, (k.cve_id IS NOT NULL) AS kev,
       coalesce((SELECT array_agg(DISTINCT p.vendor) FROM cve_product p WHERE p.cve_id = c.cve_id),
                '{}') AS vendors,
       coalesce((SELECT array_agg(DISTINCT p.product) FROM cve_product p WHERE p.cve_id = c.cve_id),
                '{}') AS products,
       ch.marker
FROM changed ch
JOIN cve c ON c.cve_id = ch.cve_id
LEFT JOIN kev k ON k.cve_id = c.cve_id
LEFT JOIN epss_latest e ON e.cve_id = c.cve_id
WHERE ch.marker > %s
ORDER BY ch.marker
"""

INDEXES = {
    "iocs": {"version": "v1", "sql": IOC_SQL, "id": lambda r: f"{r['source']}-{r['source_id']}"},
    "cves": {"version": "v1", "sql": CVE_SQL, "id": lambda r: r["cve_id"]},
}


def client(settings: Settings) -> OpenSearch:
    auth = (settings.opensearch_user, settings.opensearch_password) if settings.opensearch_password else None
    return OpenSearch(
        hosts=[settings.opensearch_url],
        http_auth=auth,
        verify_certs=settings.opensearch_verify_certs,
        ssl_show_warn=False,
        timeout=60,
    )


def mappings_dir() -> Path:
    for candidate in (
        Path.cwd() / "search" / "mappings",
        Path.cwd().parent / "search" / "mappings",
        Path("/app/search/mappings"),
    ):
        if candidate.is_dir():
            return candidate
    return Path(__file__).resolve().parents[3] / "search" / "mappings"


def ensure_index(os_client: OpenSearch, alias: str, version: str) -> None:
    """Legt den versionierten Index samt Alias an, falls der Alias noch fehlt."""
    if os_client.indices.exists_alias(name=alias):
        return
    index = f"{alias}-{version}"
    if not os_client.indices.exists(index=index):
        body = json.loads((mappings_dir() / f"{index}.json").read_text())
        os_client.indices.create(index=index, body=body)
    os_client.indices.put_alias(index=index, name=alias)
    log.info("index_created", index=index, alias=alias)


def drop_index(os_client: OpenSearch, alias: str) -> None:
    """Entfernt den Index, damit nach einer Wiederherstellung keine neueren Dokumente übrig bleiben."""
    if os_client.indices.exists_alias(name=alias):
        for index_name in os_client.indices.get_alias(name=alias):
            os_client.indices.delete(index=index_name)


def _doc(row: dict) -> dict:
    doc = {k: v for k, v in row.items() if k != "marker"}
    for k, v in doc.items():
        if isinstance(v, datetime):
            doc[k] = v.isoformat()
    return doc


def index(conn, settings: Settings, name: str, full: bool = False, recreate: bool = False) -> int:
    spec = INDEXES[name]
    os_client = client(settings)
    if recreate:
        drop_index(os_client, name)
        full = True
    ensure_index(os_client, name, spec["version"])
    row = (
        None
        if full
        else conn.execute("SELECT last_value FROM index_state WHERE name = %s", (name,)).fetchone()
    )
    since = row[0] if row else EPOCH

    total = 0
    newest = since
    # serverseitiger Cursor (braucht eine Transaktion): nicht alles auf einmal im Speicher
    with conn.transaction(), conn.cursor(name=f"idx_{name}") as cur:
        cur.itersize = 2000
        cur.execute(spec["sql"], (since - OVERLAP if row else since,))
        cols = [c.name for c in cur.description]
        while rows := cur.fetchmany(2000):
            batch = [dict(zip(cols, r, strict=True)) for r in rows]
            actions = ({"_index": name, "_id": spec["id"](r), "_source": _doc(r)} for r in batch)
            ok, _ = helpers.bulk(os_client, actions, chunk_size=1000)
            total += ok
            newest = max(newest, max(r["marker"] for r in batch))
    if total:
        with conn.transaction():
            conn.execute(
                """INSERT INTO index_state (name, last_value) VALUES (%s, %s)
                   ON CONFLICT (name) DO UPDATE SET last_value = EXCLUDED.last_value""",
                (name, newest),
            )
    log.info("indexed", index=name, documents=total)
    return total
