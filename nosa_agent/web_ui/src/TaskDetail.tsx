import {useEffect, useState} from "react";

import type {
    Board,
    Column,
    HistoryEntry,
    Person,
    Priority,
    Task,
    TaskChanges,
} from "./api";
import {
    ApiError,
    PRIORITIES,
    assign_task,
    complete_task,
    get_history,
    get_task,
    move_task,
    render_markdown,
    reopen_task,
    update_task,
} from "./api";
import {
    FIELD_LABELS,
    format_date_time,
    from_input_value,
    PRIORITY_LABELS,
    to_input_value,
    with_emoji,
} from "./format";
import {Comments} from "./Comments";
import {MarkdownEditor} from "./MarkdownEditor";
import {Avatar} from "./ui";

type Props = {
    task_id: number;
    board: Board | null;
    columns: Column[];
    members: number[];
    people: Map<number, Person>;
    // Bumped when a realtime event says this task changed.
    revision: number;
    // Bumped when a message arrives in this task's topic.
    comment_revision: number;
    on_close: () => void;
    on_saved: (task: Task) => void;
};

// Zulip's encodeHashComponent in web/src/internal_url.ts.
const HASH_REPLACEMENTS = new Map([
    ["%", "."],
    ["!", ".21"],
    ["'", ".27"],
    ["(", ".28"],
    [")", ".29"],
    ["*", ".2A"],
    [".", ".2E"],
]);

function encode_hash_component(text: string): string {
    return encodeURIComponent(text).replaceAll(/[%!'()*.]/g, (matched) =>
        HASH_REPLACEMENTS.get(matched)!,
    );
}

export function topic_url(task: Task): string {
    return `/#narrow/channel/${task.home_stream_id}/topic/${encode_hash_component(task.topic_name)}`;
}

function describe(
    entry: HistoryEntry,
    people: Map<number, Person>,
    columns: Column[],
): string {
    if (entry.kind === "created") {
        return "đã tạo việc";
    }
    const field = FIELD_LABELS[entry.field ?? ""] ?? entry.field ?? "";
    const shown = (value: unknown): string => {
        if (value === null || value === "") return "trống";
        if (entry.field === "assignee_zulip_id")
            return people.get(Number(value))?.full_name ?? `#${String(value)}`;
        if (entry.field === "column_id")
            return columns.find((c) => c.id === value)?.name ?? String(value);
        if (entry.field === "priority")
            return PRIORITY_LABELS[value as Priority] ?? String(value);
        if (entry.field === "status")
            return value === "done" ? "xong" : "đang làm";
        if (typeof value === "string" && /^\d{4}-\d\d-\d\dT/.test(value))
            return format_date_time(value);
        return String(value);
    };
    if (entry.field === "description") {
        return "đã sửa mô tả";
    }
    return `đã đổi ${field}: ${shown(entry.old_value)} → ${shown(entry.new_value)}`;
}

export function TaskDetail({
    task_id,
    board,
    columns,
    members,
    people,
    revision,
    comment_revision,
    on_close,
    on_saved,
}: Props) {
    const [task, set_task] = useState<Task | null>(null);
    const [history, set_history] = useState<HistoryEntry[]>([]);
    const [missing, set_missing] = useState(false);
    const [notice, set_notice] = useState("");
    const [title, set_title] = useState("");
    const [description, set_description] = useState("");
    const [editing_description, set_editing_description] = useState(false);
    const [rendered, set_rendered] = useState("");
    const [start, set_start] = useState("");
    const [due, set_due] = useState("");

    async function load(): Promise<void> {
        try {
            const fresh = await get_task(task_id);
            set_task(fresh);
            set_title(fresh.title);
            set_description(fresh.description);
            set_start(to_input_value(fresh.start_at));
            set_due(to_input_value(fresh.due_at));
            set_history(await get_history(task_id));
            set_missing(false);
        } catch (error) {
            if (error instanceof ApiError && error.status === 404) {
                set_missing(true);
            } else {
                throw error;
            }
        }
    }

    useEffect(() => {
        set_task(null);
        set_editing_description(false);
        set_notice("");
        void load();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [task_id, revision]);

    useEffect(() => {
        if (task === null || task.description.trim() === "") {
            set_rendered("");
            return;
        }
        let cancelled = false;
        render_markdown(task.description).then(
            (html) => {
                if (!cancelled) set_rendered(html);
            },
            () => {
                if (!cancelled) set_rendered("");
            },
        );
        return () => {
            cancelled = true;
        };
    }, [task?.description]);

    useEffect(() => {
        function on_key(event: KeyboardEvent): void {
            if (event.key === "Escape") on_close();
        }
        window.addEventListener("keydown", on_key);
        return () => {
            window.removeEventListener("keydown", on_key);
        };
    }, [on_close]);

    async function save(
        action: (current: Task) => Promise<Task>,
    ): Promise<void> {
        if (task === null) return;
        try {
            const saved = await action(task);
            set_notice("");
            set_task(saved);
            on_saved(saved);
            set_history(await get_history(saved.id));
        } catch (error) {
            if (
                error instanceof ApiError &&
                error.code === "VERSION_CONFLICT"
            ) {
                // AT-E2-22: never overwrite someone else's change.
                await load();
                set_notice(
                    "Việc vừa được người khác sửa. Đã tải bản mới nhất, hãy sửa lại nếu cần.",
                );
            } else if (error instanceof ApiError) {
                set_notice(error.msg_vi());
            } else {
                throw error;
            }
        }
    }

    function change(changes: TaskChanges): void {
        void save(async (current) => update_task(current, changes));
    }

    if (missing) {
        return (
            <aside className="task-detail" aria-label="Chi tiết việc">
                <button
                    type="button"
                    className="close"
                    onClick={on_close}
                    aria-label="Đóng"
                >
                    ×
                </button>
                <p className="empty">
                    Không tìm thấy việc này, hoặc bạn không còn quyền xem.
                </p>
            </aside>
        );
    }
    if (task === null) {
        return (
            <aside className="task-detail" aria-label="Chi tiết việc">
                <p className="loading">Đang tải…</p>
            </aside>
        );
    }

    const read_only = board?.archived ?? false;
    const dates_invalid = start !== "" && due !== "" && start > due;
    const assignee_options = [
        ...new Set([
            ...members,
            ...(task.assignee_zulip_id === null
                ? []
                : [task.assignee_zulip_id]),
        ]),
    ]
        .map((id) => people.get(id))
        .filter((person): person is Person => person !== undefined)
        .sort((a, b) => a.full_name.localeCompare(b.full_name, "vi"));

    return (
        <aside className="task-detail" aria-label="Chi tiết việc">
            <div className="detail-header">
                <span className="task-number">#{task.number}</span>
                <a className="chat-link" href={topic_url(task)} target="_top">
                    Trao đổi trong chat
                </a>
                <button
                    type="button"
                    className="close"
                    onClick={on_close}
                    aria-label="Đóng"
                >
                    ×
                </button>
            </div>
            {notice && (
                <p className="notice" role="alert">
                    {notice}
                </p>
            )}
            {read_only && (
                <p className="notice">
                    Nhóm này đã lưu trữ nên việc chỉ xem được.
                </p>
            )}
            <label className="visually-hidden" htmlFor="task-title">
                Tiêu đề
            </label>
            <textarea
                id="task-title"
                className="title-input"
                value={title}
                rows={1}
                disabled={read_only}
                onChange={(event) => {
                    set_title(event.target.value);
                }}
                onKeyDown={(event) => {
                    if (event.key === "Enter") {
                        event.preventDefault();
                        event.currentTarget.blur();
                    }
                }}
                onBlur={() => {
                    if (title.trim() !== "" && title.trim() !== task.title)
                        change({title: title.trim()});
                    else set_title(task.title);
                }}
            />

            {!read_only && (
                <div className="status-actions">
                    {task.status === "done" ? (
                        <>
                            <span className="done-label">
                                <span aria-hidden="true">✓</span> Đã xong
                            </span>
                            <button
                                type="button"
                                onClick={() => {
                                    void save(reopen_task);
                                }}
                            >
                                Mở lại
                            </button>
                        </>
                    ) : (
                        <button
                            type="button"
                            className="primary"
                            onClick={() => {
                                void save(complete_task);
                            }}
                        >
                            <span aria-hidden="true">✓</span> Hoàn thành
                        </button>
                    )}
                </div>
            )}

            <dl className="fields">
                <dt>
                    <label htmlFor="task-column">Cột</label>
                </dt>
                <dd>
                    <select
                        id="task-column"
                        value={task.column_id}
                        disabled={read_only}
                        onChange={(event) => {
                            void save(async (current) =>
                                move_task(
                                    current,
                                    Number(event.target.value),
                                    1e9,
                                ),
                            );
                        }}
                    >
                        {columns.map((column) => (
                            <option key={column.id} value={column.id}>
                                {column.name}
                            </option>
                        ))}
                    </select>
                </dd>
                <dt>
                    <label htmlFor="task-assignee">Phụ trách</label>
                </dt>
                <dd className="assignee-field">
                    <Avatar
                        person={
                            task.assignee_zulip_id === null
                                ? undefined
                                : people.get(task.assignee_zulip_id)
                        }
                        size={24}
                    />
                    <select
                        id="task-assignee"
                        value={task.assignee_zulip_id ?? ""}
                        disabled={read_only}
                        onChange={(event) => {
                            const value = event.target.value;
                            void save(async (current) =>
                                assign_task(
                                    current,
                                    value === "" ? null : Number(value),
                                ),
                            );
                        }}
                    >
                        <option value="">Chưa giao</option>
                        {assignee_options.map((person) => (
                            <option key={person.user_id} value={person.user_id}>
                                {person.full_name}
                            </option>
                        ))}
                    </select>
                </dd>
                <dt>
                    <label htmlFor="task-priority">Ưu tiên</label>
                </dt>
                <dd>
                    <select
                        id="task-priority"
                        value={task.priority}
                        disabled={read_only}
                        onChange={(event) => {
                            change({priority: event.target.value as Priority});
                        }}
                    >
                        {PRIORITIES.map((priority) => (
                            <option key={priority} value={priority}>
                                {PRIORITY_LABELS[priority]}
                            </option>
                        ))}
                    </select>
                </dd>
                <dt>
                    <label htmlFor="task-start">Bắt đầu</label>
                </dt>
                <dd>
                    <input
                        id="task-start"
                        type="datetime-local"
                        value={start}
                        disabled={read_only}
                        aria-invalid={dates_invalid}
                        onChange={(event) => {
                            set_start(event.target.value);
                        }}
                        onBlur={() => {
                            if (
                                !dates_invalid &&
                                start !== to_input_value(task.start_at)
                            ) {
                                change({start_at: from_input_value(start)});
                            }
                        }}
                    />
                </dd>
                <dt>
                    <label htmlFor="task-due">Hạn</label>
                </dt>
                <dd>
                    <input
                        id="task-due"
                        type="datetime-local"
                        value={due}
                        disabled={read_only}
                        aria-invalid={dates_invalid}
                        aria-describedby={
                            dates_invalid ? "dates-error" : undefined
                        }
                        onChange={(event) => {
                            set_due(event.target.value);
                        }}
                        onBlur={() => {
                            if (
                                !dates_invalid &&
                                due !== to_input_value(task.due_at)
                            ) {
                                change({due_at: from_input_value(due)});
                            }
                        }}
                    />
                    {dates_invalid && (
                        // AT-E2-23
                        <p
                            id="dates-error"
                            className="field-error"
                            role="alert"
                        >
                            Ngày bắt đầu phải trước hạn.
                        </p>
                    )}
                </dd>
            </dl>

            <section className="description">
                <h3>Mô tả</h3>
                {editing_description ? (
                    <>
                        <MarkdownEditor
                            id={`description-${task.id}`}
                            label="Mô tả"
                            value={description}
                            on_change={set_description}
                            rows={8}
                            auto_focus
                            placeholder="Viết mô tả: mục tiêu, các bước, link tài liệu…"
                        />
                        <div className="actions">
                            <button
                                type="button"
                                className="primary"
                                onClick={() => {
                                    set_editing_description(false);
                                    if (description !== task.description)
                                        change({description});
                                }}
                            >
                                Lưu
                            </button>
                            <button
                                type="button"
                                onClick={() => {
                                    set_description(task.description);
                                    set_editing_description(false);
                                }}
                            >
                                Hủy
                            </button>
                        </div>
                    </>
                ) : (
                    <>
                        {task.description.trim() === "" ? (
                            <p className="placeholder">Chưa có mô tả.</p>
                        ) : rendered ? (
                            // Rendered and sanitized by Zulip's Markdown processor.
                            <div
                                className="rendered-markdown"
                                dangerouslySetInnerHTML={{
                                    __html: with_emoji(rendered),
                                }}
                            />
                        ) : (
                            <p className="plain-description">
                                {task.description}
                            </p>
                        )}
                        {!read_only && (
                            <button
                                type="button"
                                onClick={() => {
                                    set_editing_description(true);
                                }}
                            >
                                Sửa mô tả
                            </button>
                        )}
                    </>
                )}
            </section>

            <Comments
                task={task}
                people={people}
                read_only={read_only}
                revision={comment_revision}
            />

            <section className="history">
                <h3>Lịch sử</h3>
                <ol>
                    {[...history].reverse().map((entry) => (
                        <li key={entry.id}>
                            <Avatar
                                person={people.get(entry.actor_zulip_id)}
                                size={20}
                            />
                            <div>
                                <strong>
                                    {people.get(entry.actor_zulip_id)
                                        ?.full_name ?? "Ai đó"}
                                </strong>{" "}
                                {describe(entry, people, columns)}
                                <time dateTime={entry.created_at}>
                                    {format_date_time(entry.created_at)}
                                </time>
                            </div>
                        </li>
                    ))}
                </ol>
            </section>
        </aside>
    );
}
