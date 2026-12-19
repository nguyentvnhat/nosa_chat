import type {CSSProperties} from "react";
import {useEffect, useState} from "react";

import {Avatar} from "./Avatar.tsx";
import {show_feedback} from "./feedback.ts";
import {useAppState} from "./hooks.ts";
import {Icon} from "./Icon.tsx";
import type {IconName} from "./Icon.tsx";
import {t} from "./i18n.ts";
import {StatusPill} from "./TaskBadges.tsx";
import {task_error_message} from "./task_labels.ts";
import type {Column, Task, WeeklyReport as Report} from "./tasks.ts";
import * as tasks from "./tasks.ts";

// "14/12 – 20/12" for the week starting on `week_start` (YYYY-MM-DD).
function week_range(week_start: string): string {
    const [year = 1970, month = 1, day = 1] = week_start.split("-").map(Number);
    const start = new Date(Date.UTC(year, month - 1, day));
    const end = new Date(start.getTime() + 6 * 24 * 3600 * 1000);
    const format = (date: Date): string =>
        `${date.getUTCDate()}/${date.getUTCMonth() + 1}`;
    return `${format(start)} – ${format(end)}`;
}

function idle_days(last_activity_at: string, now: Date): number {
    return Math.floor(
        (now.getTime() - new Date(last_activity_at).getTime()) /
            (24 * 3600 * 1000),
    );
}

function StatCard({
    tone,
    icon,
    label,
    value,
    note,
}: {
    tone: "done" | "late" | "next" | "stale";
    icon: IconName;
    label: string;
    value: number;
    note: string;
}) {
    return (
        <div className={`moi-week-stat ${tone}`}>
            <span className="moi-week-stat-head">
                {label}
                <span className="moi-week-stat-icon">
                    <Icon name={icon} size={16} />
                </span>
            </span>
            <strong className="moi-week-stat-value">{value}</strong>
            <span className="moi-week-stat-note">{note}</span>
        </div>
    );
}

function ThresholdInput({
    threshold,
    on_saved,
}: {
    threshold: number;
    on_saved: () => void;
}) {
    const [value, setValue] = useState(String(threshold));
    const [error, setError] = useState<string>();
    useEffect(() => {
        setValue(String(threshold));
    }, [threshold]);

    function save(): void {
        const number = Number(value);
        if (number === threshold) {
            return;
        }
        if (!Number.isInteger(number) || number < 1 || number > 1000) {
            setError(t("week_threshold_invalid"));
            return;
        }
        setError(undefined);
        void (async () => {
            try {
                await tasks.set_overload_threshold(number);
                on_saved();
            } catch (save_error) {
                setError(task_error_message(save_error, "week_threshold_failed"));
            }
        })();
    }

    return (
        <span className="moi-week-threshold">
            <label htmlFor="moi-week-threshold">{t("week_threshold")}</label>
            <input
                id="moi-week-threshold"
                type="number"
                inputMode="numeric"
                min={1}
                max={1000}
                value={value}
                aria-invalid={error !== undefined}
                aria-describedby={
                    error === undefined ? undefined : "moi-week-threshold-error"
                }
                onChange={(event) => {
                    setValue(event.target.value);
                }}
                onBlur={save}
                onKeyDown={(event) => {
                    if (event.key === "Enter") {
                        save();
                    }
                }}
            />
            {error !== undefined && (
                <span
                    id="moi-week-threshold-error"
                    className="moi-week-threshold-error"
                    role="alert"
                >
                    {error}
                </span>
            )}
        </span>
    );
}

// The "Tuần này" view of a board, for moderators and above: what got
// done, what is late or coming, the tasks nobody has touched for a
// week, and who has too many open tasks.
export function WeeklyReport({
    board_id,
    columns,
    board_tasks,
    task_href,
}: {
    board_id: number;
    columns: Column[];
    // The board's tasks, so that the report follows their changes.
    board_tasks: Task[];
    task_href: (task: Task) => string;
}) {
    const state = useAppState();
    const [report, setReport] = useState<Report | "loading" | "failed">(
        "loading",
    );
    const [reload, setReload] = useState(0);
    const [sending, setSending] = useState(false);
    const [send_error, setSendError] = useState<string>();
    const now = new Date();
    const tasks_key = board_tasks
        .map((task) => `${task.id}:${task.version}`)
        .join(",");

    useEffect(() => {
        let current = true;
        void (async () => {
            try {
                const loaded = await tasks.get_weekly_report(board_id);
                if (current) {
                    setReport(loaded);
                }
            } catch {
                if (current) {
                    setReport("failed");
                }
            }
        })();
        return () => {
            current = false;
        };
    }, [board_id, tasks_key, reload]);

    if (report === "loading") {
        return <div className="moi-empty">{t("loading")}</div>;
    }
    if (report === "failed") {
        return <div className="moi-empty">{t("load_error")}</div>;
    }

    function send(): void {
        setSending(true);
        setSendError(undefined);
        void (async () => {
            try {
                await tasks.send_weekly_report(board_id);
                show_feedback({
                    title: t("week_sent_title"),
                    text: t("week_sent_text"),
                });
            } catch (error) {
                setSendError(task_error_message(error, "week_send_failed"));
            } finally {
                setSending(false);
            }
        })();
    }

    const name = (user_id: number | null): string =>
        user_id === null
            ? t("task_unassigned")
            : (state.users.get(user_id)?.full_name ?? "");
    const person = (user_id: number | null, size: "xs" | "sm") => {
        const user = user_id === null ? undefined : state.users.get(user_id);
        return user === undefined ? (
            <span className={`moi-week-nobody ${size}`} aria-hidden="true" />
        ) : (
            <Avatar
                user_id={user.user_id}
                name={user.full_name}
                url={user.avatar_url}
                size={size}
            />
        );
    };
    const threshold = report.overload_threshold;
    const overloaded = report.load.filter(
        (load) => load.assignee_zulip_id !== null && load.open > threshold,
    );
    const bar_max = Math.max(threshold, ...report.load.map((load) => load.open), 1);
    const change = report.done.length - report.done_week_before;
    const oldest_stale = report.stale[0];

    return (
        <div className="moi-week">
            <div className="moi-week-bar">
                <span className="moi-week-range">
                    {t("week_range", {range: week_range(report.week_start)})}
                </span>
                <button
                    type="button"
                    className="moi-compose-notice-button primary moi-week-send"
                    disabled={sending}
                    onClick={send}
                >
                    <Icon name="send" size={16} />
                    {sending ? t("week_sending") : t("week_send")}
                </button>
            </div>
            {send_error !== undefined && (
                <p className="moi-compose-error" role="alert">
                    {send_error}
                </p>
            )}

            <div className="moi-week-stats">
                <StatCard
                    tone="done"
                    icon="check"
                    label={t("week_done")}
                    value={report.done.length}
                    note={
                        change === 0
                            ? t("week_same_as_before", {
                                  count: report.done_week_before,
                              })
                            : t(change > 0 ? "week_more_than_before" : "week_less_than_before", {
                                  change: Math.abs(change),
                                  count: report.done_week_before,
                              })
                    }
                />
                <StatCard
                    tone="late"
                    icon="flag"
                    label={t("week_overdue")}
                    value={report.overdue.length}
                    note={t("week_overdue_note")}
                />
                <StatCard
                    tone="next"
                    icon="calendar"
                    label={t("week_next")}
                    value={report.due_next_week.length}
                    note={t("week_next_note")}
                />
                <StatCard
                    tone="stale"
                    icon="clock"
                    label={t("week_stale")}
                    value={report.stale.length}
                    note={
                        oldest_stale === undefined
                            ? t("week_stale_note")
                            : t("week_stale_oldest", {
                                  count: idle_days(oldest_stale.last_activity_at, now),
                              })
                    }
                />
            </div>

            <div className="moi-week-grid">
                <section className="moi-week-card" aria-labelledby="moi-week-stale">
                    <h3 id="moi-week-stale" className="moi-week-card-head">
                        {t("week_stale_heading")}
                        <span className="moi-week-count stale">
                            {report.stale.length}
                        </span>
                    </h3>
                    {report.stale.length === 0 ? (
                        <p className="moi-week-none">{t("week_stale_none")}</p>
                    ) : (
                        <ol className="moi-week-stale">
                            {report.stale.map(({task, last_activity_at}) => {
                                const column = columns.find(
                                    (column) => column.id === task.column_id,
                                );
                                const days = idle_days(last_activity_at, now);
                                return (
                                    <li key={task.id}>
                                        <a href={task_href(task)}>
                                            <span className="moi-week-task">
                                                <span className="moi-task-code">
                                                    #{task.number}
                                                </span>
                                                {task.title}
                                            </span>
                                            <span className="moi-week-person">
                                                {person(task.assignee_zulip_id, "xs")}
                                                {name(task.assignee_zulip_id)}
                                            </span>
                                            {column !== undefined && (
                                                <StatusPill status={column} />
                                            )}
                                            <span
                                                className={`moi-week-idle${days >= 14 ? " long" : ""}`}
                                            >
                                                {t("week_idle_days", {count: days})}
                                            </span>
                                        </a>
                                    </li>
                                );
                            })}
                        </ol>
                    )}
                </section>

                <section className="moi-week-card" aria-labelledby="moi-week-load">
                    <div className="moi-week-card-head">
                        <h3 id="moi-week-load">{t("week_load_heading")}</h3>
                        <ThresholdInput
                            threshold={threshold}
                            on_saved={() => {
                                setReload((count) => count + 1);
                            }}
                        />
                    </div>
                    {overloaded.map((load) => (
                        <p key={load.assignee_zulip_id} className="moi-week-alert">
                            <Icon name="info" size={18} />
                            <span>
                                <strong>
                                    {t("week_overloaded", {
                                        name: name(load.assignee_zulip_id),
                                    })}
                                </strong>{" "}
                                {t("week_overloaded_note", {
                                    open: load.open,
                                    threshold,
                                    extra: load.open - threshold,
                                })}
                            </span>
                        </p>
                    ))}
                    {report.load.length === 0 ? (
                        <p className="moi-week-none">{t("week_load_none")}</p>
                    ) : (
                        <ul className="moi-week-load">
                            {report.load.map((load) => {
                                const over =
                                    load.assignee_zulip_id !== null &&
                                    load.open > threshold;
                                const width = (count: number): CSSProperties => ({
                                    width: `${(count / bar_max) * 100}%`,
                                });
                                return (
                                    <li
                                        key={load.assignee_zulip_id ?? "nobody"}
                                        className={over ? "over" : ""}
                                    >
                                        <span className="moi-week-person">
                                            {person(load.assignee_zulip_id, "sm")}
                                            {name(load.assignee_zulip_id)}
                                        </span>
                                        <span className="moi-week-load-count">
                                            {over
                                                ? t("week_load_over", {count: load.open})
                                                : load.open}
                                        </span>
                                        <span
                                            className="moi-week-load-bar"
                                            role="img"
                                            aria-label={t("week_load_label", {
                                                overdue: load.overdue,
                                                started: load.started,
                                                not_started: load.not_started,
                                            })}
                                        >
                                            <span className="late" style={width(load.overdue)} />
                                            <span className="started" style={width(load.started)} />
                                            <span
                                                className="not-started"
                                                style={width(load.not_started)}
                                            />
                                            <span
                                                className="moi-week-load-limit limit"
                                                style={{left: `${(threshold / bar_max) * 100}%`}}
                                            />
                                        </span>
                                    </li>
                                );
                            })}
                        </ul>
                    )}
                    <p className="moi-week-legend" aria-hidden="true">
                        <span className="late">{t("week_legend_overdue")}</span>
                        <span className="started">{t("week_legend_started")}</span>
                        <span className="not-started">
                            {t("week_legend_not_started")}
                        </span>
                        <span className="limit">{t("week_legend_threshold")}</span>
                    </p>
                </section>
            </div>

            {report.overdue.length > 0 && (
                <section className="moi-week-card moi-week-late" aria-labelledby="moi-week-late">
                    <h3 id="moi-week-late" className="moi-week-card-head">
                        {t("week_overdue")}
                        <span className="moi-week-count late">
                            {report.overdue.length}
                        </span>
                    </h3>
                    <ul>
                        {report.overdue.map((task) => (
                            <li key={task.id}>
                                <a href={task_href(task)}>
                                    <span className="moi-task-code">#{task.number}</span>
                                    {task.title}
                                    {task.due_at !== null && (
                                        <strong>
                                            {t("task_overdue_days", {
                                                count: -tasks.days_until_due(task.due_at, now),
                                            })}
                                        </strong>
                                    )}
                                </a>
                            </li>
                        ))}
                    </ul>
                </section>
            )}
        </div>
    );
}
