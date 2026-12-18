from collections.abc import Iterator
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from .base import Collector
from .http import make_client, post_json

THREATFOX_URL = "https://threatfox-api.abuse.ch/api/v1/"


class IocRecord(BaseModel):
    source: str = "threatfox"
    source_id: int = Field(alias="id")
    type: str = Field(alias="ioc_type")
    value: str = Field(alias="ioc")
    threat_type: str | None = None
    malware_family: str | None = Field(default=None, alias="malware_printable")
    confidence: int | None = Field(default=None, alias="confidence_level")
    first_seen: datetime
    last_seen: datetime | None = None
    tags: list[str] = []
    reference: str | None = None

    @field_validator("first_seen", "last_seen", mode="before")
    @classmethod
    def utc(cls, v):
        # ThreatFox liefert z. B. "2026-11-04 08:15:02 UTC"
        return v.replace(" UTC", "+00:00") if isinstance(v, str) else v

    @field_validator("tags", mode="before")
    @classmethod
    def no_none(cls, v):
        return v or []


class ThreatFoxCollector(Collector):
    """Holt die IOCs der letzten Tage. Indikatoren sind feindliche Daten:
    der Collector ruft nie eine URL oder Domain aus dem Feed auf, er speichert sie nur als Text."""

    source = "threatfox"

    def __init__(self, settings, conn, bronze=None, days: int = 1):
        super().__init__(settings, conn, bronze)
        self.days = max(1, min(days, 7))  # get_iocs erlaubt 1 bis 7 Tage

    def fetch(self) -> Iterator[tuple[IocRecord, dict]]:
        if not self.settings.abusech_auth_key:
            raise RuntimeError("ABUSECH_AUTH_KEY fehlt (kostenlos auf https://auth.abuse.ch/)")
        with make_client({"Auth-Key": self.settings.abusech_auth_key}) as client:
            data = post_json(client, THREATFOX_URL, json={"query": "get_iocs", "days": self.days})
        status = data.get("query_status")
        if status == "no_result":
            return
        if status != "ok":
            raise RuntimeError(f"ThreatFox antwortet: {status}")
        for item in data.get("data") or []:
            yield IocRecord.model_validate(item), item

    def store(self, batch: list[IocRecord]) -> None:
        assert self.conn is not None  # noqa: S101
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO ioc (source, source_id, type, value, threat_type, malware_family,
                                 confidence, first_seen, last_seen, tags, reference, updated_at)
                VALUES (%(source)s, %(source_id)s, %(type)s, %(value)s, %(threat_type)s,
                        %(malware_family)s, %(confidence)s, %(first_seen)s, %(last_seen)s, %(tags)s,
                        %(reference)s, now())
                ON CONFLICT (source, source_id) DO UPDATE SET
                    last_seen = EXCLUDED.last_seen, confidence = EXCLUDED.confidence,
                    tags = EXCLUDED.tags, malware_family = EXCLUDED.malware_family, updated_at = now()
                """,
                [r.model_dump() for r in batch],
            )
