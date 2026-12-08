import sqlite3
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS packets (
    id           TEXT PRIMARY KEY,
    sender_id    TEXT NOT NULL,
    recipient_id TEXT NOT NULL,
    size         INTEGER NOT NULL,
    received_at  REAL NOT NULL,
    payload      BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS packets_by_recipient ON packets (recipient_id, received_at);
"""


@dataclass(frozen=True)
class PacketInfo:
    id: str
    sender_id: str
    size: int
    received_at: float


class PacketStore:
    def __init__(
        self, db_path: str | Path, retention_seconds: float, clock: Callable[[], float]
    ) -> None:
        self._retention_seconds = retention_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._db.execute("PRAGMA secure_delete = ON")
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _oldest_allowed(self) -> float:
        return self._clock() - self._retention_seconds

    def add(self, sender_id: str, recipient_id: str, payload: bytes) -> PacketInfo:
        info = PacketInfo(
            id=uuid.uuid4().hex, sender_id=sender_id, size=len(payload), received_at=self._clock()
        )
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO packets (id, sender_id, recipient_id, size, received_at, payload)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (info.id, sender_id, recipient_id, info.size, info.received_at, payload),
            )
        return info

    def pending_bytes(self, recipient_id: str) -> int:
        with self._lock:
            row = self._db.execute(
                "SELECT COALESCE(SUM(size), 0) FROM packets"
                " WHERE recipient_id = ? AND received_at >= ?",
                (recipient_id, self._oldest_allowed()),
            ).fetchone()
        return int(row[0])

    def list_for(self, recipient_id: str) -> list[PacketInfo]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, sender_id, size, received_at FROM packets"
                " WHERE recipient_id = ? AND received_at >= ? ORDER BY received_at, id",
                (recipient_id, self._oldest_allowed()),
            ).fetchall()
        return [PacketInfo(*row) for row in rows]

    def get(self, recipient_id: str, packet_id: str) -> tuple[PacketInfo, bytes] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT id, sender_id, size, received_at, payload FROM packets"
                " WHERE id = ? AND recipient_id = ? AND received_at >= ?",
                (packet_id, recipient_id, self._oldest_allowed()),
            ).fetchone()
        if row is None:
            return None
        return PacketInfo(*row[:4]), bytes(row[4])

    def delete(self, recipient_id: str, packet_id: str) -> bool:
        with self._lock, self._db:
            cursor = self._db.execute(
                "DELETE FROM packets WHERE id = ? AND recipient_id = ?", (packet_id, recipient_id)
            )
        return cursor.rowcount > 0

    def purge_expired(self) -> int:
        with self._lock, self._db:
            cursor = self._db.execute(
                "DELETE FROM packets WHERE received_at < ?", (self._oldest_allowed(),)
            )
        return cursor.rowcount

    def count_all(self) -> int:
        with self._lock:
            return int(self._db.execute("SELECT COUNT(*) FROM packets").fetchone()[0])


_CODES_SCHEMA = """
CREATE TABLE IF NOT EXISTS short_codes (
    code          TEXT PRIMARY KEY,
    user_id       TEXT NOT NULL,
    registered_at REAL NOT NULL
);
"""


class CodeStore:
    def __init__(
        self, db_path: str | Path, retention_seconds: float, clock: Callable[[], float]
    ) -> None:
        self._retention_seconds = retention_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False, timeout=10)
        self._db.execute("PRAGMA secure_delete = ON")
        self._db.executescript(_CODES_SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _oldest_allowed(self) -> float:
        return self._clock() - self._retention_seconds

    def register(self, code: str, user_id: str) -> float:
        now = self._clock()
        with self._lock, self._db:
            row = self._db.execute(
                "SELECT user_id FROM short_codes WHERE code = ? AND registered_at >= ?",
                (code, self._oldest_allowed()),
            ).fetchone()
            if row is not None and row[0] != user_id:
                raise ValueError("Short code collision.")
            self._db.execute(
                "INSERT OR REPLACE INTO short_codes (code, user_id, registered_at)"
                " VALUES (?, ?, ?)",
                (code, user_id, now),
            )
        return now + self._retention_seconds

    def lookup(self, code: str) -> str | None:
        with self._lock:
            row = self._db.execute(
                "SELECT user_id FROM short_codes WHERE code = ? AND registered_at >= ?",
                (code, self._oldest_allowed()),
            ).fetchone()
        return None if row is None else row[0]

    def purge_expired(self) -> int:
        with self._lock, self._db:
            cursor = self._db.execute(
                "DELETE FROM short_codes WHERE registered_at < ?", (self._oldest_allowed(),)
            )
        return cursor.rowcount
