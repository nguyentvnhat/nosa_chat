from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import Connection, func, select

from nosa_agent.domain import DatedTask, TaskService, TaskSnapshot
from nosa_agent.notifications import set_notification_level
from nosa_agent.reminders import (
    DEFAULT_DUE_SOON_LEAD,
    ReminderSender,
    planned_reminders,
    task_reminders,
)
from nosa_agent.store.models import NotificationLevel, ReminderKind
from nosa_agent.zulip_api import ZulipError

STREAM = 10
ALICE = 1
BOB = 2
CAROL = 3
VN = timezone(timedelta(hours=7))
USERS = [
    {"user_id": ALICE, "full_name": "Nguyễn Lan"},
    {"user_id": BOB, "full_name": "Trần Minh"},
    {"user_id": CAROL, "full_name": "Lê Hà"},
]


class FakeAccess:
    def __init__(self) -> None:
        self.hidden: set[tuple[int, int]] = set()

    def can_view_stream(self, user_id: int, stream_id: int) -> bool:
        return (user_id, stream_id) not in self.hidden

    def is_moderator(self, user_id: int) -> bool:
        return False


class FakeZulip:
    def __init__(self) -> None:
        self.sent: list[tuple[tuple[int, ...], str]] = []
        self.fail = False

    def get_users(self) -> list[dict[str, Any]]:
        return USERS

    def get_stream(self, stream_id: int) -> dict[str, Any]:
        return {"stream_id": stream_id, "name": "Kinh doanh"}

    def send_direct_message(self, user_ids: Any, content: str) -> int:
        if self.fail:
            raise ZulipError("BAD_REQUEST", "Zulip is down")
        self.sent.append((tuple(user_ids), content))
        return len(self.sent)


@pytest.fixture
def access() -> FakeAccess:
    return FakeAccess()


@pytest.fixture
def service(connection: Connection, access: FakeAccess) -> TaskService:
    return TaskService(connection, access)


@pytest.fixture
def zulip() -> FakeZulip:
    return FakeZulip()


@pytest.fixture
def started(connection: Connection) -> datetime:
    """When the test transaction began, which stamps created_at."""
    value: datetime = connection.execute(select(func.now())).scalar_one()
    return value


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now


def make_sender(
    connection: Connection, zulip: FakeZulip, access: FakeAccess, clock: Clock
) -> ReminderSender:
    @contextmanager
    def transaction() -> Iterator[Connection]:
        with connection.begin_nested():
            yield connection

    return ReminderSender(
        zulip,  # type: ignore[arg-type]
        transaction=transaction,
        access=access,
        language=lambda: "vi",
        now=lambda: clock.now,
    )


def make_task(
    service: TaskService,
    *,
    due_at: datetime | None = None,
    start_at: datetime | None = None,
    assignee: int | None = BOB,
) -> TaskSnapshot:
    """A task ALICE created for BOB."""
    board_id = service.get_or_create_stream_board(ALICE, STREAM, "Kinh doanh")
    task, _ = service.create_task(
        ALICE,
        board_id=board_id,
        title="Gửi báo giá",
        home_stream_id=STREAM,
        assignee_zulip_id=assignee,
        start_at=start_at,
        due_at=due_at,
    )
    return task


def reminder_task(**changes: object) -> DatedTask:
    values: dict[str, object] = {
        "id": 1,
        "number": 1,
        "assignee_zulip_id": BOB,
        "creator_zulip_id": ALICE,
        "start_at": None,
        "due_at": None,
        "home_stream_id": STREAM,
        "topic_name": "#1 Gửi báo giá",
        "created_at": datetime(2026, 12, 1, 9, 0, tzinfo=VN),
        **changes,
    }
    return DatedTask(**values)  # type: ignore[arg-type]


def test_planned_reminders() -> None:
    start = datetime(2026, 12, 8, 13, 30, tzinfo=VN)
    due = datetime(2026, 12, 10, 17, 0, tzinfo=VN)
    planned = planned_reminders(reminder_task(start_at=start, due_at=due), DEFAULT_DUE_SOON_LEAD)
    assert [(p.kind, p.send_at, p.until) for p in planned] == [
        (
            ReminderKind.START,
            datetime(2026, 12, 8, 8, 0, tzinfo=VN),
            datetime(2026, 12, 9, 0, 0, tzinfo=VN),
        ),
        (ReminderKind.DUE_SOON, datetime(2026, 12, 9, 17, 0, tzinfo=VN), due),
        (ReminderKind.OVERDUE, due, datetime(2026, 12, 17, 17, 0, tzinfo=VN)),
    ]
    # A start before 8:00 is reminded at the start itself.
    early = datetime(2026, 12, 8, 7, 0, tzinfo=VN)
    assert planned_reminders(reminder_task(start_at=early), DEFAULT_DUE_SOON_LEAD)[0].send_at == (
        early
    )


def test_no_due_soon_reminder_right_after_assigning() -> None:
    due = datetime(2026, 12, 1, 17, 0, tzinfo=VN)
    planned = planned_reminders(reminder_task(due_at=due), DEFAULT_DUE_SOON_LEAD)
    assert [p.kind for p in planned] == [ReminderKind.OVERDUE]


def test_unassigned_task_only_gets_overdue_reminder() -> None:
    start = datetime(2026, 12, 8, 9, 0, tzinfo=VN)
    due = datetime(2026, 12, 10, 17, 0, tzinfo=VN)
    planned = planned_reminders(
        reminder_task(start_at=start, due_at=due, assignee_zulip_id=None), DEFAULT_DUE_SOON_LEAD
    )
    assert [p.kind for p in planned] == [ReminderKind.OVERDUE]


def test_due_soon_reminder_is_sent_once(
    connection: Connection,
    service: TaskService,
    zulip: FakeZulip,
    access: FakeAccess,
    started: datetime,
) -> None:
    """AT-E3-05."""
    task = make_task(service, due_at=started + timedelta(hours=30))
    clock = Clock(started + timedelta(hours=5))
    sender = make_sender(connection, zulip, access, clock)
    assert sender.send_due() == 0

    clock.now = started + timedelta(hours=7)
    assert sender.send_due() == 1
    [(to, content)] = zulip.sent
    assert to == (BOB,)
    assert "#**Kinh doanh>" + task.topic_name + "**" in content
    assert "đến hạn lúc" in content

    # A restarted Agent, or a second one, finds the reminder claimed.
    restarted = make_sender(connection, zulip, access, clock)
    assert restarted.send_due() == 0
    assert len(zulip.sent) == 1


def test_overdue_goes_to_assignee_and_creator(
    connection: Connection,
    service: TaskService,
    zulip: FakeZulip,
    access: FakeAccess,
    started: datetime,
) -> None:
    make_task(service, due_at=started + timedelta(hours=1))
    clock = Clock(started + timedelta(hours=2))
    assert make_sender(connection, zulip, access, clock).send_due() == 2
    by_recipient = dict(zulip.sent)
    assert "**đã quá hạn**" in by_recipient[(BOB,)]
    assert "người phụ trách" not in by_recipient[(BOB,)]
    # The creator learns whose task it is.
    assert "người phụ trách: @_**Trần Minh|2**" in by_recipient[(ALICE,)]


def test_done_task_is_not_reminded(
    connection: Connection,
    service: TaskService,
    zulip: FakeZulip,
    access: FakeAccess,
    started: datetime,
) -> None:
    """AT-E3-06."""
    task = make_task(service, due_at=started + timedelta(hours=1))
    service.complete_task(BOB, task.id, expected_version=task.version)
    clock = Clock(started + timedelta(hours=2))
    assert make_sender(connection, zulip, access, clock).send_due() == 0


def test_new_deadline_gets_new_reminders(
    connection: Connection,
    service: TaskService,
    zulip: FakeZulip,
    access: FakeAccess,
    started: datetime,
) -> None:
    task = make_task(service, due_at=started + timedelta(hours=1))
    clock = Clock(started + timedelta(hours=2))
    sender = make_sender(connection, zulip, access, clock)
    assert sender.send_due() == 2

    task = service.update_task(
        BOB,
        task.id,
        expected_version=task.version,
        changes={"due_at": started + timedelta(hours=3)},
    )
    clock.now = started + timedelta(hours=4)
    assert sender.send_due() == 2


def test_old_overdue_task_is_not_reminded(
    connection: Connection,
    service: TaskService,
    zulip: FakeZulip,
    access: FakeAccess,
    started: datetime,
) -> None:
    make_task(service, due_at=started + timedelta(hours=1))
    clock = Clock(started + timedelta(days=8))
    assert make_sender(connection, zulip, access, clock).send_due() == 0


def test_start_reminder(
    connection: Connection,
    service: TaskService,
    zulip: FakeZulip,
    access: FakeAccess,
    started: datetime,
) -> None:
    start = started + timedelta(days=2)
    make_task(service, start_at=start)
    morning = datetime.combine(start.astimezone(VN).date(), datetime.min.time(), VN)
    clock = Clock(morning + timedelta(hours=8))
    assert make_sender(connection, zulip, access, clock).send_due() == 1
    [(to, content)] = zulip.sent
    assert to == (BOB,)
    assert "bắt đầu hôm nay" in content


def test_reminders_respect_visibility_and_settings(
    connection: Connection,
    service: TaskService,
    zulip: FakeZulip,
    access: FakeAccess,
    started: datetime,
) -> None:
    """G8, and the "Tắt" notification level."""
    make_task(service, due_at=started + timedelta(hours=1))
    access.hidden.add((ALICE, STREAM))
    set_notification_level(connection, BOB, NotificationLevel.NONE)
    clock = Clock(started + timedelta(hours=2))
    assert make_sender(connection, zulip, access, clock).send_due() == 0


def test_failed_send_is_retried(
    connection: Connection,
    service: TaskService,
    zulip: FakeZulip,
    access: FakeAccess,
    started: datetime,
) -> None:
    make_task(service, due_at=started + timedelta(hours=1), assignee=CAROL)
    clock = Clock(started + timedelta(hours=2))
    sender = make_sender(connection, zulip, access, clock)
    zulip.fail = True
    assert sender.send_due() == 0
    zulip.fail = False
    assert sender.send_due() == 2


def test_task_reminders(
    connection: Connection,
    service: TaskService,
    zulip: FakeZulip,
    access: FakeAccess,
    started: datetime,
) -> None:
    task = make_task(service, due_at=started + timedelta(hours=30))
    lead = DEFAULT_DUE_SOON_LEAD
    before = task_reminders(service, task.id, started, lead)
    assert [(s.kind, s.send_at, s.sent_at) for s in before] == [
        (ReminderKind.DUE_SOON, started + timedelta(hours=6), None),
        (ReminderKind.OVERDUE, started + timedelta(hours=30), None),
    ]

    make_sender(connection, zulip, access, Clock(started + timedelta(hours=7))).send_due()
    after = task_reminders(service, task.id, started + timedelta(hours=7), lead)
    assert after[0].sent_at is not None
    assert after[1].sent_at is None

    # An unsent reminder whose window closed is left out.
    stale = task_reminders(service, task.id, started + timedelta(days=9), lead)
    assert [s.kind for s in stale] == [ReminderKind.DUE_SOON]

    service.complete_task(BOB, task.id, expected_version=task.version)
    assert task_reminders(service, task.id, started, lead) == []
