"""The real deployment: docker compose with the relay server and Caddy (HTTPS), stage 8.

Runs only where Docker is available and DOCKER_TESTS=1 is set (the "Docker" job in GitHub
Actions, or by hand). Caddy is started for the name "localhost", for which it creates its own
local certificate authority instead of asking Let's Encrypt; the clients trust exactly that
authority. Everything else is the configuration used on a VPS. The server image must be built
first (`docker build -t komunikator-server .`).
"""

import os
import secrets
import ssl
import time

import httpx
import pytest

from client.core.api import ServerApi
from client.core.messenger import Messenger
from client.core.storage import FAST_KDF_FOR_TESTS, LocalStore, MessageStatus
from common.identity import Identity
from common.protocol import PUSH_NEW_PACKET
from tests.helpers import free_port, start_process

pytestmark = pytest.mark.skipif(
    os.environ.get("DOCKER_TESTS") != "1", reason="needs Docker; set DOCKER_TESTS=1"
)
PASSWORD = secrets.token_urlsafe(16)
COMPOSE_FILE = "deploy/docker-compose.yml"


class Stack:
    """One `docker compose` project with its own name, ports and settings file."""

    def __init__(self, folder) -> None:
        self.folder = folder
        self.project = f"snztest{secrets.token_hex(3)}"
        self.http_port, self.https_port = free_port(), free_port()
        self.env_file = folder / "stack.env"
        self.env_file.write_text(
            f"DOMAIN=localhost\nHTTP_PORT={self.http_port}\nHTTPS_PORT={self.https_port}\n"
        )
        self.url = f"https://localhost:{self.https_port}"
        self.context: ssl.SSLContext | None = None

    def compose(self, *args: str, check: bool = True) -> str:
        command = ["docker", "compose", "-p", self.project, "-f", COMPOSE_FILE]
        return self._run([*command, "--env-file", str(self.env_file), *args], check)

    def client_address(self) -> str:
        """Where requests from this computer come from inside Docker (the network's gateway)."""
        network = f"{self.project}_default"
        template = "{{(index .IPAM.Config 0).Gateway}}"
        return self._run(["docker", "network", "inspect", network, "--format", template]).strip()

    def _run(self, command: list[str], check: bool = True) -> str:
        log = self.folder / f"docker-{secrets.token_hex(4)}.log"
        code = start_process(command, log).wait(timeout=300)
        output = log.read_text(encoding="utf-8", errors="replace")
        if check and code != 0:
            raise RuntimeError(f"{' '.join(command)} failed:\n{output}")
        return output


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    stack = Stack(tmp_path_factory.mktemp("stack"))
    stack.compose("up", "-d")
    try:
        root = stack.folder / "root.crt"
        deadline = time.monotonic() + 60
        while stack.context is None:
            try:
                stack.compose("cp", "caddy:/data/caddy/pki/authorities/local/root.crt", str(root))
                context = ssl.create_default_context(cafile=str(root))
                health = httpx.get(f"{stack.url}/health", verify=context, trust_env=False)
                if health.status_code == 200:
                    stack.context = context
            except (RuntimeError, ssl.SSLError, httpx.TransportError):
                if time.monotonic() > deadline:
                    raise
                time.sleep(1)
        yield stack
    finally:
        stack.compose("down", "-v", check=False)


def _user(path, stack: Stack) -> Messenger:
    store = LocalStore.create(path, PASSWORD, Identity.generate(), stack.url, FAST_KDF_FOR_TESTS)
    http = httpx.Client(base_url=stack.url, verify=stack.context, trust_env=False, timeout=30)
    return Messenger(store, ServerApi(store.identity(), http=http, tls=stack.context))


def test_two_users_talk_through_caddy_and_the_server_container(stack, tmp_path):
    alice = _user(tmp_path / "alice.db", stack)
    bob = _user(tmp_path / "bob.db", stack)
    alice.add_contact(bob.share_code())
    with bob.open_push() as push:  # the push channel passes through Caddy (wss://)
        alice.send_text(bob.my_id, "Cześć z Dockera!")
        assert push.recv(timeout=5) == PUSH_NEW_PACKET
    bob.sync()
    bob.accept_request(alice.my_id)
    alice.sync()
    assert bob.messages(alice.my_id)[0].text == "Cześć z Dockera!"
    assert alice.messages(bob.my_id)[0].status == MessageStatus.DELIVERED

    logs = stack.compose("logs")
    client = stack.client_address()
    assert client.count(".") == 3  # an IPv4 address, so the check below means something
    for secret in [
        client,
        alice.my_id,
        bob.my_id,
        "Cześć",
        "remote_ip",
        "client_ip",
        "/packets",
        "/ws",
    ]:
        assert secret not in logs
    alice.close()
    bob.close()


def test_plain_http_is_redirected_to_https(stack):
    response = httpx.get(f"http://localhost:{stack.http_port}/health", trust_env=False)
    assert response.status_code == 308
    assert response.headers["location"].startswith("https://")


def test_caddy_error_messages_reveal_no_client_or_request(stack):
    """With the server stopped Caddy logs an error; it must not name the client or the request."""
    stack.compose("stop", "server")
    try:
        response = httpx.get(
            f"{stack.url}/packets?to=TAJNE-ID",
            verify=stack.context,
            trust_env=False,
            headers={"X-Test": "tajny-naglowek"},
        )
        assert response.status_code == 502
        time.sleep(1)
        logs = stack.compose("logs", "caddy")
        assert "http.log.error" in logs  # the error was logged...
        hidden = [stack.client_address(), "TAJNE-ID", "tajny-naglowek", "remote_ip", "/packets"]
        for secret in hidden:
            assert secret not in logs  # ...but without the client and the request
    finally:
        stack.compose("start", "server")
