import * as z from "zod/mini";

import {api_get, api_post} from "./api.ts";

const user_schema = z.object({
    user_id: z.number(),
    full_name: z.string(),
    avatar_url: z.nullable(z.string()),
    is_bot: z.boolean(),
});

const subscription_schema = z.object({
    stream_id: z.number(),
    name: z.string(),
    color: z.string(),
    pin_to_top: z.boolean(),
    is_muted: z.boolean(),
    invite_only: z.boolean(),
});

const unread_ids_schema = z.array(z.number());

const register_schema = z.object({
    queue_id: z.string(),
    last_event_id: z.number(),
    user_id: z.number(),
    realm_name: z.string(),
    user_settings: z.object({default_language: z.string()}),
    realm_users: z.array(user_schema),
    subscriptions: z.array(subscription_schema),
    unread_msgs: z.object({
        streams: z.array(
            z.object({
                stream_id: z.number(),
                topic: z.string(),
                unread_message_ids: unread_ids_schema,
            }),
        ),
        pms: z.array(z.object({other_user_id: z.number(), unread_message_ids: unread_ids_schema})),
        huddles: z.array(
            z.object({user_ids_string: z.string(), unread_message_ids: unread_ids_schema}),
        ),
    }),
});

export const message_schema = z.object({
    id: z.number(),
    sender_id: z.number(),
    sender_full_name: z.string(),
    avatar_url: z.nullable(z.string()),
    content: z.string(),
    timestamp: z.number(),
    type: z.enum(["stream", "private"]),
    stream_id: z.optional(z.number()),
    subject: z.string(),
    display_recipient: z.union([z.string(), z.array(z.object({id: z.number()}))]),
    flags: z.optional(z.array(z.string())),
});

export type Message = z.infer<typeof message_schema>;
export type User = z.infer<typeof user_schema>;
export type Subscription = z.infer<typeof subscription_schema>;

const event_schema = z.discriminatedUnion("type", [
    z.object({
        type: z.literal("message"),
        id: z.number(),
        message: message_schema,
        flags: z.array(z.string()),
    }),
    z.object({
        type: z.literal("update_message_flags"),
        id: z.number(),
        op: z.enum(["add", "remove"]),
        flag: z.string(),
        messages: z.array(z.number()),
        all: z.optional(z.boolean()),
        message_details: z.optional(
            z.record(
                z.string(),
                z.object({
                    type: z.enum(["stream", "private"]),
                    stream_id: z.optional(z.number()),
                    topic: z.optional(z.string()),
                    user_ids: z.optional(z.array(z.number())),
                }),
            ),
        ),
    }),
    z.object({type: z.literal("heartbeat"), id: z.number()}),
]);

const events_response_schema = z.object({
    events: z.array(z.union([event_schema, z.object({type: z.string(), id: z.number()})])),
});

// A conversation is a channel topic or a direct message thread; its key
// is "channel:<stream id>:<topic>" or "dm:<sorted user ids>", where a
// direct message thread lists everyone in it except the current user.
export type Conversation =
    {type: "channel"; stream_id: number; topic: string} | {type: "dm"; user_ids: number[]};

export function conversation_key(conversation: Conversation): string {
    if (conversation.type === "channel") {
        return `channel:${conversation.stream_id}:${conversation.topic}`;
    }
    return `dm:${conversation.user_ids.join(",")}`;
}

export type State = {
    user_id: number;
    realm_name: string;
    language: string;
    users: Map<number, User>;
    subscriptions: Subscription[];
    // Unread message ids, by message id, with the conversation they belong to.
    unread: Map<number, Conversation>;
};

type MessageListener = (message: Message) => void;

let state: State | undefined;
let version = 0;
const listeners = new Set<() => void>();
const message_listeners = new Set<MessageListener>();

function notify(): void {
    version += 1;
    for (const listener of listeners) {
        listener();
    }
}

export function subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
}

export function get_version(): number {
    return version;
}

export function get_state(): State | undefined {
    return state;
}

export function on_new_message(listener: MessageListener): () => void {
    message_listeners.add(listener);
    return () => message_listeners.delete(listener);
}

export function dm_user_ids(user_ids: number[], my_user_id: number): number[] {
    const others = user_ids.filter((user_id) => user_id !== my_user_id);
    return (others.length > 0 ? others : [my_user_id]).toSorted((a, b) => a - b);
}

export function message_conversation(message: Message, my_user_id: number): Conversation {
    if (message.type === "stream" && message.stream_id !== undefined) {
        return {type: "channel", stream_id: message.stream_id, topic: message.subject};
    }
    const recipients = Array.isArray(message.display_recipient) ? message.display_recipient : [];
    return {
        type: "dm",
        user_ids: dm_user_ids(
            recipients.map((user) => user.id),
            my_user_id,
        ),
    };
}

function handle_event(event: z.infer<typeof event_schema>): void {
    if (state === undefined) {
        return;
    }
    if (event.type === "message") {
        const message = {...event.message, flags: event.flags};
        if (!event.flags.includes("read")) {
            state.unread.set(message.id, message_conversation(message, state.user_id));
        }
        for (const listener of message_listeners) {
            listener(message);
        }
        notify();
    } else if (event.type === "update_message_flags" && event.flag === "read") {
        if (event.op === "add") {
            if (event.all) {
                state.unread.clear();
            }
            for (const message_id of event.messages) {
                state.unread.delete(message_id);
            }
        } else {
            const message_details = Object.entries(event.message_details ?? {});
            for (const [message_id, details] of message_details) {
                state.unread.set(
                    Number(message_id),
                    details.type === "stream"
                        ? {type: "channel", stream_id: details.stream_id!, topic: details.topic!}
                        : {
                              type: "dm",
                              user_ids: dm_user_ids(details.user_ids ?? [], state.user_id),
                          },
                );
            }
        }
        notify();
    }
}

async function poll_events(queue_id: string, last_event_id: number): Promise<void> {
    for (;;) {
        try {
            const data = events_response_schema.parse(
                await api_get("events", {queue_id, last_event_id}),
            );
            for (const event of data.events) {
                last_event_id = Math.max(last_event_id, event.id);
                const parsed = event_schema.safeParse(event);
                if (parsed.success) {
                    handle_event(parsed.data);
                }
            }
        } catch {
            await new Promise((resolve) => setTimeout(resolve, 5000));
        }
    }
}

export async function load(): Promise<State> {
    const data = register_schema.parse(
        await api_post("register", {
            apply_markdown: true,
            client_gravatar: false,
            include_subscribers: false,
            fetch_event_types: [
                "realm",
                "realm_user",
                "subscription",
                "message",
                "update_message_flags",
                "user_settings",
            ],
            event_types: ["message", "update_message_flags"],
        }),
    );

    const unread = new Map<number, Conversation>();
    for (const {stream_id, topic, unread_message_ids} of data.unread_msgs.streams) {
        for (const message_id of unread_message_ids) {
            unread.set(message_id, {type: "channel", stream_id, topic});
        }
    }
    for (const {other_user_id, unread_message_ids} of data.unread_msgs.pms) {
        for (const message_id of unread_message_ids) {
            unread.set(message_id, {type: "dm", user_ids: [other_user_id]});
        }
    }
    for (const {user_ids_string, unread_message_ids} of data.unread_msgs.huddles) {
        const user_ids = dm_user_ids(user_ids_string.split(",").map(Number), data.user_id);
        for (const message_id of unread_message_ids) {
            unread.set(message_id, {type: "dm", user_ids});
        }
    }

    state = {
        user_id: data.user_id,
        realm_name: data.realm_name,
        language: data.user_settings.default_language,
        users: new Map(data.realm_users.map((user) => [user.user_id, user])),
        subscriptions: data.subscriptions,
        unread,
    };
    void poll_events(data.queue_id, data.last_event_id);
    notify();
    return state;
}

export async function fetch_messages(narrow: object[], num_before: number): Promise<Message[]> {
    const data = z.object({messages: z.array(message_schema)}).parse(
        await api_get("messages", {
            anchor: "newest",
            num_before,
            num_after: 0,
            narrow,
            apply_markdown: true,
            client_gravatar: false,
        }),
    );
    return data.messages;
}

export type Topic = {name: string; max_id: number};

export async function fetch_topics(stream_id: number): Promise<Topic[]> {
    const data = z
        .object({topics: z.array(z.object({name: z.string(), max_id: z.number()}))})
        .parse(await api_get(`users/me/${stream_id}/topics`));
    return data.topics;
}
