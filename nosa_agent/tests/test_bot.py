from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

import pytest
from sqlalchemy import Connection, func, select

from nosa_agent.bot import Bot
from nosa_agent.commands import TIMEZONE
from nosa_agent.store.models import Board, Task
from nosa_agent.zulip_api import ZulipError

BOT = {"user_id": 29, "full_name": "Trợ lý", "is_active": True}
IAGO = {"user_id": 1, "full_name": "Iago", "is_active": True}
LAN = {"user_id": 2, "full_name": "Lan", "is_active": True}
LAN_2 = {"user_id": 3, "full_name": "Lan", "is_active": True}
GONE = {"user_id": 4, "full_name": "Old Staff", "is_active": False}
OUTSIDER = {"user_id": 5, "full_name": "Khách", "is_active": True}
STREAM_ID = 10
NOW = datetime(2026, 12, 4, 10, 0, tzinfo=TIMEZONE)


class FakeZulip:
    def __init__(self, users: list[dict[str, Any]], topics_policy: str = "inherit") -> None:
        self.users = users
        self.topics_policy = topics_policy
        self.can_change_policy = True
        self.sent: list[tuple[str, Any, str]] = []

    def get_own_user(self) -> dict[str, Any]:
        return BOT

    def get_users(self) -> list[dict[str, Any]]:
        return self.users

    def get_stream(self, stream_id: int) -> dict[str, Any]:
        return {"stream_id": stream_id, "name": "Kinh doanh", "topics_policy": self.topics_policy}

    def set_stream_topics_policy(self, stream_id: int, topics_policy: str) -> None:
        if not self.can_change_policy:
            raise ZulipError("UNAUTHORIZED_PRINCIPAL", "Insufficient permission")
        self.topics_policy = topics_policy

    def send_stream_message(self, stream_id: int, topic: str, content: str) -> int:
        self.sent.append(("stream", (stream_id, topic), content))
        return len(self.sent)

    def send_direct_message(self, user_ids: Any, content: str) -> int:
        self.sent.append(("direct", tuple(user_ids), content))
        return len(self.sent)


class FakeAccess:
    def can_view_stream(self, user_id: int, stream_id: int) -> bool:
        return user_id in {BOT["user_id"], IAGO["user_id"], LAN["user_id"], LAN_2["user_id"]}


def make_bot(connection: Connection, zulip: FakeZulip, language: str = "vi") -> Bot:
    @contextmanager
    def transaction() -> Iterator[Connection]:
        with connection.begin_nested():
            yield connection

    return Bot(
        zulip,  # type: ignore[arg-type]
        transaction=transaction,
        access=FakeAccess(),
        language=lambda: language,
        now=lambda: NOW,
    )


def stream_event(content: str, message_id: int = 100, sender: dict[str, Any] = IAGO) -> Any:
    return {
        "type": "message",
        "message": {
            "id": message_id,
            "type": "stream",
            "stream_id": STREAM_ID,
            "display_recipient": "Kinh doanh",
            "subject": "chung",
            "sender_id": sender["user_id"],
            "sender_full_name": sender["full_name"],
            "content": content,
        },
    }


def direct_event(content: str, sender: dict[str, Any] = IAGO) -> Any:
    return {
        "type": "message",
        "message": {
            "id": 200,
            "type": "private",
            "display_recipient": [{"id": sender["user_id"]}, {"id": BOT["user_id"]}],
            "sender_id": sender["user_id"],
            "sender_full_name": sender["full_name"],
            "content": content,
        },
    }


def tasks(connection: Connection) -> list[Any]:
    return list(connection.execute(select(Task.number, Task.title, Task.topic_name)).all())


@pytest.fixture
def zulip() -> FakeZulip:
    return FakeZulip([BOT, IAGO, LAN, GONE, OUTSIDER])


def test_assign_creates_task_card_reply_and_dm(connection: Connection, zulip: FakeZulip) -> None:
    bot = make_bot(connection, zulip)
    bot.handle(stream_event("@**Trợ lý** giao @**Lan** gửi báo giá hạn mai 17h !cao"))

    [task] = tasks(connection)
    assert task.title == "gửi báo giá"
    topic = f"#{task.number} gửi báo giá"
    assert task.topic_name == topic
    board_count = connection.execute(select(func.count()).select_from(Board)).scalar_one()
    assert board_count == 1

    card, created, dm = zulip.sent
    assert card[:2] == ("stream", (STREAM_ID, topic))
    assert "Người phụ trách: @**Lan|2**" in card[2]
    assert "Hạn: 05/12/2026 17:00" in card[2]
    assert "Ưu tiên: Cao" in card[2]
    assert created[:2] == ("stream", (STREAM_ID, "chung"))
    assert f"#**Kinh doanh>{topic}**" in created[2]
    assert dm[:2] == ("direct", (LAN["user_id"],))
    assert "@**Iago|1** giao cho bạn việc" in dm[2]


def test_redelivered_command_creates_one_task(connection: Connection, zulip: FakeZulip) -> None:
    # AT-E1-13
    bot = make_bot(connection, zulip)
    event = stream_event("@**Trợ lý** giao @**Lan** gửi báo giá")
    bot.handle(event)
    sent = len(zulip.sent)
    bot.handle(event)
    assert len(tasks(connection)) == 1
    assert len(zulip.sent) == sent


def test_assigning_yourself_sends_no_dm(connection: Connection, zulip: FakeZulip) -> None:
    make_bot(connection, zulip).handle(stream_event("@**Trợ lý** giao @**Iago** tự nhắc"))
    assert [kind for kind, _, _ in zulip.sent] == ["stream", "stream"]


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        # AT-E1-14
        ("@**Trợ lý** giao @**Old Staff** việc", "Old Staff đã bị vô hiệu hóa"),
        ("@**Trợ lý** giao @**Khách** việc", "Khách không xem được kênh này"),
        ("@**Trợ lý** giao @**Ai Đó** việc", "Không tìm thấy người dùng `Ai Đó`"),
        ("@**Trợ lý** giao Lan việc", "Bạn chưa @nhắc người nhận việc"),
    ],
)
def test_refused_assignments_reply_without_task(
    connection: Connection, zulip: FakeZulip, content: str, expected: str
) -> None:
    make_bot(connection, zulip).handle(stream_event(content))
    assert tasks(connection) == []
    [(kind, where, reply)] = zulip.sent
    assert (kind, where) == ("stream", (STREAM_ID, "chung"))
    assert expected in reply


def test_ambiguous_name_asks_to_pick(connection: Connection) -> None:
    zulip = FakeZulip([BOT, IAGO, LAN, LAN_2])
    bot = make_bot(connection, zulip)
    bot.handle(stream_event("@**Trợ lý** giao @**Lan** việc"))
    assert "Có nhiều người tên `Lan`" in zulip.sent[0][2]
    bot.handle(stream_event("@**Trợ lý** giao @**Lan|3** việc", message_id=101))
    assert len(tasks(connection)) == 1


def test_english_organization_gets_english_replies(
    connection: Connection, zulip: FakeZulip
) -> None:
    # AT-E0-18, at the organization level.
    make_bot(connection, zulip, language="en").handle(
        stream_event("@**Trợ lý** giao @**Lan** task hạn mai")
    )
    card, created, _ = zulip.sent
    assert "Assignee: @**Lan|2**" in card[2]
    assert created[2].startswith("Created task")


def test_direct_message_asks_to_use_a_channel(connection: Connection, zulip: FakeZulip) -> None:
    make_bot(connection, zulip).handle(direct_event("giao @**Lan** việc"))
    assert tasks(connection) == []
    [(kind, where, reply)] = zulip.sent
    assert (kind, where) == ("direct", (IAGO["user_id"],))
    assert "Hãy giao việc trong một kênh" in reply


def test_messages_without_bot_mention_are_ignored(connection: Connection, zulip: FakeZulip) -> None:
    bot = make_bot(connection, zulip)
    bot.handle(stream_event("giao @**Lan** việc"))
    bot.handle(stream_event("@**Trợ lý** chào", message_id=101))
    bot.handle(stream_event("@**Trợ lý** giao @**Lan** việc", sender=BOT, message_id=102))
    assert zulip.sent == []
    assert tasks(connection) == []


def test_enables_topics_in_general_chat_channels(connection: Connection) -> None:
    # ADR-013
    zulip = FakeZulip([BOT, IAGO, LAN], topics_policy="empty_topic_only")
    make_bot(connection, zulip).handle(stream_event("@**Trợ lý** giao @**Lan** việc"))
    assert zulip.topics_policy == "allow_empty_topic"
    assert zulip.sent[0][1][1].startswith("#")


def test_reports_when_topics_cannot_be_enabled(connection: Connection) -> None:
    zulip = FakeZulip([BOT, IAGO, LAN], topics_policy="empty_topic_only")
    zulip.can_change_policy = False
    make_bot(connection, zulip).handle(stream_event("@**Trợ lý** giao @**Lan** việc"))
    [task] = tasks(connection)
    [(_, where, reply)] = zulip.sent
    assert where == (STREAM_ID, "chung")
    assert f"Đã tạo việc #{task.number}" in reply
    assert "đang tắt chủ đề" in reply


def assign_many(bot: Bot, count: int, assignee: str = "Lan") -> None:
    for index in range(count):
        bot.handle(
            stream_event(
                f"@**Trợ lý** giao @**{assignee}** việc số {index + 1} hạn {index % 28 + 1}/1",
                message_id=1000 + index,
            )
        )


def test_my_tasks_lists_only_own_tasks(connection: Connection, zulip: FakeZulip) -> None:
    # AT-E1-15
    bot = make_bot(connection, zulip)
    assign_many(bot, 2, "Lan")
    bot.handle(stream_event("@**Trợ lý** giao @**Iago** việc của Iago", message_id=999))
    zulip.sent.clear()

    bot.handle(direct_event("việc của tôi", sender=LAN))
    [(kind, where, reply)] = zulip.sent
    assert (kind, where) == ("direct", (LAN["user_id"],))
    assert "(2 việc đang mở, trang 1/1)" in reply
    assert "việc số 1" in reply
    assert "việc số 2" in reply
    assert "Iago" not in reply
    assert "hạn 01/01/2027 17:00" in reply


def test_my_tasks_paginates(connection: Connection, zulip: FakeZulip) -> None:
    # AT-E1-16
    bot = make_bot(connection, zulip)
    assign_many(bot, 45)
    zulip.sent.clear()

    bot.handle(direct_event("việc của tôi", sender=LAN))
    first = zulip.sent[-1][2]
    assert "(45 việc đang mở, trang 1/3)" in first
    assert first.count("\n") == 21
    assert "Gõ `việc của tôi 2`" in first
    assert len(first) < 10000

    bot.handle(direct_event("việc của tôi 3", sender=LAN))
    last = zulip.sent[-1][2]
    assert "trang 3/3" in last
    assert last.splitlines()[1].startswith("41. ")
    assert "Gõ `việc của tôi" not in last


def test_my_tasks_in_a_channel_replies_privately(connection: Connection, zulip: FakeZulip) -> None:
    make_bot(connection, zulip).handle(stream_event("@**Trợ lý** việc của tôi"))
    [(kind, where, reply)] = zulip.sent
    assert (kind, where) == ("direct", (IAGO["user_id"],))
    assert reply == "Bạn không có việc nào đang mở."
