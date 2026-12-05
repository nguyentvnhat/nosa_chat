"""Receives chat events for the Trợ lý bot.

Zulip only delivers to a bot the messages of channels it is
subscribed to and direct messages that include it (G5).  The listener
also drops any direct message that does not include the bot, so a
server-side change cannot leak conversations between people into the
Agent.

When the event queue expires (for example after the Agent was down
for a while), the listener registers a new queue and fetches the
messages it missed, starting after the last message it processed.
Handlers must therefore tolerate seeing a message twice; task creation
is idempotent per source message (AT-E1-13).
"""

import logging
import time
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from nosa_agent.zulip_api import BadEventQueueError, ZulipClient, ZulipError

logger = logging.getLogger(__name__)

EVENT_TYPES = (
    "message",
    "reaction",
    "update_message",
    "delete_message",
    "subscription",
    "stream",
)
BACKFILL_BATCH_SIZE = 1000
MAX_RETRY_DELAY_SECONDS = 60.0

Event = dict[str, Any]


class Checkpoint(Protocol):
    def get(self) -> int | None: ...

    def set(self, message_id: int) -> None: ...


def is_visible_to_bot(event: Event, bot_user_id: int) -> bool:
    """Whether the bot may process this event (G5)."""
    if event.get("type") != "message":
        return True
    message = event["message"]
    if message.get("type") == "stream":
        return True
    recipients = message.get("display_recipient", [])
    return any(recipient.get("id") == bot_user_id for recipient in recipients)


class EventListener:
    def __init__(
        self,
        client: ZulipClient,
        checkpoint: Checkpoint,
        handler: Callable[[Event], None],
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.client = client
        self.checkpoint = checkpoint
        self.handler = handler
        self.sleep = sleep
        self.bot_user_id: int | None = None
        self.queue_id: str | None = None
        self.realm_default_language = "vi"
        self.last_event_id = -1
        self.retry_delay = 1.0

    def _bot_id(self) -> int:
        if self.bot_user_id is None:
            self.bot_user_id = int(self.client.get_own_user()["user_id"])
        return self.bot_user_id

    def _dispatch(self, event: Event) -> None:
        if not is_visible_to_bot(event, self._bot_id()):
            logger.warning("Dropped a direct message that does not include the bot")
            return
        try:
            self.handler(event)
        except Exception:
            # Skip the event rather than retrying it forever.  The log
            # names the event, never its content (AT-E1-22).
            logger.exception("Handler failed for %s event %s", event.get("type"), event.get("id"))
        if event.get("type") == "message":
            message_id = int(event["message"]["id"])
            last = self.checkpoint.get()
            if last is None or message_id > last:
                self.checkpoint.set(message_id)

    def _backfill(self) -> None:
        last = self.checkpoint.get()
        if last is None:
            return
        while True:
            messages = self.client.get_messages_after(last, BACKFILL_BATCH_SIZE)
            for message in messages:
                self._dispatch({"type": "message", "message": message, "backfilled": True})
            if len(messages) < BACKFILL_BATCH_SIZE:
                break
            last = int(messages[-1]["id"])
        logger.info("Caught up after registering a new event queue")

    def _register(self) -> str:
        self._bot_id()
        state = self.client.register(EVENT_TYPES)
        queue_id = str(state["queue_id"])
        self.queue_id = queue_id
        self.last_event_id = int(state["last_event_id"])
        self.realm_default_language = str(state.get("realm_default_language", "vi"))
        logger.info("Registered event queue")
        self._backfill()
        return queue_id

    def poll_once(self) -> None:
        """Registers if needed, then handles one batch of events."""
        try:
            queue_id = self.queue_id or self._register()
            for event in self.client.get_events(queue_id, self.last_event_id):
                self.last_event_id = max(self.last_event_id, int(event["id"]))
                if event.get("type") != "heartbeat":
                    self._dispatch(event)
            self.retry_delay = 1.0
        except BadEventQueueError:
            logger.info("Event queue expired; registering a new one")
            self.queue_id = None
        except (httpx.HTTPError, ZulipError) as error:
            logger.warning("Zulip request failed (%s); retrying in %.0fs", error, self.retry_delay)
            self.sleep(self.retry_delay)
            self.retry_delay = min(self.retry_delay * 2, MAX_RETRY_DELAY_SECONDS)

    def run_forever(self) -> None:
        while True:
            self.poll_once()
