from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import Connection, func, select

from nosa_agent.domain import TaskService, TaskSnapshot
from nosa_agent.notifications import (
    DIGEST_DELAY,
    DigestSender,
    notification_level,
    set_notification_level,
)
from nosa_agent.store.models import BoardColumn, Notification, NotificationLevel
from nosa_agent.zulip_api import ZulipError

STREAM = 10
SECRET_STREAM = 20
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


def make_sender(
    connection: Connection, zulip: FakeZulip, access: FakeAccess, *, wait: timedelta = DIGEST_DELAY
) -> DigestSender:
    @contextmanager
    def transaction() -> Iterator[Connection]:
        with connection.begin_nested():
            yield connection

    # Rows are stamped with the test transaction's start time.
    started = connection.execute(select(func.now())).scalar_one()
    return DigestSender(
        zulip,  # type: ignore[arg-type]
        transaction=transaction,
        access=access,
        language=lambda: "vi",
        now=lambda: started + wait,
    )


def make_task(service: TaskService, stream_id: int = STREAM) -> TaskSnapshot:
    """A task ALICE assigned to BOB, so ALICE follows it."""
    board_id = service.get_or_create_stream_board(ALICE, stream_id, "Kinh doanh")
    task, _ = service.create_task(
        ALICE,
        board_id=board_id,
        title="Gửi báo giá",
        home_stream_id=stream_id,
        assignee_zulip_id=BOB,
    )
    return task


def queued(connection: Connection) -> list[tuple[int, str]]:
    return [
        (row.recipient_zulip_id, row.field)
        for row in connection.execute(
            select(Notification.recipient_zulip_id, Notification.field)
            .where(Notification.sent_at.is_(None))
            .order_by(Notification.id)
        )
    ]


def set_due(service: TaskService, actor: int, task_id: int, day: int) -> TaskSnapshot:
    task = service.get_task(actor, task_id)
    due = datetime(2026, 12, day, 17, 0, tzinfo=VN)
    return service.update_task(
        actor, task_id, expected_version=task.version, changes={"due_at": due}
    )


def test_changes_are_queued_for_others_only(service: TaskService, connection: Connection) -> None:
    """AT-E2-38."""
    task = make_task(service)
    assert queued(connection) == []
    set_due(service, ALICE, task.id, 8)
    assert queued(connection) == [(BOB, "due_at")]
    set_due(service, BOB, task.id, 9)
    assert queued(connection)[1:] == [(ALICE, "due_at")]
    # Fields outside the digest are not queued.
    service.update_task(
        BOB, task.id, expected_version=task.version + 2, changes={"description": "Chi tiết"}
    )
    assert len(queued(connection)) == 2


def test_reassigning_tells_the_previous_assignee(
    service: TaskService, connection: Connection
) -> None:
    task = make_task(service)
    service.set_watching(ALICE, task.id, ALICE, watching=False)
    service.assign_task(ALICE, task.id, expected_version=task.version, assignee_zulip_id=CAROL)
    # CAROL hears it from the bot at once (bot.notify_assignee).
    assert queued(connection) == [(BOB, "assignee_zulip_id")]


def test_burst_of_changes_sends_one_digest(
    service: TaskService, connection: Connection, zulip: FakeZulip, access: FakeAccess
) -> None:
    """AT-E2-37."""
    task = make_task(service)
    for day in range(8, 18):
        set_due(service, ALICE, task.id, day)
    assert make_sender(connection, zulip, access, wait=timedelta(minutes=4)).send_due() == 0
    assert zulip.sent == []

    sender = make_sender(connection, zulip, access)
    assert sender.send_due() == 1
    [(recipients, content)] = zulip.sent
    assert recipients == (BOB,)
    assert content.count("đổi hạn") == 1
    assert "@_**Nguyễn Lan|1** đổi hạn: không có hạn → 17/12/2026 17:00" in content
    assert "#**Kinh doanh>" in content
    assert queued(connection) == []
    assert sender.send_due() == 0


def test_digest_describes_each_kind_of_change(
    service: TaskService, connection: Connection, zulip: FakeZulip, access: FakeAccess
) -> None:
    task = make_task(service)
    columns = list(
        connection.execute(
            select(BoardColumn.id)
            .where(BoardColumn.board_id == task.board_id)
            .order_by(BoardColumn.position)
        ).scalars()
    )
    task = service.move_task(BOB, task.id, expected_version=task.version, column_id=columns[1])
    task = service.complete_task(BOB, task.id, expected_version=task.version)
    service.note_comment(BOB, task, 900)
    service.note_comment(CAROL, task, 901)
    service.note_comment(BOB, task, 902)
    make_sender(connection, zulip, access).send_due()
    digests = dict(zulip.sent)
    assert set(digests) == {(ALICE,), (BOB,)}
    assert "- @_**Trần Minh|2** đã hoàn thành" in digests[ALICE,]
    assert "- 3 bình luận mới của @_**Trần Minh|2**, @_**Lê Hà|3**" in digests[ALICE,]
    assert "→ **Thông báo**" in digests[ALICE,]
    # BOB hears only about CAROL's comment, not his own changes.
    assert "hoàn thành" not in digests[BOB,]
    assert "- 1 bình luận mới của @_**Lê Hà|3**" in digests[BOB,]


def test_changes_that_cancel_out_send_nothing(
    service: TaskService, connection: Connection, zulip: FakeZulip, access: FakeAccess
) -> None:
    task = make_task(service)
    task = set_due(service, ALICE, task.id, 8)
    service.update_task(ALICE, task.id, expected_version=task.version, changes={"due_at": None})
    assert make_sender(connection, zulip, access).send_due() == 0
    assert zulip.sent == []
    assert queued(connection) == []


def test_levels(
    service: TaskService, connection: Connection, zulip: FakeZulip, access: FakeAccess
) -> None:
    assert notification_level(connection, ALICE) == NotificationLevel.ALL
    task = make_task(service)
    set_notification_level(connection, ALICE, NotificationLevel.ASSIGNED)
    set_notification_level(connection, BOB, NotificationLevel.NONE)
    assert notification_level(connection, BOB) == NotificationLevel.NONE
    service.set_watching(CAROL, task.id, CAROL, watching=True)
    set_due(service, CAROL, task.id, 8)
    # ALICE only follows the task, and BOB wants nothing.
    assert make_sender(connection, zulip, access).send_due() == 0
    assert queued(connection) == []

    # Losing a task still reaches someone who wants only their own tasks.
    set_notification_level(connection, BOB, NotificationLevel.ASSIGNED)
    task = service.get_task(CAROL, task.id)
    service.assign_task(CAROL, task.id, expected_version=task.version, assignee_zulip_id=ALICE)
    make_sender(connection, zulip, access).send_due()
    assert [recipients for recipients, _ in zulip.sent] == [(BOB,)]


def test_tasks_in_hidden_channels_are_dropped(
    service: TaskService, connection: Connection, zulip: FakeZulip, access: FakeAccess
) -> None:
    """G8: BOB left the channel after the change was queued."""
    task = make_task(service, SECRET_STREAM)
    set_due(service, ALICE, task.id, 8)
    access.hidden.add((BOB, SECRET_STREAM))
    assert make_sender(connection, zulip, access).send_due() == 0
    assert queued(connection) == []


def test_failed_digest_stays_queued(
    service: TaskService, connection: Connection, zulip: FakeZulip, access: FakeAccess
) -> None:
    task = make_task(service)
    set_due(service, ALICE, task.id, 8)
    zulip.fail = True
    assert make_sender(connection, zulip, access).send_due() == 0
    assert queued(connection) == [(BOB, "due_at")]
    zulip.fail = False
    assert make_sender(connection, zulip, access).send_due() == 1
