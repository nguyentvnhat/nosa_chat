"""Configuration loaded from environment variables.

See nosa_agent/.env.example for every variable and its purpose.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum


class AIMode(Enum):
    """Where AI features may run (G4).

    Every AI feature must work with OFF and LOCAL; CLOUD is only allowed
    with the customer's written consent.
    """

    OFF = "off"
    LOCAL = "local"
    CLOUD = "cloud"


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class DatabaseConfig:
    name: str
    user: str
    password: str
    host: str
    port: int


@dataclass(frozen=True)
class ZulipConfig:
    site: str
    bot_email: str
    bot_api_key: str


@dataclass(frozen=True)
class Config:
    database: DatabaseConfig
    zulip: ZulipConfig
    ai_mode: AIMode
    log_level: str
    # The Việc web app listens on this address, behind the /viec/ proxy
    # of Zulip's nginx or ./tools/run-dev.  Only a container, whose
    # published port is the boundary, should listen beyond localhost.
    viec_host: str
    viec_port: int
    # How long before a deadline the assignee is reminded (E3-T03).
    remind_before_due_hours: int

    def __repr__(self) -> str:
        # Keep secrets out of logs and tracebacks.
        return (
            f"Config(database={self.database.user}@{self.database.host}:"
            f"{self.database.port}/{self.database.name}, zulip={self.zulip.bot_email}"
            f"@{self.zulip.site}, ai_mode={self.ai_mode.value}, log_level={self.log_level}, "
            f"viec_host={self.viec_host}, viec_port={self.viec_port}, "
            f"remind_before_due_hours={self.remind_before_due_hours})"
        )


REQUIRED_VARIABLES = (
    "NOSA_AGENT_DB_PASSWORD",
    "ZULIP_SITE",
    "ZULIP_BOT_EMAIL",
    "ZULIP_BOT_API_KEY",
)

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def load_config(environ: Mapping[str, str] | None = None) -> Config:
    """Builds the configuration, reporting every problem at once."""
    env = os.environ if environ is None else environ
    errors = [f"{name} is not set" for name in REQUIRED_VARIABLES if not env.get(name)]

    port_text = env.get("NOSA_AGENT_DB_PORT", "5432")
    if not port_text.isdigit():
        errors.append(f"NOSA_AGENT_DB_PORT must be a number, not {port_text!r}")

    viec_port_text = env.get("NOSA_VIEC_PORT", "9999")
    if not viec_port_text.isdigit():
        errors.append(f"NOSA_VIEC_PORT must be a number, not {viec_port_text!r}")

    remind_text = env.get("NOSA_REMIND_BEFORE_DUE_HOURS", "24")
    if not remind_text.isdigit() or int(remind_text) == 0:
        errors.append(
            f"NOSA_REMIND_BEFORE_DUE_HOURS must be a whole number of hours, not {remind_text!r}"
        )

    ai_mode_text = env.get("AI_MODE", AIMode.OFF.value)
    try:
        ai_mode = AIMode(ai_mode_text)
    except ValueError:
        choices = ", ".join(mode.value for mode in AIMode)
        errors.append(f"AI_MODE must be one of {choices}, not {ai_mode_text!r}")

    log_level = env.get("NOSA_AGENT_LOG_LEVEL", "INFO").upper()
    if log_level not in LOG_LEVELS:
        errors.append(f"NOSA_AGENT_LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}")

    if errors:
        raise ConfigError("Invalid configuration:\n" + "\n".join(f"  - {e}" for e in errors))

    return Config(
        database=DatabaseConfig(
            name=env.get("NOSA_AGENT_DB_NAME", "nosa_agent"),
            user=env.get("NOSA_AGENT_DB_USER", "nosa_agent"),
            password=env["NOSA_AGENT_DB_PASSWORD"],
            host=env.get("NOSA_AGENT_DB_HOST", "localhost"),
            port=int(port_text),
        ),
        zulip=ZulipConfig(
            site=env["ZULIP_SITE"].rstrip("/"),
            bot_email=env["ZULIP_BOT_EMAIL"],
            bot_api_key=env["ZULIP_BOT_API_KEY"],
        ),
        ai_mode=ai_mode,
        log_level=log_level,
        viec_host=env.get("NOSA_VIEC_HOST", "127.0.0.1"),
        viec_port=int(viec_port_text),
        remind_before_due_hours=int(remind_text),
    )
