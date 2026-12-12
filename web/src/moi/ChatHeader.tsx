import type {ReactNode} from "react";

import {Icon} from "./Icon.tsx";
import {t} from "./i18n.ts";

type ChatHeaderProps = {
    avatar?: ReactNode;
    title: ReactNode;
    subtitle?: ReactNode;
    // Buttons at the header's end.
    actions?: ReactNode;
    show_tabs?: boolean;
};

export function ChatHeader({
    avatar,
    title,
    subtitle,
    actions,
    show_tabs = false,
}: ChatHeaderProps) {
    return (
        <>
            <header className="moi-head">
                {avatar}
                <div className="moi-head-text">
                    <h1>{title}</h1>
                    {subtitle !== undefined && (
                        <div className="moi-head-sub">{subtitle}</div>
                    )}
                </div>
                {actions !== undefined && actions !== false && (
                    <div className="moi-head-actions">{actions}</div>
                )}
            </header>
            {show_tabs && (
                <div className="moi-tabs" role="tablist">
                    <button
                        className="moi-tab"
                        role="tab"
                        aria-selected="true"
                        type="button"
                    >
                        <Icon name="chat" size={17} />
                        {t("messages_tab")}
                    </button>
                </div>
            )}
        </>
    );
}
