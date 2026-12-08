# 11 – Ręczny test na zwykłym Windows 10/11

Testy automatyczne działają na serwerach GitHuba (Windows Server, bez prawdziwego ekranu).
Ta lista sprawdza to, czego one nie widzą: prawdziwy pulpit, SmartScreen, zwykłego użytkownika,
prawdziwy serwer z certyfikatem Let's Encrypt i drugi komputer.

**Potrzebne:** `Necris.exe` z artefaktu `necris-exe` (najnowszy zielony przebieg),
serwer na VPS ([09](09-serwer-vps.md)), dwa komputery z Windows (albo komputer + drugie konto
Windows / maszyna wirtualna). Komputer A = Ty, komputer B = „znajomy”.

Przy każdym punkcie wpisz ✅ albo ❌ z krótkim opisem. Przy ❌ zrób zrzut ekranu
(**Win+Shift+S**). Wyniki i zrzuty prześlij do oceny.

**Wersja Windows (Win+R → `winver`):** A: ______ B: ______
**Data / wersja programu (data przebiegu w Actions):** ______

## A. Uruchomienie

| # | Krok | Oczekiwany wynik | Wynik |
|---|---|---|---|
| A1 | Pobierz i rozpakuj `necris-exe.zip`, uruchom `Necris.exe` | SmartScreen „System Windows ochronił…”; po **Więcej informacji → Uruchom mimo to** otwiera się okno startowe | |
| A2 | Obejrzyj okno startowe | polskie litery (ą, ę, ł, ż) widoczne, nie kwadraty; ikona w pasku zadań i w rogu okna | |
| A3 | Zamknij i uruchom ponownie | tym razem bez ostrzeżenia SmartScreen | |

## B. Konto i serwer

| # | Krok | Oczekiwany wynik | Wynik |
|---|---|---|---|
| B1 | Adres `http://komunikator.twoja-domena.pl` (bez „s”) + hasło → **Utwórz konto** | komunikat „Serwer w internecie musi mieć adres https://…”; konto nie powstaje | |
| B2 | Adres `https://komunikator.twoja-domena.pl` → **Utwórz konto** | otwiera się okno główne, bez komunikatu o braku połączenia | |
| B3 | Na komputerze B to samo | okno główne B | |

## C. Rozmowa przez serwer na VPS

| # | Krok | Oczekiwany wynik | Wynik |
|---|---|---|---|
| C1 | A: **Ustawienia → Włącz kod na 24 h → Kopiuj**; B: **+ Dodaj kontakt** z tym kodem | B: kontakt dodany; A: w ciągu kilku sekund zakładka **Prośby (1)** | |
| C2 | A: **Przyjmij** | rozmowa pojawia się po obu stronach | |
| C3 | Porównaj odcisk klucza na A i B (**Opcje ▾**) | odciski identyczne; po **Zgadza się** znaczek ✔ zweryfikowany | |
| C4 | A pisze „Zażółć gęślą jaźń 😀” | B widzi tekst od razu (do 1–2 s); na A stan zmienia się na „dostarczono” | |
| C5 | B odpowiada, gdy okno A jest zminimalizowane | na A w pasku zadań ikona z czerwoną kropką i liczba w tytule | |
| C6 | Odłącz internet na A, wyślij wiadomość, podłącz | po odłączeniu „Brak połączenia…”; po podłączeniu wiadomość dochodzi sama | |

## D. Pliki i profil

| # | Krok | Oczekiwany wynik | Wynik |
|---|---|---|---|
| D1 | A przeciąga do okna zdjęcie JPG i PDF ok. 4 MB, dopisuje „Zdjęcia z wyjazdu”, **Enter** | przed Enterem pliki czekają nad polem tekstowym (✕ działa); B widzi jeden dymek: godzina, tekst, podgląd zdjęcia, PDF | |
| D2 | B: najedź na nazwę PDF, kliknij → **Zapisz jako…** | nazwa się podświetla, kursor „rączka”; zapisany plik otwiera się poprawnie | |
| D3 | A dodaje pliki razem > 20 MB albo 11 plików | komunikat o limicie, nic nie wychodzi | |
| D5 | A wysyła film MP4 z telefonu (do 20 MB), plik MP3 i animowany GIF | B widzi: klatkę filmu z ▶ i długością, pasek dźwięku z ▶, ruszający GIF | |
| D6 | B klika film; w oknie: **Spacja**, suwak, 🔊, dwuklik na obrazie, **Esc**, **Zapisz jako…** | film gra z dźwiękiem; pauza i przewijanie działają; pełny ekran i powrót; zapisany plik się otwiera | |
| D7 | B włącza MP3 w dymku, potem film | dźwięk słychać, suwak idzie; po włączeniu filmu MP3 staje | |
| D8 | B przewija GIF poza ekran i minimalizuje okno (Menedżer zadań → procesor) | Necris prawie nie zużywa procesora | |
| D9 | Nowa osoba C (spoza kontaktów B) wysyła B film | w zakładce **Prośby** zwykły plik do zapisania, bez klatki i odtwarzania | |
| D10 | A wysyła 3 zdjęcia z telefonu i GIF; B klika pierwsze zdjęcie | otwiera się okno podglądu (nie okno zapisu), zdjęcie całe i ostre | |
| D11 | B: kółko myszy, **+ / −**, **1:1**, przeciągnięcie, **Dopasuj** | powiększa się i przesuwa płynnie; „Dopasuj” wraca do całości | |
| D12 | B: **→** kilka razy, potem **←**; dojście do filmu i dalej | kolejne zdjęcia, GIF rusza, film gra; przy przejściu dalej film milknie; licznik „3 / 5” się zgadza | |
| D13 | B: dwuklik na zdjęciu, **Esc**, **Esc** | pełny ekran, powrót, zamknięcie okna | |
| D4 | A: **Mój profil** – nazwa i zdjęcie, **Zapisz**; A wysyła wiadomość | B po chwili widzi nową nazwę i zdjęcie A | |

## E. Wygląd i okna

| # | Krok | Oczekiwany wynik | Wynik |
|---|---|---|---|
| E1 | **Ustawienia → Wygląd: ciemny** | całe okno ciemne, tekst czytelny, dymki widoczne | |
| E2 | Zmaksymalizuj okno główne, potem zmniejsz do minimum | nic się nie nakłada ani nie ucina (długie nazwy kończą się „…”) | |
| E3 | Wyślij bardzo długą wiadomość (kilka ekranów); przewiń kółkiem nad dymkiem | widać całą wiadomość; jeden ruch kółka = kilka linii | |
| E4 | Zaznacz myszą fragment wiadomości, **Ctrl+C**, wklej w Notatniku; prawy przycisk → **Kopiuj całą wiadomość** | wklejony dokładnie zaznaczony fragment / cała treść | |
| E5 | Windows: **Ustawienia → Ekran → Skala 150%** (jeśli możliwe), uruchom program | okna ostre, nic nie ucięte | |

## F. Kopia zapasowa

| # | Krok | Oczekiwany wynik | Wynik |
|---|---|---|---|
| F1 | A: **Ustawienia → Zapisz kopię zapasową…**, hasło 12+ znaków, zapis w Dokumentach | plik `necris-kopia-….snz`; okno nie „zawiesza się” (kilka sekund) | |
| F2 | A: zamknij program; zmień nazwę folderu `%APPDATA%\Necris` na `Necris-stary`; uruchom program → **Mam kopię zapasową** | okno odtwarzania | |
| F3 | Podaj **złe** hasło kopii | „Nieprawidłowe hasło kopii…”; nic się nie psuje | |
| F4 | Podaj dobre hasło kopii i nowe hasło programu → **Odtwórz konto** | ten sam kod, kontakty, historia z plikami i zdjęciem profilu | |
| F5 | B pisze do A | A dostaje wiadomość (konto działa dalej) | |
| F6 | Sprzątanie: usuń `Necris-stary` | – | |

## G. Ślady na dysku

| # | Krok | Oczekiwany wynik | Wynik |
|---|---|---|---|
| G1 | Otwórz `%APPDATA%\Necris` | tylko `client.db` (i ewentualnie pliki SQLite `-wal`/`-shm` przy włączonym programie) | |
| G2 | Na VPS: `docker compose logs --tail 200` w folderze `deploy` | brak adresów IP Twojego domu i brak treści wiadomości | |

## H. Przejście z wersji „Komunikator” (raz, po aktualizacji)

| # | Krok | Oczekiwany wynik | Wynik |
|---|---|---|---|
| H1 | Na komputerze ze starym kontem (`%APPDATA%\Komunikator`) uruchom nowy `Necris.exe` | okno logowania (nie zakładania konta); po haśle te same kontakty i rozmowy; folder nazywa się teraz `Necris` | |
| H2 | Pasek zadań i plik `Necris.exe` w Eksploratorze | nowa ikona (N w złotym pierścieniu); przy nieprzeczytanych czerwona kropka | |
