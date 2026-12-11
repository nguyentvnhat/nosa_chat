// Changes to the server's rendered message HTML once it is on the
// page, as in the old web app's rendered_markdown.ts.

import {isValid, parseISO} from "date-fns";

import {decodeHashComponent} from "../internal_url.ts";

import {format_global_time, utc_offset} from "./format.ts";
import {t} from "./i18n.ts";
import type {Route} from "./route.ts";
import {route_hash} from "./route.ts";
import type {State} from "./store.ts";
import * as store from "./store.ts";

const SVG_NAMESPACE = "http://www.w3.org/2000/svg";

function clock_icon(): SVGSVGElement {
    const svg = document.createElementNS(SVG_NAMESPACE, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.classList.add("moi-global-time-icon");
    const path = document.createElementNS(SVG_NAMESPACE, "path");
    path.setAttribute("d", "M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 7v5l3 2");
    svg.append(path);
    return svg;
}

// Shows each <time:…> global time in the user's time zone.
export function show_global_times(content: HTMLElement): void {
    for (const time of content.querySelectorAll("time")) {
        const date = parseISO(time.dateTime);
        if (!isValid(date)) {
            continue;
        }
        time.classList.add("moi-global-time");
        time.title = t("global_time_tooltip", {zone: utc_offset(date)});
        time.replaceChildren(clock_icon(), format_global_time(date));
    }
}

// The view here for a link to the old web app's view of a channel,
// topic or direct message conversation, like
// "/#narrow/channel/9-design/topic/logo/near/12"; links to a message
// open its conversation.
export function narrow_link_route(href: string): Route | undefined {
    let url;
    try {
        url = new URL(href, window.location.origin);
    } catch {
        return undefined;
    }
    if (
        url.origin !== window.location.origin ||
        url.pathname !== "/" ||
        !url.hash.startsWith("#narrow/")
    ) {
        return undefined;
    }
    const parts = url.hash.split("/").slice(1);
    let stream_id: number | undefined;
    let topic: string | undefined;
    let user_ids: number[] | undefined;
    try {
        for (let i = 0; i + 1 < parts.length; i += 2) {
            const operator = decodeHashComponent(parts[i]!);
            const operand = decodeHashComponent(parts[i + 1]!);
            switch (operator) {
                case "channel":
                case "stream":
                    stream_id = Number.parseInt(operand, 10);
                    break;
                case "topic":
                case "subject":
                    topic = operand;
                    break;
                case "dm":
                case "pm-with":
                    user_ids = operand.split("-", 1)[0]!.split(",").map(Number);
                    break;
                case "near":
                case "with":
                    break;
                default:
                    return undefined;
            }
        }
    } catch {
        return undefined;
    }
    if (stream_id !== undefined && stream_id > 0 && user_ids === undefined) {
        return topic === undefined
            ? {view: "channel", stream_id}
            : {view: "channel", stream_id, topic};
    }
    if (
        user_ids !== undefined &&
        user_ids.length > 0 &&
        user_ids.every((user_id) => user_id > 0) &&
        stream_id === undefined
    ) {
        return {view: "dm", user_ids};
    }
    return undefined;
}

// Like the old web app: highlights mentions of the current user, shows
// the current names of mentioned users, groups and channels (except in
// search results, where the name may be highlighted), opens links to
// conversations here, and shows emoji as text for the "text" emoji set.
export function update_elements(content: HTMLElement, state: State, flags: string[]): void {
    for (const mention of content.querySelectorAll<HTMLElement>(".user-mention")) {
        const user_id = mention.getAttribute("data-user-id");
        if (
            (user_id === "*" && flags.includes("stream_wildcard_mentioned")) ||
            Number(user_id) === state.user_id
        ) {
            mention.classList.add("user-mention-me");
        }
        const user = state.users.get(Number(user_id));
        if (user !== undefined && mention.querySelector(".highlight") === null) {
            mention.textContent = mention.classList.contains("silent")
                ? user.full_name
                : `@${user.full_name}`;
        }
    }
    if (flags.includes("topic_wildcard_mentioned")) {
        for (const mention of content.querySelectorAll(".topic-mention")) {
            mention.classList.add("user-mention-me");
        }
    }
    for (const mention of content.querySelectorAll<HTMLElement>(".user-group-mention")) {
        const group_id = Number(mention.getAttribute("data-user-group-id"));
        if (store.is_user_in_group(state, group_id, state.user_id)) {
            mention.classList.add("user-mention-me");
        }
        const group = state.user_groups.find((user_group) => user_group.id === group_id);
        if (
            group !== undefined &&
            !group.is_system_group &&
            mention.querySelector(".highlight") === null
        ) {
            mention.textContent = mention.classList.contains("silent")
                ? group.name
                : `@${group.name}`;
        }
    }
    for (const link of content.querySelectorAll<HTMLAnchorElement>("a.stream")) {
        const subscription = state.subscriptions.find(
            ({stream_id}) => stream_id === Number(link.getAttribute("data-stream-id")),
        );
        if (subscription !== undefined && link.querySelector(".highlight") === null) {
            link.textContent = `#${subscription.name}`;
        }
    }
    for (const link of content.querySelectorAll<HTMLAnchorElement>("a[href]")) {
        const route = narrow_link_route(link.getAttribute("href")!);
        if (route !== undefined) {
            link.href = route_hash(route);
            link.removeAttribute("target");
        }
    }
    if (state.emojiset === "text") {
        for (const emoji of content.querySelectorAll(".emoji")) {
            emoji.replaceWith(`:${emoji.getAttribute("title") ?? ""}:`);
        }
    }
}
