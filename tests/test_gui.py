"""Window tests (pytest-qt): clicking through the real windows connected to a real server process.

Each test creates fresh accounts; the server process is shared by the whole file to keep the
tests fast. Sync runs every 200 ms here instead of 5 s.
"""

import secrets

import pytest
from PySide6.QtCore import QBuffer, QIODevice, QMimeData, QPoint, QPointF, QRect, Qt, QUrl
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QGuiApplication,
    QImage,
    QPalette,
)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QLabel, QLineEdit

from client.core.backup import NotABackup, WrongBackupPassword
from client.core.session import create_account
from client.core.storage import FAST_KDF_FOR_TESTS, Contact, ContactState, LocalStore
from client.gui import texts
from client.gui.conversation import AnimatedFileButton, Bubble, FileKind, bubble_colors
from client.gui.dialogs import BackupDialog
from client.gui.images import PREVIEW_SIDE
from client.gui.main_window import (
    LIST_AVATAR_SIZE,
    PAGE_CONVERSATION,
    PAGE_EMPTY,
    TAB_REQUESTS_INDEX,
    MainWindow,
)
from client.gui.media_samples import SAMPLE_GIF, SAMPLE_MP3, SAMPLE_MP4
from client.gui.start_window import StartWindow
from client.gui.theme import apply_theme, is_dark
from common.identity import Identity, fingerprint
from common.messages import MAX_FILES_PER_MESSAGE, MAX_POST_BYTES
from common.shortcode import format_code, short_code
from tests.helpers import running_server

PASSWORD = secrets.token_urlsafe(16)  # random per test run, no secret in the code
UNREACHABLE = "http://127.0.0.1:9"  # nothing listens on port 9
FAST_SYNC_MS = 200
WAIT_MS = 10_000


@pytest.fixture(scope="module")
def server_url(tmp_path_factory):
    with running_server(tmp_path_factory.mktemp("server")) as (base_url, _log):
        yield base_url


@pytest.fixture
def make_window(qtbot, tmp_path, server_url):
    # Windows are closed explicitly: closing stops the worker thread before Qt frees it.
    windows: list[MainWindow] = []

    def _make(name: str, url: str | None = None, sync_ms: int = FAST_SYNC_MS) -> MainWindow:
        messenger = create_account(
            tmp_path / f"{name}.db", PASSWORD, url or server_url, kdf=FAST_KDF_FOR_TESTS
        )
        window = MainWindow(messenger, sync_interval_ms=sync_ms, backup_kdf=FAST_KDF_FOR_TESTS)
        windows.append(window)
        window.show()
        return window

    yield _make
    for window in windows:
        window.close()


@pytest.fixture
def alice(make_window):
    return make_window("alice")


@pytest.fixture
def bob(make_window):
    return make_window("bob")


def _texts(list_widget) -> list[str]:
    return [list_widget.item(i).text() for i in range(list_widget.count())]


def _add_contact(qtbot, window: MainWindow, id_or_code: str, alias: str = "") -> None:
    dialog = window.open_add_contact()
    dialog.id_input.setText(id_or_code)
    dialog.alias_input.setText(alias)
    qtbot.mouseClick(dialog.add_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=WAIT_MS)


def _attach_and_send(qtbot, window: MainWindow, *paths) -> None:
    for path in paths:
        assert window.attach_file(path)
    qtbot.mouseClick(window.send_button, Qt.MouseButton.LeftButton)


def _send(qtbot, window: MainWindow, text: str) -> None:
    window.message_input.setText(text)
    qtbot.mouseClick(window.send_button, Qt.MouseButton.LeftButton)


def _wait_for_message(qtbot, window: MainWindow, fragment: str) -> None:
    qtbot.waitUntil(
        lambda: any(fragment in line for line in window.conversation.texts()), timeout=WAIT_MS
    )


# --- Start window ---


def test_first_run_asks_for_server_and_creates_the_account(qtbot, tmp_path, server_url):
    path = tmp_path / "data" / "client.db"
    window = StartWindow(path, kdf=FAST_KDF_FOR_TESTS)
    qtbot.addWidget(window)
    assert window.is_setup and window.server_input.isVisibleTo(window)

    window.server_input.setText(server_url)
    window.password_input.setText(PASSWORD)
    window.repeat_input.setText(PASSWORD)
    with qtbot.waitSignal(window.opened) as signal:
        qtbot.mouseClick(window.submit_button, Qt.MouseButton.LeftButton)
    messenger = signal.args[0]
    assert messenger.server_url == server_url
    assert LocalStore.exists(path)
    messenger.close()


@pytest.mark.parametrize(
    ("server", "password", "repeat", "expected"),
    [
        ("serwer.pl", PASSWORD, PASSWORD, texts.INVALID_SERVER_URL),
        ("http://serwer.example.com", PASSWORD, PASSWORD, texts.SERVER_NEEDS_HTTPS),
        (UNREACHABLE, "krótkie", "krótkie", texts.PASSWORD_TOO_SHORT.format(n=8)),
        (UNREACHABLE, PASSWORD, PASSWORD + "x", texts.PASSWORDS_DIFFER),
    ],
)
def test_setup_form_is_validated(qtbot, tmp_path, server, password, repeat, expected):
    window = StartWindow(tmp_path / "client.db", kdf=FAST_KDF_FOR_TESTS)
    qtbot.addWidget(window)
    window.server_input.setText(server)
    window.password_input.setText(password)
    window.repeat_input.setText(repeat)
    window.submit()
    assert window.error_label.text() == expected
    assert not LocalStore.exists(tmp_path / "client.db")


def test_next_run_asks_only_for_the_password(qtbot, tmp_path):
    path = tmp_path / "client.db"
    my_id = create_account(path, PASSWORD, UNREACHABLE, kdf=FAST_KDF_FOR_TESTS).my_id
    window = StartWindow(path)
    qtbot.addWidget(window)
    assert not window.is_setup
    assert not window.server_input.isVisibleTo(window)

    window.password_input.setText(PASSWORD + "x")
    window.submit()
    assert window.error_label.text() == "Nieprawidłowe hasło."
    assert window.password_input.text() == ""

    window.password_input.setText(PASSWORD)
    with qtbot.waitSignal(window.opened) as signal:
        window.submit()
    assert signal.args[0].my_id == my_id
    signal.args[0].close()


# --- Contacts and messages ---


def test_adding_a_contact_by_id_opens_the_conversation(qtbot, alice, bob):
    _add_contact(qtbot, alice, bob.messenger.my_id, alias="Bartek")
    assert _texts(alice.conversation_list) == ["Bartek"]
    assert alice.pages.currentIndex() == PAGE_CONVERSATION
    assert alice.peer_name_label.text() == "Bartek"
    assert alice.verified_label.text() == texts.NOT_VERIFIED_BADGE


def test_wrong_contact_input_is_explained_in_the_dialog(qtbot, alice):
    dialog = alice.open_add_contact()
    dialog.id_input.setText("abc-123")
    qtbot.mouseClick(dialog.add_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog.error_label.text() != "", timeout=WAIT_MS)
    assert "nie jest poprawny kod" in dialog.error_label.text()
    assert dialog.isVisible() and dialog.add_button.isEnabled()
    assert alice.messenger.contacts() == []


def test_empty_contact_input_is_not_sent(qtbot, alice):
    dialog = alice.open_add_contact()
    dialog._submit()
    assert dialog.error_label.text() == texts.EMPTY_CONTACT_INPUT


def test_sent_message_appears_with_its_status(qtbot, alice, bob):
    _add_contact(qtbot, alice, bob.messenger.my_id)
    _send(qtbot, alice, "Cześć!")
    _wait_for_message(qtbot, alice, "wysłano ✓")
    assert alice.message_input.text() == ""
    assert "Cześć!" in alice.conversation.texts()[0]


def test_message_shows_up_at_once_without_waiting_for_polling(qtbot, make_window):
    """Polling is set to once an hour here, so only the push channel can bring the message."""
    alice = make_window("alice", sync_ms=3_600_000)
    bob = make_window("bob", sync_ms=3_600_000)
    qtbot.waitUntil(alice.push_listener.connected.is_set, timeout=WAIT_MS)
    qtbot.waitUntil(bob.push_listener.connected.is_set, timeout=WAIT_MS)
    _add_contact(qtbot, alice, bob.messenger.my_id)

    _send(qtbot, alice, "Natychmiast")

    qtbot.waitUntil(lambda: bob.request_list.count() == 1, timeout=1_500)


def test_closing_the_window_stops_the_push_listener(qtbot, make_window):
    window = make_window("alice")
    qtbot.waitUntil(window.push_listener.connected.is_set, timeout=WAIT_MS)

    window.close()

    assert not window.push_listener._thread.is_alive()


def test_empty_message_is_not_sent(qtbot, alice, bob):
    _add_contact(qtbot, alice, bob.messenger.my_id)
    _send(qtbot, alice, "   ")
    qtbot.wait(FAST_SYNC_MS * 2)
    assert alice.messenger.messages(bob.messenger.my_id) == []


def test_rejecting_a_request_blocks_and_settings_can_unblock(qtbot, alice, bob):
    _add_contact(qtbot, alice, bob.messenger.my_id)
    _send(qtbot, alice, "spam")
    qtbot.waitUntil(lambda: bob.request_list.count() == 1, timeout=WAIT_MS)
    bob.tabs.setCurrentIndex(1)
    bob.request_list.setCurrentRow(0)
    assert bob.request_box.isVisible() and not bob.input_row.isVisible()

    qtbot.mouseClick(bob.reject_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bob.request_list.count() == 0, timeout=WAIT_MS)
    assert bob.pages.currentIndex() == PAGE_EMPTY

    settings = bob.open_settings()
    assert settings.blocked_list.count() == 1
    qtbot.mouseClick(settings.unblock_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: settings.blocked_list.count() == 0, timeout=WAIT_MS)
    assert bob.messenger.blocked() == []


def test_rename_verify_and_delete_from_the_options_menu(qtbot, alice, bob):
    _add_contact(qtbot, alice, bob.messenger.my_id)
    _send(qtbot, alice, "do usunięcia")
    _wait_for_message(qtbot, alice, "do usunięcia")

    rename = alice.open_rename()
    rename.alias_input.setText("Bartek")
    qtbot.mouseClick(rename.save_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: alice.peer_name_label.text() == "Bartek", timeout=WAIT_MS)

    verify = alice.open_verify()
    assert verify.my_fingerprint_label.text() == fingerprint(alice.messenger.my_id)
    assert verify.contact_fingerprint_label.text() == fingerprint(bob.messenger.my_id)
    qtbot.mouseClick(verify.match_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: alice.verified_label.text() == texts.VERIFIED_BADGE, timeout=WAIT_MS)
    assert _texts(alice.conversation_list) == ["Bartek  ✔"]

    alice.delete_action.trigger()
    qtbot.waitUntil(lambda: len(alice.conversation.texts()) == 0, timeout=WAIT_MS)
    assert alice.messenger.contacts() != []  # the contact stays, only messages are gone


# --- Settings ---


def test_settings_show_my_code_and_fingerprint_but_not_the_full_id(qtbot, alice):
    settings = alice.open_settings()
    assert settings.code_label.text() == alice.messenger.my_code
    assert settings.fingerprint_label.text() == fingerprint(alice.messenger.my_id)
    shown = [w.text() for w in settings.findChildren(QLabel) + settings.findChildren(QLineEdit)]
    assert not any(alice.messenger.my_id in text for text in shown)
    qtbot.mouseClick(settings.copy_button, Qt.MouseButton.LeftButton)
    assert QGuiApplication.clipboard().text() == alice.messenger.my_code
    assert settings.message_label.text() == texts.COPIED


def test_code_is_off_until_switched_on_for_24_hours(qtbot, alice):
    settings = alice.open_settings()
    assert settings.code_status_label.text() == texts.CODE_INACTIVE
    assert not settings.auto_renew_checkbox.isChecked()
    qtbot.mouseClick(settings.share_code_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: "działa do" in settings.code_status_label.text(), timeout=WAIT_MS)


def test_auto_renewal_checkbox_switches_the_code_on_and_is_remembered(qtbot, alice, bob):
    settings = bob.open_settings()
    settings.auto_renew_checkbox.setChecked(True)
    qtbot.waitUntil(lambda: "działa do" in settings.code_status_label.text(), timeout=WAIT_MS)
    assert bob.messenger.auto_renew_code
    settings.accept()
    assert bob.open_settings().auto_renew_checkbox.isChecked()
    _add_contact(qtbot, alice, bob.messenger.my_code)  # Alice can add Bob by his code
    assert alice.messenger.contacts()[0].user_id == bob.messenger.my_id


def test_server_address_is_validated_and_saved(qtbot, alice):
    settings = alice.open_settings()
    settings.server_input.setText("bez-protokolu")
    qtbot.mouseClick(settings.server_button, Qt.MouseButton.LeftButton)
    assert settings.message_label.text() == texts.INVALID_SERVER_URL
    settings.server_input.setText("http://serwer.example.com")
    qtbot.mouseClick(settings.server_button, Qt.MouseButton.LeftButton)
    assert settings.message_label.text() == texts.SERVER_NEEDS_HTTPS
    assert alice.messenger.server_url != "http://serwer.example.com"

    settings.server_input.setText(UNREACHABLE)
    qtbot.mouseClick(settings.server_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: settings.message_label.text() == texts.SERVER_SAVED, timeout=WAIT_MS)
    assert alice.messenger.server_url == UNREACHABLE


def test_offline_is_shown_in_the_status_line(qtbot, make_window):
    window = make_window("offline", url=UNREACHABLE)
    qtbot.waitUntil(lambda: window.status_label.text() == texts.OFFLINE, timeout=WAIT_MS)


def test_closing_the_window_closes_the_database(qtbot, alice):
    alice.close()
    assert not alice.worker._thread.isRunning()
    alice.close()  # a second close does nothing


# --- Unread messages ---


def test_unread_messages_show_a_counter_title_and_red_dot_until_read(qtbot, alice, bob):
    _add_contact(qtbot, alice, bob.messenger.my_id)
    _add_contact(qtbot, bob, alice.messenger.my_id, alias="Ala")
    bob.current_peer = None
    bob.refresh()
    bob.is_reading = lambda: False  # Bob is looking at another program
    _send(qtbot, alice, "1")
    _send(qtbot, alice, "2")

    qtbot.waitUntil(lambda: _texts(bob.conversation_list) == ["Ala (2)"], timeout=WAIT_MS)
    assert bob.windowTitle() == "(2) Necris"
    assert bob.windowIcon().cacheKey() == bob._icons[True].cacheKey()
    assert bob.conversation_list.item(0).font().bold()

    bob.open_conversation(alice.messenger.my_id)  # open, but the window is in the background
    qtbot.wait(FAST_SYNC_MS * 2)
    assert bob.unread_total == 2

    bob.is_reading = lambda: True  # Bob comes back to the window
    bob.refresh()
    qtbot.waitUntil(lambda: bob.windowTitle() == texts.APP_TITLE, timeout=WAIT_MS)
    assert _texts(bob.conversation_list) == ["Ala"]
    assert bob.windowIcon().cacheKey() == bob._icons[False].cacheKey()
    assert bob.messenger.contact(alice.messenger.my_id).unread == 0


# --- Files, previews, avatars and profile (stage 6) ---


def _png(width: int = 64, height: int = 48, color: str = "#3366cc") -> bytes:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data().data())


def _friends(qtbot, alice: MainWindow, bob: MainWindow) -> None:
    _add_contact(qtbot, alice, bob.messenger.my_id, alias="Bartek")
    _add_contact(qtbot, bob, alice.messenger.my_id, alias="Ala")


def _item_with(window: MainWindow, fragment: str) -> Bubble:
    for bubble in window.conversation.bubbles():
        if fragment in bubble.entry.plain():
            return bubble
    raise AssertionError(fragment)


_KEEP_ALIVE: list[QMimeData] = []  # Qt events do not own their data; Python must keep it


def _drop_event(paths, event_type=QDropEvent):
    mime = QMimeData()
    _KEEP_ALIVE.append(mime)
    mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    if event_type is QDragEnterEvent:
        return QDragEnterEvent(
            QPointF(10, 10),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
    return QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )


def test_file_sent_with_the_paperclip_arrives_and_can_be_saved(
    qtbot, alice, bob, tmp_path, monkeypatch
):
    _friends(qtbot, alice, bob)
    original = tmp_path / "umowa.pdf"
    original.write_bytes(b"%PDF-1.4 " + secrets.token_bytes(3000))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **k: ([str(original)], ""))
    qtbot.mouseClick(alice.attach_button, Qt.MouseButton.LeftButton)
    # The file waits above the text field; nothing is sent yet.
    assert [chip.label.text() for chip in alice.staged_bar.chips] == ["📎 umowa.pdf (3 KB)"]
    assert alice.staged_bar.isVisible()
    qtbot.wait(FAST_SYNC_MS * 2)
    assert alice.conversation.texts() == []
    qtbot.mouseClick(alice.send_button, Qt.MouseButton.LeftButton)
    _wait_for_message(qtbot, alice, "wysłano")
    assert not alice.staged_bar.isVisible()
    assert "📎 umowa.pdf (3 KB)" in alice.conversation.texts()[0]

    _wait_for_message(qtbot, bob, "umowa.pdf")
    target = tmp_path / "pobrane" / "kopia.pdf"
    target.parent.mkdir()
    asked = {}

    def fake_save(parent, title, suggested):
        asked["suggested"] = suggested
        return str(target), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", fake_save)
    button = _item_with(bob, "umowa.pdf").file_buttons[0]
    assert button.cursor().shape() == Qt.CursorShape.PointingHandCursor  # looks clickable
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)  # one click is enough
    assert target.read_bytes() == original.read_bytes()
    assert asked["suggested"].endswith("umowa.pdf")
    assert bob.status_label.text() == texts.FILE_SAVED.format(name="kopia.pdf")


def test_cancelled_save_writes_nothing_and_text_messages_cannot_be_saved(
    qtbot, alice, bob, tmp_path, monkeypatch
):
    _friends(qtbot, alice, bob)
    _send(qtbot, alice, "zwykły tekst")
    _wait_for_message(qtbot, bob, "zwykły tekst")
    calls = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: calls.append(a) or ("", ""))
    assert _item_with(bob, "zwykły tekst").file_buttons == []  # nothing to save
    assert calls == []


def test_dropped_files_wait_and_go_with_the_text_as_one_message(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    first, second = tmp_path / "a.txt", tmp_path / "zdjęcie.png"
    first.write_text("pierwszy", encoding="utf-8")
    second.write_bytes(_png())
    assert not alice.message_input.acceptDrops()  # a file is attached, not pasted as a path
    enter = _drop_event([first, second], QDragEnterEvent)
    alice.dragEnterEvent(enter)
    assert enter.isAccepted()
    alice.dropEvent(_drop_event([first, second]))
    assert len(alice.staged_bar.chips) == 2
    assert alice.conversation.texts() == []  # still waiting

    alice.message_input.setText("Dwa pliki dla Ciebie")
    QTest.keyClick(alice.message_input, Qt.Key.Key_Return)  # Enter sends text and files

    _wait_for_message(qtbot, bob, "zdjęcie.png")
    [line] = bob.conversation.texts()
    assert "Dwa pliki dla Ciebie" in line and "a.txt" in line and "zdjęcie.png" in line
    bubble = _item_with(bob, "zdjęcie.png")
    assert [b.text().split(" (")[0] for b in bubble.file_buttons] == ["📎 a.txt", "📎 zdjęcie.png"]
    assert bubble.text_view.toPlainText() == "Dwa pliki dla Ciebie"
    # Header first, then the text, then the files. Qt lays out a new bubble on the
    # next pass of the event loop, so wait for it.
    qtbot.waitUntil(
        lambda: bubble.header_label.y() < bubble.text_view.y() < bubble.file_buttons[0].y(),
        timeout=WAIT_MS,
    )


def test_waiting_file_can_be_taken_back_with_the_cross(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    paths = []
    for name in ("zostaje.txt", "usun.txt"):
        paths.append(tmp_path / name)
        paths[-1].write_text(name, encoding="utf-8")
        assert alice.attach_file(paths[-1])

    qtbot.mouseClick(alice.staged_bar.chips[1].remove_button, Qt.MouseButton.LeftButton)

    assert [chip.label.text().split(" (")[0] for chip in alice.staged_bar.chips] == [
        "📎 zostaje.txt"
    ]
    qtbot.mouseClick(alice.send_button, Qt.MouseButton.LeftButton)
    _wait_for_message(qtbot, bob, "zostaje.txt")
    assert "usun.txt" not in bob.conversation.texts()[0]


def test_long_name_of_a_waiting_file_is_shortened_but_kept_in_the_tooltip(
    qtbot, alice, bob, tmp_path
):
    _friends(qtbot, alice, bob)
    path = tmp_path / ("sprawozdanie_kwartalne_" * 6 + ".pdf")
    path.write_bytes(b"%PDF")
    alice.attach_file(path)
    [chip] = alice.staged_bar.chips
    assert "…" in chip.label.text() and chip.label.text().endswith("(4 B)")
    assert path.name in chip.label.toolTip()


def test_eleventh_file_is_refused_with_a_message(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    for number in range(MAX_FILES_PER_MESSAGE):
        path = tmp_path / f"plik-{number}.txt"
        path.write_text(str(number), encoding="utf-8")
        assert alice.attach_file(path)
    extra = tmp_path / "jedenasty.txt"
    extra.write_text("x", encoding="utf-8")

    assert not alice.attach_file(extra)

    assert len(alice.staged_bar.chips) == MAX_FILES_PER_MESSAGE
    assert "najwyżej 10 plików" in alice.status_label.text()


def test_files_cannot_be_dropped_on_a_request_or_without_a_conversation(
    qtbot, alice, bob, tmp_path
):
    path = tmp_path / "a.txt"
    path.write_text("x", encoding="utf-8")
    enter = _drop_event([path], QDragEnterEvent)
    alice.dragEnterEvent(enter)
    assert not enter.isAccepted()  # no conversation open

    _add_contact(qtbot, alice, bob.messenger.my_id)
    _send(qtbot, alice, "prośba")
    qtbot.waitUntil(lambda: bob.request_list.count() == 1, timeout=WAIT_MS)
    bob.tabs.setCurrentIndex(TAB_REQUESTS_INDEX)
    bob.request_list.setCurrentRow(0)
    enter = _drop_event([path], QDragEnterEvent)
    bob.dragEnterEvent(enter)
    assert not enter.isAccepted()


def test_too_large_file_is_refused_in_the_window(qtbot, alice, bob, tmp_path, monkeypatch):
    _friends(qtbot, alice, bob)
    big = tmp_path / "film.mp4"
    with big.open("wb") as file:
        file.truncate(MAX_POST_BYTES + 1)
    assert not alice.attach_file(big)
    assert "20 MB" in alice.status_label.text()
    assert alice.staged_bar.chips == []
    assert len(alice.conversation.texts()) == 0


def test_picture_from_a_contact_gets_a_preview(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    picture = tmp_path / "kot.png"
    picture.write_bytes(_png(400, 300))
    _attach_and_send(qtbot, alice, picture)
    _wait_for_message(qtbot, bob, "kot.png")
    button = _item_with(bob, "kot.png").file_buttons[0]
    assert not button.icon().isNull()
    assert button.iconSize().toTuple() == (PREVIEW_SIDE, 150)


def test_picture_in_a_request_gets_no_preview(qtbot, alice, bob, tmp_path):
    _add_contact(qtbot, alice, bob.messenger.my_id)
    picture = tmp_path / "kot.png"
    picture.write_bytes(_png())
    _attach_and_send(qtbot, alice, picture)
    qtbot.waitUntil(lambda: bob.request_list.count() == 1, timeout=WAIT_MS)
    bob.tabs.setCurrentIndex(TAB_REQUESTS_INDEX)
    bob.request_list.setCurrentRow(0)
    assert _item_with(bob, "kot.png").file_buttons[0].icon().isNull()


def test_profile_is_saved_and_contacts_see_name_and_avatar(
    qtbot, alice, bob, tmp_path, monkeypatch
):
    _friends(qtbot, alice, bob)
    _send(qtbot, alice, "hej")
    _wait_for_message(qtbot, bob, "hej")

    picture = tmp_path / "ja.png"
    picture.write_bytes(_png(800, 600, color="#ff0000"))
    dialog = alice.open_profile()
    dialog.name_input.setText("Alicja")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(picture), ""))
    qtbot.mouseClick(dialog.choose_button, Qt.MouseButton.LeftButton)
    assert dialog.avatar is not None and dialog.remove_button.isEnabled()
    qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=WAIT_MS)
    assert alice.status_label.text() == texts.PROFILE_SAVED
    assert alice.messenger.my_profile()[0] == "Alicja"

    qtbot.waitUntil(
        lambda: bob.messenger.contact(alice.messenger.my_id).has_avatar, timeout=WAIT_MS
    )
    bob.refresh()
    # Bob's own name for her comes first (the "(1)" is the unread "hej").
    assert _texts(bob.conversation_list)[0].startswith("Ala")
    avatar = bob.conversation_list.item(0).icon().pixmap(LIST_AVATAR_SIZE).toImage()
    middle = avatar.pixelColor(avatar.width() // 2, avatar.height() // 2)
    assert middle.red() > 200 and middle.green() < 60  # her red picture, not initials


def test_profile_dialog_refuses_a_non_picture(qtbot, alice, tmp_path):
    not_a_picture = tmp_path / "wirus.png"
    not_a_picture.write_bytes(b"MZ to nie jest obrazek")
    dialog = alice.open_profile()
    dialog.set_avatar_from_file(not_a_picture)
    assert dialog.avatar is None
    assert "zdjęcia" in dialog.error_label.text()


def test_request_shows_the_senders_name_with_a_warning(qtbot, alice, bob):
    alice.messenger.set_profile("Bank PKO", None)
    _add_contact(qtbot, alice, bob.messenger.my_id)
    _send(qtbot, alice, "Dzień dobry")
    qtbot.waitUntil(
        lambda: [c.display_name for c in bob.messenger.requests()] == ["Bank PKO"],
        timeout=WAIT_MS,
    )
    bob.refresh()
    bob.tabs.setCurrentIndex(TAB_REQUESTS_INDEX)
    bob.request_list.setCurrentRow(0)
    note = bob.request_profile_label.text()
    assert "„Bank PKO”" in note and "nie są sprawdzone" in note
    assert format_code(short_code(alice.messenger.my_id)) in note


def test_picture_preview_is_drawn_below_the_author_and_time(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    picture = tmp_path / "kot.png"
    picture.write_bytes(_png(400, 300))
    _attach_and_send(qtbot, alice, picture)
    _wait_for_message(qtbot, bob, "kot.png")
    bob.open_conversation(alice.messenger.my_id)
    bubble = _item_with(bob, "kot.png")
    button = bubble.file_buttons[0]
    assert not button.icon().isNull()
    assert button.iconSize().height() == 150  # the preview, scaled to 150 px high

    def laid_out() -> bool:  # below the time; Qt lays out a new bubble on the next pass
        below = button.geometry().top() > bubble.header_label.geometry().bottom()
        return below and bubble.height() > bubble.fontMetrics().height() * 2 + 150

    qtbot.waitUntil(laid_out, timeout=WAIT_MS)


# --- Films, sounds and animated GIFs (stage 10) ---


def _send_file(qtbot, alice, bob, tmp_path, name: str, data: bytes) -> Bubble:
    path = tmp_path / name
    path.write_bytes(data)
    _attach_and_send(qtbot, alice, path)
    _wait_for_message(qtbot, bob, name)
    return _item_with(bob, name)


def _file_kind(window: MainWindow, fragment: str) -> FileKind:
    return _item_with(window, fragment).entry.files[0].kind


def test_film_from_a_contact_shows_its_first_frame_and_opens_in_the_player(
    qtbot, alice, bob, tmp_path
):
    _friends(qtbot, alice, bob)
    _send_file(qtbot, alice, bob, tmp_path, "wakacje.mp4", SAMPLE_MP4)
    assert _file_kind(bob, "wakacje.mp4") == FileKind.VIDEO
    # The length is known once the probe has looked at the film in the background.
    qtbot.waitUntil(
        lambda: _item_with(bob, "wakacje.mp4").entry.files[0].duration_ms > 0, timeout=WAIT_MS
    )
    bubble = _item_with(bob, "wakacje.mp4")
    [button] = bubble.file_buttons
    assert "🎬 wakacje.mp4" in button.text()
    assert button.toolTip() == texts.VIDEO_HINT
    assert not button.icon().isNull()

    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)  # a click plays, it does not save
    player = bob.viewer
    assert player is not None and player.isVisible()
    assert player.windowTitle() == "wakacje.mp4 – Necris"
    qtbot.waitUntil(player.is_playing, timeout=WAIT_MS)


def test_film_menu_offers_play_and_save(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    bubble = _send_file(qtbot, alice, bob, tmp_path, "film.mp4", SAMPLE_MP4)
    menu = bob.file_menu(bubble.entry.id, 0)
    assert [action.text() for action in menu.actions()] == [texts.PLAY_ACTION, texts.SAVE_AS_ACTION]


def test_sound_from_a_contact_plays_inside_the_bubble(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    _send_file(qtbot, alice, bob, tmp_path, "nagranie.mp3", SAMPLE_MP3)
    qtbot.waitUntil(lambda: bool(_item_with(bob, "nagranie.mp3").audio_bars), timeout=WAIT_MS)
    qtbot.waitUntil(
        lambda: _item_with(bob, "nagranie.mp3").audio_bars[0].time_label.text().endswith("0:01"),
        timeout=WAIT_MS,
    )
    bar = _item_with(bob, "nagranie.mp3").audio_bars[0]
    assert "🎵 nagranie.mp3" in bar.name_label.text()
    qtbot.mouseClick(bar.play_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(bar.is_playing, timeout=WAIT_MS)


def test_animated_gif_from_a_contact_moves_in_the_bubble(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    _send_file(qtbot, alice, bob, tmp_path, "kot.gif", SAMPLE_GIF)
    bob.open_conversation(alice.messenger.my_id)
    [button] = _item_with(bob, "kot.gif").file_buttons
    assert isinstance(button, AnimatedFileButton)
    qtbot.waitUntil(button.is_running, timeout=WAIT_MS)


def test_nothing_plays_or_moves_in_a_request(qtbot, alice, bob, tmp_path):
    _add_contact(qtbot, alice, bob.messenger.my_id)
    for name, data in (
        ("film.mp4", SAMPLE_MP4),
        ("dzwiek.mp3", SAMPLE_MP3),
        ("kot.gif", SAMPLE_GIF),
    ):
        path = tmp_path / name
        path.write_bytes(data)
        assert alice.attach_file(path)
    qtbot.mouseClick(alice.send_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bob.request_list.count() == 1, timeout=WAIT_MS)
    bob.tabs.setCurrentIndex(TAB_REQUESTS_INDEX)
    bob.request_list.setCurrentRow(0)
    bubble = _item_with(bob, "film.mp4")
    assert [file.kind for file in bubble.entry.files] == [FileKind.FILE] * 3
    assert bubble.audio_bars == []
    assert not any(isinstance(b, AnimatedFileButton) for b in bubble.file_buttons)
    assert not bob.probe.is_busy()  # the decoder never even saw the files
    assert bob.viewer is None


def test_broken_film_becomes_an_ordinary_file(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    fake = SAMPLE_MP4[:32] + b"\x00" * 4000  # looks like MP4 at the start, nothing playable
    _send_file(qtbot, alice, bob, tmp_path, "zepsuty.mp4", fake)
    qtbot.waitUntil(lambda: _file_kind(bob, "zepsuty.mp4") == FileKind.FILE, timeout=WAIT_MS)
    [button] = _item_with(bob, "zepsuty.mp4").file_buttons
    assert button.toolTip() == texts.FILE_HINT  # a click saves it, nothing is played


def test_renamed_film_is_recognised_by_its_content(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    _send_file(qtbot, alice, bob, tmp_path, "dokument.txt", SAMPLE_MP4)
    assert _file_kind(bob, "dokument.txt") == FileKind.VIDEO


# --- Stage 11: the viewer window for pictures, GIFs and films ---


def test_click_on_a_photo_opens_it_instead_of_saving(qtbot, alice, bob, tmp_path, monkeypatch):
    _friends(qtbot, alice, bob)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: pytest.fail("asked"))
    _send_file(qtbot, alice, bob, tmp_path, "zdjecie.png", _png(640, 480))
    [button] = _item_with(bob, "zdjecie.png").file_buttons
    assert button.toolTip() == texts.PICTURE_HINT
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    viewer = bob.viewer
    assert viewer is not None and viewer.isVisible()
    assert viewer.windowTitle() == "zdjecie.png – Necris"
    assert viewer.picture.item.pixmap().width() == 640  # the whole photo, not the preview


def test_click_on_a_gif_opens_it_moving(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    _send_file(qtbot, alice, bob, tmp_path, "kot.gif", SAMPLE_GIF)
    bob.open_conversation(alice.messenger.my_id)
    qtbot.mouseClick(_item_with(bob, "kot.gif").file_buttons[0], Qt.MouseButton.LeftButton)
    qtbot.waitUntil(bob.viewer.is_animating, timeout=WAIT_MS)


def test_photo_menu_offers_open_and_save(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    bubble = _send_file(qtbot, alice, bob, tmp_path, "zdjecie.png", _png())
    menu = bob.file_menu(bubble.entry.id, 0)
    assert [action.text() for action in menu.actions()] == [texts.OPEN_ACTION, texts.SAVE_AS_ACTION]


def test_viewer_goes_through_the_photos_and_films_of_the_conversation(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    _send_file(qtbot, alice, bob, tmp_path, "pierwsze.png", _png(color="#c2571a"))
    _send_file(qtbot, alice, bob, tmp_path, "nagranie.mp3", SAMPLE_MP3)  # skipped: a sound
    _send_file(qtbot, alice, bob, tmp_path, "film.mp4", SAMPLE_MP4)
    _send_file(qtbot, alice, bob, tmp_path, "notatki.txt", "zwykły plik".encode())  # skipped
    _send_file(qtbot, alice, bob, tmp_path, "ostatnie.png", _png(color="#2e9d5b"))
    bob.open_conversation(alice.messenger.my_id)
    qtbot.mouseClick(_item_with(bob, "film.mp4").file_buttons[0], Qt.MouseButton.LeftButton)
    viewer = bob.viewer
    assert [item.name for item in viewer.items] == ["pierwsze.png", "film.mp4", "ostatnie.png"]
    assert viewer.counter_label.text() == "2 / 3"
    QTest.keyClick(viewer, Qt.Key.Key_Right)
    assert viewer.current.name == "ostatnie.png"
    QTest.keyClick(viewer, Qt.Key.Key_Left)
    QTest.keyClick(viewer, Qt.Key.Key_Left)
    assert viewer.current.name == "pierwsze.png"


def test_new_photo_from_sync_joins_the_open_viewer(qtbot, alice, bob, tmp_path):
    _friends(qtbot, alice, bob)
    _send_file(qtbot, alice, bob, tmp_path, "pierwsze.png", _png())
    bob.open_conversation(alice.messenger.my_id)
    qtbot.mouseClick(_item_with(bob, "pierwsze.png").file_buttons[0], Qt.MouseButton.LeftButton)
    viewer = bob.viewer
    assert viewer.counter_label.text() == "1 / 1"
    _send_file(qtbot, alice, bob, tmp_path, "drugie.png", _png(color="#8a4fd1"))
    qtbot.waitUntil(lambda: viewer.counter_label.text() == "1 / 2", timeout=WAIT_MS)
    assert viewer.current.name == "pierwsze.png"


def test_photo_in_a_request_is_saved_not_opened(qtbot, alice, bob, tmp_path, monkeypatch):
    _add_contact(qtbot, alice, bob.messenger.my_id)
    path = tmp_path / "zdjecie.png"
    path.write_bytes(_png())
    _attach_and_send(qtbot, alice, path)
    qtbot.waitUntil(lambda: bob.request_list.count() == 1, timeout=WAIT_MS)
    bob.tabs.setCurrentIndex(TAB_REQUESTS_INDEX)
    bob.request_list.setCurrentRow(0)
    target = tmp_path / "zapisane.png"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    [button] = _item_with(bob, "zdjecie.png").file_buttons
    assert button.toolTip() == texts.FILE_HINT
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    assert target.read_bytes() == path.read_bytes()
    assert bob.viewer is None  # the stranger's photo was never decoded
    assert bob.open_media(_item_with(bob, "zdjecie.png").entry.id, 0) is None


# --- Chat bubbles and dark mode ---


def _bubble(window: MainWindow, fragment: str) -> tuple[QRect, QRect]:
    """(visible area of the conversation, the bubble's rectangle in it)."""
    bubble = _item_with(window, fragment)
    viewport = window.conversation.viewport()
    top_left = bubble.mapTo(viewport, QPoint(0, 0))
    return viewport.rect(), QRect(top_left, bubble.size())


def test_my_messages_are_on_the_right_and_theirs_on_the_left(qtbot, alice, bob):
    _friends(qtbot, alice, bob)
    _send(qtbot, alice, "od Ali")
    _wait_for_message(qtbot, bob, "od Ali")
    _send(qtbot, bob, "od Bartka")
    _wait_for_message(qtbot, bob, "wysłano")

    def placed() -> bool:  # Qt places a new bubble on the next pass of the event loop
        row, mine = _bubble(bob, "od Bartka")
        _, theirs = _bubble(bob, "od Ali")
        on_right = mine.right() > row.right() - 10 and mine.left() > row.center().x()
        on_left = theirs.left() < row.left() + 10 and theirs.right() < row.center().x()
        return on_right and on_left

    qtbot.waitUntil(placed, timeout=WAIT_MS)


def test_long_text_wraps_inside_the_bubble(qtbot, alice, bob):
    _friends(qtbot, alice, bob)
    _send(qtbot, alice, "x" * 400)  # one very long "word" must also wrap
    _send(qtbot, alice, "zdanie " * 80)
    qtbot.waitUntil(lambda: len(alice.conversation.texts()) == 2, timeout=WAIT_MS)
    for fragment in ("xxxx", "zdanie"):
        row, bubble = _bubble(alice, fragment)
        assert bubble.width() <= row.width() * 0.75
        assert bubble.height() > 3 * alice.conversation.fontMetrics().height()


@pytest.fixture
def restore_theme(qapp):
    style, palette = qapp.style().name(), qapp.palette()
    yield
    qapp.setStyle(style)
    qapp.setPalette(palette)


def test_dark_mode_is_chosen_in_settings_and_remembered(qtbot, alice, restore_theme):
    settings = alice.open_settings()
    assert settings.theme_combo.currentData() == "system"
    settings.theme_combo.setCurrentIndex(settings.theme_combo.findData("dark"))
    assert is_dark()
    qtbot.waitUntil(  # widgets get the new colours through a Qt event
        lambda: alice.conversation.palette().color(QPalette.ColorRole.Base).lightness() < 128,
        timeout=WAIT_MS,
    )
    qtbot.waitUntil(lambda: alice.messenger.theme == "dark", timeout=WAIT_MS)
    settings.theme_combo.setCurrentIndex(settings.theme_combo.findData("light"))
    assert not is_dark()
    qtbot.waitUntil(lambda: alice.messenger.theme == "light", timeout=WAIT_MS)


def test_label_with_its_own_style_follows_the_theme(qtbot, alice, restore_theme, qapp):
    apply_theme(qapp, "dark")
    label = alice.peer_name_label
    qtbot.waitUntil(  # light text on the dark background
        lambda: label.palette().color(label.foregroundRole()).lightness() > 128, timeout=WAIT_MS
    )


def test_bubble_colours_are_readable_in_both_themes():
    for outgoing in (True, False):
        for dark in (True, False):
            background, text, _header = bubble_colors(outgoing, dark)
            difference = abs(QColor(background).lightness() - QColor(text).lightness())
            assert difference > 100, (outgoing, dark)


def _assert_fixed_size(qtbot, window, max_height: int = 400) -> None:
    qtbot.waitExposed(window)
    size = window.size()
    assert window.minimumSize() == window.maximumSize() == size  # cannot be resized
    window.resize(1600, 1000)
    assert window.size() == size
    assert size.width() < 650 and size.height() < max_height, size


def test_profile_window_has_a_fixed_size_that_fits_its_content(qtbot, alice):
    _assert_fixed_size(qtbot, alice.open_profile())


@pytest.mark.parametrize("open_dialog", ["open_add_contact", "open_rename", "open_verify"])
def test_small_forms_have_a_fixed_size(qtbot, alice, bob, open_dialog):
    _add_contact(qtbot, alice, bob.messenger.my_id)
    _assert_fixed_size(qtbot, getattr(alice, open_dialog)())


def test_start_window_has_a_fixed_size(qtbot, tmp_path):
    window = StartWindow(tmp_path / "client.db", kdf=FAST_KDF_FOR_TESTS)
    qtbot.addWidget(window)
    window.show()
    _assert_fixed_size(qtbot, window)


def test_settings_can_still_be_resized(qtbot, alice):
    settings = alice.open_settings()
    qtbot.waitExposed(settings)
    settings.resize(settings.width() + 200, settings.height() + 200)
    assert settings.minimumSize() != settings.maximumSize()


def test_code_and_fingerprint_use_a_fixed_width_font(qtbot, alice):
    """Easier to read aloud and compare; on Windows "monospace" alone fell back to Arial."""
    from PySide6.QtGui import QFontInfo

    settings = alice.open_settings()
    qtbot.waitExposed(settings)
    for label in (settings.code_label, settings.fingerprint_label):
        assert QFontInfo(label.font()).fixedPitch(), QFontInfo(label.font()).family()


# --- Backup (stage 7) ---

BACKUP_PASSWORD = "hasło kopii " + secrets.token_urlsafe(8)


def _open_backup(alice) -> BackupDialog:
    settings = alice.open_settings()
    settings.backup_button.click()
    assert alice.backup_dialog is not None
    return alice.backup_dialog


def test_backup_is_saved_from_the_settings(qtbot, alice, tmp_path):
    dialog = _open_backup(alice)
    qtbot.waitExposed(dialog)
    assert texts.ONE_COMPUTER_WARNING in dialog.warning_label.text()
    dialog.password_input.setText(BACKUP_PASSWORD)
    dialog.repeat_input.setText(BACKUP_PASSWORD)
    dialog.save_to(str(tmp_path / "moja-kopia"))  # the extension is added
    assert not dialog.cancel_button.isEnabled()  # cannot be closed while saving
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=WAIT_MS)
    assert (tmp_path / "moja-kopia.snz").is_file()
    assert "moja-kopia.snz" in alice.settings_dialog.message_label.text()
    assert dialog.password_input.text() == ""  # not kept in the window


def test_save_button_asks_where_to_save(qtbot, alice, tmp_path, monkeypatch):
    target = tmp_path / "wybrane.snz"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    dialog = _open_backup(alice)
    dialog.password_input.setText(BACKUP_PASSWORD)
    dialog.repeat_input.setText(BACKUP_PASSWORD)
    qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: target.is_file(), timeout=WAIT_MS)


@pytest.mark.parametrize(
    ("password", "repeat", "expected"),
    [
        ("za krótkie", "za krótkie", texts.BACKUP_KEY_TOO_SHORT),
        (BACKUP_PASSWORD, BACKUP_PASSWORD + "x", texts.PASSWORDS_DIFFER),
    ],
)
def test_backup_passwords_are_checked_before_asking_for_a_file(
    qtbot, alice, monkeypatch, password, repeat, expected
):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: pytest.fail("asked"))
    dialog = _open_backup(alice)
    dialog.password_input.setText(password)
    dialog.repeat_input.setText(repeat)
    qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)
    assert dialog.status_label.text() == expected


def test_backup_that_cannot_be_written_shows_an_error(qtbot, alice, tmp_path):
    dialog = _open_backup(alice)
    dialog.password_input.setText(BACKUP_PASSWORD)
    dialog.repeat_input.setText(BACKUP_PASSWORD)
    dialog.save_to(str(tmp_path / "nie-ma-takiego-folderu" / "kopia.snz"))
    qtbot.waitUntil(lambda: dialog.save_button.isEnabled(), timeout=WAIT_MS)
    assert dialog.isVisible()
    assert dialog.status_label.text() == texts.error_text(OSError())


def _saved_backup(tmp_path) -> tuple[str, str]:
    """An account with one contact, saved to a backup. Returns (backup path, my ID)."""
    messenger = create_account(tmp_path / "stary.db", PASSWORD, UNREACHABLE, FAST_KDF_FOR_TESTS)
    path = str(tmp_path / "kopia.snz")
    messenger.save_backup(path, BACKUP_PASSWORD, kdf=FAST_KDF_FOR_TESTS)
    my_id = messenger.my_id
    messenger.close()
    return path, my_id


def _restore_window(qtbot, tmp_path):
    window = StartWindow(tmp_path / "nowy.db", kdf=FAST_KDF_FOR_TESTS)
    qtbot.addWidget(window)
    window.show()
    return window, window.open_restore()


def test_restore_link_is_offered_only_on_first_run(qtbot, tmp_path):
    first = StartWindow(tmp_path / "client.db", kdf=FAST_KDF_FOR_TESTS)
    qtbot.addWidget(first)
    first.show()
    assert first.restore_link.isVisible()
    create_account(tmp_path / "client.db", PASSWORD, UNREACHABLE, FAST_KDF_FOR_TESTS).close()
    later = StartWindow(tmp_path / "client.db")
    qtbot.addWidget(later)
    later.show()
    assert not later.restore_link.isVisible()


def test_account_is_restored_from_the_start_screen(qtbot, tmp_path, monkeypatch):
    backup_path, my_id = _saved_backup(tmp_path)
    window, dialog = _restore_window(qtbot, tmp_path)
    qtbot.waitExposed(dialog)
    assert texts.ONE_COMPUTER_WARNING in dialog.warning_label.text()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (backup_path, ""))
    qtbot.mouseClick(dialog.choose_button, Qt.MouseButton.LeftButton)
    dialog.backup_password_input.setText(BACKUP_PASSWORD)
    dialog.password_input.setText(PASSWORD)
    dialog.repeat_input.setText(PASSWORD)
    with qtbot.waitSignal(window.opened, timeout=WAIT_MS) as signal:
        qtbot.mouseClick(dialog.restore_button, Qt.MouseButton.LeftButton)
        assert dialog.status_label.text() == texts.RESTORING
    messenger = signal.args[0]
    assert messenger.my_id == my_id
    assert not dialog.isVisible()
    messenger.close()


def test_wrong_backup_password_is_reported_and_nothing_is_created(qtbot, tmp_path):
    backup_path, _ = _saved_backup(tmp_path)
    _window, dialog = _restore_window(qtbot, tmp_path)
    dialog.file_input.setText(backup_path)
    dialog.backup_password_input.setText(BACKUP_PASSWORD + "x")
    dialog.password_input.setText(PASSWORD)
    dialog.repeat_input.setText(PASSWORD)
    dialog.submit()
    qtbot.waitUntil(lambda: dialog.restore_button.isEnabled(), timeout=WAIT_MS)
    assert dialog.status_label.text() == texts.error_text(WrongBackupPassword())
    assert dialog.isVisible() and dialog.backup_password_input.text() == ""
    assert not LocalStore.exists(tmp_path / "nowy.db")


def test_a_file_that_is_not_a_backup_is_reported(qtbot, tmp_path):
    photo = tmp_path / "zdjecie.snz"
    photo.write_bytes(b"to nie jest kopia" * 20)
    _window, dialog = _restore_window(qtbot, tmp_path)
    dialog.file_input.setText(str(photo))
    dialog.backup_password_input.setText(BACKUP_PASSWORD)
    dialog.password_input.setText(PASSWORD)
    dialog.repeat_input.setText(PASSWORD)
    dialog.submit()
    qtbot.waitUntil(lambda: dialog.restore_button.isEnabled(), timeout=WAIT_MS)
    assert dialog.status_label.text() == texts.error_text(NotABackup())


@pytest.mark.parametrize(
    ("has_file", "backup_password", "password", "repeat", "expected"),
    [
        (False, BACKUP_PASSWORD, PASSWORD, PASSWORD, texts.RESTORE_NO_FILE),
        (True, "krótkie", PASSWORD, PASSWORD, texts.BACKUP_KEY_TOO_SHORT),
        (True, BACKUP_PASSWORD, "krótkie", "krótkie", texts.PASSWORD_TOO_SHORT.format(n=8)),
        (True, BACKUP_PASSWORD, PASSWORD, PASSWORD + "x", texts.PASSWORDS_DIFFER),
    ],
)
def test_restore_form_is_validated(
    qtbot, tmp_path, has_file, backup_password, password, repeat, expected
):
    _window, dialog = _restore_window(qtbot, tmp_path)
    if has_file:
        dialog.file_input.setText(str(tmp_path / "kopia.snz"))
    dialog.backup_password_input.setText(backup_password)
    dialog.password_input.setText(password)
    dialog.repeat_input.setText(repeat)
    dialog.submit()
    assert dialog.status_label.text() == expected
    assert dialog.restore_button.isEnabled()


def test_backup_windows_have_a_fixed_size(qtbot, alice, tmp_path):
    _assert_fixed_size(qtbot, _open_backup(alice), max_height=450)
    _assert_fixed_size(qtbot, _restore_window(qtbot, tmp_path)[1], max_height=450)


def test_window_deleted_right_after_opening_a_conversation_causes_no_error(qtbot, tmp_path):
    """A delayed scroll must not reach a message list that no longer exists (found in stage 7)."""
    import shiboken6

    messenger = create_account(tmp_path / "a.db", PASSWORD, UNREACHABLE, FAST_KDF_FOR_TESTS)
    peer = Identity.generate().id
    messenger._store.save_contact(Contact(peer, ContactState.CONTACT, 1.0))
    window = MainWindow(messenger, sync_interval_ms=3_600_000)
    window.show()
    window.open_conversation(peer)
    window.close()
    shiboken6.delete(window)
    qtbot.wait(50)  # the delayed scroll would run here and fail on the deleted list
