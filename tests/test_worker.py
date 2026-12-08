"""Tests for client/gui/worker.py: background operations and their errors."""

import pytest

from client.core.messenger import NotAContact
from client.gui import texts
from client.gui.worker import MessengerWorker


class FakeMessenger:
    """Stands in for Messenger; records which thread did the work."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def send_text(self, user_id: str, text: str) -> str:
        self.calls.append(("send_text", user_id, text))
        return "ok"

    def block(self, user_id: str) -> None:
        raise NotAContact("x")

    def sync(self) -> None:
        raise RuntimeError("unexpected bug")


@pytest.fixture
def worker():
    worker = MessengerWorker(FakeMessenger())
    yield worker
    worker.stop()


def test_operation_result_comes_back_through_a_signal(qtbot, worker):
    with qtbot.waitSignal(worker.done) as signal:
        worker.submit("send_text", "bob", "hej")
    assert signal.args == ["send_text", "ok"]


def test_known_error_comes_back_as_polish_text(qtbot, worker):
    with qtbot.waitSignal(worker.failed) as signal:
        worker.submit("block", "bob")
    assert signal.args == ["block", texts.error_text(NotAContact("x"))]


def test_unexpected_error_does_not_kill_the_worker(qtbot, worker):
    with qtbot.waitSignal(worker.failed) as signal:
        worker.submit("sync")
    assert signal.args == ["sync", texts.GENERIC_ERROR]
    with qtbot.waitSignal(worker.done):
        worker.submit("send_text", "bob", "nadal działa")


def test_only_listed_operations_can_be_run(worker):
    with pytest.raises(ValueError, match="not allowed"):
        worker.submit("close")
