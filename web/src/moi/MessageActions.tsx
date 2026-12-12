import {useCallback, useRef, useState} from "react";

import {DeleteMessageDialog} from "./DeleteMessageDialog.tsx";
import {EmojiPicker} from "./EmojiPicker.tsx";
import {Icon} from "./Icon.tsx";
import {Menu, useDismiss} from "./Menu.tsx";
import type {PropagateMode} from "./MoveMessageDialog.tsx";
import {MoveMessageDialog} from "./MoveMessageDialog.tsx";
import {toggle_or_report} from "./Reactions.tsx";
import {insert_into_compose} from "./compose_actions.ts";
import {conversation_route} from "./conversation.ts";
import {show_feedback} from "./feedback.ts";
import {useAppState} from "./hooks.ts";
import {t} from "./i18n.ts";
import {
    can_delete,
    can_edit_content,
    can_move_to_channel,
    can_move_to_topic,
} from "./permissions.ts";
import {fetch_raw_content, quote_markdown} from "./quote.ts";
import {route_hash} from "./route.ts";
import type {Message} from "./store.ts";
import * as store from "./store.ts";

// The buttons shown over a message while the pointer is on it, as in
// the mockup.
export function MessageActions({
    message,
    move_mode,
    on_edit,
}: {
    message: Message;
    // Which messages the move dialog offers to move at first.
    move_mode: PropagateMode;
    on_edit: () => void;
}) {
    const state = useAppState();
    const [confirm_delete, setConfirmDelete] = useState(false);
    const can_edit = can_edit_content(state, message);
    const deletable = can_delete(state, message);
    const movable =
        can_move_to_topic(state, message) ||
        can_move_to_channel(state, message);
    const [moving, setMoving] = useState(false);
    // The reaction button's position while the emoji picker is open.
    const [picker_anchor, setPickerAnchor] = useState<DOMRect>();
    const picking = picker_anchor !== undefined;
    const picker_ref = useRef<HTMLDivElement>(null);
    const close_picker = useCallback(() => {
        setPickerAnchor(undefined);
    }, []);
    useDismiss(picking, picker_ref, close_picker);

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
                <div className="moi-menu" ref={picker_ref}>
                    <button
                        type="button"
                        className="moi-iconbtn"
                        aria-label={t("add_reaction")}
                        title={t("add_reaction")}
                        aria-expanded={picking}
                        onClick={(event) => {
                            setPickerAnchor(
                                picking
                                    ? undefined
                                    : event.currentTarget.getBoundingClientRect(),
                            );
                        }}
                    >
                        <Icon name="smile" size={17} />
                    </button>
                    {picker_anchor !== undefined && (
                        <EmojiPicker
                            anchor={picker_anchor}
                            on_choose={(emoji) => {
                                setPickerAnchor(undefined);
                                void toggle_or_report(state, message, emoji);
                            }}
                        />
                    )}
                </div>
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
                {(can_edit || movable || deletable) && (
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
                        {movable && (
                            <button
                                className="moi-srow moi-menu-item"
                                type="button"
                                role="menuitem"
                                onClick={() => {
                                    setMoving(true);
                                }}
                            >
                                <Icon name="move" />
                                <span className="moi-srow-name">
                                    {t("move_messages")}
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
            {moving && (
                <MoveMessageDialog
                    message={message}
                    default_mode={move_mode}
                    on_close={() => {
                        setMoving(false);
                    }}
                />
            )}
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
