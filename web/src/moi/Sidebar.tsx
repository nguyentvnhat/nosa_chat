import {useEffect, useMemo, useState} from "react";

import {Avatar, initials} from "./Avatar.tsx";
import {Icon} from "./Icon.tsx";
import {topic_name} from "./conversation.ts";
import {count_unread, useAppState, user_names} from "./hooks.ts";
import {t} from "./i18n.ts";
import type {Route} from "./route.ts";
import {route_hash} from "./route.ts";
import type {Topic} from "./store.ts";
import * as store from "./store.ts";

// The open channel lists only its newest few topics in the sidebar.
const SIDEBAR_TOPIC_COUNT = 5;

function UnreadCount({count, quiet = false}: {count: number; quiet?: boolean}) {
    if (count === 0) {
        return null;
    }
    return <span className={`moi-count${quiet ? " quiet" : ""}`}>{count}</span>;
}

function ChannelTopics({
    stream_id,
    active_topic,
}: {
    stream_id: number;
    active_topic?: string;
}) {
    const state = useAppState();
    const [topics, setTopics] = useState<Topic[]>([]);

    useEffect(() => {
        void (async () => {
            try {
                setTopics(await store.fetch_topics(stream_id));
            } catch {
                setTopics([]);
            }
        })();
        return store.on_new_message((message) => {
            if (message.stream_id === stream_id) {
                setTopics((current) => [
                    {name: message.subject, max_id: message.id},
                    ...current.filter(
                        (topic) => topic.name !== message.subject,
                    ),
                ]);
            }
        });
    }, [stream_id]);

    return (
        <div className="moi-subs">
            {topics.slice(0, SIDEBAR_TOPIC_COUNT).map((topic) => {
                const unread = count_unread(
                    state,
                    (c) =>
                        c.type === "channel" &&
                        c.stream_id === stream_id &&
                        c.topic === topic.name,
                );
                const classes = [
                    "moi-sub",
                    topic.name === active_topic ? "on" : "",
                    unread > 0 ? "unread" : "",
                ];
                return (
                    <a
                        key={topic.name}
                        className={classes.join(" ").trim()}
                        href={route_hash({
                            view: "channel",
                            stream_id,
                            topic: topic.name,
                        })}
                    >
                        <span className="moi-sub-name">
                            {topic_name(topic.name)}
                        </span>
                        <UnreadCount count={unread} />
                    </a>
                );
            })}
        </div>
    );
}

export function Sidebar({route}: {route: Route}) {
    const state = useAppState();
    const me = state.users.get(state.user_id);

    const channels = useMemo(
        () =>
            state.subscriptions.toSorted(
                (a, b) =>
                    Number(b.pin_to_top) - Number(a.pin_to_top) ||
                    a.name.localeCompare(b.name),
            ),
        [state.subscriptions],
    );

    const dm_conversations = new Map<string, number[]>();
    for (const conversation of state.unread.values()) {
        if (conversation.type === "dm") {
            dm_conversations.set(
                store.conversation_key(conversation),
                conversation.user_ids,
            );
        }
    }

    function row_class(active: boolean, unread: number, extra = ""): string {
        return [
            "moi-srow",
            active ? "active" : "",
            unread > 0 ? "unread" : "",
            extra,
        ]
            .join(" ")
            .trim();
    }

    return (
        <aside className="moi-side">
            <div className="moi-ws">
                <span className="moi-ws-logo">
                    {initials(state.realm_name).charAt(0)}
                </span>
                <span className="moi-ws-name">{state.realm_name}</span>
            </div>
            <nav className="moi-nav">
                <a
                    className={row_class(route.view === "inbox", 0)}
                    href="#inbox"
                >
                    <Icon name="home" />
                    <span className="moi-srow-name">{t("inbox")}</span>
                    <UnreadCount
                        count={count_unread(state, (c) =>
                            store.is_unmuted_conversation(state, c),
                        )}
                    />
                </a>
                <a
                    className={row_class(route.view === "recent", 0)}
                    href="#recent"
                >
                    <Icon name="chat" />
                    <span className="moi-srow-name">
                        {t("recent_conversations")}
                    </span>
                </a>
                <a className={row_class(route.view === "feed", 0)} href="#feed">
                    <Icon name="feed" />
                    <span className="moi-srow-name">{t("combined_feed")}</span>
                </a>
                <a
                    className={row_class(
                        route.view === "mentions",
                        state.unread_mentions.size,
                    )}
                    href="#mentions"
                >
                    <Icon name="at" />
                    <span className="moi-srow-name">{t("mentions")}</span>
                    <UnreadCount count={state.unread_mentions.size} />
                </a>
                <a
                    className={row_class(route.view === "reactions", 0)}
                    href="#reactions"
                >
                    <Icon name="smile" />
                    <span className="moi-srow-name">{t("reactions")}</span>
                </a>
                <a
                    className={row_class(route.view === "starred", 0)}
                    href="#starred"
                >
                    <Icon name="star" />
                    <span className="moi-srow-name">
                        {t("starred_messages")}
                    </span>
                    {state.starred_message_counts && (
                        <UnreadCount count={state.starred.size} quiet />
                    )}
                </a>

                <div className="moi-section">
                    <Icon name="chevron" size={14} />
                    {t("channels")}
                </div>
                {channels.map((subscription) => {
                    const is_open =
                        route.view === "channel" &&
                        route.stream_id === subscription.stream_id;
                    const unread = count_unread(
                        state,
                        (c) =>
                            c.type === "channel" &&
                            c.stream_id === subscription.stream_id,
                    );
                    return (
                        <div key={subscription.stream_id}>
                            <a
                                className={row_class(
                                    is_open && route.topic === undefined,
                                    unread,
                                    subscription.is_muted ? "muted" : "",
                                )}
                                href={route_hash({
                                    view: "channel",
                                    stream_id: subscription.stream_id,
                                })}
                            >
                                {subscription.invite_only ? (
                                    <span className="moi-hash">
                                        <Icon name="lock" size={16} />
                                    </span>
                                ) : (
                                    <span className="moi-hash">#</span>
                                )}
                                <span className="moi-srow-name">
                                    {subscription.name}
                                </span>
                                <UnreadCount count={unread} />
                            </a>
                            {is_open && (
                                <ChannelTopics
                                    stream_id={subscription.stream_id}
                                    {...(route.topic !== undefined && {
                                        active_topic: route.topic,
                                    })}
                                />
                            )}
                        </div>
                    );
                })}

                <div className="moi-section">
                    <Icon name="chevron" size={14} />
                    {t("direct_messages")}
                </div>
                {Array.from(dm_conversations, ([key, user_ids]) => {
                    const unread = count_unread(
                        state,
                        (c) => store.conversation_key(c) === key,
                    );
                    const first_user = state.users.get(user_ids[0] ?? 0);
                    const is_open =
                        route.view === "dm" &&
                        store
                            .dm_user_ids(route.user_ids, state.user_id)
                            .join(",") === user_ids.join(",");
                    return (
                        <a
                            key={key}
                            className={row_class(is_open, unread)}
                            href={route_hash({view: "dm", user_ids})}
                        >
                            {first_user && (
                                <Avatar
                                    user_id={first_user.user_id}
                                    name={first_user.full_name}
                                    url={first_user.avatar_url}
                                    size="xs"
                                />
                            )}
                            <span className="moi-srow-name">
                                {user_names(state, user_ids)}
                            </span>
                            <UnreadCount count={unread} />
                        </a>
                    );
                })}
            </nav>
            {me && (
                <div className="moi-me">
                    <Avatar
                        user_id={me.user_id}
                        name={me.full_name}
                        url={me.avatar_url}
                    />
                    <span className="moi-me-name">{me.full_name}</span>
                </div>
            )}
        </aside>
    );
}
