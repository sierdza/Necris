import json
import os
import struct
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

import nacl.bindings as sodium
import nacl.pwhash
from nacl.exceptions import CryptoError
from nacl.utils import random as random_bytes

from client.core.storage import (
    Contact,
    ContactState,
    KdfLimits,
    LocalStore,
    StoreAlreadyExists,
    StoredMessage,
    message_from_record,
)
from common.identity import Identity

BACKUP_EXTENSION = ".snz"
MIN_PASSWORD_LENGTH = 12
FORMAT_MARKER = b"SNZ-BACKUP"
FORMAT_VERSION = 2
READABLE_VERSIONS = (1, 2)
BACKUP_KDF = KdfLimits(
    nacl.pwhash.argon2id.OPSLIMIT_SENSITIVE, nacl.pwhash.argon2id.MEMLIMIT_SENSITIVE
)
MAX_OPSLIMIT = nacl.pwhash.argon2id.OPSLIMIT_SENSITIVE
MAX_MEMLIMIT = nacl.pwhash.argon2id.MEMLIMIT_SENSITIVE
MAX_PIECE_BYTES = 32 * 1024 * 1024

_SALT_BYTES = nacl.pwhash.argon2id.SALTBYTES
_STREAM_HEADER_BYTES = sodium.crypto_secretstream_xchacha20poly1305_HEADERBYTES
_HEADER = struct.Struct(f">{len(FORMAT_MARKER)}sB{_SALT_BYTES}sQQ{_STREAM_HEADER_BYTES}s")
_LENGTH = struct.Struct(">I")
_JSON_LENGTH = struct.Struct(">I")
_TAG_MESSAGE = sodium.crypto_secretstream_xchacha20poly1305_TAG_MESSAGE
_TAG_FINAL = sodium.crypto_secretstream_xchacha20poly1305_TAG_FINAL

_ACCOUNT, _CONTACT, _MESSAGE, _AVATAR, _END = b"A", b"C", b"M", b"V", b"E"


class BackupError(Exception):
    pass


class BackupPasswordTooShort(BackupError):
    pass


class NotABackup(BackupError):
    pass


class UnsupportedBackupVersion(BackupError):
    pass


class WrongBackupPassword(BackupError):
    pass


class BackupDamaged(BackupError):
    pass


@dataclass(frozen=True)
class BackupSummary:
    contacts: int
    messages: int
    files: int


def is_valid_password(password: str) -> bool:
    return len(password) >= MIN_PASSWORD_LENGTH


def export_backup(
    store: LocalStore, path: str | Path, password: str, kdf: KdfLimits | None = None
) -> BackupSummary:
    if not is_valid_password(password):
        raise BackupPasswordTooShort(f"At least {MIN_PASSWORD_LENGTH} characters are required.")
    kdf = kdf or BACKUP_KDF
    salt = random_bytes(_SALT_BYTES)
    state = sodium.crypto_secretstream_xchacha20poly1305_state()
    stream_header = sodium.crypto_secretstream_xchacha20poly1305_init_push(
        state, _derive_key(password, salt, kdf)
    )
    header = _HEADER.pack(
        FORMAT_MARKER, FORMAT_VERSION, salt, kdf.opslimit, kdf.memlimit, stream_header
    )
    path = Path(path)
    partial = path.with_name(path.name + ".part")
    counts = {_ACCOUNT: 0, _CONTACT: 0, _MESSAGE: 0, _AVATAR: 0, "files": 0}
    try:
        with partial.open("wb") as file:
            file.write(header)
            for kind, record, data in _records(store):
                counts[kind] += 1
                if kind == _MESSAGE:
                    counts["files"] += len(message_from_record(record).files)
                _write_piece(file, state, header, kind, record, data, _TAG_MESSAGE)
            summary = BackupSummary(counts[_CONTACT], counts[_MESSAGE], counts["files"])
            _write_piece(file, state, header, _END, asdict(summary), None, _TAG_FINAL)
            file.flush()
            os.fsync(file.fileno())
        os.replace(partial, path)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return summary


def _records(store: LocalStore) -> Iterator[tuple[bytes, dict, bytes | None]]:
    identity = store.identity()
    yield (
        _ACCOUNT,
        {
            "identity": identity.to_bytes().hex(),
            "server_url": store.server_url(),
            "settings": store.settings(),
        },
        None,
    )
    contacts = store.list_contacts()
    for contact in contacts:
        yield _CONTACT, asdict(contact), None
    for message in store.all_messages():
        contents = [store.get_file(message.id, i) or b"" for i in range(len(message.files))]
        yield _MESSAGE, asdict(message), b"".join(contents) or None
    for user_id in [identity.id] + [contact.user_id for contact in contacts]:
        avatar = store.get_avatar(user_id)
        if avatar is not None:
            yield _AVATAR, {"user_id": user_id}, avatar


def _write_piece(file, state, header: bytes, kind, record: dict, data, tag: int) -> None:
    encoded = json.dumps(record, ensure_ascii=False).encode("utf-8")
    plaintext = kind + _JSON_LENGTH.pack(len(encoded)) + encoded + (data or b"")
    piece = sodium.crypto_secretstream_xchacha20poly1305_push(state, plaintext, header, tag)
    file.write(_LENGTH.pack(len(piece)) + piece)


def restore_backup(
    path: str | Path,
    password: str,
    db_path: str | Path,
    db_password: str,
    db_kdf: KdfLimits | None = None,
) -> tuple[LocalStore, BackupSummary]:
    db_path = Path(db_path)
    if LocalStore.exists(db_path):
        raise StoreAlreadyExists(f"Store already exists: {db_path}")
    partial = db_path.with_name(db_path.name + ".restoring")
    partial.unlink(missing_ok=True)
    try:
        with Path(path).open("rb") as file:
            summary = _restore_into(file, password, partial, db_password, db_kdf)
        os.replace(partial, db_path)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return LocalStore.open(db_path, db_password), summary


def _restore_into(file, password, partial: Path, db_password, db_kdf) -> BackupSummary:
    header = file.read(_HEADER.size)
    if len(header) != _HEADER.size or not header.startswith(FORMAT_MARKER):
        raise NotABackup("Not a backup file.")
    _marker, version, salt, opslimit, memlimit, stream_header = _HEADER.unpack(header)
    if version not in READABLE_VERSIONS:
        raise UnsupportedBackupVersion(f"Backup format version {version} is not supported.")
    if not (
        nacl.pwhash.argon2id.OPSLIMIT_MIN <= opslimit <= MAX_OPSLIMIT
        and nacl.pwhash.argon2id.MEMLIMIT_MIN <= memlimit <= MAX_MEMLIMIT
    ):
        raise NotABackup("Unexpected key derivation cost.")
    state = sodium.crypto_secretstream_xchacha20poly1305_state()
    key = _derive_key(password, salt, KdfLimits(opslimit, memlimit))
    try:
        sodium.crypto_secretstream_xchacha20poly1305_init_pull(state, stream_header, key)
    except (CryptoError, ValueError) as error:
        raise NotABackup("Broken stream header.") from error

    pieces = _read_pieces(file, state, header)
    kind, record, _data = next(pieces)
    if kind != _ACCOUNT:
        raise BackupDamaged("The backup does not start with the account.")
    try:
        identity = Identity.from_bytes(bytes.fromhex(record["identity"]))
        store = LocalStore.create(partial, db_password, identity, record["server_url"], db_kdf)
    except (KeyError, TypeError, ValueError) as error:
        raise BackupDamaged("Broken account record.") from error
    try:
        for name, value in record["settings"].items():
            store.set_setting(name, value)
        for kind, record, data in pieces:
            if kind == _END:
                return _check_end(record, store)
            _restore_record(store, kind, record, data)
        raise BackupDamaged("The backup has no end record.")
    finally:
        store.close()


def _read_pieces(file, state, header: bytes) -> Iterator[tuple[bytes, dict, bytes]]:
    first = True
    while True:
        length_bytes = file.read(_LENGTH.size)
        if len(length_bytes) != _LENGTH.size:
            raise BackupDamaged("The backup is cut off.")
        (length,) = _LENGTH.unpack(length_bytes)
        if length > MAX_PIECE_BYTES:
            raise BackupDamaged("A piece of the backup is too large.")
        piece = file.read(length)
        if len(piece) != length:
            raise BackupDamaged("The backup is cut off.")
        try:
            plaintext, tag = sodium.crypto_secretstream_xchacha20poly1305_pull(state, piece, header)
        except (CryptoError, ValueError) as error:
            if first:
                raise WrongBackupPassword("Wrong password or a changed backup.") from error
            raise BackupDamaged("The backup was changed.") from error
        first = False
        record = _parse(plaintext)
        is_end = record[0] == _END
        if is_end != (tag == _TAG_FINAL):
            raise BackupDamaged("The end record is misplaced.")
        if is_end and file.read(1):
            raise BackupDamaged("Unexpected data after the end of the backup.")
        yield record
        if is_end:
            return


def _parse(plaintext: bytes) -> tuple[bytes, dict, bytes]:
    try:
        kind = plaintext[:1]
        (json_length,) = _JSON_LENGTH.unpack_from(plaintext, 1)
        start = 1 + _JSON_LENGTH.size
        record = json.loads(plaintext[start : start + json_length])
    except (struct.error, ValueError) as error:
        raise BackupDamaged("Broken record.") from error
    if not isinstance(record, dict):
        raise BackupDamaged("Broken record.")
    return kind, record, plaintext[start + json_length :]


def _restore_record(store: LocalStore, kind: bytes, record: dict, data: bytes) -> None:
    try:
        if kind == _CONTACT:
            store.save_contact(Contact(**{**record, "state": ContactState(record["state"])}))
        elif kind == _MESSAGE:
            message = message_from_record(record)
            store.add_message(message, _split_files(message, data))
        elif kind == _AVATAR:
            store.set_avatar(record["user_id"], data)
        else:
            raise BackupDamaged("Unknown record.")
    except (KeyError, TypeError, ValueError) as error:
        raise BackupDamaged("Broken record.") from error


def _split_files(message: StoredMessage, data: bytes) -> list[bytes]:
    sizes = [file.size for file in message.files]
    if sum(sizes) != len(data) or any(size < 0 for size in sizes):
        raise BackupDamaged("File sizes do not match the record.")
    contents, start = [], 0
    for size in sizes:
        contents.append(data[start : start + size])
        start += size
    return contents


def _check_end(record: dict, store: LocalStore) -> BackupSummary:
    try:
        summary = BackupSummary(**record)
    except TypeError as error:
        raise BackupDamaged("Broken end record.") from error
    if summary.contacts != len(store.list_contacts()) or summary.messages != len(
        store.all_messages()
    ):
        raise BackupDamaged("The backup does not hold what its end says.")
    return summary


def _derive_key(password: str, salt: bytes, kdf: KdfLimits) -> bytes:
    return nacl.pwhash.argon2id.kdf(
        sodium.crypto_secretstream_xchacha20poly1305_KEYBYTES,
        password.encode("utf-8"),
        salt,
        opslimit=kdf.opslimit,
        memlimit=kdf.memlimit,
    )
