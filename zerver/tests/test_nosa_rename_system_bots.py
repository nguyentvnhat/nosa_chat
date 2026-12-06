from django.conf import settings
from django.core.management import call_command

from zerver.lib.test_classes import ZulipTestCase
from zerver.lib.test_helpers import stdout_suppressed
from zerver.management.commands.nosa_rename_system_bots import NOSA_SYSTEM_BOT_NAMES
from zerver.models import RealmAuditLog
from zerver.models.realm_audit_logs import AuditLogEventType
from zerver.models.realms import get_realm
from zerver.models.users import get_system_bot


class NosaRenameSystemBotsTest(ZulipTestCase):
    def test_renames_system_bots_once(self) -> None:
        internal_realm = get_realm(settings.SYSTEM_BOT_REALM)
        with stdout_suppressed():
            call_command("nosa_rename_system_bots")
        for var_name, name in NOSA_SYSTEM_BOT_NAMES.items():
            bot = get_system_bot(getattr(settings, var_name), internal_realm.id)
            self.assertEqual(bot.full_name, name)

        renames = RealmAuditLog.objects.filter(
            event_type=AuditLogEventType.USER_FULL_NAME_CHANGED
        ).count()
        with stdout_suppressed():
            call_command("nosa_rename_system_bots")
        self.assertEqual(
            RealmAuditLog.objects.filter(
                event_type=AuditLogEventType.USER_FULL_NAME_CHANGED
            ).count(),
            renames,
        )
