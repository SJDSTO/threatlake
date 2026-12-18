import json
from pathlib import Path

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
