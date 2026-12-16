import {useEffect, useRef, useState} from "react";
import {createPortal} from "react-dom";

import type {Comment, Person, Task} from "./api";
import {
    ApiError,
    delete_upload,
    file_markdown,
    get_comments,
    get_my_uploads,
    rename_file_in_comment,
    send_comment,
    upload_file,
} from "./api";
import {format_date_time, with_emoji} from "./format";
import {MarkdownEditor} from "./MarkdownEditor";
import {Avatar} from "./ui";

// Comments are messages in the task's topic, so they also come from
// chat.  The board's event stream says when one arrives (AT-E2-32);
// this slow poll covers edits, deletions and channels without the bot.
const FALLBACK_POLL_MILLISECONDS = 60_000;

type Attachment = {
    url: string;
    name: string;
    thumbnail: string | null;
    // The newest comment linking the file, where renaming changes it.
    comment: Comment;
};

const UPLOADS_PREFIX = "/user_uploads/";

/** Files linked from the comments, newest first, with image thumbnails. */
function attachments(comments: Comment[]): Attachment[] {
    const found = new Map<string, Attachment>();
    const parser = new DOMParser();
    for (const comment of [...comments].reverse()) {
        const html = parser.parseFromString(comment.content, "text/html");
        for (const link of html.querySelectorAll<HTMLAnchorElement>(
            'a[href*="/user_uploads/"]',
        )) {
            const url = link.getAttribute("href")!;
            const image = link.querySelector("img");
            const previous = found.get(url);
            found.set(url, {
                url,
                comment: previous?.comment ?? comment,
                name:
                    link.getAttribute("title") ??
                    link.textContent?.trim() ??
                    url.split("/").at(-1) ??
                    "",
                thumbnail:
                    image?.getAttribute("src") ?? previous?.thumbnail ?? null,
            });
        }
    }
    return [...found.values()];
}

type Props = {
    task: Task;
    me_id: number;
    people: Map<number, Person>;
    read_only: boolean;
    revision: number;
};

export function Comments({task, me_id, people, read_only, revision}: Props) {
    const [comments, set_comments] = useState<Comment[] | null>(null);
    const [draft, set_draft] = useState("");
    const [sending, set_sending] = useState(false);
    const [error, set_error] = useState("");
    const [my_uploads, set_my_uploads] = useState<Map<string, number>>();
    const [broken, set_broken] = useState<ReadonlySet<string>>(new Set());
    const [viewing, set_viewing] = useState<{url: string; name: string}>();
    const list_end = useRef<HTMLLIElement>(null);
    const last_count = useRef(0);

    useEffect(() => {
        set_comments(null);
        last_count.current = 0;
    }, [task.home_stream_id, task.topic_name]);

    useEffect(() => {
        let cancelled = false;
        async function load(): Promise<void> {
            if (document.hidden) return;
            try {
                const fresh = await get_comments(task);
                if (!cancelled) set_comments(fresh);
            } catch {
                // A temporary failure; the next event or poll tries again.
            }
        }
        void load();
        const timer = window.setInterval(
            () => void load(),
            FALLBACK_POLL_MILLISECONDS,
        );
        return () => {
            cancelled = true;
            window.clearInterval(timer);
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [task.home_stream_id, task.topic_name, revision]);

    useEffect(() => {
        if (comments !== null && comments.length > last_count.current) {
            list_end.current?.scrollIntoView({block: "nearest"});
        }
        last_count.current = comments?.length ?? 0;
    }, [comments]);

    useEffect(() => {
        get_my_uploads().then(set_my_uploads, () => undefined);
    }, [comments]);

    async function remove(file: Attachment, upload_id: number): Promise<void> {
        if (
            !window.confirm(
                `Xóa tệp "${file.name}"? Bình luận vẫn còn nhưng không mở được tệp nữa.`,
            )
        ) {
            return;
        }
        set_error("");
        try {
            await delete_upload(upload_id);
            set_my_uploads(await get_my_uploads());
        } catch (error) {
            set_error(
                error instanceof ApiError && error.message
                    ? error.message
                    : "Không xóa được tệp.",
            );
        }
    }

    async function rename(file: Attachment, name: string): Promise<void> {
        set_error("");
        try {
            await rename_file_in_comment(file.comment.id, file.url, name);
            set_comments(await get_comments(task));
        } catch (error) {
            set_error(
                error instanceof ApiError && error.message
                    ? error.message
                    : "Không đổi được tên tệp.",
            );
        }
    }

    async function send(): Promise<void> {
        if (draft.trim() === "" || sending) return;
        set_sending(true);
        set_error("");
        try {
            await send_comment(task, draft);
            set_draft("");
            set_comments(await get_comments(task));
        } catch (error) {
            set_error(
                error instanceof ApiError && error.message
                    ? error.message
                    : "Không gửi được bình luận.",
            );
        } finally {
            set_sending(false);
        }
    }

    // Sends each file as its own comment, so that it shows among the
    // task's files at once, whatever is being typed.
    async function upload(file: File): Promise<null> {
        // Zulip's message explains a refused file, such as the
        // organization's size limit (AT-E2-30).
        await send_comment(task, file_markdown(await upload_file(file)));
        set_comments(await get_comments(task));
        return null;
    }

    // A deleted file stays linked from its comment: the user's own are
    // missing from their uploads, and others' images fail to load.
    const files = attachments(comments ?? []).filter(
        (file) =>
            !broken.has(file.url) &&
            !(
                file.comment.sender_id === me_id &&
                my_uploads !== undefined &&
                !my_uploads.has(file.url.slice(UPLOADS_PREFIX.length))
            ),
    );

    return (
        <>
            <section
                className="attachments"
                aria-labelledby="attachments-heading"
            >
                <h3 id="attachments-heading">
                    Ảnh &amp; tệp{" "}
                    {files.length > 0 && (
                        <span className="count">{files.length}</span>
                    )}
                </h3>
                {files.length === 0 ? (
                    <p className="placeholder">
                        Chưa có tệp. Đính kèm ảnh hoặc tệp trong bình luận bên
                        dưới.
                    </p>
                ) : (
                    <ul className="attachment-grid">
                        {files.map((file) => (
                            <AttachmentTile
                                key={file.url}
                                file={file}
                                can_rename={
                                    !read_only && file.comment.sender_id === me_id
                                }
                                upload_id={my_uploads?.get(
                                    file.url.slice(UPLOADS_PREFIX.length),
                                )}
                                on_view={() => {
                                    set_viewing({url: file.url, name: file.name});
                                }}
                                on_broken={() => {
                                    set_broken(
                                        (previous) =>
                                            new Set([...previous, file.url]),
                                    );
                                }}
                                on_rename={(name) => rename(file, name)}
                                on_delete={(upload_id) => void remove(file, upload_id)}
                            />
                        ))}
                    </ul>
                )}
            </section>

            <section className="comments" aria-labelledby="comments-heading">
                <h3 id="comments-heading">
                    Bình luận{" "}
                    {comments !== null && comments.length > 0 && (
                        <span className="count">{comments.length}</span>
                    )}
                </h3>
                {comments === null ? (
                    <p className="loading">Đang tải…</p>
                ) : (
                    <ol className="comment-list" aria-live="polite">
                        {comments.length === 0 && (
                            <li className="placeholder">
                                Chưa có bình luận. Bình luận cũng hiện trong chủ
                                đề chat của việc.
                            </li>
                        )}
                        {comments.map((comment) => (
                            <li key={comment.id} className="comment">
                                <Avatar
                                    person={
                                        people.get(comment.sender_id) ?? {
                                            user_id: comment.sender_id,
                                            full_name: comment.sender_full_name,
                                            avatar_url: comment.avatar_url,
                                        }
                                    }
                                    size={28}
                                />
                                <div className="comment-body">
                                    <div className="comment-meta">
                                        <strong>
                                            {comment.sender_full_name}
                                        </strong>
                                        <time
                                            dateTime={new Date(
                                                comment.timestamp * 1000,
                                            ).toISOString()}
                                        >
                                            {format_date_time(
                                                new Date(
                                                    comment.timestamp * 1000,
                                                ).toISOString(),
                                            )}
                                        </time>
                                    </div>
                                    <div
                                        className="rendered-markdown"
                                        onClick={(event) => {
                                            const link = (
                                                event.target as Element
                                            ).closest<HTMLAnchorElement>(
                                                `a[href^="${UPLOADS_PREFIX}"]`,
                                            );
                                            if (link?.querySelector("img")) {
                                                event.preventDefault();
                                                set_viewing({
                                                    url: link.getAttribute("href")!,
                                                    name:
                                                        link.getAttribute("title") ?? "",
                                                });
                                            }
                                        }}
                                        // Rendered and sanitized by Zulip's Markdown processor.
                                        dangerouslySetInnerHTML={{
                                            __html: with_emoji(comment.content),
                                        }}
                                    />
                                </div>
                            </li>
                        ))}
                        <li
                            ref={list_end}
                            className="comment-list-end"
                            aria-hidden="true"
                        />
                    </ol>
                )}
                {!read_only && (
                    <div className="comment-composer">
                        <MarkdownEditor
                            id={`comment-${task.id}`}
                            label="Bình luận"
                            value={draft}
                            on_change={set_draft}
                            placeholder="Viết bình luận, dán hoặc kéo ảnh vào đây"
                            rows={3}
                            on_upload={upload}
                            on_submit={() => void send()}
                        />
                        {error && (
                            <p className="field-error" role="alert">
                                {error}
                            </p>
                        )}
                        <div className="actions">
                            <button
                                type="button"
                                className="primary"
                                disabled={sending || draft.trim() === ""}
                                onClick={() => void send()}
                            >
                                Gửi
                            </button>
                            <span className="hint">Ctrl+Enter để gửi</span>
                        </div>
                    </div>
                )}
            </section>
            {viewing !== undefined && (
                <Lightbox
                    {...viewing}
                    on_close={() => {
                        set_viewing(undefined);
                    }}
                />
            )}
        </>
    );
}

const IMAGE_EXTENSIONS = /\.(avif|bmp|gif|jpe?g|png|svg|webp)$/i;

/** One of the task's files: images open larger here, others in a new tab. */
function AttachmentTile({
    file,
    can_rename,
    upload_id,
    on_view,
    on_broken,
    on_rename,
    on_delete,
}: {
    file: Attachment;
    can_rename: boolean;
    // Set when the user uploaded the file, so may delete it.
    upload_id: number | undefined;
    on_view: () => void;
    on_broken: () => void;
    on_rename: (name: string) => Promise<void>;
    on_delete: (upload_id: number) => void;
}) {
    const [renaming, set_renaming] = useState(false);
    const [name, set_name] = useState(file.name);
    const is_image = file.thumbnail !== null || IMAGE_EXTENSIONS.test(file.url);

    async function save(): Promise<void> {
        const trimmed = name.trim();
        if (trimmed !== "" && trimmed !== file.name) await on_rename(trimmed);
        set_renaming(false);
    }

    return (
        <li className="attachment">
            <a
                href={file.url}
                target="_blank"
                rel="noopener noreferrer"
                title={file.name}
                onClick={(event) => {
                    if (is_image) {
                        event.preventDefault();
                        on_view();
                    }
                }}
            >
                {file.thumbnail ? (
                    <img
                        src={file.thumbnail}
                        alt={file.name}
                        loading="lazy"
                        onError={on_broken}
                    />
                ) : (
                    <span className="file-tile">
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                            <path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z" />
                            <path d="M14 3v6h6" />
                        </svg>
                        <span className="file-name">{file.name}</span>
                    </span>
                )}
            </a>
            {renaming ? (
                <form
                    className="attachment-rename"
                    onSubmit={(event) => {
                        event.preventDefault();
                        void save();
                    }}
                >
                    <input
                        aria-label="Tên tệp"
                        value={name}
                        autoFocus
                        onChange={(event) => {
                            set_name(event.target.value);
                        }}
                        onKeyDown={(event) => {
                            if (event.key === "Escape") {
                                event.stopPropagation();
                                set_name(file.name);
                                set_renaming(false);
                            }
                        }}
                        onBlur={() => void save()}
                    />
                </form>
            ) : (
                (can_rename || upload_id !== undefined) && (
                    <div className="attachment-actions">
                        {can_rename && (
                            <button
                                type="button"
                                aria-label={`Đổi tên ${file.name}`}
                                title="Đổi tên"
                                onClick={() => {
                                    set_name(file.name);
                                    set_renaming(true);
                                }}
                            >
                                <svg viewBox="0 0 24 24" aria-hidden="true">
                                    <path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" />
                                </svg>
                            </button>
                        )}
                        {upload_id !== undefined && (
                            <button
                                type="button"
                                aria-label={`Xóa ${file.name}`}
                                title="Xóa tệp"
                                onClick={() => {
                                    on_delete(upload_id);
                                }}
                            >
                                <svg viewBox="0 0 24 24" aria-hidden="true">
                                    <path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" />
                                </svg>
                            </button>
                        )}
                    </div>
                )
            )}
        </li>
    );
}

/** An image at full size over the page, closed by Escape or a click.
 * It is put in the body, above the rail and the header. */
function Lightbox({
    url,
    name,
    on_close,
}: {
    url: string;
    name: string;
    on_close: () => void;
}) {
    const close = useRef<HTMLButtonElement>(null);
    const latest_on_close = useRef(on_close);
    latest_on_close.current = on_close;
    useEffect(() => {
        const previous = document.activeElement as HTMLElement | null;
        close.current?.focus();
        function on_key(event: KeyboardEvent): void {
            if (event.key === "Escape") {
                // Before, and instead of, the task's details closing.
                event.stopPropagation();
                latest_on_close.current();
            }
        }
        window.addEventListener("keydown", on_key, {capture: true});
        return () => {
            window.removeEventListener("keydown", on_key, {capture: true});
            previous?.focus();
        };
    }, []);

    return createPortal(
        <div
            className="lightbox"
            role="dialog"
            aria-modal="true"
            aria-label={name || "Ảnh"}
            onClick={on_close}
        >
            <button
                ref={close}
                type="button"
                className="lightbox-close"
                aria-label="Đóng"
            >
                ×
            </button>
            <img
                src={url}
                alt={name}
                onClick={(event) => {
                    event.stopPropagation();
                }}
            />
            <a
                className="lightbox-open"
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                onClick={(event) => {
                    event.stopPropagation();
                }}
            >
                Mở trong thẻ mới
            </a>
        </div>,
        document.body,
    );
}
