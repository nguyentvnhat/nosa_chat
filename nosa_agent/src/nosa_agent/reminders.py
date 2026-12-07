"""Reminders about start days and deadlines, sent by the bot (E3-T03, E3-T04).

Every check looks at open tasks for three kinds of reminder:

- START: on the morning of the start day, to the assignee.
- DUE_SOON: `due_soon_lead` before the deadline, to the assignee.
- OVERDUE: once the deadline has passed, to the assignee and the
  person who created the task.

A reminder is due from its send time until its window closes, so a
reminder missed while the Agent was stopped still goes out if it is
still useful, and old tasks do not flood people on first start.

Claiming a reminder inserts a row in `reminders_sent` in the same
transaction as sending it.  Its unique index makes a second Agent
process wait for the first and then skip the row, so each reminder goes
out once (AT-E3-04, AT-E3-05).
"""

import logging
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from datetime import time as clock_time

from sqlalchemy import Connection, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nosa_agent import messages
from nosa_agent.bot import UserDirectory, topic_link
from nosa_agent.commands import TIMEZONE
from nosa_agent.domain import AccessChecker, DatedTask, TaskService
from nosa_agent.notifications import notification_level
from nosa_agent.store.models import NotificationLevel, ReminderKind, ReminderSent
from nosa_agent.zulip_api import ZulipClient, ZulipError

logger = logging.getLogger(__name__)

DEFAULT_DUE_SOON_LEAD = timedelta(hours=24)
START_REMINDER_TIME = clock_time(8, 0)
# Past this, an overdue task is old news rather than a reminder.
OVERDUE_WINDOW = timedelta(days=7)
CHECK_INTERVAL_SECONDS = 60.0


@dataclass(frozen=True)
class PlannedReminder:
    kind: ReminderKind
    # The start or deadline it is about.
    about_at: datetime
    send_at: datetime
    # Not sent after this.
    until: datetime


def planned_reminders(task: DatedTask, due_soon_lead: timedelta) -> list[PlannedReminder]:
    """The reminders an open task gets, whether or not they are due yet."""
    planned = []
    if task.start_at is not None and task.assignee_zulip_id is not None:
        day = task.start_at.astimezone(TIMEZONE).date()
        morning = datetime.combine(day, START_REMINDER_TIME, TIMEZONE)
        planned.append(
            PlannedReminder(
                ReminderKind.START,
                about_at=task.start_at,
                send_at=min(morning, task.start_at),
                until=datetime.combine(day + timedelta(days=1), clock_time(0), TIMEZONE),
            )
        )
    if task.due_at is not None:
        send_at = task.due_at - due_soon_lead
        # A task created this close to its deadline was just assigned,
        # which told the assignee about the deadline already.
        if task.assignee_zulip_id is not None and send_at >= task.created_at:
            planned.append(
                PlannedReminder(
                    ReminderKind.DUE_SOON, about_at=task.due_at, send_at=send_at, until=task.due_at
                )
            )
        planned.append(
            PlannedReminder(
                ReminderKind.OVERDUE,
                about_at=task.due_at,
                send_at=task.due_at,
                until=task.due_at + OVERDUE_WINDOW,
            )
        )
    return planned


def recipients(task: DatedTask, kind: ReminderKind) -> list[int]:
    people = [task.assignee_zulip_id]
    if kind == ReminderKind.OVERDUE:
        people.append(task.creator_zulip_id)
    return list(dict.fromkeys(person for person in people if person is not None))


@dataclass(frozen=True)
class ReminderStatus:
    kind: ReminderKind
    send_at: datetime
    sent_at: datetime | None


def task_reminders(
    service: TaskService, task_id: int, now: datetime, due_soon_lead: timedelta
) -> list[ReminderStatus]:
    """What the bot sent or will send about a task, for its detail page.

    Reminders whose window closed unsent are left out.
    """
    task = service.open_dated_task(task_id)
    if task is None:
        return []
    sent = {
        (ReminderKind(kind), about_at): sent_at
        for kind, about_at, sent_at in service.connection.execute(
            select(ReminderSent.kind, ReminderSent.about_at, func.min(ReminderSent.sent_at))
            .where(ReminderSent.task_id == task_id)
            .group_by(ReminderSent.kind, ReminderSent.about_at)
        )
    }
    statuses = []
    for reminder in planned_reminders(task, due_soon_lead):
        sent_at = sent.get((reminder.kind, reminder.about_at))
        if sent_at is None and now >= reminder.until:
            continue
        statuses.append(ReminderStatus(reminder.kind, reminder.send_at, sent_at))
    return statuses


@dataclass(frozen=True)
class DueReminder:
    task: DatedTask
    reminder: PlannedReminder


class ReminderSender:
    def __init__(
        self,
        client: ZulipClient,
        transaction: Callable[[], AbstractContextManager[Connection]],
        access: AccessChecker,
        language: Callable[[], str],
        due_soon_lead: timedelta = DEFAULT_DUE_SOON_LEAD,
        directory: UserDirectory | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self.client = client
        self.transaction = transaction
        self.access = access
        self.language = language
        self.due_soon_lead = due_soon_lead
        self.directory = directory or UserDirectory(client)
        self.now = now
        self._stream_names: dict[int, str] = {}

    def due_by_recipient(self, now: datetime) -> dict[int, list[DueReminder]]:
        with self.transaction() as connection:
            tasks = TaskService(connection, self.access).open_dated_tasks(
                start_from=now - timedelta(days=1),
                start_to=now + timedelta(days=1),
                due_from=now - OVERDUE_WINDOW,
                due_to=now + self.due_soon_lead,
            )
        by_recipient: dict[int, list[DueReminder]] = {}
        for task in tasks:
            for reminder in planned_reminders(task, self.due_soon_lead):
                if not reminder.send_at <= now < reminder.until:
                    continue
                for recipient in recipients(task, reminder.kind):
                    by_recipient.setdefault(recipient, []).append(DueReminder(task, reminder))
        return by_recipient

    def send_due(self) -> int:
        """Sends every reminder that is due; returns how many messages went out."""
        sent = 0
        for recipient, due in self.due_by_recipient(self.now()).items():
            try:
                if self.send_to(recipient, due):
                    sent += 1
            except ZulipError as error:
                # Rolled back, so the next check tries again.
                logger.warning("Could not send reminders: %s", error.code)
        return sent

    def send_to(self, recipient: int, due: list[DueReminder]) -> bool:
        """Sends the recipient one message with the reminders nobody sent yet."""
        with self.transaction() as connection:
            if notification_level(connection, recipient) == NotificationLevel.NONE:
                return False
            visible = [
                item
                for item in due
                if self.access.can_view_stream(recipient, item.task.home_stream_id)
            ]
            if not visible:
                return False
            claimed = set(
                connection.execute(
                    pg_insert(ReminderSent)
                    .values(
                        [
                            {
                                "task_id": item.task.id,
                                "kind": item.reminder.kind.value,
                                "recipient_zulip_id": recipient,
                                "about_at": item.reminder.about_at,
                            }
                            for item in visible
                        ]
                    )
                    .on_conflict_do_nothing()
                    .returning(ReminderSent.task_id, ReminderSent.kind)
                ).all()
            )
            mine = [item for item in visible if (item.task.id, item.reminder.kind.value) in claimed]
            if not mine:
                return False
            self.client.send_direct_message([recipient], self.render(recipient, mine))
        return True

    def _stream_name(self, stream_id: int) -> str:
        if stream_id not in self._stream_names:
            self._stream_names[stream_id] = str(self.client.get_stream(stream_id)["name"])
        return self._stream_names[stream_id]

    def _name(self, user_id: int) -> str:
        found = self.directory.find("", user_id)
        name = found[0]["full_name"] if found else ""
        return f"@_**{name}|{user_id}**"

    def render(self, recipient: int, due: list[DueReminder]) -> str:
        language = self.language()
        lines = [messages.text(language, "reminder_header")]
        for item in sorted(due, key=lambda item: item.reminder.about_at):
            task, reminder = item.task, item.reminder
            line = "- {link} {what}".format(
                link=topic_link(self._stream_name(task.home_stream_id), task.topic_name),
                what=messages.text(
                    language,
                    f"reminder_{reminder.kind.value}",
                    when=messages.format_when(reminder.about_at),
                ),
            )
            if task.assignee_zulip_id is not None and task.assignee_zulip_id != recipient:
                line += " ({})".format(
                    messages.text(
                        language, "reminder_assignee", user=self._name(task.assignee_zulip_id)
                    )
                )
            lines.append(line)
        return "\n".join(lines) + "\n\n" + messages.text(language, "reminder_footer")

    def run_forever(self, sleep: Callable[[float], None] = time.sleep) -> None:
        while True:
            try:
                sent = self.send_due()
                if sent:
                    logger.info("Sent %d reminder messages", sent)
            except Exception:
                logger.exception("Could not send reminders")
            sleep(CHECK_INTERVAL_SECONDS)
