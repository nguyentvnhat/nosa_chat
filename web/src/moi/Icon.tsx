import {paths} from "./icon_paths.ts";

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
