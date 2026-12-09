"""Parses chat commands addressed to the Trợ lý bot.

Assign command::

    @Trợ lý giao @người <nội dung> [từ <thời điểm>] [hạn <thời điểm>] [!khẩn|!cao]

Matching ignores case and Vietnamese diacritics ("han mai" = "hạn
mai"), while the task title keeps exactly what the user typed.

The optional clauses are read from the end of the message: "từ X" and
"hạn X" only count as clauses when X is a complete time expression, so
"gửi hàng từ kho hạn mai" has the title "gửi hàng từ kho".

Time expressions, in Asia/Ho_Chi_Minh:

- days: "hôm nay" (hn), "mai" / "ngày mai", "thứ 2" … "thứ 7" (t2 … t7,
  also "thứ hai" … "thứ bảy"), "chủ nhật" (cn), each optionally followed
  by "tuần sau" / "tuần tới", "dd/mm", "dd/mm/yyyy";
- times: "17h", "17h30", "17:30", optionally after "lúc";
- a day and a time in either order ("mai 17h", "17h mai").

Resolution rules:

- No time: deadlines ("hạn") default to 17:00 and starts ("từ") to
  08:00, the ends of a working day.
- A weekday means its next occurrence that is still in the future: on
  Friday at 18:00, "thứ 6" (due 17:00) means next Friday, while at
  10:00 it means today.
- A weekday "tuần sau" is that day in the next Monday-to-Sunday week:
  on Tuesday, "thứ 6 tuần sau" is the Friday ten days later.
- "dd/mm" that has already passed this year means next year.
- A time alone means today, or tomorrow if that time has passed.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from nosa_agent.store.models import Recurrence, TaskPriority

TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_DUE_TIME = time(17, 0)
DEFAULT_START_TIME = time(8, 0)


def fold(text: str) -> str:
    """Lowercases and strips Vietnamese diacritics, keeping string length.

    Each character maps to exactly one character, so indexes into the
    folded text are valid in the original.
    """
    folded = []
    for char in text.lower():
        if char == "đ":
            folded.append("d")
            continue
        base = "".join(
            c for c in unicodedata.normalize("NFD", char) if not unicodedata.combining(c)
        )
        folded.append(base if len(base) == 1 else char)
    return "".join(folded)


WEEKDAY_WORDS = {
    "2": 0,
    "hai": 0,
    "3": 1,
    "ba": 1,
    "4": 2,
    "tu": 2,
    "5": 3,
    "nam": 3,
    "6": 4,
    "sau": 4,
    "7": 5,
    "bay": 5,
}

_WEEKDAY = (
    r"(?:(?:thu|t)\s*(?P<weekday>[2-7]|hai|ba|tu|nam|sau|bay)\b|(?P<sunday>chu nhat|cn)\b)"
    r"(?P<next_week>\s+tuan\s+(?:sau|toi)\b)?"
)
_DAY = (
    r"(?P<today>hom nay|hnay|hn)\b|(?P<tomorrow>(?:ngay )?mai)\b|"
    + _WEEKDAY
    + r"|(?P<dmy>\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b"
)
_TIME = r"(?:luc\s+)?(?P<hour>\d{1,2})(?:(?:h|g|:)(?P<minute>\d{2})|h|g)\b"
DAY_RE = re.compile(_DAY)
TIME_RE = re.compile(_TIME)


def _unnamed(pattern: str) -> str:
    return re.sub(r"\(\?P<\w+>", "(?:", pattern)


# A day, a time, or both in either order.
_DAY_ANY = _unnamed(_DAY)
_TIME_ANY = _unnamed(_TIME)
_EXPR = rf"(?:(?:{_DAY_ANY})(?:\s+{_TIME_ANY})?|{_TIME_ANY}(?:\s+(?:{_DAY_ANY}))?)"

_PRIORITY_TOKENS = {
    "!khan": TaskPriority.URGENT,
    "!gap": TaskPriority.URGENT,
    "!cao": TaskPriority.HIGH,
}
_MENTION = re.compile(r"@_?\*\*(?P<name>[^*|]+?)(?:\|(?P<id>\d+))?\*\*")


@dataclass(frozen=True)
class Mention:
    name: str
    user_id: int | None


@dataclass(frozen=True)
class AssignCommand:
    assignee: Mention
    title: str
    start_at: datetime | None
    due_at: datetime | None
    priority: TaskPriority
    recurrence: Recurrence | None = None


@dataclass(frozen=True)
class CommandError:
    """A command the bot recognized but could not understand."""

    code: str
    params: dict[str, str] = field(default_factory=dict)


SYNTAX_HELP = {
    "vi": (
        "Cú pháp: `@Trợ lý giao @người <nội dung> [từ <thời điểm>] [hạn <thời điểm>]"
        " [hằng ngày|hằng tuần|hằng tháng] [!khẩn|!cao]`\n"
        "Thời điểm: `hôm nay`, `mai`, `thứ 2`…`chủ nhật` (thêm `tuần sau` cho tuần kế tiếp),"
        " `dd/mm`, kèm giờ như `17h` hoặc `dd/mm 9:30`.\n"
        "Ví dụ: `@Trợ lý giao @**Lan** gửi báo giá cho khách hạn mai 17h !cao`,"
        " `@Trợ lý giao @**Lan** gửi báo cáo tuần hạn thứ 2 hằng tuần`"
    ),
    "en": (
        "Syntax: `@Trợ lý giao @person <task> [từ <when>] [hạn <when>]"
        " [hằng ngày|hằng tuần|hằng tháng] [!khẩn|!cao]`\n"
        "When: `hôm nay` (today), `mai` (tomorrow), `thứ 2`…`chủ nhật` (Monday…Sunday),"
        " `tuần sau` after a day for next week, `dd/mm`, with a time like `17h` or `dd/mm 9:30`.\n"
        "Example: `@Trợ lý giao @**Lan** send the quote hạn mai 17h !cao`"
    ),
}

ERROR_MESSAGES = {
    "vi": {
        "missing_assignee": "Bạn chưa @nhắc người nhận việc ngay sau chữ `giao`.",
        "missing_title": "Bạn chưa ghi nội dung việc.",
        "invalid_date": "Không hiểu thời điểm `{value}`.",
        "start_after_due": "Thời điểm bắt đầu phải trước hạn.",
        "due_in_past": "Hạn `{value}` đã qua.",
    },
    "en": {
        "missing_assignee": "Please @-mention who the task is for, right after `giao`.",
        "missing_title": "Please describe the task.",
        "invalid_date": "I don't understand the time `{value}`.",
        "start_after_due": "The start must be before the deadline.",
        "due_in_past": "The deadline `{value}` has already passed.",
    },
}


def render_error(error: CommandError, language: str) -> str:
    """The bot's reply for an error, in the user's language (AT-E0-18)."""
    lang = "en" if language.startswith("en") else "vi"
    message = ERROR_MESSAGES[lang][error.code].format(**error.params)
    return f"{message}\n\n{SYNTAX_HELP[lang]}"


class _InvalidDateError(Exception):
    pass


def _resolve_day(match: re.Match[str] | None, now: datetime) -> tuple[date | None, bool]:
    """Returns the day named in the match and whether it was a weekday."""
    today = now.date()
    if match is None:
        return None, False
    if match.group("today"):
        return today, False
    if match.group("tomorrow"):
        return today + timedelta(days=1), False
    weekday = match.group("weekday")
    if weekday or match.group("sunday"):
        target = WEEKDAY_WORDS[weekday] if weekday else 6
        if match.group("next_week"):
            return today + timedelta(days=7 + target - today.weekday()), False
        return today + timedelta(days=(target - today.weekday()) % 7), True
    dmy = match.group("dmy")
    if dmy:
        parts = [int(p) for p in dmy.split("/")]
        day, month = parts[0], parts[1]
        year = parts[2] if len(parts) == 3 else today.year
        if year < 100:
            year += 2000
        try:
            result = date(year, month, day)
        except ValueError as error:
            raise _InvalidDateError from error
        if len(parts) == 2 and result < today:
            result = result.replace(year=year + 1)
        return result, False
    return None, False


def _resolve(text: str, now: datetime, default_time: time) -> datetime:
    if re.fullmatch(_EXPR, text) is None:
        raise _InvalidDateError
    day, is_weekday = _resolve_day(DAY_RE.search(text), now)
    clock = default_time
    time_match = TIME_RE.search(text)
    if time_match is not None:
        hour = int(time_match.group("hour"))
        minute = int(time_match.group("minute") or 0)
        if hour > 23 or minute > 59:
            raise _InvalidDateError
        clock = time(hour, minute)
    if day is None:
        result = datetime.combine(now.date(), clock, TIMEZONE)
        return result if result > now else result + timedelta(days=1)
    result = datetime.combine(day, clock, TIMEZONE)
    if is_weekday and result <= now:
        result += timedelta(days=7)
    return result


# "hằng tuần", "hàng tuần", "mỗi tuần"... at the end makes the task recur (E3-T05).
_RECURRENCE = re.compile(r"(?:^|\s)(?:hang|moi)\s+(?P<unit>ngay|tuan|thang)$")
_RECURRENCE_UNITS = {
    "ngay": Recurrence.DAILY,
    "tuan": Recurrence.WEEKLY,
    "thang": Recurrence.MONTHLY,
}
_CLAUSE = re.compile(rf"(?:^|\s)(?P<keyword>tu|han|deadline)\s+(?P<when>{_EXPR})\s*$")
# "hạn" followed by something date-like that is not a valid time
# expression.  Not applied to "từ", which is common in task titles.
_LOOSE_DUE = re.compile(r"(?:^|\s)han\s+(?P<when>\d{1,2}/\d{1,2}\S*.*)$")


def parse_assign(content: str, now: datetime) -> AssignCommand | CommandError | None:
    """Parses an assign command, with the bot mention already removed.

    Returns None when the content is not an assign command at all.
    """
    content = unicodedata.normalize("NFC", content).strip()
    folded = fold(content)
    keyword = re.match(r"giao\b", folded)
    if keyword is None:
        return None
    rest = content[keyword.end() :].lstrip()
    mention = _MENTION.match(rest)
    if mention is None:
        return CommandError("missing_assignee")
    assignee = Mention(
        mention.group("name").strip(),
        int(mention.group("id")) if mention.group("id") else None,
    )
    body = rest[mention.end() :].strip()

    priority = TaskPriority.MEDIUM
    recurrence: Recurrence | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    while body:
        folded_body = fold(body)
        last_token = folded_body.split()[-1]
        if last_token in _PRIORITY_TOKENS:
            priority = _PRIORITY_TOKENS[last_token]
            body = body[: folded_body.rfind(last_token)].rstrip()
            continue
        repeat = _RECURRENCE.search(folded_body)
        if repeat is not None and recurrence is None:
            recurrence = _RECURRENCE_UNITS[repeat.group("unit")]
            body = body[: repeat.start()].rstrip()
            continue
        clause = _CLAUSE.search(folded_body)
        if clause is None:
            loose = _LOOSE_DUE.search(folded_body)
            if loose is not None:
                return CommandError("invalid_date", {"value": body[loose.start("when") :]})
            break
        when_text = clause.group("when")
        is_start = clause.group("keyword") == "tu"
        try:
            value = _resolve(when_text, now, DEFAULT_START_TIME if is_start else DEFAULT_DUE_TIME)
        except _InvalidDateError:
            return CommandError("invalid_date", {"value": body[clause.start("when") :]})
        if is_start:
            start_at = value
        else:
            if value <= now:
                return CommandError("due_in_past", {"value": body[clause.start("when") :]})
            due_at = value
        body = body[: clause.start()].rstrip()

    # Also strips a leading ":" or dash after the mention, including an
    # en dash (U+2013).
    title = " ".join(body.split()).strip(" :-\u2013")
    if not title:
        return CommandError("missing_title")
    if start_at is not None and due_at is not None and start_at > due_at:
        return CommandError("start_after_due")
    return AssignCommand(assignee, title, start_at, due_at, priority, recurrence)


_MY_TASKS = re.compile(r"(?:viec cua toi|viec toi)(?:\s+(?:trang\s+)?(?P<page>\d+))?\s*[.!?]?")


def parse_my_tasks(content: str) -> int | None:
    """The requested page of "việc của tôi [trang] [N]", or None."""
    match = _MY_TASKS.fullmatch(fold(unicodedata.normalize("NFC", content).strip()))
    if match is None:
        return None
    return max(1, int(match.group("page") or 1))


_DONE = re.compile(r"(?:da\s+)?xong(?:\s+roi)?|done")


_HELP = re.compile(r"(?:tro\s+)?giup(?:\s+(?:voi|minh|toi))?|huong\s+dan|help")


def is_help_message(content: str) -> bool:
    """Whether the message asks the bot how to use it ("trợ giúp")."""
    return _HELP.fullmatch(fold(content.strip()).strip(" .!?")) is not None


def is_done_message(content: str) -> bool:
    """Whether a message in a task topic says the task is done ("xong")."""
    return _DONE.fullmatch(fold(content.strip()).strip(" .!")) is not None


def strip_bot_mention(content: str, bot_name: str, bot_user_id: int) -> str | None:
    """Removes a leading mention of the bot; None if it doesn't start with one."""
    match = _MENTION.match(content.strip())
    if match is None:
        return None
    mentioned_id = match.group("id")
    if mentioned_id is not None:
        if int(mentioned_id) != bot_user_id:
            return None
    elif fold(match.group("name").strip()) != fold(bot_name):
        return None
    return content.strip()[match.end() :].strip()
