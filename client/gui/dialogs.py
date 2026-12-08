"""Small dialog windows: add contact, rename, fingerprints, settings, my profile, backup.

Dialogs do not talk to the server themselves. They emit signals with what the user asked for;
the main window runs the operation in the worker thread and reports the result back
(show_error / show_code / ...). This keeps all network work in one place.
"""

from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QThread, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from client.core.backup import BACKUP_EXTENSION
from client.core.backup import is_valid_password as is_valid_backup_password
from client.core.config import MIN_PASSWORD_LENGTH
from client.core.session import restore_account
from client.core.storage import Contact, KdfLimits
from client.gui import texts
from client.gui.images import InvalidImage, make_avatar, read_avatar, round_avatar
from client.gui.theme import THEMES, error_color
from client.gui.widgets import fix_size_to_content, keep_minimum_size_fitted
from common.identity import fingerprint
from common.messages import MAX_DISPLAY_NAME_LENGTH, is_valid_display_name
from common.shortcode import format_code, short_code

USER_ID_ROLE = Qt.ItemDataRole.UserRole
TIME_FORMAT = "%d.%m %H:%M"
# Fixed-width font for codes and fingerprints; Windows does not know the name "monospace".
MONOSPACE = "font-family: Consolas, 'Courier New', monospace;"
PROFILE_AVATAR_SIZE = 96
# Width of the main input field of each small form; it sets the width of the whole window.
NAME_INPUT_WIDTH = 400
CODE_INPUT_WIDTH = 400
ALIAS_INPUT_WIDTH = 320
VERIFY_TEXT_WIDTH = 420
BACKUP_INPUT_WIDTH = 360
MAX_AVATAR_SOURCE_BYTES = 30 * 1024 * 1024  # a bigger file is not even read


def contact_name(contact: Contact) -> str:
    """Name shown for a contact: my alias, else the name they gave, else their short code."""
    return contact.alias or contact.display_name or format_code(short_code(contact.user_id))


def _error_label() -> QLabel:
    label = QLabel()
    label.setStyleSheet(f"color: {error_color()};")
    label.setWordWrap(True)
    return label


def _buttons(*buttons: QPushButton) -> QHBoxLayout:
    row = QHBoxLayout()
    row.addStretch()
    for button in buttons:
        row.addWidget(button)
    return row


class _Dialog(QDialog):
    """Dialog whose minimum size always fits its content (see widgets.py)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        keep_minimum_size_fitted(self)


class AddContactDialog(_Dialog):
    """Asks for an ID or short code and an optional alias. Emits `submitted(text, alias)`."""

    submitted = Signal(str, object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(texts.ADD_CONTACT_TITLE)
        info = QLabel(texts.ADD_CONTACT_INFO)
        info.setWordWrap(True)
        self.id_input = QLineEdit()
        self.id_input.setMinimumWidth(CODE_INPUT_WIDTH)
        self.alias_input = QLineEdit()
        self.error_label = _error_label()
        self.add_button = QPushButton(texts.ADD_BUTTON)
        self.add_button.setDefault(True)
        self.cancel_button = QPushButton(texts.CANCEL_BUTTON)
        self.add_button.clicked.connect(self._submit)
        self.cancel_button.clicked.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(QLabel(texts.CONTACT_CODE_LABEL))
        layout.addWidget(self.id_input)
        layout.addWidget(QLabel(texts.ALIAS_LABEL))
        layout.addWidget(self.alias_input)
        layout.addWidget(self.error_label)
        layout.addLayout(_buttons(self.cancel_button, self.add_button))
        fix_size_to_content(self)

    def _submit(self) -> None:
        text = self.id_input.text().strip()
        if not text:
            self.error_label.setText(texts.EMPTY_CONTACT_INPUT)
            return
        self.error_label.clear()
        self.add_button.setEnabled(False)
        self.submitted.emit(text, self.alias_input.text().strip() or None)

    def show_error(self, text: str) -> None:
        self.error_label.setText(text)
        self.add_button.setEnabled(True)


class RenameDialog(_Dialog):
    """Edits the local alias of a contact. Emits `renamed(alias or None)`."""

    renamed = Signal(object)

    def __init__(self, current: str | None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(texts.RENAME_TITLE)
        self.alias_input = QLineEdit(current or "")
        self.alias_input.setMinimumWidth(ALIAS_INPUT_WIDTH)
        self.save_button = QPushButton(texts.SAVE_BUTTON)
        self.save_button.setDefault(True)
        self.cancel_button = QPushButton(texts.CANCEL_BUTTON)
        self.save_button.clicked.connect(self._save)
        self.cancel_button.clicked.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.alias_input)
        layout.addLayout(_buttons(self.cancel_button, self.save_button))
        fix_size_to_content(self)

    def _save(self) -> None:
        self.renamed.emit(self.alias_input.text().strip() or None)
        self.accept()


class VerifyDialog(_Dialog):
    """Shows both fingerprints side by side. Emits `verified(bool)`."""

    verified = Signal(bool)

    def __init__(self, my_id: str, contact: Contact, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(texts.VERIFY_TITLE)
        info = QLabel(texts.VERIFY_INFO)
        info.setWordWrap(True)
        info.setMinimumWidth(VERIFY_TEXT_WIDTH)
        self.my_fingerprint_label = QLabel(fingerprint(my_id))
        self.contact_fingerprint_label = QLabel(fingerprint(contact.user_id))
        for label in (self.my_fingerprint_label, self.contact_fingerprint_label):
            label.setStyleSheet(f"{MONOSPACE} font-size: 12pt;")
        self.match_button = QPushButton(texts.VERIFY_MATCH_BUTTON)
        self.mismatch_button = QPushButton(texts.VERIFY_MISMATCH_BUTTON)
        self.match_button.clicked.connect(lambda: self._answer(True))
        self.mismatch_button.clicked.connect(lambda: self._answer(False))
        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(QLabel(texts.MY_FINGERPRINT_LABEL))
        layout.addWidget(self.my_fingerprint_label)
        layout.addWidget(QLabel(texts.CONTACT_FINGERPRINT_LABEL))
        layout.addWidget(self.contact_fingerprint_label)
        layout.addLayout(_buttons(self.mismatch_button, self.match_button))
        fix_size_to_content(self)

    def _answer(self, matches: bool) -> None:
        self.verified.emit(matches)
        self.accept()


class SettingsDialog(_Dialog):
    """My short code, fingerprint, look, server address, blocked contacts and the backup.

    The full ID is never shown: the user shares only the short code (it is derived from the ID,
    so it is always the same; the server only has to know it, see Messenger.share_code).
    """

    share_code_requested = Signal()
    auto_renew_changed = Signal(bool)
    server_change_requested = Signal(str)
    unblock_requested = Signal(str)
    theme_changed = Signal(str)
    backup_requested = Signal()

    def __init__(
        self,
        my_id: str,
        my_code: str,
        code_active_until: float | None,
        auto_renew: bool,
        server_url: str,
        blocked: list[Contact],
        theme: str = THEMES[0],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(texts.SETTINGS_TITLE)
        self.setMinimumWidth(560)

        self.code_label = QLabel(my_code)
        self.code_label.setStyleSheet(f"{MONOSPACE} font-size: 16pt; font-weight: bold;")
        self.code_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.copy_button = QPushButton(texts.COPY_BUTTON)
        self.copy_button.clicked.connect(self._copy_code)
        code_row = QHBoxLayout()
        code_row.addWidget(self.code_label, stretch=1)
        code_row.addWidget(self.copy_button)

        self.code_status_label = QLabel()
        self.code_status_label.setWordWrap(True)
        self.share_code_button = QPushButton(texts.ACTIVATE_CODE_BUTTON)
        self.share_code_button.clicked.connect(self._request_code)
        status_row = QHBoxLayout()
        status_row.addWidget(self.code_status_label, stretch=1)
        status_row.addWidget(self.share_code_button)
        self.auto_renew_checkbox = QCheckBox(texts.AUTO_RENEW_CHECKBOX)
        self.auto_renew_checkbox.setChecked(auto_renew)
        self.auto_renew_checkbox.toggled.connect(self.auto_renew_changed)
        auto_renew_info = QLabel(texts.AUTO_RENEW_INFO)
        auto_renew_info.setWordWrap(True)
        self.show_code_status(code_active_until)

        self.fingerprint_label = QLabel(fingerprint(my_id))
        self.fingerprint_label.setStyleSheet(f"{MONOSPACE} font-size: 12pt;")

        self.server_input = QLineEdit(server_url)
        self.server_button = QPushButton(texts.SERVER_SAVE_BUTTON)
        self.server_button.clicked.connect(self._change_server)
        server_row = QHBoxLayout()
        server_row.addWidget(self.server_input)
        server_row.addWidget(self.server_button)

        self.blocked_list = QListWidget()
        self.blocked_list.setMinimumHeight(80)
        self.unblock_button = QPushButton(texts.UNBLOCK_BUTTON)
        self.unblock_button.clicked.connect(self._unblock)
        self.set_blocked(blocked)

        self.theme_combo = QComboBox()
        for value in THEMES:
            self.theme_combo.addItem(texts.THEME_NAMES[value], value)
        self.theme_combo.setCurrentIndex(THEMES.index(theme) if theme in THEMES else 0)
        self.theme_combo.currentIndexChanged.connect(
            lambda i: self.theme_changed.emit(self.theme_combo.itemData(i))
        )
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel(texts.THEME_LABEL))
        theme_row.addWidget(self.theme_combo)
        theme_row.addStretch()

        backup_info = QLabel(texts.BACKUP_INFO)
        backup_info.setWordWrap(True)
        self.backup_button = QPushButton(texts.BACKUP_BUTTON)
        self.backup_button.clicked.connect(self.backup_requested)

        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        self.close_button = QPushButton(texts.CLOSE_BUTTON)
        self.close_button.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(texts.MY_CODE_LABEL))
        layout.addLayout(code_row)
        layout.addLayout(status_row)
        layout.addWidget(self.auto_renew_checkbox)
        layout.addWidget(auto_renew_info)
        layout.addWidget(QLabel(texts.MY_FINGERPRINT_LABEL))
        layout.addWidget(self.fingerprint_label)
        layout.addLayout(theme_row)
        layout.addWidget(QLabel(texts.SERVER_LABEL))
        layout.addLayout(server_row)
        layout.addWidget(QLabel(texts.BLOCKED_LABEL))
        layout.addWidget(self.blocked_list)
        layout.addLayout(_buttons(self.unblock_button))
        layout.addWidget(QLabel(texts.BACKUP_LABEL))
        layout.addWidget(backup_info)
        layout.addLayout(_buttons(self.backup_button))
        layout.addWidget(self.message_label)
        layout.addLayout(_buttons(self.close_button))

    def set_blocked(self, blocked: list[Contact]) -> None:
        self.blocked_list.clear()
        for contact in blocked:
            item = QListWidgetItem(contact_name(contact))
            item.setData(USER_ID_ROLE, contact.user_id)
            self.blocked_list.addItem(item)
        self.unblock_button.setEnabled(bool(blocked))

    def show_code_status(self, active_until: float | None) -> None:
        """'Works until 15.01 14:30' or 'switched off'."""
        if active_until is None:
            self.code_status_label.setText(texts.CODE_INACTIVE)
        else:
            when = datetime.fromtimestamp(active_until).strftime(TIME_FORMAT)
            self.code_status_label.setText(texts.CODE_ACTIVE.format(when=when))
        self.share_code_button.setEnabled(True)

    def show_message(self, text: str, is_error: bool = False) -> None:
        self.message_label.setStyleSheet(f"color: {error_color()};" if is_error else "")
        self.message_label.setText(text)
        self.share_code_button.setEnabled(True)

    def _copy_code(self) -> None:
        QGuiApplication.clipboard().setText(self.code_label.text())
        self.show_message(texts.COPIED)

    def _request_code(self) -> None:
        self.share_code_button.setEnabled(False)
        self.share_code_requested.emit()

    def _change_server(self) -> None:
        url = self.server_input.text().strip()
        url_error = texts.server_url_error(url)
        if url_error:
            self.show_message(url_error, is_error=True)
            return
        self.server_change_requested.emit(url)

    def _unblock(self) -> None:
        item = self.blocked_list.currentItem() or self.blocked_list.item(0)
        if item is not None:
            self.unblock_requested.emit(item.data(USER_ID_ROLE))


class ProfileDialog(_Dialog):
    """My display name and avatar. Emits `saved(name or None, avatar or None)`."""

    saved = Signal(object, object)

    def __init__(self, display_name: str | None, avatar: bytes | None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(texts.PROFILE_TITLE)
        self.avatar = avatar
        info = QLabel(texts.PROFILE_INFO)
        info.setWordWrap(True)
        self.name_input = QLineEdit(display_name or "")
        self.name_input.setMaxLength(MAX_DISPLAY_NAME_LENGTH)
        self.name_input.setMinimumWidth(NAME_INPUT_WIDTH)  # sets the width of the whole window
        self.avatar_label = QLabel()
        self.avatar_label.setFixedSize(PROFILE_AVATAR_SIZE, PROFILE_AVATAR_SIZE)
        self.choose_button = QPushButton(texts.CHOOSE_AVATAR_BUTTON)
        self.choose_button.clicked.connect(self.choose_avatar)
        self.remove_button = QPushButton(texts.REMOVE_AVATAR_BUTTON)
        self.remove_button.clicked.connect(self.remove_avatar)
        avatar_buttons = QVBoxLayout()
        avatar_buttons.addWidget(self.choose_button)
        avatar_buttons.addWidget(self.remove_button)
        avatar_buttons.addStretch()
        avatar_row = QHBoxLayout()
        avatar_row.addWidget(self.avatar_label)
        avatar_row.addLayout(avatar_buttons)
        avatar_row.addStretch()
        self.error_label = _error_label()
        self.save_button = QPushButton(texts.SAVE_BUTTON)
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._save)
        self.cancel_button = QPushButton(texts.CANCEL_BUTTON)
        self.cancel_button.clicked.connect(self.reject)
        self.name_input.textChanged.connect(lambda _text: self._show_avatar())

        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(QLabel(texts.DISPLAY_NAME_LABEL))
        layout.addWidget(self.name_input)
        layout.addLayout(avatar_row)
        layout.addWidget(self.error_label)
        layout.addLayout(_buttons(self.cancel_button, self.save_button))
        fix_size_to_content(self)
        self._show_avatar()

    def _show_avatar(self) -> None:
        image = read_avatar(self.avatar) if self.avatar else None
        name = self.name_input.text().strip() or "?"
        self.avatar_label.setPixmap(round_avatar(image, name, PROFILE_AVATAR_SIZE))
        self.remove_button.setEnabled(self.avatar is not None)

    def choose_avatar(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, texts.CHOOSE_AVATAR_TITLE, "", texts.IMAGE_FILTER
        )
        if path:
            self.set_avatar_from_file(Path(path))

    def set_avatar_from_file(self, path: Path) -> None:
        """Cut the picture to a small square JPEG and show it (sent only after "Zapisz")."""
        try:
            if path.stat().st_size > MAX_AVATAR_SOURCE_BYTES:
                raise InvalidImage("File too big.")
            self.avatar = make_avatar(path.read_bytes())
        except (OSError, InvalidImage):
            self.error_label.setText(texts.error_text(InvalidImage()))
            return
        self.error_label.clear()
        self._show_avatar()

    def remove_avatar(self) -> None:
        self.avatar = None
        self._show_avatar()

    def _save(self) -> None:
        name = self.name_input.text().strip() or None
        if name is not None and not is_valid_display_name(name):
            self.error_label.setText(texts.INVALID_DISPLAY_NAME)
            return
        self.save_button.setEnabled(False)
        self.saved.emit(name, self.avatar)

    def show_error(self, text: str) -> None:
        self.error_label.setText(text)
        self.save_button.setEnabled(True)


# --- Backup (stage 7) ---


def _warning_label() -> QLabel:
    """The 'one computer at a time' warning shown when saving and when restoring a backup."""
    label = QLabel("⚠ " + texts.ONE_COMPUTER_WARNING)
    label.setWordWrap(True)
    label.setStyleSheet("font-weight: bold;")
    return label


def _secret_input() -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    field.setMinimumWidth(BACKUP_INPUT_WIDTH)
    return field


def default_backup_name(today: date | None = None) -> str:
    return texts.BACKUP_DEFAULT_NAME.format(date=(today or date.today()).isoformat())


class BackupDialog(_Dialog):
    """Asks for the backup password (twice) and where to save the file.

    Emits `save_requested(path, password)`; the main window saves in the worker thread and
    reports back with accept() or show_error().
    """

    save_requested = Signal(str, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.saved_path: str | None = None
        self.setWindowTitle(texts.BACKUP_TITLE)
        info = QLabel(texts.BACKUP_DIALOG_INFO)
        info.setWordWrap(True)
        self.warning_label = _warning_label()
        self.password_input = _secret_input()
        self.repeat_input = _secret_input()
        form = QFormLayout()
        form.addRow(texts.BACKUP_KEY_LABEL, self.password_input)
        form.addRow(texts.BACKUP_KEY_REPEAT_LABEL, self.repeat_input)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.save_button = QPushButton(texts.BACKUP_SAVE_BUTTON)
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.choose_file_and_save)
        self.cancel_button = QPushButton(texts.CANCEL_BUTTON)
        self.cancel_button.clicked.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(self.warning_label)
        layout.addLayout(form)
        layout.addWidget(self.status_label)
        layout.addLayout(_buttons(self.cancel_button, self.save_button))
        fix_size_to_content(self)

    def problem(self) -> str | None:
        """What is wrong with the typed passwords, or None."""
        if not is_valid_backup_password(self.password_input.text()):
            return texts.BACKUP_KEY_TOO_SHORT
        if self.password_input.text() != self.repeat_input.text():
            return texts.PASSWORDS_DIFFER
        return None

    def choose_file_and_save(self) -> None:
        problem = self.problem()
        if problem:
            self.show_error(problem)
            return
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        path, _filter = QFileDialog.getSaveFileName(
            self,
            texts.BACKUP_FILE_TITLE,
            str(Path(folder) / default_backup_name()),
            texts.BACKUP_FILE_FILTER,
        )
        if path:
            self.save_to(path)

    def save_to(self, path: str) -> None:
        """Ask for the backup to be written to `path` (the passwords must be valid)."""
        if self.problem():
            return
        if not path.lower().endswith(BACKUP_EXTENSION):
            path += BACKUP_EXTENSION
        self.saved_path = path
        self._set_busy(True)
        self.status_label.setStyleSheet("")
        self.status_label.setText(texts.BACKUP_SAVING)
        self.save_requested.emit(path, self.password_input.text())

    def show_error(self, text: str) -> None:
        self._set_busy(False)
        self.status_label.setStyleSheet(f"color: {error_color()};")
        self.status_label.setText(text)

    def _set_busy(self, busy: bool) -> None:
        for widget in (
            self.save_button,
            self.cancel_button,
            self.password_input,
            self.repeat_input,
        ):
            widget.setEnabled(not busy)

    def reject(self) -> None:
        if self.save_button.isEnabled():  # not while the backup is being written
            super().reject()


class BackgroundCall(QThread):
    """Runs one function outside the window's thread and reports its result or exception."""

    succeeded = Signal(object)
    failed = Signal(object)

    def __init__(self, function: Callable[[], object], parent=None) -> None:
        super().__init__(parent)
        self._function = function

    def run(self) -> None:
        try:
            result = self._function()
        except Exception as error:  # reported to the window, which shows a Polish text
            self.failed.emit(error)
        else:
            self.succeeded.emit(result)


class RestoreDialog(_Dialog):
    """Rebuilds the account from a backup file on a new computer.

    Restoring takes a few seconds (the backup key costs 1 GB and ~3 s on purpose), so it runs in
    a background thread while the window shows what is happening. Emits `restored(Messenger)`.
    """

    restored = Signal(object)

    def __init__(self, db_path: Path, kdf: KdfLimits | None = None, parent=None) -> None:
        super().__init__(parent)
        self._db_path = db_path
        self._kdf = kdf
        self._call: BackgroundCall | None = None
        self.setWindowTitle(texts.RESTORE_TITLE)
        info = QLabel(texts.RESTORE_INFO)
        info.setWordWrap(True)
        self.warning_label = _warning_label()
        self.file_input = QLineEdit()
        self.file_input.setReadOnly(True)
        self.file_input.setMinimumWidth(BACKUP_INPUT_WIDTH - 100)
        self.choose_button = QPushButton(texts.RESTORE_CHOOSE_BUTTON)
        self.choose_button.clicked.connect(self.choose_file)
        file_row = QHBoxLayout()
        file_row.addWidget(self.file_input, stretch=1)
        file_row.addWidget(self.choose_button)
        self.backup_password_input = _secret_input()
        self.password_input = _secret_input()
        self.repeat_input = _secret_input()
        form = QFormLayout()
        form.addRow(texts.RESTORE_FILE_LABEL, file_row)
        form.addRow(texts.BACKUP_KEY_LABEL, self.backup_password_input)
        form.addRow(texts.RESTORE_NEW_KEY_LABEL, self.password_input)
        form.addRow(texts.RESTORE_NEW_KEY_REPEAT_LABEL, self.repeat_input)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.restore_button = QPushButton(texts.RESTORE_BUTTON)
        self.restore_button.setDefault(True)
        self.restore_button.clicked.connect(self.submit)
        self.cancel_button = QPushButton(texts.CANCEL_BUTTON)
        self.cancel_button.clicked.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(self.warning_label)
        layout.addLayout(form)
        layout.addWidget(self.status_label)
        layout.addLayout(_buttons(self.cancel_button, self.restore_button))
        fix_size_to_content(self)

    def choose_file(self) -> None:
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        path, _filter = QFileDialog.getOpenFileName(
            self, texts.RESTORE_FILE_TITLE, folder, texts.BACKUP_FILE_FILTER
        )
        if path:
            self.file_input.setText(path)

    def problem(self) -> str | None:
        if not self.file_input.text():
            return texts.RESTORE_NO_FILE
        if not is_valid_backup_password(self.backup_password_input.text()):
            return texts.BACKUP_KEY_TOO_SHORT
        if len(self.password_input.text()) < MIN_PASSWORD_LENGTH:
            return texts.PASSWORD_TOO_SHORT.format(n=MIN_PASSWORD_LENGTH)
        if self.password_input.text() != self.repeat_input.text():
            return texts.PASSWORDS_DIFFER
        return None

    def submit(self) -> None:
        problem = self.problem()
        if problem:
            self.show_error(problem)
            return
        backup_path = Path(self.file_input.text())
        backup_password = self.backup_password_input.text()
        password = self.password_input.text()
        self._set_busy(True)
        self.status_label.setStyleSheet("")
        self.status_label.setText(texts.RESTORING)
        self._call = BackgroundCall(
            lambda: restore_account(
                self._db_path, backup_path, backup_password, password, self._kdf
            ),
            self,
        )
        self._call.succeeded.connect(self._on_restored)
        self._call.failed.connect(self._on_failed)
        self._call.start()

    def is_busy(self) -> bool:
        return self._call is not None and self._call.isRunning()

    def _on_restored(self, result: object) -> None:
        self._wait_for_thread()
        messenger, _summary = result if isinstance(result, tuple) else (result, None)
        self.accept()
        self.restored.emit(messenger)

    def _on_failed(self, error: object) -> None:
        self._wait_for_thread()
        self.backup_password_input.clear()
        self.show_error(texts.error_text(error if isinstance(error, Exception) else Exception()))

    def _wait_for_thread(self) -> None:
        if self._call is not None:
            self._call.wait()
            self._call = None

    def show_error(self, text: str) -> None:
        self._set_busy(False)
        self.status_label.setStyleSheet(f"color: {error_color()};")
        self.status_label.setText(text)

    def _set_busy(self, busy: bool) -> None:
        for widget in (
            self.choose_button,
            self.backup_password_input,
            self.password_input,
            self.repeat_input,
            self.restore_button,
            self.cancel_button,
        ):
            widget.setEnabled(not busy)

    def reject(self) -> None:
        if not self.is_busy():  # the thread must finish before the window goes away
            super().reject()
