// How tasks' statuses, priorities and due dates look, which the task
// boards at /viec/ share, so that both apps show them alike. It
// imports nothing, since /viec/ is built separately.

export type StatusKind = "todo" | "doing" | "review" | "done" | "custom";
export type Priority = "urgent" | "high" | "medium" | "low";

// Dark enough for the white text of a status's label, in both themes.
export const STATUS_COLORS = [
    "#b35900",
    "#a3361b",
    "#b4235b",
    "#7a3fb0",
    "#2357c6",
    "#0f7285",
    "#1f7a4d",
    "#5c6370",
];

const KIND_COLORS: Record<StatusKind, string> = {
    todo: "#5c6370",
    doing: "#2357c6",
    review: "#7a3fb0",
    done: "#1f7a4d",
    custom: "#b35900",
};

// A status's own color, else gray for "Cần làm", green for "Xong" and
// others between, as ClickUp colors its statuses.
export function status_color(status: {kind: StatusKind; color: string | null}): string {
    return status.color ?? KIND_COLORS[status.kind];
}

// The status icons in a 16px box, as ClickUp draws them: a dashed
// circle before work starts, a filling circle while it goes on, and a
// check in a filled circle once done.
export const STATUS_ICON_RING = {cx: 8, cy: 8, r: 6.5};
export const STATUS_ICON_FILLS: Partial<Record<StatusKind, string>> = {
    doing: "M8 3.5a4.5 4.5 0 0 1 4.5 4.5H8z",
    review: "M8 3.5a4.5 4.5 0 0 1 0 9z",
    custom: "M8 5.5a2.5 2.5 0 1 0 0 5a2.5 2.5 0 1 0 0-5",
};
export const STATUS_ICON_CHECK = "m4.5 8.2 2.3 2.3 4.7-4.7";

// A flag in a 16px box, in red, yellow, blue or gray from the most to
// the least urgent; its label says the priority too.
export const PRIORITY_FLAG = "M3 15V2h9l-2 3.5L12 9H3";
export const PRIORITY_COLORS: Record<Priority, string> = {
    urgent: "#d92d20",
    high: "#e3a008",
    medium: "#2f6fdb",
    low: "#8a8f98",
};

// Before a due date, in a 16px box.
export const CALENDAR_ICON = "M4 3h8a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM2 7h12M5.5 1.5v3M10.5 1.5v3";
