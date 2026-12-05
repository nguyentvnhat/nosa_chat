"""Authentication of Việc web app requests by the Zulip session (ADR-011).

The Việc app is served under /viec/ on Zulip's domain, so browsers send
Zulip's cookies with every request.  We ask Zulip whom the session
belongs to on every request, without caching, so that logging out of
Zulip, or being deactivated, takes effect immediately (AT-E2-02).  The
session cookie is only ever forwarded to Zulip; it is never stored or
logged.

Requests that change data must also send Zulip's CSRF token in the
X-CSRFToken header.  Zulip's CSRF cookie is HttpOnly, so the app gets
the token from GET /viec/api/me.  See docs/nosa/viec-auth.md.
"""

import hmac
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

# Production servers use the __Host- prefixed names.
SESSION_COOKIES = ("__Host-sessionid", "sessionid")
CSRF_COOKIES = ("__Host-csrftoken", "csrftoken")
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class NotAuthenticatedError(Exception):
    pass


class CsrfError(Exception):
    pass


@dataclass(frozen=True)
class WebUser:
    user_id: int
    full_name: str
    role: int
    csrf_token: str


def _first_cookie(cookies: Mapping[str, str], names: tuple[str, ...]) -> tuple[str, str] | None:
    for name in names:
        value = cookies.get(name)
        if value:
            return name, value
    return None


class ZulipSessionAuthenticator:
    def __init__(self, site: str, http: httpx.Client | None = None) -> None:
        self.url = f"{site}/json/users/me"
        self.http = http or httpx.Client()

    def authenticate(self, cookies: Mapping[str, str]) -> WebUser:
        session = _first_cookie(cookies, SESSION_COOKIES)
        if session is None:
            raise NotAuthenticatedError("No Zulip session cookie")
        name, value = session
        response = self.http.get(self.url, headers={"Cookie": f"{name}={value}"}, timeout=10.0)
        if response.status_code == httpx.codes.UNAUTHORIZED:
            raise NotAuthenticatedError("The Zulip session is not valid")
        response.raise_for_status()
        user = response.json()
        csrf = _first_cookie(cookies, CSRF_COOKIES)
        return WebUser(
            user_id=int(user["user_id"]),
            full_name=str(user["full_name"]),
            role=int(user["role"]),
            csrf_token=csrf[1] if csrf is not None else "",
        )


def check_csrf(method: str, headers: Mapping[str, str], user: WebUser) -> None:
    """Rejects cross-site requests that would change data.

    `headers` must look up names case-insensitively.
    """
    if method in SAFE_METHODS:
        return
    token = headers.get("x-csrftoken", "")
    if not user.csrf_token or not hmac.compare_digest(token, user.csrf_token):
        raise CsrfError("Missing or wrong CSRF token")
    origin = headers.get("origin")
    if origin is not None and urlsplit(origin).netloc != headers.get("host"):
        raise CsrfError("Cross-origin request")
