import time
from collections.abc import Iterator
from datetime import date

from pydantic import BaseModel, Field

from .base import Collector
from .http import get_json, make_client

EPSS_URL = "https://api.first.org/data/v1/epss"
CHUNK = 100


class EpssRecord(BaseModel):
    cve_id: str = Field(alias="cve")
    score: float = Field(alias="epss")  # kommt als Text, pydantic wandelt um
    percentile: float
    score_date: date = Field(alias="date")


class EpssCollector(Collector):
    """Holt EPSS-Werte für KEV-Einträge und jüngere schwere CVEs.

    Alle rund 300.000 CVEs täglich wären tausende Anfragen; für einen Vollabzug
    veröffentlicht FIRST eine tägliche CSV-Datei (nächster Ausbauschritt).
    """

    source = "epss"
    pause = 0.5  # freundlich zur API

    def cve_ids(self) -> list[str]:
        assert self.conn is not None  # noqa: S101
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT cve_id FROM kev
                UNION
                SELECT cve_id FROM cve
                WHERE published > now() - make_interval(months => %s) AND cvss_score >= %s
                ORDER BY 1
                """,
                (self.settings.epss_recent_months, self.settings.epss_min_cvss),
            )
            return [row[0] for row in cur.fetchall()]

    def fetch(self) -> Iterator[tuple[EpssRecord, dict]]:
        ids = self.cve_ids()
        with make_client() as client:
            for i in range(0, len(ids), CHUNK):
                data = get_json(client, EPSS_URL, params={"cve": ",".join(ids[i : i + CHUNK])})
                for item in data.get("data", []):
                    yield EpssRecord.model_validate(item), item
                if self.pause:
                    time.sleep(self.pause)

    @staticmethod
    def record_id(record) -> str:
        return f"{record.cve_id}@{record.score_date.isoformat()}"

    def store(self, batch: list[EpssRecord]) -> None:
        assert self.conn is not None  # noqa: S101
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO epss (cve_id, score_date, score, percentile)
                VALUES (%(cve_id)s, %(score_date)s, %(score)s, %(percentile)s)
                ON CONFLICT (cve_id, score_date) DO NOTHING
                """,
                [r.model_dump() for r in batch],
            )
