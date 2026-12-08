import ipaddress
import os
import sys
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlsplit

APP_DIR_NAME = "Necris"
LEGACY_APP_DIR_NAME = "Komunikator"
DB_FILE_NAME = "client.db"
DATA_DIR_ENV = "MESSENGER_DATA_DIR"

SYNC_INTERVAL_MS = 30_000
MIN_PASSWORD_LENGTH = 8
SERVER_URL_HINT = "http://127.0.0.1:8000"


def data_dir() -> Path:
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return Path(override)
    return _base_dir() / APP_DIR_NAME


def db_path() -> Path:
    return data_dir() / DB_FILE_NAME


def prepare_db_path() -> Path:
    if os.environ.get(DATA_DIR_ENV):
        return db_path()
    new_dir = data_dir()
    old_dir = _base_dir() / LEGACY_APP_DIR_NAME
    if not new_dir.exists() and (old_dir / DB_FILE_NAME).exists():
        try:
            old_dir.rename(new_dir)
        except OSError:
            return old_dir / DB_FILE_NAME
    return db_path()


def _base_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming"))
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share"))


class UrlProblem(StrEnum):
    BAD_FORMAT = "bad_format"
    NEEDS_HTTPS = "needs_https"


def is_local_host(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private


def server_url_problem(url: str) -> UrlProblem | None:
    url = url.strip()
    if " " in url:
        return UrlProblem.BAD_FORMAT
    try:
        parts = urlsplit(url)
        _validated_port = parts.port
    except ValueError:
        return UrlProblem.BAD_FORMAT
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return UrlProblem.BAD_FORMAT
    if parts.scheme == "http" and not is_local_host(parts.hostname):
        return UrlProblem.NEEDS_HTTPS
    return None


def is_valid_server_url(url: str) -> bool:
    return server_url_problem(url) is None
