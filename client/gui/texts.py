"""All user-visible texts of the GUI (Polish) and translation of errors into messages.

Keeping texts in one place makes the windows easier to read and lets tests refer to the same
strings. Errors raised by client.core carry English technical messages; error_text() maps the
exception *type* to a sentence the user understands.
"""

from client.core.api import RequestRejected, ServerUnreachable, UntrustedCertificate
from client.core.backup import MIN_PASSWORD_LENGTH as MIN_BACKUP_PASSWORD_LENGTH
from client.core.backup import (
    BackupDamaged,
    BackupPasswordTooShort,
    NotABackup,
    UnsupportedBackupVersion,
    WrongBackupPassword,
)
from client.core.config import UrlProblem, server_url_problem
from client.core.messenger import (
    CannotAddSelf,
    CodeMismatch,
    CodeNotFound,
    FileTooLarge,
    InvalidContactInput,
    InvalidFile,
    InvalidProfile,
    NotAContact,
    TooManyFiles,
)
from client.core.storage import ContactState, MessageStatus, StoreAlreadyExists, WrongPassword
from client.gui.images import InvalidImage
from common.messages import MAX_FILES_PER_MESSAGE, MAX_POST_BYTES

APP_TITLE = "Necris"
TITLE_WITH_UNREAD = "({n}) Necris"
UNREAD_SUFFIX = " ({n})"

# Start screen
SETUP_TITLE = "Witaj! Utwórz swoje konto"
SETUP_INFO = (
    "Konto powstaje tylko na tym komputerze. Nie podajesz maila ani numeru telefonu.\n"
    "Hasło chroni Twoje rozmowy zapisane na dysku. Nie da się go odzyskać."
)
SERVER_LABEL = "Adres serwera:"
# S105 below: these are on-screen labels, not passwords.
PASSWORD_LABEL = "Hasło:"  # noqa: S105
REPEAT_PASSWORD_LABEL = "Powtórz hasło:"  # noqa: S105
CREATE_BUTTON = "Utwórz konto"
UNLOCK_TITLE = "Podaj hasło, aby otworzyć rozmowy"
UNLOCK_BUTTON = "Otwórz"
PASSWORD_TOO_SHORT = "Hasło musi mieć co najmniej {n} znaków."  # noqa: S105 (message text)
PASSWORDS_DIFFER = "Hasła nie są takie same."
INVALID_SERVER_URL = "Adres serwera musi zaczynać się od http:// lub https://"
SERVER_NEEDS_HTTPS = (
    "Serwer w internecie musi mieć adres https://. Zwykłe http:// jest dozwolone tylko dla "
    "serwera na tym komputerze albo w sieci domowej (np. 127.0.0.1 lub 192.168.x.x)."
)

RESTORE_LINK = "Mam kopię zapasową"

# Backup (saving in Settings, restoring from the start screen)
ONE_COMPUTER_WARNING = (
    "Używaj konta tylko na jednym komputerze naraz. "
    "Na starym komputerze usuń konto lub przestań go używać."
)
BACKUP_LABEL = "Kopia zapasowa:"
BACKUP_INFO = (
    "Kopia zawiera całe konto: klucze, kontakty, profil, historię rozmów i pliki. "
    "Bez kopii utrata komputera oznacza utratę konta."
)
BACKUP_BUTTON = "Zapisz kopię zapasową…"
BACKUP_TITLE = "Zapisz kopię zapasową"
BACKUP_DIALOG_INFO = (
    f"Wymyśl osobne hasło kopii, co najmniej {MIN_BACKUP_PASSWORD_LENGTH} znaków. "
    "Bez niego kopii nie da się otworzyć, a hasła nie da się odzyskać."
)
BACKUP_KEY_LABEL = "Hasło kopii:"
BACKUP_KEY_REPEAT_LABEL = "Powtórz hasło kopii:"
BACKUP_KEY_TOO_SHORT = f"Hasło kopii musi mieć co najmniej {MIN_BACKUP_PASSWORD_LENGTH} znaków."
BACKUP_SAVE_BUTTON = "Wybierz miejsce i zapisz…"
BACKUP_FILE_TITLE = "Gdzie zapisać kopię?"
BACKUP_FILE_FILTER = "Kopia zapasowa (*.snz)"
BACKUP_DEFAULT_NAME = "necris-kopia-{date}.snz"
BACKUP_SAVING = "Zapisuję kopię… To może potrwać kilka sekund."
BACKUP_SAVED = (
    "Zapisano kopię „{name}” (kontakty: {contacts}, wiadomości: {messages}, pliki: {files})."
)
RESTORE_TITLE = "Odtwórz konto z kopii"
RESTORE_INFO = (
    "Wybierz plik kopii (.snz) i podaj jej hasło. Potem ustaw hasło, którym będziesz "
    "otwierać aplikację na tym komputerze (może być takie jak wcześniej)."
)
RESTORE_FILE_LABEL = "Plik kopii:"
RESTORE_NEW_KEY_LABEL = "Nowe hasło do aplikacji:"
RESTORE_NEW_KEY_REPEAT_LABEL = "Powtórz nowe hasło:"
RESTORE_CHOOSE_BUTTON = "Wybierz…"
RESTORE_FILE_TITLE = "Wybierz plik kopii"
RESTORE_NO_FILE = "Wybierz plik kopii."
RESTORE_BUTTON = "Odtwórz konto"
RESTORING = "Odtwarzam konto… To może potrwać kilka sekund."

# Main window
TAB_CONVERSATIONS = "Rozmowy"
TAB_REQUESTS = "Prośby ({n})"
ADD_CONTACT_BUTTON = "+ Dodaj kontakt"
SETTINGS_BUTTON = "Ustawienia"
PROFILE_BUTTON = "Mój profil"
NO_CONVERSATION = "Wybierz rozmowę z listy albo dodaj kontakt."
MESSAGE_PLACEHOLDER = "Napisz wiadomość…"
SEND_BUTTON = "Wyślij"
ATTACH_BUTTON = "📎"
ATTACH_TOOLTIP = "Dołącz pliki (możesz też przeciągnąć je do okna)"
CHOOSE_FILE_TITLE = "Wybierz pliki do wysłania"
STAGED_REMOVE = "✕"
STAGED_REMOVE_TOOLTIP = "Nie wysyłaj tego pliku"
SAVE_FILE_TITLE = "Zapisz plik"
SAVE_AS_ACTION = "Zapisz jako…"
FILE_SAVED = "Zapisano plik: {name}"
FILE_NOT_SAVED = "Nie udało się zapisać pliku. Wybierz inne miejsce."
FILE_NOT_READ = "Nie udało się odczytać pliku."
FILE_LINE = "📎 {name} ({size})"
FILE_HINT = "Kliknij, aby zapisać."
# Films, sounds and animations (stage 10)
VIDEO_LINE = "🎬 {name} ({size})"
AUDIO_LINE = "🎵 {name} ({size})"
VIDEO_HINT = "Kliknij, aby obejrzeć."
AUDIO_HINT = "Prawy przycisk – zapisz plik."
PLAY_ACTION = "Odtwórz"
PLAY = "Odtwórz"
PAUSE = "Pauza"
MUTE = "Wycisz"
UNMUTE = "Włącz dźwięk"
VOLUME = "Głośność"
FULL_SCREEN = "Pełny ekran (dwuklik na obrazie)"
EXIT_FULL_SCREEN = "Zakończ pełny ekran (Esc)"
PLAYER_TITLE = "{name} – Necris"
VIDEO_FAILED = "Nie udało się odtworzyć tego filmu. Możesz go zapisać i otworzyć innym programem."
# Viewer window for pictures, GIFs and films (stage 11)
PICTURE_HINT = "Kliknij, aby otworzyć."
OPEN_ACTION = "Otwórz"
PREVIOUS_FILE = "Poprzednie zdjęcie lub film (←)"
NEXT_FILE = "Następne zdjęcie lub film (→)"
ZOOM_IN = "Powiększ (+ albo kółko myszy)"
ZOOM_OUT = "Pomniejsz (− albo kółko myszy)"
ACTUAL_SIZE = "Oryginalny rozmiar"
FIT = "Dopasuj"
FIT_HINT = "Pokaż całe zdjęcie w oknie"
PICTURE_FAILED = (
    "Nie udało się otworzyć tego zdjęcia. Możesz je zapisać i otworzyć innym programem."
)
COPY_ACTION = "Kopiuj"
COPY_MESSAGE_ACTION = "Kopiuj całą wiadomość"
SELECT_ALL_ACTION = "Zaznacz wszystko"
REQUEST_PROFILE_NOTE = (
    "Przedstawia się jako „{name}”. Tę nazwę i zdjęcie podał nadawca – nie są sprawdzone.\n"
    "Kod nadawcy: {code}"
)
REQUEST_NO_PROFILE_NOTE = "Kod nadawcy: {code}"
ACCEPT_BUTTON = "Przyjmij"
REJECT_BUTTON = "Odrzuć i zablokuj"
REQUEST_INFO = (
    "Ta osoba nie jest w Twoich kontaktach. Dopóki nie przyjmiesz prośby, nie dowie się,\n"
    "czy wiadomość do Ciebie dotarła."
)
VERIFIED_BADGE = "✔ zweryfikowany"
NOT_VERIFIED_BADGE = "niezweryfikowany"
MENU_RENAME = "Zmień nazwę…"
MENU_VERIFY = "Porównaj odcisk klucza…"
MENU_DELETE_CONVERSATION = "Usuń rozmowę"
MENU_BLOCK = "Zablokuj"
CONVERSATION_MENU = "Opcje ▾"
YOU = "Ty"
OFFLINE = "Brak połączenia z serwerem – wiadomości wyślą się, gdy wróci."

STATUS_LABELS = {
    MessageStatus.SENDING: "wysyłanie…",
    MessageStatus.SENT: "wysłano ✓",
    MessageStatus.DELIVERED: "dostarczono ✓✓",
    MessageStatus.FAILED: "nie wysłano ✗",
    MessageStatus.RECEIVED: "",
}

# Dialogs
PROFILE_TITLE = "Mój profil"
PROFILE_INFO = (
    "Nazwę i zdjęcie dostaną tylko Twoje kontakty, po pierwszej wymianie wiadomości.\n"
    "Obie rzeczy są opcjonalne."
)
DISPLAY_NAME_LABEL = "Twoja nazwa:"
CHOOSE_AVATAR_BUTTON = "Wybierz zdjęcie…"
REMOVE_AVATAR_BUTTON = "Usuń zdjęcie"
CHOOSE_AVATAR_TITLE = "Wybierz zdjęcie"
IMAGE_FILTER = "Obrazy (*.png *.jpg *.jpeg *.gif *.bmp *.webp)"
INVALID_DISPLAY_NAME = "Nazwa może mieć najwyżej 64 znaki."
PROFILE_SAVED = "Zapisano profil. Kontakty dostaną go przy najbliższym połączeniu."
ADD_CONTACT_TITLE = "Dodaj kontakt"
ADD_CONTACT_INFO = "Wpisz kod, który podał Ci znajomy (np. TQ2M-HB7K-4ZXA)."
CONTACT_CODE_LABEL = "Kod znajomego:"
EMPTY_CONTACT_INPUT = "Wpisz kod znajomego."
ALIAS_LABEL = "Twoja nazwa dla kontaktu (opcjonalnie):"
ADD_BUTTON = "Dodaj"
CANCEL_BUTTON = "Anuluj"
RENAME_TITLE = "Zmień nazwę kontaktu"
SAVE_BUTTON = "Zapisz"

SETTINGS_TITLE = "Ustawienia"
MY_CODE_LABEL = "Twój kod (podaj go znajomym, żeby mogli Cię dodać):"
COPY_BUTTON = "Kopiuj"
COPIED = "Skopiowano do schowka."
MY_FINGERPRINT_LABEL = "Odcisk Twojego klucza:"
ACTIVATE_CODE_BUTTON = "Włącz kod na 24 h"
CODE_ACTIVE = "Kod działa do {when}."
CODE_INACTIVE = "Kod jest wyłączony – znajomi nie mogą Cię teraz dodać."
AUTO_RENEW_CHECKBOX = "Odnawiaj kod automatycznie"
AUTO_RENEW_INFO = "Kod będzie działał, dopóki uruchamiasz aplikację przynajmniej raz na dobę."
THEME_LABEL = "Wygląd:"
THEME_NAMES = {"system": "jak w systemie", "light": "jasny", "dark": "ciemny"}
SERVER_SAVE_BUTTON = "Zmień serwer"
SERVER_SAVED = "Zapisano nowy adres serwera."
BLOCKED_LABEL = "Zablokowani:"
UNBLOCK_BUTTON = "Odblokuj"
CLOSE_BUTTON = "Zamknij"

VERIFY_TITLE = "Porównaj odcisk klucza"
VERIFY_INFO = (
    "Porównajcie odciski klucza na żywo, przez telefon albo osobiście. "
    "Jeśli odcisk kontaktu u Ciebie jest taki sam jak „Twój odcisk” u niego, "
    "rozmawiasz z właściwą osobą."
)
CONTACT_FINGERPRINT_LABEL = "Odcisk kontaktu:"
VERIFY_MATCH_BUTTON = "Zgadza się"
VERIFY_MISMATCH_BUTTON = "Nie zgadza się"

# Errors
GENERIC_ERROR = "Coś poszło nie tak. Spróbuj ponownie."
_ERRORS: list[tuple[type[Exception], str]] = [
    (WrongPassword, "Nieprawidłowe hasło."),
    (StoreAlreadyExists, "Na tym komputerze istnieje już konto."),
    (InvalidContactInput, "To nie jest poprawny kod. Sprawdź, czy nie ma literówki (12 znaków)."),
    (
        CodeNotFound,
        "Nie ma takiego kodu albo jest wyłączony. "
        "Poproś znajomego, żeby włączył kod w Ustawieniach.",
    ),
    (
        CodeMismatch,
        "UWAGA: serwer wskazał inną osobę, niż wynika z kodu. Kontakt NIE został dodany. "
        "Serwer może być nieuczciwy – sprawdź jego adres w Ustawieniach.",
    ),
    (CannotAddSelf, "Nie możesz dodać samego siebie."),
    (
        FileTooLarge,
        f"Za duże pliki: jedna wiadomość może mieć razem najwyżej {MAX_POST_BYTES // 2**20} MB.",
    ),
    (TooManyFiles, f"Jedna wiadomość może mieć najwyżej {MAX_FILES_PER_MESSAGE} plików."),
    (InvalidFile, "Nie można wysłać pliku o takiej nazwie. Zmień nazwę pliku."),
    (
        InvalidProfile,
        "Nazwa może mieć najwyżej 64 znaki, a zdjęcie musi być w formacie PNG lub JPEG.",
    ),
    (InvalidImage, "Tego pliku nie da się użyć jako zdjęcia. Wybierz zdjęcie PNG lub JPEG."),
    (NotAContact, "Najpierw dodaj tę osobę do kontaktów (albo przyjmij jej prośbę)."),
    (
        UntrustedCertificate,
        "Serwer ma nieprawidłowy certyfikat HTTPS. Sprawdź adres serwera. Jeśli to Twój serwer, "
        "sprawdź w instrukcji, czy Caddy dostał certyfikat dla tej domeny.",
    ),
    (ServerUnreachable, "Nie można połączyć się z serwerem. Sprawdź internet i adres serwera."),
    (BackupPasswordTooShort, BACKUP_KEY_TOO_SHORT),
    (WrongBackupPassword, "Nieprawidłowe hasło kopii (albo plik kopii został zmieniony)."),
    (NotABackup, "To nie jest plik kopii zapasowej Necris."),
    (
        UnsupportedBackupVersion,
        "Ta kopia pochodzi z nowszej wersji aplikacji. Zaktualizuj aplikację.",
    ),
    (BackupDamaged, "Plik kopii jest uszkodzony albo niekompletny. Użyj innej kopii."),
    # Last: more specific errors above may also be OSErrors.
    (OSError, "Nie można odczytać albo zapisać pliku. Sprawdź, czy masz dostęp do tego miejsca."),
]


def server_url_error(url: str) -> str | None:
    """Why the typed server address cannot be used, in Polish, or None if it is fine."""
    problem = server_url_problem(url)
    if problem is None:
        return None
    return SERVER_NEEDS_HTTPS if problem == UrlProblem.NEEDS_HTTPS else INVALID_SERVER_URL


def error_text(error: Exception) -> str:
    """A Polish sentence describing the error for the user."""
    if isinstance(error, RequestRejected):
        if error.status_code == 401 and "timestamp" in error.detail:
            return "Zegar komputera jest przestawiony. Ustaw poprawną datę i godzinę."
        if error.status_code == 429:
            return "Wysyłasz zbyt szybko. Odczekaj chwilę."
        if error.status_code == 507:
            return "Skrzynka odbiorcy jest pełna. Spróbuj później."
        return f"Serwer odrzucił żądanie (kod {error.status_code})."
    for error_type, text in _ERRORS:
        if isinstance(error, error_type):
            return text
    return GENERIC_ERROR


def contact_state_label(state: ContactState) -> str:
    return {
        ContactState.CONTACT: "kontakt",
        ContactState.REQUEST: "prośba",
        ContactState.BLOCKED: "zablokowany",
    }[state]


def format_size(size: int) -> str:
    """File size the Polish way: 512 B, 12 KB, 1,4 MB."""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{round(size / 1024)} KB"
    return f"{size / 2**20:.1f} MB".replace(".", ",")
