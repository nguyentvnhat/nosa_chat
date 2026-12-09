// Stroke icons from the agreed mockup.
const paths = {
    home: "M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z",
    chat: "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.5A8 8 0 1 1 21 12z",
    chevron: "m6 9 6 6 6-6",
    lock: "M7 11h10a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-6a2 2 0 0 1 2-2zM8 11V7a4 4 0 0 1 8 0v4",
};

export type IconName = keyof typeof paths;

export function Icon({name, size = 20}: {name: IconName; size?: number}) {
    return (
        <svg
            className="moi-icon"
            width={size}
            height={size}
            viewBox="0 0 24 24"
            aria-hidden="true"
        >
            <path d={paths[name]} />
        </svg>
    );
}
