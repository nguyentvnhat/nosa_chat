// The settings menu, which the task boards at /viec/ also show, so
// that both menus change together. It imports nothing that needs
// this app's state, since /viec/ is built separately.

import type {MessageKey} from "./i18n.ts";
import type {paths} from "./icon_paths.ts";
import {
    channels_url,
    organization_settings_url,
    settings_url,
    user_groups_url,
    users_url,
} from "./settings_link.ts";

// Values of a user's role in the API, as in permissions.ts.
const ROLE_ADMIN = 200;
const ROLE_GUEST = 600;

export type SettingsMenuLink = {
    href: string;
    icon: keyof typeof paths;
    label: MessageKey;
};

// The links to the settings pages at /cai-dat/: the organization's
// pages only for administrators, who may change them.
export function settings_page_links(role: number | undefined): SettingsMenuLink[] {
    const links: SettingsMenuLink[] = [
        {href: settings_url("profile"), icon: "settings", label: "personal_settings"},
    ];
    if (role !== ROLE_GUEST) {
        links.push(
            {href: channels_url(), icon: "hash", label: "manage_channels"},
            {href: user_groups_url(), icon: "users", label: "manage_user_groups"},
        );
    }
    if (role !== undefined && role <= ROLE_ADMIN) {
        links.push(
            {href: users_url(), icon: "users", label: "manage_users"},
            {
                href: organization_settings_url(),
                icon: "settings",
                label: "organization_settings",
            },
        );
    }
    return links;
}

// After the menu's separator; both open in a new tab.
export const help_links: SettingsMenuLink[] = [
    {href: "/huong-dan", icon: "list", label: "user_guide"},
    {href: "https://uway.asia", icon: "external", label: "about_uway_chat"},
];
