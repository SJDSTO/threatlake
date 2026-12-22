import json
import shutil
from pathlib import Path

import psycopg
import pytest

from threatlake_collectors.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"
MIGRATIONS = Path(__file__).parents[2] / "api" / "src" / "main" / "resources" / "db" / "migration"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


@pytest.fixture
def settings() -> Settings:
    # Keine .env-Datei und keine Umgebung des Entwicklers in Unit-Tests
    return Settings(_env_file=None, nvd_api_key=None, abusech_auth_key="test-key", lake_enabled=False)


def docker_available() -> bool:
    if not shutil.which("docker"):
        return False
    try:
        import docker

        docker.from_env().ping()
        return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def conn():
    if not docker_available():
        pytest.skip("Docker nicht verfügbar")
    try:
        from testcontainers.community.postgres import PostgresContainer
    except ImportError:
        from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:17", driver=None) as pg:
        with psycopg.connect(pg.get_connection_url(), autocommit=True) as c:
            for f in sorted(MIGRATIONS.glob("V*.sql"), key=lambda p: int(p.name[1:].split("__")[0])):
                c.execute(f.read_text())
            yield c
