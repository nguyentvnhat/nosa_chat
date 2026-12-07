from typing import Any

from django.conf import settings
from typing_extensions import override

from zerver.actions.user_settings import do_change_full_name
from zerver.lib.management import ZulipBaseCommand
from zerver.models.realms import get_realm
from zerver.models.users import get_system_bot

# Uway Chat's names for the system bots that users meet, by what they
# do.  The system bots are shared by every organization on a server,
# so running this once per server renames them everywhere.
NOSA_SYSTEM_BOT_NAMES = {
    "NOTIFICATION_BOT": "Thông báo",
    "WELCOME_BOT": "Chào mừng",
    "EMAIL_GATEWAY_BOT": "Cổng email",
}


class Command(ZulipBaseCommand):
    help = """Give the system bots Uway Chat's Vietnamese names.  Safe to run again."""

    @override
    def handle(self, *args: Any, **options: Any) -> None:
        internal_realm = get_realm(settings.SYSTEM_BOT_REALM)
        for var_name, name in NOSA_SYSTEM_BOT_NAMES.items():
            bot = get_system_bot(getattr(settings, var_name), internal_realm.id)
            if bot.full_name == name:
                continue
            print(f"{bot.delivery_email}: {bot.full_name} -> {name}")
            do_change_full_name(bot, name, None, notify=False)
