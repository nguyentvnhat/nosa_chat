import {useEffect, useRef, useState} from "react";

import {Icon} from "./Icon.tsx";
import {Typeahead} from "./Typeahead.tsx";
import {ApiError, api_post} from "./api.ts";
import {channel_name, topic_name} from "./conversation.ts";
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
                <textarea
                    ref={textarea_ref}
                    className="moi-compose-input"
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
                        if (
                            event.key !== "Enter" ||
                            event.nativeEvent.isComposing
                        ) {
                            return;
                        }
                        // As in the old web app: with the "Enter sends"
                        // setting, Shift+Enter and Ctrl+Enter (Cmd+Enter)
                        // add a new line; otherwise Ctrl+Enter sends.
                        const modified = is_mac ? event.metaKey : event.ctrlKey;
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
