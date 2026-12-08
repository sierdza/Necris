"""End-to-end test: two real clients talk through a real server process over HTTP.

This is the scenario from spec.md, from first contact to delivered replies, using exactly the
code a user would run (LocalStore + ServerApi + Messenger against `python -m server`).
"""

import secrets
import sqlite3

from client.core.api import ServerApi
from client.core.messenger import Messenger
from client.core.session import restore_account
from client.core.storage import FAST_KDF_FOR_TESTS, LocalStore, MessageStatus
from common.identity import Identity
from tests.helpers import CLIENT_ADDRESS, running_server

PASSWORD = secrets.token_urlsafe(16)  # random per test run, no secret in the code


def _new_user(path, base_url) -> Messenger:
    store = LocalStore.create(path, PASSWORD, Identity.generate(), base_url, kdf=FAST_KDF_FOR_TESTS)
    return Messenger(store, ServerApi(store.identity(), base_url=store.server_url()))


def _reopen(path) -> Messenger:
    store = LocalStore.open(path, PASSWORD)
    return Messenger(store, ServerApi(store.identity(), base_url=store.server_url()))


def _statuses(messenger, peer_id):
    return [m.status for m in messenger.messages(peer_id) if m.peer_id == peer_id]


def test_two_clients_full_conversation_through_real_server(tmp_path):
    with running_server(tmp_path) as (base_url, log_path):
        alice = _new_user(tmp_path / "alice.db", base_url)
        bob = _new_user(tmp_path / "bob.db", base_url)

        # 1. Bob dictates his short code, Alice adds him with it.
        code = bob.share_code()
        assert alice.add_contact(code, alias="Bartek").user_id == bob.my_id

        # 2. Alice writes first: "sent", Bob sees a contact request.
        assert alice.send_text(bob.my_id, "Cześć Bartek, tu Ala!").status == MessageStatus.SENT
        bob.sync()
        assert [c.user_id for c in bob.requests()] == [alice.my_id]
        assert _statuses(alice, bob.my_id) == [MessageStatus.SENT]

        # 3. Bob accepts: Alice's message becomes "delivered".
        bob.accept_request(alice.my_id)
        alice.sync()
        assert _statuses(alice, bob.my_id) == [MessageStatus.DELIVERED]

        # 4. Bob replies, Alice receives it, Bob gets the receipt.
        bob.send_text(alice.my_id, "Hej Ala! 👋")
        alice.sync()
        bob.sync()
        assert [m.text for m in alice.messages(bob.my_id)] == [
            "Cześć Bartek, tu Ala!",
            "Hej Ala! 👋",
        ]
        assert _statuses(bob, alice.my_id) == [MessageStatus.RECEIVED, MessageStatus.DELIVERED]

        # 5. Nothing is left waiting on the server.
        db = sqlite3.connect(tmp_path / "server.sqlite3")
        assert db.execute("SELECT COUNT(*) FROM packets").fetchone()[0] == 0
        db.close()

        alice_id, bob_id = alice.my_id, bob.my_id
        for messenger in (alice, bob):
            messenger._store.close()

        # 6. After restarting the apps, the history is still there (and still encrypted).
        alice = _reopen(tmp_path / "alice.db")
        assert [m.text for m in alice.messages(bob_id)] == ["Cześć Bartek, tu Ala!", "Hej Ala! 👋"]
        assert b"Cze" not in (tmp_path / "alice.db").read_bytes()
        alice._store.close()

    # 7. The server printed nothing that identifies users or reveals content.
    output = log_path.read_text(encoding="utf-8", errors="replace")
    for secret in [CLIENT_ADDRESS, alice_id, bob_id, "Bartek", "Ala!"]:
        assert secret not in output


def test_file_and_profile_through_real_server(tmp_path):
    """Stage 6: a profile and a file travel through the real server and stay hidden from it."""
    avatar = b"\x89PNG\r\n\x1a\n" + b"AVATAR" * 100
    document = b"%PDF-1.4 TAJNY-DOKUMENT " + secrets.token_bytes(200_000)
    with running_server(tmp_path) as (base_url, log_path):
        alice = _new_user(tmp_path / "alice.db", base_url)
        bob = _new_user(tmp_path / "bob.db", base_url)
        alice.add_contact(bob.my_id)
        alice.set_profile("Ala Kowalska", avatar)

        # 1. Alice writes first; her profile follows, so Bob sees her name in the request.
        alice.send_file(bob.my_id, "umowa.pdf", "application/pdf", document)
        alice.sync()
        bob.sync()
        [request] = bob.requests()
        assert (request.display_name, request.has_avatar) == ("Ala Kowalska", True)
        [received] = bob.messages(alice.my_id)
        assert bob.attachment(received.id) == document

        # 2. After accepting, Alice sees "delivered".
        bob.accept_request(alice.my_id)
        alice.sync()
        assert _statuses(alice, bob.my_id) == [MessageStatus.DELIVERED]

        # 3. The server keeps nothing, and its files never contained the content in clear.
        server_files = b"".join(p.read_bytes() for p in tmp_path.glob("server.sqlite3*"))
        assert server_files  # the server database really was checked
        for clear in [b"TAJNY-DOKUMENT", b"AVATAR", b"umowa.pdf", b"Kowalska"]:
            assert clear not in server_files
        alice_id, bob_id = alice.my_id, bob.my_id
        alice.close()
        bob.close()

    output = log_path.read_text(encoding="utf-8", errors="replace")
    for secret in [CLIENT_ADDRESS, alice_id, bob_id, "umowa", "Kowalska"]:
        assert secret not in output


def test_restored_account_keeps_talking_through_real_server(tmp_path):
    """Stage 7: Alice saves a backup, loses her computer and restores everything on a new one.

    Messages sent while she had no computer wait on the server and reach the restored account;
    her old history, files and contacts are back, and Bob notices nothing.
    """
    backup_password = "hasło kopii " + secrets.token_urlsafe(8)
    photo = b"\x89PNG\r\n\x1a\n" + secrets.token_bytes(50_000)
    with running_server(tmp_path) as (base_url, log_path):
        alice = _new_user(tmp_path / "alice.db", base_url)
        bob = _new_user(tmp_path / "bob.db", base_url)
        alice.add_contact(bob.share_code(), alias="Bartek")
        alice.send_text(bob.my_id, "Cześć Bartek!")
        bob.sync()
        bob.accept_request(alice.my_id)
        alice.send_file(bob.my_id, "wakacje.png", "image/png", photo)
        alice.sync()
        bob.sync()

        alice.save_backup(str(tmp_path / "kopia.snz"), backup_password, kdf=FAST_KDF_FOR_TESTS)
        alice_id = alice.my_id
        alice.close()  # the old computer is gone
        bob.send_text(alice_id, "Gdzie jesteś?")

        alice, summary = restore_account(
            tmp_path / "nowy-komputer" / "alice.db",
            tmp_path / "kopia.snz",
            backup_password,
            PASSWORD,
            kdf=FAST_KDF_FOR_TESTS,
        )
        assert (alice.my_id, summary.files) == (alice_id, 1)
        alice.sync()
        assert [m.text for m in alice.messages(bob.my_id)][-1] == "Gdzie jesteś?"
        file_message = next(m for m in alice.messages(bob.my_id) if m.has_files)
        assert alice.attachment(file_message.id) == photo
        assert alice.contact(bob.my_id).alias == "Bartek"

        alice.send_text(bob.my_id, "Na nowym komputerze!")
        bob.sync()
        assert bob.messages(alice_id)[-1].text == "Na nowym komputerze!"
        alice.sync()
        assert _statuses(alice, bob.my_id)[-1] == MessageStatus.DELIVERED
        alice.close()
        bob.close()

    output = log_path.read_text(encoding="utf-8", errors="replace")
    for secret in [CLIENT_ADDRESS, alice_id, "Bartek", "kopia"]:
        assert secret not in output
