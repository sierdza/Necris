"""Start window: create an account on first run, otherwise ask for the password.

On first run the user can instead restore the account from a backup ("Mam kopię zapasową").

On first run the user also enters the server address (no address is built into the app).
Deriving the key from the password takes about 0.4 s (Argon2id, see storage.py); the window
shows a busy cursor for that moment instead of using a thread, which keeps this window simple.
"""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from client.core.config import MIN_PASSWORD_LENGTH, SERVER_URL_HINT
from client.core.messenger import Messenger
from client.core.session import create_account, unlock_account
from client.core.storage import KdfLimits, LocalStore, StorageError
from client.gui import texts
from client.gui.dialogs import RestoreDialog
from client.gui.theme import error_color
from client.gui.widgets import fix_size_to_content, keep_minimum_size_fitted

FIELD_WIDTH = 380  # width of the input fields; sets the width of the whole window


class StartWindow(QWidget):
    """Emits `opened(Messenger)` once the account is created or unlocked."""

    opened = Signal(object)

    def __init__(self, db_path: Path, kdf: KdfLimits | None = None) -> None:
        super().__init__()
        self._db_path = db_path
        self._kdf = kdf
        self.is_setup = not LocalStore.exists(db_path)
        self.setWindowTitle(texts.APP_TITLE)
        keep_minimum_size_fitted(self)

        self.title_label = QLabel(texts.SETUP_TITLE if self.is_setup else texts.UNLOCK_TITLE)
        self.title_label.setStyleSheet("font-size: 16pt; font-weight: bold;")
        self.title_label.setWordWrap(True)
        self.info_label = QLabel(texts.SETUP_INFO)
        self.info_label.setWordWrap(True)
        self.info_label.setVisible(self.is_setup)

        self.server_input = QLineEdit()
        self.server_input.setPlaceholderText(SERVER_URL_HINT)
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.repeat_input = QLineEdit()
        self.repeat_input.setEchoMode(QLineEdit.EchoMode.Password)
        for field in (self.server_input, self.password_input, self.repeat_input):
            field.setMinimumWidth(FIELD_WIDTH)

        form = QFormLayout()
        if self.is_setup:
            form.addRow(texts.SERVER_LABEL, self.server_input)
        form.addRow(texts.PASSWORD_LABEL, self.password_input)
        if self.is_setup:
            form.addRow(texts.REPEAT_PASSWORD_LABEL, self.repeat_input)
        self.server_input.setVisible(self.is_setup)
        self.repeat_input.setVisible(self.is_setup)

        self.error_label = QLabel()
        self.error_label.setStyleSheet(f"color: {error_color()};")
        self.error_label.setWordWrap(True)
        self.submit_button = QPushButton(
            texts.CREATE_BUTTON if self.is_setup else texts.UNLOCK_BUTTON
        )
        self.submit_button.setDefault(True)
        self.submit_button.clicked.connect(self.submit)
        self.restore_link = QLabel(f'<a href="restore">{texts.RESTORE_LINK}</a>')
        self.restore_link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.restore_link.linkActivated.connect(lambda _link: self.open_restore())
        self.restore_link.setVisible(self.is_setup)
        self.restore_dialog: RestoreDialog | None = None
        self.password_input.returnPressed.connect(self.submit)
        self.repeat_input.returnPressed.connect(self.submit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.addWidget(self.title_label)
        layout.addWidget(self.info_label)
        layout.addSpacing(12)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addSpacing(12)
        bottom = QHBoxLayout()
        bottom.addWidget(self.restore_link)
        bottom.addStretch()
        bottom.addWidget(self.submit_button)
        layout.addLayout(bottom)
        fix_size_to_content(self)

    def open_restore(self) -> RestoreDialog:
        """'I have a backup': restore the account instead of creating a new one."""
        dialog = RestoreDialog(self._db_path, kdf=self._kdf, parent=self)
        dialog.restored.connect(self.opened)
        self.restore_dialog = dialog
        dialog.open()
        return dialog

    def submit(self) -> None:
        """Validate the form and create or unlock the account."""
        problem = self._validate()
        if problem:
            self.error_label.setText(problem)
            return
        self.error_label.clear()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            messenger = self._open()
        except StorageError as error:
            self.error_label.setText(texts.error_text(error))
            self.password_input.clear()
            self.repeat_input.clear()
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.opened.emit(messenger)

    def _validate(self) -> str | None:
        password = self.password_input.text()
        if not self.is_setup:
            return None if password else texts.PASSWORD_TOO_SHORT.format(n=MIN_PASSWORD_LENGTH)
        url_error = texts.server_url_error(self.server_input.text())
        if url_error:
            return url_error
        if len(password) < MIN_PASSWORD_LENGTH:
            return texts.PASSWORD_TOO_SHORT.format(n=MIN_PASSWORD_LENGTH)
        if password != self.repeat_input.text():
            return texts.PASSWORDS_DIFFER
        return None

    def _open(self) -> Messenger:
        password = self.password_input.text()
        if self.is_setup:
            return create_account(self._db_path, password, self.server_input.text(), self._kdf)
        return unlock_account(self._db_path, password)
