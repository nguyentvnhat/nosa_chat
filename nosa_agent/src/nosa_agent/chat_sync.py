"""Tells the chat about changes made in the Việc web app.

Changes made in chat already answer there (bot.py); this does the same
for the web app, after its transaction commits:

- a new task gets its card in its topic, and the assignee a DM; the bot
  joins the task's channel, so that "xong" there reaches it,
- completing, reopening or moving a task to another column is
  announced in its topic (AT-E2-12),
- a new assignee gets a DM,
- a new title renames the task's topic, which the listener then
  records through `TaskService.sync_topic_move`.

Chat failures are logged, never shown to the web user: the change itself
is already saved.
"""

import logging
import time
from collections.abc import Callable
from typing import Any

from nosa_agent.bot import Bot
from nosa_agent.domain import TaskService, TaskSnapshot, task_topic_name
from nosa_agent.zulip_api import ZulipClient, ZulipError

logger = logging.getLogger(__name__)


class ChatSync:
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    def _person(self, user_id: int) -> dict[str, Any]:
        found = self.bot.directory.find("", user_id)
        return found[0] if found else {"full_name": "", "user_id": user_id}

    def _column_name(self, actor_id: int, task: TaskSnapshot) -> str:
        with self.bot.transaction() as connection:
            _, columns = TaskService(connection, self.bot.access).get_board(actor_id, task.board_id)
        return next(column.name for column in columns if column.id == task.column_id)

    def task_created(self, actor_id: int, task: TaskSnapshot) -> None:
        try:
            language = self.bot.language()
            assignee = (
                self._person(task.assignee_zulip_id) if task.assignee_zulip_id is not None else None
            )
            creator = self._person(actor_id)
            if not self.bot.ensure_member(task.home_stream_id):
                logger.warning("Task #%d is in a channel the bot cannot join", task.number)
            if not self.bot.post_card(task, creator, assignee, language):
                logger.warning("Task #%d has no card: its channel has no topics", task.number)
                return
            if assignee is not None:
                stream_name = self.bot.stream_name(task.home_stream_id)
                self.bot.notify_assignee(task, creator, assignee, stream_name, language)
        except ZulipError as error:
            logger.warning("Could not announce task #%d: %s", task.number, error.code)

    def task_changed(self, actor_id: int, before: TaskSnapshot, after: TaskSnapshot) -> None:
        try:
            if before.status != "done" and after.status == "done":
                self.bot.post_in_task_topic(after, "completed", actor_id)
            elif before.status == "done" and after.status != "done":
                self.bot.post_in_task_topic(after, "reopened", actor_id)
            elif after.column_id != before.column_id:
                self.bot.post_in_task_topic(
                    after, "moved", actor_id, column=self._column_name(actor_id, after)
                )
            if (
                after.assignee_zulip_id is not None
                and after.assignee_zulip_id != before.assignee_zulip_id
            ):
                self.bot.notify_assignee(
                    after,
                    self._person(actor_id),
                    self._person(after.assignee_zulip_id),
                    self.bot.stream_name(after.home_stream_id),
                    self.bot.language(),
                )
            if after.title != before.title and after.card_message_id is not None:
                topic = task_topic_name(after.number, after.title)
                if topic != after.topic_name:
                    self.bot.client.rename_topic(after.card_message_id, topic)
        except ZulipError as error:
            logger.warning("Could not tell chat about task #%d: %s", after.number, error.code)


class RealmLanguage:
    """The organization's default language, which the bot writes in, refreshed hourly."""

    CACHE_SECONDS = 3600.0

    def __init__(self, client: ZulipClient, clock: Callable[[], float] = time.monotonic) -> None:
        self.client = client
        self.clock = clock
        self._language = "vi"
        self._fetched_at: float | None = None

    def __call__(self) -> str:
        now = self.clock()
        if self._fetched_at is None or now - self._fetched_at >= self.CACHE_SECONDS:
            try:
                state = self.client.register(["realm"])
                self.client.delete_queue(str(state["queue_id"]))
                self._language = str(state.get("realm_default_language", "vi"))
            except ZulipError as error:
                logger.warning("Could not read the organization's language: %s", error.code)
            self._fetched_at = now
        return self._language
