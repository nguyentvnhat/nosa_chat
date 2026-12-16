import {
    CALENDAR_ICON,
    PRIORITY_COLORS,
    PRIORITY_FLAG,
    STATUS_ICON_CHECK,
    STATUS_ICON_FILLS,
    STATUS_ICON_RING,
} from "../../../web/src/moi/task_style";
import type {Person, Priority, StatusKind, Task} from "./api";

export {status_color} from "../../../web/src/moi/task_style";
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
            style={{["--flag" as string]: PRIORITY_COLORS[priority]}}
            title={`Ưu tiên: ${PRIORITY_LABELS[priority]}`}
        >
            <svg viewBox="0 0 16 16" aria-hidden="true">
                <path d={PRIORITY_FLAG} />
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
                <path d={CALENDAR_ICON} />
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
                    <path className="check" d={STATUS_ICON_CHECK} />
                </>
            ) : (
                <>
                    <circle className="ring" {...STATUS_ICON_RING} />
                    {STATUS_ICON_FILLS[kind] !== undefined && (
                        <path className="filled" d={STATUS_ICON_FILLS[kind]} />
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
