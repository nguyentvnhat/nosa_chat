"""Entry point: python -m nosa_agent."""

import logging
import sys

from nosa_agent.config import ConfigError, load_config

logger = logging.getLogger("nosa_agent")


def main() -> int:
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
    logger.info("Starting with %r", config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
