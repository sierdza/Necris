"""Tests for the relay server API (FastAPI TestClient, fake clock, temporary database)."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from common.crypto import decrypt, encrypt
from common.identity import Identity
from common.messages import MAX_POST_BYTES, AttachedFile, PostMessage, encode, new_message_id
from common.protocol import HEADER_SIGNATURE, MAX_PACKET_SIZE, MIN_PACKET_SIZE, sign_request
from server.app import HEADER_SENDER_ID, ServerConfig, create_app

DAY = 24 * 60 * 60


@pytest.fixture
def alice():
    return Identity.generate()


@pytest.fixture
def bob():
    return Identity.generate()


@pytest.fixture
def eve():
    return Identity.generate()


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "server.sqlite3"


@pytest.fixture
def make_api(db_path, clock):
    """Factory: start a server with optional config overrides."""
    clients = []

    def _make(**overrides):
        app = create_app(ServerConfig(db_path=db_path, clock=clock, **overrides))
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return Api(client, clock)

    yield _make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def api(make_api):
    return make_api()


class Api:
    """Small helper that signs requests the same way the real client will."""

    def __init__(self, client: TestClient, clock) -> None:
        self.client = client
        self.clock = clock

    def request(self, identity, method, path, body=b"", headers=None):
        signed = sign_request(identity, method, path, body, int(self.clock()))
        signed.update(headers or {})
        return self.client.request(method, path, content=body, headers=signed)

    def send(self, sender, recipient_id, payload):
        return self.request(sender, "POST", f"/packets?to={recipient_id}", payload)

    def list(self, identity):
        return self.request(identity, "GET", "/packets")

    def download(self, identity, packet_id):
        return self.request(identity, "GET", f"/packets/{packet_id}")

    def ack(self, identity, packet_id):
        return self.request(identity, "DELETE", f"/packets/{packet_id}")


def _packet(size=100, fill=b"x"):
    return (fill * size)[:size]


# --- Normal flow ---


def test_health_check_needs_no_signature(api):
    assert api.client.get("/health").json() == {"status": "ok"}


def test_full_delivery_flow(api, alice, bob):
    """Alice sends, Bob lists, downloads, decrypts and confirms; the packet disappears."""
    ciphertext = encrypt(alice, bob.id, "Cześć Bartek!".encode())

    sent = api.send(alice, bob.id, ciphertext)
    assert sent.status_code == 201

    listing = api.list(bob).json()
    assert [(p["id"], p["sender_id"], p["size"]) for p in listing] == [
        (sent.json()["id"], alice.id, len(ciphertext))
    ]

    downloaded = api.download(bob, sent.json()["id"])
    assert downloaded.status_code == 200
    assert downloaded.headers[HEADER_SENDER_ID] == alice.id
    assert decrypt(bob, alice.id, downloaded.content).decode() == "Cześć Bartek!"

    assert api.ack(bob, sent.json()["id"]).status_code == 204
    assert api.list(bob).json() == []
    assert api.download(bob, sent.json()["id"]).status_code == 404


def test_packets_are_listed_oldest_first(api, alice, bob):
    ids = []
    for _ in range(3):
        ids.append(api.send(alice, bob.id, _packet()).json()["id"])
        api.clock.advance(1)
    assert [p["id"] for p in api.list(bob).json()] == ids


def test_recipient_id_is_accepted_in_any_letter_case(api, alice, bob):
    assert api.send(alice, bob.id.upper(), _packet()).status_code == 201
    assert len(api.list(bob).json()) == 1


def test_sender_sees_nothing_in_own_mailbox(api, alice, bob):
    api.send(alice, bob.id, _packet())
    assert api.list(alice).json() == []


def test_packet_for_the_largest_message_is_accepted(api, alice, bob):
    """Text and files of one message: 20 MB together (stage 9)."""
    files = tuple(
        AttachedFile(f"plik-{n}.bin", "application/octet-stream", b"\xab" * (MAX_POST_BYTES // 10))
        for n in range(10)
    )
    message = encode(PostMessage(new_message_id(), 1.0, "", files))
    assert api.send(alice, bob.id, encrypt(alice, bob.id, message)).status_code == 201


def test_each_mailbox_holds_up_to_100_megabytes_by_default():
    assert ServerConfig().max_pending_bytes_per_recipient == 100 * 1024 * 1024


# --- Attacks ---


def test_eve_cannot_list_download_or_delete_bobs_packets(api, alice, bob, eve):
    packet_id = api.send(alice, bob.id, _packet()).json()["id"]
    assert api.list(eve).json() == []
    assert api.download(eve, packet_id).status_code == 404
    assert api.ack(eve, packet_id).status_code == 404
    # Bob's packet is untouched.
    assert api.download(bob, packet_id).status_code == 200


def test_eve_cannot_send_as_alice(api, alice, bob, eve):
    response = api.send(eve, bob.id, _packet())
    assert response.status_code == 201  # sending as herself is fine...
    forged = api.request(eve, "POST", f"/packets?to={bob.id}", _packet(), {"X-User-Id": alice.id})
    assert forged.status_code == 401  # ...but claiming to be Alice is not


def test_eve_cannot_read_bobs_packets_by_using_bobs_id_header(api, alice, bob, eve):
    api.send(alice, bob.id, _packet())
    response = api.request(eve, "GET", "/packets", headers={"X-User-Id": bob.id})
    assert response.status_code == 401


def test_unsigned_request_is_rejected(api, bob):
    assert api.client.get("/packets").status_code == 401
    assert api.client.post(f"/packets?to={bob.id}", content=_packet()).status_code == 401


def test_replayed_request_is_rejected(api, alice, bob):
    path = f"/packets?to={bob.id}"
    headers = sign_request(alice, "POST", path, _packet(), int(api.clock()))
    assert api.client.post(path, content=_packet(), headers=headers).status_code == 201
    assert api.client.post(path, content=_packet(), headers=headers).status_code == 401
    assert len(api.list(bob).json()) == 1


def test_request_with_old_timestamp_is_rejected(api, alice, bob):
    path = f"/packets?to={bob.id}"
    headers = sign_request(alice, "POST", path, _packet(), int(api.clock()) - 3600)
    assert api.client.post(path, content=_packet(), headers=headers).status_code == 401


def test_redirecting_a_signed_packet_to_another_recipient_is_rejected(api, alice, bob, eve):
    """Eve intercepts Alice's request and changes the recipient to herself."""
    headers = sign_request(alice, "POST", f"/packets?to={bob.id}", _packet(), int(api.clock()))
    response = api.client.post(f"/packets?to={eve.id}", content=_packet(), headers=headers)
    assert response.status_code == 401


def test_tampered_signature_is_rejected(api, alice, bob):
    path = f"/packets?to={bob.id}"
    headers = sign_request(alice, "POST", path, _packet(), int(api.clock()))
    headers[HEADER_SIGNATURE] = "00" * 64
    assert api.client.post(path, content=_packet(), headers=headers).status_code == 401


# --- Validation and limits ---


def test_invalid_recipient_id_is_rejected(api, alice):
    assert api.send(alice, "not-a-valid-id", _packet()).status_code == 400


def test_packet_smaller_than_any_ciphertext_is_rejected(api, alice, bob):
    assert api.send(alice, bob.id, _packet(MIN_PACKET_SIZE - 1)).status_code == 400
    assert api.send(alice, bob.id, _packet(MIN_PACKET_SIZE)).status_code == 201


def test_too_large_packet_is_rejected(api, alice, bob):
    assert api.send(alice, bob.id, _packet(MAX_PACKET_SIZE + 1)).status_code == 413
    assert api.list(bob).json() == []


def test_full_mailbox_rejects_new_packets(make_api, alice, bob, eve):
    api = make_api(max_pending_bytes_per_recipient=250)
    assert api.send(alice, bob.id, _packet(100)).status_code == 201
    assert api.send(alice, bob.id, _packet(100)).status_code == 201
    assert api.send(eve, bob.id, _packet(100)).status_code == 507
    # Other mailboxes are not affected.
    assert api.send(eve, alice.id, _packet(100)).status_code == 201


def test_mailbox_accepts_again_after_bob_picks_up_packets(make_api, alice, bob):
    api = make_api(max_pending_bytes_per_recipient=150)
    packet_id = api.send(alice, bob.id, _packet(100)).json()["id"]
    assert api.send(alice, bob.id, _packet(100)).status_code == 507
    api.ack(bob, packet_id)
    assert api.send(alice, bob.id, _packet(100)).status_code == 201


def test_sending_too_fast_is_rate_limited(make_api, alice, bob, eve):
    api = make_api(max_sends_per_minute=3)
    codes = [api.send(alice, bob.id, _packet()).status_code for _ in range(4)]
    assert codes == [201, 201, 201, 429]
    assert api.send(eve, bob.id, _packet()).status_code == 201  # limit is per sender
    api.clock.advance(60)
    assert api.send(alice, bob.id, _packet()).status_code == 201


# --- Retention (24 h) ---


def test_packet_is_available_just_before_24_hours(api, alice, bob):
    packet_id = api.send(alice, bob.id, _packet()).json()["id"]
    api.clock.advance(DAY - 1)
    assert api.download(bob, packet_id).status_code == 200


def test_packet_disappears_after_24_hours_even_before_purge(api, alice, bob):
    packet_id = api.send(alice, bob.id, _packet()).json()["id"]
    api.clock.advance(DAY + 1)
    assert api.list(bob).json() == []
    assert api.download(bob, packet_id).status_code == 404


def test_purge_physically_removes_expired_packets(api, alice, bob):
    api.send(alice, bob.id, _packet())
    api.clock.advance(DAY - 10)
    api.send(alice, bob.id, _packet())  # younger packet must stay
    api.clock.advance(20)
    store = api.client.app.state.store
    assert store.count_all() == 2
    assert store.purge_expired() == 1
    assert store.count_all() == 1


def test_expired_packets_do_not_fill_the_mailbox(make_api, alice, bob):
    api = make_api(max_pending_bytes_per_recipient=150)
    api.send(alice, bob.id, _packet(100))
    api.clock.advance(DAY + 1)
    assert api.send(alice, bob.id, _packet(100)).status_code == 201


# --- What the server stores ---


def test_database_holds_only_the_minimum_metadata(api, db_path, alice, bob):
    api.send(alice, bob.id, _packet())
    columns = {row[1] for row in sqlite3.connect(db_path).execute("PRAGMA table_info(packets)")}
    assert columns == {"id", "sender_id", "recipient_id", "size", "received_at", "payload"}


def test_acknowledged_packet_leaves_no_trace_in_the_database_file(api, db_path, alice, bob):
    marker = b"UNIQUE-MARKER-" * 50
    packet_id = api.send(alice, bob.id, marker).json()["id"]
    assert marker in db_path.read_bytes()
    api.ack(bob, packet_id)
    assert b"UNIQUE-MARKER-" not in db_path.read_bytes()


def test_server_never_runs_request_telemetry(make_api, monkeypatch):
    """FastAPI's built-in telemetry records every request, including the client's address.

    On the first VPS deploy (FastAPI 0.165.1 + OpenTelemetry 1.46.0) the library wrongly
    decided that telemetry was set up and every request ended with an error 500. Here the
    library is made to believe the same; the server must still skip telemetry completely.
    """
    from fastapi.telemetry import _asgi

    def telemetry_called(*args, **kwargs):
        raise AssertionError("request telemetry ran")

    monkeypatch.setattr(_asgi, "_unconfigured", lambda provider: False)
    monkeypatch.setattr(_asgi.NativeTelemetry, "__call__", telemetry_called)

    response = make_api().client.get("/health")

    assert response.status_code == 200
