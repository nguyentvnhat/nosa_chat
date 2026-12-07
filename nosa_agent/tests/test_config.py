import subprocess
import sys

import pytest

from nosa_agent.config import AIMode, ConfigError, load_config

VALID_ENV = {
    "NOSA_AGENT_DB_PASSWORD": "db-secret",
    "ZULIP_SITE": "http://localhost:9991/",
    "ZULIP_BOT_EMAIL": "tro-ly-bot@zulip.com",
    "ZULIP_BOT_API_KEY": "api-secret",
}


def test_defaults() -> None:
    config = load_config(VALID_ENV)
    assert config.database.name == "nosa_agent"
    assert config.database.user == "nosa_agent"
    assert config.database.port == 5432
    assert config.zulip.site == "http://localhost:9991"
    assert config.ai_mode is AIMode.OFF
    assert config.log_level == "INFO"
    assert config.viec_host == "127.0.0.1"
    assert config.viec_port == 9999
    assert config.remind_before_due_hours == 24


def test_missing_required_variables_are_all_reported() -> None:
    with pytest.raises(ConfigError) as error:
        load_config({})
    message = str(error.value)
    for name in VALID_ENV:
        assert f"{name} is not set" in message


def test_invalid_values_are_reported() -> None:
    env = {
        **VALID_ENV,
        "NOSA_AGENT_DB_PORT": "abc",
        "AI_MODE": "gpt",
        "NOSA_AGENT_LOG_LEVEL": "loud",
        "NOSA_VIEC_PORT": "web",
        "NOSA_REMIND_BEFORE_DUE_HOURS": "0",
    }
    with pytest.raises(ConfigError) as error:
        load_config(env)
    message = str(error.value)
    assert "NOSA_AGENT_DB_PORT must be a number" in message
    assert "AI_MODE must be one of off, local, cloud" in message
    assert "NOSA_AGENT_LOG_LEVEL must be one of" in message
    assert "NOSA_VIEC_PORT must be a number" in message
    assert "NOSA_REMIND_BEFORE_DUE_HOURS must be a whole number of hours" in message


def test_repr_hides_secrets() -> None:
    text = repr(load_config(VALID_ENV))
    assert "db-secret" not in text
    assert "api-secret" not in text
    assert "tro-ly-bot@zulip.com" in text


def test_main_exits_with_clear_message_when_config_is_missing() -> None:
    # AT-E1-02
    result = subprocess.run(
        [sys.executable, "-m", "nosa_agent"],
        env={"PATH": ""},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "ZULIP_BOT_API_KEY is not set" in result.stderr
    assert ".env.example" in result.stderr
