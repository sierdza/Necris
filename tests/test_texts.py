"""Tests for client/gui/texts.py: every error the user can meet has a Polish explanation."""

import pytest

from client.core.api import RequestRejected, ServerUnreachable
from client.core.backup import (
    BackupDamaged,
    BackupPasswordTooShort,
    NotABackup,
    UnsupportedBackupVersion,
    WrongBackupPassword,
)
from client.core.messenger import (
    CannotAddSelf,
    CodeMismatch,
    CodeNotFound,
    FileTooLarge,
    InvalidContactInput,
    InvalidFile,
    InvalidProfile,
    NotAContact,
)
from client.core.storage import (
    ContactState,
    Direction,
    MessageStatus,
    StoreAlreadyExists,
    StoredFile,
    StoredMessage,
    WrongPassword,
)
from client.gui import texts
from client.gui.dialogs import contact_name
from client.gui.images import InvalidImage
from client.gui.main_window import message_line


@pytest.mark.parametrize(
    "error",
    [
        WrongPassword("x"),
        StoreAlreadyExists("x"),
        InvalidContactInput("x"),
        CodeNotFound("x"),
        CodeMismatch("x"),
        CannotAddSelf("x"),
        NotAContact("x"),
        ServerUnreachable("x"),
        FileTooLarge("x"),
        InvalidFile("x"),
        InvalidProfile("x"),
        InvalidImage("x"),
        BackupPasswordTooShort("x"),
        WrongBackupPassword("x"),
        NotABackup("x"),
        UnsupportedBackupVersion("x"),
        BackupDamaged("x"),
        OSError("x"),
    ],
)
def test_known_errors_have_their_own_text(error):
    text = texts.error_text(error)
    assert text and text != texts.GENERIC_ERROR


@pytest.mark.parametrize(
    ("status_code", "detail", "fragment"),
    [
        (401, "timestamp outside the allowed window", "Zegar komputera"),
        (429, "too many", "zbyt szybko"),
        (507, "mailbox full", "pełna"),
        (400, "bad", "kod 400"),
    ],
)
def test_server_refusals_are_explained(status_code, detail, fragment):
    assert fragment in texts.error_text(RequestRejected(status_code, detail))


def test_unexpected_error_gets_a_generic_text_without_details():
    assert texts.error_text(KeyError("secret internals")) == texts.GENERIC_ERROR


def test_every_status_and_contact_state_has_a_label():
    assert set(texts.STATUS_LABELS) == set(MessageStatus)
    assert {texts.contact_state_label(state) for state in ContactState} == {
        "kontakt",
        "prośba",
        "zablokowany",
    }


def test_message_line_shows_time_status_and_text_without_the_author():
    message = StoredMessage(
        id="a" * 32,
        peer_id="b",
        direction=Direction.OUTGOING,
        text="Cześć!",
        sent_at=0.0,
        status=MessageStatus.DELIVERED,
    )
    header, body = message_line(message, "Bartek").split("\n")
    assert header.endswith(" · dostarczono ✓✓") and texts.YOU not in header
    assert body == "Cześć!"
    incoming = StoredMessage(
        id="c" * 32,
        peer_id="b",
        direction=Direction.INCOMING,
        text="Hej",
        sent_at=0.0,
        status=MessageStatus.RECEIVED,
    )
    assert "Bartek" not in message_line(incoming, "Bartek")  # 1:1 - the side shows who wrote
    assert "·" not in message_line(incoming, "Bartek").split("\n")[0]  # just the time
    # Kept for group conversations, if they ever come:
    assert message_line(incoming, "Bartek", show_author=True).startswith("Bartek · ")
    assert message_line(message, "Bartek", show_author=True).startswith(f"{texts.YOU} · ")


@pytest.mark.parametrize(
    ("size", "expected"),
    [(0, "0 B"), (1023, "1023 B"), (1024, "1 KB"), (350_000, "342 KB"), (5 * 2**20, "5,0 MB")],
)
def test_file_size_is_written_the_polish_way(size, expected):
    assert texts.format_size(size) == expected


def test_file_message_line_shows_name_and_size():
    message = StoredMessage(
        id="a" * 32,
        peer_id="b",
        direction=Direction.INCOMING,
        text="",
        sent_at=0.0,
        status=MessageStatus.RECEIVED,
        files=(StoredFile("umowa.pdf", "application/pdf", 1_468_006),),
    )
    assert message_line(message, "Bartek").split("\n")[1] == "📎 umowa.pdf (1,4 MB)"


def test_message_with_text_and_files_shows_the_text_first_then_one_line_per_file():
    message = StoredMessage(
        id="a" * 32,
        peer_id="b",
        direction=Direction.OUTGOING,
        text="Umowa i skan",
        sent_at=0.0,
        status=MessageStatus.SENT,
        files=(
            StoredFile("umowa.pdf", "application/pdf", 2048),
            StoredFile("skan.png", "image/png", 3 * 1024 * 1024),
        ),
    )
    _header, *lines = message_line(message, "Bartek").split("\n")
    assert lines == ["Umowa i skan", "📎 umowa.pdf (2 KB)", "📎 skan.png (3,0 MB)"]


def test_my_alias_beats_the_name_they_gave_which_beats_the_code():
    from client.core.storage import Contact

    contact = Contact("x" * 55, ContactState.CONTACT, 0.0, alias="Szef", display_name="Prezes")
    assert contact_name(contact) == "Szef"
    assert contact_name(Contact("x" * 55, ContactState.CONTACT, 0.0, display_name="Prezes")) == (
        "Prezes"
    )


def test_backup_errors_are_told_apart():
    """Wrong password, a foreign file and a damaged backup need different advice."""
    shown = {
        texts.error_text(error)
        for error in (WrongBackupPassword(), NotABackup(), BackupDamaged(), OSError())
    }
    assert len(shown) == 4


def test_server_unreachable_is_not_reported_as_a_file_problem():
    """ServerUnreachable must keep its own text even though OSError is in the list."""
    assert "serwerem" in texts.error_text(ServerUnreachable("x"))
