"""The weekly report on a board, for moderators and above.

Business owners do not open the board every day; they read this each
Monday.  It lists, from rules alone and without AI:

- the tasks done this week, against the week before,
- the open tasks overdue, and those due next week,
- stale tasks: open, and neither moved to another column nor discussed
  in their topic for more than a week, which are the tasks forgotten,
- each person's open tasks, warning about those over the organization's
  overload threshold, so the owner sees whose work to share out.

Weeks start on Monday in Vietnam's time zone.  "Gửi vào nhóm" posts the
report in the channel's "Tóm tắt hằng ngày" topic, beside the daily
summaries.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import Connection, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nosa_agent import messages
from nosa_agent.commands import TIMEZONE
from nosa_agent.daily_summary import topic_url
from nosa_agent.domain import BoardWeek, OpenTask, TaskSnapshot
from nosa_agent.store.models import AgentSetting, StatusKind

STALE_AFTER = timedelta(days=7)
OVERLOAD_THRESHOLD_KEY = "weekly_report.overload_threshold"
DEFAULT_OVERLOAD_THRESHOLD = 10
MAX_OVERLOAD_THRESHOLD = 1000
MAX_LISTED_TASKS = 10
# Columns whose tasks someone has started.
STARTED_KINDS = (StatusKind.DOING.value, StatusKind.REVIEW.value)


def week_start(now: datetime) -> datetime:
    """Monday 00:00 of `now`'s week, in Vietnam's time zone."""
    today = now.astimezone(TIMEZONE).date()
    return datetime.combine(today - timedelta(days=today.weekday()), time(0), TIMEZONE)


def overload_threshold(connection: Connection) -> int:
    value = connection.execute(
        select(AgentSetting.value).where(AgentSetting.key == OVERLOAD_THRESHOLD_KEY)
    ).scalar_one_or_none()
    return DEFAULT_OVERLOAD_THRESHOLD if value is None else int(value)


def set_overload_threshold(connection: Connection, value: int, updated_by: int) -> None:
    statement = pg_insert(AgentSetting).values(
        key=OVERLOAD_THRESHOLD_KEY, value=value, updated_by=updated_by
    )
    connection.execute(
        statement.on_conflict_do_update(
            index_elements=[AgentSetting.key],
            set_={
                "value": statement.excluded.value,
                "updated_by": updated_by,
                "updated_at": "now()",
            },
        )
    )


@dataclass(frozen=True)
class StaleTask:
    task: TaskSnapshot
    kind: str
    last_activity_at: datetime


@dataclass(frozen=True)
class PersonLoad:
    """One person's open tasks; each task counts in one group only."""

    # None for the tasks nobody is assigned.
    assignee_zulip_id: int | None
    overdue: int
    started: int
    not_started: int

    @property
    def open(self) -> int:
        return self.overdue + self.started + self.not_started


@dataclass(frozen=True)
class WeeklyReport:
    week_start: date
    done: list[TaskSnapshot]
    done_week_before: int
    # Oldest deadline first.
    overdue: list[TaskSnapshot]
    # Due Monday to Sunday next week, earliest first.
    due_next_week: list[TaskSnapshot]
    # Untouched the longest first.
    stale: list[StaleTask]
    # Most open tasks first, the unassigned tasks last.
    load: list[PersonLoad]
    overload_threshold: int

    def overloaded(self) -> list[PersonLoad]:
        return [
            person
            for person in self.load
            if person.assignee_zulip_id is not None and person.open > self.overload_threshold
        ]


def is_overdue(task: TaskSnapshot, now: datetime) -> bool:
    return task.due_at is not None and task.due_at < now


def build_report(week: BoardWeek, now: datetime, threshold: int) -> WeeklyReport:
    start = week_start(now)
    next_week, week_after = start + timedelta(weeks=1), start + timedelta(weeks=2)
    tasks = [item.task for item in week.open]
    overdue = sorted(
        (task for task in tasks if is_overdue(task, now)),
        key=lambda task: (task.due_at, task.number),
    )
    due_next_week = sorted(
        (
            task
            for task in tasks
            if task.due_at is not None and next_week <= task.due_at < week_after
        ),
        key=lambda task: (task.due_at, task.number),
    )
    stale = sorted(
        (
            StaleTask(item.task, item.kind, item.last_activity_at)
            for item in week.open
            if now - item.last_activity_at > STALE_AFTER
        ),
        key=lambda item: (item.last_activity_at, item.task.number),
    )
    return WeeklyReport(
        week_start=start.date(),
        done=week.done,
        done_week_before=week.done_week_before,
        overdue=overdue,
        due_next_week=due_next_week,
        stale=stale,
        load=_load(week.open, now),
        overload_threshold=threshold,
    )


def _load(open_tasks: list[OpenTask], now: datetime) -> list[PersonLoad]:
    counts: dict[int | None, list[int]] = {}
    for item in open_tasks:
        person = counts.setdefault(item.task.assignee_zulip_id, [0, 0, 0])
        if is_overdue(item.task, now):
            person[0] += 1
        elif item.kind in STARTED_KINDS:
            person[1] += 1
        else:
            person[2] += 1
    load = [PersonLoad(assignee, *numbers) for assignee, numbers in counts.items()]
    return sorted(
        load,
        key=lambda person: (
            person.assignee_zulip_id is None,
            -person.open,
            person.assignee_zulip_id,
        ),
    )


def render(
    language: str,
    report: WeeklyReport,
    now: datetime,
    stream_id: int,
    stream_name: str,
    names: dict[int, str],
) -> str:
    """The report as a chat message, posted in the board's channel."""
    first = report.week_start
    parts = [
        messages.text(
            language,
            "week_header",
            start=first.strftime("%d/%m"),
            end=(first + timedelta(days=6)).strftime("%d/%m/%Y"),
        )
        + "\n> "
        + messages.text(
            language,
            "week_counts",
            done=len(report.done),
            before=report.done_week_before,
            overdue=len(report.overdue),
            next_week=len(report.due_next_week),
            stale=len(report.stale),
        )
    ]

    def person(user_id: int | None) -> str:
        if user_id is None:
            return messages.text(language, "summary_unassigned")
        return f"@_**{names.get(user_id, '')}|{user_id}**"

    def link(task: TaskSnapshot) -> str:
        return f"[{task.topic_name}]({topic_url(stream_id, stream_name, task.topic_name)})"

    def section(key: str, lines: list[str]) -> None:
        if lines:
            shown = lines[:MAX_LISTED_TASKS]
            if len(lines) > MAX_LISTED_TASKS:
                shown.append(f"… (+{len(lines) - MAX_LISTED_TASKS})")
            parts.append(
                "\n".join(
                    [messages.text(language, key, count=len(lines))]
                    + [f"- {line}" for line in shown]
                )
            )

    overloaded = report.overloaded()
    section(
        "week_overloaded",
        [
            messages.text(
                language,
                "week_overloaded_line",
                person=person(load.assignee_zulip_id),
                open=load.open,
                threshold=report.overload_threshold,
            )
            for load in overloaded
        ],
    )
    section(
        "week_stale",
        [
            f"{link(item.task)} · 👤 {person(item.task.assignee_zulip_id)} · "
            + messages.text(language, "week_idle", days=(now - item.last_activity_at).days)
            for item in report.stale
        ],
    )
    section(
        "week_overdue",
        [
            f"{link(task)} · 👤 {person(task.assignee_zulip_id)} · "
            + messages.text(
                language,
                "summary_late",
                days=(
                    now.astimezone(TIMEZONE).date() - task.due_at.astimezone(TIMEZONE).date()
                ).days,
            )
            for task in report.overdue
            if task.due_at is not None
        ],
    )
    section(
        "week_next",
        [
            f"{link(task)} · 👤 {person(task.assignee_zulip_id)} · "
            + messages.text(
                language, "summary_due", value=task.due_at.astimezone(TIMEZONE).strftime("%d/%m")
            )
            for task in report.due_next_week
            if task.due_at is not None
        ],
    )
    load_lines = [
        f"{person(load.assignee_zulip_id)}: **{load.open}**"
        + (
            f" ({messages.text(language, 'week_load_overdue', count=load.overdue)})"
            if load.overdue
            else ""
        )
        for load in report.load
    ]
    if load_lines:
        title = messages.text(language, "week_load", threshold=report.overload_threshold)
        parts.append(
            f"```spoiler {title}\n" + "\n".join(f"- {line}" for line in load_lines) + "\n```"
        )
    return "\n\n".join(parts)
