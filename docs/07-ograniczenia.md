# 07 – Ograniczenia i kierunki rozwoju

Ograniczenia są **świadome** – wynikają z zakresu pracy inżynierskiej i decyzji opisanych
w [06 – Decyzje](06-decyzje.md). Przy każdym jest możliwe rozszerzenie.

## Bezpieczeństwo

| Ograniczenie | Skutek | Możliwe rozszerzenie |
|---|---|---|
| Brak forward secrecy | wyciek klucza prywatnego pozwala odczytać wcześniej przechwycone wiadomości | Double Ratchet (jak Signal) – zmiana kluczy z każdą wiadomością |
| Serwer widzi metadane: kto do kogo, kiedy, ile danych | serwer może zbudować graf kontaktów | „sealed sender” (ukrycie nadawcy), wypełnianie paczek do stałych rozmiarów |
| Serwer widzi IP w trakcie połączenia (choć go nie zapisuje) | operator może je podsłuchać na żywo | łączenie przez Tor |
| Limit wysyłek dotyczy jednego ID | można go obejść, tworząc wiele ID | proof-of-work przy wysyłce |
| Ochrona przed powtórką i limity w pamięci | resetują się po restarcie serwera | zapis w bazie (niepotrzebny – stare zapytania i tak są przeterminowane) |
| Nieuczciwy serwer może nie doręczyć wiadomości | nadawca widzi tylko „wysłano” | brak praktycznej obrony w architekturze z jednym serwerem |
| Brak ochrony przed złośliwym oprogramowaniem na komputerze użytkownika | keylogger przechwyci hasło | poza zakresem (system operacyjny) |

## Funkcjonalność

| Ograniczenie | Możliwe rozszerzenie |
|---|---|
| Tylko Windows | PySide6 działa też na Linux/macOS – głównie testy i paczki instalacyjne |
| Tylko rozmowy 1 na 1 | grupy (wymagają osobnego schematu kluczy) |
| Jedno ID na jednym komputerze naraz | synchronizacja kluczy między urządzeniami |
| Kanał WebSocket mówi tylko „masz paczkę”, a samą paczkę klient pobiera osobnym zapytaniem (świadomie, D-94) | – |
| Zegar komputera musi być dokładny do 5 minut | komunikat w aplikacji; ewentualnie pobieranie czasu z serwera |
| Zgubione potwierdzenie „dostarczono” nie jest ponawiane | kolejka potwierdzeń |
| Brak dymków Windows i działania w tle po zamknięciu okna (świadomie, D-46) | ikona w zasobniku; dymek bez treści, jeśli użytkownik go włączy |
| Jedno konto na komputerze (jeden plik bazy na użytkownika Windows) | wybór pliku konta przy starcie; dziś: zmienna `MESSENGER_DATA_DIR` |
| Okno na chwilę (ok. 0,4 s) nie reaguje po wpisaniu hasła | wyliczanie klucza w osobnym wątku (D-44) |
| Wiadomość z plikami do 20 MB; cała w jednej paczce i w pamięci (D-100) | dzielenie na części, wysyłanie strumieniowe |
| Pliki zajmują miejsce w bazie, dopóki rozmowa nie zostanie usunięta | usuwanie pojedynczych plików, limit wielkości bazy |
| Profil dociera tylko do kontaktów po pierwszej wymianie wiadomości (D-54) | wysyłanie profilu razem z pierwszą wiadomością |
| Nazwa z profilu nie jest sprawdzana – każdy może nazwać się „Bank” (D-57) | ostrzeżenie, gdy nazwa przypomina inny kontakt |
| Podgląd tylko dla PNG, JPEG, GIF, BMP i WebP; animowany jest tylko GIF (animowany WebP – pierwsza klatka) | animowany WebP i APNG |
| Kanał powiadomień (WebSocket, D-94) może rzadko utknąć przy otwieraniu: gdy serwer nie odpowie w 10 s, biblioteka `websockets` przy sprzątaniu czeka bez końca na swój wątek. Okno działa dalej, a wiadomości przychodzą przez zapasową synchronizację co 30 s (D-96), ale „od razu” wraca dopiero po ponownym uruchomieniu programu. Zaobserwowane raz w pełnym przebiegu testów (`test_conversation_works_over_https`, 7.12.2026); 40 kolejnych prób bez błędu | własny limit czasu otwierania kanału i porzucenie nieudanej próby; test z serwerem, który nie odpowiada |
| Strzałki w oknie podglądu chodzą tylko po jednej rozmowie; nie ma obracania zdjęć ani pokazu slajdów (D-113) | obracanie, pokaz slajdów, galeria wszystkich zdjęć rozmowy |
| Film gra w osobnym oknie, nie w samym dymku (D-104) | odtwarzanie w dymku |
| Filmy i dźwięki tylko w formatach rozpoznawanych po treści (MP4/MOV/M4V, WebM/MKV, MP3, AAC/M4A, OGG, WAV, FLAC); inne – zwykły plik (D-103) | więcej formatów (AVI, WMA) |
| Filmy, dźwięki i GIF-y od nieznajomych to zwykłe pliki, dopóki nie przyjmiesz prośby (D-109) | – (z założenia) |
| Dekoder FFmpeg to duży kod napisany w C – błąd w nim mógłby pozwolić na atak plikiem od **kontaktu** | aktualizacje PySide6; dekodowanie w osobnym procesie |
| Nie ma nagrywania wiadomości głosowych | nagrywanie z mikrofonu |
| Kopia zapasowa robiona ręcznie; nie ma przypomnień ani kopii automatycznych | przypomnienie co jakiś czas, kopia w wybranym folderze |
| Kopia to stan z chwili zapisu; wiadomości z późniejszych dni (już odebrane ze serwera) w niej nie ma | częstsze kopie; kopia przyrostowa |
| Konto odtworzone na dwóch komputerach działa na obu, a wiadomość dostaje ten, który zsynchronizuje się pierwszy (tylko ostrzeżenie, D-72) | rejestracja urządzeń na serwerze, synchronizacja między nimi |
| Hasła kopii nie da się odzyskać | – (z założenia; tak jak hasła bazy) |

## Weryfikacja

| Ograniczenie | Plan |
|---|---|
| Testy automatyczne działają na Windows Server i Linux (GitHub Actions), ale nie na domowym Windows 10/11 | ręczna lista kontrolna [11](11-test-reczny-windows.md), wykonywana przed każdym wydaniem |
| Testy mutacyjne wykonane ręcznie dla wybranych zabezpieczeń | narzędzie `mutmut` dla całego kodu |

## Wdrożenie i dystrybucja

| Ograniczenie | Możliwe rozszerzenie |
|---|---|
| `Necris.exe` bez podpisu cyfrowego – Windows ostrzega „Nieznany wydawca” (D-86) | certyfikat podpisu kodu (kilkaset zł rocznie) albo Microsoft Store |
| Plik do pobrania tylko z artefaktów GitHub Actions (wygasają po 30 dniach, wymagają konta z dostępem do repozytorium) | wydania (Releases) na GitHubie lub prosta strona do pobierania |
| Brak automatycznych aktualizacji aplikacji | sprawdzanie nowej wersji przy starcie |
| `Necris.exe` jest większy o biblioteki FFmpeg (filmy i dźwięki, D-110) | wersja „folder z plikami” albo instalator |
| Pierwsze uruchomienie `.exe` trwa kilka sekund dłużej (rozpakowanie do folderu tymczasowego) | wersja „folder z plikami” albo instalator |
| Jeden serwer na jednym VPS – awaria VPS zatrzymuje doręczanie (wiadomości czekają u nadawców) | drugi serwer zapasowy; monitoring |
| Firma hostingowa ma fizyczny dostęp do VPS | widzi tylko szyfrogramy E2E i metadane; własny serwer w domu |
