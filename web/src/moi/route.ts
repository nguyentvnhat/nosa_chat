import {useSyncExternalStore} from "react";

// The current view, stored in the URL hash so that reloading the page
// or sharing the link opens the same view.
export type Route =
    | {view: "inbox"}
    | {view: "recent"}
    | {view: "channel"; stream_id: number; topic?: string}
    | {view: "dm"; user_ids: number[]};

export function route_hash(route: Route): string {
    if (route.view === "channel") {
        return route.topic === undefined
            ? `#channel/${route.stream_id}`
            : `#channel/${route.stream_id}/${encodeURIComponent(route.topic)}`;
    }
    if (route.view === "dm") {
        return `#dm/${route.user_ids.join(",")}`;
    }
    return `#${route.view}`;
}

export function parse_hash(hash: string): Route {
    const [view, first, second] = hash.replace(/^#/, "").split("/", 3);
    if (view === "recent") {
        return {view: "recent"};
    }
    if (view === "channel" && first !== undefined && Number(first) > 0) {
        return second === undefined
            ? {view: "channel", stream_id: Number(first)}
            : {view: "channel", stream_id: Number(first), topic: decodeURIComponent(second)};
    }
    if (view === "dm" && first !== undefined) {
        const user_ids = first.split(",").map(Number);
        if (user_ids.every((user_id) => user_id > 0)) {
            return {view: "dm", user_ids};
        }
    }
    return {view: "inbox"};
}

function subscribe_hash(listener: () => void): () => void {
    window.addEventListener("hashchange", listener);
    return () => {
        window.removeEventListener("hashchange", listener);
    };
}

export function useRoute(): Route {
    const hash = useSyncExternalStore(subscribe_hash, () => window.location.hash);
    return parse_hash(hash);
}
