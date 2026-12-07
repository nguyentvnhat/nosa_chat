"""The organization's people, as the Việc web app shows them."""

import time
from collections.abc import Callable

from nosa_agent.web_api.app import PersonOut
from nosa_agent.zulip_api import ZulipClient

CACHE_SECONDS = 60.0


class PeopleDirectory:
    """Active users from Zulip, bots included, refreshed at most once a minute."""

    def __init__(self, client: ZulipClient, clock: Callable[[], float] = time.monotonic) -> None:
        self.client = client
        self.clock = clock
        self._fetched_at: float | None = None
        self._people: list[PersonOut] = []

    def __call__(self) -> list[PersonOut]:
        now = self.clock()
        if self._fetched_at is None or now - self._fetched_at >= CACHE_SECONDS:
            self._people = [
                PersonOut(
                    user_id=int(user["user_id"]),
                    full_name=str(user["full_name"]),
                    avatar_url=user.get("avatar_url"),
                    is_bot=bool(user.get("is_bot")),
                )
                for user in self.client.get_users()
                if user.get("is_active")
            ]
            self._fetched_at = now
        return self._people
