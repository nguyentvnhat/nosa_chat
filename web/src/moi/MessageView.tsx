import {Fragment, useEffect, useLayoutEffect, useRef, useState} from "react";

import {Avatar, initials} from "./Avatar.tsx";
import {ChatHeader} from "./ChatHeader.tsx";
import {channel_name, topic_name} from "./conversation.ts";
import {day_key, format_day, format_time} from "./format.ts";
import {useAppState, user_names} from "./hooks.ts";
import {t} from "./i18n.ts";
import type {Route} from "./route.ts";
import {route_hash} from "./route.ts";
import type {Message} from "./store.ts";
import * as store from "./store.ts";

const MESSAGE_COUNT = 100;

type ConversationRoute = Extract<Route, {view: "channel" | "dm"}>;

function api_narrow(route: ConversationRoute): object[] {
    if (route.view === "dm") {
        return [{operator: "dm", operand: route.user_ids}];
    }
    const narrow: object[] = [{operator: "channel", operand: route.stream_id}];
    if (route.topic !== undefined) {
        narrow.push({operator: "topic", operand: route.topic});
    }
    return narrow;
}

function matches_route(
    message: Message,
    route: ConversationRoute,
    my_user_id: number,
): boolean {
    const conversation = store.message_conversation(message, my_user_id);
    if (route.view === "dm") {
        return (
            conversation.type === "dm" &&
            conversation.user_ids.join(",") ===
                store.dm_user_ids(route.user_ids, my_user_id).join(",")
        );
    }
    return (
        conversation.type === "channel" &&
        conversation.stream_id === route.stream_id &&
        (route.topic === undefined || conversation.topic === route.topic)
    );
}

// Consecutive messages from one sender within five minutes share one
// avatar and name, as in the old web app.
const GROUP_SECONDS = 5 * 60;

export function MessageView({route}: {route: ConversationRoute}) {
    const state = useAppState();
    const [messages, setMessages] = useState<Message[] | undefined>();
    const [failed, setFailed] = useState(false);
    const list_ref = useRef<HTMLDivElement>(null);

    useEffect(() => {
        void (async () => {
            try {
                setMessages(
                    await store.fetch_messages(
                        api_narrow(route),
                        MESSAGE_COUNT,
                    ),
                );
            } catch {
                setFailed(true);
            }
        })();
        return store.on_new_message((message) => {
            if (matches_route(message, route, state.user_id)) {
                setMessages((current) => current && [...current, message]);
            }
        });
        // The route is the component's key, so it never changes.
    }, []);

    useLayoutEffect(() => {
        const list = list_ref.current;
        if (list !== null) {
            list.scrollTop = list.scrollHeight;
        }
    }, [messages]);

    let avatar;
    let title;
    let subtitle;
    if (route.view === "dm") {
        const user = state.users.get(route.user_ids[0] ?? 0);
        avatar = user && (
            <Avatar
                user_id={user.user_id}
                name={user.full_name}
                url={user.avatar_url}
            />
        );
        title = user_names(state, route.user_ids);
    } else {
        const channel = channel_name(state, route.stream_id);
        avatar = (
            <span className="moi-av sm moi-av-group">{initials(channel)}</span>
        );
        title = `# ${channel}`;
        if (route.topic !== undefined) {
            subtitle = topic_name(route.topic);
        }
    }

    return (
        <section className="moi-panel">
            <ChatHeader
                avatar={avatar}
                title={title}
                show_tabs
                {...(subtitle !== undefined && {subtitle})}
            />
            <div className="moi-stream" ref={list_ref}>
                {failed && <div className="moi-empty">{t("load_error")}</div>}
                {!failed && messages === undefined && (
                    <div className="moi-empty">{t("loading")}</div>
                )}
                {messages?.length === 0 && (
                    <div className="moi-empty">{t("no_messages")}</div>
                )}
                {messages?.map((message, index) => {
                    const previous = messages[index - 1];
                    const new_day =
                        previous === undefined ||
                        day_key(previous.timestamp) !==
                            day_key(message.timestamp);
                    const continues_group =
                        !new_day &&
                        previous.sender_id === message.sender_id &&
                        previous.subject === message.subject &&
                        message.timestamp - previous.timestamp < GROUP_SECONDS;
                    const is_mine = message.sender_id === state.user_id;
                    const show_topic =
                        route.view === "channel" &&
                        route.topic === undefined &&
                        !continues_group &&
                        message.stream_id !== undefined;
                    return (
                        <Fragment key={message.id}>
                            {new_day && (
                                <span className="moi-day">
                                    {format_day(message.timestamp)}
                                </span>
                            )}
                            <div className={`moi-row${is_mine ? " mine" : ""}`}>
                                {!is_mine &&
                                    (continues_group ? (
                                        <span className="moi-row-spacer" />
                                    ) : (
                                        <Avatar
                                            user_id={message.sender_id}
                                            name={message.sender_full_name}
                                            url={message.avatar_url}
                                        />
                                    ))}
                                <div className="moi-bubble">
                                    {!is_mine && !continues_group && (
                                        <div className="moi-who">
                                            {message.sender_full_name}
                                        </div>
                                    )}
                                    {show_topic && (
                                        <a
                                            className="moi-topic-label"
                                            href={route_hash({
                                                view: "channel",
                                                stream_id: message.stream_id!,
                                                topic: message.subject,
                                            })}
                                        >
                                            # {topic_name(message.subject)}
                                        </a>
                                    )}
                                    <div
                                        className="rendered_markdown"
                                        dangerouslySetInnerHTML={{
                                            __html: message.content,
                                        }}
                                    />
                                    <div className="moi-foot">
                                        {format_time(message.timestamp)}
                                    </div>
                                </div>
                            </div>
                        </Fragment>
                    );
                })}
            </div>
        </section>
    );
}
