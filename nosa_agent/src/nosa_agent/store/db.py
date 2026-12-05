from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import URL, Engine, create_engine

from nosa_agent.config import DatabaseConfig

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def database_url(config: DatabaseConfig) -> URL:
    return URL.create(
        "postgresql+psycopg",
        username=config.user,
        password=config.password,
        host=config.host,
        port=config.port,
        database=config.name,
    )


def make_engine(url: URL) -> Engine:
    return create_engine(url, pool_pre_ping=True)


def alembic_config(url: URL) -> AlembicConfig:
    config = AlembicConfig()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    # Passed as an attribute rather than a config option, which would
    # need the password escaped for ConfigParser interpolation.
    config.attributes["url"] = url
    return config


def upgrade(url: URL, revision: str = "head") -> None:
    command.upgrade(alembic_config(url), revision)


def downgrade(url: URL, revision: str = "base") -> None:
    command.downgrade(alembic_config(url), revision)
