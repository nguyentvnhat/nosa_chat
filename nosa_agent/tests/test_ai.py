import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest
from sqlalchemy import Connection, select

from nosa_agent.ai import (
    AIError,
    AIMode,
    AIProviderKind,
    AIService,
    AISettings,
    AISettingsError,
    SecretBox,
)
from nosa_agent.store.models import AgentSetting, AIUsage

API_KEY = "sk-test-0123456789abcd"
BOX_KEY = "test-box-key"
ADMIN = 3

OPENAI = AISettings(
    mode=AIMode.CLOUD,
    provider=AIProviderKind.OPENAI,
    base_url="https://api.openai.test/v1/",
    model="gpt-test",
    api_key=API_KEY,
    cloud_consent=True,
)
ANTHROPIC = AISettings(
    mode=AIMode.CLOUD,
    provider=AIProviderKind.ANTHROPIC,
    base_url="https://api.anthropic.test",
    model="claude-test",
    api_key=API_KEY,
    cloud_consent=True,
)
LOCAL = AISettings(
    mode=AIMode.LOCAL,
    provider=AIProviderKind.OPENAI,
    base_url="http://ollama.internal:11434/v1",
    model="qwen-test",
)

Handler = Callable[[httpx.Request], httpx.Response]


def openai_answer(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"role": "assistant", "content": "Xin chào"}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 3},
        },
    )


def make_service(
    connection: Connection, handler: Handler, secret: str | None = BOX_KEY
) -> AIService:
    @contextmanager
    def transaction() -> Iterator[Connection]:
        with connection.begin_nested():
            yield connection

    return AIService(
        transaction,
        SecretBox(secret) if secret is not None else None,
        httpx.Client(transport=httpx.MockTransport(handler)),
    )


def usage_rows(connection: Connection) -> list[tuple[str, str, int | None, bool, str | None]]:
    return [
        (row.feature, row.model, row.input_tokens, row.ok, row.error)
        for row in connection.execute(select(AIUsage).order_by(AIUsage.id))
    ]


def test_off_by_default_and_never_calls(connection: Connection) -> None:
    """AT-E3-01."""

    def fail(request: httpx.Request) -> httpx.Response:
        raise AssertionError("AI is off")

    ai = make_service(connection, fail)
    assert ai.settings() == AISettings()
    assert ai.complete("digest", "", "Tóm tắt") is None
    assert usage_rows(connection) == []


def test_openai_compatible_call(connection: Connection) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return openai_answer(request)

    ai = make_service(connection, handler)
    ai.save(OPENAI, updated_by=ADMIN)
    assert ai.complete("digest", "Bạn là trợ lý.", "Tóm tắt", user_id=1) == "Xin chào"
    [request] = requests
    assert request.url == "https://api.openai.test/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {API_KEY}"
    body = json.loads(request.content)
    assert body["model"] == "gpt-test"
    assert body["messages"] == [
        {"role": "system", "content": "Bạn là trợ lý."},
        {"role": "user", "content": "Tóm tắt"},
    ]
    assert usage_rows(connection) == [("digest", "gpt-test", 12, True, None)]


def test_anthropic_call(connection: Connection) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": "Xin chào"}],
                "usage": {"input_tokens": 9, "output_tokens": 2},
            },
        )

    ai = make_service(connection, handler)
    ai.save(ANTHROPIC, updated_by=ADMIN)
    assert ai.complete("digest", "Bạn là trợ lý.", "Tóm tắt") == "Xin chào"
    [request] = requests
    assert request.url == "https://api.anthropic.test/v1/messages"
    assert request.headers["x-api-key"] == API_KEY
    body = json.loads(request.content)
    assert body["system"] == "Bạn là trợ lý."
    assert body["messages"] == [{"role": "user", "content": "Tóm tắt"}]
    assert usage_rows(connection) == [("digest", "claude-test", 9, True, None)]


def test_local_model_needs_no_key(connection: Connection) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return openai_answer(request)

    ai = make_service(connection, handler, secret=None)
    ai.save(LOCAL, updated_by=ADMIN)
    assert ai.complete("digest", "", "Tóm tắt") == "Xin chào"
    assert "authorization" not in requests[0].headers


@pytest.mark.parametrize(
    "handler",
    [
        lambda request: httpx.Response(500, text="overloaded"),
        lambda request: httpx.Response(200, json={"unexpected": True}),
        lambda request: httpx.Response(200, text="not json"),
    ],
)
def test_provider_failure_means_no_ai(connection: Connection, handler: Handler) -> None:
    """AT-E3-03a: features carry on as if AI were off."""
    ai = make_service(connection, handler)
    ai.save(OPENAI, updated_by=ADMIN)
    assert ai.complete("digest", "", "Tóm tắt") is None
    [(_, _, _, ok, error)] = usage_rows(connection)
    assert not ok
    assert error


@pytest.mark.parametrize(
    ("settings", "answer"),
    [
        (
            "openai",
            {
                "choices": [{"message": {"content": ""}, "finish_reason": "length"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 8192},
            },
        ),
        (
            "anthropic",
            {
                "content": [{"type": "text", "text": '{"headline": "Nhat Nguyen yêu cầu'}],
                "stop_reason": "max_tokens",
                "usage": {"input_tokens": 10, "output_tokens": 8192},
            },
        ),
    ],
)
def test_answer_cut_off_means_no_ai(
    connection: Connection, settings: str, answer: dict[str, Any]
) -> None:
    """Reasoning models can spend every token thinking and answer nothing."""
    ai = make_service(connection, lambda request: httpx.Response(200, json=answer))
    ai.save(OPENAI if settings == "openai" else ANTHROPIC, updated_by=ADMIN)
    assert ai.complete("daily_summary", "", "Tóm tắt") is None
    [(_, _, _, ok, error)] = usage_rows(connection)
    assert (ok, error) == (False, "The answer was cut off at 8192 tokens")


def test_timeout_means_no_ai(connection: Connection) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    ai = make_service(connection, handler)
    ai.save(OPENAI, updated_by=ADMIN)
    assert ai.complete("digest", "", "Tóm tắt") is None
    with pytest.raises(AIError, match="did not answer in time"):
        ai.call(OPENAI, "connection_test", "", "OK?")


def test_api_key_is_encrypted_and_never_logged(
    connection: Connection, caplog: pytest.LogCaptureFixture
) -> None:
    """AT-E3-03b."""
    caplog.set_level(logging.DEBUG)
    ai = make_service(connection, lambda request: httpx.Response(401, text="bad key"))
    ai.save(OPENAI, updated_by=ADMIN)
    ai.complete("digest", "", "Tóm tắt")
    stored = connection.execute(
        select(AgentSetting.value).where(AgentSetting.key == "ai")
    ).scalar_one()
    assert API_KEY not in json.dumps(stored)
    assert API_KEY not in caplog.text
    assert API_KEY not in repr(ai.settings())
    assert ai.settings().api_key == API_KEY
    assert ai.settings().api_key_hint == "••••abcd"


def test_changed_secret_cannot_read_the_key(connection: Connection) -> None:
    make_service(connection, openai_answer, "old").save(OPENAI, updated_by=ADMIN)
    ai = make_service(connection, openai_answer, "new")
    with pytest.raises(AISettingsError, match="NOSA_SECRET_KEY"):
        ai.settings()
    assert ai.complete("digest", "", "Tóm tắt") is None


def test_saving_a_key_needs_the_secret(connection: Connection) -> None:
    ai = make_service(connection, openai_answer, secret=None)
    with pytest.raises(AISettingsError, match="NOSA_SECRET_KEY"):
        ai.save(OPENAI, updated_by=ADMIN)


@pytest.mark.parametrize(
    ("settings", "problem"),
    [
        (AISettings(mode=AIMode.LOCAL, model="m"), "base_url"),
        (AISettings(mode=AIMode.LOCAL, base_url="http://x", model=" "), "model"),
        (AISettings(mode=AIMode.CLOUD, base_url="https://x", model="m", api_key="k"), "consent"),
        (
            AISettings(mode=AIMode.CLOUD, base_url="https://x", model="m", cloud_consent=True),
            "API key",
        ),
    ],
)
def test_invalid_settings_are_not_saved(
    connection: Connection, settings: AISettings, problem: str
) -> None:
    """AT-E3-03."""
    ai = make_service(connection, openai_answer)
    with pytest.raises(AISettingsError, match=problem):
        ai.save(settings, updated_by=ADMIN)
    assert ai.settings() == AISettings()


def test_resolve_keeps_or_replaces_the_key(connection: Connection) -> None:
    ai = make_service(connection, openai_answer)
    ai.save(OPENAI, updated_by=ADMIN)
    changes = AISettings(mode=AIMode.OFF)
    assert ai.resolve(changes, None).api_key == API_KEY
    assert ai.resolve(changes, " new-key ").api_key == "new-key"
    assert ai.resolve(changes, "").api_key == ""
