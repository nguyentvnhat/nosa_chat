import {useEffect, useState} from "react";

import {Avatar, initials} from "./Avatar.tsx";
import {Icon} from "./Icon.tsx";
import {topic_name} from "./conversation.ts";
import {count_unread, useAppState, user_names} from "./hooks.ts";
import {t} from "./i18n.ts";
import type {Route} from "./route.ts";
import {route_hash} from "./route.ts";
import type {State, Subscription, Topic} from "./store.ts";
import * as store from "./store.ts";

// The open channel lists only its newest few topics in the sidebar.
const SIDEBAR_TOPIC_COUNT = 5;

function UnreadCount({
    count,
    quiet = false,
    masked = false,
}: {
    count: number;
    quiet?: boolean;
    masked?: boolean;
}) {
    if (count === 0) {
        return null;
    }
    if (masked) {
        return <span className="moi-dot" />;
    }
    return <span className={`moi-count${quiet ? " quiet" : ""}`}>{count}</span>;
}

// The old web app shows the newest 8 direct message conversations,
// then older ones with unread messages up to 15 in all; the rest are
// behind "More conversations".
const DM_COUNT = 8;
const DM_COUNT_WITH_UNREAD = 15;

// Values of the user's settings, as in the API.
const DEMOTE_INACTIVE_AUTOMATIC = 1;
const DEMOTE_INACTIVE_ALWAYS = 2;
const UNREAD_COUNTS_UNMUTED_CHANNELS = 2;
const UNREAD_COUNTS_NO_CHANNELS = 3;

// With the "Automatic" setting, inactive channels are demoted only
// for users in many channels.
const DEMOTE_INACTIVE_MIN_CHANNELS = 20;

type ChannelSection = {
    // "pinned", "channels" or "folder:<folder id>".
    id: string;
    title: string;
    visible: Subscription[];
    muted: Subscription[];
    inactive: Subscription[];
};

function new_section(id: string, title: string): ChannelSection {
    return {id, title, visible: [], muted: [], inactive: []};
}

function section_size(section: ChannelSection): number {
    return (
        section.visible.length + section.muted.length + section.inactive.length
    );
}

// Sections with only muted or inactive channels start collapsed, and
// show those channels when expanded.
function has_only_hidden_channels(section: ChannelSection): boolean {
    return section.id !== "pinned" && section.visible.length === 0;
}

// Follows the old web app's sections: pinned channels, then channel
// folders that have active unmuted channels, then the channels in no
// folder, then the remaining folders.
function channel_sections(state: State): ChannelSection[] {
    const subscriptions = state.subscriptions
        .filter((subscription) => !subscription.is_archived)
        .toSorted((a, b) => a.name.localeCompare(b.name));
    const demote_inactive =
        state.demote_inactive_streams === DEMOTE_INACTIVE_ALWAYS ||
        (state.demote_inactive_streams === DEMOTE_INACTIVE_AUTOMATIC &&
            subscriptions.length >= DEMOTE_INACTIVE_MIN_CHANNELS);
    const pinned = new_section("pinned", t("pinned_channels"));
    const normal = new_section("channels", t("channels"));
    const folder_sections = new Map<number, ChannelSection>();
    for (const subscription of subscriptions) {
        if (subscription.pin_to_top) {
            // Pinned channels are never treated as inactive, since the
            // user chose to put them here.
            (subscription.is_muted ? pinned.muted : pinned.visible).push(
                subscription,
            );
            continue;
        }
        const folder =
            state.web_left_sidebar_show_channel_folders &&
            subscription.folder_id !== null
                ? state.channel_folders.get(subscription.folder_id)
                : undefined;
        let section = normal;
        if (folder !== undefined) {
            section =
                folder_sections.get(folder.id) ??
                new_section(`folder:${folder.id}`, folder.name);
            folder_sections.set(folder.id, section);
        }
        if (demote_inactive && !subscription.is_recently_active) {
            section.inactive.push(subscription);
        } else if (subscription.is_muted) {
            section.muted.push(subscription);
        } else {
            section.visible.push(subscription);
        }
    }

    if (section_size(pinned) > 0 || folder_sections.size > 0) {
        normal.title = t("other_channels");
    }
    const folders = folder_sections
        .entries()
        .toArray()
        .toSorted(
            ([a], [b]) =>
                (state.channel_folders.get(a)?.order ?? 0) -
                (state.channel_folders.get(b)?.order ?? 0),
        )
        .map(([, section]) => section);
    return [
        pinned,
        ...folders.filter((section) => section.visible.length > 0),
        normal,
        ...folders.filter((section) => section.visible.length === 0),
    ].filter((section) => section_size(section) > 0);
}

type ChannelUnread = {
    count: number;
    // Shown faded: unread messages only in muted topics.
    faded: boolean;
    masked: boolean;
    mention: "none" | "unmuted" | "muted";
};

// Follows the old web app's rules for the unread count and mention
// marker of a channel in the left sidebar.
function channel_unread(
    state: State,
    subscription: Subscription,
): ChannelUnread {
    let unmuted_count = 0;
    let muted_count = 0;
    let unmuted_mention = false;
    let muted_mention = false;
    for (const [message_id, conversation] of state.unread) {
        if (
            conversation.type !== "channel" ||
            conversation.stream_id !== subscription.stream_id
        ) {
            continue;
        }
        const is_unmuted = store.is_unmuted_conversation(state, conversation);
        const is_mention = state.unread_mentions.has(message_id);
        if (is_unmuted) {
            unmuted_count += 1;
            unmuted_mention ||= is_mention;
        } else {
            muted_count += 1;
            muted_mention ||= is_mention;
        }
    }
    let count = 0;
    let faded = false;
    if (unmuted_count > 0) {
        count = unmuted_count;
    } else if (muted_count > 0 && (subscription.is_muted || muted_mention)) {
        count = muted_count;
        faded = !subscription.is_muted;
    }
    const policy = state.web_stream_unreads_count_display_policy;
    const masked =
        policy === UNREAD_COUNTS_NO_CHANNELS ||
        (policy === UNREAD_COUNTS_UNMUTED_CHANNELS &&
            subscription.is_muted &&
            unmuted_count === 0);
    let mention: ChannelUnread["mention"] = "none";
    if (unmuted_mention) {
        mention = "unmuted";
    } else if (muted_mention) {
        mention = "muted";
    }
    return {count, faded, masked, mention};
}

const COLLAPSED_SECTIONS_KEY = "moi_collapsed_sidebar_sections";

function load_collapsed_sections(): Set<string> {
    try {
        const saved: unknown = JSON.parse(
            localStorage.getItem(COLLAPSED_SECTIONS_KEY) ?? "[]",
        );
        return new Set(Array.isArray(saved) ? saved.map(String) : []);
    } catch {
        return new Set();
    }
}

function useCollapsedSections(): [Set<string>, (id: string) => void] {
    const [collapsed, setCollapsed] = useState(load_collapsed_sections);
    function toggle(id: string): void {
        const next = new Set(collapsed);
        if (!next.delete(id)) {
            next.add(id);
        }
        setCollapsed(next);
        try {
            localStorage.setItem(
                COLLAPSED_SECTIONS_KEY,
                JSON.stringify([...next]),
            );
        } catch {
            // The sidebar still works; the state is just not remembered.
        }
    }
    return [collapsed, toggle];
}

function SectionHeader({
    title,
    collapsed,
    onToggle,
}: {
    title: string;
    collapsed: boolean;
    onToggle: () => void;
}) {
    return (
        <button
            className={`moi-section${collapsed ? " collapsed" : ""}`}
            type="button"
            aria-expanded={!collapsed}
            onClick={onToggle}
        >
            <Icon name="chevron" size={14} />
            {title}
        </button>
    );
}

function ChannelRow({
    subscription,
    route,
}: {
    subscription: Subscription;
    route: Route;
}) {
    const state = useAppState();
    const is_open =
        route.view === "channel" && route.stream_id === subscription.stream_id;
    const unread = channel_unread(state, subscription);
    const classes = [
        "moi-srow",
        is_open && route.topic === undefined ? "active" : "",
        unread.count > 0 && !unread.faded ? "unread" : "",
        subscription.is_muted ? "muted" : "",
    ];
    return (
        <div>
            <a
                className={classes.join(" ").trim()}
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
                <span className="moi-srow-name">{subscription.name}</span>
                <span className="moi-srow-end">
                    {unread.mention !== "none" && (
                        <span
                            className={`moi-at${unread.mention === "muted" ? " faded" : ""}`}
                            aria-label={t("has_mentions")}
                        >
                            @
                        </span>
                    )}
                    <span className={unread.faded ? "faded" : undefined}>
                        <UnreadCount
                            count={unread.count}
                            masked={unread.masked}
                        />
                    </span>
                </span>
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
}

function hidden_channels_label(section: ChannelSection): string {
    const count = section.muted.length + section.inactive.length;
    if (section.muted.length > 0 && section.inactive.length > 0) {
        return t("inactive_or_muted_channels", {count});
    }
    if (section.muted.length > 0) {
        return t("muted_channels", {count});
    }
    return t("inactive_channels", {count});
}

function ChannelSectionList({
    section,
    route,
    collapsed,
    onToggle,
}: {
    section: ChannelSection;
    route: Route;
    collapsed: boolean;
    onToggle: () => void;
}) {
    const state = useAppState();
    const [showing_hidden, setShowingHidden] = useState(
        has_only_hidden_channels(section),
    );
    // Muted and inactive channels sit behind a toggle, except in the
    // pinned section, and except the open channel.
    const hidden =
        section.id === "pinned" ? [] : [...section.muted, ...section.inactive];
    const shown =
        section.id === "pinned"
            ? [...section.visible, ...section.muted]
            : section.visible;
    const open_stream_id =
        route.view === "channel" ? route.stream_id : undefined;
    const is_open = (subscription: Subscription): boolean =>
        subscription.stream_id === open_stream_id;
    const hidden_unread = hidden.reduce(
        (total, subscription) =>
            total + channel_unread(state, subscription).count,
        0,
    );
    return (
        <>
            <SectionHeader
                title={section.title}
                collapsed={collapsed}
                onToggle={onToggle}
            />
            {collapsed &&
                [...shown, ...hidden]
                    .filter((subscription) => is_open(subscription))
                    .map((subscription) => (
                        <ChannelRow
                            key={subscription.stream_id}
                            subscription={subscription}
                            route={route}
                        />
                    ))}
            {!collapsed && (
                <>
                    {shown.map((subscription) => (
                        <ChannelRow
                            key={subscription.stream_id}
                            subscription={subscription}
                            route={route}
                        />
                    ))}
                    {hidden.length > 0 && (
                        <button
                            className="moi-more"
                            type="button"
                            aria-expanded={showing_hidden}
                            onClick={() => {
                                setShowingHidden(!showing_hidden);
                            }}
                        >
                            {hidden_channels_label(section)}
                            {!showing_hidden && (
                                <UnreadCount count={hidden_unread} quiet />
                            )}
                        </button>
                    )}
                    {(showing_hidden
                        ? hidden
                        : hidden.filter((subscription) => is_open(subscription))
                    ).map((subscription) => (
                        <ChannelRow
                            key={subscription.stream_id}
                            subscription={subscription}
                            route={route}
                        />
                    ))}
                </>
            )}
        </>
    );
}

function DirectMessageList({
    route,
    collapsed,
}: {
    route: Route;
    collapsed: boolean;
}) {
    const state = useAppState();
    const [showing_all, setShowingAll] = useState(false);
    if (collapsed) {
        return null;
    }

    const open_key =
        route.view === "dm"
            ? store.conversation_key({
                  type: "dm",
                  user_ids: store.dm_user_ids(route.user_ids, state.user_id),
              })
            : undefined;
    const conversations = state.recent_dms
        .entries()
        .toArray()
        .toSorted(([, a], [, b]) => b.max_message_id - a.max_message_id)
        .map(([key, {user_ids}]) => ({
            key,
            user_ids,
            unread: count_unread(
                state,
                (c) => store.conversation_key(c) === key,
            ),
        }));

    const shown = [];
    let hidden_unread = 0;
    for (const conversation of conversations) {
        if (
            showing_all ||
            conversation.key === open_key ||
            shown.length < DM_COUNT ||
            (conversation.unread > 0 && shown.length < DM_COUNT_WITH_UNREAD)
        ) {
            shown.push(conversation);
        } else {
            hidden_unread += conversation.unread;
        }
    }

    return (
        <>
            {shown.map(({key, user_ids, unread}) => {
                const first_user = state.users.get(user_ids[0] ?? 0);
                const classes = [
                    "moi-srow",
                    key === open_key ? "active" : "",
                    unread > 0 ? "unread" : "",
                ];
                return (
                    <a
                        key={key}
                        className={classes.join(" ").trim()}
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
            {(showing_all || shown.length < conversations.length) && (
                <button
                    className="moi-more"
                    type="button"
                    aria-expanded={showing_all}
                    onClick={() => {
                        setShowingAll(!showing_all);
                    }}
                >
                    {showing_all
                        ? t("fewer_conversations")
                        : t("more_conversations")}
                    <UnreadCount count={hidden_unread} quiet />
                </button>
            )}
        </>
    );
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
    const [collapsed, toggle_section] = useCollapsedSections();

    function row_class(active: boolean, unread: number): string {
        return ["moi-srow", active ? "active" : "", unread > 0 ? "unread" : ""]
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

                {channel_sections(state).map((section) => {
                    // Sections that start collapsed remember being
                    // opened instead of being collapsed.
                    const starts_collapsed = has_only_hidden_channels(section);
                    const state_key = starts_collapsed
                        ? `open:${section.id}`
                        : section.id;
                    return (
                        <ChannelSectionList
                            key={section.id}
                            section={section}
                            route={route}
                            collapsed={
                                collapsed.has(state_key) !== starts_collapsed
                            }
                            onToggle={() => {
                                toggle_section(state_key);
                            }}
                        />
                    );
                })}

                <SectionHeader
                    title={t("direct_messages")}
                    collapsed={collapsed.has("dms")}
                    onToggle={() => {
                        toggle_section("dms");
                    }}
                />
                <DirectMessageList
                    route={route}
                    collapsed={collapsed.has("dms")}
                />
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
