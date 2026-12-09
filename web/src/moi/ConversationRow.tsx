import {Avatar, initials} from "./Avatar.tsx";
import {channel_name, conversation_route, topic_name} from "./conversation.ts";
import {format_date_time} from "./format.ts";
import {useAppState, user_names} from "./hooks.ts";
import {route_hash} from "./route.ts";
import type {Conversation, Message} from "./store.ts";

type ConversationRowProps = {
    conversation: Conversation;
    unread: number;
    latest?: Message;
};

export function ConversationRow({
    conversation,
    unread,
    latest,
}: ConversationRowProps) {
    const state = useAppState();

    let avatar;
    let name;
    if (conversation.type === "channel") {
        const channel = channel_name(state, conversation.stream_id);
        avatar = (
            <span className="moi-av md moi-av-group">{initials(channel)}</span>
        );
        name = `#${channel} › ${topic_name(conversation.topic)}`;
    } else {
        const user = state.users.get(conversation.user_ids[0] ?? 0);
        avatar = user && (
            <Avatar
                user_id={user.user_id}
                name={user.full_name}
                url={user.avatar_url}
                size="md"
            />
        );
        name = user_names(state, conversation.user_ids);
    }

    return (
        <a
            className={`moi-conv${unread > 0 ? " unread" : ""}`}
            href={route_hash(conversation_route(conversation))}
        >
            {avatar}
            <span className="moi-conv-name">{name}</span>
            <span className="moi-conv-time">
                {latest !== undefined && format_date_time(latest.timestamp)}
            </span>
            <span className="moi-conv-preview">{latest?.sender_full_name}</span>
            {unread > 0 && <span className="moi-count">{unread}</span>}
        </a>
    );
}
