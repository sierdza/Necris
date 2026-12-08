import hashlib
import json
import sqlite3
import threading
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
from pathlib import Path

import nacl.pwhash
from nacl.exceptions import CryptoError
from nacl.secret import SecretBox
from nacl.utils import random as random_bytes

from common.identity import Identity

_CHECK_VALUE = b"messenger-local-store-v1"
_DERIVED_KEY_BYTES = SecretBox.KEY_SIZE + 32


@dataclass(frozen=True)
class KdfLimits:
    opslimit: int = nacl.pwhash.argon2id.OPSLIMIT_MODERATE
    memlimit: int = nacl.pwhash.argon2id.MEMLIMIT_MODERATE


FAST_KDF_FOR_TESTS = KdfLimits(nacl.pwhash.argon2id.OPSLIMIT_MIN, nacl.pwhash.argon2id.MEMLIMIT_MIN)


class StorageError(Exception):
    pass


class WrongPassword(StorageError):
    pass


class StoreAlreadyExists(StorageError):
    pass


class StoreNotFound(StorageError):
    pass


class ContactState(StrEnum):
    CONTACT = "contact"
    REQUEST = "request"
    BLOCKED = "blocked"


class MessageStatus(StrEnum):
    SENDING = "sending"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    RECEIVED = "received"


class Direction(StrEnum):
    INCOMING = "in"
    OUTGOING = "out"


@dataclass(frozen=True)
class Contact:
    user_id: str
    state: ContactState
    added_at: float
    alias: str | None = None
    verified: bool = False
    unread: int = 0
    display_name: str | None = None
    has_avatar: bool = False
    profile_at: float = 0.0
    profile_sent: int = 0
    knows_me: bool = False


@dataclass(frozen=True)
class StoredFile:
    name: str
    mime: str
    size: int


@dataclass(frozen=True)
class StoredMessage:
    id: str
    peer_id: str
    direction: Direction
    text: str
    sent_at: float
    status: MessageStatus
    received_at: float | None = None
    files: tuple[StoredFile, ...] = ()

    @property
    def has_files(self) -> bool:
        return bool(self.files)


def message_from_record(record: dict) -> StoredMessage:
    record = dict(record)
    name = record.pop("file_name", None)
    mime = record.pop("file_mime", None)
    size = record.pop("file_size", None)
    files = [StoredFile(**file) for file in record.pop("files", [])]
    if name is not None:
        files.append(StoredFile(name=name, mime=mime or "", size=size or 0))
    return StoredMessage(
        **{
            **record,
            "direction": Direction(record["direction"]),
            "status": MessageStatus(record["status"]),
            "files": tuple(files),
        }
    )


_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS contacts (peer_key BLOB PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
    seq      INTEGER PRIMARY KEY AUTOINCREMENT,
    msg_key  BLOB NOT NULL UNIQUE,
    peer_key BLOB NOT NULL,
    data     BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_peer ON messages (peer_key, seq);
CREATE TABLE IF NOT EXISTS outbox (msg_key BLOB PRIMARY KEY);
CREATE TABLE IF NOT EXISTS attachments (msg_key BLOB PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS message_files (
    msg_key  BLOB NOT NULL,
    position INTEGER NOT NULL,
    data     BLOB NOT NULL,
    PRIMARY KEY (msg_key, position)
);
CREATE TABLE IF NOT EXISTS avatars (peer_key BLOB PRIMARY KEY, data BLOB NOT NULL);
"""


class LocalStore:
    def __init__(self, db: sqlite3.Connection, box: SecretBox, index_key: bytes) -> None:
        self._db = db
        self._box = box
        self._index_key = index_key
        self._lock = threading.Lock()

    @staticmethod
    def exists(path: str | Path) -> bool:
        return Path(path).is_file()

    @classmethod
    def create(
        cls,
        path: str | Path,
        password: str,
        identity: Identity,
        server_url: str,
        kdf: KdfLimits | None = None,
    ) -> "LocalStore":
        if cls.exists(path):
            raise StoreAlreadyExists(f"Store already exists: {path}")
        kdf = kdf or KdfLimits()
        salt = random_bytes(nacl.pwhash.argon2id.SALTBYTES)
        db = cls._connect(path)
        store = cls(db, *cls._derive_keys(password, salt, kdf))
        with db:
            for name, value in [
                ("salt", salt),
                ("opslimit", str(kdf.opslimit).encode()),
                ("memlimit", str(kdf.memlimit).encode()),
                ("check", store._seal(_CHECK_VALUE)),
                ("identity", store._seal(identity.to_bytes())),
                ("server_url", store._seal(server_url.encode())),
            ]:
                db.execute("INSERT INTO meta (name, value) VALUES (?, ?)", (name, value))
        return store

    @classmethod
    def open(cls, path: str | Path, password: str) -> "LocalStore":
        if not cls.exists(path):
            raise StoreNotFound(f"No store at: {path}")
        db = cls._connect(path)
        meta = dict(db.execute("SELECT name, value FROM meta").fetchall())
        kdf = KdfLimits(int(meta["opslimit"]), int(meta["memlimit"]))
        store = cls(db, *cls._derive_keys(password, meta["salt"], kdf))
        try:
            check = store._open_sealed(meta["check"])
        except WrongPassword:
            db.close()
            raise
        if check != _CHECK_VALUE:
            db.close()
            raise WrongPassword("Store check value mismatch.")
        return store

    @staticmethod
    def _connect(path: str | Path) -> sqlite3.Connection:
        db = sqlite3.connect(str(path), check_same_thread=False)
        db.execute("PRAGMA secure_delete = ON")
        db.executescript(_SCHEMA)
        return db

    @staticmethod
    def _derive_keys(password: str, salt: bytes, kdf: KdfLimits) -> tuple[SecretBox, bytes]:
        material = nacl.pwhash.argon2id.kdf(
            _DERIVED_KEY_BYTES,
            password.encode("utf-8"),
            salt,
            opslimit=kdf.opslimit,
            memlimit=kdf.memlimit,
        )
        return SecretBox(material[: SecretBox.KEY_SIZE]), material[SecretBox.KEY_SIZE :]

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _seal(self, plaintext: bytes) -> bytes:
        return bytes(self._box.encrypt(plaintext))

    def _open_sealed(self, ciphertext: bytes) -> bytes:
        try:
            return self._box.decrypt(ciphertext)
        except CryptoError as error:
            raise WrongPassword("Could not decrypt local data.") from error

    def _index(self, kind: bytes, value: str) -> bytes:
        return hashlib.blake2b(
            value.encode("utf-8"), key=self._index_key, digest_size=16, person=kind
        ).digest()

    def _peer_key(self, user_id: str) -> bytes:
        return self._index(b"peer", user_id.strip().lower())

    def _msg_key(self, message_id: str) -> bytes:
        return self._index(b"message", message_id)

    def _seal_json(self, record: dict) -> bytes:
        return self._seal(json.dumps(record, ensure_ascii=False).encode("utf-8"))

    def _open_json(self, blob: bytes) -> dict:
        return json.loads(self._open_sealed(blob))

    def identity(self) -> Identity:
        return Identity.from_bytes(self._get_meta("identity"))

    def server_url(self) -> str:
        return self._get_meta("server_url").decode()

    def set_server_url(self, url: str) -> None:
        with self._lock, self._db:
            self._db.execute(
                "UPDATE meta SET value = ? WHERE name = 'server_url'", (self._seal(url.encode()),)
            )

    def get_setting(self, name: str) -> str | None:
        with self._lock:
            row = self._db.execute(
                "SELECT value FROM meta WHERE name = ?", (f"setting:{name}",)
            ).fetchone()
        return None if row is None else self._open_sealed(row[0]).decode()

    def set_setting(self, name: str, value: str) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO meta (name, value) VALUES (?, ?)",
                (f"setting:{name}", self._seal(value.encode())),
            )

    def settings(self) -> dict[str, str]:
        with self._lock:
            rows = self._db.execute(
                "SELECT name, value FROM meta WHERE name LIKE 'setting:%'"
            ).fetchall()
        return {
            name.removeprefix("setting:"): self._open_sealed(value).decode() for name, value in rows
        }

    def _get_meta(self, name: str) -> bytes:
        with self._lock:
            row = self._db.execute("SELECT value FROM meta WHERE name = ?", (name,)).fetchone()
        return self._open_sealed(row[0])

    def save_contact(self, contact: Contact) -> None:
        record = asdict(contact)
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO contacts (peer_key, data) VALUES (?, ?)",
                (self._peer_key(contact.user_id), self._seal_json(record)),
            )

    def get_contact(self, user_id: str) -> Contact | None:
        with self._lock:
            row = self._db.execute(
                "SELECT data FROM contacts WHERE peer_key = ?", (self._peer_key(user_id),)
            ).fetchone()
        return None if row is None else self._contact_from(row[0])

    def delete_contact(self, user_id: str) -> None:
        peer_key = self._peer_key(user_id)
        with self._lock, self._db:
            self._db.execute("DELETE FROM contacts WHERE peer_key = ?", (peer_key,))
            self._db.execute("DELETE FROM avatars WHERE peer_key = ?", (peer_key,))

    def set_avatar(self, user_id: str, data: bytes | None) -> None:
        peer_key = self._peer_key(user_id)
        with self._lock, self._db:
            if data is None:
                self._db.execute("DELETE FROM avatars WHERE peer_key = ?", (peer_key,))
            else:
                self._db.execute(
                    "INSERT OR REPLACE INTO avatars (peer_key, data) VALUES (?, ?)",
                    (peer_key, self._seal(data)),
                )

    def get_avatar(self, user_id: str) -> bytes | None:
        with self._lock:
            row = self._db.execute(
                "SELECT data FROM avatars WHERE peer_key = ?", (self._peer_key(user_id),)
            ).fetchone()
        return None if row is None else self._open_sealed(row[0])

    def list_contacts(self, state: ContactState | None = None) -> list[Contact]:
        with self._lock:
            rows = self._db.execute("SELECT data FROM contacts").fetchall()
        contacts = [self._contact_from(row[0]) for row in rows]
        if state is not None:
            contacts = [c for c in contacts if c.state == state]
        return sorted(contacts, key=lambda c: c.added_at)

    def _contact_from(self, blob: bytes) -> Contact:
        record = self._open_json(blob)
        return Contact(**{**record, "state": ContactState(record["state"])})

    def add_message(self, message: StoredMessage, contents: Sequence[bytes] = ()) -> bool:
        if len(contents) != len(message.files):
            raise ValueError("Every file of the message needs its content.")
        msg_key = self._msg_key(message.id)
        with self._lock, self._db:
            exists = self._db.execute(
                "SELECT 1 FROM messages WHERE msg_key = ?", (msg_key,)
            ).fetchone()
            if exists:
                return False
            self._db.execute(
                "INSERT INTO messages (msg_key, peer_key, data) VALUES (?, ?, ?)",
                (msg_key, self._peer_key(message.peer_id), self._seal_json(asdict(message))),
            )
            if message.status == MessageStatus.SENDING:
                self._db.execute("INSERT INTO outbox (msg_key) VALUES (?)", (msg_key,))
            self._db.executemany(
                "INSERT INTO message_files (msg_key, position, data) VALUES (?, ?, ?)",
                [(msg_key, i, self._seal(data)) for i, data in enumerate(contents)],
            )
        return True

    def get_file(self, message_id: str, position: int = 0) -> bytes | None:
        msg_key = self._msg_key(message_id)
        with self._lock:
            row = self._db.execute(
                "SELECT data FROM message_files WHERE msg_key = ? AND position = ?",
                (msg_key, position),
            ).fetchone()
            if row is None and position == 0:
                row = self._find_legacy_single_attachment(msg_key)
        return None if row is None else self._open_sealed(row[0])

    def _find_legacy_single_attachment(self, msg_key: bytes) -> tuple[bytes] | None:
        return self._db.execute(
            "SELECT data FROM attachments WHERE msg_key = ?", (msg_key,)
        ).fetchone()

    def get_message(self, message_id: str) -> StoredMessage | None:
        with self._lock:
            row = self._db.execute(
                "SELECT data FROM messages WHERE msg_key = ?", (self._msg_key(message_id),)
            ).fetchone()
        return None if row is None else self._message_from(row[0])

    def update_status(self, message_id: str, status: MessageStatus) -> StoredMessage | None:
        message = self.get_message(message_id)
        if message is None:
            return None
        updated = replace(message, status=status)
        msg_key = self._msg_key(message_id)
        with self._lock, self._db:
            self._db.execute(
                "UPDATE messages SET data = ? WHERE msg_key = ?",
                (self._seal_json(asdict(updated)), msg_key),
            )
            if status != MessageStatus.SENDING:
                self._db.execute("DELETE FROM outbox WHERE msg_key = ?", (msg_key,))
        return updated

    def messages_with(self, peer_id: str) -> list[StoredMessage]:
        with self._lock:
            rows = self._db.execute(
                "SELECT data FROM messages WHERE peer_key = ? ORDER BY seq",
                (self._peer_key(peer_id),),
            ).fetchall()
        return [self._message_from(row[0]) for row in rows]

    def all_messages(self) -> list[StoredMessage]:
        with self._lock:
            rows = self._db.execute("SELECT data FROM messages ORDER BY seq").fetchall()
        return [self._message_from(row[0]) for row in rows]

    def pending_outgoing(self) -> list[StoredMessage]:
        with self._lock:
            rows = self._db.execute(
                "SELECT m.data FROM outbox o JOIN messages m ON m.msg_key = o.msg_key"
                " ORDER BY m.seq"
            ).fetchall()
        return [self._message_from(row[0]) for row in rows]

    def delete_conversation(self, peer_id: str) -> None:
        peer_key = self._peer_key(peer_id)
        with self._lock, self._db:
            self._db.execute(
                "DELETE FROM outbox WHERE msg_key IN"
                " (SELECT msg_key FROM messages WHERE peer_key = ?)",
                (peer_key,),
            )
            self._db.execute(
                "DELETE FROM attachments WHERE msg_key IN"
                " (SELECT msg_key FROM messages WHERE peer_key = ?)",
                (peer_key,),
            )
            self._db.execute(
                "DELETE FROM message_files WHERE msg_key IN"
                " (SELECT msg_key FROM messages WHERE peer_key = ?)",
                (peer_key,),
            )
            self._db.execute("DELETE FROM messages WHERE peer_key = ?", (peer_key,))

    def _message_from(self, blob: bytes) -> StoredMessage:
        return message_from_record(self._open_json(blob))
