"""Starting the desktop app: the start window first, then the main window."""

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from client.core.config import SYNC_INTERVAL_MS, prepare_db_path
from client.core.messenger import Messenger
from client.core.storage import KdfLimits
from client.gui import texts
from client.gui.icons import app_icon
from client.gui.main_window import MainWindow
from client.gui.start_window import StartWindow
from client.gui.theme import THEME_SYSTEM, apply_theme


class App:
    """Keeps the open windows alive and switches from the start window to the main one."""

    def __init__(
        self,
        path: Path | None = None,
        kdf: KdfLimits | None = None,
        sync_interval_ms: int = SYNC_INTERVAL_MS,
    ) -> None:
        """`kdf` and `sync_interval_ms` exist so that tests can run faster."""
        self._sync_interval_ms = sync_interval_ms
        self._kdf = kdf
        self.start_window = StartWindow(path or prepare_db_path(), kdf=kdf)
        self.start_window.opened.connect(self._open_main)
        self.main_window: MainWindow | None = None

    def show(self) -> None:
        self.start_window.show()

    def _open_main(self, messenger: Messenger) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, messenger.theme)  # the user's choice, read from the unlocked store
        self.main_window = MainWindow(messenger, self._sync_interval_ms, backup_kdf=self._kdf)
        self.main_window.show()
        self.start_window.close()


def run(argv: list[str] | None = None) -> int:
    """Run the app until the last window is closed. Returns the exit code."""
    qt_app = QApplication(argv if argv is not None else sys.argv)
    qt_app.setApplicationName(texts.APP_TITLE)
    qt_app.setWindowIcon(app_icon())
    apply_theme(qt_app, THEME_SYSTEM)  # the real choice is in the store, still locked here
    app = App()
    app.show()
    return qt_app.exec()
