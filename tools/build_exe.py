import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = ROOT / "build"
APP_NAME = "Necris"
BUNDLE_IDENTIFIER = "app.necris.client"
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS_TYPES = {
    16: b"icp4",
    32: b"icp5",
    64: b"icp6",
    128: b"ic07",
    256: b"ic08",
    512: b"ic09",
    1024: b"ic10",
}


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


def icns_bytes(png_images: dict[int, bytes]) -> bytes:
    chunks = b"".join(
        ICNS_TYPES[side] + struct.pack(">I", 8 + len(png)) + png
        for side, png in sorted(png_images.items())
    )
    return b"icns" + struct.pack(">I", 8 + len(chunks)) + chunks


def app_icon_pngs(sizes: tuple[int, ...] = ICO_SIZES) -> dict[int, bytes]:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtWidgets import QApplication

    from client.gui.icons import app_icon

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QApplication.instance() or QApplication(["build"])
    icon = app_icon(sizes=sizes)
    pictures = {}
    for side in sizes:
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        icon.pixmap(side, side).save(buffer, "PNG")
        pictures[side] = bytes(buffer.data().data())
    return pictures


def write_icon(platform: str) -> Path | None:
    BUILD_DIR.mkdir(exist_ok=True)
    if platform == "win32":
        path = BUILD_DIR / f"{APP_NAME}.ico"
        path.write_bytes(ico_bytes(app_icon_pngs(ICO_SIZES)))
        return path
    if platform == "darwin":
        path = BUILD_DIR / f"{APP_NAME}.icns"
        path.write_bytes(icns_bytes(app_icon_pngs(tuple(ICNS_TYPES))))
        return path
    return None


def pyinstaller_arguments(platform: str, icon_path: Path | None) -> list[str]:
    arguments = [
        str(ROOT / "tools" / "necris.py"),
        "--windowed",
        "--noconfirm",
        "--clean",
        f"--name={APP_NAME}",
        f"--paths={ROOT}",
        f"--distpath={ROOT / 'dist'}",
        f"--workpath={BUILD_DIR / 'pyinstaller'}",
        f"--specpath={BUILD_DIR}",
        "--collect-data=certifi",
        "--hidden-import=_cffi_backend",
    ]
    if platform == "darwin":
        arguments += ["--onedir", f"--osx-bundle-identifier={BUNDLE_IDENTIFIER}"]
    else:
        arguments.append("--onefile")
    if icon_path is not None:
        arguments.append(f"--icon={icon_path}")
    return arguments


def main() -> int:
    from PyInstaller.__main__ import run as pyinstaller

    pyinstaller(pyinstaller_arguments(sys.platform, write_icon(sys.platform)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
