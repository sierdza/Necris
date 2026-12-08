"""Tests for the short-code endpoints of the server."""

import pytest
from fastapi.testclient import TestClient

from common.identity import Identity
from common.protocol import sign_request
from common.shortcode import code_matches, format_code, short_code
from server.app import ServerConfig, create_app

DAY = 24 * 60 * 60


@pytest.fixture
def alice():
    return Identity.generate()


@pytest.fixture
def bob():
    return Identity.generate()


@pytest.fixture
def server(tmp_path, clock):
    with TestClient(create_app(ServerConfig(db_path=tmp_path / "s.db", clock=clock))) as client:
        yield client


def _call(server, clock, identity, method, path):
    headers = sign_request(identity, method, path, b"", int(clock()))
    return server.request(method, path, headers=headers)


def test_registered_code_leads_to_the_right_id(server, clock, alice, bob):
    registered = _call(server, clock, bob, "PUT", "/codes").json()
    assert registered["code"] == short_code(bob.id)
    found = _call(server, clock, alice, "GET", f"/codes/{registered['code']}")
    assert found.json() == {"user_id": bob.id}
    assert code_matches(found.json()["user_id"], registered["code"])


def test_lookup_accepts_the_display_form(server, clock, alice, bob):
    _call(server, clock, bob, "PUT", "/codes")
    display = format_code(short_code(bob.id)).lower()
    assert _call(server, clock, alice, "GET", f"/codes/{display}").json() == {"user_id": bob.id}


def test_unregistered_code_is_not_found(server, clock, alice, bob):
    assert _call(server, clock, alice, "GET", f"/codes/{short_code(bob.id)}").status_code == 404


def test_code_expires_after_24_hours(server, clock, alice, bob):
    _call(server, clock, bob, "PUT", "/codes")
    clock.advance(DAY - 1)
    assert _call(server, clock, alice, "GET", f"/codes/{short_code(bob.id)}").status_code == 200
    clock.advance(2)
    assert _call(server, clock, alice, "GET", f"/codes/{short_code(bob.id)}").status_code == 404


def test_registering_again_extends_the_code(server, clock, alice, bob):
    _call(server, clock, bob, "PUT", "/codes")
    clock.advance(DAY - 10)
    _call(server, clock, bob, "PUT", "/codes")
    clock.advance(20)
    assert _call(server, clock, alice, "GET", f"/codes/{short_code(bob.id)}").status_code == 200


def test_purge_removes_expired_codes(server, clock, bob):
    _call(server, clock, bob, "PUT", "/codes")
    clock.advance(DAY + 1)
    assert server.app.state.codes.purge_expired() == 1


def test_lookup_requires_a_signed_request(server, clock, bob):
    _call(server, clock, bob, "PUT", "/codes")
    assert server.get(f"/codes/{short_code(bob.id)}").status_code == 401


def test_registering_requires_a_signed_request(server):
    assert server.put("/codes").status_code == 401


def test_malformed_code_is_rejected(server, clock, alice):
    assert _call(server, clock, alice, "GET", "/codes/not-a-code").status_code == 400
