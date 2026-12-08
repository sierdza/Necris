"""Tests for client/gui/widgets.py: shortened labels and minimum sizes that fit the content."""

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from client.gui.widgets import (
    MIN_ELIDED_WIDTH,
    ElidedLabel,
    fit_minimum_size,
    keep_minimum_size_fitted,
)

LONG_TEXT = "Bardzo długi tekst, który na pewno nie zmieści się w wąskim oknie. " * 5


def test_long_text_is_shortened_with_an_ellipsis(qtbot):
    label = ElidedLabel(LONG_TEXT)
    qtbot.addWidget(label)
    label.resize(200, 30)
    assert label.displayed_text().endswith("…")
    assert len(label.displayed_text()) < len(LONG_TEXT)
    assert label.text() == LONG_TEXT  # the full text is kept


def test_short_text_is_shown_whole(qtbot):
    label = ElidedLabel("Bartek")
    qtbot.addWidget(label)
    label.resize(300, 30)
    assert label.displayed_text() == "Bartek"


def test_long_text_does_not_widen_the_window(qtbot):
    label = ElidedLabel(LONG_TEXT)
    qtbot.addWidget(label)
    assert label.minimumSizeHint().width() == MIN_ELIDED_WIDTH


def test_minimum_height_fits_wrapped_text_at_minimum_width(qtbot):
    window = QWidget()
    qtbot.addWidget(window)
    layout = QVBoxLayout(window)
    label = QLabel(LONG_TEXT)
    label.setWordWrap(True)
    layout.addWidget(label)
    window.setMinimumWidth(200)

    fit_minimum_size(window)
    assert window.minimumWidth() >= 200
    assert window.minimumHeight() >= layout.totalHeightForWidth(window.minimumWidth())

    window.show()
    window.resize(1, 1)  # asking for less gives the minimum, where the whole text fits
    assert label.height() >= label.heightForWidth(label.width())


def test_widget_without_layout_is_left_alone(qtbot):
    window = QWidget()
    qtbot.addWidget(window)
    fit_minimum_size(window)
    assert window.minimumSize().toTuple() == (0, 0)


def test_minimum_height_follows_content_added_after_showing(qtbot):
    """Like the short code appearing in the settings window after it was opened."""
    window = QWidget()
    qtbot.addWidget(window)
    layout = QVBoxLayout(window)
    label = QLabel("krótko")
    label.setWordWrap(True)
    layout.addWidget(label)
    window.setMinimumWidth(200)
    keep_minimum_size_fitted(window)
    window.show()
    before = window.minimumHeight()

    label.setText(LONG_TEXT)
    qtbot.waitUntil(lambda: window.minimumHeight() > before)
    window.resize(1, 1)
    assert window.minimumHeight() >= layout.totalHeightForWidth(window.minimumWidth())
