import {Icon} from "./Icon.tsx";
import {insert_into_compose} from "./compose_actions.ts";
import {conversation_route} from "./conversation.ts";
import {show_feedback} from "./feedback.ts";
import {useAppState} from "./hooks.ts";
import {t} from "./i18n.ts";
import {fetch_raw_content, quote_markdown} from "./quote.ts";
import {route_hash} from "./route.ts";
import type {Message} from "./store.ts";
import * as store from "./store.ts";

// The buttons shown over a message while the pointer is on it, as in
// the mockup.
export function MessageActions({message}: {message: Message}) {
    const state = useAppState();

    async function quote(): Promise<void> {
        let raw_content;
        try {
            raw_content = await fetch_raw_content(message.id);
        } catch {
            show_feedback({title: t("quote_error"), text: ""});
            return;
        }
        const conversation = store.message_conversation(message, state.user_id);
        if (
            !insert_into_compose(
                conversation,
                quote_markdown(state, message, raw_content),
            )
        ) {
            window.location.hash = route_hash(conversation_route(conversation));
        }
    }

    return (
        <div
            className="moi-quick"
            role="toolbar"
            aria-label={t("message_actions")}
        >
            <button
                type="button"
                className="moi-iconbtn"
                aria-label={t("quote_message")}
                title={t("quote_message")}
                onClick={() => {
                    void quote();
                }}
            >
                <Icon name="reply" size={17} />
            </button>
        </div>
    );
}
