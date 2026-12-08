"""Files waiting above the message field until the message is sent (stage 9).

Choosing or dropping a file no longer sends it at once: the user may still want to add text or
more files. Each waiting file is shown as a small chip with its name, size and a ✕ to take it
back. The chips sit in one row that scrolls sideways, so ten files do not push the conversation
off the screen.
"""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QToolButton, QWidget

from client.gui import texts
from common.messages import AttachedFile

MAX_NAME_WIDTH = 220  # pixels; longer names are shortened in the middle ("…")


class StagedFileChip(QFrame):
    """One waiting file: "📎 name (size)" and a ✕ button."""

    remove_clicked = Signal()

    def __init__(self, file: AttachedFile, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 2, 2)
        layout.setSpacing(4)
        size = texts.format_size(len(file.data))
        full = texts.FILE_LINE.format(name=file.name, size=size)
        self.label = QLabel()
        elided_name = self.fontMetrics().elidedText(
            file.name, Qt.TextElideMode.ElideMiddle, MAX_NAME_WIDTH
        )
        self.label.setText(texts.FILE_LINE.format(name=elided_name, size=size))
        self.label.setToolTip(full)
        self.remove_button = QToolButton()
        self.remove_button.setText(texts.STAGED_REMOVE)
        self.remove_button.setToolTip(texts.STAGED_REMOVE_TOOLTIP)
        self.remove_button.setAutoRaise(True)
        self.remove_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_button.clicked.connect(self.remove_clicked)
        layout.addWidget(self.label)
        layout.addWidget(self.remove_button)


class StagedFilesBar(QScrollArea):
    """Row of waiting files; hidden while there are none."""

    remove_requested = Signal(int)  # position of the file in the list

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._row = QWidget()
        self._layout = QHBoxLayout(self._row)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.addStretch(1)
        self.setWidget(self._row)
        self.chips: list[StagedFileChip] = []
        self.hide()

    def set_files(self, files: list[AttachedFile]) -> None:
        for chip in self.chips:
            chip.hide()
            chip.deleteLater()
        self.chips = []
        for position, file in enumerate(files):
            chip = StagedFileChip(file)
            chip.remove_clicked.connect(lambda p=position: self.remove_requested.emit(p))
            self._layout.insertWidget(position, chip)
            self.chips.append(chip)
        if files:
            chip_height = self.chips[0].sizeHint().height()
            self.setFixedHeight(chip_height + self.horizontalScrollBar().sizeHint().height() + 2)
        self.setVisible(bool(files))

    def minimumSizeHint(self) -> QSize:
        """One row of chips is all it needs (a scroll area asks for 68x68 by default)."""
        return QSize(0, self.height() if self.chips else 0)
