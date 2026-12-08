"""Main window: side panel with conversations and requests, the open conversation on the right.

Network work (sync every 5 s, sending, adding contacts...) goes through MessengerWorker, so the
window never freezes. When an operation finishes, the window re-reads the lists from the local
database. Errors are shown in the status line at the bottom instead of pop-up boxes, which keeps
the window usable and easy to test.

Files (stage 6) are sent with the 📎 button or by dropping them on the window, and saved with a
double click or "Zapisz jako…". Pictures get a preview only in conversations with accepted
contacts: a stranger's request never makes the app decode their picture files.
"""

import mimetypes
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QSize, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QIcon,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from client.core.backup import BackupSummary
from client.core.config import SYNC_INTERVAL_MS
from client.core.media import MediaKind, media_kind
from client.core.messenger import FileTooLarge, Messenger, SyncResult, TooManyFiles
from client.core.push import PushListener
from client.core.storage import (
    Contact,
    ContactState,
    Direction,
    KdfLimits,
    StoredFile,
    StoredMessage,
)
from client.gui import texts
from client.gui.conversation import ConversationView, FileEntry, FileKind, MessageEntry
from client.gui.dialogs import (
    USER_ID_ROLE,
    AddContactDialog,
    BackupDialog,
    ProfileDialog,
    RenameDialog,
    SettingsDialog,
    VerifyDialog,
    contact_name,
)
from client.gui.icons import app_icon
from client.gui.images import PREVIEW_SIDE, is_animated, read_avatar, read_image, round_avatar
from client.gui.media import MediaProbe, ProbeResult, video_preview
from client.gui.media_viewer import VIEWABLE, MediaViewerWindow, ViewerItem
from client.gui.staged import StagedFilesBar
from client.gui.theme import apply_theme, error_color
from client.gui.widgets import ElidedLabel, keep_minimum_size_fitted
from client.gui.worker import MessengerWorker
from common.messages import (
    MAX_FILES_PER_MESSAGE,
    MAX_POST_BYTES,
    AttachedFile,
    is_valid_mime,
    post_size,
)
from common.shortcode import format_code, short_code

MIN_WIDTH, MIN_HEIGHT = 800, 600
SIDEBAR_WIDTH = 260
TIME_FORMAT = "%d.%m %H:%M"
PAGE_EMPTY, PAGE_CONVERSATION = 0, 1
TAB_CONVERSATIONS_INDEX, TAB_REQUESTS_INDEX = 0, 1
LIST_AVATAR_SIZE = 28
HEADER_AVATAR_SIZE = 40
UNKNOWN_MIME = "application/octet-stream"


def message_header(message: StoredMessage, peer_name: str, show_author: bool = False) -> str:
    """First line of a bubble: (author,) time and status.

    In a 1:1 conversation the side of the bubble already tells who wrote it, so the author is
    left out (D-68). `show_author` keeps the option for group conversations, if they ever come.
    """
    outgoing = message.direction == Direction.OUTGOING
    when = datetime.fromtimestamp(message.sent_at).strftime(TIME_FORMAT)
    status = texts.STATUS_LABELS[message.status]
    parts = [texts.YOU if outgoing else peer_name] if show_author else []
    parts += [when, status] if status else [when]
    return " · ".join(parts)


def file_label(file: StoredFile, kind: FileKind = FileKind.FILE) -> str:
    line = {FileKind.VIDEO: texts.VIDEO_LINE, FileKind.AUDIO: texts.AUDIO_LINE}.get(
        kind, texts.FILE_LINE
    )
    return line.format(name=file.name, size=texts.format_size(file.size))


@dataclass(frozen=True)
class MediaInfo:
    """How one received or sent file is shown (worked out once, then kept in memory)."""

    kind: FileKind
    preview: QPixmap | None = None
    duration_ms: int = -1


def message_line(message: StoredMessage, peer_name: str, show_author: bool = False) -> str:
    """The whole message as text: header line, then the text and one line per file."""
    lines = [message_header(message, peer_name, show_author)]
    if message.text:
        lines.append(message.text)
    lines += [file_label(file) for file in message.files]
    return "\n".join(lines)


class MainWindow(QMainWindow):
    # Emitted from the push listener's thread; Qt delivers it in the window's thread.
    push_received = Signal()

    def __init__(
        self,
        messenger: Messenger,
        sync_interval_ms: int = SYNC_INTERVAL_MS,
        backup_kdf: KdfLimits | None = None,
    ) -> None:
        """`backup_kdf` exists so that tests can save backups quickly."""
        super().__init__()
        self.messenger = messenger
        self._backup_kdf = backup_kdf
        self.backup_dialog: BackupDialog | None = None
        self.current_peer: str | None = None
        self.add_contact_dialog: AddContactDialog | None = None
        self.settings_dialog: SettingsDialog | None = None
        self.profile_dialog: ProfileDialog | None = None
        self._avatars: dict[tuple, QPixmap] = {}  # (user ID, profile time, size, name) -> picture
        self._media: dict[tuple[str, int], MediaInfo] = {}  # (message ID, file) -> how shown
        self.probe = MediaProbe(self)  # films and sounds: length and first frame, in the background
        self.probe.finished.connect(self._on_probed)
        self.viewer: MediaViewerWindow | None = None
        self._staged: dict[str, list[AttachedFile]] = {}  # contact -> files waiting to be sent
        self._sync_pending = False
        self._offline = False
        self._closed = False
        self._marking_read: set[str] = set()  # mark_read already sent to the worker
        self._icons = {False: app_icon(unread=False), True: app_icon(unread=True)}

        self.setWindowTitle(texts.APP_TITLE)
        self.setWindowIcon(self._icons[False])
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        self.setAcceptDrops(True)  # files dropped anywhere on the window are sent
        keep_minimum_size_fitted(self)
        self._build_sidebar()
        self._build_conversation()
        central = QWidget()
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.sidebar)
        row.addWidget(self.pages, stretch=1)
        self.setCentralWidget(central)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.statusBar().addWidget(self.status_label, stretch=1)

        self.worker = MessengerWorker(messenger)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.refresh()
        self.sync_timer = QTimer(self)
        self.sync_timer.timeout.connect(self.sync_now)
        self.sync_timer.start(sync_interval_ms)  # safety net if the push channel is down
        self.sync_now()
        self.push_received.connect(self.sync_now)
        self.push_listener = PushListener(messenger.open_push, self.push_received.emit)
        self.push_listener.start()

    # --- Building the window ---

    def _build_sidebar(self) -> None:
        self.sidebar = QFrame()
        self.sidebar.setFixedWidth(SIDEBAR_WIDTH)
        self.sidebar.setFrameShape(QFrame.Shape.StyledPanel)
        self.conversation_list = QListWidget()
        self.request_list = QListWidget()
        self.tabs = QTabWidget()
        self.tabs.addTab(self.conversation_list, texts.TAB_CONVERSATIONS)
        self.tabs.addTab(self.request_list, texts.TAB_REQUESTS.format(n=0))
        for widget in (self.conversation_list, self.request_list):
            # Long names are shortened in the middle ("Bartłomiej Zb…ości (12)") instead of
            # adding a horizontal scroll bar, so the unread counter at the end stays visible.
            widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            widget.setTextElideMode(Qt.TextElideMode.ElideMiddle)
            widget.setIconSize(QSize(LIST_AVATAR_SIZE, LIST_AVATAR_SIZE))
            widget.itemClicked.connect(self._on_item_clicked)
            widget.currentItemChanged.connect(self._on_item_clicked)
        self.add_contact_button = QPushButton(texts.ADD_CONTACT_BUTTON)
        self.add_contact_button.clicked.connect(self.open_add_contact)
        self.settings_button = QPushButton(texts.SETTINGS_BUTTON)
        self.settings_button.clicked.connect(self.open_settings)
        self.profile_button = QPushButton(texts.PROFILE_BUTTON)
        self.profile_button.clicked.connect(self.open_profile)
        bottom = QHBoxLayout()
        bottom.addWidget(self.profile_button)
        bottom.addWidget(self.settings_button)
        layout = QVBoxLayout(self.sidebar)
        layout.addWidget(self.add_contact_button)
        layout.addWidget(self.tabs, stretch=1)
        layout.addLayout(bottom)

    def _build_conversation(self) -> None:
        self.pages = QStackedWidget()
        self.empty_label = QLabel(texts.NO_CONVERSATION)
        self.empty_label.setWordWrap(True)
        empty_page = QWidget()
        QVBoxLayout(empty_page).addWidget(self.empty_label)
        self.pages.addWidget(empty_page)

        self.peer_avatar_label = QLabel()
        self.peer_avatar_label.setFixedSize(HEADER_AVATAR_SIZE, HEADER_AVATAR_SIZE)
        self.peer_name_label = ElidedLabel()  # a long alias ends with "…"
        self.peer_name_label.setStyleSheet("font-size: 13pt; font-weight: bold;")
        self.verified_label = QLabel()
        self.options_button = QToolButton()
        self.options_button.setText(texts.CONVERSATION_MENU)
        self.options_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.options_button)
        self.rename_action = menu.addAction(texts.MENU_RENAME, self.open_rename)
        self.verify_action = menu.addAction(texts.MENU_VERIFY, self.open_verify)
        self.delete_action = menu.addAction(
            texts.MENU_DELETE_CONVERSATION, self.delete_current_conversation
        )
        self.block_action = menu.addAction(texts.MENU_BLOCK, self.block_current)
        self.options_button.setMenu(menu)
        header = QHBoxLayout()
        header.addWidget(self.peer_avatar_label)
        header.addWidget(self.peer_name_label, stretch=1)
        header.addWidget(self.verified_label)
        header.addWidget(self.options_button)

        self.request_box = QFrame()
        self.request_box.setFrameShape(QFrame.Shape.StyledPanel)
        request_info = QLabel(texts.REQUEST_INFO)
        request_info.setWordWrap(True)
        self.request_profile_label = QLabel()
        self.request_profile_label.setWordWrap(True)
        self.request_profile_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.accept_button = QPushButton(texts.ACCEPT_BUTTON)
        self.accept_button.clicked.connect(self.accept_current)
        self.reject_button = QPushButton(texts.REJECT_BUTTON)
        self.reject_button.clicked.connect(self.block_current)
        request_layout = QVBoxLayout(self.request_box)
        request_layout.addWidget(request_info)
        request_layout.addWidget(self.request_profile_label)
        request_buttons = QHBoxLayout()
        request_buttons.addStretch()
        request_buttons.addWidget(self.reject_button)
        request_buttons.addWidget(self.accept_button)
        request_layout.addLayout(request_buttons)

        self.conversation = ConversationView()
        self.conversation.file_clicked.connect(self.open_attachment)
        self.conversation.file_menu_requested.connect(self._show_file_menu)

        self.message_input = QLineEdit()
        self.message_input.setPlaceholderText(texts.MESSAGE_PLACEHOLDER)
        self.message_input.returnPressed.connect(self.send_current)
        self.message_input.setAcceptDrops(False)  # a dropped file is attached, not pasted
        self.staged_bar = StagedFilesBar()
        self.staged_bar.remove_requested.connect(self.remove_staged)
        self.attach_button = QToolButton()
        self.attach_button.setText(texts.ATTACH_BUTTON)
        self.attach_button.setToolTip(texts.ATTACH_TOOLTIP)
        self.attach_button.clicked.connect(self.choose_file)
        self.send_button = QPushButton(texts.SEND_BUTTON)
        self.send_button.clicked.connect(self.send_current)
        self.input_row = QWidget()
        input_layout = QHBoxLayout(self.input_row)
        input_layout.setContentsMargins(0, 0, 0, 0)
        input_layout.addWidget(self.attach_button)
        input_layout.addWidget(self.message_input, stretch=1)
        input_layout.addWidget(self.send_button)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addLayout(header)
        layout.addWidget(self.request_box)
        layout.addWidget(self.conversation, stretch=1)
        layout.addWidget(self.staged_bar)
        layout.addWidget(self.input_row)
        self.pages.addWidget(page)

    # --- Showing data ---

    def refresh(self) -> None:
        """Re-read contacts, requests and the open conversation from the local database."""
        contacts = self.messenger.contacts()
        requests = self.messenger.requests()
        self._fill_list(self.conversation_list, contacts)
        self._fill_list(self.request_list, requests)
        self.tabs.setTabText(TAB_REQUESTS_INDEX, texts.TAB_REQUESTS.format(n=len(requests)))
        self._show_conversation()
        self._show_unread_total(sum(c.unread for c in contacts + requests))

    def _show_unread_total(self, total: int) -> None:
        """Window title "(n) Necris" and the icon with a red dot (seen on the taskbar)."""
        self.unread_total = total
        self.setWindowTitle(texts.TITLE_WITH_UNREAD.format(n=total) if total else texts.APP_TITLE)
        self.setWindowIcon(self._icons[total > 0])

    def _fill_list(self, widget: QListWidget, contacts: list[Contact]) -> None:
        widget.blockSignals(True)
        widget.clear()
        for contact in contacts:
            name = contact_name(contact)
            label = f"{name}  ✔" if contact.verified else name
            if contact.unread:
                label += texts.UNREAD_SUFFIX.format(n=contact.unread)
            item = QListWidgetItem(label)
            item.setData(USER_ID_ROLE, contact.user_id)
            avatar = QIcon()
            for mode in (QIcon.Mode.Normal, QIcon.Mode.Selected):  # no blue tint when selected
                avatar.addPixmap(self.avatar_pixmap(contact, LIST_AVATAR_SIZE), mode)
            item.setIcon(avatar)
            if contact.unread:
                font = QFont(item.font())
                font.setBold(True)
                item.setFont(font)
            widget.addItem(item)
            if contact.user_id == self.current_peer:
                widget.setCurrentItem(item)
        widget.blockSignals(False)

    def avatar_pixmap(self, contact: Contact, size: int) -> QPixmap:
        """The contact's picture (checked: small PNG/JPEG), or the first letter of their name."""
        key = (contact.user_id, contact.profile_at, size, contact_name(contact))
        if key not in self._avatars:
            image = None
            if contact.has_avatar:
                data = self.messenger.avatar(contact.user_id)
                image = read_avatar(data) if data else None
            self._avatars[key] = round_avatar(image, contact_name(contact), size)
        return self._avatars[key]

    def _show_conversation(self) -> None:
        contact = self.messenger.contact(self.current_peer) if self.current_peer else None
        if contact is None or contact.state == ContactState.BLOCKED:
            self.current_peer = None
            self.pages.setCurrentIndex(PAGE_EMPTY)
            return
        if contact.unread and self.is_reading():
            self._mark_read(contact.user_id)
        is_request = contact.state == ContactState.REQUEST
        name = contact_name(contact)
        self.peer_name_label.setText(name)
        self.peer_avatar_label.setPixmap(self.avatar_pixmap(contact, HEADER_AVATAR_SIZE))
        code = format_code(short_code(contact.user_id))
        self.request_profile_label.setText(
            texts.REQUEST_PROFILE_NOTE.format(name=contact.display_name, code=code)
            if contact.display_name
            else texts.REQUEST_NO_PROFILE_NOTE.format(code=code)
        )
        self.verified_label.setText(
            texts.VERIFIED_BADGE if contact.verified else texts.NOT_VERIFIED_BADGE
        )
        self.verified_label.setVisible(not is_request)
        self.options_button.setVisible(not is_request)
        self.request_box.setVisible(is_request)
        self.input_row.setVisible(not is_request)
        entries = [
            self._entry(message, name, previews=not is_request)  # no previews from strangers
            for message in self.messenger.messages(contact.user_id)
        ]
        self.conversation.show_messages(contact.user_id, entries)
        self.staged_bar.set_files(self._staged.get(contact.user_id, []))
        self.pages.setCurrentIndex(PAGE_CONVERSATION)
        viewer = self.viewer
        if viewer is not None and viewer.isVisible() and viewer.current is not None:
            shown = self.messenger.message(viewer.current.message_id)
            if shown is not None and shown.peer_id == contact.user_id and not is_request:
                viewer.update_items(self._viewer_items(contact.user_id))  # new files join

    def _entry(self, message: StoredMessage, peer_name: str, previews: bool) -> MessageEntry:
        files = tuple(self._file_entry(message, i, previews) for i in range(len(message.files)))
        return MessageEntry(
            id=message.id,
            outgoing=message.direction == Direction.OUTGOING,
            header=message_header(message, peer_name),
            text=message.text,
            files=files,
        )

    def _file_entry(self, message: StoredMessage, index: int, previews: bool) -> FileEntry:
        """No previews, films, sounds or animations from strangers (D-53, stage 10)."""
        file = message.files[index]
        info = self._media_info(message, index) if previews else MediaInfo(FileKind.FILE)
        message_id = message.id
        return FileEntry(
            index,
            file_label(file, info.kind),
            info.preview,
            info.kind,
            info.duration_ms,
            load=lambda: self.messenger.attachment(message_id, index),
        )

    def _media_info(self, message: StoredMessage, index: int) -> MediaInfo:
        """Recognise a file by its content: picture, animated GIF, film, sound or other."""
        key = (message.id, index)
        if key not in self._media:
            data = self.messenger.attachment(message.id, index)
            info = MediaInfo(FileKind.FILE)
            image = read_image(data, PREVIEW_SIDE) if data else None
            if data and image is not None:
                kind = FileKind.ANIMATION if is_animated(data) else FileKind.PICTURE
                info = MediaInfo(kind, QPixmap.fromImage(image))
            elif data and (found := media_kind(data)) is not None:
                if found == MediaKind.VIDEO:
                    info = MediaInfo(FileKind.VIDEO, video_preview(None, -1, PREVIEW_SIDE))
                else:
                    info = MediaInfo(FileKind.AUDIO)
                self.probe.request(key, data, found)  # length and first frame come later
            self._media[key] = info
        return self._media[key]

    def _on_probed(self, key: tuple[str, int], result: ProbeResult | None) -> None:
        info = self._media.get(key)
        if info is None or self._closed:
            return
        if result is None:  # the decoder cannot read it: an ordinary file after all
            self._media[key] = MediaInfo(FileKind.FILE)
        elif info.kind == FileKind.VIDEO:
            preview = video_preview(result.frame, result.duration_ms, PREVIEW_SIDE)
            self._media[key] = MediaInfo(FileKind.VIDEO, preview, result.duration_ms)
        else:
            self._media[key] = MediaInfo(info.kind, None, result.duration_ms)
        message = self.messenger.message(key[0])
        if message is not None and message.peer_id == self.current_peer and not self._closed:
            self._show_conversation()

    def open_conversation(self, user_id: str) -> None:
        self.current_peer = user_id
        self.refresh()

    def is_reading(self) -> bool:
        """The open conversation counts as read only while the window is the active one."""
        return self.isActiveWindow()

    def _mark_read(self, user_id: str) -> None:
        if user_id not in self._marking_read:
            self._marking_read.add(user_id)
            self.worker.submit("mark_read", user_id)

    def _on_item_clicked(self, item: QListWidgetItem | None, *_: object) -> None:
        if item is not None:
            self.open_conversation(item.data(USER_ID_ROLE))

    def show_status(self, text: str, is_error: bool = False) -> None:
        self.status_label.setStyleSheet(f"color: {error_color()};" if is_error else "")
        self.status_label.setText(text)

    # --- Actions ---

    def sync_now(self) -> None:
        """Ask the worker to fetch new packets, unless a sync is already running."""
        if self._sync_pending:
            return
        self._sync_pending = True
        self.worker.submit("sync")

    def send_current(self) -> None:
        """Send the typed text together with the waiting files, as one message."""
        if self.current_peer is None:
            return
        text = self.message_input.text().strip()
        files = self._staged.get(self.current_peer, [])
        if not text and not files:
            return
        self.message_input.clear()
        self._staged.pop(self.current_peer, None)
        self.staged_bar.set_files([])
        self.worker.submit("send_post", self.current_peer, text, list(files))

    def choose_file(self) -> None:
        if not self._can_send_files():
            return
        paths, _filter = QFileDialog.getOpenFileNames(self, texts.CHOOSE_FILE_TITLE)
        for path in paths:
            if not self.attach_file(Path(path)):
                break

    def attach_file(self, path: Path) -> bool:
        """Add a file to the message being written (sent with Enter / "Wyślij").

        Returns False and says why in the status bar when the file cannot be added.
        """
        if not self._can_send_files() or self.current_peer is None:
            return False
        staged = self._staged.setdefault(self.current_peer, [])
        if len(staged) >= MAX_FILES_PER_MESSAGE:
            self.show_status(texts.error_text(TooManyFiles()), is_error=True)
            return False
        try:
            if path.stat().st_size + post_size("", staged) > MAX_POST_BYTES:
                self.show_status(texts.error_text(FileTooLarge()), is_error=True)
                return False
            data = path.read_bytes()
        except OSError:
            self.show_status(texts.FILE_NOT_READ, is_error=True)
            return False
        mime = mimetypes.guess_type(path.name)[0] or UNKNOWN_MIME
        if not is_valid_mime(mime):
            mime = UNKNOWN_MIME
        staged.append(AttachedFile(path.name, mime, data))
        self.staged_bar.set_files(staged)
        self.message_input.setFocus()
        return True

    def remove_staged(self, position: int) -> None:
        staged = self._staged.get(self.current_peer or "", [])
        if 0 <= position < len(staged):
            del staged[position]
            self.staged_bar.set_files(staged)

    def _can_send_files(self) -> bool:
        contact = self._current_contact()
        return contact is not None and contact.state == ContactState.CONTACT

    def save_attachment(self, message_id: str, index: int = 0) -> None:
        """Ask where to save a received (or sent) file and write it there."""
        message = self.messenger.message(message_id)
        if message is None or not 0 <= index < len(message.files):
            return
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        suggested = str(Path(folder) / message.files[index].name)
        path, _filter = QFileDialog.getSaveFileName(self, texts.SAVE_FILE_TITLE, suggested)
        if not path:
            return
        data = self.messenger.attachment(message_id, index)
        try:
            Path(path).write_bytes(data or b"")
        except OSError:
            self.show_status(texts.FILE_NOT_SAVED, is_error=True)
            return
        self.show_status(texts.FILE_SAVED.format(name=Path(path).name))

    def _show_file_menu(self, message_id: str, index: int, position: QPoint) -> None:
        menu = self.file_menu(message_id, index)
        menu.exec(position)

    def file_menu(self, message_id: str, index: int) -> QMenu:
        menu = QMenu(self)
        kind = self._kind_of(message_id, index)
        if kind in VIEWABLE:
            action = texts.PLAY_ACTION if kind == FileKind.VIDEO else texts.OPEN_ACTION
            menu.addAction(action, lambda: self.open_media(message_id, index))
        menu.addAction(texts.SAVE_AS_ACTION, lambda: self.save_attachment(message_id, index))
        return menu

    def _kind_of(self, message_id: str, index: int) -> FileKind:
        info = self._media.get((message_id, index))
        return info.kind if info is not None else FileKind.FILE

    def open_attachment(self, message_id: str, index: int = 0) -> None:
        """A click on a file: pictures, GIFs and films open in the viewer, others are saved.

        Sounds play in the bubble and do not come here; files from strangers are FILE (D-53).
        """
        if self._kind_of(message_id, index) in VIEWABLE:
            self.open_media(message_id, index)
        else:
            self.save_attachment(message_id, index)

    def open_media(self, message_id: str, index: int = 0) -> MediaViewerWindow | None:
        """Show a picture, GIF or film in the viewer window, straight from memory (stage 11)."""
        message = self.messenger.message(message_id)
        if message is None or not 0 <= index < len(message.files):
            return None
        kind = self._kind_of(message_id, index)
        if kind not in VIEWABLE:
            return None
        if self.viewer is None:
            self.viewer = MediaViewerWindow(self.messenger.attachment)
            self.viewer.setWindowIcon(self.windowIcon())
            self.viewer.save_requested.connect(self.save_attachment)
        item = ViewerItem(message_id, index, message.files[index].name, kind)
        self.viewer.open_item(self._viewer_items(message.peer_id), item)
        return self.viewer

    def _viewer_items(self, peer_id: str) -> list[ViewerItem]:
        """Pictures, GIFs and films of one conversation, oldest first (what ← / → go through)."""
        contact = self.messenger.contact(peer_id)
        if contact is None or contact.state != ContactState.CONTACT:
            return []  # nothing from strangers is opened (D-53, D-109)
        items = []
        for message in self.messenger.messages(peer_id):
            for index, file in enumerate(message.files):
                kind = self._media_info(message, index).kind
                if kind in VIEWABLE:
                    items.append(ViewerItem(message.id, index, file.name, kind))
        return items

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._dropped_files(event) and self._can_send_files():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        files = self._dropped_files(event)
        if not files or not self._can_send_files():
            event.ignore()
            return
        event.acceptProposedAction()
        for path in files:
            if not self.attach_file(path):
                break

    @staticmethod
    def _dropped_files(event: QDragEnterEvent | QDropEvent) -> list[Path]:
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        files = [Path(url.toLocalFile()) for url in urls if url.isLocalFile()]
        return [path for path in files if path.is_file()]

    def accept_current(self) -> None:
        if self.current_peer is not None:
            self.worker.submit("accept_request", self.current_peer)

    def block_current(self) -> None:
        if self.current_peer is not None:
            self.worker.submit("block", self.current_peer)

    def delete_current_conversation(self) -> None:
        if self.current_peer is not None:
            self.worker.submit("delete_conversation", self.current_peer)

    def open_add_contact(self) -> AddContactDialog:
        dialog = AddContactDialog(self)
        dialog.submitted.connect(lambda text, alias: self.worker.submit("add_contact", text, alias))
        self.add_contact_dialog = dialog
        dialog.open()
        return dialog

    def open_rename(self) -> RenameDialog | None:
        contact = self._current_contact()
        if contact is None:
            return None
        dialog = RenameDialog(contact.alias, self)
        dialog.renamed.connect(
            lambda alias: self.worker.submit("set_alias", contact.user_id, alias)
        )
        dialog.open()
        return dialog

    def open_verify(self) -> VerifyDialog | None:
        contact = self._current_contact()
        if contact is None:
            return None
        dialog = VerifyDialog(self.messenger.my_id, contact, self)
        dialog.verified.connect(lambda ok: self.worker.submit("set_verified", contact.user_id, ok))
        dialog.open()
        return dialog

    def open_settings(self) -> SettingsDialog:
        messenger = self.messenger
        dialog = SettingsDialog(
            my_id=messenger.my_id,
            my_code=messenger.my_code,
            code_active_until=messenger.code_active_until(),
            auto_renew=messenger.auto_renew_code,
            server_url=messenger.server_url,
            blocked=messenger.blocked(),
            theme=messenger.theme,
            parent=self,
        )
        dialog.share_code_requested.connect(lambda: self.worker.submit("share_code"))
        dialog.auto_renew_changed.connect(self._set_auto_renew_code)
        dialog.theme_changed.connect(self.set_theme)
        dialog.server_change_requested.connect(lambda url: self.worker.submit("change_server", url))
        dialog.unblock_requested.connect(lambda user_id: self.worker.submit("unblock", user_id))
        dialog.backup_requested.connect(self.open_backup)
        self.settings_dialog = dialog
        dialog.open()
        return dialog

    def open_backup(self) -> BackupDialog:
        dialog = BackupDialog(self.settings_dialog or self)
        dialog.save_requested.connect(
            lambda path, password: self.worker.submit(
                "save_backup", path, password, self._backup_kdf
            )
        )
        self.backup_dialog = dialog
        dialog.open()
        return dialog

    def open_profile(self) -> ProfileDialog:
        name, avatar = self.messenger.my_profile()
        dialog = ProfileDialog(name, avatar, self)
        dialog.saved.connect(lambda n, a: self.worker.submit("set_profile", n, a))
        self.profile_dialog = dialog
        dialog.open()
        return dialog

    def set_theme(self, theme: str) -> None:
        """Switch the look at once; the choice is saved in the background."""
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, theme)
        self.worker.submit("set_theme", theme)

    def _set_auto_renew_code(self, enabled: bool) -> None:
        self.worker.submit("set_auto_renew_code", enabled)
        if enabled:
            self.sync_now()  # registers the code right away (unless a sync is already running)

    def _current_contact(self) -> Contact | None:
        return self.messenger.contact(self.current_peer) if self.current_peer else None

    # --- Results from the worker thread ---

    def _on_done(self, operation: str, result: object) -> None:
        if self._closed:  # a late result after the database was closed
            return
        if operation == "sync":
            self._sync_pending = False
            self._on_synced(result)
        elif operation == "add_contact" and isinstance(result, Contact):
            if self.add_contact_dialog is not None:
                self.add_contact_dialog.accept()
            self.tabs.setCurrentIndex(TAB_CONVERSATIONS_INDEX)
            self.current_peer = result.user_id
        elif operation == "mark_read":
            self._marking_read.clear()  # a repeated mark_read is harmless
        elif operation == "accept_request":
            self.tabs.setCurrentIndex(TAB_CONVERSATIONS_INDEX)
        elif operation == "set_profile":
            if self.profile_dialog is not None:
                self.profile_dialog.accept()
            self.show_status(texts.PROFILE_SAVED)
        elif operation == "save_backup" and isinstance(result, BackupSummary):
            self._on_backup_saved(result)

        # Results that update an open settings window.
        if operation in ("share_code", "sync") and self.settings_dialog is not None:
            self.settings_dialog.show_code_status(self.messenger.code_active_until())
        elif operation == "change_server":
            self.push_listener.reconnect()  # the push channel follows the new address
            if self.settings_dialog is not None:
                self.settings_dialog.show_message(texts.SERVER_SAVED)
        elif operation == "unblock" and self.settings_dialog is not None:
            self.settings_dialog.set_blocked(self.messenger.blocked())
        self.refresh()

    def _on_backup_saved(self, summary: BackupSummary) -> None:
        name = ""
        if self.backup_dialog is not None:
            name = Path(self.backup_dialog.saved_path or "").name
            self.backup_dialog.password_input.clear()
            self.backup_dialog.repeat_input.clear()
            self.backup_dialog.accept()
        text = texts.BACKUP_SAVED.format(
            name=name, contacts=summary.contacts, messages=summary.messages, files=summary.files
        )
        if self.settings_dialog is not None and self.settings_dialog.isVisible():
            self.settings_dialog.show_message(text)
        else:
            self.show_status(text)

    def _on_synced(self, result: object) -> None:
        offline = isinstance(result, SyncResult) and result.offline
        if offline:
            self.show_status(texts.OFFLINE, is_error=True)
        elif self._offline:
            self.show_status("")
        self._offline = offline

    def _on_failed(self, operation: str, text: str) -> None:
        if self._closed:
            return
        if operation == "mark_read":
            self._marking_read.clear()
        if operation == "sync":
            self._sync_pending = False
        if operation == "add_contact" and self.add_contact_dialog is not None:
            self.add_contact_dialog.show_error(text)
        elif operation == "set_profile" and self.profile_dialog is not None:
            self.profile_dialog.show_error(text)
        elif operation == "save_backup" and self.backup_dialog is not None:
            self.backup_dialog.show_error(text)
        elif operation in ("share_code", "change_server") and self.settings_dialog is not None:
            self.settings_dialog.show_message(text, is_error=True)
        else:
            self.show_status(text, is_error=True)

    # --- Showing and closing ---

    def changeEvent(self, event: QEvent) -> None:
        """Coming back to the window marks the open conversation as read."""
        if event.type() == QEvent.Type.ActivationChange and not self._closed:
            self.refresh()
        if event.type() == QEvent.Type.WindowStateChange:
            self.conversation.set_animations_allowed(not self.isMinimized())
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Stop syncing, let the running operation finish, then close the database."""
        if not self._closed:
            self._closed = True
            self.sync_timer.stop()
            self.push_listener.stop()
            self.probe.stop()
            if self.viewer is not None:
                self.viewer.close()
            self.worker.stop()
            self.messenger.close()
        super().closeEvent(event)
