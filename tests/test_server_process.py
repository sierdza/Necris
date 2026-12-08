"""End-to-end tests against a real server process started with `python -m server`.

These tests talk to the server over real HTTP and then inspect everything the process printed,
to prove that client IP addresses, user IDs and packet contents never end up in the logs.
The control test starts uvicorn WITH the access log to show the check would catch a leak.
"""

import sys
import time

import httpx
import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

from common.crypto import decrypt, encrypt
from common.identity import Identity
from common.protocol import PUSH_NEW_PACKET, PUSH_PATH, sign_request
from tests.helpers import (
    ALL_INTERFACES,
    CLIENT_ADDRESS,
    free_port,
    running_server,
    start_process,
    stop_process,
    wait_until_ready,
)


class RealClient:
    def __init__(self, base_url: str, identity: Identity) -> None:
        self.http = httpx.Client(base_url=base_url, trust_env=False)
        self.identity = identity

    def request(self, method: str, path: str, body: bytes = b"") -> httpx.Response:
        headers = sign_request(self.identity, method, path, body, int(time.time()))
        return self.http.request(method, path, content=body, headers=headers)

    def open_push(self, base_url: str):
        headers = sign_request(self.identity, "GET", PUSH_PATH, b"", int(time.time()))
        url = base_url.replace("http://", "ws://") + PUSH_PATH
        return connect(url, additional_headers=headers, proxy=None, open_timeout=5)


def _exercise_server(base_url: str, marker: str) -> tuple[Identity, Identity]:
    """Alice sends Bob a message; Bob receives it; plus a few rejected requests."""
    alice, bob, eve = Identity.generate(), Identity.generate(), Identity.generate()
    alice_client = RealClient(base_url, alice)
    bob_client = RealClient(base_url, bob)
    eve_client = RealClient(base_url, eve)

    with bob_client.open_push(base_url) as push:
        sent = alice_client.request(
            "POST", f"/packets?to={bob.id}", encrypt(alice, bob.id, marker.encode())
        )
        assert sent.status_code == 201
        assert push.recv(timeout=5) == PUSH_NEW_PACKET
    packet_id = sent.json()["id"]

    assert [p["id"] for p in bob_client.request("GET", "/packets").json()] == [packet_id]
    downloaded = bob_client.request("GET", f"/packets/{packet_id}")
    assert decrypt(bob, alice.id, downloaded.content).decode() == marker
    assert bob_client.request("DELETE", f"/packets/{packet_id}").status_code == 204
    assert bob_client.request("GET", "/packets").json() == []

    # Rejected requests must not leak anything into the logs either.
    assert eve_client.request("GET", f"/packets/{packet_id}").status_code == 404
    assert httpx.get(f"{base_url}/packets", trust_env=False).status_code == 401
    assert eve_client.request("POST", "/packets?to=bad-id", b"x" * 100).status_code == 400
    url = base_url.replace("http://", "ws://") + PUSH_PATH
    with pytest.raises(InvalidStatus):
        connect(url, proxy=None, open_timeout=5)  # unsigned push channel is refused
    return alice, bob


def test_message_exchange_over_real_http_leaves_nothing_in_logs(tmp_path):
    marker = "Tajna wiadomość 7f3a"
    with running_server(tmp_path) as (base_url, log_path):
        alice, bob = _exercise_server(base_url, marker)

    output = log_path.read_text(encoding="utf-8", errors="replace")
    assert "Uvicorn running" in output  # sanity check: we really captured the server output
    assert CLIENT_ADDRESS not in output
    assert alice.id not in output
    assert bob.id not in output
    assert marker not in output
    assert "WebSocket" not in output  # not even the moment someone connected
    assert "connection open" not in output


def test_control_uvicorn_with_access_log_would_leak_client_ip(tmp_path):
    """Proves the log check above works: the default uvicorn access log records the IP."""
    port = free_port()
    base_url = f"http://{CLIENT_ADDRESS}:{port}"
    log_path = tmp_path / "server.log"
    code = (
        "import uvicorn; from server.app import ServerConfig, create_app; "
        f"uvicorn.run(create_app(ServerConfig(db_path={str(tmp_path / 'db.sqlite3')!r})), "
        f"host={ALL_INTERFACES!r}, port={port}, access_log=True)"
    )
    server = start_process([sys.executable, "-c", code], log_path)
    try:
        wait_until_ready(base_url)
        _exercise_server(base_url, "kontrola")
    finally:
        stop_process(server)

    assert CLIENT_ADDRESS in log_path.read_text(encoding="utf-8", errors="replace")
