"use strict";

const assert = require("node:assert/strict");

const {zrequire} = require("./lib/namespace.cjs");
const {run_test} = require("./lib/test.cjs");

const permissions = zrequire("moi/permissions");

const ME = 1;
const OTHER = 2;
const MY_BOT = 3;
const MEMBERS = 10;
const ADMINS = 11;
const NOBODY = 12;

function make_state({role = 400, realm = {}, subscription = {}} = {}) {
    return {
        user_id: ME,
        users: new Map([
            [ME, {user_id: ME, role, is_bot: false}],
            [OTHER, {user_id: OTHER, role: 400, is_bot: false}],
            [MY_BOT, {user_id: MY_BOT, is_bot: true, bot_owner_id: ME}],
        ]),
        user_groups: [
            {id: MEMBERS, members: [ME, OTHER], direct_subgroup_ids: [ADMINS]},
            {id: ADMINS, members: [], direct_subgroup_ids: []},
            {id: NOBODY, members: [], direct_subgroup_ids: []},
        ],
        subscriptions: [
            {
                stream_id: 9,
                is_archived: false,
                can_delete_any_message_group: NOBODY,
                can_delete_own_message_group: NOBODY,
                ...subscription,
            },
        ],
        message_permissions: {
            allow_message_editing: true,
            message_content_edit_limit_seconds: 600,
            message_content_delete_limit_seconds: null,
            can_delete_any_message_group: ADMINS,
            can_delete_own_message_group: MEMBERS,
            ...realm,
        },
    };
}

function message(fields = {}) {
    return {
        sender_id: ME,
        type: "stream",
        stream_id: 9,
        timestamp: Date.now() / 1000,
        submessages: [],
        ...fields,
    };
}

run_test("is_user_in_setting_group", () => {
    const state = make_state();
    assert.ok(permissions.is_user_in_setting_group(state, MEMBERS, ME));
    assert.ok(!permissions.is_user_in_setting_group(state, ADMINS, ME));
    assert.ok(
        permissions.is_user_in_setting_group(
            state,
            {direct_members: [ME], direct_subgroups: []},
            ME,
        ),
    );
    assert.ok(
        permissions.is_user_in_setting_group(
            state,
            {direct_members: [], direct_subgroups: [MEMBERS]},
            ME,
        ),
    );
    // Guests don't get settings that can't include everyone.
    const guest = make_state({role: 600});
    assert.ok(permissions.has_permission(guest, MEMBERS));
    assert.ok(!permissions.has_permission(guest, MEMBERS, false));
});

run_test("can_edit_content", () => {
    const state = make_state();
    assert.ok(permissions.can_edit_content(state, message()));
    assert.ok(!permissions.can_edit_content(state, message({sender_id: OTHER})));
    assert.ok(!permissions.can_edit_content(state, message({submessages: [{}]})));
    assert.ok(!permissions.can_edit_content(state, message({timestamp: Date.now() / 1000 - 601})));
    assert.ok(
        permissions.can_edit_content(
            make_state({realm: {message_content_edit_limit_seconds: null}}),
            message({timestamp: 0}),
        ),
    );
    assert.ok(
        !permissions.can_edit_content(
            make_state({realm: {allow_message_editing: false}}),
            message(),
        ),
    );
    assert.ok(
        !permissions.can_edit_content(make_state({subscription: {is_archived: true}}), message()),
    );
});

run_test("can_delete", () => {
    const state = make_state();
    assert.ok(permissions.can_delete(state, message()));
    assert.ok(permissions.can_delete(state, message({sender_id: MY_BOT})));
    assert.ok(!permissions.can_delete(state, message({sender_id: OTHER})));
    assert.ok(
        permissions.can_delete(
            make_state({subscription: {can_delete_any_message_group: MEMBERS}}),
            message({sender_id: OTHER}),
        ),
    );
    assert.ok(
        permissions.can_delete(
            make_state({realm: {can_delete_any_message_group: MEMBERS}}),
            message({sender_id: OTHER}),
        ),
    );
    const no_own = make_state({realm: {can_delete_own_message_group: NOBODY}});
    assert.ok(!permissions.can_delete(no_own, message()));
    assert.ok(!permissions.can_delete(no_own, message({type: "private", stream_id: undefined})));
    assert.ok(
        permissions.can_delete(
            make_state({
                realm: {can_delete_own_message_group: NOBODY},
                subscription: {can_delete_own_message_group: MEMBERS},
            }),
            message(),
        ),
    );
    assert.ok(
        !permissions.can_delete(
            make_state({realm: {message_content_delete_limit_seconds: 60}}),
            message({timestamp: Date.now() / 1000 - 61}),
        ),
    );
    assert.ok(!permissions.can_delete(make_state({subscription: {is_archived: true}}), message()));
});
