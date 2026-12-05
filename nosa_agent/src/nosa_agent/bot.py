"""Turns chat messages to the Trợ lý bot into actions."""

import logging
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Connection

from nosa_agent import messages
from nosa_agent.commands import (
    TIMEZONE,
    AssignCommand,
    CommandError,
    fold,
    parse_assign,
    parse_my_tasks,
    render_error,
    strip_bot_mention,
)
from nosa_agent.domain import AccessChecker, PermissionDeniedError, TaskService, TaskSnapshot
from nosa_agent.zulip_api import ZulipClient, ZulipError

logger = logging.getLogger(__name__)

USERS_CACHE_SECONDS = 60.0
MY_TASKS_PAGE_SIZE = 20


@dataclass(frozen=True)
class Place:
    """Where a command was typed, which is where the bot replies."""

    stream_id: int | None
    topic: str | None
    user_ids: tuple[int, ...] = ()


class UserDirectory:
    def __init__(self, client: ZulipClient, clock: Callable[[], float] = time.monotonic) -> None:
        self.client = client
        self.clock = clock
        self._users: list[dict[str, Any]] = []
        self._fetched_at: float | None = None

    def users(self) -> list[dict[str, Any]]:
        now = self.clock()
        if self._fetched_at is None or now - self._fetched_at > USERS_CACHE_SECONDS:
            self._users = self.client.get_users()
            self._fetched_at = now
        return self._users

    def find(self, name: str, user_id: int | None) -> list[dict[str, Any]]:
        if user_id is not None:
            return [user for user in self.users() if user["user_id"] == user_id]
        wanted = fold(name.strip())
        return [user for user in self.users() if fold(user["full_name"]) == wanted]


def mention(user: dict[str, Any]) -> str:
    return f"@**{user['full_name']}|{user['user_id']}**"


def topic_link(stream_name: str, topic: str) -> str:
    return f"#**{stream_name}>{topic}**"


class Bot:
    def __init__(
        self,
        client: ZulipClient,
        transaction: Callable[[], AbstractContextManager[Connection]],
        access: AccessChecker,
        language: Callable[[], str],
        now: Callable[[], datetime] = lambda: datetime.now(TIMEZONE),
        directory: UserDirectory | None = None,
    ) -> None:
        self.client = client
        self.transaction = transaction
        self.access = access
        self.language = language
        self.now = now
        self.directory = directory or UserDirectory(client)
        own = client.get_own_user()
        self.user_id = int(own["user_id"])
        self.name = str(own["full_name"])
        self._stream_names: dict[int, str] = {}

    def reply(self, place: Place, content: str) -> None:
        if place.stream_id is not None and place.topic is not None:
            self.client.send_stream_message(place.stream_id, place.topic, content)
        else:
            self.client.send_direct_message(place.user_ids, content)

    def handle(self, event: dict[str, Any]) -> None:
        if event.get("type") != "message":
            return
        message = event["message"]
        sender_id = int(message["sender_id"])
        if sender_id == self.user_id:
            return
        content = strip_bot_mention(message["content"], self.name, self.user_id)
        if message["type"] == "stream":
            if content is None:
                return
            place = Place(int(message["stream_id"]), str(message["subject"]))
        else:
            content = message["content"] if content is None else content
            place = Place(None, None, (sender_id,))

        language = self.language()
        page = parse_my_tasks(content)
        if page is not None:
            # Always private, even when asked in a channel.
            self.client.send_direct_message([sender_id], self.my_tasks(sender_id, page, language))
            return
        command = parse_assign(content, self.now())
        if command is None:
            return
        if isinstance(command, CommandError):
            self.reply(place, render_error(command, language))
            return
        if place.stream_id is None:
            self.reply(place, messages.text(language, "assign_in_channel"))
            return
        self.assign(command, message, place, place.stream_id, language)

    def _stream_name(self, stream_id: int) -> str:
        if stream_id not in self._stream_names:
            self._stream_names[stream_id] = str(self.client.get_stream(stream_id)["name"])
        return self._stream_names[stream_id]

    def my_tasks(self, user_id: int, page: int, language: str) -> str:
        with self.transaction() as connection:
            tasks = TaskService(connection, self.access).open_tasks_assigned_to(user_id)
        if not tasks:
            return messages.text(language, "my_tasks_empty")
        pages = (len(tasks) + MY_TASKS_PAGE_SIZE - 1) // MY_TASKS_PAGE_SIZE
        page = min(page, pages)
        shown = tasks[(page - 1) * MY_TASKS_PAGE_SIZE : page * MY_TASKS_PAGE_SIZE]
        now = self.now()
        lines = [
            messages.text(language, "my_tasks_header", total=len(tasks), page=page, pages=pages)
        ]
        for index, task in enumerate(shown, start=(page - 1) * MY_TASKS_PAGE_SIZE + 1):
            parts = [topic_link(self._stream_name(task.home_stream_id), task.topic_name)]
            if task.due_at is not None:
                key = "my_tasks_overdue" if task.due_at < now else "my_tasks_due"
                parts.append(messages.text(language, key, value=messages.format_when(task.due_at)))
            parts.append(messages.priority_label(language, task.priority))
            lines.append(f"{index}. " + " · ".join(parts))
        if page < pages:
            lines.append(messages.text(language, "my_tasks_more", next=page + 1))
        return "\n".join(lines)

    def _resolve_assignee(
        self, command: AssignCommand, stream_id: int, language: str
    ) -> dict[str, Any] | str:
        """The assignee's user record, or the reply explaining why not."""
        matches = self.directory.find(command.assignee.name, command.assignee.user_id)
        name = command.assignee.name
        if not matches:
            return messages.text(language, "user_not_found", name=name)
        if len(matches) > 1:
            return messages.text(language, "user_ambiguous", name=name)
        user = matches[0]
        if not user.get("is_active", True):
            return messages.text(language, "user_deactivated", name=user["full_name"])
        if not self.access.can_view_stream(int(user["user_id"]), stream_id):
            return messages.text(language, "assignee_cannot_view", name=user["full_name"])
        return user

    def assign(
        self,
        command: AssignCommand,
        message: dict[str, Any],
        place: Place,
        stream_id: int,
        language: str,
    ) -> None:
        assignee = self._resolve_assignee(command, stream_id, language)
        if isinstance(assignee, str):
            self.reply(place, assignee)
            return
        sender_id = int(message["sender_id"])
        stream_name = str(message["display_recipient"])
        try:
            with self.transaction() as connection:
                service = TaskService(connection, self.access)
                board_id = service.get_or_create_stream_board(sender_id, stream_id, stream_name)
                task, created = service.create_task(
                    sender_id,
                    board_id=board_id,
                    title=command.title,
                    home_stream_id=stream_id,
                    assignee_zulip_id=int(assignee["user_id"]),
                    priority=command.priority,
                    start_at=command.start_at,
                    due_at=command.due_at,
                    source_message_id=int(message["id"]),
                )
        except PermissionDeniedError:
            logger.info("Refused a task in a channel the sender cannot view")
            return
        if not created:
            return
        logger.info("Created task #%d", task.number)
        self.announce(task, message, place, stream_name, assignee, language)

    def _ensure_topics_allowed(self, stream_id: int) -> bool:
        """Lets the channel have topics, which task discussions need (ADR-013)."""
        stream = self.client.get_stream(stream_id)
        if stream.get("topics_policy") != "empty_topic_only":
            return True
        try:
            self.client.set_stream_topics_policy(stream_id, "allow_empty_topic")
        except ZulipError as error:
            logger.warning("Cannot enable topics in channel %d: %s", stream_id, error.code)
            return False
        return True

    def announce(
        self,
        task: TaskSnapshot,
        message: dict[str, Any],
        place: Place,
        stream_name: str,
        assignee: dict[str, Any],
        language: str,
    ) -> None:
        if not self._ensure_topics_allowed(task.home_stream_id):
            self.reply(place, messages.text(language, "topics_disabled", number=task.number))
            return
        sender = {"full_name": message["sender_full_name"], "user_id": message["sender_id"]}
        dates = messages.format_dates(language, task.start_at, task.due_at)
        card = messages.text(
            language,
            "card",
            topic=task.topic_name,
            assignee=mention(assignee),
            creator=mention(sender),
            dates=dates,
            priority=messages.priority_label(language, task.priority),
        )
        self.client.send_stream_message(task.home_stream_id, task.topic_name, card)
        link = topic_link(stream_name, task.topic_name)
        self.reply(place, messages.text(language, "created", link=link, assignee=mention(assignee)))
        if int(assignee["user_id"]) != int(message["sender_id"]):
            self.client.send_direct_message(
                [int(assignee["user_id"])],
                messages.text(
                    language, "assigned_to_you", creator=mention(sender), link=link, dates=dates
                ),
            )
