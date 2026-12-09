from datetime import datetime

import pytest

from nosa_agent.commands import (
    TIMEZONE,
    AssignCommand,
    CommandError,
    Mention,
    parse_assign,
    parse_my_tasks,
    render_error,
    strip_bot_mention,
)
from nosa_agent.store.models import Recurrence, TaskPriority

# Friday 4 December 2026, 10:00 in Vietnam.
NOW = datetime(2026, 12, 4, 10, 0, tzinfo=TIMEZONE)
LAN = Mention("Lan", None)
URGENT, HIGH, MEDIUM = TaskPriority.URGENT, TaskPriority.HIGH, TaskPriority.MEDIUM
DAILY, WEEKLY, MONTHLY = Recurrence.DAILY, Recurrence.WEEKLY, Recurrence.MONTHLY


def at(day: int, hour: int, minute: int = 0, month: int = 12, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=TIMEZONE)


# (message, title, start_at, due_at, priority); assignee is Lan unless
# the message says otherwise.
CASES = [
    ("giao @**Lan** gửi báo giá", "gửi báo giá", None, None, MEDIUM),
    ("giao @**Lan** gửi báo giá hạn mai", "gửi báo giá", None, at(5, 17), MEDIUM),
    ("giao @**Lan** gửi báo giá hạn mai 9h", "gửi báo giá", None, at(5, 9), MEDIUM),
    (
        "giao @**Lan** gửi báo giá hạn ngày mai lúc 14h30",
        "gửi báo giá",
        None,
        at(5, 14, 30),
        MEDIUM,
    ),
    ("giao @**Lan** gửi báo giá hạn hôm nay", "gửi báo giá", None, at(4, 17), MEDIUM),
    ("giao @**Lan** gửi báo giá hạn hn 16:45", "gửi báo giá", None, at(4, 16, 45), MEDIUM),
    ("giao @**Lan** gửi báo giá hạn 15h", "gửi báo giá", None, at(4, 15), MEDIUM),
    # A time alone that has passed today means tomorrow.
    ("giao @**Lan** gửi báo giá hạn 8h", "gửi báo giá", None, at(5, 8), MEDIUM),
    ("giao @**Lan** gửi báo giá hạn 17h mai", "gửi báo giá", None, at(5, 17), MEDIUM),
    ("giao @**Lan** họp khách hạn thứ 2", "họp khách", None, at(7, 17), MEDIUM),
    ("giao @**Lan** họp khách hạn thứ hai", "họp khách", None, at(7, 17), MEDIUM),
    ("giao @**Lan** họp khách hạn t3", "họp khách", None, at(8, 17), MEDIUM),
    ("giao @**Lan** họp khách hạn thứ tư 10h", "họp khách", None, at(9, 10), MEDIUM),
    ("giao @**Lan** họp khách hạn thu nam", "họp khách", None, at(10, 17), MEDIUM),
    # Today is Friday and 17:00 has not passed yet.
    ("giao @**Lan** họp khách hạn thứ 6", "họp khách", None, at(4, 17), MEDIUM),
    ("giao @**Lan** họp khách hạn thứ bảy", "họp khách", None, at(5, 17), MEDIUM),
    ("giao @**Lan** họp khách hạn chủ nhật", "họp khách", None, at(6, 17), MEDIUM),
    ("giao @**Lan** họp khách hạn cn", "họp khách", None, at(6, 17), MEDIUM),
    # Weeks run from Monday to Sunday.
    ("giao @**Lan** họp khách hạn thứ 6 tuần sau 9h", "họp khách", None, at(11, 9), MEDIUM),
    ("giao @**Lan** họp khách hạn 9h thứ sáu tuần tới", "họp khách", None, at(11, 9), MEDIUM),
    ("giao @**Lan** họp khách hạn t2 tuần sau", "họp khách", None, at(7, 17), MEDIUM),
    ("giao @**Lan** họp khách hạn chủ nhật tuần sau", "họp khách", None, at(13, 17), MEDIUM),
    ("giao @**Lan** họp khách từ thứ 2 tuần sau", "họp khách", at(7, 8), None, MEDIUM),
    ("giao @**Lan** nộp hồ sơ hạn 10/12", "nộp hồ sơ", None, at(10, 17), MEDIUM),
    ("giao @**Lan** nộp hồ sơ hạn 10/12 9:30", "nộp hồ sơ", None, at(10, 9, 30), MEDIUM),
    ("giao @**Lan** nộp hồ sơ hạn 5/1", "nộp hồ sơ", None, at(5, 17, month=1, year=2027), MEDIUM),
    # A date earlier this year means next year.
    ("giao @**Lan** nộp hồ sơ hạn 1/12", "nộp hồ sơ", None, at(1, 17, year=2027), MEDIUM),
    (
        "giao @**Lan** nộp hồ sơ hạn 15/01/2027",
        "nộp hồ sơ",
        None,
        at(15, 17, month=1, year=2027),
        MEDIUM,
    ),
    ("giao @**Lan** kiểm kho từ thứ 2 hạn thứ 4", "kiểm kho", at(7, 8), at(9, 17), MEDIUM),
    ("giao @**Lan** kiểm kho từ mai 13h hạn 8/12", "kiểm kho", at(5, 13), at(8, 17), MEDIUM),
    ("giao @**Lan** kiểm kho hạn 8/12 từ mai", "kiểm kho", at(5, 8), at(8, 17), MEDIUM),
    ("giao @**Lan** sửa máy in !khẩn", "sửa máy in", None, None, URGENT),
    ("giao @**Lan** sửa máy in hạn mai !khan", "sửa máy in", None, at(5, 17), URGENT),
    ("giao @**Lan** sửa máy in !cao hạn mai", "sửa máy in", None, at(5, 17), HIGH),
    ("giao @**Lan** sửa máy in !gấp", "sửa máy in", None, None, URGENT),
    # No diacritics at all.
    ("giao @**Lan** gui bao gia han mai 9h !cao", "gui bao gia", None, at(5, 9), HIGH),
    ("Giao @**Lan** Gửi báo giá HẠN MAI", "Gửi báo giá", None, at(5, 17), MEDIUM),
    # "từ"/"hạn" inside the title stay in the title.
    (
        "giao @**Lan** chuyển hàng từ kho Bình Dương hạn mai",
        "chuyển hàng từ kho Bình Dương",
        None,
        at(5, 17),
        MEDIUM,
    ),
    ("giao @**Lan** gia hạn hợp đồng thuê xe", "gia hạn hợp đồng thuê xe", None, None, MEDIUM),
    (
        "giao @**Lan**: xem lại   hợp đồng\nvà gửi lại",
        "xem lại hợp đồng và gửi lại",
        None,
        None,
        MEDIUM,
    ),
    (
        "giao @**Lan** deadline báo cáo tháng hạn mai",
        "deadline báo cáo tháng",
        None,
        at(5, 17),
        MEDIUM,
    ),
]


@pytest.mark.parametrize(("message", "title", "start_at", "due_at", "priority"), CASES)
def test_assign_examples(
    message: str,
    title: str,
    start_at: datetime | None,
    due_at: datetime | None,
    priority: TaskPriority,
) -> None:
    # AT-E1-10
    assert parse_assign(message, NOW) == AssignCommand(LAN, title, start_at, due_at, priority)


def test_case_table_is_large_enough() -> None:
    assert len(CASES) >= 30


@pytest.mark.parametrize(
    ("message", "assignee"),
    [
        ("giao @**Nguyễn Văn An** gọi khách", Mention("Nguyễn Văn An", None)),
        ("giao @**Lan|17** gọi khách", Mention("Lan", 17)),
        ("giao @_**Lan** gọi khách", LAN),
    ],
)
def test_assignee_mentions(message: str, assignee: Mention) -> None:
    result = parse_assign(message, NOW)
    assert isinstance(result, AssignCommand)
    assert result.assignee == assignee


def test_friday_evening_means_next_friday() -> None:
    # AT-E1-11
    friday_evening = datetime(2026, 12, 4, 18, 0, tzinfo=TIMEZONE)
    result = parse_assign("giao @**Lan** họp hạn thứ 6", friday_evening)
    assert isinstance(result, AssignCommand)
    assert result.due_at == at(11, 17)


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("giao gửi báo giá", "missing_assignee"),
        ("giao Lan gửi báo giá", "missing_assignee"),
        ("giao @**Lan**", "missing_title"),
        ("giao @**Lan** hạn mai", "missing_title"),
        ("giao @**Lan** việc hạn 32/13", "invalid_date"),
        ("giao @**Lan** việc hạn 10/12 25h", "invalid_date"),
        ("giao @**Lan** việc hạn 10/12 sáng", "invalid_date"),
        ("giao @**Lan** việc hạn hôm nay 9h", "due_in_past"),
        ("giao @**Lan** việc từ thứ 4 hạn thứ 2", "start_after_due"),
    ],
)
def test_invalid_commands(message: str, code: str) -> None:
    # AT-E1-12
    result = parse_assign(message, NOW)
    assert isinstance(result, CommandError)
    assert result.code == code


@pytest.mark.parametrize("message", ["việc của tôi", "xong", "giaohang", "chào bot"])
def test_other_messages_are_not_assign_commands(message: str) -> None:
    assert parse_assign(message, NOW) is None


def test_error_reply_follows_user_language() -> None:
    # AT-E0-18
    error = CommandError("invalid_date", {"value": "32/13"})
    vietnamese = render_error(error, "vi")
    assert "Không hiểu thời điểm `32/13`" in vietnamese
    assert "Cú pháp:" in vietnamese
    english = render_error(error, "en")
    assert "I don't understand the time `32/13`" in english
    assert "Syntax:" in english


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("@**Trợ lý** giao @**Lan** việc", "giao @**Lan** việc"),
        ("@**tro ly** giao việc", "giao việc"),
        ("@**Trợ lý|29** giao việc", "giao việc"),
        ("@**Trợ lý|30** giao việc", None),
        ("@**Lan** giao việc", None),
        ("giao việc", None),
    ],
)
def test_strip_bot_mention(content: str, expected: str | None) -> None:
    assert strip_bot_mention(content, "Trợ lý", 29) == expected


@pytest.mark.parametrize(
    ("message", "page"),
    [
        ("việc của tôi", 1),
        ("Việc của tôi?", 1),
        ("viec cua toi", 1),
        ("việc tôi", 1),
        ("việc của tôi 2", 2),
        ("viec cua toi trang 3", 3),
        ("việc của tôi 0", 1),
        ("việc của tôi đâu", None),
        ("giao @**Lan** việc của tôi", None),
    ],
)
def test_parse_my_tasks(message: str, page: int | None) -> None:
    assert parse_my_tasks(message) == page


@pytest.mark.parametrize(
    ("message", "title", "due_at", "recurrence"),
    [
        ("giao @**Lan** gửi báo cáo hạn thứ 2 hằng tuần", "gửi báo cáo", at(7, 17), WEEKLY),
        ("giao @**Lan** gửi báo cáo hằng tuần hạn thứ 2", "gửi báo cáo", at(7, 17), WEEKLY),
        ("giao @**Lan** kiểm tra email hàng ngày", "kiểm tra email", None, DAILY),
        ("giao @**Lan** chốt sổ hạn 10/12 mỗi tháng !cao", "chốt sổ", at(10, 17), MONTHLY),
        ("giao @**Lan** chot so moi thang", "chot so", None, MONTHLY),
        # Only at the end of the command.
        ("giao @**Lan** họp hằng tuần với khách", "họp hằng tuần với khách", None, None),
    ],
)
def test_recurrence(
    message: str, title: str, due_at: datetime | None, recurrence: Recurrence | None
) -> None:
    command = parse_assign(message, NOW)
    assert isinstance(command, AssignCommand)
    assert (command.title, command.due_at, command.recurrence) == (title, due_at, recurrence)
