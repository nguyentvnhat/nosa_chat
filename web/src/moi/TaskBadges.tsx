import type {CSSProperties} from "react";

import {t} from "./i18n.ts";
import {PRIORITY_LABELS} from "./task_labels.ts";
import type {Priority, StatusKind} from "./task_style.ts";
import {
    CALENDAR_ICON,
    PRIORITY_COLORS,
    PRIORITY_FLAG,
    STATUS_ICON_CHECK,
    STATUS_ICON_FILLS,
    STATUS_ICON_RING,
    status_color,
} from "./task_style.ts";

type StatusLike = {kind: StatusKind; color: string | null; name: string};

// A status's icon in its color, as the task boards at /viec/ draw it.
export function StatusIcon({status, labeled}: {status: StatusLike; labeled: boolean}) {
    const fill = STATUS_ICON_FILLS[status.kind];
    return (
        <svg
            className={`moi-status-icon ${status.kind}`}
            viewBox="0 0 16 16"
            style={{"--status": status_color(status)} as CSSProperties}
            {...(labeled ? {role: "img", "aria-label": status.name} : {"aria-hidden": true})}
        >
            {status.kind === "done" ? (
                <>
                    <circle className="filled" cx="8" cy="8" r="8" />
                    <path className="check" d={STATUS_ICON_CHECK} />
                </>
            ) : (
                <>
                    <circle className="ring" {...STATUS_ICON_RING} />
                    {fill !== undefined && <path className="filled" d={fill} />}
                </>
            )}
        </svg>
    );
}

// A status's name and icon on its color.
export function StatusPill({status}: {status: StatusLike}) {
    return (
        <span
            className="moi-status-pill"
            style={{"--status": status_color(status)} as CSSProperties}
        >
            <StatusIcon status={{...status, color: "#ffffff"}} labeled={false} />
            {status.name}
        </span>
    );
}

// A flag in the priority's color before its name.
export function PriorityLabel({priority}: {priority: Priority}) {
    return (
        <span
            className={`moi-priority ${priority}`}
            style={{"--flag": PRIORITY_COLORS[priority]} as CSSProperties}
        >
            <svg viewBox="0 0 16 16" aria-hidden="true">
                <path d={PRIORITY_FLAG} />
            </svg>
            {t(PRIORITY_LABELS[priority])}
        </span>
    );
}

export function CalendarIcon() {
    return (
        <svg className="moi-calendar-icon" viewBox="0 0 16 16" aria-hidden="true">
            <path d={CALENDAR_ICON} />
        </svg>
    );
}
