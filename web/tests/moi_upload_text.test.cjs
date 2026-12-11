"use strict";

const assert = require("node:assert/strict");

const {zrequire} = require("./lib/namespace.cjs");
const {run_test} = require("./lib/test.cjs");

const {insert_block, insert_inline, replace_syntax, upload_placeholder, upload_syntax} =
    zrequire("moi/upload_text");

// The text is written with `|` for the cursor.
function state(text_representation) {
    const cursor = text_representation.indexOf("|");
    return {text: text_representation.replace("|", ""), start: cursor, end: cursor};
}

function show({text, start}) {
    return text.slice(0, start) + "|" + text.slice(start);
}

run_test("upload_placeholder", () => {
    assert.equal(upload_placeholder("a.png"), "[Đang tải lên a.png…]()");
});

run_test("upload_syntax", () => {
    assert.equal(
        upload_syntax("a.png", "/user_uploads/1/a.png", "image/png"),
        "![a.png](/user_uploads/1/a.png)",
    );
    assert.equal(
        upload_syntax("a.mp3", "/user_uploads/1/a.mp3", "audio/mpeg"),
        "![a.mp3](/user_uploads/1/a.mp3)",
    );
    assert.equal(
        upload_syntax("[a].pdf", "/user_uploads/1/a.pdf", "application/pdf"),
        "[a.pdf](/user_uploads/1/a.pdf)",
    );
    // SVG is not thumbnailed by the server, so it is linked.
    assert.equal(
        upload_syntax("a.svg", "/user_uploads/1/a.svg", "image/svg+xml"),
        "[a.svg](/user_uploads/1/a.svg)",
    );
});

run_test("insert_block", () => {
    assert.equal(show(insert_block(state("|"), "X")), "X\n|");
    assert.equal(show(insert_block(state("abc|"), "X")), "abc\nX\n|");
    assert.equal(show(insert_block(state("abc\n|"), "X")), "abc\nX\n|");
    assert.equal(show(insert_block(state("ab|c"), "X")), "ab\nX\n|c");
    assert.equal(show(insert_block(state("ab|\nc"), "X")), "ab\nX|\nc");
    assert.equal(show(insert_block(state("ab|c"), "X", 2)), "ab\n\nX\n\n|c");
    // A selection is replaced.
    assert.equal(show(insert_block({text: "abcd", start: 1, end: 3}, "X")), "a\nX\n|d");
});

run_test("insert_inline", () => {
    assert.equal(show(insert_inline(state("|"), "X")), "X |");
    assert.equal(show(insert_inline(state("abc|"), "X")), "abc X |");
    assert.equal(show(insert_inline(state("abc |def"), "X")), "abc X |def");
    assert.equal(show(insert_inline(state("abc| def"), "X")), "abc X| def");
    assert.equal(show(insert_inline(state("abc\n|"), "X ")), "abc\nX |");
    // A selection is replaced.
    assert.equal(show(insert_inline({text: "abcd", start: 1, end: 3}, "X")), "a X |d");
});

run_test("replace_syntax", () => {
    assert.equal(replace_syntax(state("abc|"), "[x]()", "Y"), undefined);
    // Cursor after the placeholder stays after the same text.
    assert.equal(show(replace_syntax(state("[x]() ab|"), "[x]()", "Y")), "Y ab|");
    // Cursor before the placeholder does not move.
    assert.equal(show(replace_syntax(state("a|b [x]()"), "[x]()", "Y")), "a|b Y");
    // Cursor inside the placeholder moves after it.
    assert.equal(show(replace_syntax(state("a [x|]() b"), "[x]()", "Y")), "a Y| b");
    // Only the first placeholder is replaced.
    assert.equal(show(replace_syntax(state("[x]() [x]()|"), "[x]()", "")), " [x]()|");
});
