// Every string the React app shows goes through t(), so that the app
// can be shown in Vietnamese (the default) or English.

const vi = {
    inbox: "Hộp thư",
    recent_conversations: "Hội thoại gần đây",
    channels: "Nhóm",
    direct_messages: "Tin nhắn riêng",
    loading: "Đang tải…",
    load_error: "Không tải được dữ liệu. Hãy tải lại trang.",
    inbox_empty: "Không còn tin chưa đọc.",
    no_messages: "Chưa có tin nhắn nào.",
    no_topic: "chung",
    you: "Bạn",
    unread_count: "{count} chưa đọc",
    messages_tab: "Tin nhắn",
    today: "Hôm nay",
    yesterday: "Hôm qua",
};

type MessageKey = keyof typeof vi;

const en: Record<MessageKey, string> = {
    inbox: "Inbox",
    recent_conversations: "Recent conversations",
    channels: "Channels",
    direct_messages: "Direct messages",
    loading: "Loading…",
    load_error: "Could not load data. Please reload the page.",
    inbox_empty: "There are no unread messages.",
    no_messages: "No messages yet.",
    no_topic: "general chat",
    you: "You",
    unread_count: "{count} unread",
    messages_tab: "Messages",
    today: "Today",
    yesterday: "Yesterday",
};

let current_language = "vi";

export function set_language(language: string): void {
    current_language = language === "en" ? "en" : "vi";
}

export function get_language(): string {
    return current_language;
}

export function t(key: MessageKey, values: Record<string, string | number> = {}): string {
    const template = current_language === "en" ? en[key] : vi[key];
    return template.replaceAll(/\{(\w+)\}/g, (match, name: string) =>
        values[name] === undefined ? match : String(values[name]),
    );
}
