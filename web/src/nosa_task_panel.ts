// The right sidebar's task panel: the tasks on the board of the
// channel being viewed, or the user's own tasks elsewhere.  Tasks
// live in the Việc app (nosa_agent), whose API is served under
// /viec/api/ with the user's Zulip session.

import {$} from "jquery";
import * as z from "zod/mini";

import render_nosa_task_panel from "../templates/nosa_task_panel.hbs";

import * as channel from "./channel.ts";
import type {Filter} from "./filter.ts";
import {$t} from "./i18n.ts";
import * as narrow_state from "./narrow_state.ts";
import {page_params} from "./page_params.ts";
import * as people from "./people.ts";

const API_PREFIX = "/viec/api";
// The Việc app shows times in Vietnam's time zone; so do we, so that
// both show the same due times.
const TIME_ZONE = "Asia/Ho_Chi_Minh";
const MAX_DONE_TASKS_SHOWN = 3;
const BOARD_TASKS_LIMIT = 200;
const RELOAD_DELAY_MS = 300;

const board_schema = z.object({
    id: z.number(),
    name: z.string(),
    stream_id: z.nullable(z.number()),
    archived: z.boolean(),
});

const column_schema = z.object({
    id: z.number(),
    name: z.string(),
    is_done_column: z.boolean(),
});

const board_detail_schema = z.object({
    board: board_schema,
    columns: z.array(column_schema),
});

const task_schema = z.object({
    id: z.number(),
    board_id: z.number(),
    column_id: z.number(),
    title: z.string(),
    assignee_zulip_id: z.nullable(z.number()),
    due_at: z.nullable(z.string()),
    status: z.string(),
    done_at: z.nullable(z.string()),
});

type Board = z.infer<typeof board_schema>;
type Column = z.infer<typeof column_schema>;
type Task = z.infer<typeof task_schema>;

// undefined until the first narrow; null outside channels.
let current_stream_id: number | null | undefined;
let boards: Board[] | undefined;
const columns_by_board_id = new Map<number, Column[]>();
let event_source: EventSource | undefined;
let reload_timer: ReturnType<typeof setTimeout> | undefined;
// Drops responses for a stream the user has since navigated away from.
let load_generation = 0;

async function get_json(url: string, data: Record<string, number> = {}): Promise<unknown> {
    return new Promise((resolve, reject) => {
        void channel.get({
            url: API_PREFIX + url,
            data,
            success: resolve,
            error: reject,
        });
    });
}

async function get_boards(): Promise<Board[]> {
    boards ??= z.array(board_schema).parse(await get_json("/boards"));
    return boards;
}

async function get_columns(board_id: number): Promise<Column[]> {
    let columns = columns_by_board_id.get(board_id);
    if (columns === undefined) {
        columns = board_detail_schema.parse(await get_json(`/boards/${board_id}`)).columns;
        columns_by_board_id.set(board_id, columns);
    }
    return columns;
}

function vn_day(date: Date): string {
    return date.toLocaleDateString("en-CA", {timeZone: TIME_ZONE});
}

const time_format = new Intl.DateTimeFormat("vi-VN", {
    timeZone: TIME_ZONE,
    hour: "2-digit",
    minute: "2-digit",
});

const day_month_format = new Intl.DateTimeFormat("vi-VN", {
    timeZone: TIME_ZONE,
    day: "2-digit",
    month: "2-digit",
});

function format_day_month(date: Date): string {
    const parts = day_month_format.formatToParts(date);
    const part = (type: Intl.DateTimeFormatPartTypes): string =>
        parts.find((part) => part.type === type)?.value ?? "";
    return `${part("day")}/${part("month")}`;
}

const weekday_format = new Intl.DateTimeFormat("en-US", {timeZone: TIME_ZONE, weekday: "short"});
// Vietnamese short weekday names: Thứ Hai is T2, and Chủ nhật is CN.
const VIETNAMESE_WEEKDAYS: Record<string, string> = {
    Mon: "T2",
    Tue: "T3",
    Wed: "T4",
    Thu: "T5",
    Fri: "T6",
    Sat: "T7",
    Sun: "CN",
};

export function format_due(due: Date, now: Date = new Date()): string {
    if (vn_day(due) === vn_day(now)) {
        return $t({defaultMessage: "{time} today"}, {time: time_format.format(due)});
    }
    const weekday = VIETNAMESE_WEEKDAYS[weekday_format.format(due)];
    return `${weekday} ${format_day_month(due)}`;
}

function is_done(task: Task, column: Column | undefined): boolean {
    return task.status === "done" || column?.is_done_column === true;
}

function assignee_name(user_id: number | null): string {
    if (user_id === null) {
        return $t({defaultMessage: "Unassigned"});
    }
    const user = people.maybe_get_user_by_id(user_id, true);
    if (user === undefined) {
        return $t({defaultMessage: "Unknown user"});
    }
    // Vietnamese names put the given name, which colleagues use, last.
    return user.full_name.trim().split(/\s+/).at(-1) ?? user.full_name;
}

function task_rows(
    tasks: Task[],
    columns: Map<number, Column>,
    now: Date,
): {
    rows: Record<string, unknown>[];
    open_count: number;
} {
    const visible = tasks.filter((task) => task.status !== "cancelled");
    const open = visible
        .filter((task) => !is_done(task, columns.get(task.column_id)))
        .toSorted(
            (a, b) =>
                (a.due_at === null ? Infinity : Date.parse(a.due_at)) -
                (b.due_at === null ? Infinity : Date.parse(b.due_at)),
        );
    const done = visible
        .filter((task) => is_done(task, columns.get(task.column_id)))
        .toSorted((a, b) => Date.parse(b.done_at ?? "0") - Date.parse(a.done_at ?? "0"))
        .slice(0, MAX_DONE_TASKS_SHOWN);

    const rows = [...open, ...done].map((task) => {
        const column = columns.get(task.column_id);
        const done = is_done(task, column);
        const due = task.due_at === null ? undefined : new Date(task.due_at);
        return {
            title: task.title,
            url: `/viec/#/board/${task.board_id}?task=${task.id}`,
            assignee_name: assignee_name(task.assignee_zulip_id),
            assignee_full_name:
                (task.assignee_zulip_id === null
                    ? undefined
                    : people.maybe_get_user_by_id(task.assignee_zulip_id, true)?.full_name) ??
                assignee_name(task.assignee_zulip_id),
            due: due === undefined ? undefined : format_due(due, now),
            is_overdue: !done && due !== undefined && due < now,
            column_name: column?.name,
            is_done: done,
        };
    });
    return {rows, open_count: open.length};
}

function render(context: Record<string, unknown>): void {
    $("#nosa-task-panel .simplebar-content").html(render_nosa_task_panel(context));
}

function close_event_source(): void {
    event_source?.close();
    event_source = undefined;
}

function schedule_reload(): void {
    clearTimeout(reload_timer);
    reload_timer = setTimeout(() => {
        void load();
    }, RELOAD_DELAY_MS);
}

async function load_board(board: Board, generation: number): Promise<void> {
    const [columns, page] = await Promise.all([
        get_columns(board.id),
        get_json(`/boards/${board.id}/tasks`, {limit: BOARD_TASKS_LIMIT}),
    ]);
    const tasks = z.object({items: z.array(task_schema)}).parse(page).items;
    if (generation !== load_generation) {
        return;
    }
    const {rows, open_count} = task_rows(
        tasks,
        new Map(columns.map((column) => [column.id, column])),
        new Date(),
    );
    render({
        heading: $t({defaultMessage: "Tasks"}),
        has_open_tasks: open_count > 0,
        open_count,
        has_tasks: rows.length > 0,
        tasks: rows,
        board_url: `/viec/#/board/${board.id}`,
        empty_message: $t({defaultMessage: "This channel has no tasks yet."}),
    });
}

async function load_my_tasks(generation: number): Promise<void> {
    const tasks = z.array(task_schema).parse(await get_json("/my-tasks"));
    const board_ids = [...new Set(tasks.map((task) => task.board_id))];
    const columns = (await Promise.all(board_ids.map(async (id) => get_columns(id)))).flat();
    if (generation !== load_generation) {
        return;
    }
    const {rows, open_count} = task_rows(
        tasks,
        new Map(columns.map((column) => [column.id, column])),
        new Date(),
    );
    render({
        heading: $t({defaultMessage: "My tasks"}),
        has_open_tasks: open_count > 0,
        open_count,
        has_tasks: rows.length > 0,
        tasks: rows,
        board_url: "/viec/",
        empty_message: $t({defaultMessage: "You have no open tasks."}),
    });
}

async function load(): Promise<void> {
    load_generation += 1;
    const generation = load_generation;
    try {
        if (current_stream_id === null || current_stream_id === undefined) {
            await load_my_tasks(generation);
            return;
        }
        const stream_id = current_stream_id;
        const board = (await get_boards()).find(
            (board) => board.stream_id === stream_id && !board.archived,
        );
        if (generation !== load_generation) {
            return;
        }
        if (board === undefined) {
            render({
                heading: $t({defaultMessage: "Tasks"}),
                empty_message: $t({defaultMessage: "This channel has no task board."}),
            });
            return;
        }
        if (event_source === undefined) {
            event_source = new EventSource(`${API_PREFIX}/boards/${board.id}/events`);
            event_source.addEventListener("task", schedule_reload);
        }
        await load_board(board, generation);
    } catch {
        if (generation === load_generation) {
            render({
                heading: $t({defaultMessage: "Tasks"}),
                error_message: $t({defaultMessage: "Could not load tasks."}),
            });
        }
    }
}

function show_stream(stream_id: number | null): void {
    if (page_params.is_spectator || stream_id === current_stream_id) {
        return;
    }
    current_stream_id = stream_id;
    close_event_source();
    // Boards are created in the Việc app and by the bot, so look
    // them up again whenever the user changes channels.
    boards = undefined;
    void load();
}

export function handle_narrow_activated(filter: Filter): void {
    show_stream(narrow_state.stream_id(filter, true) ?? null);
}

export function handle_message_view_deactivated(): void {
    show_stream(null);
}
