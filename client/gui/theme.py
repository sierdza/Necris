"""Light and dark look of the app.

Every window uses Qt's "Fusion" style with our own colour palette, so the app looks the same on
every Windows version (and in the screenshot tests) and the dark mode covers all controls.
The user picks "like the system", light or dark in the settings; the choice is kept in the
encrypted database, so before the password is entered the start window follows the system.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

THEME_SYSTEM, THEME_LIGHT, THEME_DARK = "system", "light", "dark"
THEMES = (THEME_SYSTEM, THEME_LIGHT, THEME_DARK)
ACCENT = "#2f6fdb"  # the blue of the app icon

_LIGHT = {
    QPalette.ColorRole.Window: "#f3f4f6",
    QPalette.ColorRole.WindowText: "#1f2328",
    QPalette.ColorRole.Base: "#ffffff",
    QPalette.ColorRole.AlternateBase: "#f6f8fa",
    QPalette.ColorRole.Text: "#1f2328",
    QPalette.ColorRole.Button: "#ffffff",
    QPalette.ColorRole.ButtonText: "#1f2328",
    QPalette.ColorRole.ToolTipBase: "#ffffff",
    QPalette.ColorRole.ToolTipText: "#1f2328",
    QPalette.ColorRole.PlaceholderText: "#6e7781",
    QPalette.ColorRole.Highlight: ACCENT,
    QPalette.ColorRole.HighlightedText: "#ffffff",
    QPalette.ColorRole.Link: ACCENT,
    QPalette.ColorRole.Mid: "#d0d7de",
}
_DARK = {
    QPalette.ColorRole.Window: "#1e1f22",
    QPalette.ColorRole.WindowText: "#e6e6e6",
    QPalette.ColorRole.Base: "#2b2d31",
    QPalette.ColorRole.AlternateBase: "#313338",
    QPalette.ColorRole.Text: "#e6e6e6",
    QPalette.ColorRole.Button: "#2b2d31",
    QPalette.ColorRole.ButtonText: "#e6e6e6",
    QPalette.ColorRole.ToolTipBase: "#2b2d31",
    QPalette.ColorRole.ToolTipText: "#e6e6e6",
    QPalette.ColorRole.PlaceholderText: "#8b8f97",
    QPalette.ColorRole.Highlight: ACCENT,
    QPalette.ColorRole.HighlightedText: "#ffffff",
    QPalette.ColorRole.Link: "#6ea0ff",
    QPalette.ColorRole.Mid: "#3f4147",
}
_DISABLED_TEXT = {False: "#a0a7af", True: "#6b6f76"}


def system_is_dark() -> bool:
    """Whether Windows (or another system) is set to dark mode."""
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def resolve(choice: str) -> bool:
    """True if the choice means dark colours right now."""
    if choice == THEME_DARK:
        return True
    if choice == THEME_LIGHT:
        return False
    return system_is_dark()


def palette(dark: bool) -> QPalette:
    result = QPalette()
    for role, color in (_DARK if dark else _LIGHT).items():
        result.setColor(role, QColor(color))
    for role in (
        QPalette.ColorRole.Text,
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.ButtonText,
    ):
        result.setColor(QPalette.ColorGroup.Disabled, role, QColor(_DISABLED_TEXT[dark]))
    return result


def apply_theme(app: QApplication, choice: str) -> bool:
    """Switch all windows to the chosen look. Returns True if it is dark."""
    dark = resolve(choice if choice in THEMES else THEME_SYSTEM)
    app.setStyle("Fusion")
    app.setPalette(palette(dark))
    # Widgets with their own style sheet (e.g. a bold label) keep the colours they were given
    # when first shown; setting the sheet again makes them take the new palette.
    for widget in app.allWidgets():
        if widget.styleSheet():
            widget.setStyleSheet(widget.styleSheet())
    return dark


def is_dark() -> bool:
    """Whether the colours in use now are dark (read from the application palette)."""
    return QApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128


def error_color() -> str:
    """Red that is readable on the current background."""
    return "#ff7b72" if is_dark() else "#cf222e"
