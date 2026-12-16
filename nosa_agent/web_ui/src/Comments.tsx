import {useEffect, useRef, useState} from "react";

import type {Comment, Person, Task} from "./api";
import {
    ApiError,
    file_markdown,
    get_comments,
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

type Attachment = {url: string; name: string; thumbnail: string | null};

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
    people: Map<number, Person>;
    read_only: boolean;
    revision: number;
};

export function Comments({task, people, read_only, revision}: Props) {
    const [comments, set_comments] = useState<Comment[] | null>(null);
    const [draft, set_draft] = useState("");
    const [sending, set_sending] = useState(false);
    const [error, set_error] = useState("");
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

    const files = attachments(comments ?? []);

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
                            <li key={file.url}>
                                <a
                                    href={file.url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    title={file.name}
                                >
                                    {file.thumbnail ? (
                                        <img
                                            src={file.thumbnail}
                                            alt={file.name}
                                            loading="lazy"
                                        />
                                    ) : (
                                        <span className="file-tile">
                                            <svg
                                                viewBox="0 0 24 24"
                                                aria-hidden="true"
                                            >
                                                <path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z" />
                                                <path d="M14 3v6h6" />
                                            </svg>
                                            <span className="file-name">
                                                {file.name}
                                            </span>
                                        </span>
                                    )}
                                </a>
                            </li>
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
        </>
    );
}
