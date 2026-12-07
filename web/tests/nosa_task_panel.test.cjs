"use strict";

const assert = require("node:assert/strict");

const {zrequire} = require("./lib/namespace.cjs");
const {run_test} = require("./lib/test.cjs");

const nosa_task_panel = zrequire("nosa_task_panel");

run_test("format_due", () => {
    // 2026-12-10 08:30 in Vietnam (UTC+7), a Thursday.
    const now = new Date("2026-12-10T01:30:00Z");

    assert.equal(
        nosa_task_panel.format_due(new Date("2026-12-10T10:00:00Z"), now),
        "translated: 17:00 today",
    );
    // Late on the same Vietnamese day, though already the next day in UTC.
    assert.equal(
        nosa_task_panel.format_due(new Date("2026-12-10T16:30:00Z"), now),
        "translated: 23:30 today",
    );
    assert.equal(nosa_task_panel.format_due(new Date("2026-12-10T17:00:00Z"), now), "T6 11/12");
    assert.equal(nosa_task_panel.format_due(new Date("2026-12-13T03:00:00Z"), now), "CN 13/12");
    assert.equal(nosa_task_panel.format_due(new Date("2026-12-04T03:00:00Z"), now), "T6 04/12");
});
