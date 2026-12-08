"""The Necris app icon, drawn in code (no image files to ship).

A steel "horned" N inside a gold ring with four notches, on a dark disc with an amber glow
(design D, chosen in stage 9). The shapes are our own; only the style (heavy metal, glow) is a
nod to late-90s game logos.

The "unread" variant adds a red dot in the top-right corner. The main window switches between the
two, so the Windows taskbar shows that new messages are waiting without any pop-up (pop-ups are
stored by Windows in an unencrypted history, see docs/06-decyzje.md).
"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
DOT = QColor("#e02424")
DOT_EDGE = QColor("#ffffff")

GRID = 16  # all shapes are given on a 16 x 16 grid and scaled to the icon size
GOLD = (
    (0, "#fff3c4"),
    (0.3, "#e0b04a"),
    (0.5, "#6b4a12"),
    (0.55, "#a8781f"),
    (0.8, "#f2cf6e"),
    (1, "#7a5517"),
)
STEEL = (
    (0, "#ffffff"),
    (0.35, "#b9c2cc"),
    (0.5, "#3b4450"),
    (0.56, "#7d8894"),
    (0.85, "#e3e8ee"),
    (1, "#5d6672"),
)
GLOW = QColor("#ffb02e")
RING_EDGE = QColor("#1a1206")
LETTER_EDGE = QColor("#11151a")
DISC_CENTER = QColor("#2b3038")
DISC_EDGE = QColor("#0c0e11")
LETTER_SCALE = 0.78  # the N is shrunk to fit inside the ring

# Thick N with a spike at the top of the left stem and at the bottom of the right stem.
HORNED_N = (
    (2.6, 13.6),
    (3.6, 12.6),
    (3.6, 4.4),
    (2.2, 2.0),
    (6.8, 2.6),
    (10.2, 8.8),
    (10.2, 3.4),
    (9.2, 2.4),
    (13.4, 2.4),
    (12.4, 3.4),
    (12.4, 11.6),
    (13.8, 14.0),
    (9.2, 13.4),
    (5.8, 7.2),
    (5.8, 12.6),
    (6.8, 13.6),
)
# Cuts in the ring at 12, 6, 9 and 3 o'clock: (x, y, width, height).
NOTCHES = ((7.4, 0.2, 1.2, 2.2), (7.4, 13.6, 1.2, 2.2), (0.2, 7.4, 2.2, 1.2), (13.6, 7.4, 2.2, 1.2))


def app_icon(unread: bool = False, sizes: tuple[int, ...] = ICON_SIZES) -> QIcon:
    """The app icon; with `unread` it has a red dot."""
    icon = QIcon()
    for size in sizes:
        icon.addPixmap(_draw(size, unread))
    return icon


def _draw(size: int, unread: bool) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    unit = size / GRID
    _draw_ring(painter, unit)
    painter.save()
    painter.translate(8 * unit, 8 * unit)
    painter.scale(LETTER_SCALE, LETTER_SCALE)
    painter.translate(-8 * unit, -8 * unit)
    _draw_letter(painter, unit)
    painter.restore()
    if unread:
        radius = 3.5 * unit
        center = QPointF(size - radius - 0.5 * unit, radius + 0.5 * unit)
        painter.setPen(QPen(DOT_EDGE, max(1.0, unit)))
        painter.setBrush(DOT)
        painter.drawEllipse(center, radius, radius)
    painter.end()
    return pixmap


def _metal(top: float, bottom: float, unit: float, stops: tuple) -> QBrush:
    """Vertical gradient with a dark band in the middle, which reads as polished metal."""
    gradient = QLinearGradient(0, top * unit, 0, bottom * unit)
    for position, color in stops:
        gradient.setColorAt(position, QColor(color))
    return QBrush(gradient)


def _draw_ring(painter: QPainter, unit: float) -> None:
    outer = QRectF(0.5 * unit, 0.5 * unit, 15 * unit, 15 * unit)
    inner = QRectF(2 * unit, 2 * unit, 12 * unit, 12 * unit)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for layer in range(5, 0, -1):  # wide and faint first, narrow and strong last
        glow = QColor(GLOW)
        glow.setAlpha(24 * (6 - layer))
        painter.setPen(QPen(glow, layer * 0.35 * unit))
        painter.drawEllipse(outer)
    band = QPainterPath()
    band.addEllipse(outer)
    hole = QPainterPath()
    hole.addEllipse(inner)
    notches = QPainterPath()
    for x, y, width, height in NOTCHES:
        notches.addRect(QRectF(x * unit, y * unit, width * unit, height * unit))
    painter.setPen(QPen(RING_EDGE, max(1.0, 0.3 * unit)))
    painter.setBrush(_metal(0.5, 15.5, unit, GOLD))
    painter.drawPath(band.subtracted(hole).subtracted(notches))
    disc = QRadialGradient(8 * unit, 7 * unit, 7 * unit)
    disc.setColorAt(0, DISC_CENTER)
    disc.setColorAt(1, DISC_EDGE)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(disc))
    painter.drawEllipse(inner)


def _draw_letter(painter: QPainter, unit: float) -> None:
    letter = QPainterPath()
    letter.addPolygon(QPolygonF([QPointF(x * unit, y * unit) for x, y in HORNED_N]))
    letter.closeSubpath()
    painter.save()  # drop shadow, slightly down and right
    painter.translate(0.35 * unit, 0.45 * unit)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 150))
    painter.drawPath(letter)
    painter.restore()
    painter.setPen(
        QPen(
            LETTER_EDGE,
            max(1.0, 0.45 * unit),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.SquareCap,
            Qt.PenJoinStyle.MiterJoin,
        )
    )
    painter.setBrush(_metal(2.0, 14.0, unit, STEEL))
    painter.drawPath(letter)
