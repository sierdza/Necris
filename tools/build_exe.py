import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = ROOT / "build"
APP_NAME = "Necris"
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def ico_bytes(png_images: dict[int, bytes]) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(png_images))
    offset = len(header) + 16 * len(png_images)
    entries, blobs = [], []
    for side, png in sorted(png_images.items()):
        byte_side = 0 if side == 256 else side
        entries.append(
            struct.pack("<BBBBHHII", byte_side, byte_side, 0, 0, 1, 32, len(png), offset)
        )
        blobs.append(png)
        offset += len(png)
    return header + b"".join(entries) + b"".join(blobs)


def app_icon_pngs() -> dict[int, bytes]:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtWidgets import QApplication

    from client.gui.icons import app_icon

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QApplication.instance() or QApplication(["build"])
    icon = app_icon()
    pictures = {}
    for side in ICO_SIZES:
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        icon.pixmap(side, side).save(buffer, "PNG")
        pictures[side] = bytes(buffer.data().data())
    return pictures


def pyinstaller_arguments(icon_path: Path) -> list[str]:
    return [
        str(ROOT / "tools" / "necris.py"),
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        f"--name={APP_NAME}",
        f"--icon={icon_path}",
        f"--paths={ROOT}",
        f"--distpath={ROOT / 'dist'}",
        f"--workpath={BUILD_DIR / 'pyinstaller'}",
        f"--specpath={BUILD_DIR}",
        "--collect-data=certifi",
        "--hidden-import=_cffi_backend",
    ]


def main() -> int:
    from PyInstaller.__main__ import run as pyinstaller

    BUILD_DIR.mkdir(exist_ok=True)
    icon_path = BUILD_DIR / f"{APP_NAME}.ico"
    icon_path.write_bytes(ico_bytes(app_icon_pngs()))
    pyinstaller(pyinstaller_arguments(icon_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
