import base64
import hashlib

from nacl.public import PrivateKey, PublicKey
from nacl.signing import SigningKey, VerifyKey

KEY_LENGTH = 32
CHECKSUM_LENGTH = 2
ID_LENGTH = 55

_CHECKSUM_PERSON = b"messenger-id"
_FINGERPRINT_PERSON = b"messenger-fp"


class InvalidUserId(ValueError):
    pass


def _checksum(key: bytes) -> bytes:
    return hashlib.blake2b(key, digest_size=CHECKSUM_LENGTH, person=_CHECKSUM_PERSON).digest()


def key_to_id(public_key: VerifyKey) -> str:
    raw = bytes(public_key)
    encoded = base64.b32encode(raw + _checksum(raw))
    return encoded.decode("ascii").rstrip("=").lower()


def id_to_key(user_id: str) -> VerifyKey:
    text = user_id.strip().lower()
    if len(text) != ID_LENGTH:
        raise InvalidUserId(f"User ID must be {ID_LENGTH} characters long, got {len(text)}.")
    try:
        raw = base64.b32decode(text.upper() + "=", casefold=False)
    except ValueError as error:
        raise InvalidUserId("User ID contains invalid characters.") from error
    key, checksum = raw[:KEY_LENGTH], raw[KEY_LENGTH:]
    if _checksum(key) != checksum:
        raise InvalidUserId("User ID contains a typo (checksum mismatch).")
    return VerifyKey(key)


def encryption_key_from_id(user_id: str) -> PublicKey:
    return id_to_key(user_id).to_curve25519_public_key()


def fingerprint(user_id: str) -> str:
    key = bytes(id_to_key(user_id))
    digest = hashlib.blake2b(key, digest_size=10, person=_FINGERPRINT_PERSON).hexdigest().upper()
    return " ".join(digest[i : i + 4] for i in range(0, len(digest), 4))


class Identity:
    def __init__(self, signing_key: SigningKey) -> None:
        self._signing_key = signing_key

    @classmethod
    def generate(cls) -> "Identity":
        return cls(SigningKey.generate())

    @classmethod
    def from_bytes(cls, seed: bytes) -> "Identity":
        if len(seed) != KEY_LENGTH:
            raise ValueError(f"Private key must be {KEY_LENGTH} bytes long.")
        return cls(SigningKey(seed))

    def to_bytes(self) -> bytes:
        return bytes(self._signing_key)

    @property
    def id(self) -> str:
        return key_to_id(self._signing_key.verify_key)

    @property
    def signing_key(self) -> SigningKey:
        return self._signing_key

    @property
    def encryption_key(self) -> PrivateKey:
        return self._signing_key.to_curve25519_private_key()

    def __repr__(self) -> str:
        return f"Identity(id={self.id!r})"
