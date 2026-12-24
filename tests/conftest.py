"""Shared test fixtures."""

from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from app.config import DATABASE_URL

TEST_DATABASE_URL = make_conninfo(DATABASE_URL, dbname="tasks_test")
SCHEMA_PATH = Path(__file__).parent.parent / "db" / "schema.sql"


@pytest.fixture(scope="session")
def database():
    """Recreate the test database once per test run."""
    with psycopg.connect(DATABASE_URL, autocommit=True) as connection:
        connection.execute("DROP DATABASE IF EXISTS tasks_test WITH (FORCE)")
        connection.execute("CREATE DATABASE tasks_test")

    with psycopg.connect(TEST_DATABASE_URL) as connection:
        connection.execute(SCHEMA_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def conn(database):
    """Give each test a connection and undo its changes afterwards."""
    with psycopg.connect(TEST_DATABASE_URL, row_factory=dict_row) as connection:
        yield connection
        connection.rollback()
