"""Realtime task changes for the Việc web app (E2-T04).

The bot and the web API run in different processes, so changes travel
through PostgreSQL: the domain sends a NOTIFY in the same transaction
as each change, which PostgreSQL delivers only once that transaction
commits.  The web API LISTENs on one connection and hands each change
to the browsers watching that task's board, if the viewer can see the
task's home channel (G8, AT-E2-07).

A change carries only ids and the new version; browsers fetch the task
through the API, which applies the usual permission checks.  New
messages in a task's topic are sent the same way, as comments, so that
an open task panel shows them without polling Zulip.
"""

import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import psycopg
from psycopg import sql
from sqlalchemy import Connection, func, select

if TYPE_CHECKING:
    # The domain sends changes, so it imports this module.
    from nosa_agent.domain import AccessChecker

logger = logging.getLogger(__name__)

CHANNEL = "nosa_task_changed"
RECONNECT_SECONDS = 2.0


@dataclass(frozen=True)
class TaskChange:
    task_id: int
    board_id: int
    version: int
    home_stream_id: int
    # Set when the task moved out of this channel, so that viewers who
    # can see only the old channel learn that the task left.
    old_home_stream_id: int | None = None
    # "task" for a change to the task itself, "comment" for a new message
    # in its topic, which leaves the task's version as it was.
    kind: str = "task"

    def to_json(self) -> dict[str, int]:
        return {
            "task_id": self.task_id,
            "board_id": self.board_id,
            "version": self.version,
        }


def notify_task_changed(connection: Connection, change: TaskChange) -> None:
    payload = json.dumps(
        {
            **change.to_json(),
            "home_stream_id": change.home_stream_id,
            "old_home_stream_id": change.old_home_stream_id,
            "kind": change.kind,
        }
    )
    connection.execute(select(func.pg_notify(CHANNEL, payload)))


def parse_task_change(payload: str) -> TaskChange:
    return TaskChange(**json.loads(payload))


Deliver = Callable[[TaskChange], None]


class TaskChangeHub:
    """Fans task changes out to the viewers of each board."""

    def __init__(self, access: "AccessChecker") -> None:
        self.access = access
        self._lock = threading.Lock()
        self._viewers: dict[int, dict[int, tuple[int, Deliver]]] = {}
        self._next_id = 0

    def subscribe(self, board_id: int, user_id: int, deliver: Deliver) -> Callable[[], None]:
        """Calls `deliver` with each change the user may see; returns an unsubscribe function."""
        with self._lock:
            subscription_id = self._next_id
            self._next_id += 1
            self._viewers.setdefault(board_id, {})[subscription_id] = (user_id, deliver)

        def unsubscribe() -> None:
            with self._lock:
                viewers = self._viewers.get(board_id, {})
                viewers.pop(subscription_id, None)
                if not viewers:
                    self._viewers.pop(board_id, None)

        return unsubscribe

    def publish(self, change: TaskChange) -> None:
        with self._lock:
            viewers = list(self._viewers.get(change.board_id, {}).values())
        streams = [change.home_stream_id]
        if change.old_home_stream_id is not None:
            streams.append(change.old_home_stream_id)
        for user_id, deliver in viewers:
            if any(self.access.can_view_stream(user_id, stream_id) for stream_id in streams):
                deliver(change)


def listen_forever(conninfo: str, hub: TaskChangeHub) -> None:
    """Publishes every task change to the hub; reconnects if the database goes away."""
    while True:
        try:
            with psycopg.connect(conninfo, autocommit=True) as connection:
                connection.execute(sql.SQL("LISTEN {}").format(sql.Identifier(CHANNEL)))
                logger.info("Listening for task changes")
                for notify in connection.notifies():
                    try:
                        hub.publish(parse_task_change(notify.payload))
                    except Exception:
                        logger.exception("Could not publish task change %r", notify.payload)
        except psycopg.OperationalError:
            logger.warning("Lost the task change listener; reconnecting", exc_info=True)
            time.sleep(RECONNECT_SECONDS)
