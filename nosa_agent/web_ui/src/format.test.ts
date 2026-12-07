import {describe, expect, it} from "vitest";

import {reminder_status} from "./format";

describe("reminder_status", () => {
    const now = new Date("2026-12-08T03:00:00Z");

    it("shows when a reminder went out", () => {
        expect(
            reminder_status(
                {
                    kind: "due_soon",
                    send_at: "2026-12-08T01:00:00Z",
                    sent_at: "2026-12-08T01:00:30Z",
                },
                now,
            ),
        ).toBe("Đã nhắc 08:00 08-12");
    });

    it("shows when a reminder will go out", () => {
        expect(
            reminder_status({kind: "overdue", send_at: "2026-12-09T10:00:00Z", sent_at: null}, now),
        ).toBe("Sẽ nhắc 17:00 09-12");
    });

    it("says a due reminder is on its way", () => {
        expect(
            reminder_status({kind: "start", send_at: "2026-12-08T01:00:00Z", sent_at: null}, now),
        ).toBe("Đang gửi");
    });
});
