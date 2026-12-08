import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from websockets.exceptions import WebSocketException
from websockets.sync.client import ClientConnection, connect

from common.identity import Identity
from common.protocol import PUSH_PATH, sign_request
from common.shortcode import normalize_code

REQUEST_TIMEOUT_SECONDS = 30
PUSH_OPEN_TIMEOUT_SECONDS = 10


class ServerError(Exception):
    pass


class ServerUnreachable(ServerError):
    pass


class UntrustedCertificate(ServerUnreachable):
    pass


class RequestRejected(ServerError):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(f"Server rejected the request ({status_code}): {detail}")
        self.status_code = status_code
        self.detail = detail

    @property
    def is_temporary(self) -> bool:
        return self.status_code == 429 or self.status_code >= 500


@dataclass(frozen=True)
class CodeRegistration:
    code: str
    expires_at: float


@dataclass(frozen=True)
class RemotePacket:
    id: str
    sender_id: str
    size: int
    received_at: float


class ServerApi:
    def __init__(
        self,
        identity: Identity,
        base_url: str | None = None,
        http: httpx.Client | None = None,
        clock: Callable[[], float] = time.time,
        tls: ssl.SSLContext | None = None,
    ) -> None:
        self._tls = tls if tls is not None else httpx.create_ssl_context()
        if http is None:
            if base_url is None:
                raise ValueError("Either base_url or http must be given.")
            http = httpx.Client(
                base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS, verify=self._tls
            )
        self._http = http
        self._identity = identity
        self._clock = clock

    def close(self) -> None:
        self._http.close()

    def _request(self, method: str, path: str, body: bytes = b"") -> httpx.Response:
        headers = sign_request(self._identity, method, path, body, int(self._clock()))
        try:
            response = self._http.request(method, path, content=body, headers=headers)
        except httpx.TransportError as error:
            if _is_certificate_error(error):
                raise UntrustedCertificate("The server's certificate is not trusted.") from error
            raise ServerUnreachable("Could not reach the server.") from error
        if response.status_code >= 400:
            try:
                detail = str(response.json().get("detail", ""))
            except ValueError:
                detail = response.text[:200]
            raise RequestRejected(response.status_code, detail)
        return response

    def send_packet(self, recipient_id: str, payload: bytes) -> str:
        return self._request("POST", f"/packets?to={recipient_id}", payload).json()["id"]

    def list_packets(self) -> list[RemotePacket]:
        return [RemotePacket(**item) for item in self._request("GET", "/packets").json()]

    def download(self, packet_id: str) -> bytes:
        return self._request("GET", f"/packets/{packet_id}").content

    def acknowledge(self, packet_id: str) -> None:
        self._request("DELETE", f"/packets/{packet_id}")

    def register_code(self) -> CodeRegistration:
        answer = self._request("PUT", "/codes").json()
        return CodeRegistration(code=answer["code"], expires_at=float(answer["expires_at"]))

    def open_push(self) -> ClientConnection:
        base = str(self._http.base_url).rstrip("/")
        url = base.replace("https://", "wss://", 1).replace("http://", "ws://", 1) + PUSH_PATH
        headers = sign_request(self._identity, "GET", PUSH_PATH, b"", int(self._clock()))
        try:
            return connect(
                url,
                additional_headers=headers,
                ssl=self._tls if url.startswith("wss://") else None,
                proxy=True if self._http.trust_env else None,
                open_timeout=PUSH_OPEN_TIMEOUT_SECONDS,
            )
        except (OSError, WebSocketException, TimeoutError) as error:
            if _is_certificate_error(error):
                raise UntrustedCertificate("The server's certificate is not trusted.") from error
            raise ServerUnreachable("Could not open the push channel.") from error

    def lookup_code(self, code: str) -> str:
        return self._request("GET", f"/codes/{normalize_code(code)}").json()["user_id"]


def _is_certificate_error(error: BaseException) -> bool:
    seen: BaseException | None = error
    while seen is not None:
        if isinstance(seen, ssl.SSLCertVerificationError):
            return True
        seen = seen.__cause__ or seen.__context__
    return False
