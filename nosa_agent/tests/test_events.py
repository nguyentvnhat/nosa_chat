import threading

from sqlalchemy import Engine

from nosa_agent.events import TaskChange, TaskChangeHub, listen_forever, notify_task_changed

STREAM = 10
SECRET_STREAM = 20
ALICE = 1
BOB = 2


class FakeAccess:
    def can_view_stream(self, user_id: int, stream_id: int) -> bool:
        return stream_id != SECRET_STREAM or user_id == BOB

    def is_moderator(self, user_id: int) -> bool:
        return False


def test_hub_delivers_only_to_viewers_who_can_see_the_task() -> None:
    """AT-E2-07."""
    hub = TaskChangeHub(FakeAccess())
    received: dict[str, list[TaskChange]] = {"alice": [], "bob": [], "other_board": []}
    hub.subscribe(1, ALICE, received["alice"].append)
    unsubscribe_bob = hub.subscribe(1, BOB, received["bob"].append)
    hub.subscribe(2, BOB, received["other_board"].append)

    public = TaskChange(task_id=5, board_id=1, version=2, home_stream_id=STREAM)
    secret = TaskChange(task_id=6, board_id=1, version=2, home_stream_id=SECRET_STREAM)
    hub.publish(public)
    hub.publish(secret)
    assert received == {"alice": [public], "bob": [public, secret], "other_board": []}

    # Moving a task out of a channel tells those who could see it there.
    moved_away = TaskChange(5, 1, 3, home_stream_id=SECRET_STREAM, old_home_stream_id=STREAM)
    hub.publish(moved_away)
    assert received["alice"] == [public, moved_away]

    unsubscribe_bob()
    hub.publish(public)
    assert received["bob"] == [public, secret, moved_away]


def test_committed_changes_reach_the_listener(migrated_engine: Engine) -> None:
    """A change arrives once its transaction commits, and not before."""
    hub = TaskChangeHub(FakeAccess())
    received: list[TaskChange] = []
    arrived = threading.Event()

    def deliver(change: TaskChange) -> None:
        received.append(change)
        arrived.set()

    hub.subscribe(1, ALICE, deliver)
    conninfo = migrated_engine.url.set(drivername="postgresql").render_as_string(
        hide_password=False
    )
    threading.Thread(target=listen_forever, args=(conninfo, hub), daemon=True).start()

    rolled_back = TaskChange(task_id=4, board_id=1, version=1, home_stream_id=STREAM)
    committed = TaskChange(task_id=5, board_id=1, version=1, home_stream_id=STREAM)
    # The listener may not be listening yet; keep notifying until it hears one.
    for _ in range(50):
        with migrated_engine.connect() as connection:
            with connection.begin() as transaction:
                notify_task_changed(connection, rolled_back)
                transaction.rollback()
            with connection.begin():
                notify_task_changed(connection, committed)
        if arrived.wait(0.1):
            break
    assert received
    assert set(received) == {committed}
