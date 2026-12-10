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
    combined_feed: "Bảng tin tổng hợp",
    mentions: "Lượt nhắc đến",
    reactions: "Cảm xúc",
    starred_messages: "Tin nhắn gắn sao",
    mentions_empty: "Chế độ xem này sẽ hiển thị các tin nhắn có nhắc đến bạn.",
    reactions_empty: "Chưa có tin nhắn nào của bạn được thả cảm xúc.",
    starred_empty: "Bạn không có tin nhắn gắn sao nào.",
    dm_with: "Tin nhắn riêng với {names}",
    views: "Chế độ xem",
    search: "Tìm kiếm",
    search_results: "Kết quả tìm kiếm",
    no_search_results: "Không có kết quả tìm kiếm.",
    people: "Danh bạ",
    name_you: "{name} (bạn)",
    presence_active: "Đang hoạt động",
    presence_idle: "Tạm vắng",
    presence_offline: "Ngoại tuyến",
    active_count: "{count} người đang hoạt động",
    other_views: "Chế độ xem khác",
    pinned_channels: "Nhóm đã ghim",
    other_channels: "Khác",
    has_mentions: "Có tin nhắc đến bạn",
    all_done: "Hoàn tất!",
    no_more_unread_topics: "Bạn không còn chủ đề chưa đọc nào.",
    no_unread_followed_topics: "Bạn không có tin nhắn chưa đọc nào trong các chủ đề đã theo dõi.",
    no_more_unread_dms: "Bạn không còn tin nhắn riêng chưa đọc nào.",
    muted_channels: "{count} nhóm đã tắt tiếng",
    inactive_channels: "{count} nhóm không hoạt động",
    inactive_or_muted_channels: "{count} nhóm không hoạt động hoặc đã tắt tiếng",
    more_conversations: "Xem thêm hội thoại",
    fewer_conversations: "Thu gọn",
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
    combined_feed: "Combined feed",
    mentions: "Mentions",
    reactions: "Reactions",
    starred_messages: "Starred messages",
    mentions_empty: "This view will show messages where you are mentioned.",
    reactions_empty: "None of your messages have emoji reactions yet.",
    starred_empty: "You have no starred messages.",
    dm_with: "Direct message with {names}",
    views: "Views",
    search: "Search",
    search_results: "Search results",
    no_search_results: "No search results.",
    people: "People",
    name_you: "{name} (you)",
    presence_active: "Active",
    presence_idle: "Idle",
    presence_offline: "Offline",
    active_count: "{count} active",
    other_views: "Other views",
    pinned_channels: "Pinned channels",
    other_channels: "Other",
    has_mentions: "You were mentioned",
    all_done: "You're done!",
    no_more_unread_topics: "You have no more unread topics.",
    no_unread_followed_topics: "You have no unread messages in followed topics.",
    no_more_unread_dms: "You have no more unread direct messages.",
    muted_channels: "{count} muted channels",
    inactive_channels: "{count} inactive channels",
    inactive_or_muted_channels: "{count} inactive or muted channels",
    more_conversations: "More conversations",
    fewer_conversations: "Show fewer",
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
