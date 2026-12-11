import type {ReactNode, RefObject} from "react";
import {useEffect, useRef, useState} from "react";

import {Icon} from "./Icon.tsx";

// Calls `close` when the user clicks outside `ref`'s element or
// presses Esc while `open`.
export function useDismiss(
    open: boolean,
    ref: RefObject<HTMLElement | null>,
    close: () => void,
): void {
    useEffect(() => {
        if (!open) {
            return undefined;
        }
        function close_on_outside(event: MouseEvent): void {
            if (
                !(event.target instanceof Node) ||
                !ref.current?.contains(event.target)
            ) {
                close();
            }
        }
        function close_on_escape(event: KeyboardEvent): void {
            if (event.key === "Escape") {
                close();
            }
        }
        document.addEventListener("mousedown", close_on_outside);
        document.addEventListener("keydown", close_on_escape);
        return () => {
            document.removeEventListener("mousedown", close_on_outside);
            document.removeEventListener("keydown", close_on_escape);
        };
    }, [open, ref, close]);
}

// A "⋮" button that opens a menu below it, closed by clicking outside
// it, by Esc, or by choosing an item.
export function Menu({
    label,
    className,
    children,
}: {
    label: string;
    className?: string;
    children: ReactNode;
}) {
    const [open, setOpen] = useState(false);
    const menu_ref = useRef<HTMLDivElement>(null);

    useDismiss(open, menu_ref, () => {
        setOpen(false);
    });

    return (
        <div
            className={`moi-menu${className === undefined ? "" : ` ${className}`}`}
            ref={menu_ref}
        >
            <button
                className="moi-iconbtn"
                type="button"
                aria-label={label}
                title={label}
                aria-expanded={open}
                onClick={() => {
                    setOpen(!open);
                }}
            >
                <Icon name="more" size={18} />
            </button>
            {open && (
                <div
                    className="moi-popover"
                    role="menu"
                    onClick={() => {
                        setOpen(false);
                    }}
                >
                    {children}
                </div>
            )}
        </div>
    );
}
