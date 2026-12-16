import type {Person, Priority, StatusKind, Task} from "./api";
import {due_bucket, format_short, PRIORITY_LABELS} from "./format";

export function Avatar({
    person,
    size = 24,
}: {
    person: Person | undefined;
    size?: number;
}) {
    const name = person?.full_name ?? "?";
    if (person?.avatar_url) {
        return (
            <img
                className="avatar"
                src={person.avatar_url}
                alt=""
                width={size}
                height={size}
                title={name}
            />
        );
    }
    const initials = name
        .split(/\s+/)
        .filter(Boolean)
        .slice(-2)
        .map((word) => word[0])
        .join("")
        .toUpperCase();
    return (
        <span
            className="avatar avatar-initials"
            style={{width: size, height: size, fontSize: size * 0.42}}
            title={name}
            aria-hidden="true"
        >
            {initials}
        </span>
    );
}

// A flag in the priority's color before its name, as ClickUp shows it.
export function PriorityBadge({priority}: {priority: Priority}) {
    return (
        <span
            className={`priority priority-${priority}`}
            title={`Ưu tiên: ${PRIORITY_LABELS[priority]}`}
        >
            <svg viewBox="0 0 16 16" aria-hidden="true">
                <path d="M3 15V2h9l-2 3.5L12 9H3" />
            </svg>
            {PRIORITY_LABELS[priority]}
        </span>
    );
}

// Overdue dates are red, and say so in their tooltip.
export function DueLabel({task}: {task: Task}) {
    if (task.due_at === null) {
        return null;
    }
    const bucket = due_bucket(task);
    return (
        <span
            className={`due due-${bucket}`}
            title={bucket === "overdue" ? "Quá hạn" : "Hạn"}
        >
            <svg viewBox="0 0 16 16" aria-hidden="true">
                <rect x="2" y="3" width="12" height="11" rx="2" />
                <path d="M2 7h12M5.5 1.5v3M10.5 1.5v3" />
            </svg>
            {format_short(task.due_at)}
        </span>
    );
}

// Before a done task's title, so that it reads as done at a glance.
export function DoneMark() {
    return (
        <svg
            className="done-mark"
            viewBox="0 0 16 16"
            role="img"
            aria-label="Đã xong"
        >
            <circle cx="8" cy="8" r="8" />
            <path d="m4.5 8.2 2.3 2.3 4.7-4.7" />
        </svg>
    );
}

export function PersonName({person}: {person: Person | undefined}) {
    return <>{person?.full_name ?? "Chưa giao"}</>;
}

const KIND_COLORS: Record<StatusKind, string> = {
    todo: "var(--text-muted)",
    doing: "hsl(214deg 80% 44%)",
    review: "hsl(266deg 55% 48%)",
    done: "var(--success)",
    custom: "hsl(24deg 90% 38%)",
};

/**
 * A status's color, as ClickUp colors its statuses: its own if it has
 * one, else gray for "Cần làm", green for "Xong", and others between.
 */
export function status_color(status: {
    kind: StatusKind;
    color: string | null;
}): string {
    return status.color ?? KIND_COLORS[status.kind];
}

/**
 * A status's icon in its color (`--status`), as ClickUp draws them: a
 * dashed circle before work starts, a filling circle while it goes on,
 * and a check once done.
 */
export function StatusIcon({
    kind,
    name,
}: {
    kind: StatusKind;
    // Left out where the status's name is shown beside it.
    name?: string;
}) {
    return (
        <svg
            className={`status-icon status-icon-${kind}`}
            viewBox="0 0 16 16"
            {...(name === undefined
                ? {"aria-hidden": true}
                : {role: "img", "aria-label": name})}
        >
            {kind === "done" ? (
                <>
                    <circle className="filled" cx="8" cy="8" r="8" />
                    <path className="check" d="m4.5 8.2 2.3 2.3 4.7-4.7" />
                </>
            ) : (
                <>
                    <circle className="ring" cx="8" cy="8" r="6.5" />
                    {kind === "doing" && (
                        <path className="filled" d="M8 3.5a4.5 4.5 0 0 1 4.5 4.5H8z" />
                    )}
                    {kind === "review" && (
                        <path className="filled" d="M8 3.5a4.5 4.5 0 0 1 0 9z" />
                    )}
                    {kind === "custom" && (
                        <circle className="filled" cx="8" cy="8" r="2.5" />
                    )}
                </>
            )}
        </svg>
    );
}

// A status's name on its color, with its icon.
export function StatusPill({
    status,
    heading = false,
}: {
    status: {kind: StatusKind; name: string};
    heading?: boolean;
}) {
    const Tag = heading ? "h2" : "span";
    return (
        <Tag className="status-pill">
            <StatusIcon kind={status.kind} />
            {status.name}
        </Tag>
    );
}
