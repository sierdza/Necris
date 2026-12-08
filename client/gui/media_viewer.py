"""The viewer window (stage 11): pictures, animated GIFs and films, one window for all of them.

Opening another file replaces the one shown. ← / → (and the ‹ › buttons) go through the
pictures, GIFs and films of the same conversation, oldest first; sounds and other files are
skipped. A picture is fitted to the window and can be zoomed (wheel, + / −, "1:1", "Dopasuj")
and dragged when bigger than the window. A film plays as in stage 10 (Space pauses). The window
goes full screen with a button or a double click, Esc leaves full screen and a second Esc closes
the window. Everything is shown straight from memory; "Zapisz jako…" saves through the main
window, like any attachment.
"""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QObject, QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent, QMovie, QPixmap, QTransform, QWheelEvent
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from client.core.media import format_duration
from client.gui import texts
from client.gui.conversation import FileKind
from client.gui.images import read_image
from client.gui.media import memory_device, play_exclusively
from client.gui.widgets import ElidedLabel

DEFAULT_SIZE = QSize(800, 600)
MINIMUM_VIEW_SIZE = QSize(320, 180)
MINIMUM_SLIDER_WIDTH = 120
VOLUME_PERCENT = 80
ZOOM_STEP = 1.25
MIN_ZOOM = 0.05
MAX_ZOOM = 16.0
FULL_PICTURE_SIDE = 16_384  # the pixel limit of read_image still applies (MAX_SOURCE_PIXELS)
VIEWABLE = frozenset({FileKind.PICTURE, FileKind.ANIMATION, FileKind.VIDEO})


@dataclass(frozen=True)
class ViewerItem:
    """One picture, GIF or film of a conversation, as the viewer goes through them."""

    message_id: str
    index: int
    name: str
    kind: FileKind

    @property
    def key(self) -> tuple[str, int]:
        return (self.message_id, self.index)


class PictureView(QGraphicsView):
    """A picture (or GIF) fitted to the view, with zoom and drag."""

    zoom_changed = Signal(float)
    double_clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.item = QGraphicsPixmapItem()
        self.item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.scene().addItem(self.item)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # arrows go to the window, not the scroll
        self.setMinimumSize(MINIMUM_VIEW_SIZE)
        self.fitted = True

    def set_pixmap(self, pixmap: QPixmap, keep_zoom: bool = False) -> None:
        """Show `pixmap`; a new picture starts fitted, a next GIF frame keeps the zoom."""
        self.item.setPixmap(pixmap)
        self.scene().setSceneRect(self.item.boundingRect())
        if not keep_zoom:
            self.fit()

    def zoom(self) -> float:
        return self.transform().m11()

    def fit_zoom(self) -> float:
        """Zoom that shows the whole picture; small pictures are not blown up."""
        size = self.item.pixmap().size()
        if size.isEmpty():
            return 1.0
        area = self.viewport().size()
        return min(1.0, area.width() / size.width(), area.height() / size.height())

    def fit(self) -> None:
        self.fitted = True
        self._set_zoom(self.fit_zoom())

    def actual_size(self) -> None:
        self.fitted = False
        self._set_zoom(1.0)

    def zoom_by(self, factor: float) -> None:
        self.fitted = False
        self._set_zoom(self.zoom() * factor)

    def _set_zoom(self, zoom: float) -> None:
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        self.setTransform(QTransform.fromScale(zoom, zoom))
        self.zoom_changed.emit(zoom)

    def wheelEvent(self, event: QWheelEvent) -> None:
        steps = event.angleDelta().y() / 120
        if steps:
            self.zoom_by(ZOOM_STEP**steps)
        event.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.fitted:
            self.fit()

    def mouseDoubleClickEvent(self, event) -> None:
        self.double_clicked.emit()
        event.accept()


class MediaViewerWindow(QWidget):
    """Name, "3 / 12", ‹ ›, zoom or film controls, full screen, "Zapisz jako…"."""

    save_requested = Signal(str, int)  # message ID, file index

    def __init__(self, load: Callable[[str, int], bytes | None], parent=None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self._load = load
        self.items: list[ViewerItem] = []
        self.current: ViewerItem | None = None
        self._seeking = False
        self._movie: QMovie | None = None

        # Pictures and GIFs.
        self.picture = PictureView()
        self.picture.double_clicked.connect(self.toggle_full_screen)
        self.picture.zoom_changed.connect(self._show_zoom)

        # Films.
        self.audio = QAudioOutput(self)
        self.audio.setVolume(VOLUME_PERCENT / 100)
        self.video = QVideoWidget()
        self.video.setMinimumSize(MINIMUM_VIEW_SIZE)
        self.video.installEventFilter(self)
        self.player = self._new_player()

        self.stack = QStackedWidget()
        self.stack.addWidget(self.picture)
        self.stack.addWidget(self.video)

        # Top bar: going through the conversation, name, full screen, save.
        self.previous_button = self._tool("‹", texts.PREVIOUS_FILE, self.show_previous)
        self.counter_label = QLabel()
        self.next_button = self._tool("›", texts.NEXT_FILE, self.show_next)
        self.name_label = ElidedLabel("")
        self.full_screen_button = self._tool("", "", self.toggle_full_screen)
        self.save_button = QPushButton(texts.SAVE_AS_ACTION)
        self.save_button.clicked.connect(self._save)
        top = QHBoxLayout()
        top.addWidget(self.previous_button)
        top.addWidget(self.counter_label)
        top.addWidget(self.next_button)
        top.addWidget(self.name_label, 1)
        top.addWidget(self.full_screen_button)
        top.addWidget(self.save_button)

        # Bottom bar for pictures: zoom.
        self.zoom_out_button = self._tool("−", texts.ZOOM_OUT, lambda: self.zoom_by(1 / ZOOM_STEP))
        self.zoom_label = QLabel()
        self.zoom_in_button = self._tool("+", texts.ZOOM_IN, lambda: self.zoom_by(ZOOM_STEP))
        self.actual_size_button = self._tool("1:1", texts.ACTUAL_SIZE, self.picture.actual_size)
        self.fit_button = self._tool(texts.FIT, texts.FIT_HINT, self.picture.fit)
        self.zoom_bar = QWidget()
        zoom = QHBoxLayout(self.zoom_bar)
        zoom.setContentsMargins(0, 0, 0, 0)
        zoom.addStretch(1)
        for widget in (
            self.zoom_out_button,
            self.zoom_label,
            self.zoom_in_button,
            self.actual_size_button,
            self.fit_button,
        ):
            zoom.addWidget(widget)
        zoom.addStretch(1)

        # Bottom bar for films: play, time, volume.
        self.play_button = self._tool("", "", self.toggle_play)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setMinimumWidth(MINIMUM_SLIDER_WIDTH)  # never squeezed to a dot
        self.slider.sliderPressed.connect(self._start_seeking)
        self.slider.sliderReleased.connect(self._end_seeking)
        self.time_label = QLabel()
        self.mute_button = self._tool("", "", self.toggle_mute)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(VOLUME_PERCENT)
        self.volume_slider.setFixedWidth(90)
        self.volume_slider.setToolTip(texts.VOLUME)
        self.volume_slider.valueChanged.connect(lambda value: self.audio.setVolume(value / 100))
        self.film_bar = QWidget()
        film = QHBoxLayout(self.film_bar)
        film.setContentsMargins(0, 0, 0, 0)
        film.addWidget(self.play_button)
        film.addWidget(self.slider, 1)
        film.addWidget(self.time_label)
        film.addWidget(self.mute_button)
        film.addWidget(self.volume_slider)

        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.stack, 1)
        layout.addWidget(self.error_label)
        layout.addWidget(self.zoom_bar)
        layout.addWidget(self.film_bar)

        # Keys belong to the window: Space must not "click" the button that was used last.
        for widget in self.findChildren(QAbstractButton) + self.findChildren(QSlider):
            widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.audio.mutedChanged.connect(lambda _muted: self._update_buttons())
        self.resize(DEFAULT_SIZE)
        self.film_bar.hide()
        self._update_buttons()
        self._show_time(0)

    def _tool(self, text: str, tip: str, action: Callable[[], object]) -> QToolButton:
        button = QToolButton()
        button.setText(text)
        button.setToolTip(tip)
        button.clicked.connect(lambda: action())
        return button

    # --- What is shown ---

    def open_item(self, items: list[ViewerItem], item: ViewerItem) -> None:
        """Show the window with `item`; `items` are what ← / → go through."""
        self.items = [entry for entry in items if entry.kind in VIEWABLE]
        if item not in self.items:
            self.items.append(item)
        self._show(item)
        self.show()
        self.raise_()
        self.activateWindow()

    def update_items(self, items: list[ViewerItem]) -> None:
        """New messages arrived: the list grows, the file shown stays."""
        self.items = [entry for entry in items if entry.kind in VIEWABLE]
        if self.current is not None and self.current not in self.items:
            self.items.append(self.current)
        self._update_counter()

    def position(self) -> int:
        return self.items.index(self.current) if self.current in self.items else -1

    def show_previous(self) -> None:
        if self.position() > 0:
            self._show(self.items[self.position() - 1])

    def show_next(self) -> None:
        if 0 <= self.position() < len(self.items) - 1:
            self._show(self.items[self.position() + 1])

    def _show(self, item: ViewerItem) -> None:
        self._stop_film()
        self._stop_movie()
        self.current = item
        self.setWindowTitle(texts.PLAYER_TITLE.format(name=item.name))
        self.name_label.setText(item.name)
        self.name_label.setToolTip(item.name)
        self.error_label.hide()
        data = self._load(item.message_id, item.index)
        film = item.kind == FileKind.VIDEO
        self.film_bar.setVisible(film)
        self.zoom_bar.setVisible(not film)
        self.stack.setCurrentWidget(self.video if film else self.picture)
        if not data:
            self._show_error()
        elif film:
            self._play(data)
        elif item.kind == FileKind.ANIMATION:
            self._animate(data)
        else:
            image = read_image(data, FULL_PICTURE_SIDE)
            if image is None:
                self._show_error()
            else:
                self.picture.set_pixmap(QPixmap.fromImage(image))
        self._update_counter()
        self._update_buttons()

    def _show_error(self) -> None:
        self.picture.set_pixmap(QPixmap())
        self.error_label.setText(
            texts.VIDEO_FAILED if self.current.kind == FileKind.VIDEO else texts.PICTURE_FAILED
        )
        self.error_label.show()

    def _update_counter(self) -> None:
        position = self.position()
        self.counter_label.setText(f"{position + 1} / {len(self.items)}")
        self.previous_button.setEnabled(position > 0)
        self.next_button.setEnabled(0 <= position < len(self.items) - 1)

    # --- Pictures and GIFs ---

    def _animate(self, data: bytes) -> None:
        buffer = QBuffer(self)
        buffer.setData(QByteArray(data))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        movie = QMovie(buffer, b"gif", self)
        buffer.setParent(movie)  # goes away with the movie
        if not movie.isValid():
            movie.deleteLater()
            self._show_error()
            return
        self._movie = movie
        first = [True]

        def frame(_number: int) -> None:
            if movie is self._movie:
                self.picture.set_pixmap(movie.currentPixmap(), keep_zoom=not first[0])
                first[0] = False

        movie.frameChanged.connect(frame)
        movie.start()

    def _stop_movie(self) -> None:
        if self._movie is not None:
            self._movie.stop()
            self._movie.deleteLater()
            self._movie = None

    def is_animating(self) -> bool:
        return self._movie is not None and self._movie.state() == QMovie.MovieState.Running

    def zoom_by(self, factor: float) -> None:
        if self.current is not None and self.current.kind != FileKind.VIDEO:
            self.picture.zoom_by(factor)

    def _show_zoom(self, zoom: float) -> None:
        self.zoom_label.setText(f"{round(zoom * 100)}%")

    # --- Films ---

    def _new_player(self) -> QMediaPlayer:
        player = QMediaPlayer(self)
        player.setAudioOutput(self.audio)
        player.setVideoOutput(self.video)
        player.positionChanged.connect(lambda position: self._on_position(player, position))
        player.durationChanged.connect(lambda duration: self._on_duration(player, duration))
        player.playbackStateChanged.connect(lambda _state: self._update_buttons())
        player.errorOccurred.connect(lambda *_: self._on_error(player))
        play_exclusively(player)
        return player

    def _play(self, data: bytes) -> None:
        """Every film gets a new player: Qt freezes when the source of a player is changed while
        it is still loading the previous film (two films opened quickly one after another)."""
        self.player = self._new_player()
        self.slider.setRange(0, 0)
        self.player.setSourceDevice(memory_device(data, self.player))
        self.slider.setValue(0)
        self._show_time(0)
        self.player.play()

    def _stop_film(self) -> None:
        old = self.player
        old.stop()
        old.setVideoOutput(None)
        old.setAudioOutput(None)
        old.deleteLater()  # its memory buffer is its child and goes with it
        self.player = self._new_player()

    def is_playing(self) -> bool:
        return self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def toggle_play(self) -> None:
        if self.current is None or self.current.kind != FileKind.VIDEO:
            return
        if self.is_playing():
            self.player.pause()
        else:
            if self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                self.player.setPosition(0)
            self.player.play()

    def toggle_mute(self) -> None:
        self.audio.setMuted(not self.audio.isMuted())

    def seek(self, position_ms: int) -> None:
        self.player.setPosition(position_ms)
        self.slider.setValue(position_ms)
        self._show_time(position_ms)

    def _on_position(self, player: QMediaPlayer, position: int) -> None:
        if player is not self.player:
            return  # a replaced film that has not been deleted yet
        if not self._seeking:
            self.slider.setValue(position)
        self._show_time(position)

    def _on_duration(self, player: QMediaPlayer, duration: int) -> None:
        if player is self.player:
            self.slider.setRange(0, max(0, duration))
            self._show_time(self.player.position())

    def _on_error(self, player: QMediaPlayer) -> None:
        if player is self.player:
            self._show_error()

    def _start_seeking(self) -> None:
        self._seeking = True

    def _end_seeking(self) -> None:
        self._seeking = False
        self.seek(self.slider.value())

    def _show_time(self, position_ms: int) -> None:
        duration = self.player.duration() if self.player.duration() > 0 else -1
        self.time_label.setText(f"{format_duration(position_ms)} / {format_duration(duration)}")

    # --- Window ---

    def toggle_full_screen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
        self._update_buttons()

    def _save(self) -> None:
        if self.current is not None:
            self.save_requested.emit(self.current.message_id, self.current.index)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Space:
            self.toggle_play()
        elif key == Qt.Key.Key_Left:
            self.show_previous()
        elif key == Qt.Key.Key_Right:
            self.show_next()
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_by(ZOOM_STEP)
        elif key == Qt.Key.Key_Minus:
            self.zoom_by(1 / ZOOM_STEP)
        elif key == Qt.Key.Key_Escape:
            if self.isFullScreen():
                self.toggle_full_screen()
            else:
                self.close()
        else:
            super().keyPressEvent(event)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.video and event.type() == QEvent.Type.MouseButtonDblClick:
            self.toggle_full_screen()
            return True
        return super().eventFilter(watched, event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.player.stop()
        if self._movie is not None:
            self._movie.stop()
        if self.isFullScreen():
            self.showNormal()
        super().closeEvent(event)

    def _update_buttons(self) -> None:
        playing = self.is_playing()
        self.play_button.setText("⏸" if playing else "▶")
        self.play_button.setToolTip(texts.PAUSE if playing else texts.PLAY)
        muted = self.audio.isMuted()
        self.mute_button.setText("🔇" if muted else "🔊")
        self.mute_button.setToolTip(texts.UNMUTE if muted else texts.MUTE)
        full = self.isFullScreen()
        self.full_screen_button.setText("🗗" if full else "⛶")
        self.full_screen_button.setToolTip(texts.EXIT_FULL_SCREEN if full else texts.FULL_SCREEN)
