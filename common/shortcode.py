import base64
import hashlib

from common.identity import id_to_key

CODE_LENGTH = 12
_CODE_BYTES = 8
_CODE_PERSON = b"messenger-code"
_BASE32_ALPHABET = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")


class InvalidShortCode(ValueError):
    pass


def short_code(user_id: str) -> str:
    key = bytes(id_to_key(user_id))
    digest = hashlib.blake2b(key, digest_size=_CODE_BYTES, person=_CODE_PERSON).digest()
    return base64.b32encode(digest).decode("ascii")[:CODE_LENGTH]


def format_code(code: str) -> str:
    canonical = normalize_code(code)
    return "-".join(canonical[i : i + 4] for i in range(0, CODE_LENGTH, 4))


def normalize_code(text: str) -> str:
    canonical = "".join(ch for ch in text if ch not in " -\t\n").upper()
    if len(canonical) != CODE_LENGTH or not set(canonical) <= _BASE32_ALPHABET:
        raise InvalidShortCode(f"Short code must be {CODE_LENGTH} characters A-Z, 2-7.")
    return canonical


def code_matches(user_id: str, code: str) -> bool:
    return short_code(user_id) == normalize_code(code)
