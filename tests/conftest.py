import os

import pytest

from beauty_agent.config import DatabaseConfig
from beauty_agent.database import BeautyDatabase


@pytest.fixture
def db(tmp_path):
    """Base neuve : SQLite temporaire, ou MySQL si TEST_MYSQL=1 (utilisé par GitHub Actions)."""
    if os.getenv("TEST_MYSQL") == "1":
        database = BeautyDatabase(DatabaseConfig(engine="mysql"))
        database.initialize(reset=True)
        return database
    return BeautyDatabase(DatabaseConfig(engine="sqlite", sqlite_path=tmp_path / "test.db"))
