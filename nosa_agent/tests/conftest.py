import os
from collections.abc import Iterator

import pytest
from sqlalchemy import URL, Connection, Engine, make_url

from nosa_agent.store import db

# Created by scripts/test with nosa_agent/scripts/create_db.sh.
DEFAULT_TEST_DB_URL = (
    "postgresql+psycopg://nosa_agent_test:nosa-agent-test@localhost/nosa_agent_test"
)


@pytest.fixture(scope="session")
def db_url() -> URL:
    return make_url(os.environ.get("NOSA_AGENT_TEST_DB_URL", DEFAULT_TEST_DB_URL))


@pytest.fixture(scope="session")
def migrated_engine(db_url: URL) -> Iterator[Engine]:
    """An engine on a test database migrated to the latest schema."""
    db.downgrade(db_url)
    db.upgrade(db_url)
    engine = db.make_engine(db_url)
    yield engine
    engine.dispose()


@pytest.fixture
def connection(migrated_engine: Engine) -> Iterator[Connection]:
    """A connection whose changes are rolled back after the test."""
    with migrated_engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
