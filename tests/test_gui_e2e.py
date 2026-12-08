"""End-to-end test through the windows: two users click through the app and a real server process.

The same scenario as tests/test_e2e.py, but everything is done the way a person would do it:
start window, short code from the settings, adding a contact, sending, accepting a request,
(stage 6) setting a profile picture and sending a photo with the paperclip button, and
(stage 7) saving a backup in the settings and restoring the account on a "new computer".
"""

import secrets

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QFileDialog

from client.core.storage import FAST_KDF_FOR_TESTS
from client.gui.app import App
from client.gui.main_window import TAB_REQUESTS_INDEX
from client.gui.texts import CODE_INACTIVE
from tests.helpers import running_server

PASSWORD = secrets.token_urlsafe(16)  # random per test run, no secret in the code
BACKUP_PASSWORD = "hasło kopii " + secrets.token_urlsafe(8)
WAIT_MS = 15_000
FAST_SYNC_MS = 200
CLICK = Qt.MouseButton.LeftButton


def _texts(list_widget) -> list[str]:
    return [list_widget.item(i).text() for i in range(list_widget.count())]


def _line_has(view, index: int, fragment: str) -> bool:
    lines = view.texts()
    return len(lines) > index and fragment in lines[index]


def _start(qtbot, path, server_url):
    """Create an account through the start window and return the main window."""
    app = App(path, kdf=FAST_KDF_FOR_TESTS, sync_interval_ms=FAST_SYNC_MS)
    qtbot.addWidget(app.start_window)
    app.show()
    form = app.start_window
    form.server_input.setText(server_url)
    form.password_input.setText(PASSWORD)
    form.repeat_input.setText(PASSWORD)
    qtbot.mouseClick(form.submit_button, CLICK)
    qtbot.waitUntil(lambda: app.main_window is not None, timeout=WAIT_MS)
    assert not form.isVisible()
    return app.main_window


def _png_file(path, color: str):
    image = QImage(320, 240, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    path.write_bytes(bytes(buffer.data().data()))
    return path


def test_two_users_talk_through_the_windows(qtbot, tmp_path, monkeypatch):
    with running_server(tmp_path) as (server_url, _log):
        alice = _start(qtbot, tmp_path / "alice" / "client.db", server_url)
        bob = _start(qtbot, tmp_path / "bob" / "client.db", server_url)
        try:
            # 1. Bob switches his code on in the settings and dictates it to Alice.
            settings = bob.open_settings()
            assert settings.code_status_label.text() == CODE_INACTIVE
            qtbot.mouseClick(settings.share_code_button, CLICK)
            qtbot.waitUntil(
                lambda: "działa do" in settings.code_status_label.text(), timeout=WAIT_MS
            )
            code = settings.code_label.text()
            settings.accept()

            # 2. Alice adds Bob by the code and writes to him.
            dialog = alice.open_add_contact()
            dialog.id_input.setText(code)
            dialog.alias_input.setText("Bartek")
            qtbot.mouseClick(dialog.add_button, CLICK)
            qtbot.waitUntil(lambda: _texts(alice.conversation_list) == ["Bartek"], timeout=WAIT_MS)
            alice.message_input.setText("Cześć Bartek, tu Ala!")
            qtbot.mouseClick(alice.send_button, CLICK)
            qtbot.waitUntil(lambda: _line_has(alice.conversation, 0, "wysłano ✓"), timeout=WAIT_MS)

            # 3. Bob gets a contact request and accepts it.
            qtbot.waitUntil(lambda: bob.request_list.count() == 1, timeout=WAIT_MS)
            assert bob.tabs.tabText(TAB_REQUESTS_INDEX) == "Prośby (1)"
            bob.tabs.setCurrentIndex(TAB_REQUESTS_INDEX)
            bob.request_list.setCurrentRow(0)
            assert "Cześć Bartek, tu Ala!" in bob.conversation.texts()[0]
            qtbot.mouseClick(bob.accept_button, CLICK)
            qtbot.waitUntil(lambda: bob.conversation_list.count() == 1, timeout=WAIT_MS)
            assert bob.tabs.tabText(TAB_REQUESTS_INDEX) == "Prośby (0)"

            # 4. Alice sees "delivered", Bob replies, Alice reads the reply.
            qtbot.waitUntil(
                lambda: _line_has(alice.conversation, 0, "dostarczono ✓✓"), timeout=WAIT_MS
            )
            assert bob.input_row.isVisible()
            bob.message_input.setText("Hej Ala! 👋")
            qtbot.mouseClick(bob.send_button, CLICK)
            qtbot.waitUntil(lambda: len(alice.conversation.texts()) == 2, timeout=WAIT_MS)
            assert "Hej Ala! 👋" in alice.conversation.texts()[1]
            qtbot.waitUntil(
                lambda: _line_has(bob.conversation, 1, "dostarczono ✓✓"), timeout=WAIT_MS
            )

            # 5. Bob sets his name and picture, then sends a photo with the paperclip.
            avatar_file = _png_file(tmp_path / "bob.png", "#ff0000")
            photo_file = _png_file(tmp_path / "kot.png", "#00aa00")
            profile = bob.open_profile()
            profile.name_input.setText("Bartek K.")
            monkeypatch.setattr(
                QFileDialog, "getOpenFileName", lambda *a, **k: (str(avatar_file), "")
            )
            qtbot.mouseClick(profile.choose_button, CLICK)
            qtbot.mouseClick(profile.save_button, CLICK)
            qtbot.waitUntil(lambda: not profile.isVisible(), timeout=WAIT_MS)
            monkeypatch.setattr(
                QFileDialog, "getOpenFileNames", lambda *a, **k: ([str(photo_file)], "")
            )
            qtbot.mouseClick(bob.attach_button, CLICK)
            qtbot.mouseClick(bob.send_button, CLICK)  # chosen files wait for "Wyślij"

            # 6. Alice sees the photo with a preview and Bob's picture; she opens the photo in
            #    the viewer (stage 11) and saves it from there.
            qtbot.waitUntil(lambda: _line_has(alice.conversation, 2, "kot.png"), timeout=WAIT_MS)
            assert not alice.conversation.bubbles()[2].file_buttons[0].icon().isNull()
            qtbot.waitUntil(
                lambda: alice.messenger.contact(bob.messenger.my_id).has_avatar, timeout=WAIT_MS
            )
            assert alice.messenger.contact(bob.messenger.my_id).display_name == "Bartek K."
            saved = tmp_path / "zapisany_kot.png"
            monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(saved), ""))
            alice.conversation.bubbles()[2].file_buttons[0].click()
            viewer = alice.viewer
            assert viewer is not None and viewer.isVisible()
            assert not viewer.picture.item.pixmap().isNull()
            assert not saved.exists()  # a click opens the photo, it does not save it
            viewer.save_button.click()
            assert saved.read_bytes() == photo_file.read_bytes()

            # 7. Alice saves a backup in the settings, then her computer is gone.
            backup_file = tmp_path / "kopia-ali.snz"
            monkeypatch.setattr(
                QFileDialog, "getSaveFileName", lambda *a, **k: (str(backup_file), "")
            )
            settings = alice.open_settings()
            qtbot.mouseClick(settings.backup_button, CLICK)
            backup = alice.backup_dialog
            assert backup is not None and backup.warning_label.isVisible()
            backup.password_input.setText(BACKUP_PASSWORD)
            backup.repeat_input.setText(BACKUP_PASSWORD)
            qtbot.mouseClick(backup.save_button, CLICK)
            qtbot.waitUntil(lambda: not backup.isVisible(), timeout=WAIT_MS)
            assert "Zapisano kopię" in settings.message_label.text()
            settings.accept()
            alice_id = alice.messenger.my_id
            old_alice = alice  # kept alive: Qt may still deliver late events to the closed window
            old_alice.close()
            bob.message_input.setText("Gdzie jesteś?")
            qtbot.mouseClick(bob.send_button, CLICK)
            qtbot.waitUntil(lambda: len(bob.conversation.texts()) == 4, timeout=WAIT_MS)

            # 8. On a new computer she restores everything from the start screen.
            app = App(
                tmp_path / "nowy" / "alice.db",
                kdf=FAST_KDF_FOR_TESTS,
                sync_interval_ms=FAST_SYNC_MS,
            )
            qtbot.addWidget(app.start_window)
            app.show()
            assert app.start_window.restore_link.isVisible()
            restore = app.start_window.open_restore()
            monkeypatch.setattr(
                QFileDialog, "getOpenFileName", lambda *a, **k: (str(backup_file), "")
            )
            qtbot.mouseClick(restore.choose_button, CLICK)
            restore.backup_password_input.setText(BACKUP_PASSWORD)
            restore.password_input.setText(PASSWORD)
            restore.repeat_input.setText(PASSWORD)
            qtbot.mouseClick(restore.restore_button, CLICK)
            qtbot.waitUntil(lambda: app.main_window is not None, timeout=WAIT_MS)
            alice = app.main_window
            assert alice.messenger.my_id == alice_id
            alice.open_conversation(bob.messenger.my_id)
            qtbot.waitUntil(
                lambda: _line_has(alice.conversation, 3, "Gdzie jesteś?"), timeout=WAIT_MS
            )
            assert "kot.png" in alice.conversation.texts()[2]
            assert (
                not alice.conversation.bubbles()[2].file_buttons[0].icon().isNull()
            )  # the photo came back too
        finally:
            alice.close()  # stops the worker threads before the server goes down
            bob.close()
