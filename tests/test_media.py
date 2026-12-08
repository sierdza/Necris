"""Tests for client/core/media.py: films and sounds are recognised by content, not by name."""

import io
import wave

import pytest

from client.core.media import MediaKind, format_duration, media_kind
from client.gui.media_samples import SAMPLE_GIF, SAMPLE_MP3, SAMPLE_MP4, SAMPLE_WEBM


def _wav() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(8000)
        file.writeframes(b"\x00\x00" * 800)
    return buffer.getvalue()


def _iso(brand: bytes) -> bytes:
    return b"\x00\x00\x00\x20ftyp" + brand + b"\x00" * 52


@pytest.mark.parametrize("data", [SAMPLE_MP4, SAMPLE_WEBM, _iso(b"qt  "), _iso(b"M4V ")])
def test_real_films_are_recognised_as_video(data):
    assert media_kind(data) == MediaKind.VIDEO


@pytest.mark.parametrize(
    "data",
    [
        SAMPLE_MP3,
        _wav(),
        _iso(b"M4A "),
        b"OggS" + b"\x00" * 60,
        b"fLaC" + b"\x00" * 60,
        b"\xff\xfb\x90\x64" + b"\x00" * 60,  # MP3 frame without an ID3 tag
        b"\xff\xf1\x50\x80" + b"\x00" * 60,  # AAC (ADTS)
    ],
)
def test_sounds_are_recognised_as_audio(data):
    assert media_kind(data) == MediaKind.AUDIO


@pytest.mark.parametrize(
    "data",
    [
        SAMPLE_GIF,  # pictures are handled by the image reader
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 60,
        b"\xff\xd8\xff\xe0" + b"\x00" * 60,  # JPEG also starts with 0xFF
        "Umowa najmu – zwykły tekst, choć plik nazywa się film.mp4".encode(),
        b"%PDF-1.7" + b"\x00" * 60,
    ],
)
def test_other_files_stay_ordinary_files(data):
    assert media_kind(data) is None


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\x00\x00\x00\x20ftyp",  # cut off before the brand
        _iso(b"evil"),  # unknown brand: not passed to the decoder
        b"\xff\xff\xff\xff" + b"\x00" * 60,  # sync bits with forbidden values after them
        b"\xff\xeb\x90\x64" + b"\x00" * 60,  # reserved MPEG version
    ],
)
def test_garbage_pretending_to_be_media_is_rejected(data):
    assert media_kind(data) is None


def test_only_the_first_bytes_are_looked_at():
    assert media_kind(SAMPLE_MP4[:64]) == MediaKind.VIDEO


@pytest.mark.parametrize(
    ("milliseconds", "text"),
    [(0, "0:00"), (999, "0:00"), (42_000, "0:42"), (185_000, "3:05"), (3_723_000, "1:02:03")],
)
def test_duration_is_written_like_on_a_player(milliseconds, text):
    assert format_duration(milliseconds) == text


def test_unknown_duration_has_a_placeholder():
    assert format_duration(-1) == "–:––"
