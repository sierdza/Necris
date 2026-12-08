"""Tests for films, sounds and animated GIFs in the window (stage 10).

client/gui/media.py (probe, ▶ preview, sound bar, one recording at a time) and the animated GIF
in a bubble; the viewer window is tested in tests/test_media_viewer.py. Real tiny clips from
client/gui/media_samples.py are decoded by Qt Multimedia (FFmpeg) – nothing is mocked.
"""

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtMultimedia import QMediaPlayer

from client.core.media import MediaKind
from client.gui.conversation import (
    AnimatedFileButton,
    ConversationView,
    FileEntry,
    FileKind,
    MessageEntry,
)
from client.gui.images import PREVIEW_SIDE, is_animated, read_image
from client.gui.media import AudioBar, MediaProbe, ProbeResult, video_preview
from client.gui.media_samples import SAMPLE_GIF, SAMPLE_MP3, SAMPLE_MP4, SAMPLE_WEBM

WAIT_MS = 10_000
PLAYING = QMediaPlayer.PlaybackState.PlayingState


def _probe(qtbot, data: bytes, kind: MediaKind) -> ProbeResult | None:
    probe = MediaProbe()
    results = []
    probe.finished.connect(lambda key, result: results.append((key, result)))
    probe.request("klucz", data, kind)
    qtbot.waitUntil(lambda: bool(results), timeout=WAIT_MS)
    assert results[0][0] == "klucz"
    return results[0][1]


# --- Probe ---


@pytest.mark.parametrize("sample", [SAMPLE_MP4, SAMPLE_WEBM])
def test_probe_finds_the_first_frame_and_length_of_a_film(qtbot, sample):
    result = _probe(qtbot, sample, MediaKind.VIDEO)
    assert result is not None
    assert result.frame is not None and result.frame.size().toTuple() == (48, 32)
    assert 900 <= result.duration_ms <= 1100


def test_probe_finds_the_length_of_a_sound(qtbot):
    result = _probe(qtbot, SAMPLE_MP3, MediaKind.AUDIO)
    assert result is not None
    assert result.frame is None
    assert 900 <= result.duration_ms <= 1200


def test_broken_film_is_reported_as_not_playable(qtbot):
    fake = SAMPLE_MP4[:32] + b"\x00" * 4000  # the right signature, nothing behind it
    assert _probe(qtbot, fake, MediaKind.VIDEO) is None


def test_probe_handles_several_files_one_after_another(qtbot):
    probe = MediaProbe()
    done = {}
    probe.finished.connect(lambda key, result: done.__setitem__(key, result))
    probe.request("film", SAMPLE_MP4, MediaKind.VIDEO)
    probe.request("dźwięk", SAMPLE_MP3, MediaKind.AUDIO)
    probe.request("film", SAMPLE_MP4, MediaKind.VIDEO)  # asked twice: probed once
    qtbot.waitUntil(lambda: len(done) == 2 and not probe.is_busy(), timeout=WAIT_MS)
    assert done["film"].frame is not None
    assert done["dźwięk"].frame is None


# --- Preview with ▶ ---


def test_film_preview_has_a_play_mark_in_the_middle(qtbot):
    result = _probe(qtbot, SAMPLE_MP4, MediaKind.VIDEO)
    pixmap = video_preview(result.frame, result.duration_ms, PREVIEW_SIDE)
    assert max(pixmap.width(), pixmap.height()) == PREVIEW_SIDE  # as big as a photo preview
    image = pixmap.toImage()
    center = image.pixelColor(image.width() // 2, image.height() // 2)
    assert center == QColor("#ffffff")  # the white triangle


def test_film_without_a_known_frame_gets_a_dark_box_with_the_mark(qtbot):
    pixmap = video_preview(None, -1, PREVIEW_SIDE)
    image = pixmap.toImage()
    assert image.pixelColor(3, 3).lightness() < 60
    assert image.pixelColor(image.width() // 2, image.height() // 2) == QColor("#ffffff")


# --- Sound in a bubble, one recording at a time ---


def _audio_bar(qtbot, data: bytes = SAMPLE_MP3) -> AudioBar:
    bar = AudioBar("🎵 dzwiek.mp3 (1 KB)", 1000, lambda: data)
    qtbot.addWidget(bar)
    bar.show()
    return bar


def test_sound_plays_and_pauses_in_the_bubble(qtbot):
    bar = _audio_bar(qtbot)
    assert bar.player is None  # nothing is decoded before the first ▶
    assert bar.time_label.text() == "0:00 / 0:01"

    qtbot.mouseClick(bar.play_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(bar.is_playing, timeout=WAIT_MS)
    assert bar.play_button.text() == "⏸"

    qtbot.mouseClick(bar.play_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: not bar.is_playing(), timeout=WAIT_MS)
    assert bar.play_button.text() == "▶"


def test_sound_slider_jumps_to_a_moment(qtbot):
    bar = _audio_bar(qtbot)
    bar.seek(500)
    qtbot.waitUntil(lambda: bar.player.position() >= 500, timeout=WAIT_MS)
    assert bar.time_label.text().startswith("0:00 /")  # 0.5 s is still "0:00"


def test_starting_a_second_sound_pauses_the_first(qtbot):
    first, second = _audio_bar(qtbot), _audio_bar(qtbot)
    first.toggle()
    qtbot.waitUntil(first.is_playing, timeout=WAIT_MS)
    second.toggle()
    qtbot.waitUntil(lambda: second.is_playing() and not first.is_playing(), timeout=WAIT_MS)


def test_sound_that_cannot_be_read_does_not_start(qtbot):
    bar = _audio_bar(qtbot, data=b"")
    bar.toggle()
    assert bar.player is None and not bar.is_playing()


# --- Animated GIF ---


def test_gif_with_several_frames_is_recognised_as_animated():
    assert is_animated(SAMPLE_GIF)
    still = read_image(SAMPLE_GIF, PREVIEW_SIDE)
    assert still is not None  # still a normal picture for the preview


def _gif_entry(message_id: str, outgoing: bool = False) -> MessageEntry:
    preview = read_image(SAMPLE_GIF, PREVIEW_SIDE)
    file = FileEntry(
        0,
        "📎 kot.gif (2 KB)",
        QPixmap.fromImage(preview),
        FileKind.ANIMATION,
        load=lambda: SAMPLE_GIF,
    )
    return MessageEntry(message_id, outgoing, "10:00", "", (file,))


def _gif_button(view: ConversationView, message_id: str) -> AnimatedFileButton:
    [button] = view.bubble(message_id).file_buttons
    assert isinstance(button, AnimatedFileButton)
    return button


@pytest.fixture
def view(qtbot):
    widget = ConversationView()
    qtbot.addWidget(widget)
    widget.resize(600, 400)
    widget.show()
    qtbot.waitExposed(widget)
    return widget


def test_gif_moves_by_itself_in_the_bubble(qtbot, view):
    view.show_messages("peer", [_gif_entry("gif")])
    button = _gif_button(view, "gif")
    qtbot.waitUntil(button.is_running, timeout=WAIT_MS)
    first = button.movie.currentFrameNumber()
    qtbot.waitUntil(lambda: button.movie.currentFrameNumber() != first, timeout=WAIT_MS)


def test_gif_out_of_view_stops(qtbot, view):
    text = [MessageEntry(f"t{n}", False, "10:00", f"Wiadomość {n}") for n in range(40)]
    view.show_messages("peer", [_gif_entry("gif"), *text])  # the GIF is far above
    button = _gif_button(view, "gif")
    qtbot.waitUntil(lambda: view.verticalScrollBar().value() > 0, timeout=WAIT_MS)
    qtbot.waitUntil(lambda: not button.is_running(), timeout=WAIT_MS)
    view.verticalScrollBar().setValue(0)  # scrolled up to it: it moves again
    qtbot.waitUntil(button.is_running, timeout=WAIT_MS)
    top = button.mapTo(view.viewport(), QPoint(0, 0)).y()
    assert top < view.viewport().height()


def test_gif_stops_while_the_window_is_minimised(qtbot, view):
    view.show_messages("peer", [_gif_entry("gif")])
    button = _gif_button(view, "gif")
    qtbot.waitUntil(button.is_running, timeout=WAIT_MS)
    view.set_animations_allowed(False)
    assert not button.is_running()
    view.set_animations_allowed(True)
    assert button.is_running()


def test_bubble_switches_from_placeholder_to_player_when_the_length_is_known(qtbot, view):
    def load() -> bytes:  # stands in for the database
        return SAMPLE_MP3

    waiting = FileEntry(0, "🎵 a.mp3 (1 KB)", None, FileKind.AUDIO, -1, load=load)
    view.show_messages("peer", [MessageEntry("m", False, "10:00", "", (waiting,))])
    [bar] = view.bubble("m").audio_bars
    assert bar.time_label.text().endswith("/ –:––")
    known = FileEntry(0, "🎵 a.mp3 (1 KB)", None, FileKind.AUDIO, 1000, load=load)
    view.show_messages("peer", [MessageEntry("m", False, "10:00", "", (known,))])
    assert view.bubble("m").audio_bars == [bar]  # the same player, not a new one
    assert bar.time_label.text().endswith("/ 0:01")
