import type {ReactNode} from "react";
import {useLayoutEffect, useRef} from "react";

// A modal dialog, closed by its buttons or by Esc.
export function Dialog({
    title,
    children,
    on_close,
}: {
    title: string;
    children: ReactNode;
    on_close: () => void;
}) {
    const dialog_ref = useRef<HTMLDialogElement>(null);
    useLayoutEffect(() => {
        dialog_ref.current?.showModal();
    }, []);
    return (
        <dialog
            ref={dialog_ref}
            className="moi-dialog"
            aria-label={title}
            onCancel={(event) => {
                event.preventDefault();
                on_close();
            }}
        >
            <h2 className="moi-dialog-title">{title}</h2>
            {children}
        </dialog>
    );
}
