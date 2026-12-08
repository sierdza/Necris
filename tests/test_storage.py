"""Tests for the client's encrypted local storage."""

import secrets
from dataclasses import asdict, replace

import pytest

from client.core.storage import (
    FAST_KDF_FOR_TESTS,
    Contact,
    ContactState,
    Direction,
    LocalStore,
    MessageStatus,
    StoreAlreadyExists,
    StoredFile,
    StoredMessage,
    StoreNotFound,
    WrongPassword,
)
from common.identity import Identity
from common.messages import new_message_id

PASSWORD = secrets.token_urlsafe(16)  # random per test run, no secret in the code
SERVER = "http://127.0.0.1:8000"


@pytest.fixture
def path(tmp_path):
    return tmp_path / "client.db"


@pytest.fixture
def alice():
    return Identity.generate()


@pytest.fixture
def bob():
    return Identity.generate()


@pytest.fixture
def store(path, alice):
    store = LocalStore.create(path, PASSWORD, alice, SERVER, kdf=FAST_KDF_FOR_TESTS)
    yield store
    store.close()


def _message(peer_id, text="Cześć!", status=MessageStatus.SENDING, direction=Direction.OUTGOING):
    return StoredMessage(
        id=new_message_id(),
        peer_id=peer_id,
        direction=direction,
        text=text,
        sent_at=1_800_000_000.0,
        status=status,
    )


# --- Opening ---


def test_store_reopens_with_the_right_password(path, store, alice):
    store.close()
    reopened = LocalStore.open(path, PASSWORD)
    assert reopened.identity().id == alice.id
    assert reopened.server_url() == SERVER
    reopened.close()


def test_wrong_password_is_rejected(path, store):
    store.close()
    with pytest.raises(WrongPassword):
        LocalStore.open(path, "zle-haslo")


def test_creating_over_an_existing_store_is_refused(path, store, bob):
    with pytest.raises(StoreAlreadyExists):
        LocalStore.create(path, PASSWORD, bob, SERVER, kdf=FAST_KDF_FOR_TESTS)


def test_opening_a_missing_store_fails(tmp_path):
    with pytest.raises(StoreNotFound):
        LocalStore.open(tmp_path / "missing.db", PASSWORD)


def test_server_url_can_be_changed(path, store):
    store.set_server_url("https://moj-serwer.example")
    store.close()
    reopened = LocalStore.open(path, PASSWORD)
    assert reopened.server_url() == "https://moj-serwer.example"
    reopened.close()


# --- Contacts ---


def test_contacts_are_saved_and_listed_by_state(store, bob):
    eve = Identity.generate()
    store.save_contact(Contact(bob.id, ContactState.CONTACT, 1.0, alias="Bartek"))
    store.save_contact(Contact(eve.id, ContactState.REQUEST, 2.0))
    assert store.get_contact(bob.id).alias == "Bartek"
    assert [c.user_id for c in store.list_contacts(ContactState.REQUEST)] == [eve.id]
    assert len(store.list_contacts()) == 2


def test_contact_lookup_ignores_letter_case(store, bob):
    store.save_contact(Contact(bob.id, ContactState.CONTACT, 1.0))
    assert store.get_contact(bob.id.upper()) is not None


def test_contact_can_be_updated_and_deleted(store, bob):
    store.save_contact(Contact(bob.id, ContactState.REQUEST, 1.0))
    store.save_contact(Contact(bob.id, ContactState.CONTACT, 1.0, verified=True))
    assert store.get_contact(bob.id).verified
    store.delete_contact(bob.id)
    assert store.get_contact(bob.id) is None


# --- Messages ---


def test_conversation_keeps_insertion_order(store, bob):
    texts = ["pierwsza", "druga", "trzecia"]
    for text in texts:
        store.add_message(_message(bob.id, text))
    assert [m.text for m in store.messages_with(bob.id)] == texts


def test_duplicate_message_is_ignored(store, bob):
    message = _message(bob.id)
    assert store.add_message(message)
    assert not store.add_message(message)
    assert len(store.messages_with(bob.id)) == 1


def test_outbox_holds_only_unsent_messages(store, bob):
    unsent = _message(bob.id, "czeka")
    store.add_message(unsent)
    store.add_message(_message(bob.id, "przyszla", MessageStatus.RECEIVED, Direction.INCOMING))
    assert [m.id for m in store.pending_outgoing()] == [unsent.id]
    store.update_status(unsent.id, MessageStatus.SENT)
    assert store.pending_outgoing() == []
    assert store.get_message(unsent.id).status == MessageStatus.SENT


def test_updating_a_missing_message_returns_none(store):
    assert store.update_status(new_message_id(), MessageStatus.DELIVERED) is None


def test_deleting_a_conversation_removes_only_that_conversation(store, bob):
    eve = Identity.generate()
    store.add_message(_message(bob.id))
    store.add_message(_message(eve.id))
    store.delete_conversation(bob.id)
    assert store.messages_with(bob.id) == []
    assert store.pending_outgoing()[0].peer_id == eve.id


# --- Encryption at rest ---


def test_database_file_reveals_nothing_readable(path, store, alice, bob):
    store.save_contact(Contact(bob.id, ContactState.CONTACT, 1.0, alias="Bartek Nowak"))
    store.add_message(_message(bob.id, "Spotkajmy sie o 18 na Rynku"))
    raw = path.read_bytes()
    for secret in [
        b"Spotkajmy sie",
        b"Bartek Nowak",
        bob.id.encode(),
        alice.id.encode(),
        alice.to_bytes(),
        SERVER.encode(),
    ]:
        assert secret not in raw


def test_deleted_conversation_leaves_no_trace_in_the_file(path, store, bob):
    """Even encrypted remnants are overwritten (secure_delete)."""
    message = _message(bob.id, "do usuniecia")
    store.add_message(message)
    with store._lock:
        sealed = store._db.execute("SELECT data FROM messages").fetchone()[0]
    assert sealed in path.read_bytes()
    store.delete_conversation(bob.id)
    assert sealed not in path.read_bytes()


def test_tampered_record_is_detected(path, store, bob):
    store.save_contact(Contact(bob.id, ContactState.CONTACT, 1.0))
    with store._lock, store._db:
        sealed = bytearray(store._db.execute("SELECT data FROM contacts").fetchone()[0])
        sealed[-1] ^= 0x01  # flip one bit, as an attacker editing the file would
        store._db.execute("UPDATE contacts SET data = ?", (bytes(sealed),))
    with pytest.raises(WrongPassword):
        store.get_contact(bob.id)


# --- Files and avatars (stage 6) ---


def _file_message(peer_id, *files):
    files = files or (StoredFile("raport.pdf", "application/pdf", 4),)
    return replace(_message(peer_id, text=""), files=files)


def test_file_message_and_its_content_are_stored(store, bob):
    message = _file_message(bob.id)
    assert store.add_message(message, [b"%PDF"])
    [stored] = store.messages_with(bob.id)
    assert stored.has_files and stored.files == (StoredFile("raport.pdf", "application/pdf", 4),)
    assert store.get_file(message.id) == b"%PDF"


def test_text_and_several_files_are_stored_in_one_message(store, bob):
    files = (StoredFile("a.txt", "text/plain", 3), StoredFile("b.png", "image/png", 5))
    message = replace(_file_message(bob.id, *files), text="Dwa pliki w załączniku")
    store.add_message(message, [b"abc", b"\x89PNG"])

    [stored] = store.messages_with(bob.id)

    assert stored.text == "Dwa pliki w załączniku" and stored.files == files
    assert [store.get_file(message.id, i) for i in range(3)] == [b"abc", b"\x89PNG", None]


def test_every_file_needs_its_content(store, bob):
    with pytest.raises(ValueError, match="content"):
        store.add_message(_file_message(bob.id), [])


def test_file_message_saved_before_stage_9_is_still_read(store, bob):
    """Until stage 8 a message had one file: file_name/... in the record, content elsewhere."""
    message = _message(bob.id, text="")
    record = {
        **asdict(message),
        "file_name": "stary.pdf",
        "file_mime": "application/pdf",
        "file_size": 5,
    }
    del record["files"]
    msg_key = store._msg_key(message.id)
    store._db.execute(
        "INSERT INTO messages (msg_key, peer_key, data) VALUES (?, ?, ?)",
        (msg_key, store._peer_key(bob.id), store._seal_json(record)),
    )
    store._db.execute(
        "INSERT INTO attachments (msg_key, data) VALUES (?, ?)", (msg_key, store._seal(b"%PDF1"))
    )

    [stored] = store.messages_with(bob.id)

    assert stored.files == (StoredFile("stary.pdf", "application/pdf", 5),)
    assert store.get_file(message.id) == b"%PDF1"


def test_text_message_has_no_files(store, bob):
    message = _message(bob.id)
    store.add_message(message)
    assert not store.get_message(message.id).has_files
    assert store.get_file(message.id) is None


def test_deleting_a_conversation_removes_its_files_from_the_file(path, store, bob):
    message = _file_message(bob.id, StoredFile("tajny.bin", "application/octet-stream", 128))
    secret = b"TAJNY-ZALACZNIK-" * 8
    store.add_message(message, [secret])
    store.delete_conversation(bob.id)
    assert store.get_file(message.id) is None
    store.close()
    assert secret not in path.read_bytes()


def test_avatar_is_stored_encrypted_replaced_and_removed(path, store, bob):
    picture = b"\x89PNG\r\n\x1a\n" + b"AVATAR-PIXELS" * 10
    store.set_avatar(bob.id, picture)
    assert store.get_avatar(bob.id) == picture
    store.set_avatar(bob.id, b"\xff\xd8\xff-nowy")
    assert store.get_avatar(bob.id) == b"\xff\xd8\xff-nowy"
    store.set_avatar(bob.id, None)
    assert store.get_avatar(bob.id) is None
    store.set_avatar(bob.id, picture)
    store.close()
    assert b"AVATAR-PIXELS" not in path.read_bytes()


def test_deleting_a_contact_removes_its_avatar(store, bob):
    store.save_contact(Contact(user_id=bob.id, state=ContactState.CONTACT, added_at=1.0))
    store.set_avatar(bob.id, b"\x89PNG\r\n\x1a\nx")
    store.delete_contact(bob.id)
    assert store.get_avatar(bob.id) is None


def test_profile_fields_of_a_contact_are_stored(store, bob):
    contact = Contact(
        user_id=bob.id,
        state=ContactState.REQUEST,
        added_at=1.0,
        display_name="Bartek",
        has_avatar=True,
        profile_at=5.0,
        profile_sent=2,
        knows_me=True,
    )
    store.save_contact(contact)
    assert store.get_contact(bob.id) == contact


def test_contact_saved_before_stage_6_gets_default_profile_fields(store, bob):
    old_record = {"user_id": bob.id, "state": "contact", "added_at": 1.0}
    with store._db:
        store._db.execute(
            "INSERT INTO contacts (peer_key, data) VALUES (?, ?)",
            (store._peer_key(bob.id), store._seal_json(old_record)),
        )
    contact = store.get_contact(bob.id)
    assert (contact.display_name, contact.has_avatar, contact.knows_me) == (None, False, False)
