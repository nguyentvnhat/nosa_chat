"""Entry point.

python -m nosa_agent migrate   # apply database migrations
python -m nosa_agent run       # listen for chat events (default)
python -m nosa_agent web       # serve the Việc web app's API
python -m nosa_agent summarize [--today]
                               # post yesterday's (or today's) summaries now
"""

import argparse
import logging
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

import uvicorn
from sqlalchemy import Engine

from nosa_agent.access import ZulipAccessChecker
from nosa_agent.ai import AIService, SecretBox
from nosa_agent.bot import Bot
from nosa_agent.chat_sync import ChatSync, RealmLanguage
from nosa_agent.commands import TIMEZONE
from nosa_agent.config import Config, ConfigError, load_config
from nosa_agent.daily_summary import DailySummarySender
from nosa_agent.events import TaskChangeHub, listen_forever
from nosa_agent.free_text import FreeText
from nosa_agent.listener import EventListener
from nosa_agent.notifications import DigestSender
from nosa_agent.reminders import ReminderSender
from nosa_agent.store import db
from nosa_agent.store.settings import DatabaseCheckpoint
from nosa_agent.web_api.app import create_app
from nosa_agent.web_api.auth import ZulipSessionAuthenticator
from nosa_agent.web_api.people import PeopleDirectory
from nosa_agent.zulip_api import ZulipClient

logger = logging.getLogger("nosa_agent")

# Built by `pnpm build` in nosa_agent/web_ui.
UI_DIR = Path(__file__).resolve().parents[2] / "web_ui" / "dist"


def ai_service(config: Config, engine: Engine) -> AIService:
    return AIService(engine.begin, SecretBox(config.secret_key) if config.secret_key else None)


def summary_sender(config: Config, engine: Engine) -> DailySummarySender:
    client = ZulipClient(config.zulip)
    return DailySummarySender(
        client,
        transaction=engine.begin,
        access=ZulipAccessChecker(client),
        ai=ai_service(config, engine),
        language=RealmLanguage(client),
    )


def summarize(config: Config, today: bool) -> None:
    """Posts the morning summaries without waiting for 8:00, as for a demo.

    A channel that already has its summary for the day gets no second one.
    """
    engine = db.make_engine(db.database_url(config.database))
    day = datetime.now(TIMEZONE).date()
    if not today:
        day -= timedelta(days=1)
    sent = summary_sender(config, engine).send_day(day)
    logger.info("Posted %d summaries of %s", sent, day.strftime("%d/%m/%Y"))


def run(config: Config) -> None:
    engine = db.make_engine(db.database_url(config.database))
    client = ZulipClient(config.zulip)
    bot = Bot(
        client,
        transaction=engine.begin,
        access=ZulipAccessChecker(client),
        language=lambda: listener.realm_default_language,
    )
    bot.free_text = FreeText(bot, ai_service(config, engine))
    bot.join_board_channels()
    listener = EventListener(client, DatabaseCheckpoint(engine), bot.handle)
    # Its own Zulip client, since it runs beside the listener's long polls.
    digest_client = ZulipClient(config.zulip)
    digests = DigestSender(
        digest_client,
        transaction=engine.begin,
        access=ZulipAccessChecker(digest_client),
        language=RealmLanguage(digest_client),
    )
    threading.Thread(target=digests.run_forever, daemon=True).start()
    reminder_client = ZulipClient(config.zulip)
    reminders = ReminderSender(
        reminder_client,
        transaction=engine.begin,
        access=ZulipAccessChecker(reminder_client),
        language=RealmLanguage(reminder_client),
        due_soon_lead=timedelta(hours=config.remind_before_due_hours),
    )
    threading.Thread(target=reminders.run_forever, daemon=True).start()
    summaries = summary_sender(config, engine)
    threading.Thread(target=summaries.run_forever, daemon=True).start()
    logger.info("Listening for events as %s", config.zulip.bot_email)
    listener.run_forever()


def serve_web(config: Config) -> None:
    url = db.database_url(config.database)
    engine = db.make_engine(url)
    client = ZulipClient(config.zulip)
    access = ZulipAccessChecker(client)
    hub = TaskChangeHub(access)
    conninfo = url.set(drivername="postgresql").render_as_string(hide_password=False)
    threading.Thread(target=listen_forever, args=(conninfo, hub), daemon=True).start()
    app = create_app(
        ZulipSessionAuthenticator(config.zulip.site),
        transaction=engine.begin,
        access=access,
        hub=hub,
        people=PeopleDirectory(client),
        chat=ChatSync(
            Bot(client, transaction=engine.begin, access=access, language=RealmLanguage(client))
        ),
        ui_dir=UI_DIR,
        due_soon_lead=timedelta(hours=config.remind_before_due_hours),
        ai=ai_service(config, engine),
    )
    logger.info("Serving the Việc web app on %s:%d", config.viec_host, config.viec_port)
    uvicorn.run(
        app,
        host=config.viec_host,
        port=config.viec_port,
        log_config=None,
        # Open event streams would otherwise keep the server from stopping.
        timeout_graceful_shutdown=5,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nosa_agent")
    parser.add_argument(
        "command", nargs="?", choices=["run", "migrate", "web", "summarize"], default="run"
    )
    parser.add_argument(
        "--today", action="store_true", help="summarize: today so far, instead of yesterday"
    )
    args = parser.parse_args(argv)

    try:
        config = load_config()
    except ConfigError as error:
        print(f"nosa_agent: {error}", file=sys.stderr)
        print("See nosa_agent/.env.example for the required variables.", file=sys.stderr)
        return 2

    logging.basicConfig(
        level=config.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # httpx logs every request URL at INFO, including long-poll noise.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logger.info("Starting with %r", config)

    if args.command == "migrate":
        db.upgrade(db.database_url(config.database))
        logger.info("Database is up to date")
        return 0
    try:
        if args.command == "web":
            serve_web(config)
        elif args.command == "summarize":
            summarize(config, args.today)
        else:
            run(config)
    except KeyboardInterrupt:
        logger.info("Stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
