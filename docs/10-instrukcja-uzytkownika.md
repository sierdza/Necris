# 10 – Instrukcja użytkownika

Dla osoby, która chce po prostu rozmawiać – bez Pythona i bez programowania.
Potrzebny jest Windows 10 lub 11 oraz adres serwera (od osoby, która go postawiła –
[09 – Serwer na VPS](09-serwer-vps.md)).

## 1. Pobranie programu

Program to jeden plik **`Necris.exe`** (ok. 50 MB). Nie wymaga instalacji.

Pobierz go z zakładki **Releases** w repozytorium projektu (najnowsza wersja:
https://github.com/sierdza/Necris/releases/latest/download/Necris.exe) i przenieś
np. na Pulpit albo do `Dokumenty`.

## 2. Pierwsze uruchomienie i ostrzeżenie Windows

Program nie ma płatnego podpisu cyfrowego Microsoftu (D-86), więc przy pierwszym uruchomieniu
Windows pokaże niebieskie okno **„System Windows ochronił Twój komputer”** (SmartScreen).

1. Kliknij **Więcej informacji**.
2. Sprawdź, że w polu „Aplikacja” jest `Necris.exe`, a „Wydawca: Nieznany wydawca”.
3. Kliknij **Uruchom mimo to**.

Robisz to tylko raz. Zrób to wyłącznie dla pliku pobranego z repozytorium projektu – plik
`.exe` z nieznanego źródła mógłby udawać ten program.

Pierwsze otwarcie trwa kilka sekund dłużej (program rozpakowuje się do folderu tymczasowego).

## 3. Załóż konto

Okno **„Witaj! Utwórz swoje konto”**:

1. **Adres serwera** – np. `https://komunikator.jankowalski.pl`.
   Adres w internecie musi zaczynać się od `https://`. Zwykłe `http://` program przyjmie tylko
   dla serwera na tym samym komputerze lub w sieci domowej (D-81).
2. **Hasło** i **Powtórz hasło** (co najmniej 8 znaków). Hasło chroni rozmowy zapisane na dysku.
   **Nie da się go odzyskać** – zapisz je w bezpiecznym miejscu.
3. **Utwórz konto**.

Nie podajesz maila ani telefonu. Konto to para kluczy zapisana tylko na Twoim komputerze
(`%APPDATA%\Necris\client.db`, zaszyfrowane hasłem).

## 4. Dodaj znajomego

1. Ty: **Ustawienia → Włącz kod na 24 h → Kopiuj** i wyślij kod znajomemu (SMS-em, mailem,
   na kartce – jak chcesz). Kod wygląda tak: `TQ2M-HB7K-4ZXA`.
2. Znajomy: **+ Dodaj kontakt** → wpisuje Twój kod → **Dodaj**.
3. Ty: zakładka **Prośby** → **Przyjmij**.

Dla pewności, że po drugiej stronie jest ta osoba (a nie ktoś podstawiony), porównajcie
odcisk klucza: w rozmowie **Opcje ▾ → Porównaj odcisk klucza…** – przez telefon albo na żywo.
Gdy się zgadza: **Zgadza się**; kontakt dostanie znaczek **✔ zweryfikowany**.

## 5. Rozmowa

- Wiadomość: wpisz i **Enter** (albo **Wyślij**). Pod godziną widać stan: wysyłanie → wysłano
  → dostarczono.
- Pliki: przycisk **📎** albo przeciągnij pliki do okna. Pojawią się nad polem tekstowym
  (✕ usuwa plik z listy). Możesz dopisać tekst – wszystko wyjdzie razem jako jedna wiadomość po
  **Enter** albo **Wyślij**. Najwyżej 10 plików, razem do 20 MB. Zdjęcia pokazują się jako podgląd.
- Zapis odebranego pliku: kliknij jego nazwę w dymku → **Zapisz jako…**.
- **Zdjęcia, GIF-y i filmy** otwierają się po kliknięciu w oknie podglądu:
  - **← / →** (albo ‹ ›) – poprzednie i następne zdjęcie lub film z tej rozmowy,
  - zdjęcie: kółko myszy albo **+ / −** – powiększanie, **1:1** – oryginalny rozmiar,
    **Dopasuj** – całe zdjęcie; powiększone przesuwasz, przeciągając myszą,
  - film: **Spacja** – pauza, suwak – przewijanie, 🔊 – dźwięk,
  - ⛶ albo dwuklik – pełny ekran, **Esc** wychodzi, drugie **Esc** zamyka okno,
  - **Zapisz jako…** – zapis na dysk (albo prawy przycisk na pliku w dymku).
- **Filmy** (MP4, MOV, WebM…): w dymku widać pierwszą klatkę z ▶ i długość.
- **Dźwięki** (MP3, M4A, OGG, WAV, FLAC): odtwarzacz jest w samym dymku (▶/⏸ i suwak). Zapis:
  prawy przycisk → **Zapisz jako…**.
- **GIF-y** ruszają same. Gra zawsze tylko jedno nagranie – włączenie kolejnego zatrzymuje
  poprzednie.
- Zdjęcia, filmy, dźwięki i GIF-y od osób spoza kontaktów (prośby) są zwykłymi plikami –
  otworzą się dopiero po przyjęciu prośby.
- Kopiowanie: zaznacz myszą fragment wiadomości i **Ctrl+C**, albo prawy przycisk → **Kopiuj**
  / **Kopiuj całą wiadomość**.
- Nowe wiadomości przychodzą od razu, bez odświeżania.
- Bez internetu wiadomości czekają i wyślą się same, gdy połączenie wróci.
- Serwer usuwa paczki po odebraniu albo po 24 h – jeśli znajomy nie włączy programu przez dobę,
  wiadomość do niego nie dotrze.

## 6. Profil i wygląd

- **Mój profil** – nazwa i zdjęcie widoczne dla Twoich kontaktów.
- **Ustawienia → Wygląd** – jak w systemie, jasny albo ciemny.

## 7. Kopia zapasowa – zrób ją!

Bez kopii utrata dysku albo komputera = utrata konta (nikt, także serwer, nie ma Twoich kluczy).

- **Zapis:** **Ustawienia → Zapisz kopię zapasową…** → wymyśl **hasło kopii** (co najmniej
  12 znaków, inne niż hasło do programu) → **Wybierz miejsce i zapisz…**. Powstaje plik
  `necris-kopia-RRRR-MM-DD.snz`. Trzymaj go poza komputerem (pendrive, chmura).
- **Odtworzenie na nowym komputerze:** przy pierwszym uruchomieniu kliknij
  **Mam kopię zapasową** → wybierz plik → podaj hasło kopii → ustaw nowe hasło do programu →
  **Odtwórz konto**.
- **Używaj konta tylko na jednym komputerze naraz** – inaczej część wiadomości trafi na jeden
  komputer, a część na drugi.

## 8. Gdy coś nie działa

| Komunikat | Co zrobić |
|---|---|
| „Serwer w internecie musi mieć adres https://…” | popraw adres – zacznij od `https://` |
| „Nie można połączyć się z serwerem…” | sprawdź internet i adres serwera (**Ustawienia → Zmień serwer**) |
| „Serwer ma nieprawidłowy certyfikat HTTPS…” | adres wskazuje na zły serwer albo serwer nie ma jeszcze certyfikatu – zapytaj osobę, która go prowadzi ([09](09-serwer-vps.md), punkt 9) |
| „Brak połączenia z serwerem – wiadomości wyślą się, gdy wróci.” | nic – program połączy się sam |
| zapomniane hasło do programu | nie da się go odzyskać; jeśli masz kopię zapasową, usuń `%APPDATA%\Necris\client.db` i odtwórz konto z kopii |
