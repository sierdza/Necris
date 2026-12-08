"""Tests for packet encryption and signatures."""

import pytest

from common.crypto import (
    DecryptionError,
    InvalidSignature,
    decrypt,
    encrypt,
    sign,
    verify_signature,
)
from common.identity import Identity

FIVE_MB = 5 * 1024 * 1024


@pytest.fixture
def alice():
    return Identity.generate()


@pytest.fixture
def bob():
    return Identity.generate()


@pytest.fixture
def eve():
    """A third party trying to read or forge other people's messages."""
    return Identity.generate()


# --- Encryption ---


def test_recipient_can_read_the_message(alice, bob):
    ciphertext = encrypt(alice, bob.id, "Cześć Bartek!".encode())
    assert decrypt(bob, alice.id, ciphertext).decode() == "Cześć Bartek!"


def test_ciphertext_does_not_contain_plaintext(alice, bob):
    ciphertext = encrypt(alice, bob.id, b"tajne haslo 1234")
    assert b"tajne haslo 1234" not in ciphertext


def test_third_party_cannot_read_the_message(alice, bob, eve):
    ciphertext = encrypt(alice, bob.id, b"tylko dla Bartka")
    with pytest.raises(DecryptionError):
        decrypt(eve, alice.id, ciphertext)


def test_impersonating_the_sender_is_detected(alice, bob, eve):
    """Eve sends Bob a packet, claiming it comes from Alice."""
    ciphertext = encrypt(eve, bob.id, b"tu Ala, naprawde")
    with pytest.raises(DecryptionError):
        decrypt(bob, alice.id, ciphertext)


def test_tampering_in_transit_is_detected(alice, bob):
    ciphertext = bytearray(encrypt(alice, bob.id, b"przelej 100 zl"))
    ciphertext[-1] ^= 0x01  # flip a single bit
    with pytest.raises(DecryptionError):
        decrypt(bob, alice.id, bytes(ciphertext))


def test_truncated_packet_is_rejected(alice, bob):
    ciphertext = encrypt(alice, bob.id, b"wiadomosc")
    with pytest.raises(DecryptionError):
        decrypt(bob, alice.id, ciphertext[:10])


def test_same_plaintext_produces_different_ciphertexts(alice, bob):
    """Thanks to the random nonce an observer cannot spot a repeated message."""
    assert encrypt(alice, bob.id, b"ok") != encrypt(alice, bob.id, b"ok")


def test_empty_message(alice, bob):
    assert decrypt(bob, alice.id, encrypt(alice, bob.id, b"")) == b""


def test_five_megabyte_file(alice, bob):
    data = bytes(range(256)) * (FIVE_MB // 256)
    assert decrypt(bob, alice.id, encrypt(alice, bob.id, data)) == data


def test_reply_works_in_the_other_direction(alice, bob):
    ciphertext = encrypt(bob, alice.id, b"odpowiedz")
    assert decrypt(alice, bob.id, ciphertext) == b"odpowiedz"


# --- Signatures ---


def test_valid_signature_is_accepted(alice):
    verify_signature(alice.id, b"fetch my packets", sign(alice, b"fetch my packets"))


def test_signature_of_modified_data_is_rejected(alice):
    signature = sign(alice, b"fetch my packets")
    with pytest.raises(InvalidSignature):
        verify_signature(alice.id, b"fetch SOMEONE ELSES packets", signature)


def test_someone_elses_signature_is_rejected(alice, eve):
    """Eve signs with her own key but claims to be Alice."""
    signature = sign(eve, b"fetch my packets")
    with pytest.raises(InvalidSignature):
        verify_signature(alice.id, b"fetch my packets", signature)


def test_garbage_signature_is_rejected(alice):
    with pytest.raises(InvalidSignature):
        verify_signature(alice.id, b"data", b"this is not a signature")
