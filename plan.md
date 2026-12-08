# Plan

**Status:** zaakceptowany (2026-12-02); etap 9 (sekcja 4b) zaakceptowany 2026-12-07; etap 10 (sekcja 4c) zaakceptowany 2026-12-07; etap 11 (sekcja 4d) zaakceptowany 2026-12-08.

Projekt jest pracą inżynierską, więc wybieramy proste, popularne narzędzia. Interfejs i kryptografia pochodzą z gotowych bibliotek. Nie piszemy własnych algorytmów szyfrujących.

## 1. Technologie

| Część | Wybór | Po co |
|---|---|---|
| Język | Python 3.12 | klient i serwer w jednym języku, wspólny kod |
| Interfejs klienta | PySide6 (Qt) | gotowe okna, listy, wybór pliku, obrazki |
| Serwer | FastAPI + Uvicorn | proste API przez HTTPS, automatyczna dokumentacja API |
| Baza serwera | SQLite | jeden plik, nic nie trzeba instalować |
| Baza klienta | SQLite (wrażliwe pola zaszyfrowane) | historia, kontakty, ustawienia |
| Szyfrowanie | PyNaCl (libsodium) | sprawdzona biblioteka, trudno użyć jej źle |
| Połączenia klienta | httpx | zapytania HTTPS do serwera |
| Testy | pytest | testy automatyczne |
| Testy okien | pytest-qt | test „klika” w prawdziwe okna aplikacji, sprawdza różne rozmiary okna |
| Linter i formatowanie | ruff | jednolity styl, wyłapywanie błędów |
| Bramka przed commitem | pre-commit | automatycznie uruchamia linter i testy przed każdym zapisem w gicie |
| Paczka dla Windows | PyInstaller | jeden plik `.exe` |
| Uruchamianie serwera | Docker (opcjonalnie) | łatwe postawienie własnego serwera |

## 2. Jak to działa (w skrócie)

**Tożsamość**
- Przy pierwszym uruchomieniu klient tworzy parę kluczy Ed25519, które służą do podpisu.
- **ID użytkownika = klucz publiczny** zapisany jako czytelny tekst. Z tego samego klucza wyliczany jest klucz do szyfrowania (X25519), więc znając czyjeś ID, od razu można do niego szyfrować. Serwer nie musi przechowywać żadnej „książki kluczy”.
- Skoro ID to klucz, podstawiona osoba musiałaby mieć **inne ID**. Odcisk klucza to krótki skrót ID, łatwy do porównania na głos albo na kartce.

**Wysyłanie wiadomości**
1. Klient pakuje treść (tekst, plik, profil, potwierdzenie albo prośbę o kontakt) w jedną paczkę.
2. Szyfruje paczkę funkcją `Box` z PyNaCl, kluczem nadawcy i kluczem adresata. Tylko adresat ją odczyta i wie, że pochodzi od nadawcy.
3. Wysyła na serwer zaszyfrowaną paczkę z adresem „do ID”, podpisaną kluczem nadawcy.

**Odbieranie**
- Klient trzyma z serwerem stałe połączenie WebSocket; serwer przez nie tylko sygnalizuje „masz nową paczkę”, a klient od razu ją pobiera podpisanym zapytaniem. Dzięki podpisom tylko właściciel ID odbiera swoje paczki. Zapasowo klient pyta serwer co 30 s (etap 9; wcześniej odpytywanie co 5 s).
- Po odebraniu klient potwierdza odbiór, a serwer od razu usuwa paczkę.
- Klient wysyła nadawcy zaszyfrowane potwierdzenie „dostarczono”.

**Serwer**
- Endpointy: wyślij paczkę, lista moich paczek, pobierz paczkę, potwierdź odbiór (usuwa paczkę). Dodatkowo `/health` do sprawdzania, czy serwer działa.
- Każde zapytanie jest podpisane i zawiera czas oraz losowy jednorazowy znacznik. Serwer odrzuca zapytania starsze niż 5 minut i powtórzone (ochrona przed odtworzeniem podsłuchanego zapytania).
- Usunięte paczki są nadpisywane zerami w pliku bazy (`secure_delete`).
- W tabeli SQLite trzyma tylko: od kogo, do kogo, rozmiar, czas przyjścia i zaszyfrowaną zawartość.
- Co kilka minut usuwa paczki starsze niż 24 h.
- Limity: najwyżej 100 MB czekających paczek na jedno ID, ograniczona liczba wysyłek na minutę z jednego ID, pojedyncza paczka najwyżej ok. 28 MB (wiadomość z plikami do 20 MB plus narzut; do etapu 8: 50 MB i 7 MB).
- Logi bez adresów IP: wyłączamy log dostępu w Uvicornie.
- HTTPS: certyfikat ustawia osoba, która stawia serwer. Opiszemy to w instrukcji.

**Dane na komputerze użytkownika**
- Przy uruchomieniu aplikacja pyta o hasło. Z hasła liczy klucz funkcją Argon2id (dostępną w PyNaCl).
- Tym kluczem (`SecretBox`) szyfrowane są: klucz prywatny, kontakty, historia i profile kontaktów.
- Kopia zapasowa to jeden plik `.snz` z całą zawartością bazy (bez haseł):
  - na początku jawny nagłówek: znacznik formatu, wersja, sól i koszt Argon2id;
  - klucz z hasła kopii liczony Argon2id „sensitive” (1 GB pamięci, ok. 3 s), czyli kilka razy drożej niż hasło bazy;
  - treść szyfrowana strumieniowo kawałkami (`secretstream` XChaCha20-Poly1305 z PyNaCl), więc nawet kopia na kilkaset MB nie musi mieścić się w pamięci, a ucięcie, zamiana kolejności lub zmiana choćby jednego bajtu są wykrywane;
  - przy odtwarzaniu użytkownik podaje hasło kopii i ustawia nowe hasło bazy na tym komputerze; baza jest budowana od nowa (nowa sól, nowe klucze indeksu).

**Krótki kod kontaktu**
- Kod = pierwsze 60 bitów skrótu BLAKE2b z klucza publicznego, zapisane jako 12 znaków base32 i wyświetlane w trzech grupach (`XXXX-XXXX-XXXX`). Przy wpisywaniu ignorujemy myślniki, spacje i wielkość liter.
- Serwer: dwa nowe endpointy (podpisane zapytania): „zarejestruj mój kod” (zapisuje parę kod → ID na 24 h; ponowne zgłoszenie odnawia czas) i „znajdź ID po kodzie”. Osobna tabela w SQLite, sprzątana tak jak paczki.
- Klient po pobraniu ID przelicza z niego kod i porównuje z wpisanym. Niezgodność oznacza podmianę i kontakt nie zostaje dodany.
- Podrobienie kodu wymagałoby znalezienia klucza o tych samych 60 bitach skrótu: ok. 2^60 prób, poza zasięgiem nawet dużej farmy komputerów.

**Profil**
- Nazwa wyświetlana i awatar są zmniejszane do 256×256 px, najwyżej ok. 100 KB.
- Wysyłamy je zwykłą zaszyfrowaną paczką, tylko do przyjętych kontaktów, i ponownie po każdej zmianie.

## 3. Układ katalogów

```
common/    wspólny kod: format paczek, szyfrowanie, tożsamość
server/    serwer FastAPI
client/    klient: logika (core/) i okna (gui/)
tests/     testy
docs/      dokumentacja (przyda się też do pracy)
```

## 4. Etapy budowy

Każdy etap kończy się działającymi testami i zapisem w gicie.

1. **Szkielet projektu:** katalogi, zależności, pytest, ruff, bramka pre-commit. 🛑 *Przegląd.*
2. **Wspólny kod:** tworzenie ID, odcisk klucza, szyfrowanie i odszyfrowanie paczek, podpisy. Testy: paczkę odczyta tylko adresat, a podrobiony podpis zostanie wykryty. 🛑 *Przegląd.*
3. **Serwer:** endpointy, sprawdzanie podpisów, SQLite, usuwanie po odbiorze i po 24 h, limity. Testy na serwerze testowym FastAPI. 🛑 *Przegląd.*
4. **Logika klienta (bez okien):** zaszyfrowana baza lokalna, kontakty (pełne ID i krótki kod, razem z endpointami kodów na serwerze), prośby o kontakt, blokowanie, wysyłanie i odbieranie, statusy „wysłano” i „dostarczono”. Test: dwóch klientów rozmawia przez prawdziwy serwer.
5. **Okna (PySide6):** ekran hasła, lista rozmów, okno rozmowy, zakładka próśb, ustawienia z ID, odciskiem i adresem serwera, licznik nieprzeczytanych i ikona z czerwoną kropką (dodane po etapie 5 na prośbę autora). Testy pytest-qt: scenariusz e2e w oknach i test rozmiarów okna.
6. **Pliki, profil i awatar:** pliki do 5 MB (przycisk 📎 i przeciąganie, zapis „Zapisz jako…”), podgląd obrazków tylko od kontaktów, profil z nazwą i awatarem (okno „Mój profil”), profil nadawcy prośby z dopiskiem „niesprawdzone”. Testy: format, baza, logika, okna, e2e przez serwer i w oknach, rozmiary okna.
7. **Kopia zapasowa:** zapis wszystkiego do pliku `.snz` w Ustawieniach (hasło kopii min. 12 znaków, wpisane dwa razy), odtworzenie na ekranie startowym („Mam kopię zapasową”), ostrzeżenie o jednym komputerze naraz. Testy: format i szyfrowanie (złe hasło, zmieniony bajt, ucięty plik, za krótkie hasło), pełne odtworzenie bazy z plikami i awatarami, e2e (odtworzone konto rozmawia przez prawdziwy serwer), okna i rozmiary nowych okien.
8. **Paczka i wdrożenie:** szczegóły niżej (sekcja 4a). Testy: budowa obrazu Dockera i rozmowa przez serwer w kontenerze, rozmowa przez HTTPS (i odrzucenie nieznanego certyfikatu), zasada `http://` tylko lokalnie, próba uruchomienia zbudowanego `.exe` na Windows w GitHub Actions; na koniec ręczna lista kontrolna na zwykłym Windows 10/11.
9. **Necris i poprawki po pierwszym wdrożeniu:** szczegóły niżej (sekcja 4b).
10. **Filmy, dźwięki i GIF-y w aplikacji:** szczegóły niżej (sekcja 4c).
11. **Okno podglądu zdjęć, GIF-ów i filmów:** szczegóły niżej (sekcja 4d).

### 4a. Etap 8 w szczegółach

- **Serwer na VPS z domeną (Docker):**
  - `Dockerfile` serwera: Python 3.12, zwykły użytkownik zamiast administratora, baza w osobnym wolumenie `/data`.
  - `docker-compose.yml`: serwer + **Caddy**, który sam pobiera i odnawia darmowy certyfikat Let's Encrypt dla podanej domeny i przekazuje ruch do serwera. Na zewnątrz otwarte tylko porty 80 i 443; serwer nie jest widoczny bezpośrednio.
  - Caddy bez logu zapytań (domyślnie go nie prowadzi; test pilnuje, żeby nikt go nie włączył), więc dalej nikt nie zapisuje adresów IP.
  - Instrukcja krok po kroku: domena i wpis DNS, instalacja Dockera, plik `.env` z domeną, `docker compose up -d`, aktualizacja, co zrobić, gdy coś nie działa.
- **Adres serwera w aplikacji:** `https://` zawsze; `http://` tylko dla tego komputera i sieci domowej (`localhost`, `127.x`, `10.x`, `172.16–31.x`, `192.168.x`). Adres w internecie bez HTTPS jest odrzucany z wyjaśnieniem.
- **Aplikacja dla Windows:** jeden plik `Komunikator.exe` (PyInstaller, bez okna konsoli, z ikoną aplikacji).
  - Budowany automatycznie w GitHub Actions na Windows i dostępny do pobrania jako artefakt `komunikator-exe`.
  - Zbudowany plik od razu przechodzi próbę uruchomienia (`Komunikator.exe --self-test`: ładuje szyfrowanie i okna, tworzy próbne konto w folderze tymczasowym i kończy pracę).
  - Brak podpisu cyfrowego Microsoftu: Windows pokaże ostrzeżenie SmartScreen „Nieznany wydawca”; instrukcja mówi, jak je bezpiecznie przejść.
- **Test na zwykłym Windows 10/11:** spisana ręczna lista kontrolna (instalacja, konto, rozmowa z drugim komputerem przez serwer na VPS, plik, profil, kopia zapasowa, ciemny wygląd). Wykonujesz ją Ty na swoim komputerze; ja przygotowuję listę i oceniam wyniki.
- **Duża kopia zapasowa:** pomiar czasu i pamięci dla kopii ok. 300 MB (zaległe z etapu 7), wynik w dokumentacji.
- **Dokumentacja:** instrukcja postawienia serwera i instrukcja dla użytkownika aplikacji w `docs/`, decyzje w rejestrze.

### 4b. Etap 9 w szczegółach

Kolejność według ważności. Każdy krok kończy się commitem przez bramkę i testem e2e.

1. **Zaległe poprawki serwera (z pierwszego wdrożenia):**
   - Caddy: filtr usuwa też pole `remote` (adres IP widoczny w logu przy zdobywaniu certyfikatu) + test.
   - Przypięte dokładne wersje bibliotek w obrazie serwera (plik `server/requirements.lock`, budowa obrazu tylko z niego), żeby VPS budował dokładnie to, co sprawdziło CI.
   - Instrukcja serwera pod Contabo (logowanie jako `root`, zapora w panelu Contabo).
2. **WebSocket – wiadomości od razu (pkt 7):**
   - Serwer: nowy adres `/ws`. Klient łączy się podpisanym zapytaniem (ten sam podpis co dziś), a serwer przez otwarte połączenie wysyła mu tylko sygnał „masz nową paczkę”. Nic więcej przez nie nie idzie – bez treści, nadawcy i rozmiaru.
   - Klient: osobny wątek trzyma połączenie (biblioteka `websockets`, ta sama kontrola certyfikatu co dziś). Po sygnale od razu pobiera paczki jak dotąd. Zerwane połączenie wznawia sam, z rosnącą przerwą.
   - Zapasowo zostaje odpytywanie, ale co 30 s zamiast co 5 s.
   - Prywatność: serwer dalej nie zapisuje IP (test także dla połączeń WebSocket); limit otwartych połączeń na jedno ID.
   - Testy: wiadomość dociera w < 1 s przez prawdziwy serwer, wznowienie po restarcie serwera, odmowa bez ważnego podpisu, e2e przez HTTPS i przez Caddy w Dockerze.
3. **Nowy widok rozmowy (pkt 2, 3, 4, 5):** zamiast listy rysowanej „na obrazku” każdy dymek to zwykły element okna z prawdziwym tekstem.
   - Zaznaczanie myszą dowolnego fragmentu i kopiowanie (Ctrl+C, prawy przycisk → „Kopiuj”); „Kopiuj całą wiadomość” w menu.
   - Przewijanie płynne, o kilka linii na jeden ruch kółka, niezależnie od długości wiadomości.
   - Długie wiadomości w całości, bez ucinania (test z wiadomością na kilka ekranów).
   - Plik w dymku jak przycisk: podświetlenie i kursor „rączka” po najechaniu, kliknięcie → „Zapisz jako…”.
   - Długie rozmowy: na start ostatnie ok. 200 wiadomości, starsze dociągane przy przewinięciu do góry (okno nie zwalnia).
   - Zostaje: godzina i stan na górze dymku, podgląd zdjęć, dymki moje po prawej / cudze po lewej, tryb ciemny.
4. **Kilka plików i tekst w jednym dymku (pkt 6):**
   - Wybrane albo przeciągnięte pliki pojawiają się nad polem tekstowym (nazwa, rozmiar, ✕ do usunięcia). Wysyłka dopiero po Enterze / „Wyślij”, razem z wpisanym tekstem.
   - Nowy rodzaj wiadomości: tekst + do 10 plików, razem najwyżej **20 MB** (jedna paczka). Za duży zestaw – komunikat przed wysłaniem.
   - Serwer: większa pojedyncza paczka (ok. 28 MB z narzutem) i **100 MB** czekających paczek na jedno ID (dziś 50 MB). Kopia zapasowa przyjmuje odpowiednio większe kawałki.
   - Baza: kilka plików przy jednej wiadomości; kopia zapasowa je zapisuje i odtwarza (format kopii zostaje zgodny – stare kopie dalej się otwierają).
   - Starsze wersje aplikacji nie znają nowego rodzaju wiadomości – dlatego wszyscy muszą zaktualizować aplikację (nie ma jeszcze użytkowników, więc to nie problem).
5. **Nazwa Necris i logo (pkt 1):**
   - Tytuł okna, `Necris.exe`, artefakt `necris-exe`, teksty, dokumentacja. Rozszerzenie kopii zostaje `.snz`.
   - Folder danych `%APPDATA%\Necris`; konto z dawnego folderu `Komunikator` jest przenoszone przy pierwszym starcie (test).
   - Logo: własny, oryginalny znak rysowany w kodzie, nawiązujący stylem do UT99 (metaliczny, kanciasty, z poświatą) – ale bez kopiowania grafik z gry. Najpierw 3 warianty do wyboru jako obrazki, potem wybrany trafia do ikony okna, paska zadań i `.exe` (z czerwoną kropką nieprzeczytanych jak dziś).
   - Uwaga: „Necris” to nazwa frakcji z Unreal Tournament (Epic Games). Do pracy inżynierskiej to nie przeszkadza; przy ewentualnym wydaniu publicznym trzeba sprawdzić znaki towarowe.
6. **Dokumentacja i zamknięcie etapu:** decyzje w rejestrze, dowody, nowy `.exe`, aktualizacja serwera na VPS (`git pull` + `docker compose up -d --build`), ręczny test na Windows.

### 4c. Etap 10 w szczegółach

Prośba autora: filmy (np. `.mp4`), dźwięki (np. `.mp3`) i animowane GIF-y mają się otwierać
w aplikacji, a nie tylko jako zwykły załącznik. Wybory autora: film – klatka w dymku + osobne okno
odtwarzacza; dźwięk – odtwarzacz w samym dymku; GIF – sam gra w pętli. Pliki od nieznajomych nie
są odtwarzane ani animowane (jak zdjęcia, D-53/D-61) – w prośbach to zwykłe pliki do zapisania.

1. **Rozpoznanie** po pierwszych bajtach pliku, nie po nazwie (jak obrazki):
   - film: MP4/MOV/M4V (`ftyp`), WebM/MKV,
   - dźwięk: MP3, M4A/AAC, OGG/Opus, WAV, FLAC,
   - GIF: jak dziś (obrazek), animowany, gdy ma więcej niż jedną klatkę.
   Plik, którego nie da się odczytać – zwykły przycisk pliku, bez błędu.
2. **Film w dymku:** pierwsza klatka (wys. 150 px, jak podgląd zdjęcia) z dużym ▶ i długością
   („0:42”), pod spodem nazwa i rozmiar. Klatki liczone w tle, po jednym filmie naraz, trzymane
   tylko w pamięci (rozmowa z wieloma filmami nie zwalnia).
3. **Okno odtwarzacza filmów** (`client/gui/video_player.py`): obraz, odtwórz/pauza (też spacja),
   suwak czasu, „0:12 / 0:42”, głośność z wyciszeniem, pełny ekran (przycisk, dwuklik, Esc
   wychodzi), „Zapisz jako…”. Okno da się rozciągać (to nie formularz – wyjątek od
   `fix_size_to_content()`, jak okno główne). Jedno okno: kliknięcie kolejnego filmu zastępuje
   poprzedni.
4. **Dźwięk w dymku:** pasek ▶/⏸, suwak czasu, „0:12 / 3:45”, pod spodem nazwa i rozmiar.
   Gra jeden dźwięk naraz w całej aplikacji – włączenie innego (albo filmu) zatrzymuje
   poprzedni. Zapis pliku: prawy przycisk → „Zapisz jako…”.
5. **GIF w dymku:** animacja rusza sama i gra w pętli (wys. 150 px). Zatrzymuje się, gdy dymek
   jest poza widokiem, okno zminimalizowane albo rozmowa zamknięta – żeby nie obciążać komputera.
   Kliknięcie – „Zapisz jako…” jak przy zdjęciach.
6. **Prywatność:** filmy i dźwięki są odtwarzane **prosto z pamięci** (odszyfrowane z bazy), bez
   zapisywania na dysku – pliki trafiają na dysk tylko przez „Zapisz jako…” (D-51).
7. **Technologia:** Qt Multimedia (`QMediaPlayer`, `QVideoWidget`, `QAudioOutput`) i `QMovie` –
   są już w PySide6, razem z dekoderem FFmpeg; nie dochodzi nowa biblioteka. Sprawdzone próbą:
   film i MP3 z pamięci się otwierają (pierwsza klatka, długość), animowany GIF ma wszystkie
   klatki. Koszt: `Necris.exe` urośnie o ok. 20–30 MB (biblioteki FFmpeg). Test samoczynny
   `.exe` dostaje punkty „wideo” i „dźwięk” (odczyt małych wbudowanych klipów), żeby wykryć
   brakujące biblioteki po spakowaniu.
8. **Testy:** rozpoznawanie formatów (prawdziwe klipy, zmieniona nazwa, śmieci udające MP4/MP3),
   klatka i długość z prawdziwych małych klipów (kilka KB, w `tests/data/`), zepsuty plik →
   zwykły plik, nic od nieznajomego się nie odtwarza, okno odtwarzacza (pauza, suwak, pełny
   ekran, zapis), dźwięk w dymku (start, pauza, jeden naraz), GIF gra i staje poza widokiem,
   e2e: film, dźwięk i GIF wysłane przez serwer działają u odbiorcy, rozmiary okien, zrzuty
   Windows.
9. **Dokumentacja:** decyzje w rejestrze, ograniczenia (dekoder FFmpeg to dodatkowa powierzchnia
   ataku – stąd tylko kontakty; film nie gra w samym dymku; obsługiwane formaty), instrukcja
   użytkownika, lista ręczna.

Poza zakresem (można później): odtwarzanie filmu w samym dymku, nagrywanie wiadomości głosowych.

### 4d. Etap 11 w szczegółach

Prośba autora: zdjęcia i GIF-y mają się po kliknięciu otwierać w aplikacji, tak jak filmy,
a nie od razu zapisywać na dysk. Wybory autora: **jedno wspólne okno podglądu** dla zdjęć,
GIF-ów i filmów; zdjęcie dopasowane do okna **z powiększaniem**; **strzałki ←/→** między
zdjęciami i filmami rozmowy.

1. **Okno podglądu** (`client/gui/media_viewer.py`, zastępuje `client/gui/video_player.py`):
   jedno okno; kliknięcie kolejnej rzeczy podmienia zawartość. Ten sam pasek na górze dla
   wszystkiego: nazwa, licznik „3 / 12”, przyciski ‹ ›, pełny ekran, „Zapisz jako…”.
   - **film:** jak dziś (obraz, ▶/⏸ i Spacja, suwak, czas, głośność, pełny ekran),
   - **zdjęcie:** dopasowane do okna; kółko myszy, Ctrl+kółko oraz +/− powiększają, „1:1” pokazuje
     oryginalny rozmiar, „Dopasuj” wraca; po powiększeniu przeciąganie myszą przesuwa obraz,
   - **GIF:** gra w pętli w oknie, z tym samym powiększaniem,
   - pełny ekran: przycisk albo dwuklik, Esc wychodzi; Esc poza pełnym ekranem zamyka okno.
2. **Strzałki:** ← / → i przyciski ‹ › przechodzą po zdjęciach, GIF-ach i filmach z **tej**
   rozmowy, w kolejności wiadomości (od najstarszej). Dźwięki i zwykłe pliki są pomijane.
   Na pierwszej i ostatniej pozycji strzałka jest wyszarzona (bez zawijania). Przejście z filmu
   zatrzymuje film. Nowe zdjęcia z synchronizacji dochodzą do listy.
3. **Kliknięcie w dymku:** zdjęcie, GIF i film otwierają podgląd; dźwięk dalej gra w dymku;
   zwykły plik dalej „Zapisz jako…”. Prawy przycisk na zdjęciu i GIF-ie: „Otwórz” i „Zapisz
   jako…” (jak dziś przy filmie). Podpowiedź na przycisku: „Kliknij, aby otworzyć”.
4. **Bezpieczeństwo i prywatność bez zmian:** zdjęcia od nieznajomych (prośby) dalej nie są
   dekodowane – kliknięcie zapisuje plik jak dziś. Pełne zdjęcie jest dekodowane tym samym
   bezpiecznym czytnikiem co podgląd (sprawdzenie formatu i liczby pikseli przed dekodowaniem),
   tylko z pamięci, bez plików tymczasowych (D-51, D-53, D-108).
5. **Testy:** okno (zdjęcie dopasowane, powiększanie kółkiem i klawiszami, 1:1/Dopasuj,
   przesuwanie, pełny ekran i Esc, zapis), GIF gra w oknie, strzałki (kolejność, pomijanie
   dźwięków, brzegi, zatrzymanie filmu przy przejściu), kliknięcie w dymku otwiera podgląd,
   prośba dalej zapisuje plik, test e2e przez serwer, rozmiary okna (jasne i ciemne, ze
   zdjęciem i filmem), zrzuty Windows.
6. **Dokumentacja:** decyzje w rejestrze, instrukcja użytkownika, lista ręczna, mapa testów.

## 5. Bramka jakości

Obowiązuje od pierwszego etapu do końca projektu:
- **Przed każdym commitem** (automatycznie, przez pre-commit): ruff bez błędów i **wszystkie** testy zielone, nie tylko nowe. To chroni przed regresjami.
- **Po każdej nowej funkcji:** test e2e, czyli dwóch klientów rozmawia przez prawdziwy serwer. Od etapu 5 test przechodzi przez okna aplikacji.
- **Test rozmiarów okna** (odpowiednik RWD): od etapu 5 każde okno jest sprawdzane w kilku rozmiarach, od minimalnego (np. 800×600) do pełnego ekranu, także przy powiększeniu 125–150%. Test zapisuje zrzuty ekranu i sprawdza, czy nic się nie chowa, nie nachodzi na siebie i nie wychodzi poza okno.
- **Przeglądy:** po etapach 1, 2 i 3 zatrzymuję się i pokazuję kod. Uwagi obowiązują w dalszej pracy.

## 6. Testy i kontrola

- Testy automatyczne (pytest) dla wspólnego kodu, serwera i logiki klienta.
- Sprawdzenie, że serwer nie zapisuje IP ani treści w logach.
- Ręczna lista kontrolna interfejsu przed wydaniem.

## 7. Świadome ograniczenia (do opisania w pracy)

- **Brak „forward secrecy”:** wyciek klucza prywatnego pozwala odczytać przechwycone wcześniej wiadomości. Możliwe rozszerzenie to Double Ratchet, tak jak w Signalu.
- Serwer widzi metadane: kto do kogo, kiedy i ile danych. Treści nie widzi.
- Limit wysyłek na minutę dotyczy jednego ID, więc da się go obejść, tworząc wiele ID. Zakładamy, że użytkownicy są w miarę uczciwi, i nie bronimy się przed tym mocniej.
- Ochrona przed spamem i powtórzeniami zapytań działa w pamięci serwera i zeruje się po restarcie.

## 8. Stan prac i sprawy na później

- **Gotowe:** etapy 1–8 i dokumentacja w `docs/`. Etap 8 czeka jeszcze na: przegląd autora (D-88–D-90) i ręczną listę kontrolną na zwykłym Windows 10/11 (`docs/11-test-reczny-windows.md`) – wymaga kupionego VPS z domeną (`docs/09-serwer-vps.md`).
