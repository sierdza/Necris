"""Films and sounds inside the app (stage 10): probing, previews and the sound bar in a bubble.

Everything is played straight from memory (the file decrypted from the database, in a QBuffer), so
nothing lands on the disk unless the user picks "Zapisz jako…" (D-51). Decoding is done by Qt
Multimedia with FFmpeg, which ships inside PySide6.

- MediaProbe looks at one file at a time in the background: its length and, for a film, the first
  frame, shown in the bubble with a ▶. A file it cannot read stays an ordinary file.
- AudioBar is a small player in a bubble: ▶/⏸, a time slider and "0:12 / 3:45".
- Only one recording plays at a time in the whole app (play_exclusively): starting a sound or a
  film pauses the one that was playing.
"""

import weakref
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QIODevice,
    QObject,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPixmap, QPolygonF
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSlider, QToolButton, QVBoxLayout, QWidget
from shiboken6 import isValid

from client.core.media import MediaKind, format_duration
from client.gui import texts

PROBE_TIMEOUT_MS = 10_000  # a file that gives no answer in this time stays an ordinary file
PLACEHOLDER_SIZE = (200, 113)  # 16:9 box shown until the first frame is known
PLAY_MARK_SHARE = 0.36  # size of the ▶ circle relative to the shorter side of the preview


@dataclass(frozen=True)
class ProbeResult:
    """What the probe found: length in ms and, for a film, its first frame."""

    duration_ms: int
    frame: QImage | None = None


# --- One recording at a time ---

_players: "weakref.WeakSet[QMediaPlayer]" = weakref.WeakSet()


def play_exclusively(player: QMediaPlayer) -> None:
    """Register a player: whenever it starts playing, every other registered one pauses."""
    _players.add(player)
    player.playbackStateChanged.connect(lambda state, p=player: _on_state(p, state))


def _on_state(player: QMediaPlayer, state: QMediaPlayer.PlaybackState) -> None:
    if state == QMediaPlayer.PlaybackState.PlayingState:
        _pause_others(player)


def _pause_others(playing: QMediaPlayer) -> None:
    for player in list(_players):
        if player is not playing and isValid(player):
            if player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                player.pause()


def memory_device(data: bytes, parent: QObject) -> QBuffer:
    """The file as a read-only device in memory (Qt reads the film from here, not from disk)."""
    buffer = QBuffer(parent)
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    return buffer


# --- Probing ---


class MediaProbe(QObject):
    """Finds the length (and a film's first frame) of files, one at a time, in the background."""

    finished = Signal(object, object)  # key, ProbeResult or None (not playable)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._queue: deque[tuple[object, bytes, MediaKind]] = deque()
        self._waiting: set[object] = set()
        self._current: tuple[object, MediaKind] | None = None
        self._player: QMediaPlayer | None = None
        self._sink: QVideoSink | None = None
        self._buffer: QBuffer | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self._finish(None))

    def request(self, key: object, data: bytes, kind: MediaKind) -> None:
        """Probe `data` (a film or a sound); `finished` is emitted with the same key."""
        if key in self._waiting:
            return
        self._waiting.add(key)
        self._queue.append((key, data, kind))
        if self._current is None:
            QTimer.singleShot(0, self, self._next)

    def stop(self) -> None:
        """Forget all waiting files and drop the one being probed (the window is closing)."""
        self._queue.clear()
        self._waiting.clear()
        self._timer.stop()
        player, self._player, self._sink, self._buffer = self._player, None, None, None
        self._current = None
        if player is not None:
            player.stop()
            player.deleteLater()

    def is_busy(self) -> bool:
        return self._current is not None or bool(self._queue)

    def _next(self) -> None:
        if self._current is not None or not self._queue:
            return
        key, data, kind = self._queue.popleft()
        self._current = (key, kind)
        player = QMediaPlayer(self)
        self._player = player
        self._buffer = memory_device(data, player)
        # Signals of a finished probe may still arrive; each handler checks it is the current one.
        player.mediaStatusChanged.connect(lambda status: self._on_status(player, status))
        player.errorOccurred.connect(lambda *_: self._on_error(player))
        if kind == MediaKind.VIDEO:
            self._sink = QVideoSink(player)
            self._sink.videoFrameChanged.connect(lambda frame: self._on_frame(player, frame))
            player.setVideoSink(self._sink)  # no audio output: the probe is silent
        self._timer.start(PROBE_TIMEOUT_MS)
        player.setSourceDevice(self._buffer)

    def _on_error(self, player: QMediaPlayer) -> None:
        if player is self._player:
            self._finish(None)

    def _on_status(self, player: QMediaPlayer, status: QMediaPlayer.MediaStatus) -> None:
        if self._current is None or player is not self._player:
            return
        if status == QMediaPlayer.MediaStatus.InvalidMedia:
            self._finish(None)
        elif status == QMediaPlayer.MediaStatus.LoadedMedia:
            _key, kind = self._current
            if kind == MediaKind.AUDIO:
                if self._player.hasAudio():
                    self._finish(ProbeResult(self._player.duration()))
                else:
                    self._finish(None)
            elif not self._player.hasVideo():
                self._finish(None)
            elif self._player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self._player.play()  # the first frame arrives once playing starts

    def _on_frame(self, player: QMediaPlayer, frame: QVideoFrame) -> None:
        if self._current is None or player is not self._player or not frame.isValid():
            return
        image = frame.toImage()
        if not image.isNull():
            self._finish(ProbeResult(self._player.duration(), image))

    def _finish(self, result: ProbeResult | None) -> None:
        if self._current is None:
            return
        key, _kind = self._current
        self._timer.stop()
        player, self._player, self._sink, self._buffer = self._player, None, None, None
        self._current = None
        if player is not None:
            player.stop()
            player.deleteLater()  # its sink and buffer are its children
        self._waiting.discard(key)
        self.finished.emit(key, result)
        QTimer.singleShot(0, self, self._next)


# --- Previews ---


def video_preview(frame: QImage | None, duration_ms: int, max_side: int) -> QPixmap:
    """The film's first frame (or a dark box) with a ▶ in the middle and its length in a corner."""
    if frame is not None and not frame.isNull():
        image = frame.scaled(
            max_side,
            max_side,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        pixmap = QPixmap.fromImage(image)
    else:
        pixmap = QPixmap(*PLACEHOLDER_SIZE)
        pixmap.fill(QColor("#1d2026"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    side = min(pixmap.width(), pixmap.height())
    radius = max(8.0, side * PLAY_MARK_SHARE / 2)
    center = QPointF(pixmap.width() / 2, pixmap.height() / 2)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 150))
    painter.drawEllipse(center, radius, radius)
    triangle = QPolygonF(
        [
            QPointF(center.x() - radius * 0.35, center.y() - radius * 0.5),
            QPointF(center.x() - radius * 0.35, center.y() + radius * 0.5),
            QPointF(center.x() + radius * 0.55, center.y()),
        ]
    )
    painter.setBrush(QColor("#ffffff"))
    painter.drawPolygon(triangle)
    if duration_ms >= 0:
        font = QFont(painter.font())
        font.setPixelSize(max(9, int(side * 0.11)))
        font.setBold(True)
        painter.setFont(font)
        text = format_duration(duration_ms)
        width = painter.fontMetrics().horizontalAdvance(text) + 8
        height = painter.fontMetrics().height() + 2
        box = QRectF(pixmap.width() - width - 4, pixmap.height() - height - 4, width, height)
        path = QPainterPath()
        path.addRoundedRect(box, 4, 4)
        painter.setBrush(QColor(0, 0, 0, 170))
        painter.drawPath(path)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
    painter.end()
    return pixmap


# --- Sound in a bubble ---


class AudioBar(QWidget):
    """▶/⏸, a time slider and "0:12 / 3:45", with the file's name and size below.

    The sound is loaded only on the first ▶ (`load` reads it from the encrypted database).
    """

    def __init__(
        self,
        label: str,
        duration_ms: int,
        load: Callable[[], bytes | None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._load = load
        self._duration_ms = duration_ms
        self.player: QMediaPlayer | None = None
        self._output: QAudioOutput | None = None
        self._seeking = False
        self._pending_seek: int | None = None  # a jump asked for before the sound has loaded

        self.play_button = QToolButton()
        self.play_button.setText("▶")
        self.play_button.setToolTip(texts.PLAY)
        self.play_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_button.setAutoRaise(True)
        self.play_button.clicked.connect(self.toggle)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, max(0, duration_ms))
        self.slider.setMinimumWidth(80)
        self.slider.sliderPressed.connect(self._start_seeking)
        self.slider.sliderReleased.connect(self._end_seeking)
        self.time_label = QLabel()
        self.name_label = QLabel(label)
        self.name_label.setWordWrap(False)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.play_button)
        row.addWidget(self.slider, 1)
        row.addWidget(self.time_label)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)
        layout.addLayout(row)
        layout.addWidget(self.name_label)
        self._show_time(0)

    def set_duration(self, duration_ms: int) -> None:
        self._duration_ms = duration_ms
        self.slider.setRange(0, max(0, duration_ms))
        self._show_time(self.slider.value())

    def is_playing(self) -> bool:
        return (
            self.player is not None
            and self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        )

    def toggle(self) -> None:
        """▶ starts (or resumes) the sound, ⏸ pauses it."""
        player = self._ready_player()
        if player is None:
            return
        if self.is_playing():
            player.pause()
        else:
            if player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                player.setPosition(0)
            player.play()

    def _ready_player(self) -> QMediaPlayer | None:
        """The player, created on first use; None if the sound cannot be read."""
        if self.player is not None:
            return self.player
        data = self._load()
        if not data:
            return None
        player = QMediaPlayer(self)
        self._output = QAudioOutput(player)
        player.setAudioOutput(self._output)
        player.setSourceDevice(memory_device(data, player))
        player.positionChanged.connect(self._on_position)
        player.durationChanged.connect(self._on_duration)
        player.playbackStateChanged.connect(self._on_state)
        player.mediaStatusChanged.connect(self._on_media_status)
        play_exclusively(player)
        self.player = player
        return player

    def _on_position(self, position: int) -> None:
        if not self._seeking:
            self.slider.setValue(position)
        self._show_time(position)

    def _on_duration(self, duration: int) -> None:
        if duration > 0:
            self.set_duration(duration)

    def _on_state(self, state: QMediaPlayer.PlaybackState) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_button.setText("⏸" if playing else "▶")
        self.play_button.setToolTip(texts.PAUSE if playing else texts.PLAY)

    def _start_seeking(self) -> None:
        self._seeking = True

    def _end_seeking(self) -> None:
        self._seeking = False
        self.seek(self.slider.value())

    def seek(self, position_ms: int) -> None:
        """Jump to a moment of the sound (loads it first if needed)."""
        player = self._ready_player()
        if player is None:
            return
        if player.mediaStatus() in (
            QMediaPlayer.MediaStatus.NoMedia,
            QMediaPlayer.MediaStatus.LoadingMedia,
        ):
            self._pending_seek = position_ms  # the decoder ignores jumps until it has loaded
        else:
            player.setPosition(position_ms)
        self.slider.setValue(position_ms)
        self._show_time(position_ms)

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.LoadedMedia and self._pending_seek is not None:
            if self.player is not None:
                self.player.setPosition(self._pending_seek)
            self._pending_seek = None

    def _show_time(self, position_ms: int) -> None:
        self.time_label.setText(
            f"{format_duration(position_ms)} / {format_duration(self._duration_ms)}"
        )

    def set_text_color(self, color: str) -> None:
        for widget in (self.play_button, self.time_label, self.name_label):
            widget.setStyleSheet(f"color: {color}; background: transparent;")
