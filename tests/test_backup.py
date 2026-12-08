"""Tests for the backup file (.snz): round trip, wrong password, tampering, cut-off files."""

import secrets
from dataclasses import asdict, replace

import pytest

from client.core import backup
from client.core.backup import (
    BackupDamaged,
    BackupPasswordTooShort,
    NotABackup,
    UnsupportedBackupVersion,
    WrongBackupPassword,
    export_backup,
    restore_backup,
)
from client.core.storage import (
    FAST_KDF_FOR_TESTS,
    Contact,
    ContactState,
    Direction,
    KdfLimits,
    LocalStore,
    MessageStatus,
    StoreAlreadyExists,
    StoredFile,
    StoredMessage,
    WrongPassword,
)
from common.identity import Identity
from common.messages import MAX_POST_BYTES, new_message_id

DB_PASSWORD = secrets.token_urlsafe(16)
NEW_DB_PASSWORD = secrets.token_urlsafe(16)
BACKUP_PASSWORD = "długie hasło kopii " + secrets.token_urlsafe(8)
SERVER = "http://127.0.0.1:8000"
PHOTO = bytes(range(256)) * 40  # stand-in for a picture; the backup does not look inside
NOTE = "Lista zakupów: mleko, chleb".encode()


@pytest.fixture
def alice():
    return Identity.generate()


@pytest.fixture
def bob():
    return Identity.generate()


@pytest.fixture
def eve():
    return Identity.generate()


@pytest.fixture
def store(tmp_path, alice, bob, eve):
    """Alice's database with a bit of everything in it."""
    store = LocalStore.create(tmp_path / "old.db", DB_PASSWORD, alice, SERVER, FAST_KDF_FOR_TESTS)
    store.set_setting("theme", "dark")
    store.set_setting("profile_name", "Ala")
    store.set_avatar(alice.id, b"my-avatar")
    store.save_contact(
        Contact(
            bob.id,
            ContactState.CONTACT,
            1.0,
            alias="Bartek",
            verified=True,
            display_name="Bob",
            has_avatar=True,
            knows_me=True,
        )
    )
    store.set_avatar(bob.id, b"bob-avatar")
    store.save_contact(Contact(eve.id, ContactState.BLOCKED, 2.0))
    store.add_message(_message(bob.id, "Cześć Bartek!", MessageStatus.DELIVERED))
    store.add_message(_message(bob.id, "Hej!", MessageStatus.RECEIVED, Direction.INCOMING))
    store.add_message(
        replace(
            _message(bob.id, "Zdjęcie i notatka", MessageStatus.SENT),
            files=(
                StoredFile("zdjęcie.png", "image/png", len(PHOTO)),
                StoredFile("notatka.txt", "text/plain", len(NOTE)),
            ),
        ),
        [PHOTO, NOTE],
    )
    store.add_message(_message(bob.id, "Jeszcze nie wysłane", MessageStatus.SENDING))
    yield store
    store.close()


def _message(peer_id, text, status, direction=Direction.OUTGOING):
    return StoredMessage(new_message_id(), peer_id, direction, text, 1_800_000_000.0, status)


def _export(store, tmp_path, password=BACKUP_PASSWORD):
    path = tmp_path / "kopia.snz"
    export_backup(store, path, password, kdf=FAST_KDF_FOR_TESTS)
    return path


def _restore(path, tmp_path, password=BACKUP_PASSWORD):
    return restore_backup(path, password, tmp_path / "new.db", NEW_DB_PASSWORD, FAST_KDF_FOR_TESTS)


# --- Round trip ---


def test_restored_database_holds_everything(store, tmp_path, alice, bob, eve):
    restored, summary = _restore(_export(store, tmp_path), tmp_path)
    assert restored.identity().id == alice.id
    assert restored.server_url() == SERVER
    assert restored.settings() == store.settings()
    assert restored.list_contacts() == store.list_contacts()
    assert restored.get_contact(eve.id).state == ContactState.BLOCKED
    assert restored.messages_with(bob.id) == store.messages_with(bob.id)
    file_message = next(m for m in restored.messages_with(bob.id) if m.has_files)
    assert restored.get_file(file_message.id, 0) == PHOTO
    assert restored.get_file(file_message.id, 1) == NOTE
    assert restored.get_avatar(alice.id) == b"my-avatar"
    assert restored.get_avatar(bob.id) == b"bob-avatar"
    assert [m.text for m in restored.pending_outgoing()] == ["Jeszcze nie wysłane"]
    assert summary == backup.BackupSummary(contacts=2, messages=4, files=2)
    restored.close()


def test_restored_database_opens_with_the_new_password_only(store, tmp_path):
    restored, _ = _restore(_export(store, tmp_path), tmp_path)
    restored.close()
    LocalStore.open(tmp_path / "new.db", NEW_DB_PASSWORD).close()
    with pytest.raises(WrongPassword):
        LocalStore.open(tmp_path / "new.db", DB_PASSWORD)


def test_empty_account_round_trips(tmp_path, alice):
    store = LocalStore.create(tmp_path / "a.db", DB_PASSWORD, alice, SERVER, FAST_KDF_FOR_TESTS)
    restored, summary = _restore(_export(store, tmp_path), tmp_path)
    assert restored.identity().id == alice.id
    assert summary == backup.BackupSummary(0, 0, 0)
    restored.close()
    store.close()


def test_backup_file_does_not_reveal_content(store, tmp_path, bob):
    data = _export(store, tmp_path).read_bytes()
    for secret in [b"Bartek", "Cześć".encode(), bob.id.encode(), PHOTO[:64], b"dark"]:
        assert secret not in data


def test_two_backups_of_the_same_data_differ(store, tmp_path):
    first = _export(store, tmp_path).read_bytes()
    second = _export(store, tmp_path).read_bytes()
    assert first != second  # new salt and stream header every time


def test_a_message_of_the_maximum_size_survives(tmp_path, alice, bob):
    big = secrets.token_bytes(MAX_POST_BYTES)
    store = LocalStore.create(tmp_path / "a.db", DB_PASSWORD, alice, SERVER, FAST_KDF_FOR_TESTS)
    file = StoredFile("duzy.bin", "application/octet-stream", len(big))
    message = replace(_message(bob.id, "", MessageStatus.SENT), files=(file,))
    store.add_message(message, [big])
    restored, _ = _restore(_export(store, tmp_path), tmp_path)
    assert restored.get_file(message.id) == big
    restored.close()
    store.close()


def test_backup_from_before_stage_9_still_opens(store, tmp_path, monkeypatch, bob):
    """Version 1 wrote one file per message as file_name/file_mime/file_size."""
    old_message = _message(bob.id, "", MessageStatus.SENT)
    legacy = {
        **asdict(old_message),
        "file_name": "stary.png",
        "file_mime": "image/png",
        "file_size": len(PHOTO),
    }
    del legacy["files"]
    store.add_message(old_message)  # stored without a file; the backup record is replaced below
    real_records = backup._records

    def version_1_records(source):
        for kind, record, data in real_records(source):
            if record.get("id") == old_message.id:
                record, data = legacy, PHOTO
            yield kind, record, data

    monkeypatch.setattr(backup, "FORMAT_VERSION", 1)
    monkeypatch.setattr(backup, "_records", version_1_records)
    path = _export(store, tmp_path)
    monkeypatch.undo()

    restored, _ = _restore(path, tmp_path)
    restored_message = restored.get_message(old_message.id)
    assert restored_message.files == (StoredFile("stary.png", "image/png", len(PHOTO)),)
    assert restored.get_file(old_message.id) == PHOTO
    restored.close()


def test_file_sizes_that_do_not_match_the_content_are_detected(store, tmp_path, monkeypatch):
    real_records = backup._records

    def wrong_sizes(source):
        for kind, record, data in real_records(source):
            if record.get("files"):
                data = data[:-1]
            yield kind, record, data

    monkeypatch.setattr(backup, "_records", wrong_sizes)
    path = _export(store, tmp_path)
    monkeypatch.undo()

    with pytest.raises(BackupDamaged):
        _restore(path, tmp_path)


# --- Saving ---


def test_short_backup_password_is_refused(store, tmp_path):
    with pytest.raises(BackupPasswordTooShort):
        _export(store, tmp_path, password="a" * (backup.MIN_PASSWORD_LENGTH - 1))
    assert not (tmp_path / "kopia.snz").exists()


def test_password_of_exactly_the_minimum_length_is_accepted(store, tmp_path):
    assert _export(store, tmp_path, password="a" * backup.MIN_PASSWORD_LENGTH).exists()


def test_failed_save_leaves_no_file(store, tmp_path, monkeypatch):
    def broken(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(backup.os, "fsync", broken)
    with pytest.raises(OSError):
        _export(store, tmp_path)
    assert list(tmp_path.glob("kopia.snz*")) == []


def test_default_cost_is_stronger_than_the_database():
    assert backup.BACKUP_KDF.memlimit >= 4 * KdfLimits().memlimit
    assert backup.BACKUP_KDF.opslimit > KdfLimits().opslimit


# --- Restoring: wrong input and attacks ---


def test_wrong_backup_password_is_detected(store, tmp_path):
    path = _export(store, tmp_path)
    with pytest.raises(WrongBackupPassword):
        _restore(path, tmp_path, password=secrets.token_urlsafe(16))
    assert list(tmp_path.glob("new.db*")) == []


def test_random_file_is_not_a_backup(tmp_path):
    path = tmp_path / "zdjecie.snz"
    path.write_bytes(secrets.token_bytes(500))
    with pytest.raises(NotABackup):
        _restore(path, tmp_path)


def test_empty_file_is_not_a_backup(tmp_path):
    path = tmp_path / "pusty.snz"
    path.write_bytes(b"")
    with pytest.raises(NotABackup):
        _restore(path, tmp_path)


def test_newer_format_version_is_reported(store, tmp_path):
    path = _export(store, tmp_path)
    data = bytearray(path.read_bytes())
    data[len(backup.FORMAT_MARKER)] = backup.FORMAT_VERSION + 1
    path.write_bytes(bytes(data))
    with pytest.raises(UnsupportedBackupVersion):
        _restore(path, tmp_path)


def test_forged_huge_key_cost_is_refused_before_computing(store, tmp_path, monkeypatch):
    path = _export(store, tmp_path)
    data = bytearray(path.read_bytes())
    memlimit_at = len(backup.FORMAT_MARKER) + 1 + 16 + 8
    data[memlimit_at : memlimit_at + 8] = (64 * 1024**3).to_bytes(8, "big")
    path.write_bytes(bytes(data))
    monkeypatch.setattr(backup, "_derive_key", lambda *_: pytest.fail("key was derived"))
    with pytest.raises(NotABackup):
        _restore(path, tmp_path)


@pytest.mark.parametrize("position", ["header", "first piece", "middle", "last byte"])
def test_any_changed_byte_is_detected(store, tmp_path, position):
    path = _export(store, tmp_path)
    data = bytearray(path.read_bytes())
    index = {
        "header": backup._HEADER.size - 1,  # inside the stream header
        "first piece": backup._HEADER.size + 10,
        "middle": len(data) // 2,
        "last byte": len(data) - 1,
    }[position]
    data[index] ^= 0x01
    path.write_bytes(bytes(data))
    with pytest.raises((WrongBackupPassword, BackupDamaged, NotABackup)):
        _restore(path, tmp_path)
    assert list(tmp_path.glob("new.db*")) == []


def test_changed_salt_in_header_is_detected(store, tmp_path):
    path = _export(store, tmp_path)
    data = bytearray(path.read_bytes())
    data[len(backup.FORMAT_MARKER) + 1] ^= 0x01  # first byte of the salt
    path.write_bytes(bytes(data))
    with pytest.raises(WrongBackupPassword):
        _restore(path, tmp_path)


@pytest.mark.parametrize("cut", [1, 100, 5000])
def test_cut_off_backup_is_detected(store, tmp_path, cut):
    path = _export(store, tmp_path)
    path.write_bytes(path.read_bytes()[:-cut])
    with pytest.raises(BackupDamaged):
        _restore(path, tmp_path)
    assert list(tmp_path.glob("new.db*")) == []


def test_backup_cut_exactly_between_pieces_is_detected(store, tmp_path):
    """Dropping whole pieces at the end must not look like a shorter, valid backup."""
    path = _export(store, tmp_path)
    data = path.read_bytes()
    offset = backup._HEADER.size
    ends = []
    while offset < len(data):
        (length,) = backup._LENGTH.unpack_from(data, offset)
        offset += backup._LENGTH.size + length
        ends.append(offset)
    path.write_bytes(data[: ends[-2]])  # everything but the end record
    with pytest.raises(BackupDamaged):
        _restore(path, tmp_path)


def test_swapped_pieces_are_detected(store, tmp_path):
    path = _export(store, tmp_path)
    data = path.read_bytes()
    offset = backup._HEADER.size
    pieces = []
    while offset < len(data):
        (length,) = backup._LENGTH.unpack_from(data, offset)
        end = offset + backup._LENGTH.size + length
        pieces.append(data[offset:end])
        offset = end
    pieces[1], pieces[2] = pieces[2], pieces[1]
    path.write_bytes(data[: backup._HEADER.size] + b"".join(pieces))
    with pytest.raises(BackupDamaged):
        _restore(path, tmp_path)


def test_extra_data_after_the_end_is_detected(store, tmp_path):
    path = _export(store, tmp_path)
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(BackupDamaged):
        _restore(path, tmp_path)


def test_oversized_piece_length_is_refused(store, tmp_path):
    path = _export(store, tmp_path)
    data = bytearray(path.read_bytes())
    offset = backup._HEADER.size
    data[offset : offset + 4] = (backup.MAX_PIECE_BYTES + 1).to_bytes(4, "big")
    path.write_bytes(bytes(data))
    with pytest.raises(BackupDamaged):
        _restore(path, tmp_path)


def test_existing_database_is_never_overwritten(store, tmp_path):
    path = _export(store, tmp_path)
    (tmp_path / "new.db").write_bytes(b"inne konto")
    with pytest.raises(StoreAlreadyExists):
        _restore(path, tmp_path)
    assert (tmp_path / "new.db").read_bytes() == b"inne konto"


def test_eves_own_backup_does_not_open_with_alices_password(store, tmp_path, eve):
    """A backup made by someone else cannot be passed off with the victim's password."""
    eves = LocalStore.create(tmp_path / "eve.db", DB_PASSWORD, eve, SERVER, FAST_KDF_FOR_TESTS)
    path = tmp_path / "eve.snz"
    export_backup(eves, path, "hasło ewy " + secrets.token_urlsafe(8), kdf=FAST_KDF_FOR_TESTS)
    with pytest.raises(WrongBackupPassword):
        _restore(path, tmp_path)
    eves.close()


# --- Storage helpers used by the backup ---


def test_settings_lists_every_setting(store):
    assert store.settings() == {"theme": "dark", "profile_name": "Ala"}


def test_all_messages_spans_every_conversation_in_order(store, eve):
    store.add_message(_message(eve.id, "Do Ewy", MessageStatus.SENT))
    texts = [m.text for m in store.all_messages()]
    assert texts == ["Cześć Bartek!", "Hej!", "Zdjęcie i notatka", "Jeszcze nie wysłane", "Do Ewy"]


def test_real_default_cost_works_end_to_end(tmp_path, alice):
    """One run with the real 1 GB / ~3 s cost, so the default limits are known to work."""
    store = LocalStore.create(tmp_path / "a.db", DB_PASSWORD, alice, SERVER, FAST_KDF_FOR_TESTS)
    path = tmp_path / "kopia.snz"
    export_backup(store, path, BACKUP_PASSWORD)
    restored, _ = _restore(path, tmp_path)
    assert restored.identity().id == alice.id
    restored.close()
    store.close()
