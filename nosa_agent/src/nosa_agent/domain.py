"""Business rules for tasks.

This is the only module that writes to `tasks` and `task_events`
(AT-E1-07).  Every change:

- checks that the acting user can see the task's home channel (G8),
- applies only if the caller's `expected_version` is current, then
  increments `version` (ADR-012),
- records one `task_events` row per changed field, in the same
  transaction as the change (AT-E1-05),
- notifies the Việc web app's open boards once the transaction commits
  (E2-T04).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from sqlalchemy import Connection, case, func, insert, select, update

from nosa_agent.events import TaskChange, notify_task_changed
from nosa_agent.store.models import (
    Board,
    BoardColumn,
    Task,
    TaskEvent,
    TaskPriority,
    TaskStatus,
)

DEFAULT_COLUMNS = ("Cần làm", "Đang làm", "Chờ duyệt", "Xong")
# Zulip's default max_topic_length.
MAX_TOPIC_LENGTH = 60


def task_topic_name(number: int, title: str) -> str:
    """The home channel topic holding the task's discussion (ADR-008)."""
    name = f"#{number} {title}"
    if len(name) <= MAX_TOPIC_LENGTH:
        return name
    return name[: MAX_TOPIC_LENGTH - 1].rstrip() + "…"


class AccessChecker(Protocol):
    """Answers visibility and role questions from Zulip's point of view."""

    def can_view_stream(self, user_id: int, stream_id: int) -> bool: ...

    def is_moderator(self, user_id: int) -> bool:
        """Whether the user is an organization moderator or above."""
        ...


class DomainError(Exception):
    pass


class PermissionDeniedError(DomainError):
    pass


class NotVisibleError(PermissionDeniedError):
    """The user cannot see the home channel, so must not learn the task exists."""


class NotFoundError(DomainError):
    pass


class VersionConflictError(DomainError):
    """The task changed since the caller read it."""


class InvalidChangeError(DomainError):
    pass


class ReadOnlyError(DomainError):
    """The task's channel is archived."""


@dataclass(frozen=True)
class TaskSnapshot:
    id: int
    number: int
    board_id: int
    column_id: int
    title: str
    assignee_zulip_id: int | None
    priority: str
    start_at: datetime | None
    due_at: datetime | None
    status: str
    home_stream_id: int
    topic_name: str
    done_at: datetime | None
    card_message_id: int | None
    version: int


def _to_json(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return value


_SNAPSHOT_COLUMNS = (
    Task.id,
    Task.number,
    Task.board_id,
    Task.column_id,
    Task.title,
    Task.assignee_zulip_id,
    Task.priority,
    Task.start_at,
    Task.due_at,
    Task.status,
    Task.home_stream_id,
    Task.topic_name,
    Task.done_at,
    Task.card_message_id,
    Task.version,
)

_PRIORITY_ORDER = case(
    {priority.value: rank for rank, priority in enumerate(TaskPriority)}, value=Task.priority
)


def _snapshot(connection: Connection, task_id: int, *, for_update: bool = False) -> TaskSnapshot:
    query = select(*_SNAPSHOT_COLUMNS).where(Task.id == task_id)
    if for_update:
        query = query.with_for_update()
    row = connection.execute(query).one_or_none()
    if row is None:
        raise NotFoundError(f"Task {task_id} does not exist")
    return TaskSnapshot(**row._asdict())


class TaskService:
    def __init__(self, connection: Connection, access: AccessChecker) -> None:
        self.connection = connection
        self.access = access

    def _require_view(self, user_id: int, stream_id: int) -> None:
        if not self.access.can_view_stream(user_id, stream_id):
            raise NotVisibleError(f"User {user_id} cannot view stream {stream_id}")

    def _columns(self, board_id: int) -> list[tuple[int, bool]]:
        rows = self.connection.execute(
            select(BoardColumn.id, BoardColumn.is_done_column)
            .where(BoardColumn.board_id == board_id)
            .order_by(BoardColumn.position)
        ).all()
        return [(row.id, row.is_done_column) for row in rows]

    def _next_position(self, column_id: int) -> int:
        current = self.connection.execute(
            select(func.max(Task.position)).where(Task.column_id == column_id)
        ).scalar_one()
        return 0 if current is None else current + 1

    def require_board_view(self, actor_id: int, board_id: int) -> None:
        stream_id = self.connection.execute(
            select(Board.stream_id).where(Board.id == board_id)
        ).scalar_one_or_none()
        if stream_id is None:
            raise NotFoundError(f"Board {board_id} does not exist")
        self._require_view(actor_id, stream_id)

    def list_board_tasks(
        self, actor_id: int, board_id: int, *, offset: int, limit: int
    ) -> tuple[list[TaskSnapshot], bool]:
        """A page of the board's tasks in column, then card order.

        Returns the tasks and whether more follow.
        """
        self.require_board_view(actor_id, board_id)
        rows = self.connection.execute(
            select(*_SNAPSHOT_COLUMNS)
            .join(BoardColumn, BoardColumn.id == Task.column_id)
            .where(Task.board_id == board_id)
            .order_by(BoardColumn.position, Task.position, Task.id)
            .offset(offset)
            .limit(limit + 1)
        ).all()
        tasks = [TaskSnapshot(**row._asdict()) for row in rows[:limit]]
        return tasks, len(rows) > limit

    def get_task(self, actor_id: int, task_id: int) -> TaskSnapshot:
        task = _snapshot(self.connection, task_id)
        self._require_view(actor_id, task.home_stream_id)
        return task

    def _require_can_complete(self, actor_id: int, task: TaskSnapshot) -> None:
        """Completing or reopening is for the task's people and moderators."""
        if actor_id in (task.assignee_zulip_id, self._creator(task.id)):
            return
        if self.access.is_moderator(actor_id):
            return
        raise PermissionDeniedError(f"User {actor_id} cannot complete task {task.id}")

    def _creator(self, task_id: int) -> int:
        return int(
            self.connection.execute(
                select(Task.creator_zulip_id).where(Task.id == task_id)
            ).scalar_one()
        )

    def find_task_by_card(self, message_id: int) -> TaskSnapshot | None:
        task_id = self.connection.execute(
            select(Task.id).where(Task.card_message_id == message_id)
        ).scalar_one_or_none()
        return None if task_id is None else _snapshot(self.connection, task_id)

    def find_task_by_topic(self, stream_id: int, topic_name: str) -> TaskSnapshot | None:
        task_id = self.connection.execute(
            select(Task.id).where(Task.home_stream_id == stream_id, Task.topic_name == topic_name)
        ).scalar_one_or_none()
        return None if task_id is None else _snapshot(self.connection, task_id)

    def attach_card(self, task_id: int, message_id: int) -> None:
        """Records the bot's card message for the task.

        This is a reference to a Zulip message, not a task field users
        see or edit, so it neither bumps the version nor adds history.
        """
        self.connection.execute(
            update(Task).where(Task.id == task_id).values(card_message_id=message_id)
        )

    def open_tasks_assigned_to(self, user_id: int) -> list[TaskSnapshot]:
        """The user's active tasks in channels they can still see.

        Sorted by deadline (none last), then priority, then age.
        """
        rows = self.connection.execute(
            select(*_SNAPSHOT_COLUMNS)
            .where(Task.assignee_zulip_id == user_id, Task.status == TaskStatus.ACTIVE.value)
            .order_by(Task.due_at.asc().nulls_last(), _PRIORITY_ORDER, Task.id)
        ).all()
        visible: dict[int, bool] = {}
        tasks = []
        for row in rows:
            stream_id = row.home_stream_id
            if stream_id not in visible:
                visible[stream_id] = self.access.can_view_stream(user_id, stream_id)
            if visible[stream_id]:
                tasks.append(TaskSnapshot(**row._asdict()))
        return tasks

    def get_or_create_stream_board(self, actor_id: int, stream_id: int, name: str) -> int:
        """Returns the channel's board, creating it with default columns."""
        self._require_view(actor_id, stream_id)
        with self.connection.begin_nested():
            board_id = self.connection.execute(
                select(Board.id).where(Board.stream_id == stream_id)
            ).scalar_one_or_none()
            if board_id is not None:
                return board_id
            board_id = self.connection.execute(
                insert(Board).values(stream_id=stream_id, name=name).returning(Board.id)
            ).scalar_one()
            self.connection.execute(
                insert(BoardColumn),
                [
                    {
                        "board_id": board_id,
                        "name": column_name,
                        "position": position,
                        "is_done_column": position == len(DEFAULT_COLUMNS) - 1,
                    }
                    for position, column_name in enumerate(DEFAULT_COLUMNS)
                ],
            )
            return board_id

    def create_task(
        self,
        actor_id: int,
        *,
        board_id: int,
        title: str,
        home_stream_id: int,
        assignee_zulip_id: int | None = None,
        priority: TaskPriority = TaskPriority.MEDIUM,
        start_at: datetime | None = None,
        due_at: datetime | None = None,
        source_message_id: int | None = None,
    ) -> tuple[TaskSnapshot, bool]:
        """Creates a task in the board's first column.

        Returns the task and whether it was created now.  If a task
        already exists for `source_message_id`, returns it unchanged, so
        a redelivered chat event is harmless (AT-E1-13).
        """
        self._require_view(actor_id, home_stream_id)
        if assignee_zulip_id is not None:
            self._require_view(assignee_zulip_id, home_stream_id)
        clean_title = title.strip()
        if not clean_title:
            raise InvalidChangeError("A task needs a title")
        if start_at is not None and due_at is not None and start_at > due_at:
            raise InvalidChangeError("The start must not be after the due date")

        with self.connection.begin_nested():
            if source_message_id is not None:
                existing = self.connection.execute(
                    select(Task.id).where(Task.source_message_id == source_message_id)
                ).scalar_one_or_none()
                if existing is not None:
                    return _snapshot(self.connection, existing), False

            columns = self._columns(board_id)
            if not columns:
                raise NotFoundError(f"Board {board_id} has no columns")
            first_column_id = columns[0][0]
            values = {
                "board_id": board_id,
                "column_id": first_column_id,
                "position": self._next_position(first_column_id),
                "title": clean_title,
                "assignee_zulip_id": assignee_zulip_id,
                "creator_zulip_id": actor_id,
                "priority": priority.value,
                "start_at": start_at,
                "due_at": due_at,
                "status": TaskStatus.ACTIVE.value,
                "home_stream_id": home_stream_id,
                # Replaced below, once the task number is known.
                "topic_name": "",
                "source_message_id": source_message_id,
            }
            task_id, number = self.connection.execute(
                insert(Task).values(**values).returning(Task.id, Task.number)
            ).one()
            values["topic_name"] = task_topic_name(number, clean_title)
            self.connection.execute(
                update(Task).where(Task.id == task_id).values(topic_name=values["topic_name"])
            )
            self.connection.execute(
                insert(TaskEvent).values(
                    task_id=task_id,
                    actor_zulip_id=actor_id,
                    kind="created",
                    field=None,
                    old_value=None,
                    new_value={key: _to_json(value) for key, value in values.items()},
                )
            )
            task = _snapshot(self.connection, task_id)
            notify_task_changed(
                self.connection,
                TaskChange(task.id, task.board_id, task.version, task.home_stream_id),
            )
            return task, True

    def _apply(
        self,
        actor_id: int,
        task: TaskSnapshot,
        expected_version: int,
        changes: Mapping[str, Any],
    ) -> TaskSnapshot:
        """Writes the fields that actually change, with one event each."""
        if task.version != expected_version:
            raise VersionConflictError(
                f"Task {task.id} is at version {task.version}, not {expected_version}"
            )
        changed = {
            field: value for field, value in changes.items() if getattr(task, field) != value
        }
        if not changed:
            return task
        result = self.connection.execute(
            update(Task)
            .where(Task.id == task.id, Task.version == expected_version)
            .values(**changed, version=Task.version + 1, updated_at=func.now())
        )
        if result.rowcount != 1:
            raise VersionConflictError(f"Task {task.id} changed concurrently")
        self.connection.execute(
            insert(TaskEvent),
            [
                {
                    "task_id": task.id,
                    "actor_zulip_id": actor_id,
                    "kind": "changed",
                    "field": field,
                    "old_value": _to_json(getattr(task, field)),
                    "new_value": _to_json(value),
                }
                for field, value in changed.items()
            ],
        )
        updated = _snapshot(self.connection, task.id)
        notify_task_changed(
            self.connection,
            TaskChange(
                updated.id,
                updated.board_id,
                updated.version,
                updated.home_stream_id,
                old_home_stream_id=(
                    task.home_stream_id if task.home_stream_id != updated.home_stream_id else None
                ),
            ),
        )
        return updated

    def _load_for_change(self, actor_id: int, task_id: int) -> TaskSnapshot:
        task = _snapshot(self.connection, task_id, for_update=True)
        self._require_view(actor_id, task.home_stream_id)
        archived = self.connection.execute(
            select(Board.archived_at).where(Board.id == task.board_id)
        ).scalar_one()
        if archived is not None:
            raise ReadOnlyError(f"Task {task_id} is in an archived channel")
        return task

    def sync_topic_move(
        self,
        actor_id: int,
        *,
        old_stream_id: int,
        old_topic: str,
        new_stream_id: int,
        new_topic: str,
    ) -> TaskSnapshot | None:
        """Follows a whole task topic renamed or moved in Zulip (AT-E1-19).

        The move already happened in Zulip, so this records it without
        permission or version checks.
        """
        with self.connection.begin_nested():
            task = self.find_task_by_topic(old_stream_id, old_topic)
            if task is None:
                return None
            return self._apply(
                actor_id,
                task,
                task.version,
                {"topic_name": new_topic, "home_stream_id": new_stream_id},
            )

    def set_stream_archived(self, stream_id: int, archived: bool) -> None:
        """Makes the channel's board read-only while it is archived (AT-E1-20)."""
        self.connection.execute(
            update(Board)
            .where(Board.stream_id == stream_id)
            .values(archived_at=func.now() if archived else None)
        )

    def detach_card(self, message_ids: list[int]) -> None:
        """Forgets task cards whose messages were deleted."""
        self.connection.execute(
            update(Task).where(Task.card_message_id.in_(message_ids)).values(card_message_id=None)
        )

    def move_task(
        self, actor_id: int, task_id: int, *, expected_version: int, column_id: int
    ) -> TaskSnapshot:
        with self.connection.begin_nested():
            task = self._load_for_change(actor_id, task_id)
            columns = dict(self._columns(task.board_id))
            if column_id not in columns:
                raise InvalidChangeError(f"Column {column_id} is not on board {task.board_id}")
            if columns[column_id]:
                return self._complete(actor_id, task, expected_version, column_id)
            changes: dict[str, Any] = {"column_id": column_id}
            if task.status == TaskStatus.DONE.value:
                changes |= {"status": TaskStatus.ACTIVE.value, "done_at": None}
            return self._apply(actor_id, task, expected_version, changes)

    def assign_task(
        self,
        actor_id: int,
        task_id: int,
        *,
        expected_version: int,
        assignee_zulip_id: int | None,
    ) -> TaskSnapshot:
        with self.connection.begin_nested():
            task = self._load_for_change(actor_id, task_id)
            if assignee_zulip_id is not None:
                self._require_view(assignee_zulip_id, task.home_stream_id)
            return self._apply(
                actor_id, task, expected_version, {"assignee_zulip_id": assignee_zulip_id}
            )

    def _complete(
        self, actor_id: int, task: TaskSnapshot, expected_version: int, done_column_id: int
    ) -> TaskSnapshot:
        changes: dict[str, Any] = {"column_id": done_column_id, "status": TaskStatus.DONE.value}
        if task.status != TaskStatus.DONE.value:
            changes["done_at"] = datetime.now(timezone.utc)
        return self._apply(actor_id, task, expected_version, changes)

    def complete_task(self, actor_id: int, task_id: int, *, expected_version: int) -> TaskSnapshot:
        with self.connection.begin_nested():
            task = self._load_for_change(actor_id, task_id)
            self._require_can_complete(actor_id, task)
            done_columns = [cid for cid, is_done in self._columns(task.board_id) if is_done]
            if not done_columns:
                raise InvalidChangeError(f"Board {task.board_id} has no done column")
            return self._complete(actor_id, task, expected_version, done_columns[0])

    def reopen_task(self, actor_id: int, task_id: int, *, expected_version: int) -> TaskSnapshot:
        """Moves a done task back to the column it was completed from."""
        with self.connection.begin_nested():
            task = self._load_for_change(actor_id, task_id)
            self._require_can_complete(actor_id, task)
            if task.status != TaskStatus.DONE.value:
                raise InvalidChangeError(f"Task {task_id} is not done")
            columns = self._columns(task.board_id)
            open_columns = {cid for cid, is_done in columns if not is_done}
            previous = self.connection.execute(
                select(TaskEvent.old_value)
                .where(TaskEvent.task_id == task_id, TaskEvent.field == "column_id")
                .order_by(TaskEvent.id.desc())
                .limit(1)
            ).scalar_one_or_none()
            column_id = previous if previous in open_columns else columns[0][0]
            return self._apply(
                actor_id,
                task,
                expected_version,
                {"column_id": column_id, "status": TaskStatus.ACTIVE.value, "done_at": None},
            )
