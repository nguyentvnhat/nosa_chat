// Changes to the server's rendered message HTML once it is on the
// page, as in the old web app's rendered_markdown.ts.

import {isValid, parseISO} from "date-fns";

import {format_global_time, utc_offset} from "./format.ts";
import {t} from "./i18n.ts";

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
