"""Tests for the plaintext message format."""

import base64
import json

import pytest

from common.messages import (
    MAX_FILES_PER_MESSAGE,
    MAX_LEGACY_FILE_BYTES,
    MAX_POST_BYTES,
    AttachedFile,
    DeliveryReceipt,
    FileMessage,
    MalformedMessage,
    PostMessage,
    ProfileMessage,
    TextMessage,
    decode,
    encode,
    new_message_id,
)
from common.protocol import MAX_PACKET_SIZE, MIN_PACKET_SIZE

NOW = 1_800_000_000.5


def _doc(**fields) -> bytes:
    base = {"v": 1, "id": "ab" * 16, "sent_at": NOW, "type": "text", "text": "hej"}
    base.update(fields)
    return json.dumps({k: v for k, v in base.items() if v is not ...}).encode()


def test_text_message_round_trip():
    message = TextMessage(id=new_message_id(), sent_at=NOW, text="Cześć Bartek! 👋")
    assert decode(encode(message)) == message


def test_receipt_round_trip():
    receipt = DeliveryReceipt(id=new_message_id(), sent_at=NOW, for_id=new_message_id())
    assert decode(encode(receipt)) == receipt


def test_empty_and_multiline_text():
    for text in ["", "pierwsza linia\ndruga linia"]:
        message = TextMessage(id=new_message_id(), sent_at=NOW, text=text)
        assert decode(encode(message)).text == text


def test_message_ids_are_unique():
    assert len({new_message_id() for _ in range(1000)}) == 1000


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\xff\xfe not utf-8",
        b"not json",
        b"[1, 2, 3]",
        _doc(v=2),
        _doc(v=...),
        _doc(id="too-short"),
        _doc(id="zz" * 16),
        _doc(sent_at="yesterday"),
        _doc(sent_at=True),
        _doc(type="unknown"),
        _doc(type=...),
        _doc(text=...),
        _doc(text=123),
        _doc(type="receipt", text=..., **{"for": "nope"}),
    ],
)
def test_malformed_content_is_rejected(data):
    with pytest.raises(MalformedMessage):
        decode(data)


# --- Files and profiles (stage 6) ---

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
JPEG = b"\xff\xd8\xff" + b"\x00" * 100


def _file(**fields) -> bytes:
    base = {"type": "file", "name": "zdjęcie.png", "mime": "image/png", "data": "AAEC"}
    base.update(fields)
    return _doc(text=..., **base)


def _profile(**fields) -> bytes:
    base = {"type": "profile", "name": "Ala", "avatar": None}
    base.update(fields)
    return _doc(text=..., **base)


def test_file_message_round_trip():
    message = FileMessage(
        id=new_message_id(),
        sent_at=NOW,
        name="umowa (1).pdf",
        mime="application/pdf",
        data=bytes(range(256)),
    )
    assert decode(encode(message)) == message


def test_five_megabyte_file_fits_in_one_packet():
    message = FileMessage(
        id=new_message_id(),
        sent_at=NOW,
        name="duży.bin",
        mime="application/octet-stream",
        data=b"\xff" * MAX_LEGACY_FILE_BYTES,
    )
    encoded = encode(message)
    assert len(encoded) + MIN_PACKET_SIZE <= MAX_PACKET_SIZE
    assert decode(encoded).data == message.data


def test_file_over_five_megabytes_is_rejected():
    too_big = base64.b64encode(b"\x00" * (MAX_LEGACY_FILE_BYTES + 1)).decode()
    with pytest.raises(MalformedMessage):
        decode(_file(data=too_big))


@pytest.mark.parametrize(
    "name",
    [
        "",
        "..",
        ".",
        "../../Windows/system32/evil.dll",
        "C:\\autoexec.bat",
        "a/b.txt",
        "nazwa\x00.txt",
        "con?.txt",
        "x" * 256,
        123,
        None,
    ],
)
def test_file_names_with_paths_or_forbidden_characters_are_rejected(name):
    """A sender must not be able to choose where the file lands on the recipient's disk."""
    with pytest.raises(MalformedMessage):
        decode(_file(name=name))


@pytest.mark.parametrize("mime", ["", "image", "IMAGE/PNG", "text/html; charset=x", 5, None])
def test_invalid_file_types_are_rejected(mime):
    with pytest.raises(MalformedMessage):
        decode(_file(mime=mime))


@pytest.mark.parametrize("data", ["***", "AAE", 12, None])
def test_invalid_file_content_is_rejected(data):
    with pytest.raises(MalformedMessage):
        decode(_file(data=data))


def test_profile_round_trip_with_and_without_avatar():
    for name, avatar in [("Ala", PNG), ("Ala z Krakowa", JPEG), (None, None), ("Bartek", None)]:
        message = ProfileMessage(id=new_message_id(), sent_at=NOW, display_name=name, avatar=avatar)
        assert decode(encode(message)) == message


@pytest.mark.parametrize("name", ["", " Ala", "Ala ", "Ala\nBank", "x" * 65, 7])
def test_invalid_display_names_are_rejected(name):
    with pytest.raises(MalformedMessage):
        decode(_profile(name=name))


@pytest.mark.parametrize(
    "avatar",
    [
        b"GIF89a" + b"\x00" * 50,
        b"<svg></svg>",
        b"MZ\x90\x00",
        PNG[:0],
        b"\x89PNG\r\n\x1a\n" * 13000,
    ],
    ids=["gif", "svg", "exe", "empty", "too-big"],
)
def test_avatar_must_be_a_small_png_or_jpeg(avatar):
    with pytest.raises(MalformedMessage):
        decode(_profile(avatar=base64.b64encode(avatar).decode()))


# --- Text and several files in one message (stage 9) ---


def _post(text="Zobacz pliki", files=None) -> PostMessage:
    if files is None:
        files = (
            AttachedFile("umowa.pdf", "application/pdf", b"%PDF-1.4"),
            AttachedFile("kot.png", "image/png", b"\x89PNG\r\n"),
        )
    return PostMessage(id=new_message_id(), sent_at=NOW, text=text, files=tuple(files))


def _post_doc(**fields) -> bytes:
    document = json.loads(encode(_post()))
    document.update(fields)
    return json.dumps(document).encode()


def test_post_with_text_and_files_round_trip():
    message = _post()
    assert decode(encode(message)) == message


def test_post_with_only_files_or_only_text_is_valid():
    assert decode(encode(_post(text=""))).text == ""
    assert decode(encode(_post(files=()))).files == ()


def test_largest_post_fits_in_one_packet():
    """20 MB in total, spread over the maximum number of files."""
    size = MAX_POST_BYTES // MAX_FILES_PER_MESSAGE
    files = [
        AttachedFile(f"plik-{n}.bin", "application/octet-stream", b"\xff" * size)
        for n in range(MAX_FILES_PER_MESSAGE)
    ]
    encoded = encode(_post(text="", files=files))
    assert len(encoded) + MIN_PACKET_SIZE <= MAX_PACKET_SIZE
    assert MAX_PACKET_SIZE < 29 * 1000 * 1000  # "about 28 MB" (plan.md)
    assert len(decode(encoded).files) == MAX_FILES_PER_MESSAGE


@pytest.mark.parametrize(
    "fields",
    [
        {"text": "", "files": []},  # empty
        {"text": "   ", "files": []},  # only spaces
        {"text": 5},
        {"files": "nie lista"},
        {"files": ["nie obiekt"]},
        {"files": [{"name": "../x", "mime": "text/plain", "data": "YQ=="}]},
        {"files": [{"name": "a.txt", "mime": "zly typ", "data": "YQ=="}]},
        {"files": [{"name": "a.txt", "mime": "text/plain", "data": "!!!"}]},
        {"files": [{"name": "a.txt", "mime": "text/plain", "data": "YQ=="}] * 11},  # too many
    ],
)
def test_invalid_posts_are_rejected(fields):
    with pytest.raises(MalformedMessage):
        decode(_post_doc(**fields))


def test_post_over_twenty_megabytes_in_total_is_rejected():
    half = base64.b64encode(b"\x00" * (MAX_POST_BYTES // 2 + 1)).decode()
    entry = {"name": "pol.bin", "mime": "application/octet-stream", "data": half}
    with pytest.raises(MalformedMessage):
        decode(_post_doc(text="", files=[entry, entry]))


def test_text_counts_towards_the_twenty_megabytes():
    data = base64.b64encode(b"\x00" * MAX_POST_BYTES).decode()
    entry = {"name": "caly.bin", "mime": "application/octet-stream", "data": data}
    assert len(decode(_post_doc(text="", files=[entry])).files[0].data) == MAX_POST_BYTES
    with pytest.raises(MalformedMessage):
        decode(_post_doc(text="x", files=[entry]))
