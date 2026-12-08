import hashlib
from collections.abc import Mapping

from nacl.bindings import crypto_box_BOXZEROBYTES, crypto_box_NONCEBYTES, crypto_box_ZEROBYTES
from nacl.utils import random as random_bytes

from common.crypto import InvalidSignature, sign, verify_signature
from common.identity import Identity, InvalidUserId, id_to_key
from common.messages import MAX_POST_BYTES

PROTOCOL_VERSION = b"messenger-v1"

HEADER_USER_ID = "X-User-Id"
HEADER_TIMESTAMP = "X-Timestamp"
HEADER_NONCE = "X-Nonce"
HEADER_SIGNATURE = "X-Signature"

MAX_CLOCK_SKEW_SECONDS = 300

PUSH_PATH = "/ws"
PUSH_NEW_PACKET = "new"
REQUEST_NONCE_BYTES = 16

_BOX_MAC_BYTES = crypto_box_ZEROBYTES - crypto_box_BOXZEROBYTES
MIN_PACKET_SIZE = crypto_box_NONCEBYTES + _BOX_MAC_BYTES
MAX_PACKET_SIZE = 4 * (MAX_POST_BYTES // 3 + 1) + 256 * 1024


class InvalidRequestSignature(Exception):
    pass


def signing_payload(method: str, path: str, timestamp: int, nonce: str, body: bytes) -> bytes:
    return b"\n".join(
        [
            PROTOCOL_VERSION,
            method.upper().encode("ascii"),
            path.encode("utf-8"),
            str(timestamp).encode("ascii"),
            nonce.encode("ascii"),
            hashlib.sha256(body).hexdigest().encode("ascii"),
        ]
    )


def sign_request(
    identity: Identity, method: str, path: str, body: bytes, timestamp: int
) -> dict[str, str]:
    nonce = random_bytes(REQUEST_NONCE_BYTES).hex()
    signature = sign(identity, signing_payload(method, path, timestamp, nonce, body))
    return {
        HEADER_USER_ID: identity.id,
        HEADER_TIMESTAMP: str(timestamp),
        HEADER_NONCE: nonce,
        HEADER_SIGNATURE: signature.hex(),
    }


def verify_request(
    headers: Mapping[str, str], method: str, path: str, body: bytes, now: float
) -> str:
    user_id = headers.get(HEADER_USER_ID)
    timestamp_text = headers.get(HEADER_TIMESTAMP)
    nonce = headers.get(HEADER_NONCE)
    signature_hex = headers.get(HEADER_SIGNATURE)
    if not user_id or not timestamp_text or not nonce or not signature_hex:
        raise InvalidRequestSignature("Missing authentication headers.")

    try:
        id_to_key(user_id)
    except InvalidUserId as error:
        raise InvalidRequestSignature("Invalid user ID in request.") from error

    try:
        timestamp = int(timestamp_text)
        signature = bytes.fromhex(signature_hex)
        nonce_ok = len(bytes.fromhex(nonce)) == REQUEST_NONCE_BYTES
    except ValueError as error:
        raise InvalidRequestSignature("Malformed timestamp, nonce or signature.") from error
    if not nonce_ok:
        raise InvalidRequestSignature("Malformed nonce.")

    if abs(now - timestamp) > MAX_CLOCK_SKEW_SECONDS:
        raise InvalidRequestSignature("Request timestamp is outside the allowed window.")

    try:
        verify_signature(user_id, signing_payload(method, path, timestamp, nonce, body), signature)
    except InvalidSignature as error:
        raise InvalidRequestSignature("Invalid request signature.") from error

    return user_id.strip().lower()
