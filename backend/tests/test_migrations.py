"""The Alembic migrations build the schema the models describe, on a real Postgres database."""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
import pytest
from sqlalchemy.engine import make_url

from app.core.config import settings

BACKEND = Path(__file__).resolve().parents[1]
URL = make_url(settings.database_url)


def _admin():
    return psycopg.connect(
        host=URL.host, port=URL.port, user=URL.username, password=URL.password, dbname="postgres", autocommit=True,
        connect_timeout=3,
    )


try:
    with _admin():
        POSTGRES = URL.get_backend_name() == "postgresql"
except psycopg.OperationalError:
    POSTGRES = False


@pytest.fixture
def database_url():
    name = f"lio_migrations_{uuid.uuid4().hex[:8]}"
    with _admin() as conn:
        conn.execute(f'create database "{name}"')
    try:
        yield URL.set(database=name).render_as_string(hide_password=False)
    finally:
        with _admin() as conn:
            conn.execute(f'drop database if exists "{name}" with (force)')


def alembic(database_url: str, *args: str) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=BACKEND, capture_output=True, text=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout + result.stderr


@pytest.mark.skipif(not POSTGRES, reason="a reachable Postgres database is required")
def test_migrations_match_the_models_and_reverse(database_url):
    alembic(database_url, "upgrade", "head")
    # Fails when a model changed without a migration, or a migration drifted from its model.
    assert "No new upgrade operations detected" in alembic(database_url, "check")
    alembic(database_url, "downgrade", "base")
    alembic(database_url, "upgrade", "head")
