from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import Any

import psycopg
import structlog
from pydantic import BaseModel

from .settings import Settings

log = structlog.get_logger()


class Collector(ABC):
    """Gemeinsamer Ablauf: abrufen, prüfen, in Batches speichern, Lauf protokollieren.

    Jeder Collector liefert in ``fetch()`` Paare aus geprüftem Datensatz und Rohobjekt.
    Der Datensatz geht per Upsert nach PostgreSQL, das Rohobjekt unverändert in die
    Bronze-Schicht des Lakes (falls aktiviert).
    """

    source: str
    partial = False  # True: holt bewusst nur einen Ausschnitt, zählt nicht als Aufsetzpunkt

    def __init__(self, settings: Settings, conn: psycopg.Connection | None, bronze: Any = None):
        self.settings = settings
        self.conn = conn
        self.bronze = bronze  # threatlake_collectors.lake.BronzeWriter oder None

    @abstractmethod
    def fetch(self) -> Iterator[tuple[BaseModel, dict]]: ...

    @abstractmethod
    def store(self, batch: list[Any]) -> None: ...

    @staticmethod
    def record_id(record: BaseModel) -> str:
        return str(getattr(record, "cve_id", None) or getattr(record, "source_id", ""))

    def run(self, batch_size: int = 500) -> int:
        run_id = self._start()
        count = 0
        try:
            batch: list[BaseModel] = []
            for record, raw in self.fetch():
                batch.append(record)
                if self.bronze is not None:
                    self.bronze.add(self.source, self.record_id(record), raw)
                if len(batch) >= batch_size:
                    self.store(batch)
                    count += len(batch)
                    batch = []
            if batch:
                self.store(batch)
                count += len(batch)
            if self.bronze is not None:
                self.bronze.flush()
        except Exception as exc:
            self._finish(run_id, "failed", count, repr(exc)[:2000])
            log.error("ingest_failed", source=self.source, records=count, error=repr(exc))
            raise
        self._finish(run_id, "ok", count)
        log.info("ingest_done", source=self.source, records=count)
        return count

    def _start(self) -> int:
        assert self.conn is not None  # noqa: S101
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ingest_run (source, status, partial) VALUES (%s, 'running', %s) RETURNING id",
                (self.source, self.partial),
            )
            row = cur.fetchone()
            assert row is not None  # noqa: S101
            return row[0]

    def _finish(self, run_id: int, status: str, records: int, error: str | None = None) -> None:
        assert self.conn is not None  # noqa: S101
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute(
                "UPDATE ingest_run SET finished_at = now(), status = %s, records = %s, error = %s "
                "WHERE id = %s",
                (status, records, error, run_id),
            )
