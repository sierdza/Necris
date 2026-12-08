"""Helpers for tests that start a real server process."""

import socket
import ssl
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
# The server listens on all interfaces (0.0.0.0) and clients connect from 127.0.0.1,
# so "127.0.0.1" can only appear in the server output if a client address was logged.
CLIENT_ADDRESS = "127.0.0.1"
# S104: listening on all interfaces is deliberate here (see CLIENT_ADDRESS above).
ALL_INTERFACES = "0.0.0.0"  # noqa: S104


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind((CLIENT_ADDRESS, 0))
        return sock.getsockname()[1]


def start_process(command: list[str], log_path: Path) -> subprocess.Popen:
    log = log_path.open("wb")
    # S603: the command is built by the test itself from fixed arguments, not from user input.
    return subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)  # noqa: S603


def wait_until_ready(base_url: str, verify: ssl.SSLContext | bool = True) -> None:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            response = httpx.get(f"{base_url}/health", trust_env=False, verify=verify)
            if response.status_code == 200:
                return
        except httpx.TransportError:
            time.sleep(0.1)
    raise RuntimeError("Server did not start in time.")


def stop_process(process: subprocess.Popen) -> None:
    process.terminate()
    process.wait(timeout=10)


@dataclass(frozen=True)
class TlsFiles:
    """Certificate and key for the server, and a context that trusts them (for the client)."""

    certfile: Path
    keyfile: Path
    client_context: ssl.SSLContext


@contextmanager
def running_server(tmp_path: Path, tls: TlsFiles | None = None, port: int | None = None):
    """Start `python -m server` and yield (base_url, log_path).

    With `tls` the server speaks HTTPS, and the address uses the name "localhost", the name
    written in the test certificate. A fixed `port` lets a test restart "the same" server.
    """
    port = port if port is not None else free_port()
    if tls is None:
        base_url = f"http://{CLIENT_ADDRESS}:{port}"
        extra: list[str] = []
        verify: ssl.SSLContext | bool = True
    else:
        base_url = f"https://localhost:{port}"
        extra = ["--ssl-certfile", str(tls.certfile), "--ssl-keyfile", str(tls.keyfile)]
        verify = tls.client_context
    log_path = tmp_path / "server.log"
    command = [sys.executable, "-m", "server", "--host", ALL_INTERFACES, "--port", str(port)]
    process = start_process([*command, "--db", str(tmp_path / "server.sqlite3"), *extra], log_path)
    try:
        wait_until_ready(base_url, verify)
        yield base_url, log_path
    finally:
        stop_process(process)
