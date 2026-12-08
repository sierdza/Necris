"""Tests for the push channel (WebSocket /ws): the server only says "you have a new packet".

The channel carries no content, no sender and no size - the client downloads packets through the
usual signed requests. Opening it needs the same signature as every other request.
"""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from common.identity import Identity
from common.protocol import PUSH_NEW_PACKET, PUSH_PATH, sign_request
from server.app import MAX_PUSH_CONNECTIONS_PER_USER, ServerConfig, create_app


@pytest.fixture
def client(tmp_path, clock):
    with TestClient(create_app(ServerConfig(db_path=tmp_path / "s.db", clock=clock))) as c:
        yield c


def _push_headers(identity, clock):
    return sign_request(identity, "GET", PUSH_PATH, b"", int(clock()))


def _send(client, clock, sender, recipient_id, payload=b"x" * 100):
    path = f"/packets?to={recipient_id}"
    headers = sign_request(sender, "POST", path, payload, int(clock()))
    return client.post(path, content=payload, headers=headers)


def test_recipient_is_told_about_a_new_packet_and_nothing_more(client, clock):
    alice, bob = Identity.generate(), Identity.generate()
    with client.websocket_connect(PUSH_PATH, headers=_push_headers(bob, clock)) as push:
        assert _send(client, clock, alice, bob.id).status_code == 201

        assert push.receive_text() == PUSH_NEW_PACKET  # no sender, size or content


def test_nobody_else_is_told(client, clock):
    alice, bob, eve = Identity.generate(), Identity.generate(), Identity.generate()
    with (
        client.websocket_connect(PUSH_PATH, headers=_push_headers(eve, clock)) as eve_push,
        client.websocket_connect(PUSH_PATH, headers=_push_headers(bob, clock)) as bob_push,
    ):
        _send(client, clock, alice, bob.id)
        assert bob_push.receive_text() == PUSH_NEW_PACKET
        _send(client, clock, alice, eve.id)  # if Eve had heard about Bob's packet, this would
        assert eve_push.receive_text() == PUSH_NEW_PACKET  # be her second signal, not first
        _send(client, clock, alice, bob.id)
        assert bob_push.receive_text() == PUSH_NEW_PACKET


@pytest.mark.parametrize("problem", ["unsigned", "foreign signature", "wrong path", "too old"])
def test_push_channel_needs_a_valid_signature(client, clock, problem):
    alice, bob = Identity.generate(), Identity.generate()
    headers = {
        "unsigned": {},
        "foreign signature": {**_push_headers(bob, clock), "X-User-Id": alice.id},
        "wrong path": sign_request(bob, "GET", "/packets", b"", int(clock())),
        "too old": sign_request(bob, "GET", PUSH_PATH, b"", int(clock()) - 3600),
    }[problem]

    with pytest.raises(WebSocketDisconnect), client.websocket_connect(PUSH_PATH, headers=headers):
        pass


def test_replayed_opening_is_refused(client, clock):
    bob = Identity.generate()
    headers = _push_headers(bob, clock)
    with client.websocket_connect(PUSH_PATH, headers=headers):
        pass

    with pytest.raises(WebSocketDisconnect), client.websocket_connect(PUSH_PATH, headers=headers):
        pass


def test_one_user_cannot_hold_unlimited_connections(client, clock):
    bob = Identity.generate()
    opened = [
        client.websocket_connect(PUSH_PATH, headers=_push_headers(bob, clock))
        for _ in range(MAX_PUSH_CONNECTIONS_PER_USER)
    ]
    for connection in opened:
        connection.__enter__()
    try:
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(PUSH_PATH, headers=_push_headers(bob, clock)),
        ):
            pass
    finally:
        for connection in opened:
            connection.__exit__(None, None, None)

    # Closed connections free their places.
    with client.websocket_connect(PUSH_PATH, headers=_push_headers(bob, clock)):
        pass


def test_client_cannot_send_anything_through_the_channel(client, clock):
    bob = Identity.generate()
    with client.websocket_connect(PUSH_PATH, headers=_push_headers(bob, clock)) as push:
        push.send_text("cokolwiek")

        with pytest.raises(WebSocketDisconnect):
            push.receive_text()
