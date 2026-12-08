import copy
import ipaddress
import logging
import re
from typing import Any

import uvicorn.config

REDACTED = "[address removed]"

_CONNECTION_LINE = re.compile(r'"WebSocket |^connection (open|closed|rejected)')
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?(?![\d.])")
_IPV6 = re.compile(r"\[?(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])\]?(?::\d+)?")


def _is_address(candidate: str) -> bool:
    host = candidate
    if host.startswith("["):
        host = host[1 : host.index("]")] if "]" in host else host[1:]
    elif host.count(":") == 1:
        host = host.split(":")[0]
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _blank(match: re.Match[str]) -> str:
    return REDACTED if _is_address(match.group(0)) else match.group(0)


def redact_addresses(text: str) -> str:
    return _IPV6.sub(_blank, _IPV4.sub(_blank, text))


class PrivacyFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if _CONNECTION_LINE.search(message):
            return False
        record.msg = redact_addresses(message)
        record.args = ()
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact_addresses(record.exc_text)
        return True


def logging_config() -> dict[str, Any]:
    config = copy.deepcopy(uvicorn.config.LOGGING_CONFIG)
    config.setdefault("filters", {})["privacy"] = {"()": PrivacyFilter}
    for handler in config["handlers"].values():
        handler.setdefault("filters", []).append("privacy")
    return config
