"""Shared test configuration."""

import pytest

from client.gui.self_test import use_offscreen_platform

# GUI tests run without showing windows on screen (works on headless machines too), with the
# real Windows fonts (see use_offscreen_platform).
use_offscreen_platform()


@pytest.fixture(autouse=True)
def no_real_file_dialogs(monkeypatch):
    """A file dialog a test forgot to replace would wait for a click forever; fail instead."""
    try:
        from PySide6.QtWidgets import QFileDialog
    except ImportError:  # server-only installation
        return

    def refuse(*args, **kwargs):
        raise AssertionError("A real file dialog was opened; replace it in the test.")

    for name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName"):
        monkeypatch.setattr(QFileDialog, name, refuse)


class FakeClock:
    """Controllable clock for tests: time only moves when the test says so."""

    def __init__(self, start: float = 1_800_000_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()
