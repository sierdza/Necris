from pathlib import Path

from client.core.api import ServerApi
from client.core.backup import BackupSummary, restore_backup
from client.core.messenger import Messenger
from client.core.storage import KdfLimits, LocalStore
from common.identity import Identity


def create_account(
    path: Path, password: str, server_url: str, kdf: KdfLimits | None = None
) -> Messenger:
    path.parent.mkdir(parents=True, exist_ok=True)
    store = LocalStore.create(path, password, Identity.generate(), server_url.strip(), kdf=kdf)
    return _messenger(store)


def unlock_account(path: Path, password: str) -> Messenger:
    return _messenger(LocalStore.open(path, password))


def restore_account(
    path: Path,
    backup_path: Path,
    backup_password: str,
    password: str,
    kdf: KdfLimits | None = None,
) -> tuple[Messenger, BackupSummary]:
    path.parent.mkdir(parents=True, exist_ok=True)
    store, summary = restore_backup(backup_path, backup_password, path, password, kdf)
    return _messenger(store), summary


def _messenger(store: LocalStore) -> Messenger:
    return Messenger(store, ServerApi(store.identity(), base_url=store.server_url()))
