import {useSyncExternalStore} from "react";

import * as store from "./store.ts";
import type {Conversation} from "./store.ts";

// Re-renders the calling component whenever the store changes, and
// returns the version so that memoized values can depend on it.
export function useStoreVersion(): number {
    return useSyncExternalStore(store.subscribe, store.get_version);
}

export function useAppState(): store.State {
    useStoreVersion();
    const state = store.get_state();
    if (state === undefined) {
        throw new Error("useAppState called before the store loaded");
    }
    return state;
}

export function count_unread(
    state: store.State,
    matches: (conversation: Conversation) => boolean,
): number {
    let count = 0;
    for (const conversation of state.unread.values()) {
        if (matches(conversation)) {
            count += 1;
        }
    }
    return count;
}

export function user_names(state: store.State, user_ids: number[]): string {
    return user_ids.map((user_id) => state.users.get(user_id)?.full_name ?? "?").join(", ");
}
