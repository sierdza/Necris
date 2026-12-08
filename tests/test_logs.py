"""Tests for the server's log privacy filter (server/logs.py)."""

import logging
import sys

import pytest

from server.logs import REDACTED, PrivacyFilter, logging_config, redact_addresses


def _record(message: str, *args) -> logging.LogRecord:
    return logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, message, args, None)


@pytest.mark.parametrize(
    "line",
    [
        ('%s - "WebSocket %s" [accepted]', ("203.0.113.7:51234", "/ws")),
        ('%s - "WebSocket %s" %d', ("[2001:db8::1]:443", "/ws", 403)),
        ("connection open", ()),
        ("connection closed", ()),
        ("connection rejected (403 Forbidden)", ()),
    ],
)
def test_lines_about_single_connections_are_dropped(line):
    message, args = line
    assert PrivacyFilter().filter(_record(message, *args)) is False


@pytest.mark.parametrize(
    "address",
    [
        "203.0.113.7",
        "203.0.113.7:51234",
        "2001:db8::1",
        "[2001:db8::1]:443",
        "fe80::1ff:fe23:4567:890a",
        "::1",
    ],
)
def test_any_address_left_in_a_line_is_blanked(address):
    record = _record("Unexpected error for client %s, retrying", address)

    assert PrivacyFilter().filter(record) is True
    assert address not in record.getMessage()
    assert REDACTED in record.getMessage()


def test_address_inside_an_error_traceback_is_blanked():
    try:
        raise ConnectionError("peer 198.51.100.4:4444 reset the connection")
    except ConnectionError:
        record = logging.LogRecord(
            "uvicorn.error", logging.ERROR, __file__, 1, "Exception", (), sys.exc_info()
        )

    PrivacyFilter().filter(record)

    assert "198.51.100.4" not in record.exc_text


def test_ordinary_lines_stay_readable():
    for line in [
        "Uvicorn running on port 8000",
        "Application startup complete.",
        "Started server process [12]",
        "version 3.12.10 at 10:42:07",
    ]:
        assert redact_addresses(line) == line


def test_every_uvicorn_handler_gets_the_filter():
    config = logging_config()

    assert config["handlers"]
    assert all("privacy" in handler["filters"] for handler in config["handlers"].values())
