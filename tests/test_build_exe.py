"""Tests for the Windows build script (tools/build_exe.py): icon file and PyInstaller options."""

import struct

from PySide6.QtGui import QImage

from tools.build_exe import ICO_SIZES, app_icon_pngs, ico_bytes, pyinstaller_arguments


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


def test_program_is_one_windowed_file_with_our_icon(tmp_path):
    icon = tmp_path / "Necris.ico"

    arguments = pyinstaller_arguments(icon)

    assert arguments[0].endswith("necris.py")
    assert {"--onefile", "--windowed", "--name=Necris", f"--icon={icon}"} <= set(arguments)


def test_build_includes_parts_pyinstaller_misses_by_itself(tmp_path):
    arguments = pyinstaller_arguments(tmp_path / "Necris.ico")

    assert "--hidden-import=_cffi_backend" in arguments  # PyNaCl -> libsodium
    assert "--collect-data=certifi" in arguments  # trusted certificates for HTTPS
