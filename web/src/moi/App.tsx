import {useEffect, useState} from "react";

import * as emojisets from "../emojisets.ts";

import {Inbox} from "./Inbox.tsx";
import {Lightbox} from "./Lightbox.tsx";
import {MessageView} from "./MessageView.tsx";
import {People} from "./People.tsx";
import {RecentConversations} from "./RecentConversations.tsx";
import {ScheduledMessages} from "./ScheduledMessages.tsx";
import {Sidebar} from "./Sidebar.tsx";
import {useFeedback} from "./feedback.ts";
import {set_language, t} from "./i18n.ts";
import * as presence from "./presence.ts";
import {useRoute} from "./route.ts";
import {useKeyboardShortcuts} from "./shortcuts.ts";
import * as store from "./store.ts";

type LoadStatus = "loading" | "ready" | "error";

export function App() {
    const [status, setStatus] = useState<LoadStatus>("loading");
    const route = useRoute();
    const feedback = useFeedback();
    useKeyboardShortcuts();

    useEffect(() => {
        void (async () => {
            try {
                const state = await store.load();
                set_language(state.language);
                // Without the sprite sheet, emoji show as their
                // ":name:" text, which is what the "text" emoji set asks for.
                if (state.emojiset !== "text") {
                    emojisets.initialize(state.emojiset);
                }
                presence.initialize(state.presence_ping_interval_seconds);
                document.documentElement.lang = state.language;
                document.title = `${state.realm_name} - Uway Chat`;
                setStatus("ready");
            } catch {
                setStatus("error");
            }
        })();
    }, []);

    if (status !== "ready") {
        return (
            <div className="moi-status">
                {status === "loading" ? t("loading") : t("load_error")}
            </div>
        );
    }

    return (
        <div className="moi-app">
            <Sidebar route={route} />
            <main className="moi-chat">
                {route.view === "inbox" && <Inbox />}
                {route.view === "recent" && <RecentConversations />}
                {route.view === "people" && <People />}
                {route.view === "scheduled" && <ScheduledMessages />}
                {route.view !== "inbox" &&
                    route.view !== "recent" &&
                    route.view !== "people" &&
                    route.view !== "scheduled" && (
                        <MessageView
                            key={JSON.stringify(route)}
                            route={route}
                        />
                    )}
                {feedback !== undefined && (
                    <div className="moi-feedback" role="status">
                        <strong>{feedback.title}</strong> {feedback.text}
                    </div>
                )}
            </main>
            <Lightbox />
        </div>
    );
}
