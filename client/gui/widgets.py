"""Small building blocks shared by the windows.

Qt computes the minimum size of a window with word-wrapped labels for a guessed width, which
differs between systems and fonts (on Windows it let controls get squeezed, while Linux was fine).
fit_minimum_size() fixes the minimum height for the window's real minimum width, and ElidedLabel
shortens a long single-line text with "…" instead of wrapping it. keep_minimum_size_fitted()
repeats the fit whenever the content changes (new text, fonts resolved late on Windows).
"""

from PySide6.QtCore import QEvent, QObject, QSize, Qt
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import QLabel, QLayout, QSizePolicy, QWidget

MIN_ELIDED_WIDTH = 80


class ElidedLabel(QLabel):
    """One-line label that ends with "…" when the text does not fit."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def minimumSizeHint(self) -> QSize:
        return QSize(MIN_ELIDED_WIDTH, super().minimumSizeHint().height())

    def displayed_text(self) -> str:
        """The text as it fits in the current width."""
        metrics = self.fontMetrics()
        return metrics.elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setFont(self.font())
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(self.rect(), int(self.alignment()), self.displayed_text())


def fit_minimum_size(window: QWidget) -> None:
    """Set the window's minimum height to what its content needs at the minimum width."""
    layout = window.layout()
    if layout is None:
        return
    layout.activate()
    width = max(window.minimumWidth(), layout.minimumSize().width())
    height = layout.minimumSize().height()
    if layout.hasHeightForWidth():
        height = max(height, layout.totalHeightForWidth(width))
    window.setMinimumSize(width, max(window.minimumHeight(), height))


class _MinimumSizeKeeper(QObject):
    _EVENTS = (QEvent.Type.Show, QEvent.Type.LayoutRequest, QEvent.Type.FontChange)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in self._EVENTS and isinstance(watched, QWidget):
            fit_minimum_size(watched)
        return False  # the window still handles the event normally


def keep_minimum_size_fitted(window: QWidget) -> None:
    """Refit the window's minimum size on showing and whenever its layout changes."""
    keeper = _MinimumSizeKeeper(window)  # owned by the window, lives as long as it does
    window.installEventFilter(keeper)


def fix_size_to_content(window: QWidget) -> None:
    """Small forms: the window is exactly as big as its content and cannot be stretched.

    The width comes from the widest control (give the main input field a minimum width);
    the window still grows by itself when content appears, e.g. an error message.
    """
    layout = window.layout()
    if layout is not None:
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
