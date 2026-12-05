"""Key/value settings in agent_settings."""

from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert

from nosa_agent.store.models import AgentSetting

LAST_MESSAGE_ID_KEY = "listener.last_message_id"


def get_setting(engine: Engine, key: str) -> Any:
    with engine.connect() as connection:
        return connection.execute(
            select(AgentSetting.value).where(AgentSetting.key == key)
        ).scalar_one_or_none()


def set_setting(engine: Engine, key: str, value: Any, updated_by: int | None = None) -> None:
    statement = insert(AgentSetting).values(key=key, value=value, updated_by=updated_by)
    statement = statement.on_conflict_do_update(
        index_elements=[AgentSetting.key],
        set_={"value": statement.excluded.value, "updated_by": updated_by, "updated_at": "now()"},
    )
    with engine.begin() as connection:
        connection.execute(statement)


class DatabaseCheckpoint:
    """Remembers the last chat message the listener processed."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def get(self) -> int | None:
        value = get_setting(self.engine, LAST_MESSAGE_ID_KEY)
        return None if value is None else int(value)

    def set(self, message_id: int) -> None:
        set_setting(self.engine, LAST_MESSAGE_ID_KEY, message_id)
