from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import Connection, func, select, update

from nosa_agent.commands import TIMEZONE
from nosa_agent.domain import PermissionDeniedError, TaskService, TaskSnapshot
from nosa_agent.store.models import Task
from nosa_agent.weekly_report import (
    DEFAULT_OVERLOAD_THRESHOLD,
    build_report,
    overload_threshold,
    render,
    set_overload_threshold,
    week_start,
)

STREAM = 10
ALICE = 1
BOB = 2
MODERATOR = 5


class FakeAccess:
    def can_view_stream(self, user_id: int, stream_id: int) -> bool:
        return True

    def is_moderator(self, user_id: int) -> bool:
        return user_id == MODERATOR


@pytest.fixture
def service(connection: Connection) -> TaskService:
    return TaskService(connection, FakeAccess())


@pytest.fixture
def board_id(service: TaskService) -> int:
    return service.get_or_create_stream_board(ALICE, STREAM, "Kinh doanh")


@pytest.fixture
def now(connection: Connection) -> datetime:
    """The test transaction's start, which stamps created_at and task events."""
    started: datetime = connection.execute(select(func.now())).scalar_one()
    return started


def add(
    service: TaskService,
    board_id: int,
    title: str,
    assignee: int | None = BOB,
    due_at: datetime | None = None,
) -> TaskSnapshot:
    task, _ = service.create_task(
        ALICE,
        board_id=board_id,
        title=title,
        home_stream_id=STREAM,
        assignee_zulip_id=assignee,
        due_at=due_at,
    )
    return task


def age(connection: Connection, task: TaskSnapshot, days: int) -> None:
    """Makes the task look created `days` ago."""
    connection.execute(
        update(Task)
        .where(Task.id == task.id)
        .values(created_at=Task.created_at - timedelta(days=days))
    )


def test_week_starts_on_monday_in_vietnam() -> None:
    # Sunday 23:30 UTC is Monday 6:30 in Vietnam.
    assert week_start(datetime(2026, 12, 20, 23, 30, tzinfo=timezone.utc)) == datetime(
        2026, 12, 21, tzinfo=TIMEZONE
    )
    assert week_start(datetime(2026, 12, 20, 12, tzinfo=timezone.utc)) == datetime(
        2026, 12, 14, tzinfo=TIMEZONE
    )


def test_only_moderators_see_the_report(service: TaskService, board_id: int, now: datetime) -> None:
    with pytest.raises(PermissionDeniedError):
        service.board_week(ALICE, board_id, week_start(now))
    service.board_week(MODERATOR, board_id, week_start(now))


def test_stale_tasks(
    connection: Connection, service: TaskService, board_id: int, now: datetime
) -> None:
    forgotten = add(service, board_id, "Gia hạn hợp đồng kho")
    age(connection, forgotten, 10)
    discussed = add(service, board_id, "Báo giá Minh Phát")
    age(connection, discussed, 10)
    service.note_comment(ALICE, discussed, message_id=100)
    moved = add(service, board_id, "Đối chiếu công nợ")
    age(connection, moved, 10)
    _, columns = service.get_board(ALICE, board_id)
    service.move_task(ALICE, moved.id, expected_version=moved.version, column_id=columns[1].id)
    recent = add(service, board_id, "Chuẩn bị mẫu")
    age(connection, recent, 6)
    done = add(service, board_id, "Gọi khách")
    age(connection, done, 10)
    service.complete_task(BOB, done.id, expected_version=done.version)

    report = build_report(service.board_week(MODERATOR, board_id, week_start(now)), now, 10)
    [stale] = report.stale
    assert stale.task.id == forgotten.id
    assert (now - stale.last_activity_at).days == 10


def test_counts_match_the_board(
    connection: Connection, service: TaskService, board_id: int, now: datetime
) -> None:
    start = week_start(now)
    late = add(service, board_id, "Nộp thuế", due_at=now - timedelta(days=2))
    add(service, board_id, "Họp khách", due_at=start + timedelta(weeks=1, days=2))
    add(service, board_id, "Kiểm kho", due_at=start + timedelta(weeks=2, hours=1))
    _, columns = service.get_board(ALICE, board_id)
    started = add(service, board_id, "Soạn hợp đồng")
    service.move_task(ALICE, started.id, expected_version=started.version, column_id=columns[1].id)
    add(service, board_id, "Chưa ai nhận", assignee=None)
    for title in ("Gọi khách", "Gửi mẫu"):
        task = add(service, board_id, title, assignee=ALICE)
        service.complete_task(ALICE, task.id, expected_version=task.version)
    last_week = add(service, board_id, "Tuần trước")
    service.complete_task(BOB, last_week.id, expected_version=last_week.version)
    connection.execute(
        update(Task).where(Task.id == last_week.id).values(done_at=start - timedelta(days=1))
    )

    report = build_report(service.board_week(MODERATOR, board_id, start), now, 3)
    assert [task.title for task in report.done] in (
        ["Gọi khách", "Gửi mẫu"],
        ["Gửi mẫu", "Gọi khách"],
    )
    assert report.done_week_before == 1
    assert [task.id for task in report.overdue] == [late.id]
    assert [task.title for task in report.due_next_week] == ["Họp khách"]
    # The open tasks are those outside the done column, as the board shows them.
    board_tasks, _ = service.list_board_tasks(ALICE, board_id, offset=0, limit=100)
    done_columns = {column.id for column in columns if column.is_done_column}
    on_board = [task for task in board_tasks if task.column_id not in done_columns]
    assert sum(person.open for person in report.load) == len(on_board) == 5
    bob, nobody = report.load
    assert (bob.assignee_zulip_id, bob.overdue, bob.started, bob.not_started) == (BOB, 1, 1, 2)
    assert (nobody.assignee_zulip_id, nobody.open) == (None, 1)
    assert [person.assignee_zulip_id for person in report.overloaded()] == [BOB]


def test_threshold_is_saved(connection: Connection) -> None:
    assert overload_threshold(connection) == DEFAULT_OVERLOAD_THRESHOLD
    set_overload_threshold(connection, 4, updated_by=MODERATOR)
    set_overload_threshold(connection, 6, updated_by=MODERATOR)
    assert overload_threshold(connection) == 6


def test_render(connection: Connection, service: TaskService, board_id: int, now: datetime) -> None:
    late = add(service, board_id, "Nộp thuế", due_at=now - timedelta(days=3))
    age(connection, late, 9)
    report = build_report(service.board_week(MODERATOR, board_id, week_start(now)), now, 0)
    content = render("vi", report, now, STREAM, "Kinh doanh", {BOB: "Bob"})
    assert content.startswith("📊 **Báo cáo tuần ")
    assert (
        "> 0 việc xong (tuần trước 0) · 1 quá hạn · 0 đến hạn tuần tới · 1 việc đứng yên" in content
    )
    assert "⚠️ **Quá tải** (1)\n- @_**Bob|2**: 1 việc mở, ngưỡng 0" in content
    assert "⏸️ **Đứng yên quá 7 ngày** (1)\n- [#" in content
    assert "· 👤 @_**Bob|2** · đứng yên 9 ngày" in content
    assert "· ⏰ trễ 3 ngày" in content
    assert (
        "```spoiler Việc mở theo người (ngưỡng 0)\n- @_**Bob|2**: **1** (1 quá hạn)\n```" in content
    )
