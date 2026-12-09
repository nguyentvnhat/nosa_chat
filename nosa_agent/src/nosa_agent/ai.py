"""AI for Agent features, configured once for the whole organization (ADR-016).

AI only adds to features: `AIService.complete` returns None when AI is
off, not configured, or the provider fails, and every feature then
works as it does without AI (G4).

Two API styles cover the providers we consider: OpenAI's chat
completions, which OpenAI, Gemini, DeepSeek, Ollama and vLLM all
offer, and Anthropic's messages.  The API key is stored encrypted, and
neither it nor any prompt or answer is ever logged.
"""

import base64
import enum
import hashlib
import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Connection, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nosa_agent.store.models import AgentSetting, AIUsage

logger = logging.getLogger(__name__)

SETTINGS_KEY = "ai"
# Reasoning models think before answering, which takes time and counts
# toward the output tokens: DeepSeek spends 2,000-4,000 tokens on a daily
# summary before writing its answer.
TIMEOUT_SECONDS = 60.0
MAX_OUTPUT_TOKENS = 8192
ANTHROPIC_VERSION = "2023-06-01"
# Provider error bodies can be long; keep enough to say what went wrong.
MAX_ERROR_LENGTH = 300


class AIMode(enum.Enum):
    """Where AI may run (G4).

    Every AI feature must work with OFF and LOCAL; CLOUD is only allowed
    with the customer's written consent.
    """

    OFF = "off"
    # A model on the organization's own servers.
    LOCAL = "local"
    CLOUD = "cloud"


class AIProviderKind(enum.Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"


class AIError(Exception):
    pass


class AISettingsError(Exception):
    pass


class SecretBox:
    """Encrypts secrets stored in the database with NOSA_SECRET_KEY."""

    def __init__(self, secret: str) -> None:
        key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
        self.fernet = Fernet(key)

    def encrypt(self, value: str) -> str:
        return self.fernet.encrypt(value.encode()).decode()

    def decrypt(self, token: str) -> str:
        try:
            return self.fernet.decrypt(token.encode()).decode()
        except InvalidToken as error:
            raise AISettingsError(
                "The stored API key cannot be decrypted; was NOSA_SECRET_KEY changed?"
            ) from error


@dataclass(frozen=True)
class AISettings:
    mode: AIMode = AIMode.OFF
    provider: AIProviderKind = AIProviderKind.OPENAI
    base_url: str = ""
    model: str = ""
    api_key: str = ""
    # The customer agreed in writing to send data to a cloud provider (G4).
    cloud_consent: bool = False

    def __repr__(self) -> str:
        # Keep the API key out of logs and tracebacks.
        return (
            f"AISettings(mode={self.mode.value}, provider={self.provider.value}, "
            f"base_url={self.base_url!r}, model={self.model!r}, "
            f"cloud_consent={self.cloud_consent})"
        )

    @property
    def api_key_hint(self) -> str | None:
        """The end of the API key, so admins can tell which key is saved."""
        return f"••••{self.api_key[-4:]}" if self.api_key else None

    def check(self) -> None:
        """Raises AISettingsError unless these settings can be used."""
        if self.mode is AIMode.OFF:
            return
        if not self.base_url.startswith(("http://", "https://")):
            raise AISettingsError("base_url must start with http:// or https://")
        if not self.model.strip():
            raise AISettingsError("model is required")
        if self.mode is AIMode.CLOUD:
            if not self.cloud_consent:
                raise AISettingsError("cloud mode needs the customer's written consent")
            if not self.api_key:
                raise AISettingsError("cloud mode needs an API key")


class AnswerCutOffError(ValueError):
    """The answer reached MAX_OUTPUT_TOKENS, so it is incomplete or empty."""


def _complete_openai(
    http: httpx.Client, settings: AISettings, system: str, prompt: str
) -> tuple[str, dict[str, Any]]:
    headers = {"Authorization": f"Bearer {settings.api_key}"} if settings.api_key else {}
    messages = [{"role": "system", "content": system}] if system else []
    messages.append({"role": "user", "content": prompt})
    response = http.post(
        f"{settings.base_url.rstrip('/')}/chat/completions",
        headers=headers,
        json={"model": settings.model, "messages": messages, "max_tokens": MAX_OUTPUT_TOKENS},
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    data = response.json()
    usage = data.get("usage") or {}
    if data["choices"][0].get("finish_reason") == "length":
        raise AnswerCutOffError
    return str(data["choices"][0]["message"]["content"]), {
        "input_tokens": usage.get("prompt_tokens"),
        "output_tokens": usage.get("completion_tokens"),
    }


def _complete_anthropic(
    http: httpx.Client, settings: AISettings, system: str, prompt: str
) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {
        "model": settings.model,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        body["system"] = system
    response = http.post(
        f"{settings.base_url.rstrip('/')}/v1/messages",
        headers={"x-api-key": settings.api_key, "anthropic-version": ANTHROPIC_VERSION},
        json=body,
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    data = response.json()
    usage = data.get("usage") or {}
    if data.get("stop_reason") == "max_tokens":
        raise AnswerCutOffError
    text = "".join(block["text"] for block in data["content"] if block.get("type") == "text")
    return text, {
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
    }


PROVIDERS = {
    AIProviderKind.OPENAI: _complete_openai,
    AIProviderKind.ANTHROPIC: _complete_anthropic,
}


def _provider_message(response: httpx.Response) -> str:
    """The message in OpenAI's and Anthropic's {"error": {"message": ...}} bodies."""
    try:
        message = response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return response.text[:MAX_ERROR_LENGTH]
    return str(message)[:MAX_ERROR_LENGTH]


def _describe(error: Exception) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        return f"HTTP {error.response.status_code}: {_provider_message(error.response)}"
    if isinstance(error, httpx.TimeoutException):
        return "The provider did not answer in time"
    if isinstance(error, httpx.HTTPError):
        return f"Cannot reach the provider: {type(error).__name__}"
    if isinstance(error, AnswerCutOffError):
        return f"The answer was cut off at {MAX_OUTPUT_TOKENS} tokens"
    return f"Unexpected answer from the provider: {type(error).__name__}"


class AIService:
    def __init__(
        self,
        transaction: Callable[[], AbstractContextManager[Connection]],
        secret_box: SecretBox | None,
        http: httpx.Client | None = None,
    ) -> None:
        self.transaction = transaction
        # None when NOSA_SECRET_KEY is not set: API keys cannot be saved.
        self.secret_box = secret_box
        self.http = http or httpx.Client()

    def settings(self) -> AISettings:
        with self.transaction() as connection:
            stored = connection.execute(
                select(AgentSetting.value).where(AgentSetting.key == SETTINGS_KEY)
            ).scalar_one_or_none()
        if stored is None:
            return AISettings()
        api_key = ""
        if stored.get("api_key_encrypted") and self.secret_box is not None:
            api_key = self.secret_box.decrypt(stored["api_key_encrypted"])
        return AISettings(
            mode=AIMode(stored["mode"]),
            provider=AIProviderKind(stored["provider"]),
            base_url=stored["base_url"],
            model=stored["model"],
            api_key=api_key,
            cloud_consent=stored["cloud_consent"],
        )

    def resolve(self, changes: AISettings, api_key: str | None) -> AISettings:
        """`changes` with the saved API key, unless `api_key` replaces it.

        An empty `api_key` removes the key.
        """
        if api_key is None:
            api_key = self.settings().api_key
        return replace(changes, api_key=api_key.strip())

    def save(self, settings: AISettings, updated_by: int) -> None:
        settings.check()
        encrypted = None
        if settings.api_key:
            if self.secret_box is None:
                raise AISettingsError("NOSA_SECRET_KEY must be set to save an API key")
            encrypted = self.secret_box.encrypt(settings.api_key)
        value = {
            "mode": settings.mode.value,
            "provider": settings.provider.value,
            "base_url": settings.base_url.strip(),
            "model": settings.model.strip(),
            "api_key_encrypted": encrypted,
            "cloud_consent": settings.cloud_consent,
        }
        statement = pg_insert(AgentSetting).values(
            key=SETTINGS_KEY, value=value, updated_by=updated_by
        )
        statement = statement.on_conflict_do_update(
            index_elements=[AgentSetting.key],
            set_={"value": value, "updated_by": updated_by, "updated_at": "now()"},
        )
        with self.transaction() as connection:
            connection.execute(statement)
        logger.info("User %d changed the AI settings to %r", updated_by, settings)

    def call(
        self,
        settings: AISettings,
        feature: str,
        system: str,
        prompt: str,
        user_id: int | None = None,
    ) -> str:
        """Asks the provider, recording the call in ai_usage; raises AIError."""
        if settings.mode is AIMode.OFF:
            raise AIError("AI is off")
        try:
            settings.check()
        except AISettingsError as error:
            raise AIError(str(error)) from error
        usage: dict[str, Any] = {}
        error_text = None
        try:
            text, usage = PROVIDERS[settings.provider](self.http, settings, system, prompt)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            error_text = _describe(error)
        with self.transaction() as connection:
            connection.execute(
                insert(AIUsage).values(
                    feature=feature,
                    user_zulip_id=user_id,
                    provider=settings.provider.value,
                    model=settings.model,
                    input_tokens=usage.get("input_tokens"),
                    output_tokens=usage.get("output_tokens"),
                    ok=error_text is None,
                    error=error_text,
                )
            )
        if error_text is not None:
            logger.warning("AI call for %s failed: %s", feature, error_text)
            raise AIError(error_text)
        return text

    def complete(
        self, feature: str, system: str, prompt: str, user_id: int | None = None
    ) -> str | None:
        """The provider's answer, or None when features must do without AI."""
        try:
            settings = self.settings()
        except AISettingsError:
            logger.exception("Cannot read the AI settings")
            return None
        if settings.mode is AIMode.OFF:
            return None
        try:
            return self.call(settings, feature, system, prompt, user_id)
        except AIError:
            return None
