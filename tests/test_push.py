"""Tests for the push channel on the client side (client/core/push.py, ServerApi.open_push).

The listener is tested twice: with fake connections (reconnecting, pauses, stopping) and against
a real server process, where a message must arrive in well under a second instead of waiting
for the next poll, also after the server was restarted.
"""

import secrets
import threading
import time

import pytest

from client.core.api import ServerApi, ServerUnreachable
from client.core.messenger import Messenger
from client.core.push import PushListener
from client.core.storage import FAST_KDF_FOR_TESTS, LocalStore
from common.identity import Identity
from common.protocol import PUSH_NEW_PACKET
from tests.helpers import free_port, running_server

PASSWORD = secrets.token_urlsafe(16)


class FakeConnection:
    """Delivers the given messages, then waits until closed (like an idle real connection)."""

    def __init__(self, messages=(), stay_open=True) -> None:
        self.messages = list(messages)
        self.stay_open = stay_open
        self.closed = threading.Event()

    def __enter__(self):
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def __iter__(self):
        yield from self.messages
        if self.stay_open:
            self.closed.wait()

    def close(self) -> None:
        self.closed.set()


class Recorder:
    def __init__(self) -> None:
        self.count = 0
        self.changed = threading.Condition()

    def __call__(self) -> None:
        with self.changed:
            self.count += 1
            self.changed.notify_all()

    def wait_for(self, count: int, timeout: float = 5) -> bool:
        with self.changed:
            return self.changed.wait_for(lambda: self.count >= count, timeout)


@pytest.fixture
def listeners():
    started = []

    def _make(*args, **kwargs) -> PushListener:
        listener = PushListener(*args, **kwargs)
        started.append(listener)
        listener.start()
        return listener

    yield _make
    for listener in started:
        listener.stop()


# --- With fake connections ---


def test_connecting_asks_for_one_sync_to_catch_up(listeners):
    signals = Recorder()
    listeners(lambda: FakeConnection(), signals)

    assert signals.wait_for(1)
    time.sleep(0.1)
    assert signals.count == 1


def test_every_new_packet_signal_asks_for_a_sync(listeners):
    signals = Recorder()
    listeners(lambda: FakeConnection([PUSH_NEW_PACKET, PUSH_NEW_PACKET]), signals)

    assert signals.wait_for(3)  # catch-up + two signals


def test_unknown_messages_are_ignored(listeners):
    signals = Recorder()
    listeners(lambda: FakeConnection(["hello", "{}"]), signals)

    signals.wait_for(1)
    time.sleep(0.1)
    assert signals.count == 1


def test_lost_connection_is_opened_again(listeners):
    opened = []

    def open_connection():
        opened.append(FakeConnection(stay_open=len(opened) >= 1))
        return opened[-1]

    signals = Recorder()
    listeners(open_connection, signals, first_retry=0.01)

    assert signals.wait_for(2)
    assert len(opened) == 2


class RecordingWake(threading.Event):
    """Records the pauses the listener asks for instead of sleeping; stops it after `enough`."""

    def __init__(self, enough: int, on_enough):
        super().__init__()
        self.requested: list[float] = []
        self._enough = enough
        self._on_enough = on_enough

    def wait(self, timeout=None) -> bool:
        self.requested.append(timeout)
        if len(self.requested) >= self._enough:
            self._on_enough()
        return False


def test_pause_between_failed_attempts_grows_up_to_the_limit():
    def unreachable():
        raise ServerUnreachable("offline")

    listener = PushListener(unreachable, Recorder(), first_retry=1, max_retry=8)
    wake = RecordingWake(enough=6, on_enough=listener._stopping.set)
    listener._wake = wake
    listener.start()
    listener._thread.join(5)

    assert wake.requested == [1, 2, 4, 8, 8, 8]


def test_reconnect_drops_the_connection_and_opens_a_new_one_at_once(listeners):
    opened = []

    def open_connection():
        opened.append(FakeConnection())
        return opened[-1]

    signals = Recorder()
    listener = listeners(open_connection, signals, first_retry=60)
    signals.wait_for(1)

    listener.reconnect()

    assert signals.wait_for(2, timeout=2)  # no 60 s pause
    assert opened[0].closed.is_set()


def test_stop_closes_the_connection_and_ends_the_thread(listeners):
    connection = FakeConnection()
    signals = Recorder()
    listener = listeners(lambda: connection, signals)
    signals.wait_for(1)

    listener.stop()

    assert connection.closed.is_set()
    assert not listener._thread.is_alive()


def test_stop_does_not_wait_for_the_retry_pause(listeners):
    def unreachable():
        raise ServerUnreachable("offline")

    listener = listeners(unreachable, Recorder(), first_retry=60)
    time.sleep(0.05)

    started = time.monotonic()
    listener.stop()

    assert time.monotonic() - started < 1


# --- Against a real server ---


def _user(path, base_url) -> Messenger:
    store = LocalStore.create(path, PASSWORD, Identity.generate(), base_url, kdf=FAST_KDF_FOR_TESTS)
    return Messenger(store, ServerApi(store.identity(), base_url=store.server_url()))


def test_message_arrives_within_a_second_through_the_push_channel(tmp_path, listeners):
    with running_server(tmp_path) as (base_url, _):
        alice = _user(tmp_path / "alice.db", base_url)
        bob = _user(tmp_path / "bob.db", base_url)
        alice.add_contact(bob.share_code())
        signals = Recorder()
        listener = listeners(bob.open_push, signals)
        assert listener.connected.wait(5)
        signals.wait_for(1)  # catch-up after connecting

        sent_at = time.monotonic()
        alice.send_text(bob.my_id, "Cześć, od razu!")
        assert signals.wait_for(2, timeout=1)
        bob.sync()

        assert time.monotonic() - sent_at < 1
        assert [c.user_id for c in bob.requests()] == [alice.my_id]


def test_listener_reconnects_after_the_server_restarts(tmp_path, listeners):
    port = free_port()
    with running_server(tmp_path, port=port) as (base_url, _):
        alice = _user(tmp_path / "alice.db", base_url)
        bob = _user(tmp_path / "bob.db", base_url)
        alice.add_contact(bob.share_code())
        signals = Recorder()
        listener = listeners(bob.open_push, signals, first_retry=0.1, max_retry=0.5)
        assert listener.connected.wait(5)

    with running_server(tmp_path, port=port):
        assert listener.connected.wait(10)
        before = signals.count
        alice.send_text(bob.my_id, "Po restarcie")
        assert signals.wait_for(before + 1, timeout=2)


def test_push_channel_to_a_dead_address_reports_server_unreachable(tmp_path):
    api = ServerApi(Identity.generate(), base_url=f"http://127.0.0.1:{free_port()}")

    with pytest.raises(ServerUnreachable):
        api.open_push()
