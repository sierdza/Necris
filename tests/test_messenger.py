"""Tests for the messenger logic: two (or three) clients talking through an in-process server."""

import secrets
import time

import pytest
from fastapi.testclient import TestClient

from client.core.api import RequestRejected, ServerApi
from client.core.messenger import (
    CannotAddSelf,
    CodeMismatch,
    CodeNotFound,
    FileTooLarge,
    InvalidContactInput,
    InvalidFile,
    InvalidProfile,
    Messenger,
    NotAContact,
    SyncResult,
    TooManyFiles,
)
from client.core.storage import (
    FAST_KDF_FOR_TESTS,
    ContactState,
    Direction,
    LocalStore,
    MessageStatus,
    StoredFile,
)
from common.identity import Identity
from common.messages import (
    MAX_FILES_PER_MESSAGE,
    MAX_POST_BYTES,
    AttachedFile,
    FileMessage,
    ProfileMessage,
    TextMessage,
    new_message_id,
)
from common.shortcode import format_code, short_code
from server.app import ServerConfig, create_app

PASSWORD = secrets.token_urlsafe(16)  # random per test run, no secret in the code
UNREACHABLE = "http://127.0.0.1:9"  # nothing listens on port 9


@pytest.fixture
def server(tmp_path):
    with TestClient(create_app(ServerConfig(db_path=tmp_path / "server.db"))) as client:
        yield client


@pytest.fixture
def make_user(tmp_path, server):
    def _make(name: str) -> Messenger:
        store = LocalStore.create(
            tmp_path / f"{name}.db",
            PASSWORD,
            Identity.generate(),
            "http://testserver",
            kdf=FAST_KDF_FOR_TESTS,
        )
        return Messenger(store, ServerApi(store.identity(), http=server))

    return _make


@pytest.fixture
def alice(make_user):
    return make_user("alice")


@pytest.fixture
def bob(make_user):
    return make_user("bob")


@pytest.fixture
def eve(make_user):
    return make_user("eve")


def _friends(a: Messenger, b: Messenger) -> None:
    a.add_contact(b.my_id)
    b.add_contact(a.my_id)


def _statuses(messenger: Messenger, peer: Messenger) -> list[MessageStatus]:
    return [m.status for m in messenger.messages(peer.my_id)]


# --- Conversation between contacts ---


def test_message_between_contacts_goes_sent_then_delivered(alice, bob):
    _friends(alice, bob)
    sent = alice.send_text(bob.my_id, "Cześć Bartek!")
    assert sent.status == MessageStatus.SENT

    result = bob.sync()
    assert result.received == 1
    [received] = bob.messages(alice.my_id)
    assert (received.text, received.direction) == ("Cześć Bartek!", Direction.INCOMING)

    assert alice.sync().receipts == 1
    assert _statuses(alice, bob) == [MessageStatus.DELIVERED]


def test_reply_and_history_on_both_sides(alice, bob):
    _friends(alice, bob)
    alice.send_text(bob.my_id, "Hej")
    bob.sync()
    bob.send_text(alice.my_id, "Siema")
    alice.sync()
    assert [m.text for m in alice.messages(bob.my_id)] == ["Hej", "Siema"]
    assert [m.text for m in bob.messages(alice.my_id)] == ["Hej", "Siema"]


def test_server_is_empty_after_everyone_synced(alice, bob, server):
    _friends(alice, bob)
    alice.send_text(bob.my_id, "1")
    bob.sync()
    alice.sync()
    assert server.app.state.store.count_all() == 0


# --- Contact requests ---


def test_message_from_stranger_becomes_a_request_without_receipt(alice, bob):
    alice.add_contact(bob.my_id)
    alice.send_text(bob.my_id, "Dzień dobry, tu Ala")
    bob.sync()
    assert [c.user_id for c in bob.requests()] == [alice.my_id]
    assert bob.contacts() == []
    assert bob.messages(alice.my_id)[0].text == "Dzień dobry, tu Ala"
    # Bob has not accepted, so Alice must not learn that the message was delivered.
    alice.sync()
    assert _statuses(alice, bob) == [MessageStatus.SENT]


def test_accepting_a_request_confirms_waiting_messages(alice, bob):
    alice.add_contact(bob.my_id)
    alice.send_text(bob.my_id, "1")
    alice.send_text(bob.my_id, "2")
    bob.sync()
    bob.accept_request(alice.my_id)
    assert [c.user_id for c in bob.contacts()] == [alice.my_id]
    alice.sync()
    assert _statuses(alice, bob) == [MessageStatus.DELIVERED, MessageStatus.DELIVERED]


def test_adding_a_requester_as_contact_also_accepts(alice, bob):
    alice.add_contact(bob.my_id)
    alice.send_text(bob.my_id, "1")
    bob.sync()
    bob.add_contact(alice.my_id, alias="Ala")
    assert bob.requests() == []
    alice.sync()
    assert _statuses(alice, bob) == [MessageStatus.DELIVERED]


def test_cannot_reply_before_accepting(alice, bob):
    alice.add_contact(bob.my_id)
    alice.send_text(bob.my_id, "1")
    bob.sync()
    with pytest.raises(NotAContact):
        bob.send_text(alice.my_id, "odpowiedź")


# --- Blocking ---


def test_rejecting_a_request_blocks_and_deletes_the_conversation(alice, bob):
    alice.add_contact(bob.my_id)
    alice.send_text(bob.my_id, "spam")
    bob.sync()
    bob.block(alice.my_id)
    assert bob.messages(alice.my_id) == []
    assert bob.requests() == []


def test_messages_from_blocked_id_are_dropped_silently(alice, bob, server):
    alice.add_contact(bob.my_id)
    bob.block(alice.my_id)
    alice.send_text(bob.my_id, "czy mnie słychać?")
    result = bob.sync()
    assert (result.received, result.dropped) == (0, 1)
    assert bob.messages(alice.my_id) == []
    assert server.app.state.store.count_all() == 0  # still removed from the server
    alice.sync()
    assert _statuses(alice, bob) == [MessageStatus.SENT]  # no receipt for the blocker


def test_after_unblocking_the_next_message_is_a_request(alice, bob):
    alice.add_contact(bob.my_id)
    bob.block(alice.my_id)
    bob.unblock(alice.my_id)
    alice.send_text(bob.my_id, "jeszcze raz")
    bob.sync()
    assert [c.user_id for c in bob.requests()] == [alice.my_id]


# --- Adding contacts ---


def test_contact_can_be_added_by_short_code(alice, bob):
    code = bob.share_code()
    contact = alice.add_contact(code.lower(), alias="Bartek")
    assert (contact.user_id, contact.alias, contact.state) == (
        bob.my_id,
        "Bartek",
        ContactState.CONTACT,
    )


def test_substituted_id_behind_a_code_is_rejected(alice, bob, eve, monkeypatch):
    """A dishonest server answers Bob's code with Eve's ID."""
    bob.share_code()
    monkeypatch.setattr(alice._api, "lookup_code", lambda code: eve.my_id)
    with pytest.raises(CodeMismatch):
        alice.add_contact(short_code(bob.my_id))
    assert alice.contacts() == []


def test_unknown_code_is_reported(alice, bob):
    with pytest.raises(CodeNotFound):
        alice.add_contact(short_code(bob.my_id))  # Bob never shared it


@pytest.mark.parametrize("text", ["", "abc", "to nie jest ID ani kod", "K7QM-4XPA-9TRD"])
def test_garbage_contact_input_is_rejected(alice, text):
    with pytest.raises(InvalidContactInput):
        alice.add_contact(text)


def test_cannot_add_yourself(alice):
    with pytest.raises(CannotAddSelf):
        alice.add_contact(alice.my_id)


def test_cannot_message_someone_who_is_not_a_contact(alice, bob):
    with pytest.raises(NotAContact):
        alice.send_text(bob.my_id, "hej")


def test_alias_and_verification_are_stored(alice, bob):
    alice.add_contact(bob.my_id)
    alice.set_alias(bob.my_id, "Bartek z pracy")
    alice.set_verified(bob.my_id)
    [contact] = alice.contacts()
    assert (contact.alias, contact.verified) == ("Bartek z pracy", True)


# --- Offline and server errors ---


def test_offline_message_waits_and_is_sent_on_next_sync(tmp_path, alice, bob, server):
    _friends(alice, bob)
    alice._api = ServerApi(alice._identity, base_url=UNREACHABLE)
    message = alice.send_text(bob.my_id, "napiszę, jak będzie sieć")
    assert message.status == MessageStatus.SENDING
    assert alice.sync().offline

    alice._api = ServerApi(alice._identity, http=server)  # back online
    assert alice.sync().sent == 1
    assert _statuses(alice, bob) == [MessageStatus.SENT]
    bob.sync()
    assert bob.messages(alice.my_id)[0].text == "napiszę, jak będzie sieć"


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [(429, MessageStatus.SENDING), (507, MessageStatus.SENDING), (400, MessageStatus.FAILED)],
)
def test_server_refusals(alice, bob, monkeypatch, status_code, expected):
    alice.add_contact(bob.my_id)

    def refuse(recipient_id, payload):
        raise RequestRejected(status_code, "test")

    monkeypatch.setattr(alice._api, "send_packet", refuse)
    assert alice.send_text(bob.my_id, "hej").status == expected


# --- Attacks ---


def test_garbage_packet_is_dropped_and_creates_no_request(alice, bob, eve):
    eve._api.send_packet(bob.my_id, secrets.token_bytes(100))
    result = bob.sync()
    assert (result.received, result.dropped) == (0, 1)
    assert bob.requests() == []


def test_forged_receipt_from_someone_else_is_ignored(alice, bob, eve):
    """Eve knows the ID of Alice's message and sends Alice a fake 'delivered' receipt."""
    _friends(alice, bob)
    eve.add_contact(alice.my_id)
    message = alice.send_text(bob.my_id, "tajne")
    eve._send_receipt(alice.my_id, message.id)
    alice.sync()
    assert _statuses(alice, bob) == [MessageStatus.SENT]


def test_each_side_sees_the_message_only_once_even_if_synced_twice(alice, bob):
    _friends(alice, bob)
    alice.send_text(bob.my_id, "raz")
    bob.sync()
    bob.sync()
    assert len(bob.messages(alice.my_id)) == 1


def test_blocked_list_and_contact_lookup(alice, bob):
    alice.block(bob.my_id)
    assert [c.user_id for c in alice.blocked()] == [bob.my_id]
    assert alice.contact(bob.my_id).state == ContactState.BLOCKED
    assert alice.contact(Identity.generate().id) is None


def test_changing_server_is_saved_and_used(alice, bob, server):
    _friends(alice, bob)
    alice._api = ServerApi(alice._identity, http=TestClient(server.app))  # closed on change
    new_api = ServerApi(alice._identity, http=server)
    alice.change_server("http://nowy-serwer:8000", new_api)
    assert alice.server_url == "http://nowy-serwer:8000"
    assert alice.send_text(bob.my_id, "przez nowy serwer").status == MessageStatus.SENT


def test_changing_server_without_api_creates_one_for_the_new_address(alice):
    alice.change_server(UNREACHABLE)
    assert alice.server_url == UNREACHABLE
    assert alice.sync().offline  # really talks to the new (unreachable) address


# --- Unread counter ---


def _unread(messenger: Messenger, peer: Messenger) -> int:
    return messenger.contact(peer.my_id).unread


def test_incoming_messages_are_counted_as_unread_until_marked_read(alice, bob):
    _friends(alice, bob)
    alice.send_text(bob.my_id, "1")
    alice.send_text(bob.my_id, "2")
    bob.sync()
    assert (_unread(bob, alice), bob.unread_total()) == (2, 2)
    assert _unread(alice, bob) == 0  # own messages are never unread

    bob.mark_read(alice.my_id)
    assert (_unread(bob, alice), bob.unread_total()) == (0, 0)


def test_mark_read_sends_nothing_to_the_sender(alice, bob, server):
    _friends(alice, bob)
    alice.send_text(bob.my_id, "1")
    bob.sync()
    alice.sync()  # takes the "delivered" receipt
    bob.mark_read(alice.my_id)
    assert server.app.state.store.count_all() == 0  # no "read" packet exists


def test_requests_are_counted_and_accepting_keeps_the_count(alice, bob):
    alice.add_contact(bob.my_id)
    alice.send_text(bob.my_id, "Dzień dobry")
    bob.sync()
    assert bob.unread_total() == 1
    bob.accept_request(alice.my_id)
    assert _unread(bob, alice) == 1
    bob.add_contact(alice.my_id, alias="Ala")  # re-adding keeps it too
    assert _unread(bob, alice) == 1


def test_blocking_or_deleting_the_conversation_clears_the_count(alice, bob, eve):
    _friends(alice, bob)
    eve.add_contact(bob.my_id)
    alice.send_text(bob.my_id, "1")
    eve.send_text(bob.my_id, "spam")
    bob.sync()
    assert bob.unread_total() == 2
    bob.block(eve.my_id)
    bob.delete_conversation(alice.my_id)
    assert bob.unread_total() == 0


def test_unread_count_survives_restart(tmp_path, alice, bob):
    _friends(alice, bob)
    alice.send_text(bob.my_id, "1")
    bob.sync()
    bob._store.close()
    reopened = LocalStore.open(tmp_path / "bob.db", PASSWORD)
    assert reopened.get_contact(alice.my_id).unread == 1


def test_same_message_delivered_twice_is_counted_once(alice, bob):
    _friends(alice, bob)
    message = TextMessage(id=new_message_id(), sent_at=1.0, text="raz")
    contact = bob.contact(alice.my_id)
    bob._handle(alice.my_id, contact, message, SyncResult())
    bob._handle(alice.my_id, bob.contact(alice.my_id), message, SyncResult())
    assert _unread(bob, alice) == 1


# --- Short code: always the same, active for 24 h, optional automatic renewal ---


def test_my_code_is_derived_from_my_id_without_the_server(alice):
    assert alice.my_code == format_code(short_code(alice.my_id))


def test_code_is_inactive_until_shared_then_active_for_24_hours(alice, bob, monkeypatch):
    assert alice.code_active_until() is None
    bob.share_code()
    until = bob.code_active_until()
    assert until is not None and 23.9 * 3600 < until - time.time() <= 24 * 3600
    monkeypatch.setattr(bob, "_clock", lambda: until + 1)
    assert bob.code_active_until() is None


def test_without_auto_renewal_sync_does_not_register_the_code(alice, bob):
    assert bob.auto_renew_code is False  # off by default, like before
    bob.sync()
    with pytest.raises(CodeNotFound):
        alice.add_contact(bob.my_code)


def test_with_auto_renewal_sync_registers_the_code(alice, bob):
    bob.set_auto_renew_code(True)
    assert bob.sync().code_renewed
    assert alice.add_contact(bob.my_code).user_id == bob.my_id


def test_fresh_code_is_not_renewed_on_every_sync(bob, monkeypatch):
    bob.set_auto_renew_code(True)
    bob.sync()
    calls = []
    original = bob._api.register_code
    monkeypatch.setattr(bob._api, "register_code", lambda: calls.append(1) or original())
    bob.sync()
    assert calls == []


def test_code_is_renewed_when_less_than_12_hours_are_left(bob, monkeypatch):
    bob.set_auto_renew_code(True)
    bob.sync()
    until = bob.code_active_until()
    monkeypatch.setattr(bob, "_clock", lambda: until - 11 * 3600)
    assert bob.sync().code_renewed


def test_auto_renewal_while_offline_does_not_break_sync(bob):
    bob.set_auto_renew_code(True)
    bob._api = ServerApi(bob._identity, base_url=UNREACHABLE)
    result = bob.sync()
    assert result.offline and not result.code_renewed


def test_auto_renewal_setting_survives_restart(tmp_path, bob):
    bob.set_auto_renew_code(True)
    bob._store.close()
    reopened = Messenger(LocalStore.open(tmp_path / "bob.db", PASSWORD), bob._api)
    assert reopened.auto_renew_code is True


def test_full_id_is_still_accepted_when_pasted(alice, bob):
    """Hidden from the user, but kept underneath (works without the code server)."""
    assert alice.add_contact(bob.my_id).user_id == bob.my_id


# --- Files (stage 6) ---

PDF = b"%PDF-1.4 " + secrets.token_bytes(1000)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200


def test_file_goes_sent_then_delivered_and_arrives_intact(alice, bob):
    _friends(alice, bob)
    sent = alice.send_file(bob.my_id, "umowa.pdf", "application/pdf", PDF)
    assert sent.status == MessageStatus.SENT and sent.has_files

    assert bob.sync().received == 1
    [received] = bob.messages(alice.my_id)
    assert received.files == (StoredFile("umowa.pdf", "application/pdf", len(PDF)),)
    assert bob.attachment(received.id) == PDF
    assert bob.contact(alice.my_id).unread == 1
    alice.sync()
    assert _statuses(alice, bob) == [MessageStatus.DELIVERED]
    assert alice.attachment(sent.id) == PDF


def test_largest_allowed_file_goes_through_the_server(alice, bob):
    _friends(alice, bob)
    data = secrets.token_bytes(MAX_POST_BYTES)
    assert alice.send_file(bob.my_id, "duzy.bin", "application/octet-stream", data).status == (
        MessageStatus.SENT
    )
    bob.sync()
    [received] = bob.messages(alice.my_id)
    assert bob.attachment(received.id) == data


def test_too_large_file_is_refused_before_sending(alice, bob, server):
    _friends(alice, bob)
    with pytest.raises(FileTooLarge):
        alice.send_file(
            bob.my_id, "za-duzy.bin", "application/octet-stream", b"x" * (MAX_POST_BYTES + 1)
        )
    assert alice.messages(bob.my_id) == []


@pytest.mark.parametrize(
    ("name", "mime"),
    [
        ("../../hasla.txt", "text/plain"),
        ("C:\\Windows\\x.exe", "text/plain"),
        ("ok.txt", "zły typ"),
    ],
)
def test_file_with_a_path_or_bad_type_is_refused(alice, bob, name, mime):
    _friends(alice, bob)
    with pytest.raises(InvalidFile):
        alice.send_file(bob.my_id, name, mime, b"abc")


def test_file_to_a_non_contact_is_refused(alice, bob):
    with pytest.raises(NotAContact):
        alice.send_file(bob.my_id, "a.txt", "text/plain", b"abc")


def test_file_from_a_stranger_becomes_a_request(alice, bob):
    alice.add_contact(bob.my_id)
    alice.send_file(bob.my_id, "zdjecie.png", "image/png", PNG)
    bob.sync()
    [request] = bob.requests()
    assert request.user_id == alice.my_id
    [message] = bob.messages(alice.my_id)
    assert message.has_files and bob.attachment(message.id) == PNG
    alice.sync()
    assert _statuses(alice, bob) == [MessageStatus.SENT]  # no receipt before accepting


# --- Text and several files in one message (stage 9) ---


def _files(*names: str) -> list[AttachedFile]:
    return [AttachedFile(name, "application/octet-stream", name.encode() * 50) for name in names]


def test_text_and_several_files_arrive_as_one_message(alice, bob):
    _friends(alice, bob)
    files = [AttachedFile("umowa.pdf", "application/pdf", PDF), *_files("a.bin", "b.bin")]
    sent = alice.send_post(bob.my_id, "Umowa i załączniki", files)
    assert sent.status == MessageStatus.SENT

    assert bob.sync().received == 1
    [received] = bob.messages(alice.my_id)

    assert received.text == "Umowa i załączniki"
    assert [file.name for file in received.files] == ["umowa.pdf", "a.bin", "b.bin"]
    assert [bob.attachment(received.id, i) for i in range(3)] == [f.data for f in files]
    assert bob.contact(alice.my_id).unread == 1  # one message, not three


def test_ten_files_are_allowed_eleven_are_not(alice, bob):
    _friends(alice, bob)
    names = [f"plik-{n}.bin" for n in range(MAX_FILES_PER_MESSAGE + 1)]
    with pytest.raises(TooManyFiles):
        alice.send_post(bob.my_id, "", _files(*names))
    assert alice.messages(bob.my_id) == []

    alice.send_post(bob.my_id, "", _files(*names[:MAX_FILES_PER_MESSAGE]))
    bob.sync()
    assert len(bob.messages(alice.my_id)[0].files) == MAX_FILES_PER_MESSAGE


def test_files_together_over_twenty_megabytes_are_refused(alice, bob):
    _friends(alice, bob)
    half = b"x" * (MAX_POST_BYTES // 2 + 1)
    files = [AttachedFile("a.bin", "application/octet-stream", half)] * 2
    with pytest.raises(FileTooLarge):
        alice.send_post(bob.my_id, "", files)


def test_message_without_text_and_files_is_refused(alice, bob):
    _friends(alice, bob)
    with pytest.raises(InvalidFile):
        alice.send_post(bob.my_id, "   ", [])


def test_file_from_an_app_version_before_stage_9_is_still_received(alice, bob):
    _friends(alice, bob)
    old = FileMessage(new_message_id(), 1_800_000_000.0, "stary.pdf", "application/pdf", PDF)
    alice._send(bob.my_id, old)  # the old "file" type, as an older app sends it

    bob.sync()

    [received] = bob.messages(alice.my_id)
    assert received.files == (StoredFile("stary.pdf", "application/pdf", len(PDF)),)
    assert bob.attachment(received.id) == PDF


def test_offline_file_waits_and_is_sent_on_next_sync(tmp_path, alice, bob, server):
    _friends(alice, bob)
    online = alice._api
    alice._api = ServerApi(alice._identity, base_url=UNREACHABLE)
    assert (
        alice.send_file(bob.my_id, "a.txt", "text/plain", b"tresc").status == MessageStatus.SENDING
    )
    alice._api = online
    assert alice.sync().sent == 1
    bob.sync()
    [received] = bob.messages(alice.my_id)
    assert bob.attachment(received.id) == b"tresc"


def test_deleting_the_conversation_deletes_its_files(alice, bob):
    _friends(alice, bob)
    sent = alice.send_file(bob.my_id, "a.txt", "text/plain", b"tresc")
    alice.delete_conversation(bob.my_id)
    assert alice.attachment(sent.id) is None


# --- Profiles (stage 6) ---


def _talking(a: Messenger, b: Messenger) -> None:
    """Contacts who have already exchanged a message, so both know each other's ID."""
    _friends(a, b)
    a.send_text(b.my_id, "hej")
    b.sync()
    b.send_text(a.my_id, "hej")
    a.sync()


def test_profile_reaches_contacts_who_know_me(alice, bob):
    _talking(alice, bob)
    alice.set_profile("Ala", PNG)
    result = bob.sync()
    assert result.profiles == 1
    contact = bob.contact(alice.my_id)
    assert (contact.display_name, contact.has_avatar) == ("Ala", True)
    assert bob._store.get_avatar(alice.my_id) == PNG
    assert bob.unread_total() == 1  # only the "hej", the profile is not a message
    assert alice.my_profile() == ("Ala", PNG)


def test_profile_is_not_sent_to_someone_who_does_not_know_me(alice, bob, server):
    alice.add_contact(bob.my_id)  # added Bob, but never wrote to him
    alice.set_profile("Ala", None)
    alice.sync()
    result = bob.sync()
    assert (result.received, result.dropped, result.profiles) == (0, 0, 0)  # nothing was sent
    assert bob.requests() == []


def test_profile_is_sent_after_the_first_message(alice, bob):
    _friends(alice, bob)
    alice.set_profile("Ala", None)
    alice.send_text(bob.my_id, "pierwsza")
    alice.sync()  # the profile goes out once Bob knows Alice
    bob.sync()
    assert bob.contact(alice.my_id).display_name == "Ala"


def test_profile_is_sent_once_per_change(alice, bob, server):
    _talking(alice, bob)
    alice.set_profile("Ala", None)
    alice.sync()
    alice.sync()
    assert bob.sync().profiles == 1
    alice.set_profile("Alicja", None)
    assert bob.sync().profiles == 1
    assert bob.contact(alice.my_id).display_name == "Alicja"


def test_requester_profile_is_shown_after_their_first_message(alice, bob):
    alice.add_contact(bob.my_id)
    alice.set_profile("Ala", PNG)
    alice.send_text(bob.my_id, "Cześć, tu Ala")
    alice.sync()
    bob.sync()
    [request] = bob.requests()
    assert (request.display_name, request.has_avatar) == ("Ala", True)


def test_profile_from_a_stranger_alone_is_dropped(alice, bob, eve):
    eve.add_contact(bob.my_id)
    eve._send(bob.my_id, ProfileMessage(new_message_id(), time.time(), "Bank", PNG))
    result = bob.sync()
    assert (result.profiles, result.dropped) == (0, 1)
    assert bob.requests() == [] and bob.contact(eve.my_id) is None
    assert bob._store.get_avatar(eve.my_id) is None


def test_older_profile_never_overwrites_a_newer_one(alice, bob):
    _talking(alice, bob)
    now = time.time()
    alice._send(bob.my_id, ProfileMessage(new_message_id(), now, "Nowa", None))
    alice._send(bob.my_id, ProfileMessage(new_message_id(), now - 60, "Stara", PNG))
    bob.sync()
    contact = bob.contact(alice.my_id)
    assert (contact.display_name, contact.has_avatar) == ("Nowa", False)


def test_removing_the_avatar_reaches_the_contact(alice, bob):
    _talking(alice, bob)
    alice.set_profile("Ala", PNG)
    bob.sync()
    alice.set_profile("Ala", None)
    bob.sync()
    assert bob.contact(alice.my_id).has_avatar is False
    assert bob._store.get_avatar(alice.my_id) is None


@pytest.mark.parametrize(
    ("name", "avatar"),
    [("x" * 65, None), ("Ala\n", None), ("Ala", b"GIF89a" + b"\x00" * 50), ("Ala", PNG * 600)],
)
def test_invalid_profile_is_refused(alice, name, avatar):
    with pytest.raises(InvalidProfile):
        alice.set_profile(name, avatar)
    assert alice.my_profile() == (None, None)


def test_blocking_forgets_the_profile_and_avatar(alice, bob):
    _talking(alice, bob)
    alice.set_profile("Ala", PNG)
    bob.sync()
    bob.block(alice.my_id)
    blocked = bob.contact(alice.my_id)
    assert (blocked.display_name, blocked.has_avatar) == (None, False)
    assert bob._store.get_avatar(alice.my_id) is None


def test_adding_a_requester_keeps_their_profile(alice, bob):
    alice.add_contact(bob.my_id)
    alice.set_profile("Ala", None)
    alice.send_text(bob.my_id, "hej")
    alice.sync()
    bob.sync()
    contact = bob.add_contact(alice.my_id, alias="Ala z pracy")
    assert (contact.state, contact.display_name, contact.alias) == (
        ContactState.CONTACT,
        "Ala",
        "Ala z pracy",
    )


def test_profile_change_while_offline_is_sent_on_next_sync(alice, bob):
    _talking(alice, bob)
    online = alice._api
    alice._api = ServerApi(alice._identity, base_url=UNREACHABLE)
    alice.set_profile("Ala", None)  # does not raise
    alice._api = online
    alice.sync()
    assert bob.sync().profiles == 1


def test_theme_is_remembered_and_unknown_values_are_refused(tmp_path, alice):
    assert alice.theme == "system"
    alice.set_theme("dark")
    with pytest.raises(ValueError):
        alice.set_theme("różowy")
    alice._store.close()
    reopened = Messenger(LocalStore.open(tmp_path / "alice.db", PASSWORD), alice._api)
    assert reopened.theme == "dark"
