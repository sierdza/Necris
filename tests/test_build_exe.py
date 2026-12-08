"""Tests for the build script (tools/build_exe.py): icon files and PyInstaller options."""

import struct

import pytest
from PySide6.QtGui import QImage

from tools.build_exe import (
    ICNS_TYPES,
    ICO_SIZES,
    app_icon_pngs,
    icns_bytes,
    ico_bytes,
    pyinstaller_arguments,
)


def _ico_entries(data: bytes) -> list[tuple[int, bytes]]:
    """Read an .ico file back: (side, picture bytes) per entry."""
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind) == (0, 1)
    entries = []
    for index in range(count):
        width, height, _c, _r, _p, _b, size, offset = struct.unpack_from(
            "<BBBBHHII", data, 6 + 16 * index
        )
        assert width == height
        entries.append((width or 256, data[offset : offset + size]))
    return entries


def _icns_entries(data: bytes) -> list[tuple[bytes, bytes]]:
    """Read an .icns file back: (type, picture bytes) per entry."""
    assert data[:4] == b"icns"
    assert struct.unpack_from(">I", data, 4)[0] == len(data)
    entries, position = [], 8
    while position < len(data):
        kind = data[position : position + 4]
        length = struct.unpack_from(">I", data, position + 4)[0]
        entries.append((kind, data[position + 8 : position + length]))
        position += length
    return entries


def test_icon_file_holds_every_size_as_a_readable_picture(qapp):
    entries = _ico_entries(ico_bytes(app_icon_pngs()))

    assert [side for side, _png in entries] == list(ICO_SIZES)
    for side, png in entries:
        image = QImage.fromData(png, "PNG")
        assert (image.width(), image.height()) == (side, side)


def test_icon_file_is_read_by_qt_as_an_icon(qapp, tmp_path):
    path = tmp_path / "Necris.ico"
    path.write_bytes(ico_bytes(app_icon_pngs()))

    image = QImage(str(path))

    assert not image.isNull()


def test_mac_icon_holds_every_size_up_to_1024_drawn_sharp(qapp):
    entries = _icns_entries(icns_bytes(app_icon_pngs(tuple(ICNS_TYPES))))

    assert [kind for kind, _png in entries] == list(ICNS_TYPES.values())
    for (_kind, png), side in zip(entries, ICNS_TYPES, strict=True):
        image = QImage.fromData(png, "PNG")
        assert (image.width(), image.height()) == (side, side)


def test_windows_program_is_one_windowed_file_with_our_icon(tmp_path):
    icon = tmp_path / "Necris.ico"

    arguments = pyinstaller_arguments("win32", icon)

    assert arguments[0].endswith("necris.py")
    assert {"--onefile", "--windowed", "--name=Necris", f"--icon={icon}"} <= set(arguments)


def test_mac_program_is_an_app_bundle_with_our_icon(tmp_path):
    icon = tmp_path / "Necris.icns"

    arguments = pyinstaller_arguments("darwin", icon)

    assert {"--onedir", "--windowed", "--name=Necris", f"--icon={icon}"} <= set(arguments)
    assert "--onefile" not in arguments
    assert any(argument.startswith("--osx-bundle-identifier=") for argument in arguments)


def test_linux_program_is_one_file_without_an_icon():
    arguments = pyinstaller_arguments("linux", None)

    assert "--onefile" in arguments
    assert not any(argument.startswith("--icon") for argument in arguments)


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_build_includes_parts_pyinstaller_misses_by_itself(platform, tmp_path):
    arguments = pyinstaller_arguments(platform, tmp_path / "icon")

    assert "--hidden-import=_cffi_backend" in arguments  # PyNaCl -> libsodium
    assert "--collect-data=certifi" in arguments  # trusted certificates for HTTPS
