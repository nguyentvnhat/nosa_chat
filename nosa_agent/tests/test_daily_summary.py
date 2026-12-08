import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import Connection, func, select

from nosa_agent.ai import AIMode, AIService, AISettings
from nosa_agent.commands import TIMEZONE
from nosa_agent.daily_summary import DailySummarySender, conversation_prompt, day_bounds
from nosa_agent.domain import TaskService
from nosa_agent.store.models import DailySummary
from nosa_agent.zulip_api import ZulipError

STREAM = 10
QUIET_STREAM = 20
ALICE = 1
BOB = 2
BOT_EMAIL = "tro-ly-bot@zulip.test"
LOCAL_AI = AISettings(
    mode=AIMode.LOCAL, base_url="http://ollama.internal:11434/v1", model="qwen-test"
)


class FakeAccess:
    def can_view_stream(self, user_id: int, stream_id: int) -> bool:
        return True

    def is_moderator(self, user_id: int) -> bool:
        return False


class FakeZulip:
    bot_email = BOT_EMAIL

    def __init__(self) -> None:
        self.messages: dict[int, list[dict[str, Any]]] = {}
        self.posted: list[tuple[int, str, str]] = []
        self.fetches = 0
        self.fail = False

    def get_stream(self, stream_id: int) -> dict[str, Any]:
        return {"stream_id": stream_id, "name": "Kinh doanh"}

    def get_channel_messages_since(
        self, stream_id: int, since: datetime, limit: int
    ) -> list[dict[str, Any]]:
        self.fetches += 1
        if stream_id not in self.messages and stream_id != QUIET_STREAM:
            raise ZulipError("BAD_NARROW", f"Invalid narrow operator: unknown channel {stream_id}")
        return [m for m in self.messages.get(stream_id, []) if m["timestamp"] >= since.timestamp()]

    def send_stream_message(self, stream_id: int, topic: str, content: str) -> int:
        if self.fail:
            raise ZulipError("BAD_REQUEST", "Zulip is down")
        self.posted.append((stream_id, topic, content))
        return len(self.posted)


def chat_message(at: datetime, text: str, sender: str = "Nguyễn Lan") -> dict[str, Any]:
    return {
        "timestamp": at.timestamp(),
        "sender_full_name": sender,
        "sender_email": BOT_EMAIL if sender == "Trợ lý" else "lan@zulip.test",
        "subject": "",
        "content": text,
    }


@pytest.fixture
def day(connection: Connection) -> date:
    """The day the test transaction began, which stamps created_at and done_at."""
    started: datetime = connection.execute(select(func.now())).scalar_one()
    return started.astimezone(TIMEZONE).date()


@pytest.fixture
def zulip() -> FakeZulip:
    return FakeZulip()


@pytest.fixture
def service(connection: Connection) -> TaskService:
    service = TaskService(connection, FakeAccess())
    service.get_or_create_stream_board(ALICE, STREAM, "Kinh doanh")
    service.get_or_create_stream_board(ALICE, QUIET_STREAM, "Kế toán")
    return service


def morning_after(day: date, hour: int = 8, minute: int = 30) -> datetime:
    return datetime.combine(day + timedelta(days=1), time(hour, minute), TIMEZONE)


def make_ai(
    connection: Connection,
    handler: Callable[[httpx.Request], httpx.Response],
    settings: AISettings | None = LOCAL_AI,
) -> AIService:
    @contextmanager
    def transaction() -> Iterator[Connection]:
        with connection.begin_nested():
            yield connection

    ai = AIService(transaction, None, httpx.Client(transport=httpx.MockTransport(handler)))
    if settings is not None:
        ai.save(settings, updated_by=ALICE)
    return ai


def make_sender(
    connection: Connection, zulip: FakeZulip, ai: AIService, now: datetime
) -> DailySummarySender:
    @contextmanager
    def transaction() -> Iterator[Connection]:
        with connection.begin_nested():
            yield connection

    return DailySummarySender(
        zulip,  # type: ignore[arg-type]
        transaction=transaction,
        access=FakeAccess(),
        ai=ai,
        language=lambda: "vi",
        now=lambda: now,
    )


def no_ai_call(request: httpx.Request) -> httpx.Response:
    raise AssertionError("AI must not be called")


def add_day_activity(service: TaskService, zulip: FakeZulip, day: date) -> None:
    board_id = service.get_or_create_stream_board(ALICE, STREAM, "Kinh doanh")
    since, _ = day_bounds(day)
    service.create_task(ALICE, board_id=board_id, title="Gửi báo giá", home_stream_id=STREAM)
    done, _ = service.create_task(
        ALICE, board_id=board_id, title="Gọi khách", home_stream_id=STREAM, assignee_zulip_id=BOB
    )
    service.complete_task(BOB, done.id, expected_version=done.version)
    zulip.messages[STREAM] = [
        chat_message(since - timedelta(minutes=5), "Tin của hôm kia"),
        chat_message(since + timedelta(hours=9), "Chốt giá 10 triệu cho Đông Á"),
        chat_message(since + timedelta(hours=10), "Đã tạo việc #1", sender="Trợ lý"),
    ]


def test_without_ai_posts_counts_and_says_ai_is_off(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    """AT-E3-10: AI features stay visible, disabled with the reason."""
    add_day_activity(service, zulip, day)
    sender = make_sender(
        connection, zulip, make_ai(connection, no_ai_call, None), morning_after(day)
    )
    assert sender.send_due() == 1
    [(stream_id, topic, content)] = zulip.posted
    assert stream_id == STREAM
    assert topic == "Tóm tắt hằng ngày"
    assert f"**Tóm tắt ngày {day.strftime('%d/%m/%Y')}**" in content
    # The bot's own messages and the day before are not counted.
    assert "**Trao đổi trong nhóm** (1 tin)" in content
    assert "cần bật AI" in content
    assert "/viec/#/settings/ai" in content
    assert "**Việc mới** (2)" in content
    assert "**Việc xong** (1)" in content
    assert "Gọi khách" in content


def test_with_ai_posts_the_summary(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    prompts: list[dict[str, Any]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        prompts.append(json.loads(request.content))
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "- Chốt giá cho Đông Á"}}]}
        )

    add_day_activity(service, zulip, day)
    sender = make_sender(connection, zulip, make_ai(connection, answer), morning_after(day))
    assert sender.send_due() == 1
    [(_, _, content)] = zulip.posted
    assert "- Chốt giá cho Đông Á" in content
    assert "cần bật AI" not in content
    [prompt] = prompts
    user_prompt = prompt["messages"][-1]["content"]
    assert "Nguyễn Lan: Chốt giá 10 triệu cho Đông Á" in user_prompt
    assert "Đã tạo việc" not in user_prompt
    assert "hôm kia" not in user_prompt
    assert connection.execute(select(DailySummary.used_ai)).scalar_one() is True


def test_failing_ai_still_posts_counts(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    """AT-E3-03a."""
    add_day_activity(service, zulip, day)
    ai = make_ai(connection, lambda request: httpx.Response(500, text="down"))
    assert make_sender(connection, zulip, ai, morning_after(day)).send_due() == 1
    [(_, _, content)] = zulip.posted
    assert "AI không trả lời được" in content
    assert "**Việc mới** (2)" in content


def test_posts_once_a_day(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    """AT-E3-09, also across Agent processes."""
    add_day_activity(service, zulip, day)
    ai = make_ai(connection, no_ai_call, None)
    assert make_sender(connection, zulip, ai, morning_after(day)).send_due() == 1
    assert make_sender(connection, zulip, ai, morning_after(day, 9)).send_due() == 0
    assert len(zulip.posted) == 1


def test_quiet_channel_gets_nothing(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    """AT-E3-08: overdue tasks alone are not activity."""
    board_id = service.get_or_create_stream_board(ALICE, QUIET_STREAM, "Kế toán")
    since, _ = day_bounds(day)
    service.create_task(
        ALICE,
        board_id=board_id,
        title="Nộp thuế",
        home_stream_id=QUIET_STREAM,
        due_at=since - timedelta(days=3),
    )
    sender = make_sender(
        connection, zulip, make_ai(connection, no_ai_call, None), morning_after(day + timedelta(1))
    )
    assert sender.send_due() == 0
    fetches = zulip.fetches
    assert sender.send_due() == 0
    # Not asked again within the morning.
    assert zulip.fetches == fetches
    assert zulip.posted == []


def test_only_in_the_morning(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    add_day_activity(service, zulip, day)
    ai = make_ai(connection, no_ai_call, None)
    for hour in (7, 12, 20):
        assert make_sender(connection, zulip, ai, morning_after(day, hour, 0)).send_due() == 0
    assert zulip.posted == []


def test_failed_post_is_retried(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    add_day_activity(service, zulip, day)
    sender = make_sender(
        connection, zulip, make_ai(connection, no_ai_call, None), morning_after(day)
    )
    zulip.fail = True
    assert sender.send_due() == 0
    zulip.fail = False
    assert sender.send_due() == 1


def test_overdue_tasks_are_listed(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    add_day_activity(service, zulip, day)
    board_id = service.get_or_create_stream_board(ALICE, STREAM, "Kinh doanh")
    since, _ = day_bounds(day)
    service.create_task(
        ALICE, board_id=board_id, title="Nộp hồ sơ", home_stream_id=STREAM, due_at=since
    )
    make_sender(
        connection, zulip, make_ai(connection, no_ai_call, None), morning_after(day)
    ).send_due()
    [(_, _, content)] = zulip.posted
    assert "**Đang quá hạn** (1)\n- #**Kinh doanh>#" in content
    assert "Nộp hồ sơ" in content


def test_long_conversations_keep_the_latest_messages() -> None:
    start = datetime(2026, 12, 7, 8, 0, tzinfo=TIMEZONE)
    chat = [
        chat_message(start + timedelta(minutes=i), f"Tin số {i} " + "x" * 1000) for i in range(60)
    ]
    prompt = conversation_prompt(chat)
    assert len(prompt) <= 24_000
    assert "Tin số 59" in prompt
    assert "Tin số 0 " not in prompt


def test_channel_the_bot_left_is_skipped(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    add_day_activity(service, zulip, day)
    service.get_or_create_stream_board(ALICE, 30, "Đã rời")
    sender = make_sender(
        connection, zulip, make_ai(connection, no_ai_call, None), morning_after(day)
    )
    assert sender.send_due() == 1
    assert [stream_id for stream_id, _, _ in zulip.posted] == [STREAM]


def test_summarize_now_posts_at_any_time_but_once(
    connection: Connection, service: TaskService, zulip: FakeZulip, day: date
) -> None:
    """`python -m nosa_agent summarize`, as for a demo."""
    add_day_activity(service, zulip, day)
    ai = make_ai(connection, no_ai_call, None)
    evening = morning_after(day, 20, 0)
    assert make_sender(connection, zulip, ai, evening).send_day(day) == 1
    # The next morning's run finds it already posted.
    assert make_sender(connection, zulip, ai, morning_after(day)).send_due() == 0
    assert len(zulip.posted) == 1
