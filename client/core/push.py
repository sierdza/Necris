import threading
from collections.abc import Callable
from typing import Protocol

from websockets.exceptions import WebSocketException

from client.core.api import ServerError
from common.protocol import PUSH_NEW_PACKET

FIRST_RETRY_SECONDS = 1.0
MAX_RETRY_SECONDS = 30.0


class PushConnection(Protocol):
    def __enter__(self): ...

    def __exit__(self, *exc_info: object) -> None: ...

    def __iter__(self): ...

    def close(self) -> None: ...


class PushListener:
    def __init__(
        self,
        open_connection: Callable[[], PushConnection],
        on_signal: Callable[[], None],
        first_retry: float = FIRST_RETRY_SECONDS,
        max_retry: float = MAX_RETRY_SECONDS,
    ) -> None:
        self._open = open_connection
        self._on_signal = on_signal
        self._first_retry = first_retry
        self._max_retry = max_retry
        self._stopping = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._connection: PushConnection | None = None
        self._thread: threading.Thread | None = None
        self.connected = threading.Event()

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="push-listener", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stopping.set()
        self._wake.set()
        self._drop_connection()
        if self._thread is not None:
            self._thread.join(timeout)

    def reconnect(self) -> None:
        self._wake.set()
        self._drop_connection()

    def _drop_connection(self) -> None:
        with self._lock:
            connection = self._connection
        if connection is not None:
            connection.close()

    def _run(self) -> None:
        delay = self._first_retry
        while not self._stopping.is_set():
            self._wake.clear()
            try:
                connection = self._open()
            except ServerError:
                self._wake.wait(delay)
                delay = min(delay * 2, self._max_retry)
                continue
            with self._lock:
                self._connection = connection
            if self._stopping.is_set():
                connection.close()
                break
            delay = self._first_retry
            self.connected.set()
            self._on_signal()
            try:
                with connection:
                    for message in connection:
                        if message == PUSH_NEW_PACKET:
                            self._on_signal()
            except (WebSocketException, OSError):
                pass
            finally:
                self.connected.clear()
                with self._lock:
                    self._connection = None
                connection.close()
            if not self._wake.is_set():
                self._wake.wait(delay)
