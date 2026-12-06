import asyncio
import re
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection

from nosa_agent.domain import TaskService, TaskSnapshot
from nosa_agent.events import TaskChange, TaskChangeHub
from nosa_agent.web_api.app import API_PREFIX, create_app, server_sent_events
from nosa_agent.web_api.auth import ZulipSessionAuthenticator

SITE = "http://zulip.test"
STREAM = 10
SECRET_STREAM = 20
ALICE = 1
BOB = 2
MODERATOR = 5
SESSIONS = {"alice-session": ALICE, "bob-session": BOB}
CSRF = "csrf-secret"


class FakeAccess:
    def can_view_stream(self, user_id: int, stream_id: int) -> bool:
        return stream_id == STREAM or user_id == BOB

    def is_moderator(self, user_id: int) -> bool:
        return user_id == MODERATOR


def fake_zulip(request: httpx.Request) -> httpx.Response:
    """Zulip's GET /json/users/me, knowing the sessions in SESSIONS."""
    assert request.url == f"{SITE}/json/users/me"
    cookie = request.headers.get("cookie", "")
    match = re.fullmatch(r"(?:__Host-)?sessionid=(.+)", cookie)
    user_id = SESSIONS.get(match.group(1)) if match else None
    if user_id is None:
        return httpx.Response(401, json={"result": "error", "code": "UNAUTHORIZED"})
    return httpx.Response(
        200, json={"result": "success", "user_id": user_id, "full_name": "Alice", "role": 400}
    )


@pytest.fixture
def service(connection: Connection) -> TaskService:
    return TaskService(connection, FakeAccess())


@pytest.fixture
def hub() -> TaskChangeHub:
    return TaskChangeHub(FakeAccess())


@pytest.fixture
def client(connection: Connection, hub: TaskChangeHub) -> TestClient:
    @contextmanager
    def transaction() -> Iterator[Connection]:
        with connection.begin_nested():
            yield connection

    authenticator = ZulipSessionAuthenticator(
        SITE, httpx.Client(transport=httpx.MockTransport(fake_zulip))
    )
    app = create_app(authenticator, transaction=transaction, access=FakeAccess(), hub=hub)
    return TestClient(app, base_url="http://chat.test")


def log_in(client: TestClient, session: str = "alice-session") -> None:
    client.cookies.set("sessionid", session)
    client.cookies.set("csrftoken", CSRF)


def make_task(service: TaskService, stream_id: int, title: str = "Gửi báo giá") -> TaskSnapshot:
    board_id = service.get_or_create_stream_board(BOB, stream_id, "Bảng")
    task, _ = service.create_task(
        BOB, board_id=board_id, title=title, home_stream_id=stream_id, assignee_zulip_id=BOB
    )
    return task


def test_every_route_requires_a_session(client: TestClient) -> None:
    """AT-E2-03."""
    assert isinstance(client.app, FastAPI)
    endpoints = [
        (method.upper(), path)
        for path, operations in client.app.openapi()["paths"].items()
        for method in operations
    ]
    assert len(endpoints) >= 5
    endpoints.append(("GET", f"{API_PREFIX}/openapi.json"))
    for method, template in endpoints:
        assert template.startswith(API_PREFIX)
        path = re.sub(r"\{[^}]+\}", "1", template)
        for cookies in ({}, {"sessionid": "expired"}):
            client.cookies.clear()
            for name, value in cookies.items():
                client.cookies.set(name, value)
            response = client.request(method, path, json={"expected_version": 1})
            assert response.status_code == 401, (method, path, cookies)
            assert response.json() == {"code": "UNAUTHORIZED", "msg": "Not logged in"}

    # FastAPI's unauthenticated documentation pages are turned off.
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_production_cookie_names(client: TestClient) -> None:
    client.cookies.set("__Host-sessionid", "alice-session")
    client.cookies.set("__Host-csrftoken", CSRF)
    response = client.get(f"{API_PREFIX}/me")
    assert response.status_code == 200
    assert response.json() == {
        "user_id": ALICE,
        "full_name": "Alice",
        "role": 400,
        "csrf_token": CSRF,
    }


def test_task_in_invisible_channel_is_not_found(client: TestClient, service: TaskService) -> None:
    """AT-E2-04: the answer is the same as for a task that does not exist."""
    secret = make_task(service, SECRET_STREAM)
    log_in(client)
    response = client.get(f"{API_PREFIX}/tasks/{secret.id}")
    missing = client.get(f"{API_PREFIX}/tasks/{secret.id + 1000}")
    assert response.status_code == missing.status_code == 404
    assert response.json() == missing.json() == {"code": "NOT_FOUND", "msg": "Not found"}

    response = client.get(f"{API_PREFIX}/boards/{secret.board_id}/tasks")
    assert response.status_code == 404
    response = client.post(
        f"{API_PREFIX}/tasks/{secret.id}/complete",
        json={"expected_version": secret.version},
        headers={"X-CSRFToken": CSRF},
    )
    assert response.status_code == 404


def test_get_task(client: TestClient, service: TaskService) -> None:
    task = make_task(service, STREAM)
    log_in(client)
    response = client.get(f"{API_PREFIX}/tasks/{task.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["number"] == task.number
    assert body["title"] == "Gửi báo giá"
    assert body["topic_name"] == f"#{task.number} Gửi báo giá"
    assert body["version"] == task.version


def test_board_tasks_are_paginated(client: TestClient, service: TaskService) -> None:
    tasks = [make_task(service, STREAM, f"Việc {i}") for i in range(5)]
    log_in(client)
    url = f"{API_PREFIX}/boards/{tasks[0].board_id}/tasks"

    first = client.get(url, params={"limit": 2}).json()
    assert [item["id"] for item in first["items"]] == [tasks[0].id, tasks[1].id]
    assert first["has_more"] is True
    last = client.get(url, params={"offset": 4, "limit": 2}).json()
    assert [item["id"] for item in last["items"]] == [tasks[4].id]
    assert last["has_more"] is False

    response = client.get(url, params={"limit": 1000})
    assert response.status_code == 400
    assert response.json()["code"] == "BAD_REQUEST"


def test_changes_need_the_csrf_token(client: TestClient, service: TaskService) -> None:
    task = make_task(service, STREAM)
    log_in(client, "bob-session")
    url = f"{API_PREFIX}/tasks/{task.id}/complete"
    body = {"expected_version": task.version}

    for headers in (
        {},
        {"X-CSRFToken": "wrong"},
        {"X-CSRFToken": CSRF, "Origin": "https://evil.test"},
    ):
        response = client.post(url, json=body, headers=headers)
        assert response.status_code == 403, headers
        assert response.json()["code"] == "CSRF_FAILED"
    assert service.get_task(BOB, task.id).status == "active"

    response = client.post(
        url, json=body, headers={"X-CSRFToken": CSRF, "Origin": "http://chat.test"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "done"


def test_errors_have_one_shape(client: TestClient, service: TaskService) -> None:
    task = make_task(service, STREAM)
    headers = {"X-CSRFToken": CSRF}

    log_in(client, "alice-session")
    response = client.post(
        f"{API_PREFIX}/tasks/{task.id}/complete",
        json={"expected_version": task.version},
        headers=headers,
    )
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"

    log_in(client, "bob-session")
    response = client.post(
        f"{API_PREFIX}/tasks/{task.id}/complete",
        json={"expected_version": task.version - 1},
        headers=headers,
    )
    assert response.status_code == 409
    assert response.json()["code"] == "VERSION_CONFLICT"

    response = client.post(f"{API_PREFIX}/tasks/{task.id}/reopen", json={}, headers=headers)
    assert response.status_code == 400
    assert response.json() == {
        "code": "BAD_REQUEST",
        "msg": "body.expected_version: Field required",
    }

    response = client.post(
        f"{API_PREFIX}/tasks/{task.id}/reopen",
        json={"expected_version": task.version},
        headers=headers,
    )
    assert response.status_code == 400
    assert response.json()["code"] == "BAD_REQUEST"

    response = client.get(f"{API_PREFIX}/nothing-here")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_complete_and_reopen(client: TestClient, service: TaskService) -> None:
    task = make_task(service, STREAM)
    log_in(client, "bob-session")
    headers = {"X-CSRFToken": CSRF}
    done = client.post(
        f"{API_PREFIX}/tasks/{task.id}/complete",
        json={"expected_version": task.version},
        headers=headers,
    ).json()
    assert done["status"] == "done"
    assert done["done_at"] is not None
    reopened = client.post(
        f"{API_PREFIX}/tasks/{task.id}/reopen",
        json={"expected_version": done["version"]},
        headers=headers,
    ).json()
    assert reopened["status"] == "active"
    assert reopened["column_id"] == task.column_id


def test_openapi_document(client: TestClient) -> None:
    log_in(client)
    document = client.get(f"{API_PREFIX}/openapi.json").json()
    assert f"{API_PREFIX}/tasks/{{task_id}}" in document["paths"]
    assert f"{API_PREFIX}/openapi.json" not in document["paths"]


def test_board_events_in_invisible_channel_are_not_found(
    client: TestClient, service: TaskService
) -> None:
    """AT-E2-07: no stream at all for a board the user cannot see."""
    secret = make_task(service, SECRET_STREAM)
    log_in(client)
    response = client.get(f"{API_PREFIX}/boards/{secret.board_id}/events")
    assert response.status_code == 404
    assert response.json() == {"code": "NOT_FOUND", "msg": "Not found"}


def test_board_events_stream_task_changes() -> None:
    change = TaskChange(task_id=7, board_id=3, version=2, home_stream_id=STREAM)
    unsubscribed = []

    async def collect() -> list[str]:
        changes: asyncio.Queue[TaskChange] = asyncio.Queue()
        changes.put_nowait(change)
        disconnected = iter([False, True])

        async def is_disconnected() -> bool:
            return next(disconnected)

        return [
            chunk
            async for chunk in server_sent_events(
                changes, is_disconnected, lambda: unsubscribed.append(True)
            )
        ]

    assert asyncio.run(collect()) == [
        "retry: 2000\n\n",
        'event: task\ndata: {"task_id": 7, "board_id": 3, "version": 2}\n\n',
    ]
    assert unsubscribed == [True]
