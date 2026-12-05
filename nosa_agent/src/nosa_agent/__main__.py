"""Entry point.

python -m nosa_agent migrate   # apply database migrations
python -m nosa_agent run       # listen for chat events (default)
python -m nosa_agent web       # serve the Việc web app's API
"""

import argparse
import logging
import sys

import uvicorn

from nosa_agent.access import ZulipAccessChecker
from nosa_agent.bot import Bot
from nosa_agent.config import Config, ConfigError, load_config
from nosa_agent.listener import EventListener
from nosa_agent.store import db
from nosa_agent.store.settings import DatabaseCheckpoint
from nosa_agent.web_api.app import create_app
from nosa_agent.web_api.auth import ZulipSessionAuthenticator
from nosa_agent.zulip_api import ZulipClient

logger = logging.getLogger("nosa_agent")


def run(config: Config) -> None:
    engine = db.make_engine(db.database_url(config.database))
    client = ZulipClient(config.zulip)
    bot = Bot(
        client,
        transaction=engine.begin,
        access=ZulipAccessChecker(client),
        language=lambda: listener.realm_default_language,
    )
    listener = EventListener(client, DatabaseCheckpoint(engine), bot.handle)
    logger.info("Listening for events as %s", config.zulip.bot_email)
    listener.run_forever()


def serve_web(config: Config) -> None:
    engine = db.make_engine(db.database_url(config.database))
    app = create_app(
        ZulipSessionAuthenticator(config.zulip.site),
        transaction=engine.begin,
        access=ZulipAccessChecker(ZulipClient(config.zulip)),
    )
    logger.info("Serving the Việc web app on port %d", config.viec_port)
    uvicorn.run(app, host="127.0.0.1", port=config.viec_port, log_config=None)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nosa_agent")
    parser.add_argument("command", nargs="?", choices=["run", "migrate", "web"], default="run")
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
        else:
            run(config)
    except KeyboardInterrupt:
        logger.info("Stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
