import {useEffect, useRef, useState} from "react";

import {Avatar, initials} from "./Avatar.tsx";
import {Icon} from "./Icon.tsx";
import type {IconName} from "./Icon.tsx";
import {SearchBox} from "./SearchBox.tsx";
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
            <span className="moi-section-title">{title}</span>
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
                                {...(user_ids.length === 1 && {
                                    presence: store.presence_status(
                                        state,
                                        first_user.user_id,
                                    ),
                                })}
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

type NavigationView = {
    view: "inbox" | "recent" | "feed" | "mentions" | "reactions" | "starred";
    icon: IconName;
    name: string;
    count: number;
    quiet: boolean;
    // The condensed views show these as icons; the rest are in the
    // "Other views" menu, as in the old web app.
    in_condensed: boolean;
};

function navigation_views(state: State): NavigationView[] {
    const starred_count = state.starred_message_counts ? state.starred.size : 0;
    return [
        {
            view: "inbox",
            icon: "home",
            name: t("inbox"),
            count: count_unread(state, (c) =>
                store.is_unmuted_conversation(state, c),
            ),
            quiet: false,
            in_condensed: true,
        },
        {
            view: "recent",
            icon: "chat",
            name: t("recent_conversations"),
            count: 0,
            quiet: false,
            in_condensed: true,
        },
        {
            view: "feed",
            icon: "feed",
            name: t("combined_feed"),
            count: 0,
            quiet: false,
            in_condensed: true,
        },
        {
            view: "mentions",
            icon: "at",
            name: t("mentions"),
            count: state.unread_mentions.size,
            quiet: false,
            in_condensed: true,
        },
        {
            view: "reactions",
            icon: "smile",
            name: t("reactions"),
            count: 0,
            quiet: false,
            in_condensed: false,
        },
        {
            view: "starred",
            icon: "star",
            name: t("starred_messages"),
            count: starred_count,
            quiet: true,
            in_condensed: true,
        },
    ];
}

function NavigationViewRow({
    item,
    active,
}: {
    item: NavigationView;
    active: boolean;
}) {
    const classes = [
        "moi-srow",
        active ? "active" : "",
        item.count > 0 && !item.quiet ? "unread" : "",
    ];
    return (
        <a className={classes.join(" ").trim()} href={`#${item.view}`}>
            <Icon name={item.icon} />
            <span className="moi-srow-name">{item.name}</span>
            <UnreadCount count={item.count} quiet={item.quiet} />
        </a>
    );
}

function OtherViewsMenu({items}: {items: NavigationView[]}) {
    const [open, setOpen] = useState(false);
    const menu_ref = useRef<HTMLDivElement>(null);

    useEffect(() => {
        if (!open) {
            return undefined;
        }
        function close_on_outside(event: MouseEvent): void {
            if (
                !(event.target instanceof Node) ||
                !menu_ref.current?.contains(event.target)
            ) {
                setOpen(false);
            }
        }
        function close_on_escape(event: KeyboardEvent): void {
            if (event.key === "Escape") {
                setOpen(false);
            }
        }
        document.addEventListener("mousedown", close_on_outside);
        document.addEventListener("keydown", close_on_escape);
        return () => {
            document.removeEventListener("mousedown", close_on_outside);
            document.removeEventListener("keydown", close_on_escape);
        };
    }, [open]);

    return (
        <div className="moi-views-menu" ref={menu_ref}>
            <button
                className="moi-iconbtn"
                type="button"
                aria-label={t("other_views")}
                title={t("other_views")}
                aria-expanded={open}
                onClick={() => {
                    setOpen(!open);
                }}
            >
                <Icon name="more" size={18} />
            </button>
            {open && (
                <div
                    className="moi-popover"
                    role="menu"
                    onClick={() => {
                        setOpen(false);
                    }}
                >
                    {items.map((item) => (
                        <NavigationViewRow
                            key={item.view}
                            item={item}
                            active={false}
                        />
                    ))}
                </div>
            )}
        </div>
    );
}

// The views at the top of the sidebar, which can be condensed into a
// row of icons like in the old web app.
function NavigationViews({
    route,
    condensed,
    onToggle,
}: {
    route: Route;
    condensed: boolean;
    onToggle: () => void;
}) {
    const state = useAppState();
    const items = navigation_views(state);
    if (!condensed) {
        return (
            <>
                <SectionHeader
                    title={t("views")}
                    collapsed={false}
                    onToggle={onToggle}
                />
                {items.map((item) => (
                    <NavigationViewRow
                        key={item.view}
                        item={item}
                        active={route.view === item.view}
                    />
                ))}
            </>
        );
    }
    // The active view keeps its row below the icons.
    const active_item = items.find((item) => item.view === route.view);
    return (
        <>
            <div className="moi-views-condensed">
                <SectionHeader
                    title={t("views")}
                    collapsed
                    onToggle={onToggle}
                />
                <div className="moi-views-icons">
                    {items
                        .filter((item) => item.in_condensed)
                        .map((item) => (
                            <a
                                key={item.view}
                                className={`moi-view-icon${route.view === item.view ? " active" : ""}`}
                                href={`#${item.view}`}
                                aria-label={item.name}
                                title={item.name}
                            >
                                <Icon name={item.icon} size={18} />
                                {item.count > 0 && (
                                    <span
                                        className={`moi-view-count${item.quiet ? " quiet" : ""}`}
                                    >
                                        {item.count}
                                    </span>
                                )}
                            </a>
                        ))}
                    <OtherViewsMenu
                        items={items.filter((item) => !item.in_condensed)}
                    />
                </div>
            </div>
            {active_item !== undefined && (
                <NavigationViewRow item={active_item} active />
            )}
        </>
    );
}

export function Sidebar({route}: {route: Route}) {
    const state = useAppState();
    const me = state.users.get(state.user_id);
    const [collapsed, toggle_section] = useCollapsedSections();
    const active_count = state.users
        .values()
        .filter(
            (user) =>
                !user.is_bot &&
                store.presence_status(state, user.user_id) === "active",
        )
        .toArray().length;

    return (
        <aside className="moi-side">
            <div className="moi-ws">
                <span className="moi-ws-logo">
                    {initials(state.realm_name).charAt(0)}
                </span>
                <span className="moi-ws-text">
                    <span className="moi-ws-name">{state.realm_name}</span>
                    <a
                        className={`moi-ws-sub${route.view === "people" ? " active" : ""}`}
                        href="#people"
                    >
                        {t("active_count", {count: active_count})}
                    </a>
                </span>
            </div>
            <SearchBox route={route} />
            <nav className="moi-nav">
                <NavigationViews
                    route={route}
                    condensed={collapsed.has("views")}
                    onToggle={() => {
                        toggle_section("views");
                    }}
                />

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
                        presence={store.presence_status(state, me.user_id)}
                    />
                    <span className="moi-me-text">
                        <span className="moi-me-name">{me.full_name}</span>
                        <small>
                            {t(
                                state.presence_enabled
                                    ? "presence_active"
                                    : "presence_offline",
                            )}
                        </small>
                    </span>
                </div>
            )}
        </aside>
    );
}
