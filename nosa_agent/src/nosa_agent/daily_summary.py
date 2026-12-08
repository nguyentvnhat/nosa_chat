"""The morning summary the bot posts in each channel with a board (E3-T06).

From 8:00 each morning, every channel with an unarchived board whose
previous day had messages or task changes gets one message in its
"Tóm tắt hằng ngày" topic: the tasks created, done and overdue, and,
when the organization's AI is on, a summary of the conversation.
Without AI, or when the provider fails, the counts still go out with a
note saying why there is no summary (G4).

The bot reads only channels it belongs to (G5), which are the channels
with a board.  Claiming the day inserts a row in `daily_summaries` in
the same transaction as posting, so a restart or a second Agent process
never posts twice (AT-E3-09).
"""

import logging
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date, datetime, timedelta, timezone
from datetime import time as clock_time
from typing import Any

from sqlalchemy import Connection
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nosa_agent import messages
from nosa_agent.ai import AIMode, AIService
from nosa_agent.bot import topic_link
from nosa_agent.commands import TIMEZONE
from nosa_agent.domain import AccessChecker, ChannelDay, TaskService, TaskSnapshot
from nosa_agent.store.models import DailySummary
from nosa_agent.zulip_api import ZulipClient, ZulipError

logger = logging.getLogger(__name__)

SUMMARY_TIME = clock_time(8, 0)
# A summary of yesterday is stale by the afternoon.
SUMMARY_UNTIL = clock_time(12, 0)
CHECK_INTERVAL_SECONDS = 60.0
MAX_MESSAGES = 500
# Keeps the prompt within what small local models accept.
MAX_PROMPT_CHARACTERS = 24_000
MAX_LISTED_TASKS = 10


def day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, clock_time(0), TIMEZONE)
    return start, start + timedelta(days=1)


def conversation_prompt(chat: list[dict[str, Any]]) -> str:
    """The day's messages as "HH:MM Name (topic): text", keeping the latest if too long."""
    lines = [
        "{at} {name}{topic}: {text}".format(
            at=datetime.fromtimestamp(message["timestamp"], TIMEZONE).strftime("%H:%M"),
            name=message["sender_full_name"],
            topic=f" ({message['subject']})" if message.get("subject") else "",
            text=message["content"],
        )
        for message in chat
    ]
    kept: list[str] = []
    length = 0
    for line in reversed(lines):
        length += len(line) + 1
        if length > MAX_PROMPT_CHARACTERS:
            break
        kept.append(line)
    return "\n".join(reversed(kept))


class DailySummarySender:
    def __init__(
        self,
        client: ZulipClient,
        transaction: Callable[[], AbstractContextManager[Connection]],
        access: AccessChecker,
        ai: AIService,
        language: Callable[[], str],
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self.client = client
        self.transaction = transaction
        self.access = access
        self.ai = ai
        self.language = language
        self.now = now
        # Channels found quiet, so they are not asked again every minute.
        self._quiet: set[tuple[int, date]] = set()

    def due_day(self, now: datetime) -> date | None:
        """Yesterday, while it is time to summarize it."""
        local = now.astimezone(TIMEZONE)
        if not SUMMARY_TIME <= local.time() < SUMMARY_UNTIL:
            return None
        return local.date() - timedelta(days=1)

    def send_due(self) -> int:
        """Posts the summaries that are due; returns how many went out."""
        day = self.due_day(self.now())
        if day is None:
            return 0
        return self.send_day(day)

    def send_day(self, day: date) -> int:
        """Posts the summaries of `day` not posted yet, at any time of day."""
        with self.transaction() as connection:
            stream_ids = TaskService(connection, self.access).board_stream_ids()
        sent = 0
        for stream_id in stream_ids:
            try:
                if self.send_for(stream_id, day):
                    sent += 1
            except ZulipError as error:
                # Rolled back, so the next check tries again.
                logger.warning("Could not post a daily summary: %s", error.code)
        return sent

    def _human_chat(self, stream_id: int, day: date) -> list[dict[str, Any]]:
        since, until = day_bounds(day)
        return [
            message
            for message in self.client.get_channel_messages_since(stream_id, since, MAX_MESSAGES)
            if message["timestamp"] < until.timestamp()
            and message["sender_email"] != self.client.bot_email
        ]

    def send_for(self, stream_id: int, day: date) -> bool:
        if (stream_id, day) in self._quiet:
            return False
        since, until = day_bounds(day)
        with self.transaction() as connection:
            tasks = TaskService(connection, self.access).channel_day(stream_id, since, until)
        try:
            chat = self._human_chat(stream_id, day)
        except ZulipError as error:
            if error.code != "BAD_NARROW":
                raise
            # The bot left the channel, or it was deleted (G5).
            self._quiet.add((stream_id, day))
            return False
        if not chat and not tasks.created and not tasks.done:
            # AT-E3-08: a quiet day gets no summary.
            self._quiet.add((stream_id, day))
            return False

        language = self.language()
        summary = None
        if chat:
            summary = self.ai.complete(
                "daily_summary",
                messages.text(language, "summary_ai_system"),
                conversation_prompt(chat),
            )
        content = self.render(language, stream_id, day, chat, tasks, summary)

        with self.transaction() as connection:
            claimed = connection.execute(
                pg_insert(DailySummary)
                .values(stream_id=stream_id, day=day, used_ai=summary is not None)
                .on_conflict_do_nothing()
                .returning(DailySummary.id)
            ).scalar_one_or_none()
            if claimed is None:
                return False
            self.client.send_stream_message(
                stream_id, messages.text(language, "summary_topic"), content
            )
        return True

    def render(
        self,
        language: str,
        stream_id: int,
        day: date,
        chat: list[dict[str, Any]],
        tasks: ChannelDay,
        summary: str | None,
    ) -> str:
        stream_name = str(self.client.get_stream(stream_id)["name"])
        parts = [messages.text(language, "summary_header", day=day.strftime("%d/%m/%Y"))]
        if chat:
            section = messages.text(language, "summary_chat", count=len(chat))
            if summary is not None:
                section += "\n" + summary.strip()
            elif self.ai.settings().mode is AIMode.OFF:
                section += "\n" + messages.text(language, "summary_ai_off")
            else:
                section += "\n" + messages.text(language, "summary_ai_failed")
            parts.append(section)
        for key, listed in (
            ("summary_created", tasks.created),
            ("summary_done", tasks.done),
            ("summary_overdue", tasks.overdue),
        ):
            if listed:
                parts.append(self._task_section(language, key, stream_name, listed))
        return "\n\n".join(parts)

    def _task_section(
        self, language: str, key: str, stream_name: str, tasks: list[TaskSnapshot]
    ) -> str:
        lines = [messages.text(language, key, count=len(tasks))]
        lines += [
            f"- {topic_link(stream_name, task.topic_name)}" for task in tasks[:MAX_LISTED_TASKS]
        ]
        if len(tasks) > MAX_LISTED_TASKS:
            lines.append(f"- … (+{len(tasks) - MAX_LISTED_TASKS})")
        return "\n".join(lines)

    def run_forever(self, sleep: Callable[[float], None] = time.sleep) -> None:
        while True:
            try:
                sent = self.send_due()
                if sent:
                    logger.info("Posted %d daily summaries", sent)
            except Exception:
                logger.exception("Could not post daily summaries")
            sleep(CHECK_INTERVAL_SECONDS)
