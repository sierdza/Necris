"""Tests for client/gui/media_viewer.py: one window for pictures, GIFs and films (stage 11).

Real data is used: pictures drawn by Qt, the tiny clips from client/gui/media_samples.py decoded by
Qt Multimedia (FFmpeg). The window gets its files through a `load` function, like in the app.
"""

import pytest
from PySide6.QtCore import QBuffer, QIODevice, QPoint, Qt
from PySide6.QtGui import QColor, QImage, QWheelEvent
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from client.gui import texts
from client.gui.conversation import FileKind
from client.gui.media import AudioBar
from client.gui.media_samples import SAMPLE_GIF, SAMPLE_MP3, SAMPLE_MP4, SAMPLE_WEBM
from client.gui.media_viewer import MediaViewerWindow, ViewerItem

WAIT_MS = 10_000


def _png(width: int, height: int, color: str = "#2f6fdb") -> bytes:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data().data())


FILES = {
    ("m1", 0): _png(2400, 1600),  # bigger than the window: fitted
    ("m2", 0): SAMPLE_MP4,
    ("m3", 0): SAMPLE_GIF,
    ("m4", 0): _png(120, 80, "#c2571a"),  # small: never blown up
    ("m5", 0): b"\x89PNG\r\n\x1a\n" + b"\x00" * 40,  # looks like a PNG, cannot be read
    ("m6", 0): SAMPLE_WEBM,
}
PHOTO = ViewerItem("m1", 0, "wakacje.png", FileKind.PICTURE)
FILM = ViewerItem("m2", 0, "film.mp4", FileKind.VIDEO)
GIF = ViewerItem("m3", 0, "kot.gif", FileKind.ANIMATION)
SMALL = ViewerItem("m4", 0, "ikonka.png", FileKind.PICTURE)
BROKEN = ViewerItem("m5", 0, "zepsute.png", FileKind.PICTURE)
SECOND_FILM = ViewerItem("m6", 0, "drugi.webm", FileKind.VIDEO)
CONVERSATION = [PHOTO, FILM, GIF, SMALL]


@pytest.fixture
def viewer(qtbot):
    window = MediaViewerWindow(lambda message_id, index: FILES.get((message_id, index)))
    qtbot.addWidget(window)
    yield window
    window.close()


def _wheel(view, steps: int) -> None:
    centre = view.viewport().rect().center()
    event = QWheelEvent(
        centre,
        view.viewport().mapToGlobal(centre),
        QPoint(0, 0),
        QPoint(0, 120 * steps),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(view.viewport(), event)


# --- Pictures ---


def test_picture_opens_fitted_to_the_window(qtbot, viewer):
    viewer.open_item(CONVERSATION, PHOTO)
    assert viewer.isVisible()
    assert viewer.windowTitle() == "wakacje.png – Necris"
    assert viewer.picture.item.pixmap().size().width() == 2400  # full picture, not the preview
    qtbot.waitUntil(lambda: viewer.picture.zoom() < 1, timeout=WAIT_MS)
    shown = viewer.picture.mapFromScene(viewer.picture.item.boundingRect()).boundingRect()
    assert viewer.picture.viewport().rect().adjusted(-2, -2, 2, 2).contains(shown)
    assert viewer.zoom_bar.isVisible() and not viewer.film_bar.isVisible()


def test_small_picture_is_not_blown_up(qtbot, viewer):
    viewer.open_item(CONVERSATION, SMALL)
    assert viewer.picture.zoom() == 1.0
    assert viewer.zoom_label.text() == "100%"


def test_wheel_and_keys_zoom_the_picture(qtbot, viewer):
    viewer.open_item(CONVERSATION, PHOTO)
    fitted = viewer.picture.zoom()
    _wheel(viewer.picture, 2)
    assert viewer.picture.zoom() == pytest.approx(fitted * 1.25**2)
    QTest.keyClick(viewer, Qt.Key.Key_Minus)
    assert viewer.picture.zoom() == pytest.approx(fitted * 1.25)
    QTest.keyClick(viewer, Qt.Key.Key_Plus)
    assert viewer.picture.zoom() == pytest.approx(fitted * 1.25**2)
    assert viewer.zoom_label.text() == f"{round(fitted * 1.25**2 * 100)}%"


def test_actual_size_and_fit_buttons(qtbot, viewer):
    viewer.open_item(CONVERSATION, PHOTO)
    fitted = viewer.picture.zoom()
    qtbot.mouseClick(viewer.actual_size_button, Qt.MouseButton.LeftButton)
    assert viewer.picture.zoom() == 1.0
    assert viewer.picture.horizontalScrollBar().maximum() > 0  # bigger than the window now
    qtbot.mouseClick(viewer.fit_button, Qt.MouseButton.LeftButton)
    assert viewer.picture.zoom() == pytest.approx(fitted)


def test_zoomed_picture_can_be_dragged(qtbot, viewer):
    viewer.open_item(CONVERSATION, PHOTO)
    viewer.picture.actual_size()
    bar = viewer.picture.horizontalScrollBar()
    before = bar.value()
    centre = viewer.picture.viewport().rect().center()
    QTest.mousePress(viewer.picture.viewport(), Qt.MouseButton.LeftButton, pos=centre)
    QTest.mouseMove(viewer.picture.viewport(), centre + QPoint(-150, 0))
    QTest.mouseRelease(
        viewer.picture.viewport(), Qt.MouseButton.LeftButton, pos=centre + QPoint(-150, 0)
    )
    assert bar.value() > before


def test_fitted_picture_follows_the_window_size(qtbot, viewer):
    viewer.open_item(CONVERSATION, PHOTO)
    small = viewer.picture.zoom()
    viewer.resize(1400, 1000)
    qtbot.waitUntil(lambda: viewer.picture.zoom() > small, timeout=WAIT_MS)


def test_picture_that_cannot_be_read_shows_a_message(qtbot, viewer):
    viewer.open_item([BROKEN], BROKEN)
    assert viewer.error_label.isVisible()
    assert viewer.error_label.text() == texts.PICTURE_FAILED
    assert viewer.picture.item.pixmap().isNull()


# --- GIF ---


def test_gif_moves_in_the_window(qtbot, viewer):
    viewer.open_item(CONVERSATION, GIF)
    qtbot.waitUntil(viewer.is_animating, timeout=WAIT_MS)
    assert not viewer.picture.item.pixmap().isNull()
    QTest.keyClick(viewer, Qt.Key.Key_Plus)  # can be zoomed like a picture
    assert viewer.picture.zoom() == pytest.approx(1.25)


def test_gif_keeps_its_zoom_while_it_moves(qtbot, viewer):
    viewer.open_item(CONVERSATION, GIF)
    viewer.zoom_by(2.0)
    frames = []
    viewer._movie.frameChanged.connect(frames.append)
    qtbot.waitUntil(lambda: len(frames) >= 2, timeout=WAIT_MS)
    assert viewer.picture.zoom() == pytest.approx(2.0)


# --- Films ---


def test_film_opens_and_plays(qtbot, viewer):
    viewer.open_item(CONVERSATION, FILM)
    assert viewer.windowTitle() == "film.mp4 – Necris"
    assert viewer.film_bar.isVisible() and not viewer.zoom_bar.isVisible()
    qtbot.waitUntil(viewer.is_playing, timeout=WAIT_MS)
    qtbot.waitUntil(lambda: viewer.slider.maximum() >= 900, timeout=WAIT_MS)
    assert viewer.time_label.text().endswith("/ 0:01")


def test_space_pauses_and_resumes_a_film(qtbot, viewer):
    viewer.open_item(CONVERSATION, FILM)
    qtbot.waitUntil(viewer.is_playing, timeout=WAIT_MS)
    QTest.keyClick(viewer, Qt.Key.Key_Space)
    qtbot.waitUntil(lambda: not viewer.is_playing(), timeout=WAIT_MS)
    assert viewer.play_button.toolTip() == "Odtwórz"
    QTest.keyClick(viewer, Qt.Key.Key_Space)
    qtbot.waitUntil(viewer.is_playing, timeout=WAIT_MS)


def test_space_after_clicking_a_button_still_pauses(qtbot, viewer):
    """Space must not "click" the last used button (e.g. › would jump to the next file)."""
    viewer.open_item(CONVERSATION, FILM)
    qtbot.waitUntil(viewer.is_playing, timeout=WAIT_MS)
    qtbot.mouseClick(viewer.mute_button, Qt.MouseButton.LeftButton)
    QTest.keyClick(viewer, Qt.Key.Key_Space)
    qtbot.waitUntil(lambda: not viewer.is_playing(), timeout=WAIT_MS)
    assert viewer.current == FILM


def test_slider_jumps_within_the_film(qtbot, viewer):
    viewer.open_item(CONVERSATION, FILM)
    qtbot.waitUntil(lambda: viewer.player.duration() > 0, timeout=WAIT_MS)
    viewer.player.pause()
    viewer.seek(600)
    qtbot.waitUntil(lambda: viewer.player.position() >= 600, timeout=WAIT_MS)


def test_mute_and_volume(qtbot, viewer):
    viewer.open_item(CONVERSATION, FILM)
    qtbot.mouseClick(viewer.mute_button, Qt.MouseButton.LeftButton)
    assert viewer.audio.isMuted()
    assert viewer.mute_button.toolTip() == "Włącz dźwięk"
    viewer.volume_slider.setValue(30)
    assert viewer.audio.volume() == pytest.approx(0.3, abs=0.01)


def test_next_film_replaces_the_previous_one(qtbot, viewer):
    viewer.open_item(CONVERSATION, FILM)
    viewer.open_item([SECOND_FILM], SECOND_FILM)
    assert viewer.windowTitle() == "drugi.webm – Necris"
    qtbot.waitUntil(viewer.is_playing, timeout=WAIT_MS)


def test_film_and_sound_do_not_play_at_the_same_time(qtbot, viewer):
    bar = AudioBar("🎵 dzwiek.mp3 (1 KB)", 1000, lambda: SAMPLE_MP3)
    qtbot.addWidget(bar)
    bar.toggle()
    qtbot.waitUntil(bar.is_playing, timeout=WAIT_MS)
    viewer.open_item(CONVERSATION, FILM)
    qtbot.waitUntil(lambda: viewer.is_playing() and not bar.is_playing(), timeout=WAIT_MS)


# --- Going through the conversation ---


def test_arrows_go_through_the_conversation_in_order(qtbot, viewer):
    viewer.open_item(CONVERSATION, PHOTO)
    assert viewer.counter_label.text() == "1 / 4"
    assert not viewer.previous_button.isEnabled() and viewer.next_button.isEnabled()
    QTest.keyClick(viewer, Qt.Key.Key_Right)
    assert viewer.current == FILM and viewer.counter_label.text() == "2 / 4"
    qtbot.mouseClick(viewer.next_button, Qt.MouseButton.LeftButton)
    assert viewer.current == GIF
    QTest.keyClick(viewer, Qt.Key.Key_Right)
    assert viewer.current == SMALL and viewer.counter_label.text() == "4 / 4"
    assert not viewer.next_button.isEnabled()
    QTest.keyClick(viewer, Qt.Key.Key_Right)  # no wrapping around
    assert viewer.current == SMALL
    QTest.keyClick(viewer, Qt.Key.Key_Left)
    assert viewer.current == GIF


def test_leaving_a_film_stops_it(qtbot, viewer):
    viewer.open_item(CONVERSATION, FILM)
    qtbot.waitUntil(viewer.is_playing, timeout=WAIT_MS)
    film_player = viewer.player
    QTest.keyClick(viewer, Qt.Key.Key_Right)
    assert viewer.current == GIF
    assert film_player.playbackState() == QMediaPlayer.PlaybackState.StoppedState
    assert not viewer.is_playing()


def test_sounds_and_other_files_are_not_in_the_list(qtbot, viewer):
    sound = ViewerItem("m9", 0, "glos.mp3", FileKind.AUDIO)
    document = ViewerItem("m8", 0, "umowa.pdf", FileKind.FILE)
    viewer.open_item([PHOTO, sound, document, FILM], PHOTO)
    assert viewer.items == [PHOTO, FILM]
    assert viewer.counter_label.text() == "1 / 2"


def test_new_files_join_the_list_and_the_shown_one_stays(qtbot, viewer):
    viewer.open_item([PHOTO, FILM], FILM)
    viewer.update_items([PHOTO, FILM, GIF])
    assert viewer.current == FILM
    assert viewer.counter_label.text() == "2 / 3"
    assert viewer.next_button.isEnabled()


# --- Window ---


def test_full_screen_with_the_button_double_click_and_esc(qtbot, viewer):
    viewer.open_item(CONVERSATION, PHOTO)
    qtbot.mouseClick(viewer.full_screen_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(viewer.isFullScreen, timeout=WAIT_MS)
    QTest.keyClick(viewer, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: not viewer.isFullScreen(), timeout=WAIT_MS)
    assert viewer.isVisible()  # the first Esc only leaves full screen
    qtbot.mouseDClick(viewer.picture.viewport(), Qt.MouseButton.LeftButton)
    qtbot.waitUntil(viewer.isFullScreen, timeout=WAIT_MS)
    QTest.keyClick(viewer, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: not viewer.isFullScreen(), timeout=WAIT_MS)
    viewer.open_item(CONVERSATION, FILM)
    qtbot.mouseDClick(viewer.video, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(viewer.isFullScreen, timeout=WAIT_MS)


def test_esc_outside_full_screen_closes_the_window(qtbot, viewer):
    viewer.open_item(CONVERSATION, FILM)
    qtbot.waitUntil(viewer.is_playing, timeout=WAIT_MS)
    QTest.keyClick(viewer, Qt.Key.Key_Escape)
    assert not viewer.isVisible()
    assert viewer.player.playbackState() == QMediaPlayer.PlaybackState.StoppedState


def test_save_button_asks_for_the_file_shown(qtbot, viewer):
    viewer.open_item(CONVERSATION, PHOTO)
    QTest.keyClick(viewer, Qt.Key.Key_Right)
    with qtbot.waitSignal(viewer.save_requested) as signal:
        qtbot.mouseClick(viewer.save_button, Qt.MouseButton.LeftButton)
    assert signal.args == ["m2", 0]


def test_window_can_be_stretched_but_not_squeezed_to_nothing(qtbot, viewer):
    viewer.open_item(CONVERSATION, FILM)
    viewer.resize(1600, 1000)
    qtbot.waitUntil(lambda: viewer.width() == 1600, timeout=WAIT_MS)
    viewer.resize(10, 10)
    qtbot.waitUntil(lambda: viewer.width() < 1600, timeout=WAIT_MS)
    assert viewer.video.width() >= 320 and viewer.video.height() >= 180
