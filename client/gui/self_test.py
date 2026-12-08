"""Self-test of the packaged app: `Necris.exe --self-test REPORT_FILE`.

A one-file .exe carries its own copy of Python, PyNaCl (libsodium), Qt and their plugins. If the
packaging leaves something out (a Qt image plugin, the FFmpeg plugin for films, the certificate
list for HTTPS, fonts), the app breaks only for real users. This check runs right after
building, on Windows, and goes through every part the app needs: encryption, the local
database, a backup, pictures, films and sounds, HTTPS certificates, the push channel and the
windows themselves (drawn off-screen). A windowed .exe has no console, so the result is written
to a file: "OK" on the last line when everything worked.
"""

import os
import ssl
import sys
import tempfile
import traceback
from collections.abc import Callable
from pathlib import Path

from client.core.storage import KdfLimits

SELF_TEST_FLAG = "--self-test"
OK = "OK"
POLISH_LETTERS = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"


def use_offscreen_platform() -> None:
    """Draw windows in memory instead of on a screen (self-test and automated tests).

    Without a screen, Qt on Windows does not find the system fonts by itself and draws every
    letter as an empty box, so it is pointed to the Windows font folder.
    """
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if sys.platform == "win32":
        windows = Path(os.environ.get("WINDIR", r"C:\Windows"))
        os.environ.setdefault("QT_QPA_FONTDIR", str(windows / "Fonts"))


class SelfTestFailure(Exception):
    """One part of the packaged app does not work."""


def _require(condition: object, problem: str) -> None:
    if not condition:
        raise SelfTestFailure(problem)


def run_self_test(report_path: Path, kdf: KdfLimits | None = None) -> int:
    """Run all checks, write the report and return the exit code (0 = everything works).

    `kdf` exists so that tests can run quickly; the real check uses the app's normal cost.
    """
    use_offscreen_platform()
    lines: list[str] = []
    failed = False
    with tempfile.TemporaryDirectory(prefix="necris-self-test-") as folder:
        for name, check in _checks(Path(folder), kdf or KdfLimits()):
            try:
                detail = check()
            except Exception:
                failed = True
                lines.append(f"FAIL {name}\n{traceback.format_exc()}")
            else:
                lines.append(f"pass {name}: {detail}")
    lines.append("FAILED" if failed else OK)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failed else 0


def _checks(folder: Path, kdf: KdfLimits) -> list[tuple[str, Callable[[], str]]]:
    state: dict = {}
    return [
        ("qt", lambda: _qt(state)),
        ("account", lambda: _account(folder, kdf, state)),
        ("encryption", lambda: _encryption(state)),
        ("backup", lambda: _backup(folder, kdf, state)),
        ("pictures", _pictures),
        ("video", _video),
        ("sound", _sound),
        ("fonts", _fonts),
        ("https", _https),
        ("push", _push),
        ("windows", lambda: _windows(folder, state)),
    ]


def _qt(state: dict) -> str:
    from PySide6.QtWidgets import QApplication

    state["app"] = QApplication.instance() or QApplication([])
    return QApplication.platformName()


def _account(folder: Path, kdf: KdfLimits, state: dict) -> str:
    from client.core.session import create_account, unlock_account

    password = "self-test-" + os.urandom(8).hex()
    path = folder / "client.db"
    create_account(path, password, "https://serwer.example.com", kdf).close()
    state["messenger"] = unlock_account(path, password)
    return state["messenger"].my_code


def _encryption(state: dict) -> str:
    from common.crypto import decrypt, encrypt
    from common.identity import Identity

    alice, bob = Identity.generate(), Identity.generate()
    sealed = encrypt(alice, bob.id, "Zażółć gęślą jaźń".encode())
    _require(decrypt(bob, alice.id, sealed).decode() == "Zażółć gęślą jaźń", "decryption mismatch")
    return f"{len(sealed)} bytes"


def _backup(folder: Path, kdf: KdfLimits, state: dict) -> str:
    from client.core.session import restore_account

    messenger = state["messenger"]
    backup_password = "self-test-backup-" + os.urandom(4).hex()
    messenger.save_backup(str(folder / "kopia.snz"), backup_password, kdf)
    restored, _summary = restore_account(
        folder / "restored.db", folder / "kopia.snz", backup_password, "self-test-db-password", kdf
    )
    _require(restored.my_id == messenger.my_id, "restored another account")
    restored.close()
    return "saved and restored"


def _pictures() -> str:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QColor, QImage, QImageReader

    from client.gui.images import PREVIEW_FORMATS, make_avatar, read_avatar, read_image

    readable = {bytes(name.data()).decode() for name in QImageReader.supportedImageFormats()}
    missing = PREVIEW_FORMATS - readable
    _require(not missing, f"Qt image plugins missing: {sorted(missing)}")
    image = QImage(64, 48, QImage.Format.Format_RGB32)
    image.fill(QColor("#2f6fdb"))
    for name in ("PNG", "JPEG"):
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        _require(image.save(buffer, name), f"cannot write {name}")
        data = bytes(buffer.data().data())
        _require(read_image(data, 32) is not None, f"cannot read {name}")
    _require(read_avatar(make_avatar(data)) is not None, "cannot make an avatar")
    return ", ".join(sorted(PREVIEW_FORMATS))


def _probe(data: bytes, kind):
    """Let the app's own probe look at a sample recording and wait for its answer."""
    from PySide6.QtCore import QEventLoop, QTimer

    from client.gui.media import PROBE_TIMEOUT_MS, MediaProbe

    probe = MediaProbe()
    answers: list = []
    loop = QEventLoop()
    probe.finished.connect(lambda _key, result: (answers.append(result), loop.quit()))
    QTimer.singleShot(PROBE_TIMEOUT_MS + 2_000, loop.quit)  # a safety net, the probe has its own
    probe.request("self-test", data, kind)
    if not answers:
        loop.exec()
    probe.stop()
    probe.deleteLater()
    _require(answers and answers[0] is not None, f"{kind.name.lower()} cannot be played")
    return answers[0]


def _video() -> str:
    """The FFmpeg plugin is packed: a sample film gives its first frame and length."""
    from client.core.media import MediaKind, format_duration
    from client.gui.media_samples import SAMPLE_MP4

    result = _probe(SAMPLE_MP4, MediaKind.VIDEO)
    _require(result.frame is not None and not result.frame.isNull(), "no first frame")
    size = f"{result.frame.width()}x{result.frame.height()}"
    return f"first frame {size}, length {format_duration(result.duration_ms)}"


def _sound() -> str:
    """A sample MP3 is read and its length is known (no sound card is needed for that)."""
    from client.core.media import MediaKind, format_duration
    from client.gui.media_samples import SAMPLE_MP3

    result = _probe(SAMPLE_MP3, MediaKind.AUDIO)
    _require(result.duration_ms > 0, "unknown length")
    return f"length {format_duration(result.duration_ms)}"


def _fonts() -> str:
    """Some installed font has the Polish letters (Qt takes missing letters from other fonts).

    Without any such font, every Polish letter is drawn as an empty box - this happened on
    Windows without a screen before Qt was pointed to the Windows font folder.
    """
    from PySide6.QtGui import QFont, QFontDatabase, QRawFont
    from PySide6.QtWidgets import QApplication

    families = QFontDatabase.families()
    _require(families, "no fonts found")
    with_polish = [
        family
        for family in families
        if all(QRawFont.fromFont(QFont(family)).supportsCharacter(ord(c)) for c in POLISH_LETTERS)
    ]
    _require(with_polish, "no font has the Polish letters")
    default = QApplication.font().family()
    return f"{len(families)} families, {len(with_polish)} with Polish letters, default {default}"


def _https() -> str:
    import certifi
    import httpx

    context = httpx.create_ssl_context()
    _require(context.verify_mode == ssl.CERT_REQUIRED, "certificates not checked")
    authorities = context.get_ca_certs()
    _require(len(authorities) > 50, "certificate list missing")
    return f"{len(authorities)} authorities ({Path(certifi.where()).name})"


def _push() -> str:
    """The push channel's library is packed: a local WebSocket server announces a packet."""
    import threading

    from websockets.sync.client import connect
    from websockets.sync.server import serve

    from client.core.push import PushListener
    from common.protocol import PUSH_NEW_PACKET

    signals = threading.Semaphore(0)

    def announce(websocket) -> None:
        websocket.send(PUSH_NEW_PACKET)
        websocket.recv()  # stay open until the listener leaves

    with serve(announce, "127.0.0.1", 0) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.socket.getsockname()[1]
        listener = PushListener(
            lambda: connect(f"ws://127.0.0.1:{port}", proxy=None, open_timeout=5),
            signals.release,
        )
        listener.start()
        try:
            # One signal right after connecting, one for the announced packet.
            received = signals.acquire(timeout=10) and signals.acquire(timeout=10)
        finally:
            listener.stop()
            server.shutdown()
    _require(received, "no signal over the push channel")
    return "signal received"


def _windows(folder: Path, state: dict) -> str:
    from client.gui.main_window import MainWindow
    from client.gui.start_window import StartWindow

    start = StartWindow(folder / "new.db")
    start.show()
    main = MainWindow(state["messenger"], sync_interval_ms=3_600_000)
    main.show()
    state["app"].processEvents()
    sizes = f"{start.width()}x{start.height()}, {main.width()}x{main.height()}"
    _require(not start.grab().isNull() and not main.grab().isNull(), "windows not drawn")
    start.close()
    main.close()  # also closes the database
    return sizes
