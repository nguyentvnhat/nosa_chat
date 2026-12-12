import {useState} from "react";

import {DeleteMessageDialog} from "./DeleteMessageDialog.tsx";
import {Icon} from "./Icon.tsx";
import {Menu} from "./Menu.tsx";
import {insert_into_compose} from "./compose_actions.ts";
import {conversation_route} from "./conversation.ts";
import {show_feedback} from "./feedback.ts";
import {useAppState} from "./hooks.ts";
import {t} from "./i18n.ts";
import {can_delete, can_edit_content} from "./permissions.ts";
import {fetch_raw_content, quote_markdown} from "./quote.ts";
import {route_hash} from "./route.ts";
import type {Message} from "./store.ts";
import * as store from "./store.ts";

// The buttons shown over a message while the pointer is on it, as in
// the mockup.
export function MessageActions({
    message,
    on_edit,
}: {
    message: Message;
    on_edit: () => void;
}) {
    const state = useAppState();
    const [confirm_delete, setConfirmDelete] = useState(false);
    const can_edit = can_edit_content(state, message);
    const deletable = can_delete(state, message);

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
        <>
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
                {(can_edit || deletable) && (
                    <Menu label={t("more_actions")}>
                        {can_edit && (
                            <button
                                className="moi-srow moi-menu-item"
                                type="button"
                                role="menuitem"
                                onClick={on_edit}
                            >
                                <Icon name="edit" />
                                <span className="moi-srow-name">
                                    {t("edit_message")}
                                </span>
                            </button>
                        )}
                        {deletable && (
                            <button
                                className="moi-srow moi-menu-item"
                                type="button"
                                role="menuitem"
                                onClick={() => {
                                    setConfirmDelete(true);
                                }}
                            >
                                <Icon name="trash" />
                                <span className="moi-srow-name">
                                    {t("delete_message")}
                                </span>
                            </button>
                        )}
                    </Menu>
                )}
            </div>
            {/* Outside the bar, which hides when the pointer leaves. */}
            {confirm_delete && (
                <DeleteMessageDialog
                    message_id={message.id}
                    on_close={() => {
                        setConfirmDelete(false);
                    }}
                />
            )}
        </>
    );
}
