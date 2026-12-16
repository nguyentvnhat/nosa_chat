import type {ReactNode} from "react";
import {useEffect, useRef, useState} from "react";

import {render_markdown} from "./api";
import {with_emoji} from "./format";

// Zulip Markdown, written by buttons for people who do not know it.
type Format = {
    name: string;
    label: string;
    icon: ReactNode;
    shortcut?: string;
    apply: (selected: string) => {text: string; select: [number, number]};
};

function wrap(
    before: string,
    after: string,
    placeholder: string,
): Format["apply"] {
    return (selected) => {
        const inner = selected || placeholder;
        return {
            text: `${before}${inner}${after}`,
            select: [before.length, before.length + inner.length],
        };
    };
}

function prefix_lines(
    prefix: (index: number) => string,
    placeholder: string,
): Format["apply"] {
    return (selected) => {
        const lines = (selected || placeholder).split("\n");
        const text = lines
            .map((line, index) => `${prefix(index)}${line}`)
            .join("\n");
        return {text, select: [0, text.length]};
    };
}

const FORMATS: Format[] = [
    {
        name: "bold",
        label: "Đậm",
        icon: "B",
        shortcut: "b",
        apply: wrap("**", "**", "chữ đậm"),
    },
    {
        name: "italic",
        label: "Nghiêng",
        icon: "I",
        shortcut: "i",
        apply: wrap("*", "*", "chữ nghiêng"),
    },
    {
        name: "strike",
        label: "Gạch ngang",
        icon: "S",
        apply: wrap("~~", "~~", "chữ gạch"),
    },
    {
        name: "list",
        label: "Danh sách",
        icon: "•",
        apply: prefix_lines(() => "- ", "mục"),
    },
    {
        name: "numbered",
        label: "Danh sách đánh số",
        icon: "1.",
        apply: prefix_lines((index) => `${index + 1}. `, "mục"),
    },
    {
        name: "quote",
        label: "Trích dẫn",
        icon: "❝",
        apply: prefix_lines(() => "> ", "trích dẫn"),
    },
    {name: "code", label: "Mã", icon: "</>", apply: wrap("`", "`", "mã")},
    {
        name: "link",
        label: "Liên kết",
        icon: (
            <svg viewBox="0 0 24 24">
                <path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7" />
                <path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7" />
            </svg>
        ),
        shortcut: "k",
        apply: (selected) => {
            const name = selected || "tên liên kết";
            return {
                text: `[${name}](https://)`,
                select: [name.length + 3, name.length + 11],
            };
        },
    },
];

type Props = {
    id: string;
    label: string;
    value: string;
    on_change: (value: string) => void;
    placeholder?: string;
    rows?: number;
    auto_focus?: boolean;
    // Uploads a file and returns Markdown linking it, or null when it
    // has used the file itself; files are disabled without it.
    on_upload?: (file: File) => Promise<string | null>;
    on_submit?: () => void;
};

export function MarkdownEditor({
    id,
    label,
    value,
    on_change,
    placeholder,
    rows = 6,
    auto_focus = false,
    on_upload,
    on_submit,
}: Props) {
    const textarea = useRef<HTMLTextAreaElement>(null);
    const file_input = useRef<HTMLInputElement>(null);
    const [previewing, set_previewing] = useState(false);
    const [preview, set_preview] = useState("");
    const [uploading, set_uploading] = useState(0);
    const [error, set_error] = useState("");

    useEffect(() => {
        if (!previewing) return;
        let cancelled = false;
        set_preview("");
        if (value.trim() === "") return;
        render_markdown(value).then(
            (html) => {
                if (!cancelled) set_preview(html);
            },
            () => {
                if (!cancelled) set_preview("");
            },
        );
        return () => {
            cancelled = true;
        };
    }, [previewing, value]);

    function insert(make: Format["apply"]): void {
        const element = textarea.current;
        if (element === null) return;
        const start = element.selectionStart;
        const end = element.selectionEnd;
        const {text, select} = make(value.slice(start, end));
        on_change(value.slice(0, start) + text + value.slice(end));
        requestAnimationFrame(() => {
            element.focus();
            element.setSelectionRange(start + select[0], start + select[1]);
        });
    }

    async function upload(files: FileList | File[]): Promise<void> {
        if (on_upload === undefined) return;
        set_error("");
        for (const file of files) {
            set_uploading((count) => count + 1);
            try {
                const markdown = await on_upload(file);
                if (markdown === null) continue;
                insert(() => ({
                    text: `${markdown}\n`,
                    select: [markdown.length + 1, markdown.length + 1],
                }));
            } catch (error) {
                set_error(
                    error instanceof Error && error.message
                        ? error.message
                        : `Không tải lên được ${file.name}.`,
                );
            } finally {
                set_uploading((count) => count - 1);
            }
        }
    }

    return (
        <div className={`markdown-editor${previewing ? " previewing" : ""}`}>
            <div
                className="editor-toolbar"
                role="toolbar"
                aria-label={`Định dạng ${label.toLowerCase()}`}
            >
                <div className="editor-tabs" role="group">
                    <button
                        type="button"
                        aria-pressed={!previewing}
                        onClick={() => {
                            set_previewing(false);
                        }}
                    >
                        Soạn
                    </button>
                    <button
                        type="button"
                        aria-pressed={previewing}
                        onClick={() => {
                            set_previewing(true);
                        }}
                    >
                        Xem trước
                    </button>
                </div>
                {!previewing &&
                    FORMATS.map((format) => (
                        <button
                            key={format.name}
                            type="button"
                            className={`format-button format-${format.name}`}
                            title={
                                format.shortcut
                                    ? `${format.label} (Ctrl+${format.shortcut.toUpperCase()})`
                                    : format.label
                            }
                            aria-label={format.label}
                            onClick={() => {
                                insert(format.apply);
                            }}
                        >
                            <span aria-hidden="true">{format.icon}</span>
                        </button>
                    ))}
                {!previewing && on_upload !== undefined && (
                    <>
                        <button
                            type="button"
                            className="format-button attach-button"
                            title="Đính kèm ảnh hoặc tệp"
                            aria-label="Đính kèm ảnh hoặc tệp"
                            onClick={() => file_input.current?.click()}
                        >
                            <svg viewBox="0 0 24 24" aria-hidden="true">
                                <path d="m21 12-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l9-9a3.7 3.7 0 0 1 5.2 5.2l-9 9a1.8 1.8 0 0 1-2.6-2.6L15.5 7" />
                            </svg>
                        </button>
                        <input
                            ref={file_input}
                            type="file"
                            multiple
                            hidden
                            onChange={(event) => {
                                if (event.target.files)
                                    void upload([...event.target.files]);
                                event.target.value = "";
                            }}
                        />
                    </>
                )}
            </div>
            <label className="visually-hidden" htmlFor={id}>
                {label}
            </label>
            {previewing ? (
                value.trim() === "" ? (
                    <p className="placeholder editor-preview">
                        Chưa có nội dung để xem trước.
                    </p>
                ) : (
                    // Rendered and sanitized by Zulip's Markdown processor.
                    <div
                        className="rendered-markdown editor-preview"
                        dangerouslySetInnerHTML={{__html: with_emoji(preview)}}
                    />
                )
            ) : (
                <textarea
                    id={id}
                    ref={textarea}
                    className="editor-input"
                    value={value}
                    rows={rows}
                    placeholder={placeholder}
                    autoFocus={auto_focus}
                    onChange={(event) => {
                        on_change(event.target.value);
                    }}
                    onKeyDown={(event) => {
                        if (
                            (event.ctrlKey || event.metaKey) &&
                            event.key === "Enter" &&
                            on_submit
                        ) {
                            event.preventDefault();
                            on_submit();
                            return;
                        }
                        const format = FORMATS.find(
                            (f) => f.shortcut === event.key.toLowerCase(),
                        );
                        if ((event.ctrlKey || event.metaKey) && format) {
                            event.preventDefault();
                            insert(format.apply);
                        }
                    }}
                    onPaste={(event) => {
                        // Screenshots pasted from the clipboard (E2-T15).
                        const files = [...event.clipboardData.files];
                        if (on_upload && files.length > 0) {
                            event.preventDefault();
                            void upload(files);
                        }
                    }}
                    onDragOver={(event) => {
                        if (
                            on_upload &&
                            event.dataTransfer.types.includes("Files")
                        )
                            event.preventDefault();
                    }}
                    onDrop={(event) => {
                        if (on_upload && event.dataTransfer.files.length > 0) {
                            event.preventDefault();
                            void upload([...event.dataTransfer.files]);
                        }
                    }}
                />
            )}
            {uploading > 0 && (
                <p className="editor-status" role="status">
                    Đang tải lên…
                </p>
            )}
            {error && (
                <p className="field-error" role="alert">
                    {error}
                </p>
            )}
        </div>
    );
}
