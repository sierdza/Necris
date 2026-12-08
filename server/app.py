import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, status
from starlette.websockets import WebSocketDisconnect, WebSocketState

from common.identity import InvalidUserId, id_to_key
from common.protocol import (
    HEADER_SIGNATURE,
    MAX_CLOCK_SKEW_SECONDS,
    MAX_PACKET_SIZE,
    MIN_PACKET_SIZE,
    PUSH_NEW_PACKET,
    PUSH_PATH,
    InvalidRequestSignature,
    verify_request,
)
from common.shortcode import InvalidShortCode, normalize_code, short_code
from server.limits import RateLimiter, ReplayGuard
from server.store import CodeStore, PacketStore

HEADER_SENDER_ID = "X-Sender-Id"
HEADER_RECEIVED_AT = "X-Received-At"
MAX_PUSH_CONNECTIONS_PER_USER = 3
_CLOSE_POLICY = 1008
_CLOSE_TRY_LATER = 1013


class PushHub:
    def __init__(self, max_per_user: int) -> None:
        self._max_per_user = max_per_user
        self._connections: dict[str, set[WebSocket]] = {}

    def has_room(self, user_id: str) -> bool:
        return len(self._connections.get(user_id, ())) < self._max_per_user

    def add(self, user_id: str, websocket: WebSocket) -> None:
        self._connections.setdefault(user_id, set()).add(websocket)

    def remove(self, user_id: str, websocket: WebSocket) -> None:
        connections = self._connections.get(user_id)
        if connections is not None:
            connections.discard(websocket)
            if not connections:
                del self._connections[user_id]

    async def notify(self, user_id: str) -> None:
        for websocket in list(self._connections.get(user_id, ())):
            try:
                await websocket.send_text(PUSH_NEW_PACKET)
            except (WebSocketDisconnect, RuntimeError, OSError):
                self.remove(user_id, websocket)


@dataclass
class ServerConfig:
    db_path: str | Path = "messenger-server.sqlite3"
    retention_seconds: float = 24 * 60 * 60
    max_pending_bytes_per_recipient: int = 100 * 1024 * 1024
    max_sends_per_minute: int = 60
    purge_interval_seconds: float = 5 * 60
    clock: Callable[[], float] = field(default=time.time)


async def _read_body(request: Request, limit: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limit:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Packet too large.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Packet too large.")
    return bytes(body)


def create_app(config: ServerConfig) -> FastAPI:
    store = PacketStore(config.db_path, config.retention_seconds, config.clock)
    codes = CodeStore(config.db_path, config.retention_seconds, config.clock)
    send_limiter = RateLimiter(config.max_sends_per_minute, 60, config.clock)
    replay_guard = ReplayGuard(2 * MAX_CLOCK_SKEW_SECONDS, config.clock)
    push_hub = PushHub(MAX_PUSH_CONNECTIONS_PER_USER)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async def purge_periodically() -> None:
            while True:
                await asyncio.sleep(config.purge_interval_seconds)
                store.purge_expired()
                codes.purge_expired()

        task = asyncio.create_task(purge_periodically())
        try:
            yield
        finally:
            task.cancel()
            store.close()
            codes.close()

    app = FastAPI(
        title="Messenger relay server",
        lifespan=lifespan,
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )
    app.state.store = store
    app.state.codes = codes

    def authenticate(request: Request, body: bytes) -> str:
        path = request.url.path
        if request.url.query:
            path += "?" + request.url.query
        try:
            user_id = verify_request(
                request.headers, request.method, path, body, now=config.clock()
            )
        except InvalidRequestSignature as error:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(error)) from error
        if not replay_guard.first_use(request.headers[HEADER_SIGNATURE]):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Request was already used.")
        return user_id

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/packets", status_code=status.HTTP_201_CREATED)
    async def send_packet(request: Request, to: str) -> dict[str, object]:
        body = await _read_body(request, MAX_PACKET_SIZE)
        sender_id = authenticate(request, body)
        try:
            id_to_key(to)
        except InvalidUserId as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid recipient ID.") from error
        recipient_id = to.strip().lower()
        if len(body) < MIN_PACKET_SIZE:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Packet too small to be valid.")
        if not send_limiter.allow(sender_id):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many packets, slow down.")
        if store.pending_bytes(recipient_id) + len(body) > config.max_pending_bytes_per_recipient:
            raise HTTPException(status.HTTP_507_INSUFFICIENT_STORAGE, "Recipient mailbox full.")
        info = store.add(sender_id, recipient_id, body)
        await push_hub.notify(recipient_id)
        return {"id": info.id, "received_at": info.received_at}

    @app.websocket(PUSH_PATH)
    async def push_channel(websocket: WebSocket) -> None:
        try:
            user_id = verify_request(websocket.headers, "GET", PUSH_PATH, b"", now=config.clock())
        except InvalidRequestSignature:
            await websocket.close(code=_CLOSE_POLICY)
            return
        if not replay_guard.first_use(websocket.headers[HEADER_SIGNATURE]):
            await websocket.close(code=_CLOSE_POLICY)
            return
        if not push_hub.has_room(user_id):
            await websocket.close(code=_CLOSE_TRY_LATER)
            return
        await websocket.accept()
        push_hub.add(user_id, websocket)
        try:
            message = await websocket.receive()
            if message["type"] != "websocket.disconnect":
                await websocket.close(code=_CLOSE_POLICY)
        except WebSocketDisconnect:
            pass
        finally:
            push_hub.remove(user_id, websocket)
            if websocket.application_state == WebSocketState.CONNECTED:
                await websocket.close()

    @app.get("/packets")
    async def list_packets(request: Request) -> list[dict[str, object]]:
        user_id = authenticate(request, await request.body())
        return [
            {
                "id": p.id,
                "sender_id": p.sender_id,
                "size": p.size,
                "received_at": p.received_at,
            }
            for p in store.list_for(user_id)
        ]

    @app.get("/packets/{packet_id}")
    async def download_packet(request: Request, packet_id: str) -> Response:
        user_id = authenticate(request, await request.body())
        found = store.get(user_id, packet_id)
        if found is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Packet not found.")
        info, payload = found
        return Response(
            content=payload,
            media_type="application/octet-stream",
            headers={HEADER_SENDER_ID: info.sender_id, HEADER_RECEIVED_AT: str(info.received_at)},
        )

    @app.delete("/packets/{packet_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def acknowledge_packet(request: Request, packet_id: str) -> Response:
        user_id = authenticate(request, await request.body())
        if not store.delete(user_id, packet_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Packet not found.")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.put("/codes")
    async def register_code(request: Request) -> dict[str, object]:
        user_id = authenticate(request, await request.body())
        code = short_code(user_id)
        try:
            expires_at = codes.register(code, user_id)
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, "Short code collision.") from error
        return {"code": code, "expires_at": expires_at}

    @app.get("/codes/{code}")
    async def lookup_code(request: Request, code: str) -> dict[str, str]:
        authenticate(request, await request.body())
        try:
            canonical = normalize_code(code)
        except InvalidShortCode as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid short code.") from error
        user_id = codes.lookup(canonical)
        if user_id is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Short code not found or expired.")
        return {"user_id": user_id}

    return app
