import base64
import binascii
import json
import re
from dataclasses import dataclass

from nacl.utils import random as random_bytes

FORMAT_VERSION = 1
MESSAGE_ID_BYTES = 16
MAX_LEGACY_FILE_BYTES = 5 * 1024 * 1024
MAX_FILES_PER_MESSAGE = 10
MAX_POST_BYTES = 20 * 1024 * 1024
MAX_FILE_NAME_LENGTH = 255
MAX_DISPLAY_NAME_LENGTH = 64
MAX_AVATAR_BYTES = 100 * 1024
_MIME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9.+-]{0,63}/[a-z0-9][a-z0-9.+-]{0,63}$")
_FORBIDDEN_NAME_CHARACTERS = set('/\\:*?"<>|') | {chr(code) for code in range(32)}
_IMAGE_SIGNATURES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")


class MalformedMessage(ValueError):
    pass


@dataclass(frozen=True)
class TextMessage:
    id: str
    sent_at: float
    text: str


@dataclass(frozen=True)
class DeliveryReceipt:
    id: str
    sent_at: float
    for_id: str


@dataclass(frozen=True)
class FileMessage:
    id: str
    sent_at: float
    name: str
    mime: str
    data: bytes


@dataclass(frozen=True)
class AttachedFile:
    name: str
    mime: str
    data: bytes


@dataclass(frozen=True)
class PostMessage:
    id: str
    sent_at: float
    text: str
    files: tuple[AttachedFile, ...]


def post_size(text: str, files: tuple[AttachedFile, ...] | list[AttachedFile]) -> int:
    return len(text.encode("utf-8")) + sum(len(file.data) for file in files)


def check_post(text: str, files: tuple[AttachedFile, ...] | list[AttachedFile]) -> None:
    if not text.strip() and not files:
        raise MalformedMessage("Empty message.")
    if len(files) > MAX_FILES_PER_MESSAGE:
        raise MalformedMessage("Too many files.")
    if post_size(text, files) > MAX_POST_BYTES:
        raise MalformedMessage("Message too large.")
    for file in files:
        if not is_valid_file_name(file.name) or not is_valid_mime(file.mime):
            raise MalformedMessage("Invalid file name or type.")


@dataclass(frozen=True)
class ProfileMessage:
    id: str
    sent_at: float
    display_name: str | None
    avatar: bytes | None


Message = TextMessage | DeliveryReceipt | FileMessage | ProfileMessage | PostMessage


def is_valid_file_name(name: object) -> bool:
    return (
        isinstance(name, str)
        and 0 < len(name) <= MAX_FILE_NAME_LENGTH
        and name not in (".", "..")
        and not set(name) & _FORBIDDEN_NAME_CHARACTERS
    )


def is_valid_mime(mime: object) -> bool:
    return isinstance(mime, str) and _MIME_PATTERN.match(mime) is not None


def is_valid_display_name(name: object) -> bool:
    return (
        isinstance(name, str)
        and 0 < len(name) <= MAX_DISPLAY_NAME_LENGTH
        and name.strip() == name
        and not any(ord(character) < 32 for character in name)
    )


def is_valid_avatar(data: object) -> bool:
    return (
        isinstance(data, bytes)
        and 0 < len(data) <= MAX_AVATAR_BYTES
        and data.startswith(_IMAGE_SIGNATURES)
    )


def new_message_id() -> str:
    return random_bytes(MESSAGE_ID_BYTES).hex()


def encode(message: Message) -> bytes:
    document: dict[str, object] = {
        "v": FORMAT_VERSION,
        "id": message.id,
        "sent_at": message.sent_at,
    }
    if isinstance(message, TextMessage):
        document.update(type="text", text=message.text)
    elif isinstance(message, DeliveryReceipt):
        document.update(type="receipt", **{"for": message.for_id})
    elif isinstance(message, FileMessage):
        document.update(type="file", name=message.name, mime=message.mime, data=_b64(message.data))
    elif isinstance(message, PostMessage):
        files = [{"name": f.name, "mime": f.mime, "data": _b64(f.data)} for f in message.files]
        document.update(type="post", text=message.text, files=files)
    elif isinstance(message, ProfileMessage):
        avatar = None if message.avatar is None else _b64(message.avatar)
        document.update(type="profile", name=message.display_name, avatar=avatar)
    else:
        raise TypeError(f"Unsupported message type: {type(message).__name__}")
    return json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _from_b64(value: object, max_bytes: int) -> bytes:
    if not isinstance(value, str) or len(value) > 4 * (max_bytes // 3 + 1):
        raise MalformedMessage("Invalid or too large base64 data.")
    try:
        data = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as error:
        raise MalformedMessage("Invalid base64 data.") from error
    if len(data) > max_bytes:
        raise MalformedMessage("Data too large.")
    return data


def _is_message_id(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 2 * MESSAGE_ID_BYTES:
        return False
    try:
        bytes.fromhex(value)
    except ValueError:
        return False
    return True


def decode(data: bytes) -> Message:
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise MalformedMessage("Content is not valid UTF-8 JSON.") from error
    if not isinstance(document, dict):
        raise MalformedMessage("Content is not a JSON object.")
    if document.get("v") != FORMAT_VERSION:
        raise MalformedMessage("Unsupported format version.")

    message_id = document.get("id")
    sent_at = document.get("sent_at")
    if not _is_message_id(message_id):
        raise MalformedMessage("Invalid message ID.")
    if isinstance(sent_at, bool) or not isinstance(sent_at, int | float):
        raise MalformedMessage("Invalid send time.")

    kind = document.get("type")
    if kind == "text":
        text = document.get("text")
        if not isinstance(text, str):
            raise MalformedMessage("Text message without text.")
        return TextMessage(id=message_id, sent_at=float(sent_at), text=text)
    if kind == "receipt":
        for_id = document.get("for")
        if not _is_message_id(for_id):
            raise MalformedMessage("Receipt without a valid message ID.")
        return DeliveryReceipt(id=message_id, sent_at=float(sent_at), for_id=for_id)
    if kind == "file":
        return _decode_file(document, message_id, float(sent_at))
    if kind == "profile":
        return _decode_profile(document, message_id, float(sent_at))
    if kind == "post":
        return _decode_post(document, message_id, float(sent_at))
    raise MalformedMessage(f"Unknown message type: {kind!r}")


def _decode_file(document: dict, message_id: str, sent_at: float) -> FileMessage:
    name, mime = document.get("name"), document.get("mime")
    if not is_valid_file_name(name):
        raise MalformedMessage("Invalid file name.")
    if not is_valid_mime(mime):
        raise MalformedMessage("Invalid file type.")
    data = _from_b64(document.get("data"), MAX_LEGACY_FILE_BYTES)
    return FileMessage(id=message_id, sent_at=sent_at, name=name, mime=mime, data=data)


def _decode_post(document: dict, message_id: str, sent_at: float) -> PostMessage:
    text, entries = document.get("text"), document.get("files")
    if not isinstance(text, str) or not isinstance(entries, list):
        raise MalformedMessage("Post without text or file list.")
    if len(entries) > MAX_FILES_PER_MESSAGE:
        raise MalformedMessage("Too many files.")
    files = []
    budget = MAX_POST_BYTES - len(text.encode("utf-8"))
    for entry in entries:
        if not isinstance(entry, dict):
            raise MalformedMessage("Invalid file entry.")
        data = _from_b64(entry.get("data"), max(budget, 0))
        budget -= len(data)
        files.append(AttachedFile(name=entry.get("name"), mime=entry.get("mime"), data=data))
    check_post(text, files)
    return PostMessage(id=message_id, sent_at=sent_at, text=text, files=tuple(files))


def _decode_profile(document: dict, message_id: str, sent_at: float) -> ProfileMessage:
    name, avatar_text = document.get("name"), document.get("avatar")
    if name is not None and not is_valid_display_name(name):
        raise MalformedMessage("Invalid display name.")
    avatar = None if avatar_text is None else _from_b64(avatar_text, MAX_AVATAR_BYTES)
    if avatar is not None and not is_valid_avatar(avatar):
        raise MalformedMessage("Avatar is not a small PNG or JPEG image.")
    return ProfileMessage(id=message_id, sent_at=sent_at, display_name=name, avatar=avatar)
