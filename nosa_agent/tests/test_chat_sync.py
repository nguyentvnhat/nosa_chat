from typing import Any

import pytest
from sqlalchemy import Connection

from nosa_agent.chat_sync import ChatSync, RealmLanguage
from nosa_agent.domain import TaskService
from nosa_agent.events import TaskChange
from nosa_agent.zulip_api import ZulipError
from test_bot import BOT, IAGO, LAN, STREAM_ID, FakeAccess, FakeZulip, make_bot


class RenamingZulip(FakeZulip):
    def __init__(self, users: list[dict[str, Any]]) -> None:
        super().__init__(users)
        self.renamed: list[tuple[int, str]] = []

    def rename_topic(self, message_id: int, topic: str) -> None:
        self.renamed.append((message_id, topic))


def setup(connection: Connection) -> tuple[RenamingZulip, ChatSync, TaskService, int]:
    zulip = RenamingZulip([IAGO, LAN])
    service = TaskService(connection, FakeAccess())
    board_id = service.get_or_create_stream_board(IAGO["user_id"], STREAM_ID, "Kinh doanh")
    return zulip, ChatSync(make_bot(connection, zulip)), service, board_id


def test_new_task_gets_a_card_and_a_dm(connection: Connection) -> None:
    zulip, chat, service, board_id = setup(connection)
    task, _ = service.create_task(
        IAGO["user_id"],
        board_id=board_id,
        title="Gọi khách",
        home_stream_id=STREAM_ID,
        assignee_zulip_id=LAN["user_id"],
    )
    chat.task_created(IAGO["user_id"], task)
    kinds = [(kind, where) for kind, where, _ in zulip.sent]
    assert kinds == [("stream", (STREAM_ID, task.topic_name)), ("direct", (LAN["user_id"],))]
    assert "Người phụ trách: @**Lan|2**" in zulip.sent[0][2]
    assert service.get_task(IAGO["user_id"], task.id).card_message_id == 1


def test_unassigned_task_gets_a_card_only(connection: Connection) -> None:
    zulip, chat, service, board_id = setup(connection)
    task, _ = service.create_task(
        IAGO["user_id"], board_id=board_id, title="Dọn kho", home_stream_id=STREAM_ID
    )
    chat.task_created(IAGO["user_id"], task)
    assert len(zulip.sent) == 1
    assert "Người phụ trách: Chưa giao" in zulip.sent[0][2]


def test_changes_are_announced(connection: Connection) -> None:
    """AT-E2-12: completing on the web is announced in the topic."""
    zulip, chat, service, board_id = setup(connection)
    task, _ = service.create_task(
        IAGO["user_id"], board_id=board_id, title="Gọi khách", home_stream_id=STREAM_ID
    )
    chat.task_created(IAGO["user_id"], task)
    task = service.get_task(IAGO["user_id"], task.id)
    zulip.sent.clear()

    done = service.complete_task(IAGO["user_id"], task.id, expected_version=task.version)
    chat.task_changed(IAGO["user_id"], task, done)
    reopened = service.reopen_task(IAGO["user_id"], task.id, expected_version=done.version)
    chat.task_changed(IAGO["user_id"], done, reopened)
    columns = service.get_board(IAGO["user_id"], board_id)[1]
    moved = service.move_task(
        IAGO["user_id"], task.id, expected_version=reopened.version, column_id=columns[1].id
    )
    chat.task_changed(IAGO["user_id"], reopened, moved)
    # Reordering within a column says nothing.
    reordered = service.move_task(
        IAGO["user_id"], task.id, expected_version=moved.version, column_id=columns[1].id, index=0
    )
    chat.task_changed(IAGO["user_id"], moved, reordered)
    assert [content for _, _, content in zulip.sent] == [
        ":check: @**Iago|1** đã hoàn thành việc này.",
        "↩️ @**Iago|1** đã mở lại việc này.",
        "➡️ @**Iago|1** đã chuyển việc này sang cột **Đang làm**.",
    ]

    zulip.sent.clear()
    assigned = service.assign_task(
        IAGO["user_id"],
        task.id,
        expected_version=reordered.version,
        assignee_zulip_id=LAN["user_id"],
    )
    chat.task_changed(IAGO["user_id"], reordered, assigned)
    assert [(kind, where) for kind, where, _ in zulip.sent] == [("direct", (LAN["user_id"],))]

    renamed = service.update_task(
        IAGO["user_id"],
        task.id,
        expected_version=assigned.version,
        changes={"title": "Gọi lại khách"},
    )
    chat.task_changed(IAGO["user_id"], assigned, renamed)
    assert zulip.renamed == [(1, f"#{task.number} Gọi lại khách")]


def test_chat_failures_are_logged(connection: Connection) -> None:
    zulip, chat, service, board_id = setup(connection)
    task, _ = service.create_task(
        IAGO["user_id"], board_id=board_id, title="Gọi khách", home_stream_id=STREAM_ID
    )

    def fail(*args: object) -> int:
        raise ZulipError("BAD_REQUEST", "down")

    zulip.send_stream_message = fail  # type: ignore[method-assign,assignment]
    chat.task_created(IAGO["user_id"], task)
    done = service.complete_task(IAGO["user_id"], task.id, expected_version=task.version)
    chat.task_changed(IAGO["user_id"], task, done)


class LanguageZulip:
    def __init__(self) -> None:
        self.registered = 0
        self.deleted: list[str] = []

    def register(self, event_types: list[str]) -> dict[str, Any]:
        self.registered += 1
        return {"queue_id": "q1", "realm_default_language": "en"}

    def delete_queue(self, queue_id: str) -> None:
        self.deleted.append(queue_id)


def test_realm_language_is_cached() -> None:
    zulip = LanguageZulip()
    now = [0.0]
    language = RealmLanguage(zulip, clock=lambda: now[0])  # type: ignore[arg-type]
    assert language() == "en"
    now[0] = RealmLanguage.CACHE_SECONDS - 1
    assert language() == "en"
    assert (zulip.registered, zulip.deleted) == (1, ["q1"])


def test_topic_messages_are_comment_events(
    connection: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """E2-T16: an open task panel hears of new messages in the task's topic."""
    sent: list[TaskChange] = []
    monkeypatch.setattr(
        "nosa_agent.bot.notify_task_changed", lambda connection, change: sent.append(change)
    )
    zulip, _, service, board_id = setup(connection)
    bot = make_bot(connection, zulip)
    task, _ = service.create_task(
        IAGO["user_id"], board_id=board_id, title="Gọi khách", home_stream_id=STREAM_ID
    )

    def message(topic: str, sender: dict[str, Any] = LAN, **extra: object) -> dict[str, Any]:
        return {
            "type": "message",
            "message": {
                "id": 500,
                "type": "stream",
                "stream_id": STREAM_ID,
                "display_recipient": "Kinh doanh",
                "subject": topic,
                "sender_id": sender["user_id"],
                "sender_full_name": sender["full_name"],
                "content": "Đã gọi, chờ báo giá",
            },
            **extra,
        }

    bot.handle(message(task.topic_name))
    # The bot's own messages are comments too, such as "đã hoàn thành".
    bot.handle(message(task.topic_name, sender=BOT))
    bot.handle(message("chung"))
    bot.handle(message(task.topic_name, backfilled=True))
    expected = TaskChange(task.id, board_id, task.version, STREAM_ID, kind="comment")
    assert sent == [expected, expected]
