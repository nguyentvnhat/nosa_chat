from typing import Any

from nosa_agent.web_api.app import PersonOut
from nosa_agent.web_api.people import CACHE_SECONDS, PeopleDirectory


class FakeClient:
    def __init__(self) -> None:
        self.calls = 0

    def get_users(self) -> list[dict[str, Any]]:
        self.calls += 1
        return [
            {"user_id": 1, "full_name": "Nguyễn Lan", "avatar_url": "/a/1", "is_active": True},
            {"user_id": 2, "full_name": "Trợ lý", "is_active": True, "is_bot": True},
            {"user_id": 3, "full_name": "Đã nghỉ", "is_active": False},
        ]


def test_people_are_active_users_cached_for_a_minute() -> None:
    client = FakeClient()
    now = [0.0]
    directory = PeopleDirectory(client, clock=lambda: now[0])  # type: ignore[arg-type]
    expected = [
        PersonOut(user_id=1, full_name="Nguyễn Lan", avatar_url="/a/1"),
        PersonOut(user_id=2, full_name="Trợ lý", avatar_url=None, is_bot=True),
    ]
    assert directory() == expected
    now[0] = CACHE_SECONDS - 1
    assert directory() == expected
    assert client.calls == 1
    now[0] = CACHE_SECONDS
    directory()
    assert client.calls == 2
