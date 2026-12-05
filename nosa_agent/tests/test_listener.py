import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from nosa_agent.config import ZulipConfig
from nosa_agent.listener import EventListener, is_visible_to_bot
from nosa_agent.zulip_api import BadEventQueueError, ZulipClient, ZulipError

BOT_ID = 99
CONFIG = ZulipConfig(site="http://zulip.test", bot_email="bot@zulip.test", bot_api_key="key")


def stream_message(message_id: int) -> dict[str, Any]:
    return {"id": message_id, "type": "stream", "content": "x", "display_recipient": "general"}


def direct_message(message_id: int, recipient_ids: list[int]) -> dict[str, Any]:
    return {
        "id": message_id,
        "type": "private",
        "content": "x",
        "display_recipient": [{"id": user_id} for user_id in recipient_ids],
    }


class MemoryCheckpoint:
    def __init__(self, value: int | None = None) -> None:
        self.value = value

    def get(self) -> int | None:
        return self.value

    def set(self, message_id: int) -> None:
        self.value = message_id


class FakeZulip:
    """Serves scripted responses in place of a Zulip server."""

    def __init__(self) -> None:
        self.registrations = 0
        self.event_batches: list[list[dict[str, Any]] | Exception] = []
        self.history: list[dict[str, Any]] = []

    def get_own_user(self) -> dict[str, Any]:
        return {"user_id": BOT_ID}

    def register(self, event_types: Any) -> dict[str, Any]:
        self.registrations += 1
        return {
            "queue_id": f"queue-{self.registrations}",
            "last_event_id": -1,
            "realm_default_language": "vi",
        }

    def get_events(self, queue_id: str, last_event_id: int) -> list[dict[str, Any]]:
        batch = self.event_batches.pop(0)
        if isinstance(batch, Exception):
            raise batch
        return batch

    def get_messages_after(self, anchor: int, limit: int) -> list[dict[str, Any]]:
        return [m for m in self.history if m["id"] > anchor][:limit]


def make_listener(
    fake: FakeZulip, checkpoint: MemoryCheckpoint, handler: Callable[[Any], None]
) -> tuple[EventListener, list[float]]:
    sleeps: list[float] = []
    listener = EventListener(fake, checkpoint, handler, sleep=sleeps.append)  # type: ignore[arg-type]
    return listener, sleeps


def message_event(event_id: int, message: dict[str, Any]) -> dict[str, Any]:
    return {"id": event_id, "type": "message", "message": message}


def test_reregisters_and_backfills_after_queue_expiry() -> None:
    # AT-E1-08
    fake = FakeZulip()
    checkpoint = MemoryCheckpoint()
    seen: list[int] = []
    listener, _ = make_listener(fake, checkpoint, lambda e: seen.append(e["message"]["id"]))

    fake.event_batches = [
        [message_event(0, stream_message(10))],
        BadEventQueueError("BAD_EVENT_QUEUE_ID", "Bad event queue ID"),
        [message_event(0, stream_message(13))],
    ]
    # Messages 11 and 12 arrive while the queue is gone.
    fake.history = [stream_message(10), stream_message(11), stream_message(12)]

    listener.poll_once()
    listener.poll_once()
    assert listener.queue_id is None
    listener.poll_once()

    assert fake.registrations == 2
    assert seen == [10, 11, 12, 13]
    assert checkpoint.value == 13


def test_network_errors_back_off_and_recover() -> None:
    fake = FakeZulip()
    seen: list[int] = []
    listener, sleeps = make_listener(
        fake, MemoryCheckpoint(), lambda e: seen.append(e["message"]["id"])
    )
    fake.event_batches = [
        httpx.ConnectError("down"),
        ZulipError("RATE_LIMIT_HIT", "slow down"),
        [message_event(0, stream_message(5))],
    ]
    for _ in range(3):
        listener.poll_once()
    assert sleeps == [1.0, 2.0]
    assert seen == [5]
    assert listener.retry_delay == 1.0


def test_handler_failure_does_not_stop_the_listener() -> None:
    fake = FakeZulip()
    checkpoint = MemoryCheckpoint()
    seen: list[int] = []

    def handler(event: dict[str, Any]) -> None:
        if event["message"]["id"] == 1:
            raise RuntimeError("boom")
        seen.append(event["message"]["id"])

    listener, _ = make_listener(fake, checkpoint, handler)
    fake.event_batches = [
        [message_event(0, stream_message(1)), message_event(1, stream_message(2))]
    ]
    listener.poll_once()
    assert seen == [2]
    assert checkpoint.value == 2


def test_drops_direct_messages_between_other_people() -> None:
    # AT-E1-09
    fake = FakeZulip()
    seen: list[int] = []
    listener, _ = make_listener(fake, MemoryCheckpoint(), lambda e: seen.append(e["message"]["id"]))
    fake.event_batches = [
        [
            message_event(0, direct_message(1, [5, 6])),
            message_event(1, direct_message(2, [5, BOT_ID])),
            message_event(2, stream_message(3)),
        ]
    ]
    listener.poll_once()
    assert seen == [2, 3]


def test_non_message_events_are_visible() -> None:
    assert is_visible_to_bot({"type": "reaction"}, BOT_ID)


def mock_client(handle: Callable[[httpx.Request], httpx.Response]) -> ZulipClient:
    return ZulipClient(CONFIG, httpx.Client(transport=httpx.MockTransport(handle)))


def test_client_sends_auth_and_json_encoded_params() -> None:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"result": "success", "queue_id": "q1", "last_event_id": 7})

    assert mock_client(handle).register(["message"])["queue_id"] == "q1"
    [request] = requests
    assert request.url == "http://zulip.test/api/v1/register"
    assert request.headers["authorization"].startswith("Basic ")
    form = dict(item.split("=", 1) for item in request.content.decode().split("&"))
    assert json.loads(httpx.QueryParams(f"x={form['event_types']}")["x"]) == ["message"]
    capabilities = json.loads(httpx.QueryParams(f"x={form['client_capabilities']}")["x"])
    # The server rejects registrations without this field.
    assert capabilities["notification_settings_null"] is False
    assert capabilities["archived_channels"] is True


def test_client_maps_bad_queue_error() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"result": "error", "code": "BAD_EVENT_QUEUE_ID", "msg": "Bad"}
        )

    with pytest.raises(BadEventQueueError):
        mock_client(handle).get_events("q1", 0)


def test_client_raises_other_errors() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"result": "error", "code": "UNAUTHORIZED", "msg": "No"})

    with pytest.raises(ZulipError) as error:
        mock_client(handle).send_stream_message(1, "t", "c")
    assert error.value.code == "UNAUTHORIZED"
