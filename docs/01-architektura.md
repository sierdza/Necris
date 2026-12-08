# 01 – Architektura

## Idea w trzech zdaniach

Necris (do etapu 9 nazywany po prostu „Komunikator”) składa się z **klienta** (aplikacja na Windows) i **serwera pośredniczącego**.
Klient szyfruje każdą wiadomość na komputerze nadawcy tak, że odczytać ją może tylko adresat;
serwer jedynie przechowuje zaszyfrowane paczki do odbioru (najwyżej 24 h) i nie zna ich treści.
Użytkownik nie ma konta – jego tożsamością jest para kluczy, a ID to klucz publiczny.

## Składniki

```mermaid
flowchart LR
    subgraph KA["Komputer Ali"]
        GA["Okna (client/gui)"] --> MA["Logika (client/core/messenger.py)"]
        MA --> SA[("Zaszyfrowana baza<br/>client/core/storage.py")]
        MA --> AA["Klient HTTP<br/>client/core/api.py"]
    end
    subgraph S["Serwer (server/)"]
        API["Endpointy FastAPI<br/>app.py"] --> DB[("SQLite: paczki, kody<br/>store.py")]
        API --> LIM["Limity, anty-powtórki<br/>limits.py"]
    end
    subgraph KB["Komputer Bartka"]
        AB["Klient HTTP"] --> MB["Logika"]
        MB --> SB[("Zaszyfrowana baza")]
    end
    AA -- "HTTPS, podpisane zapytania,<br/>zaszyfrowane paczki" --> API
    AB -- "HTTPS" --> API
    C["common/: tożsamość, kryptografia,<br/>protokół, format wiadomości"] -.używają.-> MA
    C -.-> API
    C -.-> MB
```

**Zasady podziału** (pilnowane automatycznie testem `tests/test_structure.py`):
- `common/` nie zależy ani od klienta, ani od serwera – to wspólny „język” obu stron.
- `client/core/` (logika) nie importuje okien (`client/gui/`) ani PySide6. Dzięki temu całą logikę
  da się przetestować bez interfejsu, a okna są tylko cienką warstwą nad nią.

## Przepływ wiadomości

```mermaid
sequenceDiagram
    participant A as Klient Ali
    participant S as Serwer
    participant B as Klient Bartka
    A->>A: zapis w bazie (stan: „wysyłanie”)
    A->>A: szyfrowanie: Box(klucz Ali, klucz Bartka)
    A->>S: POST /packets?to=ID_Bartka (podpisane)
    S-->>A: 201 – stan „wysłano”
    Note over S: przechowuje najwyżej 24 h
    B->>S: GET /packets (podpisane) – lista
    B->>S: GET /packets/{id} – pobranie
    B->>B: odszyfrowanie, zapis w bazie
    B->>S: DELETE /packets/{id} – potwierdzenie odbioru
    Note over S: paczka usunięta natychmiast
    B->>S: POST /packets?to=ID_Ali (zaszyfrowane „dostarczono”)
    A->>S: synchronizacja
    S-->>A: potwierdzenie
    A->>A: stan „dostarczono”
```

Szczegóły kroków: [03 – Protokół](03-protokol.md).

## Gdzie co jest – najważniejsze funkcje

| Co się dzieje | Gdzie w kodzie |
|---|---|
| Utworzenie tożsamości przy pierwszym uruchomieniu | `common/identity.py` → `Identity.generate()` |
| Zamiana klucza na ID i z powrotem (z sumą kontrolną) | `common/identity.py` → `key_to_id()`, `id_to_key()` |
| Szyfrowanie / odszyfrowanie paczki | `common/crypto.py` → `encrypt()`, `decrypt()` |
| Podpisanie zapytania do serwera | `common/protocol.py` → `sign_request()` |
| Sprawdzenie podpisu na serwerze | `common/protocol.py` → `verify_request()`, `server/app.py` → `authenticate()` |
| Przyjęcie paczki przez serwer (limity, rozmiar) | `server/app.py` → `send_packet()` |
| Usuwanie po 24 h | `server/store.py` → `PacketStore.purge_expired()` + filtr w każdym zapytaniu |
| Krótki kod i jego sprawdzenie po stronie klienta | `common/shortcode.py` → `short_code()`, `code_matches()`; `client/core/messenger.py` → `_resolve()` |
| Hasło → klucz bazy lokalnej | `client/core/storage.py` → `LocalStore._derive_keys()` |
| Wysłanie wiadomości | `client/core/messenger.py` → `send_text()`, `_deliver()` |
| Odbiór, prośby, blokady, potwierdzenia | `client/core/messenger.py` → `sync()`, `_process()`, `_handle()` |
| Utworzenie konta / odblokowanie hasłem | `client/core/session.py` → `create_account()`, `unlock_account()` |
| Gdzie leży baza na dysku (`%APPDATA%\Necris`) | `client/core/config.py` → `data_dir()`, `db_path()`, `prepare_db_path()` (przeniesienie folderu „Komunikator”) |
| Okno startowe (pierwsze uruchomienie / hasło) | `client/gui/start_window.py` → `StartWindow` |
| Okno główne, synchronizacja (po sygnale kanału WebSocket, zapasowo co 30 s) | `client/gui/main_window.py` → `MainWindow`, `sync_now()` |
| Praca sieciowa w tle (okno się nie zawiesza) | `client/gui/worker.py` → `MessengerWorker` |
| Okna dialogowe: dodaj kontakt, ustawienia, odcisk, nazwa | `client/gui/dialogs.py` |
| Wszystkie teksty interfejsu, błędy po polsku | `client/gui/texts.py` → `error_text()` |
| Uruchomienie aplikacji (`python -m client`) | `client/gui/app.py` → `run()` |
| Mój krótki kod, jego ważność i automatyczne odnawianie | `client/core/messenger.py` → `my_code`, `share_code()`, `code_active_until()`, `_renew_code_if_needed()` |
| Licznik nieprzeczytanych | `client/core/messenger.py` → `_handle()` (zwiększa), `mark_read()` (zeruje) |
| Ikona aplikacji, wersja z czerwoną kropką | `client/gui/icons.py` → `app_icon()`; `client/gui/main_window.py` → `_show_unread_total()` |
| Format pliku i profilu, sprawdzanie nazwy pliku i awatara | `common/messages.py` → `FileMessage`, `ProfileMessage`, `is_valid_file_name()`, `is_valid_avatar()` |
| Wysłanie pliku, odczyt odebranego pliku | `client/core/messenger.py` → `send_file()`, `attachment()` |
| Mój profil i rozsyłanie go kontaktom | `client/core/messenger.py` → `set_profile()`, `_share_profile()` |
| Odbiór profilu (odrzucenie obcych i starszych wersji) | `client/core/messenger.py` → `_apply_profile()` |
| Pliki i awatary w zaszyfrowanej bazie | `client/core/storage.py` → `add_message(…, attachment)`, `get_attachment()`, `set_avatar()`, `get_avatar()` |
| Bezpieczne odczytywanie obrazków, przygotowanie awatara | `client/gui/images.py` → `read_image()`, `read_avatar()`, `make_avatar()` |
| Przycisk 📎, przeciąganie, „Zapisz jako…”, podgląd | `client/gui/main_window.py` → `choose_file()`, `dropEvent()`, `save_attachment()`, `_preview()` |
| Okno „Mój profil” | `client/gui/dialogs.py` → `ProfileDialog` |
| Dymki wiadomości (moje po prawej, cudze po lewej) | `client/gui/conversation.py` → `ConversationView`, `Bubble` |
| Jasny i ciemny wygląd | `client/gui/theme.py` → `apply_theme()`; wybór: `Messenger.set_theme()`, Ustawienia |
| Zapis kopii zapasowej do pliku `.snz` | `client/core/backup.py` → `export_backup()`; z okna: `Messenger.save_backup()`, `BackupDialog` |
| Odtworzenie konta z kopii | `client/core/backup.py` → `restore_backup()`; `client/core/session.py` → `restore_account()`; okno `RestoreDialog` |
| Zasada `https://` (i `http://` tylko lokalnie) | `client/core/config.py` → `server_url_problem()`, `is_local_host()` |
| Rozpoznanie złego certyfikatu | `client/core/api.py` → `UntrustedCertificate`, `_is_certificate_error()` |
| Test samoczynny spakowanego programu | `client/gui/self_test.py` → `run_self_test()`; start: `client/__main__.py` → `main()` |
| Budowa `Necris.exe` / `Necris.app` i ikon `.ico` / `.icns` | `tools/build_exe.py` → `pyinstaller_arguments()`, `ico_bytes()`, `icns_bytes()` |
| Rozpoznanie filmu i dźwięku po treści | `client/core/media.py` → `media_kind()`, `format_duration()`; GIF: `client/gui/images.py` → `is_animated()` |
| Klatka i długość w tle, dźwięk w dymku, jedno nagranie naraz | `client/gui/media.py` → `MediaProbe`, `AudioBar`, `play_exclusively()` |
| Okno podglądu zdjęć, GIF-ów i filmów (etap 11) | `client/gui/media_viewer.py` → `MediaViewerWindow`, `PictureView`; z okna głównego: `open_attachment()`, `open_media()`, `_viewer_items()` |
| Serwer na VPS (Docker + Caddy) | `Dockerfile`, `deploy/docker-compose.yml`, `deploy/Caddyfile` |

## Technologie i powód wyboru

| Technologia | Rola | Dlaczego |
|---|---|---|
| Python 3.12 | cały projekt | jeden język po obu stronach, wspólny kod `common/`, popularny na studiach |
| PyNaCl (libsodium) | kryptografia | audytowana biblioteka o API trudnym do błędnego użycia; nie piszemy własnej kryptografii |
| FastAPI + Uvicorn | serwer HTTP | prosty, popularny, sam generuje dokumentację API (`/docs`) |
| SQLite | bazy serwera i klienta | jeden plik, zero instalacji, wbudowany w Pythona |
| httpx | połączenia klienta | nowoczesny klient HTTP, używany też przez narzędzie testowe FastAPI |
| PySide6 (Qt) | okna | gotowe kontrolki, wygląd natywnej aplikacji Windows |
| Docker + docker compose | uruchomienie serwera na VPS | ten sam obraz w testach CI i na serwerze; instalacja jednym poleceniem |
| Caddy | HTTPS przed serwerem | sam pobiera i odnawia certyfikat Let's Encrypt; konfiguracja w kilku linijkach |
| PyInstaller | `Necris.exe` | najpopularniejsze narzędzie do pakowania Pythona w jeden plik dla Windows |
| pytest, pytest-qt, ruff, pre-commit | jakość | testy, testy okien, linter, automatyczna bramka przed każdym commitem |

Uzasadnienia poszczególnych wyborów i alternatywy: [06 – Decyzje](06-decyzje.md).

## Okna (etap 5)

Aplikacja ma **jedno okno główne z panelem bocznym** (D-35):

```
┌──────────────────┬──────────────────────────────────────────────┐
│ + Dodaj kontakt  │ Bartek            niezweryfikowany  Opcje ▾ │
│ [Rozmowy|Prośby] │ ┌──────────────────────────────────────────┐ │
│  Bartek          │ │ Ty · 15.01 08:01 · dostarczono ✓✓        │ │
│  Kasia ✔         │ │ Cześć!                                   │ │
│                  │ └──────────────────────────────────────────┘ │
│ Mój profil|Ustaw.│ [📎][Napisz wiadomość…          ] [Wyślij]   │
├──────────────────┴──────────────────────────────────────────────┤
│ pasek stanu: brak połączenia / błędy                            │
└─────────────────────────────────────────────────────────────────┘
```

1. **Okno startowe** (`StartWindow`). Przy pierwszym uruchomieniu pyta o adres serwera i hasło
   (min. 8 znaków, powtórzone). Przy kolejnych pyta tylko o hasło (D-38).
2. **Okno główne** (`MainWindow`). Lista rozmów i zakładka „Prośby (n)” po lewej. Po prawej
   otwarta rozmowa. Dla prośby zamiast pola wiadomości są przyciski „Przyjmij” i „Odrzuć i zablokuj”.
   Menu „Opcje” zawiera: zmianę nazwy, porównanie odcisku, usunięcie rozmowy i blokadę.
3. **Ustawienia** (`SettingsDialog`) pokazują:
   - **krótki kod** z przyciskiem „Kopiuj” (pełne ID nie jest nigdzie pokazywane, D-49),
   - stan kodu („działa do…” / „wyłączony”), przycisk „Włącz kod na 24 h” i przełącznik
     „Odnawiaj kod automatycznie” (D-50),
   - odcisk klucza,
   - adres serwera (można go zmienić),
   - listę zablokowanych z przyciskiem „Odblokuj”.

**Rozmiary okien (D-62, D-63).** Okno główne i Ustawienia można dowolnie powiększać. Pozostałe
okna (start, dodanie kontaktu, zmiana nazwy, odcisk klucza, profil) to małe formularze: mają stały
rozmiar dopasowany do zawartości (`fix_size_to_content()` w `client/gui/widgets.py`).

**Wątki (D-39).** Zapytania do serwera mogą trwać nawet kilkadziesiąt sekund (brak sieci).
Gdyby szły w wątku okna, okno by się „zawieszało”. Dlatego:
- każda operacja sieciowa idzie do jednego **wątku roboczego** (`MessengerWorker`), po kolei,
- wynik wraca sygnałem Qt, a okno odświeża listy z lokalnej bazy,
- odczyt z bazy (listy kontaktów i wiadomości) odbywa się bezpośrednio w wątku okna. Baza jest
  chroniona blokadą (`threading.Lock` w `LocalStore`).

```mermaid
sequenceDiagram
    participant O as Okno (wątek główny)
    participant W as Wątek roboczy
    participant S as Serwer
    O->>W: submit("send_post", ID, tekst, pliki)
    W->>S: POST /packets (podpisane)
    S-->>W: 201
    W-->>O: sygnał done("send_post", wiadomość)
    O->>O: refresh() – odczyt z lokalnej bazy
    Note over O: sygnał „new” z kanału WebSocket (albo co 30 s): submit("sync"),<br/>chyba że poprzednia synchronizacja jeszcze trwa
```

**Nowe wiadomości (D-45, D-46).** Każdy kontakt ma w zaszyfrowanej bazie licznik
nieprzeczytanych. Rośnie, gdy przychodzi nowa wiadomość, i zeruje się, gdy rozmowa jest otwarta,
**a okno jest aktywne**. Rozmowa otwarta w oknie schowanym za innym programem dalej się liczy.
Suma liczników trafia do tytułu okna („(3) Necris”) i zmienia ikonę na wersję z czerwoną
kropką, którą widać też na pasku zadań. Licznik nie wychodzi poza komputer, więc nadawca nie
dowiaduje się, czy wiadomość przeczytano (D-12).

**Błędy (D-40).** Błędy nie wyskakują w osobnych okienkach. Okno dodawania kontaktu pokazuje je
w sobie, a pozostałe pokazuje pasek stanu na dole. Komunikaty są po polsku i wynikają z typu
wyjątku (`error_text()`). Nieoczekiwany błąd daje ogólny komunikat bez szczegółów technicznych.

## Pliki, profil i awatar (etap 6)

**Pliki.** Plik do 5 MB wysyła się przyciskiem 📎 albo przeciągając go do okna (D-52; od etapu 9
kilka plików i tekst w jednej wiadomości, razem do 20 MB – D-99, D-100). Klient
zapisuje go w zaszyfrowanej bazie (osobna tabela `attachments`, ten sam klucz co historia) i wysyła
w zwykłej zaszyfrowanej paczce razem z nazwą i typem. Odebrany plik też zostaje w bazie; na dysk
trafia dopiero, gdy użytkownik wybierze „Zapisz jako…” albo kliknie go dwa razy (D-51). Dzięki temu
nic nie leży niezaszyfrowane w folderze „Pobrane” bez wiedzy użytkownika.

**Podgląd obrazków (D-53, D-61).** Obrazek od przyjętego kontaktu dostaje miniaturę 200 px,
rysowaną w dymku pod autorem i godziną, tak jak treść wiadomości tekstowej. Obrazków
z próśb aplikacja nie otwiera wcale – to od nieznajomego mógłby przyjść plik celowo zepsuty, żeby
zaatakować bibliotekę dekodującą. Przed dekodowaniem `read_image()` czyta z nagłówka format
i wymiary i odrzuca obrazki większe niż 40 mln pikseli („bomba dekompresyjna”); Qt ma dodatkowo
limit pamięci 256 MB.

**Profil.** W oknie „Mój profil” (stały rozmiar, D-62) ustawia się nazwę (do 64 znaków) i zdjęcie. Zdjęcie jest
przycinane do kwadratu, zmniejszane do 256×256 i zapisywane jako JPEG do 100 KB (`make_avatar()`).
Profil idzie tylko do przyjętych kontaktów, które **już znają nasze ID**, czyli po pierwszej
wymianie wiadomości (D-54). Każda zmiana podnosi numer wersji; synchronizacja dosyła ją tym, którzy
jej jeszcze nie mają.

```mermaid
sequenceDiagram
    participant A as Ala
    participant S as Serwer
    participant B as Bartek
    A->>S: wiadomość (Ala dodała Bartka)
    A->>S: profil Ali (Bartek zna już jej ID)
    S->>B: wiadomość → prośba
    S->>B: profil → nazwa i zdjęcie przy prośbie, z dopiskiem „niesprawdzone”
    Note over B: Bartek nie wysyła swojego profilu, dopóki nie przyjmie prośby
```

**Odbiór profilu.** Profil od nieznanego ID jest odrzucany – sam profil nie otwiera prośby, więc
obcy nie może wcisnąć nikomu nazwy i zdjęcia (D-55). Profil starszy niż już zapisany jest pomijany
(paczki mogą przyjść w innej kolejności). Profil nie zwiększa licznika nieprzeczytanych i nie ma
potwierdzenia „dostarczono”. Nazwa, którą sami nadaliśmy kontaktowi, ma pierwszeństwo przed nazwą
z profilu, a ta przed kodem (D-56).

**Prośba z profilem (D-57).** W zakładce „Prośby” widać nazwę i zdjęcie, które podał nadawca, oraz
dopisek: „Tę nazwę i zdjęcie podał nadawca – nie są sprawdzone” i jego kod. Każdy może napisać,
że jest „Bank PKO”; prawdziwą tożsamość potwierdza tylko kod lub odcisk klucza.

**Awatary (D-58).** Awatar od innej osoby musi być PNG albo JPEG, najwyżej 100 KB (sprawdza
dekoder wiadomości) i 256×256 px (sprawdza `read_avatar()` przed pokazaniem). Inaczej widać
kolorowe kółko z pierwszą literą nazwy.

## Wygląd: dymki i tryb ciemny (etap 6)

**Dymki (D-64).** Moje wiadomości są po prawej w niebieskim dymku, cudze po lewej w szarym.
Od etapu 9 każdy dymek to osobny element okna (`Bubble` w `client/gui/conversation.py`), a nie
obrazek rysowany na liście – szczegóły niżej, w części o etapie 9.
W dymku jest najpierw mała linia „godzina · stan”, pod nią treść (bez autora – rozmowy są 1:1,
a strona dymku mówi, kto pisze; D-68), a na końcu ewentualny
podgląd zdjęcia. Dymek zajmuje najwyżej 72% szerokości; długi tekst – nawet jedno bardzo długie
„słowo” – zawija się w środku.

**Tryb ciemny (D-65–D-67).** W Ustawieniach „Wygląd”: jak w systemie (domyślnie), jasny albo
ciemny. Zmiana działa od razu, bez ponownego uruchamiania. Wszystkie okna używają stylu Qt
„Fusion” z naszą paletą kolorów, więc wyglądają tak samo na każdym Windowsie i w testach zrzutów.
Wybór jest zapisany w zaszyfrowanej bazie, dlatego okno startowe – zanim poznamy hasło – wygląda
tak jak system.

## Kopia zapasowa (etap 7)

**Po co.** Konto istnieje tylko na jednym komputerze. Bez kopii jego utrata oznacza utratę ID,
kontaktów i historii. Kopia to jeden plik `.snz` z **całym** kontem (D-69): ID i klucze, kontakty
(z nazwą własną, sprawdzeniem i blokadami), mój profil i awatar, adres serwera, ustawienia, cała
historia, przesłane pliki i awatary kontaktów. Hasła bazy w kopii nie ma.

**Zapis (Ustawienia → „Zapisz kopię zapasową…”).** Okno `BackupDialog` prosi o osobne hasło
kopii, co najmniej 12 znaków, wpisane dwa razy (D-70). Pokazuje ostrzeżenie: „Używaj konta tylko
na jednym komputerze naraz…” (D-72). Dopiero potem pyta, gdzie zapisać plik (domyślnie
`necris-kopia-RRRR-MM-DD.snz` w Dokumentach, D-79). Zapis idzie w wątku roboczym, tak jak
operacje sieciowe, więc okno się nie zawiesza. Plik powstaje najpierw jako `….snz.part` i dostaje
właściwą nazwę dopiero na końcu, więc przerwany zapis nie zostawia niby-kopii (D-77).

**Odtworzenie (ekran startowy → „Mam kopię zapasową”).** Link jest widoczny tylko przy pierwszym
uruchomieniu, zamiast zakładania nowego konta (D-71). Okno `RestoreDialog` prosi o plik, hasło kopii
i **nowe hasło do aplikacji na tym komputerze** (D-74). Baza powstaje od nowa: nowa sól, nowe klucze
szyfrowania i indeksów. Odtwarzanie trwa kilka sekund (koszt klucza kopii), dlatego działa w osobnym
wątku, a okno pokazuje „Odtwarzam konto…” (D-78). Baza jest budowana pod tymczasową nazwą
i dostaje właściwą dopiero po sprawdzeniu całej kopii, więc uszkodzona kopia nie zostawia
połowy konta, a istniejące konto nigdy nie zostaje nadpisane (D-77).

```mermaid
sequenceDiagram
    participant U as Użytkownik
    participant O as Okno odtwarzania
    participant K as backup.py
    participant B as Nowa baza (plik tymczasowy)
    U->>O: plik .snz, hasło kopii, nowe hasło
    O->>K: restore_account() w osobnym wątku
    K->>K: Argon2id (1 GB, ok. 3 s) → klucz kopii
    loop każdy kawałek pliku
        K->>K: odszyfruj i sprawdź (secretstream)
        K->>B: zapisz rekord (nowe klucze bazy)
    end
    K->>K: ostatni kawałek = znacznik końca + liczniki
    K->>B: zmiana nazwy na właściwą
    O->>U: okno główne – rozmowy jak na starym komputerze
```

Format pliku opisuje [02 – Kryptografia](02-kryptografia.md#8-kopia-zapasowa), a rekordy
[03 – Protokół](03-protokol.md#plik-kopii-zapasowej-snz).

## Wdrożenie: serwer na VPS i Necris.exe (etap 8)

**Serwer w internecie.** Serwer komunikatora i Caddy działają w dwóch kontenerach Docker na
wynajętym VPS z własną domeną (D-85). Caddy jest jedynym programem widocznym z internetu
(porty 80 i 443, D-83): sam zdobywa i odnawia darmowy certyfikat Let's Encrypt, odbiera
połączenia HTTPS i przekazuje je do serwera w wewnętrznej sieci Dockera. Caddy nie prowadzi
logu zapytań, a jego własne komunikaty przechodzą przez filtr usuwający adresy klientów
(D-82). Serwer w kontenerze działa jako zwykły użytkownik, a czekające paczki leżą w osobnym
wolumenie, więc aktualizacja obrazu ich nie kasuje (D-84).

```mermaid
flowchart LR
    A["Necris.exe<br/>(Ala)"] -- "HTTPS" --> C
    B["Necris.exe<br/>(Bartek)"] -- "HTTPS" --> C
    subgraph VPS["VPS (docker compose)"]
        C["Caddy :443<br/>certyfikat Let's Encrypt<br/>bez logu IP"] -- "HTTP, sieć wewnętrzna" --> S["server :8000<br/>zwykły użytkownik"]
        S --- D[("wolumen /data")]
    end
```

| Plik | Rola |
|---|---|
| `Dockerfile` | obraz serwera: `python:3.12-slim`, tylko `common/` i `server/`, użytkownik `komunikator` |
| `deploy/docker-compose.yml` | dwie usługi (serwer, Caddy), otwarte tylko porty 80 i 443, domena z pliku `.env` |
| `deploy/Caddyfile` | HTTPS dla domeny, przekazanie do serwera, filtr komunikatów bez adresów IP |

Instrukcja krok po kroku: [09 – Serwer na VPS](09-serwer-vps.md).

**Adres serwera w aplikacji.** `client/core/config.py` (`server_url_problem`) dopuszcza `https://`
zawsze, a `http://` tylko dla tego komputera i sieci domowej (D-81). Certyfikat sprawdza httpx
na podstawie listy zaufanych wystawców (certifi). Gdy certyfikat jest zły,
`client/core/api.py` zgłasza osobny błąd `UntrustedCertificate`, a okno pokazuje komunikat
o nieprawidłowym certyfikacie zamiast ogólnego „brak połączenia” (D-88).

**Necris.exe.** `tools/build_exe.py` pakuje aplikację PyInstallerem w jeden plik bez okna
konsoli (D-86). Ikonę `.ico` rysuje ten sam kod co ikonę okna (D-90). Plik buduje GitHub Actions
na Windows. Zaraz potem uruchamia go z opcją `--self-test` (`client/gui/self_test.py`): spakowany
program zakłada próbne konto w folderze tymczasowym, szyfruje, robi i odtwarza kopię, dekoduje
obrazki, sprawdza czcionki i certyfikaty i rysuje okna bez ekranu, a wynik zapisuje do pliku
(D-87). Dopiero gdy wszystko przejdzie, plik trafia do artefaktu `necris-exe`. Instrukcja
dla użytkownika: [10 – Instrukcja użytkownika](10-instrukcja-uzytkownika.md).

**Necris.app (macOS).** Ten sam skrypt na macOS buduje paczkę `Necris.app` (folder zamiast
jednego pliku, bo tak wygląda program na Macu) z ikoną `.icns` rysowaną tym samym kodem.
CI buduje ją na `macos-latest` (procesory Apple M), uruchamia ten sam test samoczynny i pakuje do
`Necris-macOS.zip`. Program nie ma podpisu Apple, więc przy pierwszym uruchomieniu macOS pyta
o zgodę (D-116). Dane konta leżą w `~/Library/Application Support/Necris`.

## Necris: kanał WebSocket, nowy widok rozmowy, kilka plików (etap 9)

Etap 9 odpowiada na 7 uwag autora po pierwszym używaniu aplikacji: nowa nazwa i logo, płynne
przewijanie, wyraźne pliki, kopiowanie tekstu, ucinane długie wiadomości, kilka plików naraz
i wiadomości „od razu” zamiast co kilka sekund.

**Kanał WebSocket (D-94–D-97).** Serwer ma dodatkowy adres `GET /ws`. Klient otwiera go
podpisanym zapytaniem i trzyma otwarty w osobnym wątku (`client/core/push.py` → `PushListener`).
Gdy dla tego ID przyjdzie paczka, serwer (`server/app.py` → `PushHub`) wysyła jedno słowo:
`new`. Nic więcej – ani nadawcy, ani rozmiaru. Okno (`client/gui/main_window.py`) zamienia ten
sygnał na zwykłą synchronizację, więc reszta działa jak dotąd: pobranie, odszyfrowanie,
potwierdzenie. Gdy połączenie padnie, klient łączy się ponownie (1 s, 2 s, 4 s… do 30 s),
a po każdym połączeniu nadrabia jedną synchronizacją. Na wszelki wypadek okno synchronizuje się
też co 30 s.

```mermaid
sequenceDiagram
    participant A as Ala
    participant S as Serwer
    participant B as Bartek (PushListener)
    B->>S: GET /ws (podpisane)
    S-->>B: 101 – kanał otwarty
    A->>S: POST /packets?to=Bartek
    S-->>B: „new”
    B->>S: GET /packets, GET /packets/{id}, DELETE (jak dotąd)
```

uvicorn zapisuje każde połączenie WebSocket z adresem klienta. Filtr w `server/logs.py` usuwa
takie linie i zaciera każdy adres IP, który zostałby w innej linii (D-97), więc zasada „serwer
nie loguje adresów IP” dalej obowiązuje.

**Widok rozmowy (D-98).** `client/gui/conversation.py` buduje rozmowę z prawdziwych elementów
okna. Każdy dymek (`Bubble`) ma linię „godzina · stan”, tekst (`MessageText` – pole tylko do
odczytu, w którym można zaznaczyć dowolny fragment; menu „Kopiuj”, „Kopiuj całą wiadomość”,
„Zaznacz wszystko”) i pod spodem przyciski plików (`FileButton` – podświetlenie i „rączka” po
najechaniu, podgląd zdjęcia na przycisku). Kółko myszy przesuwa widok o kilka linii, także nad
tekstem dymku. Wiadomość ma zawsze pełną wysokość, więc nic nie jest ucinane. Przy długiej
rozmowie powstaje tylko ostatnie 100 dymków; starsze dochodzą przy przewinięciu do góry, a widok
zostaje w tym samym miejscu. Synchronizacja aktualizuje dymki na miejscu (np. stan „dostarczono”),
więc zaznaczenie nie znika.

**Kilka plików w jednej wiadomości (D-99–D-101).** Wybrane lub przeciągnięte pliki czekają nad
polem tekstowym (`client/gui/staged.py` → `StagedFilesBar`: nazwa, rozmiar, ✕). Enter albo
„Wyślij” wysyła tekst i pliki razem jako jedną wiadomość nowego rodzaju `post` (do 10 plików,
razem 20 MB; `common/messages.py`). Baza klienta trzyma pliki w nowej tabeli `message_files`
(wiadomość, pozycja, treść), a wiadomości z dawnych wersji (jeden plik w tabeli `attachments`)
dalej się otwierają (`client/core/storage.py`). Kopia zapasowa ma wersję 2 i czyta też kopie
w wersji 1 (`client/core/backup.py`). Skrzynka na serwerze mieści 100 MB czekających paczek.

**Nazwa i logo (D-92, D-93).** Tytuł okna, `Necris.exe` i artefakt `necris-exe`. Ikonę rysuje
`client/gui/icons.py`: stalowe „rogate” N w złotym pierścieniu z poświatą; wersja z czerwoną
kropką dalej pokazuje nieprzeczytane. Dane leżą w `%APPDATA%\Necris`; folder z czasów nazwy
„Komunikator” jest przy pierwszym starcie przemianowywany (`client/core/config.py` →
`prepare_db_path()`).

Starsze wersje aplikacji nie rozumieją wiadomości `post`, dlatego po tym etapie wszyscy
muszą pobrać nowy `Necris.exe`, a serwer trzeba zaktualizować ([09 – Serwer na VPS](09-serwer-vps.md)).

## Filmy, dźwięki i animowane GIF-y (etap 10)

Prośba autora: filmy, dźwięki i GIF-y mają się otwierać w aplikacji, a nie tylko jako zwykły
załącznik. Nie zmienia się protokół ani baza – rodzaj pliku klient rozpoznaje sam, przy
wyświetlaniu.

**Rozpoznanie po treści (D-103).** `client/core/media.py` → `media_kind()` patrzy na pierwsze
bajty pliku, nie na nazwę: MP4/MOV/M4V (`ftyp` ze znaną marką) i WebM/MKV to film; MP3, AAC,
M4A, OGG, WAV i FLAC to dźwięk. Nieznana marka `ftyp` albo śmieci udające ramkę MP3 zostają
zwykłym plikiem. GIF z więcej niż jedną klatką rozpoznaje `client/gui/images.py` →
`is_animated()`.

**Sonda (D-106).** Pierwszą klatkę i długość liczy w tle `MediaProbe` (`client/gui/media.py`):
po jednym pliku naraz, z limitem 10 s, każdy plik w nowym odtwarzaczu Qt. Plik, którego FFmpeg
nie odczyta, zostaje zwykłym przyciskiem do zapisu, bez komunikatu o błędzie. Wyniki leżą tylko
w pamięci okna.

**Co widać w dymku (`client/gui/conversation.py`):**
- film – pierwsza klatka z dużym ▶ i długością, pod spodem nazwa; kliknięcie otwiera okno
  odtwarzacza (D-104),
- dźwięk – pasek `AudioBar`: ▶/⏸, suwak, „0:12 / 3:45”; prawy przycisk → „Zapisz jako…” (D-105),
- GIF – `AnimatedFileButton` gra sam w pętli, ale tylko gdy jest widoczny w rozmowie i okno nie
  jest zminimalizowane (D-107).

**Okno odtwarzacza (od etapu 11 część okna podglądu, `client/gui/media_viewer.py`).** Obraz,
▶/⏸ (też Spacja), suwak czasu, czas, głośność z wyciszeniem, pełny ekran (przycisk, dwuklik na
obrazie, Esc wychodzi) i „Zapisz jako…”. Okno da się rozciągać (to nie formularz). Kolejny film
zastępuje poprzedni – w nowym odtwarzaczu, bo Qt zawiesza się przy zmianie źródła w trakcie
wczytywania (D-106).

**Prywatność (D-108, D-109).** Odtwarzanie idzie prosto z pamięci (`QBuffer` z odszyfrowaną
treścią), bez plików tymczasowych. Pliki od nieznajomych (prośby) nie trafiają do dekodera –
to zwykłe pliki do zapisania, tak jak zdjęcia (D-53). Gra najwyżej jedno nagranie naraz:
włączenie dźwięku albo filmu zatrzymuje poprzednie (`play_exclusively()`).

**Program .exe (D-110).** Qt Multimedia z dekoderem FFmpeg jest już w PySide6, więc nie doszła
nowa biblioteka. Test samoczynny `Necris.exe --self-test` ma dwa nowe punkty: `video` (pierwsza
klatka i długość wbudowanego klipu MP4) i `sound` (długość wbudowanego MP3). Małe klipy leżą
w `client/gui/media_samples.py`, bo muszą być w samym `.exe`.

## Okno podglądu zdjęć, GIF-ów i filmów (etap 11)

Prośba autora: zdjęcia i GIF-y mają się po kliknięciu otwierać w aplikacji, jak filmy, a nie od
razu zapisywać na dysk. Okno odtwarzacza z etapu 10 stało się jednym wspólnym oknem podglądu
`MediaViewerWindow` (`client/gui/media_viewer.py`, D-111).

```mermaid
flowchart LR
    K["klik w dymku"] --> R{"rodzaj pliku"}
    R -->|zdjęcie, GIF, film<br/>od kontaktu| P["okno podglądu"]
    R -->|dźwięk| D["gra w dymku"]
    R -->|zwykły plik<br/>albo cokolwiek z prośby| Z["Zapisz jako…"]
    P -->|"← / →"| P
```

- **Zdjęcie** (`PictureView`, `QGraphicsView`): dopasowane do okna, małe nie są powiększane;
  kółko myszy i +/− zmieniają powiększenie, „1:1” pokazuje oryginalny rozmiar, „Dopasuj” wraca,
  przeciąganie myszą przesuwa powiększony obraz (D-112). Pełne zdjęcie dekoduje ten sam
  bezpieczny czytnik co podgląd (`read_image()`: format i liczba pikseli sprawdzane przed
  dekodowaniem), z pamięci (D-114).
- **GIF**: `QMovie` z pamięci, gra w pętli; kolejne klatki zachowują powiększenie.
- **Film**: jak w etapie 10 (nowy odtwarzacz dla każdego filmu, D-106).
- **Strzałki** ← / → i przyciski ‹ › przechodzą po zdjęciach, GIF-ach i filmach tej rozmowy, od
  najstarszych, z licznikiem „3 / 12”; bez zawijania; dźwięki i zwykłe pliki są pomijane.
  Listę buduje okno główne (`_viewer_items()`), a nowe pliki z synchronizacji do niej dochodzą
  (D-113).
- **Klawisze należą do okna** (przyciski i suwaki nie biorą fokusu), więc Spacja nie „kliknie”
  ostatnio użytego przycisku. Esc wychodzi z pełnego ekranu, a drugie Esc zamyka okno (D-115).
- Pliki od nieznajomych dalej nie są dekodowane: kliknięcie zapisuje plik, a `open_media()`
  niczego nie otwiera (D-53, D-109).
