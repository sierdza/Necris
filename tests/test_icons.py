"""Tests for client/gui/icons.py: the app icon and its variant with a red dot."""

from PySide6.QtGui import QColor

from client.gui.icons import DOT, ICON_SIZES, app_icon


def _corner_color(icon, size: int = 64) -> QColor:
    image = icon.pixmap(size, size).toImage()
    return image.pixelColor(int(size * 0.8), int(size * 0.2))  # middle of the dot


def test_unread_icon_has_a_red_dot_in_the_corner(qtbot):
    assert _corner_color(app_icon(unread=True)) == DOT


def test_normal_icon_has_no_red_dot(qtbot):
    assert _corner_color(app_icon(unread=False)) != DOT


def test_icon_is_drawn_for_every_taskbar_size(qtbot):
    sizes = {size.width() for size in app_icon().availableSizes()}
    assert sizes == set(ICON_SIZES)
