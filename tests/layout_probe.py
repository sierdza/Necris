"""Window size check (the desktop equivalent of RWD), run in a separate process per zoom level.

Usage: python -m tests.layout_probe --scale 1.25 --out <folder>

Qt reads the zoom (QT_SCALE_FACTOR) only once, when the application starts, so every zoom level
needs its own process; tests/test_window_sizes.py starts them. For each window and size the probe
saves a screenshot and checks that every visible control:
  - lies fully inside the window,
  - is not smaller than its minimum size (text of buttons and labels is not cut off),
  - does not overlap any other control.
A tab bar whose tabs do not all fit (Qt then hides some behind scroll arrows) is also reported.
It prints one JSON line: {"problems": [...], "screenshots": N, "environment": "..."}.
"""

import argparse
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

# Logical screen sizes (in Qt units) of typical Windows setups at each zoom level:
# Full HD at 100/125/150% and a common laptop screen at 100%.
SCREENS = {
    1.0: [(1920, 1080), (1366, 768)],
    1.25: [(1536, 864)],
    1.5: [(1280, 720)],
}
TOO_SMALL = (640, 480)  # asking for less than the minimum must leave the window at its minimum
UNREACHABLE = "http://127.0.0.1:9"
LONG_ALIAS = "Bartłomiej Zbigniew Wielkopolski-Długonazwiskowy z działu księgowości"
LONG_DISPLAY_NAME = "Aleksandra Konstantynopolitańczykiewiczówna z Wrocławia"[:64]
LONG_FILE_NAME = "Sprawozdanie_kwartalne_dzialu_ksiegowosci_za_rok_2026_wersja_ostateczna.pdf"
LONG_TEXT = "Bardzo długa wiadomość, która musi się zawinąć w kilka linii. " * 12


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", type=float, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.environ["QT_SCALE_FACTOR"] = str(args.scale)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    args.out.mkdir(parents=True, exist_ok=True)

    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    from client.gui.theme import THEME_LIGHT, apply_theme

    apply_theme(app, THEME_LIGHT)  # the look of the real app (Fusion style, our colours)
    with tempfile.TemporaryDirectory() as data:
        probe = Probe(app, args.scale, args.out, Path(data))
        probe.run()
    font = app.font()
    environment = f"style={app.style().name()} font={font.family()} {font.pointSizeF()}pt"
    report = {"problems": probe.problems, "screenshots": probe.screenshots}
    print(json.dumps({**report, "environment": environment}))
    return 0


class Probe:
    def __init__(self, app, scale: float, out: Path, data: Path) -> None:
        self.app = app
        self.scale = scale
        self.out = out
        self.data = data
        self.problems: list[str] = []
        self.screenshots = 0
        self.sizes = SCREENS[scale]

    def run(self) -> None:
        from client.core.session import create_account
        from client.core.storage import FAST_KDF_FOR_TESTS
        from client.gui.main_window import MainWindow
        from client.gui.start_window import StartWindow

        password = secrets.token_urlsafe(16)
        db = self.data / "client.db"
        start = StartWindow(db, kdf=FAST_KDF_FOR_TESTS)
        self.check_window("start_setup", start, keep_open=True)
        restore = start.open_restore()
        restore.file_input.setText(r"C:\Users\Ala\Documents\necris-kopia-2026-12-04.snz")
        self.check_window("dialog_restore", restore)
        start.close()
        messenger = create_account(db, password, UNREACHABLE, kdf=FAST_KDF_FOR_TESTS)
        self.check_window("start_unlock", StartWindow(db))

        window = MainWindow(messenger, sync_interval_ms=3_600_000)
        contact_id, request_id = fill_with_example_data(messenger)
        window.refresh()
        self.check_window("main_empty", window, keep_open=True)
        from common.messages import AttachedFile

        # Stage 9: files waiting above the text field until "Wyślij".
        window._staged[contact_id] = [
            AttachedFile("budzet_2027.xlsx", "application/octet-stream", b"x" * 48_000),
            AttachedFile(LONG_FILE_NAME, "application/pdf", b"%PDF" * 300_000),
        ]
        window.open_conversation(contact_id)
        self.wait_for(lambda: not window.probe.is_busy())  # film frame and lengths are known
        self.check_window("main_conversation", window, keep_open=True)
        film = next(
            m
            for m in messenger.messages(contact_id)
            if any(f.name.endswith(".mp4") for f in m.files)
        )
        viewer = window.open_media(film.id, 0)
        self.wait_for(lambda: viewer.player.duration() > 0)
        viewer.player.pause()
        self.check_window("viewer_film", viewer)
        photo = next(
            m
            for m in messenger.messages(contact_id)
            if any(f.name.endswith(".png") for f in m.files)
        )
        self.check_window("viewer_photo", window.open_media(photo.id, 0))
        window.tabs.setCurrentIndex(1)
        window.open_conversation(request_id)
        self.check_window("main_request", window, keep_open=True)
        window.tabs.setCurrentIndex(0)
        window.open_conversation(contact_id)

        self.check_window("dialog_add_contact", window.open_add_contact())
        settings = window.open_settings()
        settings.show_code_status(1_800_000_000.0)
        self.check_window("dialog_settings", settings)
        self.check_window("dialog_verify", window.open_verify())
        self.check_window("dialog_rename", window.open_rename())
        profile = window.open_profile()
        profile.name_input.setText(LONG_DISPLAY_NAME)
        self.check_window("dialog_profile", profile)
        backup_parent = window.open_settings()
        self.check_window("dialog_backup", window.open_backup())
        backup_parent.close()

        # Dark mode: the same main views and settings once more.
        from client.gui.theme import THEME_DARK, apply_theme

        apply_theme(self.app, THEME_DARK)
        window.refresh()
        self.check_window("dark_main_conversation", window, keep_open=True)
        self.check_window("dark_viewer_film", window.open_media(film.id, 0))
        self.check_window("dark_viewer_photo", window.open_media(photo.id, 0))
        window.tabs.setCurrentIndex(1)
        window.open_conversation(request_id)
        self.check_window("dark_main_request", window, keep_open=True)
        self.check_window("dark_dialog_settings", window.open_settings())
        self.check_window("dark_dialog_profile", window.open_profile())
        backup_parent = window.open_settings()
        self.check_window("dark_dialog_backup", window.open_backup())
        backup_parent.close()
        window.close()

    def check_window(self, name: str, window, keep_open: bool = False) -> None:
        window.show()
        self.settle()
        minimum = window.minimumSize().expandedTo(window.minimumSizeHint())
        for width, height in self.sizes:
            if minimum.width() > width or minimum.height() > height:
                self.problems.append(
                    f"{name}: minimum {minimum.width()}x{minimum.height()} "
                    f"does not fit a {width}x{height} screen at {self.scale:.0%}"
                )
        targets = [TOO_SMALL, (minimum.width(), minimum.height()), *self.sizes]
        for step, (width, height) in enumerate(targets, start=1):
            window.resize(width, height)
            self.settle()
            size = window.size()
            if size.width() < minimum.width() or size.height() < minimum.height():
                self.problems.append(f"{name}: shrank below its minimum to {size.toTuple()}")
            label = f"{name} {size.width()}x{size.height()} @{self.scale:.0%}"
            self.problems.extend(f"{label}: {problem}" for problem in layout_problems(window))
            size_text = f"{size.width()}x{size.height()}"
            path = self.out / f"{name}_{step}_{size_text}_{int(self.scale * 100)}.png"
            window.grab().save(str(path))
            self.screenshots += 1
        if not keep_open:
            window.close()

    def settle(self) -> None:
        for _ in range(3):
            self.app.processEvents()

    def wait_for(self, condition, timeout_s: float = 10.0) -> None:
        """Let Qt work until `condition()` holds (not a fixed time)."""
        import time

        deadline = time.monotonic() + timeout_s
        while not condition():
            if time.monotonic() > deadline:
                self.problems.append("timed out waiting for the window to get ready")
                return
            self.app.processEvents()
            time.sleep(0.01)


def fill_with_example_data(messenger) -> tuple[str, str]:
    """A contact with a long alias and a long conversation, plus one request."""
    from dataclasses import replace

    from client.core.storage import (
        Contact,
        ContactState,
        Direction,
        MessageStatus,
        StoredFile,
        StoredMessage,
    )
    from common.identity import Identity
    from common.messages import new_message_id

    contact_id = Identity.generate().id
    messenger.add_contact(contact_id, alias=LONG_ALIAS)
    store = messenger._store
    store.save_contact(replace(store.get_contact(contact_id), unread=12))  # "(12)" in the list
    for index in range(3):
        messenger.add_contact(Identity.generate().id, alias=f"Kontakt {index + 1}")
    for index in range(15):
        incoming = index % 2 == 0
        store.add_message(
            StoredMessage(
                id=new_message_id(),
                peer_id=contact_id,
                direction=Direction.INCOMING if incoming else Direction.OUTGOING,
                text=LONG_TEXT if index == 3 else f"Wiadomość numer {index + 1}",
                sent_at=1_800_000_000.0 + index * 60,
                status=MessageStatus.RECEIVED if incoming else MessageStatus.DELIVERED,
            )
        )
    # Stage 6: a picture with a preview, a file with a long name, avatars and a requester's name.
    from client.gui.images import make_avatar

    picture = _picture(640, 480, "#3a8f5c")
    store.add_message(
        StoredMessage(
            id=new_message_id(),
            peer_id=contact_id,
            direction=Direction.INCOMING,
            text="",
            sent_at=1_800_001_000.0,
            status=MessageStatus.RECEIVED,
            files=(StoredFile("zdjecie_z_wakacji.png", "image/png", len(picture)),),
        ),
        [picture],
    )
    # Stage 9: text and several files in one bubble.
    store.add_message(
        StoredMessage(
            id=new_message_id(),
            peer_id=contact_id,
            direction=Direction.OUTGOING,
            text="Przesyłam sprawozdanie i notatki ze spotkania.",
            sent_at=1_800_001_060.0,
            status=MessageStatus.DELIVERED,
            files=(
                StoredFile(LONG_FILE_NAME, "application/pdf", 4),
                StoredFile("notatki.txt", "text/plain", 12),
            ),
        ),
        [b"%PDF", b"notatki 1..3"],
    )
    # Stage 10: a film, a sound and an animated GIF from a contact.
    from client.gui.media_samples import SAMPLE_GIF, SAMPLE_MP3, SAMPLE_MP4

    media = (
        ("film_z_urodzin.mp4", "video/mp4", SAMPLE_MP4),
        ("nagranie_glosowe.mp3", "audio/mpeg", SAMPLE_MP3),
        ("smieszny_kot.gif", "image/gif", SAMPLE_GIF),
    )
    store.add_message(
        StoredMessage(
            id=new_message_id(),
            peer_id=contact_id,
            direction=Direction.INCOMING,
            text="Filmik, nagranie i kot :)",
            sent_at=1_800_001_120.0,
            status=MessageStatus.RECEIVED,
            files=tuple(StoredFile(name, mime, len(data)) for name, mime, data in media),
        ),
        [data for _name, _mime, data in media],
    )
    store.set_avatar(contact_id, make_avatar(_picture(300, 300, "#c2571a")))
    store.save_contact(
        replace(store.get_contact(contact_id), display_name=LONG_DISPLAY_NAME, has_avatar=True)
    )
    request_id = Identity.generate().id
    store.save_contact(
        Contact(
            request_id,
            ContactState.REQUEST,
            added_at=1_800_000_000.0,
            display_name=LONG_DISPLAY_NAME,
        )
    )
    store.add_message(
        StoredMessage(
            id=new_message_id(),
            peer_id=request_id,
            direction=Direction.INCOMING,
            text="Dzień dobry, czy to Pan Bartek?",
            sent_at=1_800_000_000.0,
            status=MessageStatus.RECEIVED,
        )
    )
    return contact_id, request_id


def layout_problems(window) -> list[str]:
    """Visible controls outside the window, squeezed below their minimum or overlapping."""
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtWidgets import QTabBar

    problems = []
    area = window.rect()
    boxes = []
    for widget in visible_controls(window):
        rect = QRect(widget.mapTo(window, QPoint(0, 0)), widget.size())
        name = describe(widget)
        if not area.contains(rect):
            problems.append(f"{name} sticks out of the window ({rect.getRect()})")
        hint = widget.minimumSizeHint()
        if widget.width() < hint.width() or widget.height() < hint.height():
            problems.append(f"{name} is squeezed to {widget.size().toTuple()} < {hint.toTuple()}")
        if isinstance(widget, QTabBar):
            needed = sum(widget.tabRect(i).width() for i in range(widget.count()))
            if needed > widget.width():
                problems.append(f"{name}: tabs need {needed} px, only {widget.width()} px visible")
        boxes.append((name, rect))
    for index, (name, rect) in enumerate(boxes):
        for other_name, other in boxes[index + 1 :]:
            if rect.intersects(other):
                problems.append(f"{name} overlaps {other_name}")
    return problems


def visible_controls(window) -> list:
    """Buttons, text fields, lists, tab bars and non-empty labels visible in the window.

    Parts inside another control (e.g. the scroll arrows of a tab bar) are skipped. A scrolling
    area (the conversation, stage 9) counts as one control: what is inside it may be scrolled
    out of view on purpose.
    """
    from PySide6.QtWidgets import (
        QAbstractButton,
        QAbstractItemView,
        QAbstractScrollArea,
        QLabel,
        QLineEdit,
        QTabBar,
        QWidget,
    )

    kinds = (QAbstractButton, QLineEdit, QAbstractItemView, QAbstractScrollArea, QTabBar, QLabel)
    controls = []
    for widget in window.findChildren(QWidget):
        if not isinstance(widget, kinds) or not widget.isVisibleTo(window):
            continue
        if isinstance(widget, QLabel) and not widget.text():
            continue
        parent = widget.parentWidget()
        inside_control = False
        while parent is not None and parent is not window:
            if isinstance(parent, kinds):
                inside_control = True
                break
            parent = parent.parentWidget()
        if not inside_control:
            controls.append(widget)
    return controls


def describe(widget) -> str:
    text = widget.text() if hasattr(widget, "text") and callable(widget.text) else ""
    text = text.replace("\n", " ")[:30]
    return f"{type(widget).__name__}({text!r})" if text else type(widget).__name__


def _picture(width: int, height: int, color: str) -> bytes:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QColor, QImage

    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data().data())


if __name__ == "__main__":
    sys.exit(main())
