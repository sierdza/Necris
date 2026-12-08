from enum import StrEnum

HEADER_BYTES = 64

_AUDIO_BRANDS = frozenset({b"M4A ", b"M4B ", b"M4P ", b"F4A ", b"F4B "})
_VIDEO_BRANDS = frozenset(
    {
        b"isom",
        b"iso2",
        b"iso4",
        b"iso5",
        b"iso6",
        b"mp41",
        b"mp42",
        b"avc1",
        b"M4V ",
        b"M4VH",
        b"M4VP",
        b"qt  ",
        b"3gp4",
        b"3gp5",
        b"3gp6",
        b"3g2a",
        b"dash",
        b"MSNV",
        b"mmp4",
        b"f4v ",
    }
)
_EBML = b"\x1a\x45\xdf\xa3"
_MP3_BITRATE_BAD = 0b1111
_MP3_RATE_BAD = 0b11


class MediaKind(StrEnum):
    VIDEO = "video"
    AUDIO = "audio"


def media_kind(data: bytes) -> MediaKind | None:
    head = data[:HEADER_BYTES]
    if len(head) < 12:
        return None
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in _AUDIO_BRANDS:
            return MediaKind.AUDIO
        if brand in _VIDEO_BRANDS:
            return MediaKind.VIDEO
        return None
    if head.startswith(_EBML):
        return MediaKind.VIDEO
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return MediaKind.AUDIO
    if head.startswith((b"OggS", b"fLaC", b"ID3")):
        return MediaKind.AUDIO
    if _is_mpeg_audio_frame(head):
        return MediaKind.AUDIO
    return None


def _is_mpeg_audio_frame(head: bytes) -> bool:
    if head[0] != 0xFF or head[1] & 0xE0 != 0xE0:
        return False
    is_adts_aac_header = head[1] & 0xF6 == 0xF0
    if is_adts_aac_header:
        return True
    version = (head[1] >> 3) & 0b11
    layer = (head[1] >> 1) & 0b11
    bitrate = head[2] >> 4
    rate = (head[2] >> 2) & 0b11
    return version != 0b01 and layer != 0 and bitrate != _MP3_BITRATE_BAD and rate != _MP3_RATE_BAD


def format_duration(milliseconds: int) -> str:
    if milliseconds < 0:
        return "–:––"
    seconds = milliseconds // 1000
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"
