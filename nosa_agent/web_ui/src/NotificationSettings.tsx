import {useEffect, useRef, useState} from "react";

import type {NotificationLevel} from "./api";
import {ApiError, get_settings, put_settings} from "./api";

const LEVELS: {value: NotificationLevel; label: string; hint: string}[] = [
    {
        value: "all",
        label: "Việc tôi phụ trách hoặc theo dõi",
        hint: "Đổi hạn, đổi cột, đổi người phụ trách, bình luận mới.",
    },
    {
        value: "assigned",
        label: "Chỉ việc tôi phụ trách",
        hint: "Bỏ qua các việc tôi chỉ theo dõi.",
    },
    {
        value: "none",
        label: "Tắt",
        hint: "Chỉ nhận tin khi được giao việc, không nhận nhắc hạn.",
    },
];

/** Chooses which task changes Trợ lý sums up in direct messages (E2-T18).
 * The rail's settings menu opens it too, so its parent keeps `open`. */
export function NotificationSettings({
    open,
    set_open,
}: {
    open: boolean;
    set_open: (open: boolean) => void;
}) {
    const [level, set_level] = useState<NotificationLevel | null>(null);
    const [status, set_status] = useState("");
    const container = useRef<HTMLDivElement>(null);

    useEffect(() => {
        if (!open) return;
        set_status("");
        get_settings().then(
            (settings) => {
                set_level(settings.notification_level);
            },
            () => {
                set_status("Không tải được cài đặt.");
            },
        );
        function on_key(event: KeyboardEvent): void {
            if (event.key === "Escape") set_open(false);
        }
        function on_click(event: MouseEvent): void {
            if (!container.current?.contains(event.target as Node)) {
                set_open(false);
            }
        }
        window.addEventListener("keydown", on_key);
        window.addEventListener("mousedown", on_click);
        return () => {
            window.removeEventListener("keydown", on_key);
            window.removeEventListener("mousedown", on_click);
        };
    }, [open, set_open]);

    async function choose(value: NotificationLevel): Promise<void> {
        const previous = level;
        set_level(value);
        try {
            await put_settings({notification_level: value});
            set_status("Đã lưu.");
        } catch (error) {
            set_level(previous);
            set_status(
                error instanceof ApiError
                    ? error.msg_vi()
                    : "Không lưu được. Hãy thử lại.",
            );
        }
    }

    return (
        <div className="notification-settings" ref={container}>
            <button
                type="button"
                className="notification-button"
                aria-expanded={open}
                aria-controls="notification-panel"
                aria-label="Thông báo"
                onClick={() => {
                    set_open(!open);
                }}
            >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
                    <path d="M10.3 21a1.9 1.9 0 0 0 3.4 0" />
                </svg>
                <span className="notification-button-label">Thông báo</span>
            </button>
            {open && (
                <div
                    id="notification-panel"
                    className="notification-panel"
                    role="dialog"
                    aria-labelledby="notification-panel-title"
                >
                    <h2 id="notification-panel-title">Thông báo từ Trợ lý</h2>
                    <p className="notification-intro">
                        Trợ lý gộp các thay đổi trong 5 phút thành một tin nhắn
                        riêng. Bạn không nhận thông báo về thay đổi của chính
                        mình.
                    </p>
                    {level === null ? (
                        <p className="loading">Đang tải…</p>
                    ) : (
                        <fieldset>
                            <legend className="visually-hidden">
                                Nhận thông báo về
                            </legend>
                            {LEVELS.map((option) => (
                                <label key={option.value}>
                                    <input
                                        type="radio"
                                        name="notification-level"
                                        value={option.value}
                                        checked={level === option.value}
                                        onChange={() => {
                                            void choose(option.value);
                                        }}
                                    />
                                    <span>
                                        <strong>{option.label}</strong>
                                        <span className="hint">
                                            {option.hint}
                                        </span>
                                    </span>
                                </label>
                            ))}
                        </fieldset>
                    )}
                    <p className="notification-status" role="status">
                        {status}
                    </p>
                </div>
            )}
        </div>
    );
}
