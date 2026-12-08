from nacl.exceptions import BadSignatureError, CryptoError
from nacl.public import Box

from common.identity import Identity, encryption_key_from_id, id_to_key


class DecryptionError(Exception):
    pass


class InvalidSignature(Exception):
    pass


def encrypt(sender: Identity, recipient_id: str, plaintext: bytes) -> bytes:
    box = Box(sender.encryption_key, encryption_key_from_id(recipient_id))
    return bytes(box.encrypt(plaintext))


def decrypt(recipient: Identity, sender_id: str, ciphertext: bytes) -> bytes:
    box = Box(recipient.encryption_key, encryption_key_from_id(sender_id))
    try:
        return box.decrypt(ciphertext)
    except CryptoError as error:
        raise DecryptionError("Could not decrypt the packet.") from error


def sign(identity: Identity, data: bytes) -> bytes:
    return identity.signing_key.sign(data).signature


def verify_signature(user_id: str, data: bytes, signature: bytes) -> None:
    try:
        id_to_key(user_id).verify(data, signature)
    except (BadSignatureError, ValueError) as error:
        raise InvalidSignature("Invalid signature.") from error
