"""Tests for identity: user ID, checksum, fingerprint, private key storage."""

import re

import pytest

from common.identity import ID_LENGTH, Identity, InvalidUserId, fingerprint, id_to_key

# Fixed identity for tests whose outcome would otherwise depend on chance.
FIXED_SEED = bytes(range(32))


def test_each_new_identity_has_a_different_id():
    ids = {Identity.generate().id for _ in range(50)}
    assert len(ids) == 50


def test_id_has_a_fixed_format():
    user_id = Identity.generate().id
    assert len(user_id) == ID_LENGTH
    assert re.fullmatch(r"[a-z2-7]+", user_id)


def test_id_decodes_back_to_the_same_key():
    identity = Identity.generate()
    assert id_to_key(identity.id) == identity.signing_key.verify_key


def test_id_tolerates_whitespace_and_uppercase_from_copy_paste():
    identity = Identity.generate()
    pasted = f"  {identity.id.upper()}\n"
    assert id_to_key(pasted) == identity.signing_key.verify_key


def _with_typo(user_id: str, position: int, replacement: str) -> str:
    return user_id[:position] + replacement + user_id[position + 1 :]


def test_typo_in_id_is_detected():
    # Fixed ID keeps the test deterministic: a 16-bit checksum lets a random typo
    # through with probability 1/65536, so a random ID would cause rare failures.
    user_id = Identity.from_bytes(FIXED_SEED).id
    for position in range(ID_LENGTH - 1):
        replacement = "a" if user_id[position] != "a" else "b"
        with pytest.raises(InvalidUserId):
            id_to_key(_with_typo(user_id, position, replacement))


def test_typo_in_last_character_never_yields_someone_elses_key():
    """The last character carries only 2 data bits (the rest is base32 padding).

    A typo there is either detected or harmless - it never produces a different key.
    """
    identity = Identity.from_bytes(FIXED_SEED)
    for replacement in "abcdefghijklmnopqrstuvwxyz234567":
        try:
            key = id_to_key(_with_typo(identity.id, ID_LENGTH - 1, replacement))
        except InvalidUserId:
            continue
        assert key == identity.signing_key.verify_key


@pytest.mark.parametrize(
    "bad_id",
    ["", "abc", "a" * (ID_LENGTH + 1), "1" * ID_LENGTH, "ą" * ID_LENGTH],
)
def test_malformed_id_is_rejected(bad_id):
    with pytest.raises(InvalidUserId):
        id_to_key(bad_id)


def test_identity_survives_save_and_restore():
    original = Identity.generate()
    restored = Identity.from_bytes(original.to_bytes())
    assert restored.id == original.id


def test_private_key_of_wrong_size_is_rejected():
    with pytest.raises(ValueError):
        Identity.from_bytes(b"too short")


def test_repr_does_not_reveal_private_key():
    identity = Identity.generate()
    text = repr(identity)
    assert identity.id in text
    assert identity.to_bytes().hex() not in text


def test_fingerprint_has_readable_format():
    assert re.fullmatch(r"([0-9A-F]{4} ){4}[0-9A-F]{4}", fingerprint(Identity.generate().id))


def test_fingerprint_is_stable_for_the_same_id():
    user_id = Identity.generate().id
    assert fingerprint(user_id) == fingerprint(user_id.upper())


def test_different_ids_have_different_fingerprints():
    fingerprints = {fingerprint(Identity.generate().id) for _ in range(50)}
    assert len(fingerprints) == 50
