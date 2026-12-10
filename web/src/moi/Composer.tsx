import type {KeyboardEvent} from "react";
import {useEffect, useRef, useState} from "react";
import {setFieldText} from "text-field-edit";
import * as z from "zod/mini";

import {Icon} from "./Icon.tsx";
import {Typeahead} from "./Typeahead.tsx";
import {ApiError, api_post} from "./api.ts";
import {channel_name, topic_name} from "./conversation.ts";
import type {FormatType, TextState} from "./format_text.ts";
import {format_text, indent_list} from "./format_text.ts";
import {useAppState, user_names} from "./hooks.ts";
import {t} from "./i18n.ts";
import {is_mac} from "./shortcuts.ts";
import * as store from "./store.ts";
import type {Completion, Suggestion} from "./typeahead.ts";
import {completion_text, get_completion, get_suggestions} from "./typeahead.ts";

// Where the compose box sends: a topic, a channel (with a topic
// chosen in the compose box), or a direct message conversation.
export type ComposeTarget =
    | {type: "channel"; stream_id: number; topic?: string}
    | {type: "dm"; user_ids: number[]};

// The formatting buttons, in the old web app's order, each with the
// icon of the same name.
const format_buttons: {type: FormatType; label: Parameters<typeof t>[0]}[] = [
    {type: "link", label: "format_link"},
    {type: "bold", label: "format_bold"},
    {type: "italic", label: "format_italic"},
    {type: "strikethrough", label: "format_strikethrough"},
    {type: "numbered", label: "format_numbered"},
    {type: "bulleted", label: "format_bulleted"},
    {type: "quote", label: "format_quote"},
    {type: "spoiler", label: "format_spoiler"},
    {type: "code", label: "format_code"},
    {type: "latex", label: "format_latex"},
];

// The old web app's formatting shortcuts, used with Ctrl (Cmd on a Mac).
function shortcut_format_type(event: KeyboardEvent): FormatType | undefined {
    const key = event.key.toLowerCase();
    if (key === "b") {
        return "bold";
    }
    if (key === "i" && !event.shiftKey) {
        return "italic";
    }
    if (key === "l" && event.shiftKey) {
        return "link";
    }
    if (key === "c" && event.shiftKey) {
        return "code";
    }
    return undefined;
}

const render_response_schema = z.object({rendered: z.string()});

function escape_html(text: string): string {
    const element = document.createElement("span");
    element.textContent = text;
    return element.innerHTML;
}

// The preview shows the server's rendering of the message, or a
// notice like "Nothing to preview".
type Preview = {html: string} | {notice: string};

// The server's explanation of why a message could not be sent.
function api_error_message(error: unknown): string | undefined {
    if (
        error instanceof ApiError &&
        typeof error.data === "object" &&
        error.data !== null &&
        "msg" in error.data &&
        typeof error.data.msg === "string"
    ) {
        return error.data.msg;
    }
    return undefined;
}

export function Composer({target}: {target: ComposeTarget}) {
    const state = useAppState();
    const [content, setContent] = useState("");
    // In a channel view, messages go to the empty topic ("general
    // chat") unless the user types another one.
    const [topic, setTopic] = useState("");
    const [topics, setTopics] = useState<store.Topic[]>([]);
    const [error, setError] = useState<string>();
    const [sending, setSending] = useState(false);
    const textarea_ref = useRef<HTMLTextAreaElement>(null);
    const [completion, setCompletion] = useState<Completion>();
    const [selected, setSelected] = useState(0);
    const [completion_topics, setCompletionTopics] = useState<string[]>([]);
    // What to select after a suggestion is chosen: the command's
    // placeholder, or nothing, with the cursor after the suggestion.
    const next_selection = useRef<[number, number] | undefined>(undefined);
    const [formatting_open, setFormattingOpen] = useState(false);
    // Set while in preview mode.
    const [preview, setPreview] = useState<Preview>();
    const in_preview = preview !== undefined;
    const preview_ref = useRef<HTMLDivElement>(null);
    // Counts preview requests, so that a late response to an older
    // request does not replace a newer preview.
    const preview_count = useRef(0);
    useEffect(() => {
        if (in_preview) {
            preview_ref.current?.focus();
        }
    }, [in_preview]);

    const choose_topic =
        target.type === "channel" && target.topic === undefined;
    const stream_id = target.type === "channel" ? target.stream_id : undefined;

    useEffect(() => {
        if (!choose_topic || stream_id === undefined) {
            return;
        }
        void (async () => {
            try {
                setTopics(await store.fetch_topics(stream_id));
            } catch {
                setTopics([]);
            }
        })();
    }, [choose_topic, stream_id]);

    // The textarea grows with its content, up to the CSS max-height.
    useEffect(() => {
        const textarea = textarea_ref.current;
        if (textarea !== null) {
            textarea.style.height = "auto";
            textarea.style.height = `${textarea.scrollHeight}px`;
            if (next_selection.current !== undefined) {
                textarea.setSelectionRange(...next_selection.current);
                next_selection.current = undefined;
            }
        }
    }, [content]);

    const completion_stream_id =
        completion?.kind === "topic"
            ? state.subscriptions.find(
                  (subscription) =>
                      subscription.name === completion.stream_name,
              )?.stream_id
            : undefined;
    useEffect(() => {
        if (completion_stream_id === undefined) {
            setCompletionTopics([]);
            return;
        }
        void (async () => {
            try {
                const fetched = await store.fetch_topics(completion_stream_id);
                setCompletionTopics(fetched.map((option) => option.name));
            } catch {
                setCompletionTopics([]);
            }
        })();
    }, [completion_stream_id]);

    const suggestions =
        completion === undefined
            ? []
            : get_suggestions(
                  state,
                  completion,
                  target.type === "dm",
                  completion_topics,
              );

    function update_completion(textarea: HTMLTextAreaElement): void {
        const next =
            textarea.selectionStart === textarea.selectionEnd
                ? get_completion(
                      textarea.value.slice(0, textarea.selectionStart),
                  )
                : undefined;
        setCompletion(next);
        setSelected(0);
    }

    function choose(suggestion: Suggestion): void {
        const textarea = textarea_ref.current;
        if (completion === undefined || textarea === null) {
            return;
        }
        const replacement = completion_text(
            state,
            suggestion,
            completion.kind === "silent_mention",
        );
        const cursor = textarea.selectionStart;
        const end = completion.start + replacement.length;
        next_selection.current =
            suggestion.type === "slash"
                ? [end - suggestion.placeholder.length, end]
                : [end, end];
        setContent(
            content.slice(0, completion.start) +
                replacement +
                content.slice(cursor),
        );
        setCompletion(undefined);
    }

    // Applies a change to the text with undo support, as the old web
    // app does.
    function apply_text_change(change: TextState): void {
        const textarea = textarea_ref.current;
        if (textarea === null) {
            return;
        }
        textarea.focus();
        if (change.text !== textarea.value) {
            setFieldText(textarea, change.text);
        }
        textarea.setSelectionRange(change.start, change.end);
        next_selection.current = [change.start, change.end];
    }

    function apply_format(type: FormatType): void {
        const textarea = textarea_ref.current;
        if (textarea === null) {
            return;
        }
        apply_text_change(
            format_text(
                {
                    text: textarea.value,
                    start: textarea.selectionStart,
                    end: textarea.selectionEnd,
                },
                type,
            ),
        );
    }

    async function show_preview(): Promise<void> {
        preview_count.current += 1;
        const count = preview_count.current;
        if (content.length === 0) {
            setPreview({notice: t("nothing_to_preview")});
            return;
        }
        setPreview({notice: t("loading")});
        let next: Preview;
        try {
            const {rendered} = z.parse(
                render_response_schema,
                await api_post("messages/render", {content}),
            );
            next = {html: rendered};
            // As in the old web app, the preview of a /me message
            // starts with the sender's name.
            if (content.startsWith("/me ")) {
                const name = state.users.get(state.user_id)?.full_name ?? "";
                next = {
                    html: `<p><strong>${escape_html(name)}</strong>${rendered.slice("<p>/me".length)}`,
                };
            }
        } catch {
            next = {notice: t("preview_error")};
        }
        if (count === preview_count.current) {
            setPreview(next);
        }
    }

    function hide_preview(): void {
        preview_count.current += 1;
        setPreview(undefined);
        // The textarea is shown again after this render.
        setTimeout(() => textarea_ref.current?.focus(), 0);
    }

    function toggle_preview(): void {
        if (!in_preview) {
            void show_preview();
        } else {
            hide_preview();
        }
    }

    let placeholder;
    if (target.type === "dm") {
        placeholder = t("compose_to", {
            recipient: user_names(
                state,
                store.dm_user_ids(target.user_ids, state.user_id),
            ),
        });
    } else {
        const recipient = `#${channel_name(state, target.stream_id)}`;
        const send_topic = target.topic ?? topic.trim();
        placeholder = t("compose_to", {
            recipient: `${recipient} › ${topic_name(send_topic)}`,
        });
    }

    async function send(): Promise<void> {
        if (content.trim() === "" || sending) {
            return;
        }
        setSending(true);
        setError(undefined);
        try {
            await api_post(
                "messages",
                target.type === "dm"
                    ? {type: "direct", to: target.user_ids, content}
                    : {
                          type: "stream",
                          to: target.stream_id,
                          topic: target.topic ?? topic.trim(),
                          content,
                      },
            );
            setContent("");
            if (in_preview) {
                hide_preview();
            }
        } catch (send_error) {
            setError(api_error_message(send_error) ?? t("send_error"));
        } finally {
            setSending(false);
            textarea_ref.current?.focus();
        }
    }

    return (
        <form
            className="moi-composer"
            onSubmit={(event) => {
                event.preventDefault();
                void send();
            }}
            onKeyDown={(event) => {
                if (
                    event.altKey &&
                    !event.ctrlKey &&
                    !event.metaKey &&
                    event.code === "KeyP"
                ) {
                    event.preventDefault();
                    toggle_preview();
                }
            }}
        >
            {choose_topic && (
                <label className="moi-compose-topic">
                    <span>{t("topic")}</span>
                    <input
                        type="text"
                        list="moi-compose-topics"
                        value={topic}
                        maxLength={state.max_topic_length}
                        placeholder={topic_name("")}
                        onChange={(event) => {
                            setTopic(event.target.value);
                        }}
                    />
                    <datalist id="moi-compose-topics">
                        {topics.map((option) => (
                            <option key={option.name} value={option.name} />
                        ))}
                    </datalist>
                </label>
            )}
            {error !== undefined && (
                <div className="moi-compose-error" role="alert">
                    {error}
                </div>
            )}
            <div className="moi-compose-tools">
                <button
                    type="button"
                    className="moi-compose-tool"
                    aria-label={t("formatting")}
                    title={t("formatting")}
                    aria-expanded={formatting_open}
                    disabled={in_preview}
                    onClick={() => {
                        setFormattingOpen(!formatting_open);
                    }}
                >
                    <Icon name="format" />
                </button>
                {formatting_open &&
                    format_buttons.map(({type, label}) => (
                        <button
                            key={type}
                            type="button"
                            className="moi-compose-tool"
                            aria-label={t(label)}
                            title={t(label)}
                            disabled={in_preview}
                            // Keeps the selection in the textarea.
                            onMouseDown={(event) => {
                                event.preventDefault();
                            }}
                            onClick={() => {
                                apply_format(type);
                            }}
                        >
                            <Icon name={type} />
                        </button>
                    ))}
                <button
                    type="button"
                    className="moi-compose-tool"
                    aria-label={
                        in_preview ? t("exit_preview_mode") : t("preview_mode")
                    }
                    title={
                        in_preview ? t("exit_preview_mode") : t("preview_mode")
                    }
                    onClick={toggle_preview}
                >
                    <Icon name={in_preview ? "edit" : "eye"} />
                </button>
            </div>
            <div className="moi-compose-row">
                {suggestions.length > 0 && (
                    <Typeahead
                        id="moi-typeahead"
                        suggestions={suggestions}
                        selected={selected}
                        is_dm={target.type === "dm"}
                        onChoose={choose}
                    />
                )}
                {preview !== undefined && (
                    <div
                        ref={preview_ref}
                        className="moi-compose-preview"
                        tabIndex={-1}
                        aria-label={t("preview_mode")}
                        onKeyDown={(event) => {
                            if (event.key !== "Enter") {
                                return;
                            }
                            // As in the old web app, the key that would
                            // send the message sends it; the other one
                            // goes back to editing.
                            event.preventDefault();
                            const modified = is_mac
                                ? event.metaKey
                                : event.ctrlKey;
                            if (state.enter_sends !== modified) {
                                void send();
                            } else {
                                hide_preview();
                            }
                        }}
                    >
                        {"html" in preview ? (
                            <div
                                className="rendered_markdown"
                                dangerouslySetInnerHTML={{__html: preview.html}}
                            />
                        ) : (
                            <p className="moi-compose-preview-notice">
                                {preview.notice}
                            </p>
                        )}
                    </div>
                )}
                <textarea
                    ref={textarea_ref}
                    className="moi-compose-input"
                    hidden={in_preview}
                    rows={1}
                    value={content}
                    maxLength={state.max_message_length}
                    placeholder={placeholder}
                    aria-label={placeholder}
                    aria-autocomplete="list"
                    aria-controls={
                        suggestions.length > 0 ? "moi-typeahead" : undefined
                    }
                    aria-activedescendant={
                        suggestions.length > 0
                            ? `moi-typeahead-${selected}`
                            : undefined
                    }
                    onChange={(event) => {
                        setContent(event.target.value);
                        update_completion(event.target);
                    }}
                    onSelect={(event) => {
                        update_completion(event.currentTarget);
                    }}
                    onBlur={() => {
                        setCompletion(undefined);
                    }}
                    onKeyDown={(event) => {
                        if (
                            suggestions.length > 0 &&
                            !event.nativeEvent.isComposing
                        ) {
                            if (
                                event.key === "ArrowDown" ||
                                event.key === "ArrowUp"
                            ) {
                                event.preventDefault();
                                const step = event.key === "ArrowDown" ? 1 : -1;
                                setSelected(
                                    (selected + step + suggestions.length) %
                                        suggestions.length,
                                );
                                return;
                            }
                            if (event.key === "Enter" || event.key === "Tab") {
                                event.preventDefault();
                                choose(suggestions[selected]!);
                                return;
                            }
                            if (event.key === "Escape") {
                                event.preventDefault();
                                setCompletion(undefined);
                                return;
                            }
                        }
                        const modified = is_mac ? event.metaKey : event.ctrlKey;
                        const format_type = shortcut_format_type(event);
                        if (modified && format_type !== undefined) {
                            event.preventDefault();
                            apply_format(format_type);
                            return;
                        }
                        if (
                            modified &&
                            !event.shiftKey &&
                            (event.key === "[" || event.key === "]")
                        ) {
                            const textarea = event.currentTarget;
                            const change = indent_list(
                                {
                                    text: textarea.value,
                                    start: textarea.selectionStart,
                                    end: textarea.selectionEnd,
                                },
                                event.key === "]",
                            );
                            if (change !== undefined) {
                                event.preventDefault();
                                apply_text_change(change);
                            }
                            return;
                        }
                        if (
                            event.key !== "Enter" ||
                            event.nativeEvent.isComposing
                        ) {
                            return;
                        }
                        // As in the old web app: with the "Enter sends"
                        // setting, Shift+Enter and Ctrl+Enter (Cmd+Enter)
                        // add a new line; otherwise Ctrl+Enter sends.
                        if (state.enter_sends && modified) {
                            event.preventDefault();
                            const textarea = event.currentTarget;
                            textarea.setRangeText(
                                "\n",
                                textarea.selectionStart,
                                textarea.selectionEnd,
                                "end",
                            );
                            setContent(textarea.value);
                        } else if (
                            state.enter_sends ? !event.shiftKey : modified
                        ) {
                            event.preventDefault();
                            void send();
                        }
                    }}
                />
                <button
                    className="moi-send"
                    type="submit"
                    disabled={sending || content.trim() === ""}
                >
                    <Icon name="send" size={17} />
                    {t("send")}
                </button>
            </div>
        </form>
    );
}
