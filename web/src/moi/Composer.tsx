import {useEffect, useRef, useState} from "react";

import {Icon} from "./Icon.tsx";
import {ApiError, api_post} from "./api.ts";
import {channel_name, topic_name} from "./conversation.ts";
import {useAppState, user_names} from "./hooks.ts";
import {t} from "./i18n.ts";
import {is_mac} from "./shortcuts.ts";
import * as store from "./store.ts";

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
        }
    }, [content]);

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
                <textarea
                    ref={textarea_ref}
                    className="moi-compose-input"
                    rows={1}
                    value={content}
                    maxLength={state.max_message_length}
                    placeholder={placeholder}
                    aria-label={placeholder}
                    onChange={(event) => {
                        setContent(event.target.value);
                    }}
                    onKeyDown={(event) => {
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
