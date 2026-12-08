"""Tests for creating and unlocking an account (client/core/session.py)."""

import secrets

import pytest

from client.core.backup import BackupPasswordTooShort
from client.core.session import create_account, restore_account, unlock_account
from client.core.storage import FAST_KDF_FOR_TESTS, StoreAlreadyExists, WrongPassword

PASSWORD = secrets.token_urlsafe(16)  # random per test run, no secret in the code
SERVER = "http://127.0.0.1:9"


def test_created_account_can_be_unlocked_with_the_same_identity(tmp_path):
    path = tmp_path / "nested" / "client.db"
    created = create_account(path, PASSWORD, f"  {SERVER} ", kdf=FAST_KDF_FOR_TESTS)
    my_id = created.my_id
    created.close()

    unlocked = unlock_account(path, PASSWORD)
    assert (unlocked.my_id, unlocked.server_url) == (my_id, SERVER)
    unlocked.close()


def test_wrong_password_does_not_unlock(tmp_path):
    path = tmp_path / "client.db"
    create_account(path, PASSWORD, SERVER, kdf=FAST_KDF_FOR_TESTS).close()
    with pytest.raises(WrongPassword):
        unlock_account(path, PASSWORD + "x")


def test_second_account_does_not_overwrite_the_first(tmp_path):
    path = tmp_path / "client.db"
    create_account(path, PASSWORD, SERVER, kdf=FAST_KDF_FOR_TESTS).close()
    with pytest.raises(StoreAlreadyExists):
        create_account(path, PASSWORD, SERVER, kdf=FAST_KDF_FOR_TESTS)


# --- Restoring from a backup (stage 7) ---

BACKUP_PASSWORD = "hasło kopii " + secrets.token_urlsafe(8)


def test_restored_account_has_the_same_identity_and_server(tmp_path):
    old = create_account(tmp_path / "old.db", PASSWORD, SERVER, kdf=FAST_KDF_FOR_TESTS)
    old.save_backup(str(tmp_path / "kopia.snz"), BACKUP_PASSWORD, kdf=FAST_KDF_FOR_TESTS)
    restored, summary = restore_account(
        tmp_path / "nowy" / "client.db",
        tmp_path / "kopia.snz",
        BACKUP_PASSWORD,
        PASSWORD + "nowe",
        kdf=FAST_KDF_FOR_TESTS,
    )
    assert (restored.my_id, restored.server_url) == (old.my_id, SERVER)
    assert summary.contacts == 0
    restored.close()
    old.close()
    unlock_account(tmp_path / "nowy" / "client.db", PASSWORD + "nowe").close()


def test_restore_does_not_overwrite_an_existing_account(tmp_path):
    old = create_account(tmp_path / "old.db", PASSWORD, SERVER, kdf=FAST_KDF_FOR_TESTS)
    old.save_backup(str(tmp_path / "kopia.snz"), BACKUP_PASSWORD, kdf=FAST_KDF_FOR_TESTS)
    with pytest.raises(StoreAlreadyExists):
        restore_account(tmp_path / "old.db", tmp_path / "kopia.snz", BACKUP_PASSWORD, PASSWORD)
    old.close()
    unlock_account(tmp_path / "old.db", PASSWORD).close()


def test_short_backup_password_is_refused_by_the_messenger(tmp_path):
    old = create_account(tmp_path / "old.db", PASSWORD, SERVER, kdf=FAST_KDF_FOR_TESTS)
    with pytest.raises(BackupPasswordTooShort):
        old.save_backup(str(tmp_path / "kopia.snz"), "krótkie")
    old.close()
