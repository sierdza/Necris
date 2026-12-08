"""Tests for the conversation view (client/gui/conversation.py, stage 9).

They cover the reported problems: one wheel notch moved the view by "light years", long
messages were cut, text could not be copied, file names did not look clickable, and every sync
rebuilt the view (a selection would be lost).
"""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QGuiApplication, QPixmap, QWheelEvent

from client.gui import texts
from client.gui.conversation import (
    PAGE_SIZE,
    SCROLL_STEP,
    ConversationView,
    FileEntry,
    MessageEntry,
    file_button_colors,
)

PEER = "peer-1"


def _entries(count: int, text: str = "Wiadomość numer {n}", start: int = 0) -> list[MessageEntry]:
    return [
        MessageEntry(f"m{n}", n % 2 == 0, f"10:{n % 60:02d}", text.format(n=n))
        for n in range(start, start + count)
    ]


@pytest.fixture
def view(qtbot):
    widget = ConversationView()
    qtbot.addWidget(widget)
    widget.resize(600, 400)
    widget.show()
    qtbot.waitExposed(widget)
    return widget


STABLE_CHECKS = 3  # the layout counts as done when nothing moved this many checks in a row


def _settle(qtbot, view: ConversationView) -> None:
    """Wait until Qt has laid the bubbles out and run the delayed scrolls.

    Not a fixed time: on a slow computer (Windows in CI) the layout takes much longer than on a
    fast one. Every check lets Qt handle its waiting events first.
    """
    bar = view.verticalScrollBar()
    seen: list[tuple] = []

    def nothing_moves() -> bool:
        seen.append((bar.maximum(), bar.value(), view.widget().height()))
        recent = seen[-STABLE_CHECKS:]
        return len(recent) == STABLE_CHECKS and len(set(recent)) == 1

    qtbot.waitUntil(nothing_moves, timeout=5000)


def _wheel(widget, notches: int = -1) -> None:
    """One notch of a mouse wheel = angle 120 (negative: towards the user, i.e. down)."""
    position = QPointF(widget.rect().center())
    event = QWheelEvent(
        position,
        QPointF(widget.mapToGlobal(position.toPoint())),
        QPoint(0, 0),
        QPoint(0, 120 * notches),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QGuiApplication.sendEvent(widget, event)


# --- Scrolling ---


def test_one_wheel_notch_moves_by_a_few_lines_even_past_a_very_long_message(qtbot, view):
    entries = _entries(30)
    entries[15] = MessageEntry("long", False, "10:15", "bardzo długa wiadomość " * 400)
    view.show_messages(PEER, entries)
    _settle(qtbot, view)
    bar = view.verticalScrollBar()
    assert bar.maximum() > 3000  # the long message makes the conversation very tall
    bar.setValue(bar.maximum() // 2)
    before = bar.value()

    _wheel(view.bubble("long").text_view.viewport())  # even over the long message itself

    moved = bar.value() - before
    lines = QGuiApplication.styleHints().wheelScrollLines()
    assert 0 < moved <= lines * SCROLL_STEP


def test_new_conversation_starts_at_the_newest_message(qtbot, view):
    view.show_messages(PEER, _entries(60))
    _settle(qtbot, view)
    bar = view.verticalScrollBar()
    assert bar.value() == bar.maximum() > 0


def test_new_message_keeps_the_view_at_the_bottom(qtbot, view):
    view.show_messages(PEER, _entries(60))
    _settle(qtbot, view)
    view.show_messages(PEER, _entries(61))
    _settle(qtbot, view)
    bar = view.verticalScrollBar()
    assert bar.value() == bar.maximum()


def test_reading_older_messages_is_not_interrupted_by_a_new_incoming_one(qtbot, view):
    view.show_messages(PEER, _entries(60))
    _settle(qtbot, view)
    bar = view.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    position = bar.value()

    incoming = [*_entries(60), MessageEntry("new", False, "11:00", "Nowa od Bartka")]
    view.show_messages(PEER, incoming)
    _settle(qtbot, view)

    assert bar.value() == position


def test_my_own_new_message_is_always_shown(qtbot, view):
    view.show_messages(PEER, _entries(60))
    _settle(qtbot, view)
    bar = view.verticalScrollBar()
    bar.setValue(0 + 50)

    view.show_messages(PEER, [*_entries(60), MessageEntry("mine", True, "11:00", "Moja")])
    _settle(qtbot, view)

    assert bar.value() == bar.maximum()


# --- Long conversations are built in pages ---


def test_only_the_newest_page_of_a_long_conversation_is_built(qtbot, view):
    view.show_messages(PEER, _entries(PAGE_SIZE * 2 + 50))
    _settle(qtbot, view)
    shown = view.texts()
    assert len(shown) == PAGE_SIZE
    assert shown[-1].endswith(f"Wiadomość numer {PAGE_SIZE * 2 + 49}")


def test_scrolling_to_the_top_adds_older_messages_and_keeps_the_place(qtbot, view):
    view.show_messages(PEER, _entries(PAGE_SIZE * 2 + 50))
    _settle(qtbot, view)
    first = view.bubbles()[0]
    bar = view.verticalScrollBar()

    bar.setValue(0)
    _settle(qtbot, view)

    assert len(view.texts()) == PAGE_SIZE * 2
    # the message that was on top is still in view (on a slow computer layout takes a while)
    qtbot.waitUntil(lambda: _is_in_view(view, first), timeout=2000)


def test_late_jump_to_the_newest_message_does_not_undo_scrolling_up(qtbot, view):
    view.show_messages(PEER, _entries(PAGE_SIZE * 2 + 50))
    _settle(qtbot, view)
    first = view.bubbles()[0]
    assert view.verticalScrollBar().maximum() > 0  # laid out: there is something to scroll

    # On a slower computer (seen on Windows) the delayed half of "go to the newest message" ran
    # only after the user had already scrolled up and older messages had been loaded.
    view.scroll_to_bottom()
    view.verticalScrollBar().setValue(0)
    _settle(qtbot, view)

    assert len(view.texts()) == PAGE_SIZE * 2
    qtbot.waitUntil(lambda: _is_in_view(view, first), timeout=2000)


def _is_in_view(view, bubble) -> bool:
    top = bubble.mapTo(view.viewport(), QPoint(0, 0)).y()
    return 0 <= top <= view.viewport().height()


# --- Long messages ---


def test_long_message_is_shown_in_full(qtbot, view):
    text = "\n".join(f"Linia {n}: " + "słowo " * 30 for n in range(80))
    view.show_messages(PEER, [MessageEntry("long", False, "10:00", text)])
    _settle(qtbot, view)
    field = view.bubble("long").text_view

    assert field.toPlainText() == text
    assert field.height() >= field.document().size().height()  # nothing cut off
    assert view.bubble("long").height() > field.height()


def test_very_long_word_wraps_instead_of_widening_the_bubble(qtbot, view):
    view.show_messages(PEER, [MessageEntry("word", True, "10:00", "x" * 2000)])
    _settle(qtbot, view)
    bubble = view.bubble("word")
    assert bubble.width() <= view.viewport().width() * 0.75
    assert bubble.text_view.height() > 10 * bubble.fontMetrics().height()


def test_bubbles_follow_the_window_width(qtbot, view):
    view.show_messages(PEER, [MessageEntry("m", True, "10:00", "zdanie " * 200)])
    _settle(qtbot, view)
    wide = view.bubble("m").width()

    view.resize(350, 400)
    _settle(qtbot, view)

    assert view.bubble("m").width() < wide
    assert view.bubble("m").width() <= view.viewport().width() * 0.75


# --- Copying ---


def test_text_can_be_selected_and_copied(qtbot, view):
    view.show_messages(PEER, [MessageEntry("m", False, "10:00", "Kod do drzwi: 4821")])
    _settle(qtbot, view)
    field = view.bubble("m").text_view
    assert field.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
    assert field.isReadOnly()

    cursor = field.textCursor()
    cursor.setPosition(14)
    cursor.setPosition(18, cursor.MoveMode.KeepAnchor)
    field.setTextCursor(cursor)
    field.copy()

    assert QGuiApplication.clipboard().text() == "4821"


def test_context_menu_is_in_polish_and_copies_the_whole_message(qtbot, view):
    view.show_messages(PEER, [MessageEntry("m", False, "10:00", "Cała treść\nw dwóch liniach")])
    _settle(qtbot, view)
    menu = view.bubble("m").text_view.build_menu()
    actions = {action.text(): action for action in menu.actions()}
    assert set(actions) == {texts.COPY_ACTION, texts.COPY_MESSAGE_ACTION, texts.SELECT_ALL_ACTION}
    assert not actions[texts.COPY_ACTION].isEnabled()  # nothing selected yet

    actions[texts.COPY_MESSAGE_ACTION].trigger()

    assert QGuiApplication.clipboard().text() == "Cała treść\nw dwóch liniach"


def test_selection_survives_a_sync_that_changes_the_status(qtbot, view):
    view.show_messages(PEER, [MessageEntry("m", True, "10:00 · wysłano ✓", "Zaznacz mnie")])
    _settle(qtbot, view)
    field = view.bubble("m").text_view
    field.selectAll()

    view.show_messages(PEER, [MessageEntry("m", True, "10:00 · dostarczono ✓✓", "Zaznacz mnie")])

    assert view.bubble("m").text_view is field  # updated in place, not rebuilt
    assert field.textCursor().selectedText() == "Zaznacz mnie"
    assert "dostarczono" in view.texts()[0]


def test_switching_conversations_shows_only_the_new_one(qtbot, view):
    view.show_messages(PEER, _entries(3))
    old = view.bubbles()

    view.show_messages("peer-2", [MessageEntry("x", False, "10:00", "Inna rozmowa")])

    # Hidden at once: Qt frees widgets later, and until then they were drawn over the new ones.
    assert not any(bubble.isVisible() for bubble in old)
    _settle(qtbot, view)
    assert view.texts() == ["10:00\nInna rozmowa"]


# --- Files ---


def test_file_button_looks_clickable_and_reports_which_file(qtbot, view):
    files = (FileEntry(0, "📎 umowa.pdf (3 KB)"), FileEntry(1, "📎 skan.png (1 MB)"))
    view.show_messages(PEER, [MessageEntry("m", False, "10:00", "Dwa pliki", files)])
    _settle(qtbot, view)
    buttons = view.bubble("m").file_buttons
    assert [b.text() for b in buttons] == ["📎 umowa.pdf (3 KB)", "📎 skan.png (1 MB)"]
    assert all(b.cursor().shape() == Qt.CursorShape.PointingHandCursor for b in buttons)
    normal, hover = file_button_colors(outgoing=False, dark=False)
    assert ":hover" in buttons[0].styleSheet() and hover in buttons[0].styleSheet()
    assert normal != hover  # lighter or darker under the mouse

    with qtbot.waitSignal(view.file_clicked) as clicked:
        qtbot.mouseClick(buttons[1], Qt.MouseButton.LeftButton)
    assert clicked.args == ["m", 1]


def test_picture_preview_is_shown_on_the_file_button(qtbot, view):
    preview = QPixmap(200, 150)
    preview.fill(Qt.GlobalColor.darkGreen)
    files = (FileEntry(0, "📎 kot.png (40 KB)", preview),)
    view.show_messages(PEER, [MessageEntry("m", False, "10:00", "", files)])
    _settle(qtbot, view)
    button = view.bubble("m").file_buttons[0]
    assert button.iconSize().toTuple() == (200, 150)
    assert button.height() > 150
    assert view.bubble("m").text_view is None  # a file without text has no empty text field
