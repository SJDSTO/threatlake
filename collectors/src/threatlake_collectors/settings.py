from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Alle Einstellungen kommen aus Umgebungsvariablen oder einer .env-Datei."""

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql://threatlake:threatlake@localhost:5432/threatlake"

    nvd_api_key: str | None = None
    # Offizielle Quelle; alternativ der CISA-Spiegel auf GitHub:
    # https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json
    kev_url: str = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
    abusech_auth_key: str | None = None

    # Data Lake (Iceberg über Lakekeeper, Dateien in SeaweedFS)
    lake_enabled: bool = False
    lake_catalog_url: str = "http://localhost:8181/catalog"
    lake_management_url: str = "http://localhost:8181/management"
    lake_warehouse: str = "threatlake"
    lake_bucket: str = "warehouse"
    s3_endpoint: str = "http://localhost:8333"
    # Adresse des Objektspeichers aus Sicht von Lakekeeper und Trino (im Compose-Netz)
    s3_internal_endpoint: str = "http://seaweedfs:8333"
    s3_region: str = "us-east-1"
    s3_access_key: str = "threatlake"
    s3_secret_key: str | None = None
    bronze_flush_rows: int = 20_000
    trino_url: str = "http://localhost:8088"

    # Suche
    opensearch_url: str = "https://localhost:9200"
    opensearch_user: str = "admin"
    opensearch_password: str | None = None
    opensearch_verify_certs: bool = False  # nur lokal; im Cluster True

    # EPSS: CVEs, für die täglich Werte geholt werden (KEV + jüngere schwere CVEs)
    epss_recent_months: int = 12
    epss_min_cvss: float = 7.0

    # E-Mail bei neuen KEV-Einträgen (siehe notify.py); Hersteller durch Komma getrennt, * = alle
    notify_vendors: str = ""
    notify_email_to: str | None = None
    kev_every_hours: float = 1
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None

    # Sicherung (siehe backup.py): die letzten sowie die neueste je Tag, Woche und Monat aufbewahren
    backup_dir: Path = Path("/backups")
    backup_env_file: Path | None = None
    backup_every_hours: float = 24
    backup_latest: int = 3
    backup_daily: int = 7
    backup_weekly: int = 4
    backup_monthly: int = 12
    lakekeeper_database: str = "lakekeeper"
