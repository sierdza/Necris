"""Background thread that talks to the server, so the window never freezes.

Every operation that may touch the network (sync, sending, adding a contact by code...) runs in
one worker thread, one at a time, in the order requested. The window asks for an operation with
`MessengerWorker.submit(name, *args)` and gets the outcome back through Qt signals, which Qt
delivers in the window's thread. Reading the local database (lists of contacts and messages)
happens directly in the window's thread; LocalStore is protected by a lock.
"""

from typing import Any

from PySide6.QtCore import QObject, QThread, Signal, Slot

from client.core.api import ServerError
from client.core.messenger import Messenger, MessengerError
from client.core.storage import StorageError
from client.gui.texts import error_text

# Messenger methods the window is allowed to run in the background.
ALLOWED_OPERATIONS = frozenset(
    {
        "sync",
        "send_text",
        "send_file",
        "send_post",
        "set_profile",
        "add_contact",
        "share_code",
        "accept_request",
        "block",
        "unblock",
        "set_alias",
        "set_verified",
        "delete_conversation",
        "mark_read",
        "set_auto_renew_code",
        "set_theme",
        "change_server",
        "save_backup",
    }
)


class _Runner(QObject):
    done = Signal(str, object)  # operation, result
    failed = Signal(str, str)  # operation, Polish error text

    def __init__(self, messenger: Messenger) -> None:
        super().__init__()
        self._messenger = messenger

    @Slot(str, tuple)
    def run(self, operation: str, args: tuple) -> None:
        try:
            result = getattr(self._messenger, operation)(*args)
        except (MessengerError, ServerError, StorageError) as error:
            self.failed.emit(operation, error_text(error))
        except Exception as error:
            # The worker thread must survive any unexpected error; the user sees a generic text.
            self.failed.emit(operation, error_text(error))
        else:
            self.done.emit(operation, result)


class MessengerWorker(QObject):
    """Owns the worker thread. Create it in the GUI thread."""

    done = Signal(str, object)
    failed = Signal(str, str)
    _request = Signal(str, tuple)

    def __init__(self, messenger: Messenger) -> None:
        super().__init__()
        self._thread = QThread()
        self._runner = _Runner(messenger)
        self._runner.moveToThread(self._thread)
        self._request.connect(self._runner.run)
        self._runner.done.connect(self.done)
        self._runner.failed.connect(self.failed)
        self._thread.start()

    def submit(self, operation: str, *args: Any) -> None:
        """Queue an operation; the result arrives later via `done` or `failed`."""
        if operation not in ALLOWED_OPERATIONS:
            raise ValueError(f"Operation not allowed in background: {operation}")
        self._request.emit(operation, args)

    def stop(self) -> None:
        """Finish the current operation and stop the thread."""
        self._thread.quit()
        self._thread.wait()
