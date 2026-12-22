from collections.abc import Iterator
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from .base import Collector
from .http import get_json, make_client

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


class KevRecord(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    cve_id: str = Field(alias="cveID")
    vendor: str = Field(alias="vendorProject")
    product: str
    vulnerability_name: str | None = Field(default=None, alias="vulnerabilityName")
    date_added: date = Field(alias="dateAdded")
    due_date: date | None = Field(default=None, alias="dueDate")
    ransomware_use: str | None = Field(default=None, alias="knownRansomwareCampaignUse")


class KevCollector(Collector):
    source = "kev"

    def fetch(self) -> Iterator[tuple[KevRecord, dict]]:
        with make_client() as client:
            data = get_json(client, self.settings.kev_url or KEV_URL)
        for item in data["vulnerabilities"]:
            yield KevRecord.model_validate(item), item

    def store(self, batch: list[KevRecord]) -> None:
        assert self.conn is not None  # noqa: S101
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO kev (cve_id, vendor, product, vulnerability_name, date_added, due_date,
                                 ransomware_use)
                VALUES (%(cve_id)s, %(vendor)s, %(product)s, %(vulnerability_name)s, %(date_added)s,
                        %(due_date)s, %(ransomware_use)s)
                ON CONFLICT (cve_id) DO UPDATE SET
                    vendor = EXCLUDED.vendor, product = EXCLUDED.product,
                    vulnerability_name = EXCLUDED.vulnerability_name,
                    due_date = EXCLUDED.due_date, ransomware_use = EXCLUDED.ransomware_use,
                    updated_at = now()
                WHERE (kev.vendor, kev.product, kev.vulnerability_name, kev.due_date, kev.ransomware_use)
                    IS DISTINCT FROM (EXCLUDED.vendor, EXCLUDED.product, EXCLUDED.vulnerability_name,
                                      EXCLUDED.due_date, EXCLUDED.ransomware_use)
                """,
                [r.model_dump() for r in batch],
            )
