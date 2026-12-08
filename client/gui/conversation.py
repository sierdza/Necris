"""Conversation view: every message is a real widget in a scroll area (stage 9).

Until stage 8 messages were painted onto a list, which made three things impossible: selecting
and copying text, showing a very long message in full, and scrolling by a few lines (a list
scrolls by whole rows, so one tall message moved the view by "light years"). Here each bubble
holds a read-only text field (select with the mouse, Ctrl+C, a Polish context menu) and file
buttons that light up under the mouse. One wheel notch moves the view by a fixed number of
pixels. Bubbles are updated in place, so a sync in the background does not lose a selection.
Only the newest PAGE_SIZE messages are built at first; older ones appear when the view is
scrolled to the top.

Stage 10: a film is shown as its first frame with a ▶ (a click opens the player window), a sound
as a small player inside the bubble, and an animated GIF moves by itself – but only while it is
in view and the window is not minimised, so a long conversation does not keep the computer busy.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from PySide6.QtCore import QBuffer, QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QFont,
    QGuiApplication,
    QIcon,
    QMovie,
    QPainter,
    QPaintEvent,
    QPalette,
    QPixmap,
    QResizeEvent,
    QTextOption,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from client.gui import texts
from client.gui.media import AudioBar, memory_device
from client.gui.theme import ACCENT, is_dark

PAGE_SIZE = 100  # messages built at once; older ones are added when scrolled to the top
SCROLL_STEP = 20  # pixels per wheel step; Windows moves 3 steps per notch = 60 px
MAX_WIDTH_SHARE = 0.72  # a bubble takes at most this part of the view's width
MIN_BUBBLE_WIDTH = 160
PADDING = 10  # inside the bubble
MARGIN = 6  # around the bubble
RADIUS = 12
HEADER_SCALE = 0.85
BOTTOM_SLACK = 4  # pixels: "at the bottom" even if a few short of it
AUDIO_BAR_WIDTH = 260  # a sound player needs room for its slider


def bubble_colors(outgoing: bool, dark: bool) -> tuple[str, str, str]:
    """(background, text, header) colours of a bubble."""
    if outgoing:
        return ACCENT, "#ffffff", "#dce6fb"
    if dark:
        return "#3a3d44", "#e6e6e6", "#a3a8b0"
    return "#e9ecf1", "#1f2328", "#59636e"


def file_button_colors(outgoing: bool, dark: bool) -> tuple[str, str]:
    """(normal, under the mouse) background of a file button inside a bubble."""
    if outgoing:
        return "rgba(255, 255, 255, 0.16)", "rgba(255, 255, 255, 0.34)"
    if dark:
        return "rgba(255, 255, 255, 0.07)", "rgba(255, 255, 255, 0.20)"
    return "rgba(0, 0, 0, 0.06)", "rgba(0, 0, 0, 0.16)"


class FileKind(StrEnum):
    """How a file is shown in a bubble."""

    FILE = "file"  # a button: click to save
    PICTURE = "picture"  # a button with a preview
    ANIMATION = "animation"  # a moving GIF
    VIDEO = "video"  # first frame with ▶; click opens the player
    AUDIO = "audio"  # a small player in the bubble


@dataclass(frozen=True)
class FileEntry:
    """One file of a message, as shown on its button."""

    index: int  # position in the message (stage 9 allows several files)
    label: str  # e.g. "📎 umowa.pdf (3 KB)"
    preview: QPixmap | None = None
    kind: FileKind = FileKind.FILE
    duration_ms: int = -1  # films and sounds; -1 = not known (yet)
    # Reads the file from the encrypted database (sounds and animations need the content).
    load: Callable[[], bytes | None] | None = field(default=None, compare=False)


@dataclass(frozen=True)
class MessageEntry:
    """Everything the view shows of one message."""

    id: str
    outgoing: bool
    header: str  # time and status
    text: str = ""
    files: tuple[FileEntry, ...] = ()

    def plain(self) -> str:
        """The whole message as text: header line, then the text and file lines."""
        lines = [self.header]
        if self.text:
            lines.append(self.text)
        lines += [file.label for file in self.files]
        return "\n".join(lines)


class MessageText(QTextEdit):
    """Read-only text of one message: selectable, wraps everywhere, as tall as its text."""

    copy_all_requested = Signal()

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QTextEdit.LineWrapMode.FixedPixelWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.viewport().setAutoFillBackground(False)
        self.setAutoFillBackground(False)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.document().setDocumentMargin(0)
        self.setPlainText(text)

    def fit(self, max_width: int) -> None:
        """Take the narrowest width that needs no extra lines, and the full text's height."""
        document = self.document()
        document.setTextWidth(max_width)
        width = min(max_width, math.ceil(document.idealWidth()) + 1)
        document.setTextWidth(width)
        self.setLineWrapColumnOrWidth(width)
        self.setFixedSize(width, math.ceil(document.size().height()) + 1)

    def set_colors(self, text: str, outgoing: bool) -> None:
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Text, QColor(text))
        palette.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.transparent)
        if outgoing:  # the usual blue selection would vanish on a blue bubble
            palette.setColor(QPalette.ColorRole.Highlight, QColor("#ffffff"))
            palette.setColor(QPalette.ColorRole.HighlightedText, QColor(ACCENT))
        self.setPalette(palette)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """The whole conversation scrolls, not the single message under the mouse."""
        widget = self.parentWidget()
        while widget is not None and not isinstance(widget, QScrollArea):
            widget = widget.parentWidget()
        if widget is None:
            event.ignore()
            return
        QApplication.sendEvent(widget.viewport(), event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        menu = self.build_menu()
        menu.exec(event.globalPos())

    def build_menu(self) -> QMenu:
        menu = QMenu(self)
        copy = menu.addAction(texts.COPY_ACTION, self.copy)
        copy.setEnabled(self.textCursor().hasSelection())
        menu.addAction(texts.COPY_MESSAGE_ACTION, self.copy_all_requested.emit)
        menu.addAction(texts.SELECT_ALL_ACTION, self.selectAll)
        return menu


class FileButton(QToolButton):
    """A file in a bubble: clearly clickable (hand cursor, lighter under the mouse)."""

    def __init__(self, entry: FileEntry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry = entry
        self.setText(entry.label)
        self.setToolTip(
            texts.VIDEO_HINT
            if entry.kind == FileKind.VIDEO
            else texts.PICTURE_HINT
            if entry.kind in (FileKind.PICTURE, FileKind.ANIMATION)
            else texts.FILE_HINT
        )
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAutoRaise(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        if entry.preview is not None:
            self.setIcon(QIcon(entry.preview))
            self.setIconSize(entry.preview.size())
            self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        else:
            self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)

    def set_colors(self, text: str, outgoing: bool) -> None:
        normal, hover = file_button_colors(outgoing, is_dark())
        self.setStyleSheet(
            f"QToolButton {{ color: {text}; background: {normal}; border: none;"
            f" border-radius: 8px; padding: 6px 8px; text-align: left; }}"
            f" QToolButton:hover {{ background: {hover}; text-decoration: underline; }}"
            f" QToolButton:pressed {{ background: {hover}; }}"
        )


class AnimatedFileButton(FileButton):
    """An animated GIF: moves by itself, in a loop, while `set_running(True)`."""

    def __init__(self, entry: FileEntry, parent: QWidget | None = None) -> None:
        super().__init__(entry, parent)
        self.movie: QMovie | None = None
        self._buffer: QBuffer | None = None
        data = entry.load() if entry.load is not None else None
        if not data:
            return
        self._buffer = memory_device(data, self)
        movie = QMovie(self._buffer, b"gif", self)
        if not movie.isValid():
            return
        if entry.preview is not None:
            movie.setScaledSize(entry.preview.size())
        movie.frameChanged.connect(lambda _frame: self.setIcon(QIcon(movie.currentPixmap())))
        self.movie = movie

    def set_running(self, running: bool) -> None:
        if self.movie is None:
            return
        state = self.movie.state()
        if running and state == QMovie.MovieState.NotRunning:
            self.movie.start()
        elif running and state == QMovie.MovieState.Paused:
            self.movie.setPaused(False)
        elif not running and state == QMovie.MovieState.Running:
            self.movie.setPaused(True)

    def is_running(self) -> bool:
        return self.movie is not None and self.movie.state() == QMovie.MovieState.Running


class Bubble(QFrame):
    """One message: header (time · status), its text and its files."""

    file_clicked = Signal(str, int)  # message ID, file index
    file_menu_requested = Signal(str, int, QPoint)  # ... and where (global position)
    copy_requested = Signal(str)  # message ID: copy the whole message

    def __init__(self, entry: MessageEntry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry = entry
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(PADDING, PADDING, PADDING, PADDING)
        layout.setSpacing(4)
        self.header_label = QLabel(entry.header)
        font = QFont(self.font())
        font.setPointSizeF(max(1.0, font.pointSizeF() * HEADER_SCALE))
        self.header_label.setFont(font)
        layout.addWidget(self.header_label)
        self.text_view: MessageText | None = None
        if entry.text:
            self.text_view = MessageText(entry.text)
            self.text_view.copy_all_requested.connect(lambda: self.copy_requested.emit(entry.id))
            layout.addWidget(self.text_view)
        self.file_buttons: list[FileButton] = []
        self.audio_bars: list[AudioBar] = []
        self._file_widgets: list[QWidget] = []
        for file in entry.files:
            widget = self._file_widget(file)
            self._file_widgets.append(widget)
            layout.addWidget(widget)
        self.apply_colors()

    def _file_widget(self, file: FileEntry) -> QWidget:
        if file.kind == FileKind.AUDIO and file.load is not None:
            bar = AudioBar(file.label, file.duration_ms, file.load)
            bar.entry = file
            bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            bar.customContextMenuRequested.connect(
                lambda position, b=bar: self.file_menu_requested.emit(
                    self.entry.id, b.entry.index, b.mapToGlobal(position)
                )
            )
            self.audio_bars.append(bar)
            return bar
        animated = file.kind == FileKind.ANIMATION and file.load is not None
        button = AnimatedFileButton(file) if animated else FileButton(file)
        button.clicked.connect(lambda _=False, b=button: self._on_file_clicked(b))
        button.customContextMenuRequested.connect(
            lambda position, b=button: self.file_menu_requested.emit(
                self.entry.id, b.entry.index, b.mapToGlobal(position)
            )
        )
        self.file_buttons.append(button)
        return button

    def _on_file_clicked(self, button: FileButton) -> None:
        self.file_clicked.emit(self.entry.id, button.entry.index)

    def animations(self) -> list[AnimatedFileButton]:
        return [b for b in self.file_buttons if isinstance(b, AnimatedFileButton)]

    def update_entry(self, entry: MessageEntry) -> bool:
        """Show a changed status or a file that became playable; True if the size may change."""
        self.set_header(entry.header)
        if entry.files == self.entry.files:
            return False
        layout = self.layout()
        for position, (old, new) in enumerate(zip(self.entry.files, entry.files, strict=False)):
            if old == new:
                continue
            widget = self._file_widgets[position]
            if old.kind == new.kind == FileKind.AUDIO and isinstance(widget, AudioBar):
                widget.set_duration(new.duration_ms)  # keep a sound that is playing
                widget.entry = new
                continue
            if isinstance(widget, FileButton):
                self.file_buttons.remove(widget)
            if isinstance(widget, AudioBar):
                self.audio_bars.remove(widget)
            replacement = self._file_widget(new)
            index = layout.indexOf(widget)
            layout.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
            layout.insertWidget(index, replacement)
            self._file_widgets[position] = replacement
            # Keep file_buttons in message order (tests and keyboard order rely on it).
            self.file_buttons.sort(key=lambda b: b.entry.index)
        self.entry = entry
        self.apply_colors()
        return True

    def set_header(self, header: str) -> None:
        if header != self.entry.header:
            self.entry = MessageEntry(
                self.entry.id, self.entry.outgoing, header, self.entry.text, self.entry.files
            )
            self.header_label.setText(header)

    def fit(self, max_width: int) -> None:
        """Lay the bubble out for a view `max_width` pixels wide (the bubble's outer limit)."""
        inner = max(MIN_BUBBLE_WIDTH, max_width) - 2 * PADDING
        widths = [min(inner, self.header_label.sizeHint().width())]
        if self.text_view is not None:
            self.text_view.fit(inner)
            widths.append(self.text_view.width())
        for button in self.file_buttons:
            button.setMaximumWidth(inner)
            widths.append(min(inner, button.sizeHint().width()))
        for bar in self.audio_bars:
            bar.setMaximumWidth(inner)
            widths.append(min(inner, max(AUDIO_BAR_WIDTH, bar.sizeHint().width())))
        self.setFixedWidth(max(widths) + 2 * PADDING)

    def apply_colors(self) -> None:
        _, text, header = bubble_colors(self.entry.outgoing, is_dark())
        self.header_label.setStyleSheet(f"color: {header};")
        if self.text_view is not None:
            self.text_view.set_colors(text, self.entry.outgoing)
        for button in self.file_buttons:
            button.set_colors(text, self.entry.outgoing)
        for bar in self.audio_bars:
            bar.set_text_color(text)
        self.update()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.PaletteChange:
            self.apply_colors()  # light/dark switched in Settings
        super().changeEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        background, *_ = bubble_colors(self.entry.outgoing, is_dark())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(self.rect(), RADIUS, RADIUS)
        painter.end()


def _discard(bubble: "Bubble") -> None:
    """Hide at once; Qt frees the widget only when it is back in its main loop."""
    bubble.hide()
    bubble.deleteLater()


class _MoveWatcher(QObject):
    """Calls `on_move` whenever a watched widget is moved (by its layout)."""

    def __init__(self, on_move: Callable[[], None], parent: QObject) -> None:
        super().__init__(parent)
        self._on_move = on_move

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Move:
            self._on_move()
        return False


class ConversationView(QScrollArea):
    """Scrollable column of bubbles: mine on the right, theirs on the left."""

    file_clicked = Signal(str, int)  # message ID, file index
    file_menu_requested = Signal(str, int, QPoint)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._column = QWidget()
        self._column.setBackgroundRole(QPalette.ColorRole.Base)
        self._column.setAutoFillBackground(True)
        self._layout = QVBoxLayout(self._column)
        self._layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self._layout.setSpacing(2 * MARGIN)
        self._layout.addStretch(1)  # few messages sit at the bottom, like in other messengers
        self.setWidget(self._column)

        self._peer: str | None = None
        self._entries: list[MessageEntry] = []
        self._shown = PAGE_SIZE
        self._bubbles: dict[str, Bubble] = {}
        self._order: list[str] = []
        self._stick_to_bottom = True
        # While older messages are added on top: (message that was on top, its distance from
        # the top edge). It keeps that message in place until the user scrolls again.
        self._anchor: tuple[Bubble, int] | None = None
        self._anchor_watcher = _MoveWatcher(self._keep_anchor_in_place, self)
        self._restoring = False
        self._animations_allowed = True  # False while the window is minimised
        self._animation_check = QTimer(self)
        self._animation_check.setSingleShot(True)
        self._animation_check.setInterval(0)  # after the layout has placed the bubbles
        self._animation_check.timeout.connect(self.update_animations)

        bar = self.verticalScrollBar()
        bar.setSingleStep(SCROLL_STEP)
        bar.valueChanged.connect(self._on_scrolled)
        bar.rangeChanged.connect(self._on_range_changed)

    # --- Content ---

    def show_messages(self, peer_id: str, entries: list[MessageEntry]) -> None:
        """Show the conversation; new and changed messages are updated in place."""
        if peer_id != self._peer:
            self.clear()
            self._peer = peer_id
            self._stick_to_bottom = True
        newest_before = self._entries[-1].id if self._entries else None
        self._entries = list(entries)
        if entries and entries[-1].id != newest_before and entries[-1].outgoing:
            self._stick_to_bottom = True  # my own new message: always show it
        self._rebuild()

    def clear(self) -> None:
        for bubble in self._bubbles.values():
            _discard(bubble)
        self._bubbles.clear()
        self._order.clear()
        while self._layout.count() > 1:
            self._layout.takeAt(1)
        self._entries = []
        self._peer = None
        self._shown = PAGE_SIZE

    def _rebuild(self) -> None:
        visible = self._entries[-self._shown :] if self._shown else []
        wanted = [entry.id for entry in visible]
        for entry in visible:
            bubble = self._bubbles.get(entry.id)
            if bubble is None:
                self._bubbles[entry.id] = self._new_bubble(entry)
            elif bubble.update_entry(entry):
                bubble.fit(self._max_bubble_width())
        for message_id in set(self._bubbles) - set(wanted):
            _discard(self._bubbles.pop(message_id))
        if wanted != self._order:
            self._relayout(wanted)
        if self._stick_to_bottom:
            self.scroll_to_bottom()
        self._schedule_animation_check()

    def _new_bubble(self, entry: MessageEntry) -> Bubble:
        bubble = Bubble(entry)
        bubble.file_clicked.connect(self.file_clicked)
        bubble.file_menu_requested.connect(self.file_menu_requested)
        bubble.copy_requested.connect(self.copy_message)
        bubble.fit(self._max_bubble_width())
        return bubble

    def _relayout(self, wanted: list[str]) -> None:
        if self._order == wanted[: len(self._order)] and self._order:
            new = wanted[len(self._order) :]  # only new messages at the bottom: just append
        else:
            while self._layout.count() > 1:
                self._layout.takeAt(1)
            new = wanted
        for message_id in new:
            bubble = self._bubbles[message_id]
            alignment = (
                Qt.AlignmentFlag.AlignRight if bubble.entry.outgoing else Qt.AlignmentFlag.AlignLeft
            )
            self._layout.addWidget(bubble, 0, alignment)
        self._order = wanted

    # --- Reading (window and tests) ---

    def texts(self) -> list[str]:
        """Shown messages as plain text, oldest first."""
        return [self._bubbles[message_id].entry.plain() for message_id in self._order]

    def bubble(self, message_id: str) -> Bubble | None:
        return self._bubbles.get(message_id)

    def bubbles(self) -> list[Bubble]:
        return [self._bubbles[message_id] for message_id in self._order]

    def copy_message(self, message_id: str) -> None:
        bubble = self._bubbles.get(message_id)
        if bubble is not None:
            entry = bubble.entry
            QGuiApplication.clipboard().setText(entry.text or entry.plain())

    # --- Scrolling ---

    def scroll_to_bottom(self) -> None:
        self._stick_to_bottom = True
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())
        # Layout happens later; the view is the context, so a deleted view drops the call.
        QTimer.singleShot(0, self, self._finish_scroll_to_bottom)

    def _finish_scroll_to_bottom(self) -> None:
        """The delayed half of scroll_to_bottom, skipped if the user has scrolled away since.

        On a slow computer the first layout of many bubbles takes a while; a user who scrolls
        up in that time must not be thrown back to the bottom (and lose the loaded older page).
        """
        if self._stick_to_bottom and self._anchor is None:
            self._set_scroll(self.verticalScrollBar().maximum())

    def _on_scrolled(self, value: int) -> None:
        self._schedule_animation_check()
        if self._restoring:
            return
        bar = self.verticalScrollBar()
        if self._anchor is not None:
            self._anchor[0].removeEventFilter(self._anchor_watcher)
            self._anchor = None
        self._stick_to_bottom = value >= bar.maximum() - BOTTOM_SLACK
        if value == bar.minimum() and len(self._entries) > self._shown and bar.maximum() > 0:
            self._load_older()

    def _load_older(self) -> None:
        if self._order:
            top = self._bubbles[self._order[0]]
            self._anchor = (top, top.y() - self.verticalScrollBar().value())
            top.installEventFilter(self._anchor_watcher)  # re-applied when the layout moves it
        self._stick_to_bottom = False
        self._shown += PAGE_SIZE
        self._rebuild()

    def _on_range_changed(self, _minimum: int, maximum: int) -> None:
        if self._anchor is not None:
            self._keep_anchor_in_place()
        elif self._stick_to_bottom:
            self._set_scroll(maximum)

    def _keep_anchor_in_place(self) -> None:
        if self._anchor is not None:
            bubble, offset = self._anchor
            self._set_scroll(bubble.y() - offset)

    def _set_scroll(self, value: int) -> None:
        """Scroll without it counting as the user's own scrolling."""
        self._restoring = True
        try:
            self.verticalScrollBar().setValue(value)
        finally:
            self._restoring = False

    # --- Size ---

    def _max_bubble_width(self) -> int:
        return int(max(MIN_BUBBLE_WIDTH, self.viewport().width() * MAX_WIDTH_SHARE))

    # --- Animations ---

    def set_animations_allowed(self, allowed: bool) -> None:
        """The main window turns animations off while it is minimised."""
        self._animations_allowed = allowed
        self.update_animations()

    def update_animations(self) -> None:
        """Animated GIFs move only while their bubble is in view (and the window is shown)."""
        viewport = self.viewport()
        area = viewport.rect()
        active = self._animations_allowed and self.isVisible()
        for bubble in self._bubbles.values():
            animations = bubble.animations()
            if not animations:
                continue
            for button in animations:
                top_left = button.mapTo(viewport, QPoint(0, 0))
                in_view = area.intersects(QRect(top_left, button.size()))
                button.set_running(active and bubble.isVisible() and in_view)

    def _schedule_animation_check(self) -> None:
        self._animation_check.start()

    def showEvent(self, event: QEvent) -> None:
        super().showEvent(event)
        self._schedule_animation_check()

    def hideEvent(self, event: QEvent) -> None:
        super().hideEvent(event)
        self.update_animations()  # not visible any more: everything stops

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._schedule_animation_check()
        if event.oldSize().width() != event.size().width():
            width = self._max_bubble_width()
            for bubble in self._bubbles.values():
                bubble.fit(width)
        if self._stick_to_bottom:
            self.scroll_to_bottom()

    def sizeHint(self) -> QSize:
        return QSize(400, 300)
