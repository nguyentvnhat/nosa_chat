"""Tells the chat about changes made in the Việc web app.

Changes made in chat already answer there (bot.py); this does the same
for the web app, after its transaction commits:

- a new task gets its card in its topic, and the assignee a DM; the bot
  joins the task's channel, so that "xong" there reaches it,
- completing, reopening or moving a task to another column is
  announced in its topic (AT-E2-12), and completing a recurring task
  posts the card of its next occurrence (E3-T05),
- a new assignee gets a DM,
- a new title renames the task's topic, which the listener then
  records through `TaskService.sync_topic_move`.

Chat failures are logged, never shown to the web user: the change itself
is already saved.
"""

import logging
import time
from collections.abc import Callable
from datetime import datetime

from nosa_agent import messages, weekly_report
from nosa_agent.bot import Bot
from nosa_agent.domain import TaskService, TaskSnapshot, task_topic_name
from nosa_agent.zulip_api import ZulipClient, ZulipError

logger = logging.getLogger(__name__)


class ChatSync:
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    def _column_name(self, actor_id: int, task: TaskSnapshot) -> str:
        with self.bot.transaction() as connection:
            _, columns = TaskService(connection, self.bot.access).get_board(actor_id, task.board_id)
        return next(column.name for column in columns if column.id == task.column_id)

    def task_created(self, actor_id: int, task: TaskSnapshot) -> None:
        self.bot.announce_task(actor_id, task)

    def task_changed(self, actor_id: int, before: TaskSnapshot, after: TaskSnapshot) -> None:
        try:
            if before.status != "done" and after.status == "done":
                self.bot.post_in_task_topic(after, "completed", actor_id)
                self.bot.announce_next_occurrence(after)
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
                    self.bot.person(actor_id),
                    self.bot.person(after.assignee_zulip_id),
                    self.bot.stream_name(after.home_stream_id),
                    self.bot.language(),
                )
            if after.title != before.title and after.card_message_id is not None:
                topic = task_topic_name(after.number, after.title)
                if topic != after.topic_name:
                    self.bot.client.rename_topic(after.card_message_id, topic)
        except ZulipError as error:
            logger.warning("Could not tell chat about task #%d: %s", after.number, error.code)

    def post_weekly_report(
        self, stream_id: int, report: weekly_report.WeeklyReport, now: datetime
    ) -> None:
        """Posts the report beside the daily summaries; raises ZulipError on failure."""
        language = self.bot.language()
        names = {
            int(user["user_id"]): str(user["full_name"]) for user in self.bot.client.get_users()
        }
        content = weekly_report.render(
            language, report, now, stream_id, self.bot.stream_name(stream_id), names
        )
        self.bot.client.send_stream_message(
            stream_id, messages.text(language, "summary_topic"), content
        )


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
