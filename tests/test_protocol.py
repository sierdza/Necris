"""Tests for request signing (common/protocol.py)."""

import pytest

from common.crypto import encrypt
from common.identity import Identity
from common.protocol import (
    HEADER_NONCE,
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    HEADER_USER_ID,
    MAX_CLOCK_SKEW_SECONDS,
    MIN_PACKET_SIZE,
    InvalidRequestSignature,
    sign_request,
    verify_request,
)

NOW = 1_800_000_000


@pytest.fixture
def alice():
    return Identity.generate()


@pytest.fixture
def eve():
    return Identity.generate()


def _signed(identity, method="POST", path="/packets?to=x", body=b"payload", timestamp=NOW):
    return sign_request(identity, method, path, body, timestamp)


def test_valid_request_returns_the_senders_id(alice):
    headers = _signed(alice)
    assert verify_request(headers, "POST", "/packets?to=x", b"payload", now=NOW) == alice.id


def test_every_request_gets_a_different_nonce_and_signature(alice):
    first, second = _signed(alice), _signed(alice)
    assert first[HEADER_NONCE] != second[HEADER_NONCE]
    assert first[HEADER_SIGNATURE] != second[HEADER_SIGNATURE]


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("DELETE", "/packets?to=x", b"payload"),  # different method
        ("POST", "/packets?to=y", b"payload"),  # different recipient
        ("POST", "/packets?to=x", b"PAYLOAD"),  # different body
    ],
)
def test_changing_any_part_of_the_request_breaks_the_signature(alice, method, path, body):
    headers = _signed(alice)
    with pytest.raises(InvalidRequestSignature):
        verify_request(headers, method, path, body, now=NOW)


@pytest.mark.parametrize("header", [HEADER_TIMESTAMP, HEADER_NONCE])
def test_changing_signed_headers_breaks_the_signature(alice, header):
    headers = _signed(alice)
    headers[header] = str(NOW + 1) if header == HEADER_TIMESTAMP else "00" * 16
    with pytest.raises(InvalidRequestSignature):
        verify_request(headers, "POST", "/packets?to=x", b"payload", now=NOW)


def test_request_signed_by_someone_else_is_rejected(alice, eve):
    """Eve signs with her key but puts Alice's ID in the header."""
    headers = _signed(eve)
    headers[HEADER_USER_ID] = alice.id
    with pytest.raises(InvalidRequestSignature):
        verify_request(headers, "POST", "/packets?to=x", b"payload", now=NOW)


@pytest.mark.parametrize("offset", [-MAX_CLOCK_SKEW_SECONDS - 1, MAX_CLOCK_SKEW_SECONDS + 1])
def test_too_old_or_future_request_is_rejected(alice, offset):
    headers = _signed(alice, timestamp=NOW + offset)
    with pytest.raises(InvalidRequestSignature):
        verify_request(headers, "POST", "/packets?to=x", b"payload", now=NOW)


@pytest.mark.parametrize("offset", [-MAX_CLOCK_SKEW_SECONDS, MAX_CLOCK_SKEW_SECONDS])
def test_request_at_the_edge_of_the_window_is_accepted(alice, offset):
    headers = _signed(alice, timestamp=NOW + offset)
    verify_request(headers, "POST", "/packets?to=x", b"payload", now=NOW)


@pytest.mark.parametrize(
    "header", [HEADER_USER_ID, HEADER_TIMESTAMP, HEADER_NONCE, HEADER_SIGNATURE]
)
def test_missing_header_is_rejected(alice, header):
    headers = _signed(alice)
    del headers[header]
    with pytest.raises(InvalidRequestSignature):
        verify_request(headers, "POST", "/packets?to=x", b"payload", now=NOW)


@pytest.mark.parametrize(
    ("header", "value"),
    [
        (HEADER_USER_ID, "not-an-id"),
        (HEADER_TIMESTAMP, "yesterday"),
        (HEADER_NONCE, "zz"),
        (HEADER_NONCE, "00"),
        (HEADER_SIGNATURE, "not-hex"),
    ],
)
def test_malformed_header_is_rejected(alice, header, value):
    headers = _signed(alice)
    headers[header] = value
    with pytest.raises(InvalidRequestSignature):
        verify_request(headers, "POST", "/packets?to=x", b"payload", now=NOW)


def test_min_packet_size_equals_an_encrypted_empty_message(alice, eve):
    assert len(encrypt(alice, eve.id, b"")) == MIN_PACKET_SIZE
