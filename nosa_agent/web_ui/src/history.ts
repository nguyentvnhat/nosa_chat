import type {Column, HistoryEntry, Me, Person, Priority, Recurrence, Task} from "./api";
import {FIELD_LABELS, format_date_time, PRIORITY_LABELS, RECURRENCE_LABELS} from "./format";

/** One action by one person: the task_events rows of one change. */
export type HistoryGroup = {
    key: number;
    actor_zulip_id: number;
    created_at: string;
    entries: HistoryEntry[];
};

/** Groups rows written in the same transaction, which share actor and time. */
export function group_history(history: HistoryEntry[]): HistoryGroup[] {
    const groups: HistoryGroup[] = [];
    for (const entry of history) {
        const last = groups.at(-1);
        if (
            last !== undefined &&
            last.actor_zulip_id === entry.actor_zulip_id &&
            last.created_at === entry.created_at
        ) {
            last.entries.push(entry);
        } else {
            groups.push({
                key: entry.id,
                actor_zulip_id: entry.actor_zulip_id,
                created_at: entry.created_at,
                entries: [entry],
            });
        }
    }
    return groups;
}

function shown(
    field: string,
    value: unknown,
    people: Map<number, Person>,
    columns: Column[],
): string {
    if (value === null || value === "") return "trống";
    if (field === "assignee_zulip_id")
        return people.get(Number(value))?.full_name ?? `#${String(value)}`;
    if (field === "column_id")
        return columns.find((c) => c.id === value)?.name ?? `cột #${String(value)}`;
    if (field === "priority") return PRIORITY_LABELS[value as Priority] ?? String(value);
    if (field === "recurrence_rule") return RECURRENCE_LABELS[value as Recurrence] ?? String(value);
    if (field === "status") return value === "done" ? "xong" : "đang làm";
    if (typeof value === "string" && /^\d{4}-\d\d-\d\dT/.test(value))
        return format_date_time(value);
    return String(value);
}

// Follow from a column change, so they need no sentence of their own.
const IMPLIED_BY_COLUMN = new Set(["position", "status", "done_at"]);

/** What a person did, as sentences to follow their name. */
export function describe_group(
    group: HistoryGroup,
    people: Map<number, Person>,
    columns: Column[],
): string[] {
    const fields = new Map(group.entries.map((entry) => [entry.field, entry]));
    if (group.entries.some((entry) => entry.kind === "created")) {
        return ["đã tạo việc"];
    }
    const sentences: string[] = [];
    const column = fields.get("column_id");
    if (column !== undefined) {
        const from = shown("column_id", column.old_value, people, columns);
        const to = shown("column_id", column.new_value, people, columns);
        const status = fields.get("status");
        if (status?.new_value === "done") {
            sentences.push(`đã hoàn thành, chuyển từ ${from} sang ${to}`);
        } else if (status?.old_value === "done") {
            sentences.push(`đã mở lại, chuyển từ ${from} sang ${to}`);
        } else {
            sentences.push(`đã chuyển từ ${from} sang ${to}`);
        }
    } else if (fields.has("position")) {
        sentences.push("đã đổi thứ tự trong cột");
    }
    for (const entry of group.entries) {
        const field = entry.field ?? "";
        if (field === "column_id" || field === "position") continue;
        if (column !== undefined && IMPLIED_BY_COLUMN.has(field)) continue;
        if (field === "description") {
            sentences.push("đã sửa mô tả");
        } else if (field === "done_at") {
            // Without a column change, done_at moves with status.
            continue;
        } else {
            const label = FIELD_LABELS[field] ?? field;
            sentences.push(
                `đã đổi ${label}: ${shown(field, entry.old_value, people, columns)} → ${shown(field, entry.new_value, people, columns)}`,
            );
        }
    }
    return sentences;
}

/** Who may complete or reopen a task, as the server decides (AT-E1-17). */
export function can_complete(task: Task, me: Me): boolean {
    // Zulip roles: owner 100, administrator 200, moderator 300.
    return (
        me.user_id === task.assignee_zulip_id ||
        me.user_id === task.creator_zulip_id ||
        me.role <= 300
    );
}
