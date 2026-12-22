"""Bronze-Schicht des Data Lakes: Rohdaten unverändert als Iceberg-Tabelle.

Die Tabelle ``bronze.raw_records`` hält jede Rohantwort als JSON-Text, partitioniert
nach Quelle und Tag. Silver und Gold baut Trino daraus (siehe ``lake/sql``).
"""

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pyarrow as pa
import structlog
from pyarrow import fs
from pyiceberg.catalog import Catalog, load_catalog
from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.io import load_file_io
from pyiceberg.partitioning import PartitionField, PartitionSpec
from pyiceberg.schema import Schema
from pyiceberg.table import Table
from pyiceberg.transforms import DayTransform, IdentityTransform
from pyiceberg.types import NestedField, StringType, TimestamptzType

from .settings import Settings

log = structlog.get_logger()

BRONZE_NAMESPACE = "bronze"
BRONZE_TABLE = "bronze.raw_records"

ICEBERG_SCHEMA = Schema(
    NestedField(1, "ingested_at", TimestamptzType(), required=True),
    NestedField(2, "source", StringType(), required=True),
    NestedField(3, "record_id", StringType(), required=True),
    NestedField(4, "payload", StringType(), required=True),
)
PARTITION_SPEC = PartitionSpec(
    PartitionField(source_id=2, field_id=1000, transform=IdentityTransform(), name="source"),
    PartitionField(source_id=1, field_id=1001, transform=DayTransform(), name="ingested_day"),
)
ARROW_SCHEMA = pa.schema(
    [
        pa.field("ingested_at", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("source", pa.string(), nullable=False),
        pa.field("record_id", pa.string(), nullable=False),
        pa.field("payload", pa.string(), nullable=False),
    ]
)


def _s3_props(settings: Settings) -> dict[str, str]:
    # Der Collector schreibt mit eigenen Zugangsdaten direkt in den Objektspeicher.
    return {
        "s3.endpoint": settings.s3_endpoint,
        "s3.access-key-id": settings.s3_access_key,
        "s3.secret-access-key": settings.s3_secret_key or "",
        "s3.path-style-access": "true",
        "s3.region": settings.s3_region,
        "s3.remote-signing-enabled": "false",
    }


def catalog(settings: Settings) -> Catalog:
    return load_catalog(
        "lake",
        **{
            "type": "rest",
            "uri": settings.lake_catalog_url,
            "warehouse": settings.lake_warehouse,
            "header.X-Iceberg-Access-Delegation": "",
            **_s3_props(settings),
        },
    )


def _local_io(table: Table, settings: Settings) -> Table:
    """Der Katalog nennt den Speicher so, wie Lakekeeper ihn sieht (z. B. http://seaweedfs:8333).
    Läuft der Collector außerhalb des Compose-Netzes, schreibt er über die eigene Adresse."""
    if table.io.properties.get("s3.endpoint") != settings.s3_endpoint:
        table.io = load_file_io({**table.io.properties, **_s3_props(settings)}, table.metadata_location)
    return table


def bronze_table(settings: Settings) -> Table:
    cat = catalog(settings)
    cat.create_namespace_if_not_exists(BRONZE_NAMESPACE)
    try:
        table = cat.load_table(BRONZE_TABLE)
    except NoSuchTableError:
        table = cat.create_table(BRONZE_TABLE, schema=ICEBERG_SCHEMA, partition_spec=PARTITION_SPEC)
    return _local_io(table, settings)


class BronzeWriter:
    """Sammelt Rohobjekte und schreibt sie gebündelt: wenige große Dateien statt vieler kleiner.

    Jeder Schreibvorgang bekommt einen eigenen, steigenden Zeitstempel. Silver übernimmt nur Zeilen, die
    neuer sind als die letzte übernommene; mit einem Stempel je Lauf gingen Zeilen verloren, sobald die
    Transformation zwischen zwei Schreibvorgängen lief.
    """

    def __init__(self, table: Table, flush_rows: int = 20_000) -> None:
        self.table = table
        self.flush_rows = flush_rows
        self.rows: list[dict] = []
        self.written = 0
        self.last_stamp: datetime | None = None

    def add(self, source: str, record_id: str, payload: dict) -> None:
        self.rows.append(
            {
                "source": source,
                "record_id": record_id,
                "payload": json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            }
        )
        if len(self.rows) >= self.flush_rows:
            self.flush()

    def flush(self) -> None:
        if not self.rows:
            return
        stamp = datetime.now(UTC)
        if self.last_stamp is not None:
            stamp = max(stamp, self.last_stamp + timedelta(microseconds=1))
        self.last_stamp = stamp
        rows = [{"ingested_at": stamp, **row} for row in self.rows]
        self.table.append(pa.Table.from_pylist(rows, schema=ARROW_SCHEMA))
        self.written += len(self.rows)
        log.info("bronze_append", rows=len(self.rows), total=self.written)
        self.rows = []


# --- Einrichtung: Bucket und Lakekeeper-Warehouse -------------------------------------------


def s3_filesystem(settings: Settings) -> fs.S3FileSystem:
    url = urlparse(settings.s3_endpoint)
    return fs.S3FileSystem(
        access_key=settings.s3_access_key,
        secret_key=settings.s3_secret_key,
        endpoint_override=url.netloc,
        scheme=url.scheme or "http",
        region=settings.s3_region,
        allow_bucket_creation=True,
    )


def ensure_bucket(settings: Settings) -> None:
    s3 = s3_filesystem(settings)
    info = s3.get_file_info(settings.lake_bucket)
    if info.type == fs.FileType.NotFound:
        s3.create_dir(settings.lake_bucket)
        log.info("bucket_created", bucket=settings.lake_bucket)


def ensure_warehouse(settings: Settings) -> None:
    """Richtet Lakekeeper einmalig ein (Bootstrap) und legt das Warehouse an."""
    base = settings.lake_management_url.rstrip("/")
    with httpx.Client(timeout=30) as client:
        info = client.get(f"{base}/v1/info").raise_for_status().json()
        if not info.get("bootstrapped", False):
            client.post(f"{base}/v1/bootstrap", json={"accept-terms-of-use": True}).raise_for_status()
            log.info("lakekeeper_bootstrapped")
        names = [
            w["name"] for w in client.get(f"{base}/v1/warehouse").raise_for_status().json()["warehouses"]
        ]
        if settings.lake_warehouse in names:
            return
        body = {
            "warehouse-name": settings.lake_warehouse,
            "storage-profile": {
                "type": "s3",
                "bucket": settings.lake_bucket,
                "key-prefix": settings.lake_warehouse,
                "endpoint": settings.s3_internal_endpoint,
                "region": settings.s3_region,
                "path-style-access": True,
                "flavor": "s3-compat",
                "sts-enabled": False,
                "remote-signing-enabled": False,  # Clients nutzen eigene Zugangsdaten
            },
            "storage-credential": {
                "type": "s3",
                "credential-type": "access-key",
                "aws-access-key-id": settings.s3_access_key,
                "aws-secret-access-key": settings.s3_secret_key,
            },
        }
        resp = client.post(f"{base}/v1/warehouse", json=body)
        if resp.status_code >= 400:
            raise RuntimeError(f"Warehouse anlegen fehlgeschlagen: {resp.status_code} {resp.text}")
        log.info("warehouse_created", warehouse=settings.lake_warehouse)


# --- Silver und Gold über Trino --------------------------------------------------------------


def split_sql(text: str) -> list[str]:
    """Zerlegt eine SQL-Datei in Anweisungen (Trino nimmt nur eine je Aufruf)."""
    no_comments = re.sub(r"^\s*--.*$", "", text, flags=re.M)
    return [s.strip() for s in no_comments.split(";") if s.strip()]


def default_sql_dir() -> Path:
    for candidate in (Path.cwd() / "lake" / "sql", Path.cwd().parent / "lake" / "sql", Path("/app/lake/sql")):
        if candidate.is_dir():
            return candidate
    return Path(__file__).resolve().parents[3] / "lake" / "sql"


def run_transforms(settings: Settings, sql_dir: Path, pattern: str = "[0-9]*.sql") -> int:
    import trino

    url = urlparse(settings.trino_url)
    conn = trino.dbapi.connect(
        host=url.hostname,
        port=url.port or 8080,
        http_scheme=url.scheme or "http",
        user="lake-transform",
        catalog="lake",
    )
    executed = 0
    for path in sorted(sql_dir.glob(pattern)):
        for statement in split_sql(path.read_text()):
            log.info("trino_sql", file=path.name, sql=statement.splitlines()[0][:100])
            cur = conn.cursor()
            cur.execute(statement)
            cur.fetchall()
            executed += 1
    return executed
