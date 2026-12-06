"""REST API of the Việc web app, served under /viec/api/ (ADR-009).

Every route needs a valid Zulip session (AT-E2-03), including the
OpenAPI document.  Tasks in channels the user cannot see answer 404, so
their existence does not leak (G8, AT-E2-04).

Open boards follow changes through server-sent events (E2-T04).

Errors always have the shape {"code": "...", "msg": "..."}; the web UI
shows a translated message by `code`.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import Connection
from starlette.exceptions import HTTPException

from nosa_agent.domain import (
    AccessChecker,
    DomainError,
    InvalidChangeError,
    NotFoundError,
    NotVisibleError,
    PermissionDeniedError,
    ReadOnlyError,
    TaskService,
    TaskSnapshot,
    VersionConflictError,
)
from nosa_agent.events import TaskChange, TaskChangeHub
from nosa_agent.web_api.auth import (
    CsrfError,
    NotAuthenticatedError,
    WebUser,
    ZulipSessionAuthenticator,
    check_csrf,
)

API_PREFIX = "/viec/api"
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
# Keeps proxies from closing an idle event stream.
KEEPALIVE_SECONDS = 15.0

# Ordered so that subclasses come before their base classes.
DOMAIN_ERRORS: tuple[tuple[type[DomainError], int, str], ...] = (
    (NotVisibleError, 404, "NOT_FOUND"),
    (NotFoundError, 404, "NOT_FOUND"),
    (PermissionDeniedError, 403, "FORBIDDEN"),
    (VersionConflictError, 409, "VERSION_CONFLICT"),
    (ReadOnlyError, 409, "READ_ONLY"),
    (InvalidChangeError, 400, "BAD_REQUEST"),
    (DomainError, 400, "BAD_REQUEST"),
)


class ApiError(Exception):
    def __init__(self, status: int, code: str, msg: str) -> None:
        super().__init__(msg)
        self.status = status
        self.code = code
        self.msg = msg


def error_response(status: int, code: str, msg: str) -> JSONResponse:
    return JSONResponse({"code": code, "msg": msg}, status_code=status)


class UserOut(BaseModel):
    user_id: int
    full_name: str
    role: int
    csrf_token: str


class TaskOut(BaseModel):
    id: int
    number: int
    board_id: int
    column_id: int
    title: str
    assignee_zulip_id: int | None
    priority: str
    start_at: datetime | None
    due_at: datetime | None
    status: str
    home_stream_id: int
    topic_name: str
    done_at: datetime | None
    version: int

    @classmethod
    def of(cls, task: TaskSnapshot) -> "TaskOut":
        return cls.model_validate(task, from_attributes=True)


class TaskPage(BaseModel):
    items: list[TaskOut]
    offset: int
    limit: int
    has_more: bool


class VersionIn(BaseModel):
    """The task version the user last saw (ADR-012)."""

    expected_version: int


@dataclass(frozen=True)
class Services:
    authenticator: ZulipSessionAuthenticator
    transaction: Callable[[], AbstractContextManager[Connection]]
    access: AccessChecker
    hub: TaskChangeHub


def _services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


def current_user(request: Request) -> WebUser:
    try:
        user = _services(request).authenticator.authenticate(request.cookies)
    except NotAuthenticatedError as error:
        raise ApiError(401, "UNAUTHORIZED", "Not logged in") from error
    try:
        check_csrf(request.method, request.headers, user)
    except CsrfError as error:
        raise ApiError(403, "CSRF_FAILED", str(error)) from error
    return user


def task_service(request: Request) -> Iterator[TaskService]:
    services = _services(request)
    with services.transaction() as connection:
        yield TaskService(connection, services.access)


User = Annotated[WebUser, Depends(current_user)]
Service = Annotated[TaskService, Depends(task_service)]

# Declared on the router so that no route can skip authentication.
router = APIRouter(prefix=API_PREFIX, dependencies=[Depends(current_user)])


@router.get("/openapi.json", include_in_schema=False)
def openapi(request: Request) -> dict[str, Any]:
    document: dict[str, Any] = request.app.openapi()
    return document


@router.get("/me")
def me(user: User) -> UserOut:
    return UserOut.model_validate(user, from_attributes=True)


@router.get("/boards/{board_id}/tasks")
def board_tasks(
    board_id: int,
    user: User,
    service: Service,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> TaskPage:
    tasks, has_more = service.list_board_tasks(user.user_id, board_id, offset=offset, limit=limit)
    return TaskPage(
        items=[TaskOut.of(task) for task in tasks],
        offset=offset,
        limit=limit,
        has_more=has_more,
    )


async def server_sent_events(
    changes: "asyncio.Queue[TaskChange]",
    is_disconnected: Callable[[], Awaitable[bool]],
    unsubscribe: Callable[[], None],
) -> AsyncIterator[str]:
    try:
        yield "retry: 2000\n\n"
        while not await is_disconnected():
            try:
                change = await asyncio.wait_for(changes.get(), KEEPALIVE_SECONDS)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
                continue
            yield f"event: task\ndata: {json.dumps(change.to_json())}\n\n"
    finally:
        unsubscribe()


@router.get("/boards/{board_id}/events", response_class=StreamingResponse)
async def board_events(board_id: int, request: Request, user: User) -> StreamingResponse:
    """Server-sent `task` events, one per change to a task on the board.

    Each event's data is {"task_id", "board_id", "version"}; fetch the
    task to see what changed.  A task the user can no longer see then
    answers 404.
    """
    services = _services(request)
    with services.transaction() as connection:
        TaskService(connection, services.access).require_board_view(user.user_id, board_id)

    loop = asyncio.get_running_loop()
    changes: asyncio.Queue[TaskChange] = asyncio.Queue()

    def deliver(change: TaskChange) -> None:
        # Called from the listener thread.
        loop.call_soon_threadsafe(changes.put_nowait, change)

    unsubscribe = services.hub.subscribe(board_id, user.user_id, deliver)

    return StreamingResponse(
        server_sent_events(changes, request.is_disconnected, unsubscribe),
        media_type="text/event-stream",
        # Tells nginx not to buffer the stream.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/tasks/{task_id}")
def get_task(task_id: int, user: User, service: Service) -> TaskOut:
    return TaskOut.of(service.get_task(user.user_id, task_id))


@router.post("/tasks/{task_id}/complete")
def complete_task(task_id: int, body: VersionIn, user: User, service: Service) -> TaskOut:
    return TaskOut.of(
        service.complete_task(user.user_id, task_id, expected_version=body.expected_version)
    )


@router.post("/tasks/{task_id}/reopen")
def reopen_task(task_id: int, body: VersionIn, user: User, service: Service) -> TaskOut:
    return TaskOut.of(
        service.reopen_task(user.user_id, task_id, expected_version=body.expected_version)
    )


def create_app(
    authenticator: ZulipSessionAuthenticator,
    transaction: Callable[[], AbstractContextManager[Connection]],
    access: AccessChecker,
    hub: TaskChangeHub,
) -> FastAPI:
    app = FastAPI(
        title="Uway Chat Việc API",
        # The OpenAPI document is served by the router, behind authentication.
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )
    app.state.services = Services(authenticator, transaction, access, hub)
    app.include_router(router)

    @app.exception_handler(ApiError)
    def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
        return error_response(error.status, error.code, error.msg)

    @app.exception_handler(DomainError)
    def handle_domain_error(request: Request, error: DomainError) -> JSONResponse:
        for error_class, status, code in DOMAIN_ERRORS:
            if isinstance(error, error_class):
                if error_class in (NotVisibleError, NotFoundError):
                    # The domain's message names the channel; keep it to ourselves.
                    return error_response(status, code, "Not found")
                return error_response(status, code, str(error))
        raise AssertionError("DOMAIN_ERRORS ends with DomainError")

    @app.exception_handler(RequestValidationError)
    def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        return error_response(400, "BAD_REQUEST", f"{where}: {first['msg']}")

    @app.exception_handler(HTTPException)
    def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
        code = "NOT_FOUND" if error.status_code == 404 else "BAD_REQUEST"
        return error_response(error.status_code, code, str(error.detail))

    return app
