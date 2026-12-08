"""Checks of the deployment files (Dockerfile, docker-compose.yml, Caddyfile) without Docker.

These rules protect privacy and safety on a real VPS, so they are checked on every run, also on
machines without Docker: Caddy keeps no access log and filters addresses out of its own
messages, the relay server is reachable only through Caddy, and the container runs as an
ordinary user. tests/test_docker.py then runs the same files for real.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CADDYFILE = (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")
COMPOSE = (ROOT / "deploy" / "docker-compose.yml").read_text(encoding="utf-8")
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")


def _without_comments(text: str) -> str:
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def _site_block(caddyfile: str) -> str:
    """The part of the Caddyfile for the domain (everything after the global options)."""
    code = _without_comments(caddyfile)
    return code[code.index("{$DOMAIN}") :]


def _service(name: str) -> str:
    code = _without_comments(COMPOSE)
    match = re.search(rf"^  {name}:\n((?:    .*\n|\s*\n)*)", code, re.MULTILINE)
    assert match, name
    return match.group(1)


def test_caddy_keeps_no_access_log():
    assert "log" not in _site_block(CADDYFILE).split()


def test_caddy_messages_have_addresses_and_requests_filtered_out():
    code = _without_comments(CADDYFILE)
    for field in [
        "request>remote_ip",
        "request>client_ip",
        "request>headers",
        "request>uri",
        "remote_ip",
        "client_ip",
        # Caddy names the address "remote" in its certificate messages (seen on the first VPS
        # deploy: "served key authentication certificate" with "remote": "<IP>:<port>").
        "remote",
        "remote_addr",
    ]:
        assert re.search(rf"^\s*{re.escape(field)} delete\s*$", code, re.MULTILINE), field


def test_caddy_does_not_pass_client_addresses_to_the_server():
    site = _site_block(CADDYFILE)
    assert "reverse_proxy server:8000" in site
    assert "header_up -X-Forwarded-For" in site


def test_only_caddy_is_reachable_from_outside():
    assert "ports:" not in _service("server")
    caddy = _service("caddy")
    assert "${HTTP_PORT:-80}:80" in caddy and "${HTTPS_PORT:-443}:443" in caddy


def test_domain_must_be_given():
    assert "DOMAIN: ${DOMAIN:?" in _service("caddy")


def test_server_container_runs_as_an_ordinary_user_with_data_in_a_volume():
    code = _without_comments(DOCKERFILE)
    user = re.search(r"^USER (\S+)", code, re.MULTILINE)
    assert user and user.group(1) not in ("root", "0")
    assert '"--db", "/data/server.sqlite3"' in code
    assert "server-data:/data" in _service("server")


def test_image_gets_only_the_server_code():
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    assert ignore[ignore.index("*") :][:4] == ["*", "!pyproject.toml", "!common/", "!server/"]
    assert "COPY client" not in DOCKERFILE and "COPY tests" not in DOCKERFILE


LOCK = (ROOT / "server" / "requirements.lock").read_text(encoding="utf-8")


def _locked() -> dict[str, str]:
    lines = [line.strip() for line in LOCK.splitlines()]
    pins = [line for line in lines if line and not line.startswith("#")]
    return dict(pin.lower().replace("_", "-").split("==", 1) for pin in pins if "==" in pin)


def test_every_server_library_has_an_exact_version():
    """First VPS deploy: unpinned libraries built a different server than CI had tested."""
    lines = [line.strip() for line in LOCK.splitlines()]
    pins = [line for line in lines if line and not line.startswith("#")]
    assert pins
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9_.+-]+", pin) for pin in pins), pins
    assert {"fastapi", "uvicorn", "pynacl", "starlette", "websockets"} <= set(_locked())


def test_server_image_installs_only_the_locked_versions():
    code = _without_comments(DOCKERFILE)
    assert "pip install -r server/requirements.lock" in code
    assert "pip install --no-deps ." in code
    assert '".[server]"' not in code  # would let pip choose versions again
