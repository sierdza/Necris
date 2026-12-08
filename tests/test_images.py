"""Tests for safe reading of pictures, preparing my avatar and drawing avatars."""

import zlib

import pytest
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage

from client.gui import images
from client.gui.images import (
    AVATAR_SIDE,
    InvalidImage,
    _reader,
    make_avatar,
    read_avatar,
    read_image,
    round_avatar,
)
from common.messages import MAX_AVATAR_BYTES, is_valid_avatar


def _picture(width: int, height: int, fmt: str = "PNG", color: str = "#3366cc") -> bytes:
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, fmt)
    return bytes(buffer.data().data())


def _noise(width: int, height: int) -> bytes:
    """A picture that compresses badly (random pixels), to test the size limit."""
    import secrets

    image = QImage(
        secrets.token_bytes(width * height * 4), width, height, QImage.Format.Format_RGB32
    )
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data().data())


def test_big_picture_is_scaled_down_for_preview(qapp):
    image = read_image(_picture(1600, 800), max_side=200)
    assert (image.width(), image.height()) == (200, 100)


def test_small_picture_keeps_its_size(qapp):
    image = read_image(_picture(50, 40, "JPEG"), max_side=200)
    assert (image.width(), image.height()) == (50, 40)


@pytest.mark.parametrize("data", [b"", b"to nie jest obrazek", b"\x89PNG\r\n\x1a\n" + b"\x00" * 50])
def test_garbage_is_not_an_image(qapp, data):
    assert read_image(data, max_side=200) is None


def test_picture_claiming_huge_dimensions_is_not_decoded(qapp):
    """A 'decompression bomb': a tiny file whose header says 100 000 x 100 000 pixels."""
    data = bytearray(_picture(10, 10))
    data[16:24] = (100_000).to_bytes(4, "big") * 2  # width and height in the PNG header
    data[29:33] = zlib.crc32(data[12:29]).to_bytes(4, "big")  # a valid header checksum
    reader, _buffer = _reader(bytes(data))
    assert reader.size().width() == 100_000  # Qt believes the header...
    assert read_image(bytes(data), max_side=200) is None  # ...but we do not decode it


def test_pixel_limit_is_checked_before_decoding(qapp, monkeypatch):
    monkeypatch.setattr(images, "MAX_SOURCE_PIXELS", 100 * 100)
    assert read_image(_picture(100, 100), max_side=200) is not None
    assert read_image(_picture(101, 100), max_side=200) is None


def test_format_outside_the_list_is_refused(qapp):
    assert read_image(_picture(10, 10, "PNG"), max_side=200, formats=frozenset({"jpeg"})) is None


def test_my_avatar_is_a_small_square_jpeg(qapp):
    avatar = make_avatar(_picture(1200, 600))
    assert avatar.startswith(b"\xff\xd8\xff") and is_valid_avatar(avatar)
    image = read_avatar(avatar)
    assert (image.width(), image.height()) == (AVATAR_SIDE, AVATAR_SIDE)


def test_avatar_from_a_noisy_photo_still_fits_the_limit(qapp):
    avatar = make_avatar(_noise(800, 800))
    assert len(avatar) <= MAX_AVATAR_BYTES


def test_transparent_parts_become_white(qapp):
    avatar = read_avatar(make_avatar(_picture(300, 300, color="#00000000")))
    assert QColor(avatar.pixel(128, 128)).lightness() > 240


def test_non_picture_cannot_become_an_avatar(qapp):
    with pytest.raises(InvalidImage):
        make_avatar(b"%PDF-1.4 to nie obrazek")


def test_received_avatar_must_be_small_png_or_jpeg(qapp):
    assert read_avatar(_picture(256, 256)) is not None
    assert read_avatar(_picture(257, 256)) is None  # too big: initials are shown instead
    assert read_avatar(_picture(64, 64, "BMP")) is None
    assert read_avatar(b"\xff\xd8\xff" + b"\x00" * 100) is None


def test_initials_are_drawn_when_there_is_no_picture(qapp):
    pixmap = round_avatar(None, "Bartek", 40)
    assert (pixmap.width(), pixmap.height()) == (40, 40)
    image = pixmap.toImage()
    assert image.pixelColor(0, 0).alpha() == 0  # round: the corner is transparent
    assert image.pixelColor(20, 4).alpha() == 255


def test_picture_avatar_is_round(qapp):
    pixmap = round_avatar(read_avatar(_picture(64, 64, color="#ff0000")), "Ala", 32)
    image = pixmap.toImage()
    assert image.pixelColor(0, 0).alpha() == 0
    assert image.pixelColor(16, 16).red() > 200
