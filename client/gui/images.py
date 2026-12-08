"""Pictures: reading images safely, preparing my avatar, drawing avatars of contacts.

Images come from other people, so they are treated as untrusted input. A picture is decoded only
if its format is on a short list and its size (read from the header, before decoding) is
reasonable; Qt's allocation limit is a second guard. A received avatar must be a PNG or JPEG of at
most 256 x 256 pixels, otherwise the initials are shown instead. My own avatar is cut to a square,
scaled to 256 x 256 and saved as JPEG small enough to send (MAX_AVATAR_BYTES).
"""

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QImageReader, QPainter, QPainterPath, QPixmap

from common.messages import MAX_AVATAR_BYTES

AVATAR_SIDE = 256
PREVIEW_SIDE = 200
MAX_SOURCE_PIXELS = 40_000_000  # about 8000 x 5000; bigger pictures are not decoded at all
ALLOCATION_LIMIT_MB = 256
PREVIEW_FORMATS = frozenset({"png", "jpeg", "gif", "bmp", "webp"})
AVATAR_FORMATS = frozenset({"png", "jpeg"})
JPEG_QUALITIES = (90, 80, 70, 60, 50, 40, 30)
INITIALS_COLORS = ("#2f6fdb", "#2e9d5b", "#c2571a", "#8a4fd1", "#c2304f", "#2b8c99")


class InvalidImage(ValueError):
    """The file is not a picture we can use (unknown format, broken or far too big)."""


def _reader(data: bytes) -> tuple[QImageReader, QBuffer]:
    QImageReader.setAllocationLimit(ALLOCATION_LIMIT_MB)
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    reader.setDecideFormatFromContent(True)
    return reader, buffer  # the buffer must live as long as the reader


def read_image(
    data: bytes, max_side: int, formats: frozenset[str] = PREVIEW_FORMATS
) -> QImage | None:
    """Decode a picture, scaled down to fit max_side x max_side. None if it is not safe to show."""
    reader, _buffer = _reader(data)
    size = reader.size()
    if (
        bytes(reader.format().data()).decode("ascii", "replace") not in formats
        or not size.isValid()
        or size.width() * size.height() > MAX_SOURCE_PIXELS
    ):
        return None
    if max(size.width(), size.height()) > max_side:
        reader.setScaledSize(size.scaled(max_side, max_side, Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    return None if image.isNull() else image


def is_animated(data: bytes) -> bool:
    """A GIF with more than one frame (stage 10: such pictures move in the bubble)."""
    reader, _buffer = _reader(data)
    if bytes(reader.format().data()) != b"gif":
        return False
    return reader.supportsAnimation() and reader.imageCount() > 1


def read_avatar(data: bytes) -> QImage | None:
    """A received avatar: PNG or JPEG of at most 256 x 256 pixels, else None."""
    reader, _buffer = _reader(data)
    size = reader.size()
    if (
        bytes(reader.format().data()).decode("ascii", "replace") not in AVATAR_FORMATS
        or not size.isValid()
        or size.width() > AVATAR_SIDE
        or size.height() > AVATAR_SIDE
    ):
        return None
    image = reader.read()
    return None if image.isNull() else image


def make_avatar(data: bytes) -> bytes:
    """Turn any picture into my avatar: square, 256 x 256, JPEG within MAX_AVATAR_BYTES.

    Raises InvalidImage if the picture cannot be read.
    """
    image = read_image(data, max_side=4 * AVATAR_SIDE)
    if image is None:
        raise InvalidImage("Not a supported picture.")
    side = min(image.width(), image.height())
    square = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
    scaled = square.scaled(
        AVATAR_SIDE,
        AVATAR_SIDE,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    # JPEG has no transparency: transparent parts become white instead of black.
    flat = QImage(scaled.size(), QImage.Format.Format_RGB32)
    flat.fill(Qt.GlobalColor.white)
    painter = QPainter(flat)
    painter.drawImage(0, 0, scaled)
    painter.end()
    for quality in JPEG_QUALITIES:
        encoded = _encode_jpeg(flat, quality)
        if len(encoded) <= MAX_AVATAR_BYTES:
            return encoded
    raise InvalidImage("The picture cannot be made small enough.")


def _encode_jpeg(image: QImage, quality: int) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPEG", quality)
    return bytes(buffer.data().data())


def round_avatar(image: QImage | None, name: str, size: int) -> QPixmap:
    """A round avatar of the given size: the picture, or the first letter of the name."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    circle = QPainterPath()
    circle.addEllipse(QRectF(0, 0, size, size))
    painter.setClipPath(circle)
    if image is not None:
        painter.drawImage(QRectF(0, 0, size, size), image)
    else:
        letter = next((c for c in name if c.isalnum()), "?").upper()
        painter.fillRect(0, 0, size, size, QColor(_color_for(name)))
        font = QFont(painter.font())
        font.setPixelSize(max(1, int(size * 0.5)))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(Qt.GlobalColor.white)
        painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, letter)
    painter.end()
    return pixmap


def _color_for(name: str) -> str:
    """The same name always gets the same colour."""
    return INITIALS_COLORS[sum(map(ord, name)) % len(INITIALS_COLORS)]


def preview_size() -> QSize:
    return QSize(PREVIEW_SIDE, PREVIEW_SIDE)
