"""Entry point.

python -m nosa_agent migrate   # apply database migrations
python -m nosa_agent run       # listen for chat events (default)
"""

import argparse
import logging
import sys

from nosa_agent.config import Config, ConfigError, load_config
from nosa_agent.listener import Event, EventListener
from nosa_agent.store import db
from nosa_agent.store.settings import DatabaseCheckpoint
from nosa_agent.zulip_api import ZulipClient

logger = logging.getLogger("nosa_agent")


def handle_event(event: Event) -> None:
    # Commands arrive with E1-T05; log only the event type, never content.
    logger.debug("Received %s event", event.get("type"))


def run(config: Config) -> None:
    engine = db.make_engine(db.database_url(config.database))
    listener = EventListener(ZulipClient(config.zulip), DatabaseCheckpoint(engine), handle_event)
    logger.info("Listening for events as %s", config.zulip.bot_email)
    listener.run_forever()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nosa_agent")
    parser.add_argument("command", nargs="?", choices=["run", "migrate"], default="run")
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
        run(config)
    except KeyboardInterrupt:
        logger.info("Stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
