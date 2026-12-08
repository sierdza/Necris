# 06 – Rejestr decyzji

Każda decyzja projektowa z uzasadnieniem i rozważanymi alternatywami. Kolumna „Kto”:
**autor** – decyzja autora projektu; **propozycja → akceptacja** – wariant rozważony jako propozycja
i zaakceptowany przez autora.

## Założenia i wymagania (intent, spec)

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-01 | Brak jakichkolwiek danych osobowych; tożsamość = losowe ID | autor | podstawowy cel projektu | e-mail, numer telefonu, nick |
| D-02 | Wiadomości na serwerze najwyżej 24 h | autor | im krócej dane leżą, tym mniej może wyciec | brak limitu, 7 dni |
| D-03 | Klient tylko na Windows, bez wersji mobilnej i przeglądarkowej | autor | minimalizm, ograniczony zakres pracy | wieloplatformowość od początku |
| D-04 | Kontakty przez przekazanie ID innym kanałem | propozycja → akceptacja | brak katalogu użytkowników = brak danych do wycieku | jednorazowe kody zaproszeń |
| D-05 | Opcjonalna kopia zapasowa chroniona hasłem | propozycja → akceptacja | utrata komputera nie musi oznaczać utraty ID | brak kopii |
| D-06 | Opcjonalna weryfikacja odcisku klucza | propozycja → akceptacja | ochrona przed podstawionym ID bez utrudniania codziennego użycia | obowiązkowa weryfikacja, brak |
| D-07 | Zaszyfrowana historia na dysku, hasło przy starcie | propozycja → akceptacja | wygoda historii bez ryzyka odczytu przez złodzieja | brak historii, znikające wiadomości |
| D-08 | Tekst i pliki do 5 MB, tylko rozmowy 1 na 1 | autor | grupy znacząco komplikują szyfrowanie | grupy, większe pliki |
| D-09 | Serwer nie zapisuje IP; ukrywanie IP (Tor/VPN) to sprawa użytkownika | autor | prostota; brak logów wystarcza w modelu zagrożeń | Tor wbudowany w klienta |
| D-10 | Każdy może postawić własny serwer | propozycja → akceptacja | kto nie ufa nikomu, ufa sobie | jeden centralny serwer |
| D-11 | Nazwa wyświetlana i awatar, widoczne dla kontaktów, przesyłane E2E | autor | wygoda; serwer ich nie widzi | brak profili |
| D-12 | Stany „wysłano” i „dostarczono”, bez „przeczytano” i statusu online | autor | „przeczytano”/online zdradzają aktywność | pełne statusy |

## Technologia (plan)

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-13 | Python po obu stronach; „przyziemne” narzędzia znane studentom | autor | projekt inżynierski, kod ma być zrozumiały dla komisji | Rust, Go, C# |
| D-14 | PySide6 (Qt) jako interfejs | autor | gotowe kontrolki; interfejs nie jest sednem pracy | Tkinter, CustomTkinter |
| D-15 | FastAPI + SQLite | autor | prostota, automatyczna dokumentacja API | Flask |
| D-16 | PyNaCl (Box), bez forward secrecy | autor | sprawdzona, prosta biblioteka; Double Ratchet jako rozszerzenie | `cryptography`, implementacja Double Ratchet |
| D-17 | Ochrona przed spamem: proste limity | autor | wystarczające przy założeniu uczciwych użytkowników | proof-of-work |
| D-18 | ID = klucz publiczny + suma kontrolna (55 znaków) | propozycja → akceptacja | serwer nie przechowuje kluczy, nie może ich podmienić; suma wyłapuje literówki | krótkie ID + katalog kluczy na serwerze |
| D-19 | Bramka jakości: ruff + wszystkie testy przed commitem; pytest-qt i test rozmiarów okna zamiast Playwright | autor (na podstawie porad) | ochrona przed regresjami; Playwright testuje strony WWW, a klient jest aplikacją okienkową | Playwright z interfejsem webowym |
| D-20 | Kod po angielsku, dokumenty po polsku | autor | standard w branży; dokumenty dla komisji po polsku | wszystko po polsku |
| D-21 | Wyjątki od lintera tylko przy linii, z komentarzem i po uzgodnieniu | autor | reguły bezpieczeństwa lintera nie mogą być wyłączane po cichu | wyłączenie reguł dla folderu `tests/` |

## Budowa (etapy 2–4)

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-22 | Osobne endpointy listy i pobierania paczek | propozycja → akceptacja | lista nie przesyła naraz do 50 MB danych | jedno zapytanie zwracające wszystko |
| D-23 | Losowy nonce w każdym podpisanym zapytaniu | propozycja → akceptacja | Ed25519 jest deterministyczny; bez nonce dwa identyczne zapytania w 1 s byłyby uznane za powtórkę | numer sekwencyjny, brak ochrony przed powtórką |
| D-24 | Cudza paczka → 404, nie 403 | propozycja → akceptacja | nie zdradzamy, że paczka istnieje | 403 |
| D-25 | Limity i ochrona przed powtórką w pamięci serwera; zakładamy uczciwych użytkowników | autor | po restarcie stare zapytania i tak są przeterminowane | zapis w bazie |
| D-26 | `secure_delete` w bazach serwera i klienta | propozycja → akceptacja | usunięte dane nie zostają w pliku (dowód: próba kontrolna) | zwykłe usuwanie |
| D-27 | Krótki kod: 12 znaków (60 bitów), 24 h, sprawdzany przez klienta | autor (wariant A z trzech) | wygoda dyktowania przy ochronie przed podmianą przez serwer | 10 znaków (50 bitów), brak kodów |
| D-28 | Ścisły format JSON wiadomości; nieznane i błędne paczki wyrzucane | propozycja → akceptacja | treść od innych użytkowników jest niezaufana | luźne parsowanie |
| D-29 | Nieznajomy nie dostaje „dostarczono” do czasu przyjęcia prośby | propozycja → akceptacja | nieznajomy nie dowie się, czy odbiorca jest aktywny | potwierdzenia dla wszystkich |
| D-30 | Odrzucenie prośby = blokada + usunięcie rozmowy; odblokowanie = zapomnienie | propozycja → akceptacja | prosty, przewidywalny model | osobne „odrzuć” i „zablokuj” |
| D-31 | Brak sieci / 429 / 507 → ponowienie; trwała odmowa → „nie wysłano”; zgubione potwierdzenie nie jest ponawiane | propozycja → akceptacja | nic nie ginie, a kod zostaje prosty | ponawianie potwierdzeń |
| D-32 | Argon2id na poziomie „moderate” (256 MB, ok. 0,4 s) | autor (z trzech zmierzonych wariantów) | 7× wolniejsze zgadywanie hasła przy niezauważalnym opóźnieniu | interactive (0,06 s), sensitive (2,5 s) |
| D-33 | Indeksy w bazie klienta jako skróty z kluczem (BLAKE2b) | propozycja → akceptacja | wyszukiwanie bez odszyfrowania całej bazy i bez zdradzania ID kontaktów | szyfrowanie całej bazy (SQLCipher), wczytywanie wszystkiego do pamięci |
| D-34 | Testy uruchamiane automatycznie na Windows i Linux po każdym wysłaniu kodu (GitHub Actions) | propozycja → akceptacja | stały dowód „działa na Windows” bez pamiętania o ręcznym sprawdzaniu | tylko ręczne testy na komputerze autora |

## Okna (etap 5)

Wszystkie propozycje z etapów 5 i 6 autor przejrzał i przyjął (oznaczenie „propozycja → akceptacja”).

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-35 | Jedno okno z panelem bocznym (rozmowy, prośby) i rozmową po prawej | autor | znany układ (jak w popularnych komunikatorach), wszystko w jednym miejscu | osobne okno dla każdej rozmowy |
| D-36 | Synchronizacja z serwerem co 5 s | autor | wiadomość dochodzi szybko, a obciążenie serwera jest małe | 2 s, 15 s, ręczne „odśwież” |
| D-37 | Baza klienta w `%APPDATA%\Komunikator`; zmienna `MESSENGER_DATA_DIR` może to zmienić | autor | standardowe miejsce danych programów w Windows; zmienna przydaje się w testach i do uruchomienia dwóch klientów na jednym komputerze | folder obok programu |
| D-38 | Adres serwera podawany przy pierwszym uruchomieniu, bez wpisanego na stałe | autor | każdy może postawić własny serwer (D-10); nie ma „domyślnego” operatora | serwer domyślny wpisany w aplikację |
| D-39 | Operacje sieciowe w jednym wątku roboczym, po kolei; odczyt z bazy w wątku okna | propozycja → akceptacja | okno nigdy się nie zawiesza, a kolejność operacji jest przewidywalna | `asyncio` w Qt, osobny wątek na każdą operację |
| D-40 | Błędy w pasku stanu i w oknie dodawania kontaktu, zamiast wyskakujących okienek | propozycja → akceptacja | nie przerywa pracy (np. przy chwilowym braku sieci co 5 s); łatwe do testowania | `QMessageBox` przy każdym błędzie |
| D-41 | Wyjątek lintera (S105) przy 3 tekstach interfejsu zawierających słowo „hasło” | autor | linter bierze etykietę „Hasło:” za hasło wpisane w kod; to fałszywy alarm, wyjątek tylko przy tych liniach | zmiana nazw stałych, wyłączenie reguły dla pliku |
| D-42 | Test rozmiarów okna: osobny proces dla każdego powiększenia (100/125/150%), rozmiary ekranów typowych dla Windows | propozycja → akceptacja | Qt czyta powiększenie tylko przy starcie programu; sprawdzamy to, co widzi użytkownik laptopa Full HD przy 150% | jeden rozmiar, ręczne zrzuty |
| D-43 | Hasło: co najmniej 8 znaków, wpisane dwa razy | propozycja → akceptacja | literówka w nowym haśle oznaczałaby utratę dostępu (hasła nie da się odzyskać) | brak minimum, miernik siły hasła |
| D-44 | Wyliczanie klucza z hasła (0,4 s) w wątku okna, z kursorem „zajęty” | propozycja → akceptacja | krótka chwila, a okno startowe zostaje proste | osobny wątek z paskiem postępu |
| D-45 | Nowe wiadomości: licznik przy rozmowie i w tytule okna oraz ikona z czerwoną kropką | autor | widać, że coś przyszło, nawet gdy okno jest w tle | mruganie paska zadań, dymki Windows, działanie w zasobniku |
| D-46 | Bez dymków (powiadomień) Windows | autor | Windows zapisuje historię powiadomień w niezaszyfrowanym pliku; nawet „od kogo” byłoby tam widoczne | dymek „Nowa wiadomość” bez szczegółów, dymek z nadawcą |
| D-47 | Wiadomość „przeczytana”, gdy rozmowa jest otwarta i okno aktywne; zapis licznika przez wątek roboczy | propozycja → akceptacja | okno w tle nie „połyka” nowych wiadomości; jeden wątek zapisujący = brak nadpisań | samo otwarcie rozmowy, zapis z wątku okna |
| D-48 | Długie nazwy na liście skracane w środku („Bartłomiej Zb…ości (12)”) | propozycja → akceptacja | licznik na końcu zawsze widoczny | skracanie na końcu, licznik przed nazwą |
| D-49 | Użytkownik widzi i podaje tylko krótki kod; pełne ID ukryte, ale nadal przyjmowane po wklejeniu | autor | długie ID (55 znaków) jest mało poręczne; i tak prawie wszyscy używaliby kodu | pokazywanie ID i kodu, jak dotąd |
| D-50 | Kod włączany przyciskiem na 24 h, z przełącznikiem „Odnawiaj automatycznie” (domyślnie wyłączony); odnowienie, gdy zostaje mniej niż 12 h | autor | użytkownik decyduje, jak długo serwer zna jego kod | zawsze odnawiany, dłuższa ważność na serwerze (np. 30 dni) |

## Pliki, profil i awatar (etap 6)

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-51 | Odebrane pliki zostają w zaszyfrowanej bazie; na dysk trafiają tylko przez „Zapisz jako…” (lub dwuklik) | autor | nic nie leży niezaszyfrowane bez wiedzy użytkownika; usunięcie rozmowy usuwa też pliki | automatyczny zapis do folderu „Pobrane” |
| D-52 | Wysyłanie plików przyciskiem 📎 i przeciąganiem do okna | autor | dwa znane sposoby; przeciąganie wygodne przy kilku plikach | tylko przycisk |
| D-53 | Podgląd obrazków tylko od przyjętych kontaktów; obrazków z próśb aplikacja w ogóle nie dekoduje | autor | plik od nieznajomego może być celowo zepsuty, żeby zaatakować dekoder | podgląd wszędzie, brak podglądu |
| D-54 | Profil wysyłany tylko kontaktom, które już znają nasze ID (po pierwszej wymianie wiadomości) | propozycja → akceptacja | dodanie kogoś po kodzie nie zdradza mu od razu nazwy i zdjęcia; odbiorca i tak wyrzuciłby profil od nieznanego | wysyłanie profilu od razu po dodaniu kontaktu |
| D-55 | Profil od nieznanego ID jest wyrzucany, nie otwiera prośby | propozycja → akceptacja | obcy nie może wcisnąć nam nazwy i zdjęcia bez napisania wiadomości | prośba z samego profilu |
| D-56 | Kolejność nazw: moja nazwa kontaktu → nazwa z profilu → kod | propozycja → akceptacja | to, co nadałem sam, jest najbardziej wiarygodne | nazwa z profilu zawsze pierwsza |
| D-57 | W prośbie widać nazwę i zdjęcie nadawcy z dopiskiem „podał nadawca – nie są sprawdzone” i jego kod | autor | łatwiej rozpoznać znajomego, a dopisek chroni przed podszywaniem się | brak profilu w prośbach |
| D-58 | Awatary od innych tylko PNG/JPEG, do 100 KB i 256×256 px; inaczej pierwsza litera nazwy. Mój awatar: kwadrat 256×256, JPEG | propozycja → akceptacja | mały, przewidywalny obrazek; mniejsza powierzchnia ataku na dekodery | dowolny format i rozmiar |
| D-59 | Przed dekodowaniem obrazka sprawdzane są format i liczba pikseli (do 40 mln) z nagłówka; Qt ma limit pamięci 256 MB | propozycja → akceptacja | mały plik może „udawać” obrazek 100 000×100 000 px i zająć gigabajty pamięci | poleganie tylko na limicie Qt |
| D-60 | Plik i profil w tej samej zaszyfrowanej paczce co tekst (typy `file`, `profile`) | propozycja → akceptacja | jeden mechanizm szyfrowania i doręczania; serwer nie odróżnia pliku od tekstu inaczej niż po rozmiarze | osobny endpoint na pliki |
| D-61 | Podgląd zdjęcia pod autorem i godziną, jak treść wiadomości tekstowej | autor (po przeglądzie zrzutów z Windows) | czyta się jak rozmowa: najpierw kto i kiedy, potem zdjęcie | podgląd po lewej stronie tekstu (pierwsza wersja) |
| D-62 | Okno „Mój profil” ma stały rozmiar dopasowany do zawartości; nie da się go rozciągnąć | autor (po przeglądzie zrzutów z Windows) | po rozciągnięciu 9/10 okna było puste; mały formularz nie potrzebuje więcej miejsca | dowolnie zmieniany rozmiar |
| D-63 | Stały rozmiar dopasowany do zawartości także dla okna startowego, „Dodaj kontakt”, „Zmień nazwę” i „Porównaj odcisk klucza”; wyjątki: okno główne i Ustawienia (lista zablokowanych może się wydłużać) | autor | formularz rozciągnięty na cały ekran był w większości pusty (zrzut okna startowego 1920×1080 z Windows) | dowolnie zmieniany rozmiar |
| D-64 | Wiadomości jako dymki: moje po prawej (niebieskie), cudze po lewej (szare); w dymku najpierw godzina i stan, pod spodem treść (bez autora od D-68) | autor (wariant z propozycji) | wygląd znany z komunikatorów; od razu widać, kto pisze | zwykła lista tekstu, gotowy motyw bez dymków |
| D-65 | Tryb ciemny: „jak w systemie” (domyślnie), jasny, ciemny – wybór w Ustawieniach | autor | wygodniej wieczorem; „jak w systemie” nie wymaga ustawiania | tylko jasny, przełącznik bez opcji systemowej |
| D-66 | Styl Qt „Fusion” z własną paletą kolorów w obu trybach | propozycja → akceptacja | ten sam wygląd na każdym Windowsie i w testach zrzutów; systemowy styl Windows nie obsługuje dobrze ciemnych kolorów | systemowy styl Windows, gotowa biblioteka motywów |
| D-67 | Wybrany wygląd zapisany w zaszyfrowanej bazie; okno startowe (przed hasłem) wygląda jak system | propozycja → akceptacja | nic poza bazą nie zostaje na dysku | osobny niezaszyfrowany plik ustawień |
| D-68 | Bez nazwy autora w dymkach; zostaje godzina i stan. Funkcja z autorem (`show_author`) zachowana na wypadek grup | autor | rozmowy są tylko 1:1, a strona dymku mówi, kto pisze; długie nazwy zaśmiecały dymki | nazwa w każdym dymku |

## Kopia zapasowa (etap 7)

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-69 | Kopia zawiera wszystko: ID i klucze, kontakty, profil, ustawienia, adres serwera, całą historię i pliki | autor | po odtworzeniu wszystko wygląda jak na starym komputerze | tylko klucze i kontakty (mały plik, bez historii) |
| D-70 | Osobne hasło kopii, min. 12 znaków; Argon2id „sensitive” (1 GB, ok. 3 s), mocniej niż baza | autor | plik kopii łatwo zgubić lub wysłać, więc zgadywanie ma być droższe | ten sam koszt co baza; to samo hasło co baza |
| D-71 | Zapis kopii w Ustawieniach, odtworzenie linkiem „Mam kopię zapasową” na ekranie startowym | autor | odtwarza się na nowym komputerze, czyli przed założeniem konta | import z Ustawień (wymagałby najpierw zbędnego konta) |
| D-72 | Wyraźne ostrzeżenie „Używaj konta tylko na jednym komputerze naraz…” przy zapisie i odtwarzaniu, bez logiki na serwerze | autor | prosto; serwer dalej nic nie wie o urządzeniach | blokada drugiego komputera na serwerze |
| D-73 | Rozszerzenie pliku `.snz` | autor | własne, krótkie rozszerzenie odróżnia kopię od innych plików | `.kopia`, `.bak` |
| D-74 | Przy odtwarzaniu nowe hasło bazy; baza budowana od nowa (nowa sól i klucze) | propozycja → akceptacja | hasło bazy dotyczy komputera; kopia nie zawiera żadnego hasła | przeniesienie pliku bazy razem ze starym hasłem |
| D-75 | Format: jawny nagłówek + strumień kawałków secretstream (XChaCha20-Poly1305) z PyNaCl | propozycja → akceptacja | wykrywa zmianę, zamianę i ucięcie; duża kopia nie musi mieścić się w pamięci; gotowe narzędzie libsodium | jeden SecretBox na cały plik (całość w pamięci), zip z hasłem (słaba kryptografia) |
| D-76 | Koszt Argon2id z nagłówka ograniczony do poziomu „sensitive”, kawałek do 16 MB | propozycja → akceptacja | spreparowany plik nie zawiesi komputera, każąc zająć ogromną pamięć | ufać wartościom z pliku |
| D-77 | Zapis do `….part` i zmiana nazwy na końcu; odtwarzanie do bazy tymczasowej, nigdy nadpisanie konta | propozycja → akceptacja | przerwany zapis lub uszkodzona kopia nie zostawiają połowicznych plików | zapis wprost pod docelową nazwę |
| D-78 | Odtwarzanie w osobnym wątku z napisem „Odtwarzam konto…”; zapis w istniejącym wątku roboczym | propozycja → akceptacja | trwa kilka sekund, a okno nie może wyglądać na zawieszone | kursor oczekiwania jak przy haśle (D-44) |
| D-79 | Domyślna nazwa pliku `necris-kopia-RRRR-MM-DD.snz` w folderze Dokumenty | propozycja → akceptacja | data w nazwie pomaga znaleźć najnowszą kopię | stała nazwa |
| D-80 | Złe hasło i zmieniony początek kopii dają ten sam komunikat | z konstrukcji | kryptograficznie nie da się ich odróżnić | – |

## Wdrożenie i aplikacja dla Windows (etap 8)

Decyzje D-81–D-87 wynikają z planu etapu 8 przyjętego przez autora; D-88–D-90 to propozycje
z budowy, które czekają na przegląd.

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-81 | Adres serwera: `https://` zawsze; `http://` tylko dla tego komputera i sieci domowej (`localhost`, 127.x, 10.x, 172.16–31.x, 192.168.x); inny adres `http://` odrzucany z wyjaśnieniem | autor | w internecie bez HTTPS podsłuchujący widzi metadane i może podmienić odpowiedzi serwera; lokalnie HTTPS byłby zbędnym utrudnieniem przy próbach | `http://` wszędzie z ostrzeżeniem; tylko `https://` |
| D-82 | Caddy nie prowadzi logu zapytań, a jego własne komunikaty przechodzą przez filtr usuwający adres klienta, port, nagłówki i adres zapytania; nie przekazuje adresu klienta do serwera (`X-Forwarded-For`) | propozycja → akceptacja | zasada „serwer nie zapisuje IP” obejmuje całą stronę serwera, nie tylko nasz kod; próba kontrolna bez filtra pokazała adres IP i ID odbiorcy w logu | domyślny log Caddy; wyłączenie wszystkich logów (bez nich trudno naprawić certyfikat) |
| D-83 | Na zewnątrz otwarte tylko porty 80 i 443 (Caddy); serwer komunikatora tylko w wewnętrznej sieci Dockera | propozycja → akceptacja | mniej drzwi do zabezpieczenia; nie da się ominąć HTTPS | serwer wystawiony bezpośrednio z własnym certyfikatem |
| D-84 | Obraz serwera: `python:3.12-slim`, zwykły użytkownik zamiast administratora, baza w wolumenie `/data`, w obrazie tylko `common/` i `server/` | propozycja → akceptacja | włamanie do serwera nie daje od razu uprawnień administratora; aktualizacja obrazu nie kasuje czekających paczek | pełny obraz Pythona jako root |
| D-85 | HTTPS przez VPS z własną domeną i Caddy (darmowy certyfikat Let's Encrypt, odnawiany automatycznie) | autor | certyfikat zaufany przez każdy Windows bez żadnej konfiguracji; zero ręcznej pracy z certyfikatami | własny urząd certyfikacji wgrywany do aplikacji; tunel (np. Cloudflare) – pośrednik widziałby ruch |
| D-86 | Aplikacja jako jeden plik `Necris.exe` (PyInstaller, bez okna konsoli, z ikoną aplikacji), bez podpisu cyfrowego | autor | jeden plik do pobrania i uruchomienia, bez instalacji Pythona; podpis kosztuje kilkaset zł rocznie, więc SmartScreen pokazuje „Nieznany wydawca” (instrukcja mówi, jak przejść) | instalator (Inno Setup), folder z plikami, podpis cyfrowy |
| D-87 | `.exe` budowany w GitHub Actions na Windows i od razu sprawdzany przez `Necris.exe --self-test RAPORT` (szyfrowanie, baza, kopia, obrazki, czcionki, certyfikaty, okna); wynik do pliku, bo program okienkowy nie ma konsoli | autor (budowa w CI), propozycja → akceptacja (test samoczynny) | pakowanie gubi części, których testy na zwykłym Pythonie nie zauważą – już przy pierwszej budowie zabrakło `_cffi_backend` i program w ogóle się nie uruchamiał | budowa na komputerze autora; tylko sprawdzenie, czy plik powstał |
| D-88 | Certyfikat, któremu Windows nie ufa, daje osobny komunikat („nieprawidłowy certyfikat HTTPS”); nie ma przycisku „ufaj mimo to” | propozycja (czeka na przegląd) | odróżnia „serwer wyłączony” od „ktoś się podszywa / zły adres”; przycisk „ufaj mimo to” uczy klikania bez czytania | wspólny komunikat „brak połączenia” |
| D-89 | Hosting: Contabo Cloud VPS (12 miesięcy) + subdomena domeny autora; wcześniej polecany OVHcloud VPS-1 był niedostępny w Polsce w najmniejszym pakiecie | autor | tani VPS z własnym IPv4 (wymagany przez Let's Encrypt); domena już była | OVHcloud, Hetzner, DigitalOcean, Azure for Students; Mikr.us odpada (wspólny IPv4 bez portów 80/443) |
| D-90 | Ikona `.exe` rysowana tym samym kodem co ikona okna, zapisana jako `.ico` z 7 rozmiarami (16–256 px) | propozycja (czeka na przegląd) | jeden wygląd w pasku zadań, Eksploratorze i na pulpicie; brak pliku graficznego do utrzymywania | osobny plik `.ico` w repozytorium |
| D-91 | Wbudowana telemetria FastAPI (OpenTelemetry) wyłączona na stałe w `server/app.py`; wymagany FastAPI ≥ 0.165 | propozycja (czeka na przegląd) | telemetria zapisuje każde zapytanie z adresem klienta; przy pierwszym wdrożeniu na VPS nowe wersje FastAPI i OpenTelemetry nie współpracowały i każde zapytanie kończyło się błędem 500 (test `test_server_never_runs_request_telemetry`) | zostawić domyślne ustawienie |

## Necris, WebSocket, nowy widok rozmowy, kilka plików (etap 9)

Etap 9 wynika z 7 uwag autora po pierwszym używaniu aplikacji. Zakres, limity (20 MB na
wiadomość, 100 MB na ID) i wybór logo – decyzje autora; szczegóły techniczne to propozycje,
które czekają na przegląd.

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-92 | Nazwa **Necris**; logo: stalowe „rogate” N w złotym pierścieniu z czterema nacięciami, z bursztynową poświatą (wariant D z pięciu), rysowane w kodzie; czerwona kropka nieprzeczytanych bez zmian; rozszerzenie kopii zostaje `.snz` | autor | nazwa i styl nawiązują do UT99, ale kształty są własne (bez kopiowania grafik z gry); „Necris” to nazwa frakcji z Unreal Tournament – przy wydaniu publicznym trzeba sprawdzić znaki towarowe | „Komunikator”, warianty A–C i E, gotowy plik graficzny |
| D-93 | Folder danych `%APPDATA%\Necris`; dawny folder `Komunikator` jest przy pierwszym starcie przemianowywany; gdy Windows odmówi, program używa starego folderu; istniejącego `Necris` nic nie nadpisuje | propozycja (czeka na przegląd) | konto i rozmowy nie znikają po aktualizacji; przemianowanie w tym samym folderze nadrzędnym nie kopiuje danych (`test_account_from_the_old_komunikator_folder_is_moved_on_first_start`, `test_existing_necris_folder_is_never_overwritten`, `test_failed_move_keeps_using_the_old_folder`) | zostawić starą nazwę folderu, kopiowanie, pytanie użytkownika |
| D-94 | Kanał WebSocket `GET /ws` niesie **tylko** sygnał `new` („masz paczkę”); paczki dalej pobierane zwykłymi podpisanymi zapytaniami | autor | wiadomość dochodzi od razu, a nowy kanał nie zdradza nadawcy, rozmiaru ani treści i nie zmienia protokołu paczek | wysyłanie paczek przez WebSocket, długie odpytywanie (long polling), odpytywanie co 1 s |
| D-95 | Otwarcie kanału podpisane jak każde zapytanie (z ochroną przed powtórką); najwyżej 3 kanały na ID; klient nie może nic wysłać kanałem (rozłączenie 1008) | propozycja (czeka na przegląd) | nikt nie podsłucha, kiedy ktoś inny dostaje wiadomości; jeden użytkownik nie zajmie serwera tysiącem połączeń | kanał bez podpisu, osobny token sesji |
| D-96 | Synchronizacja po każdym sygnale i po każdym połączeniu kanału; ponowne łączenie po 1, 2, 4… najwyżej 30 s; zapasowa synchronizacja co 30 s (wcześniej co 5 s, D-36) | propozycja (czeka na przegląd) | po zerwaniu połączenia nic nie ginie; serwer dostaje 6 razy mniej zapytań | brak zapasowej synchronizacji, stałe 5 s |
| D-97 | Filtr logów serwera (`server/logs.py`) usuwa linie uvicorna o pojedynczych połączeniach WebSocket i zaciera każdy adres IP, który został w innej linii | propozycja (czeka na przegląd) | uvicorn loguje połączenia WebSocket z adresem klienta nawet przy wyłączonym logu zapytań (`test_lines_about_single_connections_are_dropped`, `test_any_address_left_in_a_line_is_blanked`) | wyłączenie wszystkich logów uvicorna |
| D-98 | Widok rozmowy z prawdziwych elementów okna (dymek = tekst do zaznaczania + przyciski plików) zamiast listy rysowanej jak obrazek; kółko myszy przesuwa o kilka linii; budowane ostatnie 100 wiadomości, starsze dociągane przy przewinięciu do góry | propozycja → akceptacja (plan etapu 9) | zaznaczanie myszą i kopiowanie, płynne przewijanie i pełne długie wiadomości w jednym rozwiązaniu (`test_text_can_be_selected_and_copied`, `test_one_wheel_notch_moves_by_a_few_lines_even_past_a_very_long_message`, `test_long_message_is_shown_in_full`) | poprawianie dotychczasowej listy, widok HTML (QtWebEngine – znacznie większy `.exe`) |
| D-99 | Nowy rodzaj wiadomości `post`: tekst + do 10 plików w jednym dymku; wybrane pliki czekają nad polem tekstowym i idą dopiero po Enterze / „Wyślij” | autor | jak w znanych komunikatorach: podpis do zdjęć, kilka plików naraz (`test_text_and_several_files_arrive_as_one_message`, `test_dropped_files_wait_and_go_with_the_text_as_one_message`) | każdy plik osobną wiadomością, archiwum ZIP |
| D-100 | Wiadomość razem najwyżej **20 MB** (jedna paczka ok. 28 MB z base64 i szyfrowaniem); czekające paczki do **100 MB** na ID (wcześniej 5 MB i 50 MB) | autor | zdjęcia z telefonu i dokumenty mieszczą się w jednej wiadomości, a VPS z małym dyskiem dalej obsłuży wielu użytkowników (`test_post_over_twenty_megabytes_in_total_is_rejected`, `test_each_mailbox_holds_up_to_100_megabytes_by_default`) | dzielenie dużych plików na części, brak limitu |
| D-101 | Kopia zapasowa w wersji 2 (kilka plików przy wiadomości, kawałek do 32 MB); kopie w wersji 1 dalej się otwierają | propozycja → akceptacja (plan etapu 9) | stare kopie użytkowników nie przestają działać (`test_backup_from_before_stage_9_still_opens`, `test_file_sizes_that_do_not_match_the_content_are_detected`) | nowy format bez zgodności wstecz |
| D-102 | Obraz serwera budowany z przypiętych wersji (`server/requirements.lock`); zmiana wersji = zmiana pliku blokady i zielone CI przed wdrożeniem; Caddy usuwa też pola `remote` i `remote_addr` | autor (po awarii na VPS) | pierwsze wdrożenie zbudowało obraz z nowszych bibliotek niż sprawdzone w CI i serwer odpowiadał błędem 500; w logu Caddy był widoczny adres IP (`test_every_server_library_has_an_exact_version`, `test_caddy_messages_have_addresses_and_requests_filtered_out`) | „najnowsze” wersje, ręczne sprawdzanie przed wdrożeniem |

## Filmy, dźwięki i GIF-y (etap 10)

Zakres i sposób pokazywania (klatka + okno, dźwięk w dymku, GIF gra sam, nic od nieznajomych) –
decyzje autora; szczegóły techniczne to propozycje, które czekają na przegląd.

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-103 | Film i dźwięk rozpoznawane po pierwszych bajtach; tylko znane marki `ftyp`, nieznane i śmieci = zwykły plik | propozycja (czeka na przegląd) | nazwa pliku od innej osoby może kłamać; do dekodera trafia tylko to, co wygląda jak znany format (`test_renamed_film_is_recognised_by_its_content`, `test_garbage_pretending_to_be_media_is_rejected`) | rozpoznanie po rozszerzeniu, po polu `mime` od nadawcy |
| D-104 | Film: pierwsza klatka z ▶ w dymku, odtwarzanie w osobnym, jednym oknie (nowy film zastępuje poprzedni) | autor | duży obraz i pełny ekran bez rozpychania rozmowy (`test_film_from_a_contact_shows_its_first_frame_and_opens_in_the_player`, `test_next_film_replaces_the_previous_one`) | odtwarzanie w samym dymku, osobne okno na każdy film, otwieranie w programie systemowym |
| D-105 | Dźwięk: odtwarzacz w samym dymku; zapis przez prawy przycisk | autor | dźwięku nie trzeba oglądać, więc okno byłoby zbędne (`test_sound_from_a_contact_plays_inside_the_bubble`) | okno odtwarzacza jak dla filmu |
| D-106 | Klatkę i długość liczy sonda w tle: jeden plik naraz, limit 10 s, nowy odtwarzacz Qt dla każdego pliku (także w oknie filmu) | propozycja (czeka na przegląd) | rozmowa z wieloma filmami nie zwalnia; Qt zawiesza się przy zmianie źródła odtwarzacza w trakcie wczytywania (`test_probe_handles_several_files_one_after_another`, `test_broken_film_becomes_an_ordinary_file`) | liczenie przy otwarciu rozmowy wszystkich naraz, jeden odtwarzacz na całe okno |
| D-107 | GIF gra sam w pętli, ale staje poza widokiem i przy zminimalizowanym oknie | autor (zatrzymywanie – propozycja) | żywa rozmowa bez marnowania procesora na niewidoczne animacje (`test_gif_out_of_view_stops`, `test_gif_stops_while_the_window_is_minimised`) | start po kliknięciu, ciągłe granie |
| D-108 | Odtwarzanie wyłącznie z pamięci (`QBuffer`), bez plików tymczasowych | autor | odszyfrowana treść nie zostaje na dysku – zasada D-51 obowiązuje dalej (`test_film_opens_and_plays`) | plik tymczasowy, otwarcie w programie systemowym |
| D-109 | Nic od nieznajomych się nie odtwarza ani nie rusza; najwyżej jedno nagranie gra naraz | autor | FFmpeg to duży dekoder – plik od obcego to dodatkowa powierzchnia ataku, jak przy zdjęciach (D-53); dwa dźwięki naraz to chaos (`test_nothing_plays_or_moves_in_a_request`, `test_film_and_sound_do_not_play_at_the_same_time`, `test_starting_a_second_sound_pauses_the_first`) | odtwarzanie wszystkiego, kilka nagrań naraz |
| D-110 | Qt Multimedia z FFmpeg z PySide6 (bez nowej biblioteki); test `.exe` sprawdza wideo i dźwięk na wbudowanych klipach (`client/gui/media_samples.py`, nie `tests/data/` jak w planie) | propozycja (czeka na przegląd) | klipy muszą być w samym `.exe`, żeby wykryć brakujące biblioteki po spakowaniu (`test_a_film_the_packed_app_cannot_play_fails_the_self_test`) | VLC (python-vlc), osobna biblioteka FFmpeg |

## Okno podglądu (etap 11)

Wspólne okno, powiększanie i strzałki – decyzje autora; szczegóły techniczne to propozycje,
które czekają na przegląd.

| # | Decyzja | Kto | Uzasadnienie | Alternatywy |
|---|---|---|---|---|
| D-111 | Kliknięcie zdjęcia, GIF-a i filmu otwiera **jedno wspólne okno podglądu** (zastępuje okno odtwarzacza z D-104); zwykłe pliki dalej się zapisują, dźwięk gra w dymku | autor | jedno miejsce do oglądania wszystkiego; pliki nie lądują na dysku przy każdym kliknięciu (`test_click_on_a_photo_opens_it_instead_of_saving`, `test_click_on_a_gif_opens_it_moving`) | osobne okno na zdjęcia, zapis po kliknięciu jak dotąd |
| D-112 | Zdjęcie dopasowane do okna (małe nie są powiększane); kółko, +/−, „1:1”, „Dopasuj”, przeciąganie | autor (bez powiększania małych – propozycja) | duże zdjęcia z telefonu da się obejrzeć w szczegółach; mała ikonka nie robi się rozmyta (`test_wheel_and_keys_zoom_the_picture`, `test_small_picture_is_not_blown_up`, `test_zoomed_picture_can_be_dragged`) | tylko dopasowanie, powiększanie także małych |
| D-113 | Strzałki ← / → po zdjęciach, GIF-ach i filmach **tej** rozmowy, od najstarszych, bez zawijania; dźwięki i zwykłe pliki pominięte; nowe pliki z synchronizacji dochodzą do listy | autor (kolejność, brak zawijania – propozycja) | przeglądanie zdjęć z wyjazdu bez wracania do rozmowy; jak w przeglądarce zdjęć (`test_viewer_goes_through_the_photos_and_films_of_the_conversation`, `test_new_photo_from_sync_joins_the_open_viewer`) | bez strzałek, zawijanie, wszystkie rozmowy |
| D-114 | Pełne zdjęcie dekoduje ten sam czytnik co podgląd (limit pikseli przed dekodowaniem), z pamięci; od nieznajomych nic się nie otwiera | propozycja (czeka na przegląd) | powiększanie nie otwiera nowej drogi ataku ani nie zostawia plików na dysku (`test_picture_that_cannot_be_read_shows_a_message`, `test_photo_in_a_request_is_saved_not_opened`) | osobny, mniej ostrożny dekoder dla pełnego rozmiaru |
| D-115 | Klawisze obsługuje okno, nie przyciski (Spacja nie „klika” ostatniego przycisku); Esc wychodzi z pełnego ekranu, drugie Esc zamyka okno | propozycja (czeka na przegląd) | po kliknięciu „›” Spacja przeskakiwałaby dalej zamiast pauzować (`test_space_after_clicking_a_button_still_pauses`, `test_esc_outside_full_screen_closes_the_window`) | domyślne zachowanie Qt |
| D-116 | Wersja na macOS: `Necris.app` budowana w CI na procesorach Apple M, bez podpisu i notaryzacji Apple | autor | program działa także na Macach; podpis wymaga płatnego konta Apple Developer, a Maki z Intelem to osobna budowa (`test_mac_program_is_an_app_bundle_with_our_icon`) | podpis i notaryzacja, plik uniwersalny (Intel + Apple M) |
