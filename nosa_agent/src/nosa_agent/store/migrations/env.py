from alembic import context
from sqlalchemy import URL

from nosa_agent.config import load_config
from nosa_agent.store.db import database_url, make_engine
from nosa_agent.store.models import Base

url = context.config.attributes.get("url")
if not isinstance(url, URL):
    url = database_url(load_config().database)

with make_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
