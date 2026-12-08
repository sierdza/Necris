# Dokumentacja techniczna

Dokumentacja komunikatora E2E – do obrony pracy inżynierskiej i dla recenzenta.
Opisuje **co** zbudowaliśmy, **gdzie** to jest w kodzie i **dlaczego** właśnie tak.

> Stan na: etap 11 – wszystko zbudowane (serwer, logika klienta, okna, pliki i profil, kopia zapasowa, `Necris.exe`, wdrożenie na VPS), a po uwagach z używania: nazwa Necris i logo, wiadomości od razu przez WebSocket, nowy widok rozmowy, kilka plików w wiadomości, filmy, dźwięki i GIF-y odtwarzane w aplikacji, okno podglądu zdjęć i filmów (etap 11). Czeka ręczny test na zwykłym Windows 10/11 i aktualizacja serwera na VPS.
> Dokumentacja jest aktualizowana na końcu każdego etapu.

## Jak czytać

| Jeśli chcesz… | Czytaj |
|---|---|
| zrozumieć całość w 5 minut | [01 – Architektura](01-architektura.md) |
| wiedzieć, jak działa szyfrowanie i skąd się biorą klucze | [02 – Kryptografia](02-kryptografia.md) |
| poznać komunikację klient–serwer (API, format wiadomości) | [03 – Protokół](03-protokol.md) |
| ocenić bezpieczeństwo: przed czym chronimy, a przed czym nie | [04 – Model zagrożeń](04-bezpieczenstwo.md) |
| sprawdzić, jak to przetestowano i gdzie są dowody | [05 – Testy](05-testy.md) |
| poznać historię decyzji projektowych z uzasadnieniem | [06 – Decyzje](06-decyzje.md) |
| znać świadome ograniczenia i kierunki rozwoju | [07 – Ograniczenia](07-ograniczenia.md) |
| przygotować się do pytań komisji | [08 – Pytania na obronę](08-pytania-na-obrone.md) |
| postawić serwer w internecie (VPS z domeną, HTTPS) | [09 – Serwer na VPS](09-serwer-vps.md) |
| używać aplikacji (pobranie `.exe`, konto, kopia zapasowa) | [10 – Instrukcja użytkownika](10-instrukcja-uzytkownika.md) |
| sprawdzić aplikację ręcznie na zwykłym Windows | [11 – Test ręczny na Windows](11-test-reczny-windows.md) |
| zobaczyć na rysunkach, jak szyfrowanie działa w całej aplikacji | [12 – Szyfrowanie w skrócie](12-szyfrowanie-w-skrocie.md) |

Dokumenty procesu (wymagania i plan) leżą w katalogu głównym:
[intent.md](../intent.md) (pomysł) → [spec.md](../spec.md) (wymagania) → [plan.md](../plan.md) (plan budowy).

## Mapa repozytorium

```
common/            kod wspólny dla klienta i serwera
  identity.py      tożsamość: para kluczy, ID użytkownika, odcisk klucza
  crypto.py        szyfrowanie paczek (Box) i podpisy (Ed25519)
  protocol.py      podpisywanie zapytań HTTP, limity rozmiaru paczek
  shortcode.py     krótkie kody kontaktu (12 znaków)
  messages.py      format wiadomości wewnątrz zaszyfrowanej paczki (JSON)
server/            serwer pośredniczący (FastAPI + SQLite)
  app.py           endpointy HTTP, kanał WebSocket /ws (sygnał nowej paczki), limity
  store.py         baza paczek i krótkich kodów, usuwanie po 24 h
  limits.py        limit wysyłek na minutę, ochrona przed powtórzeniem zapytań
  logs.py          filtr logów: bez połączeń WebSocket i bez adresów IP
  __main__.py      uruchamianie: python -m server (bez logowania adresów IP)
client/core/       logika klienta (bez okien)
  storage.py       zaszyfrowana baza lokalna (hasło → Argon2id → SecretBox)
  api.py           klient HTTP serwera (podpisane zapytania, otwarcie kanału WebSocket)
  push.py          wątek nasłuchujący kanału WebSocket, ponowne łączenie
  messenger.py     kontakty, prośby, blokowanie, wysyłka, odbiór, potwierdzenia
  session.py       utworzenie konta, odblokowanie hasłem, odtworzenie z kopii
  backup.py        kopia zapasowa całego konta w pliku .snz (zapis i odtworzenie)
  media.py         rozpoznanie filmów i dźwięków po treści, zapis długości „0:42”
  config.py        miejsce bazy (%APPDATA%\Necris, przeniesienie z dawnego „Komunikator”), zasada https://, stałe
client/gui/        okna PySide6
  start_window.py  okno startowe: pierwsze uruchomienie albo hasło
  main_window.py   okno główne: panel boczny, rozmowa, prośby, synchronizacja
  dialogs.py       dodaj kontakt, ustawienia, odcisk, nazwa, profil, kopia zapasowa
  conversation.py  widok rozmowy: dymki z zaznaczanym tekstem i przyciskami plików
  staged.py        pliki czekające nad polem tekstowym do wysłania
  theme.py         jasny i ciemny wygląd
  images.py        bezpieczne odczytywanie obrazków, awatary, animowane GIF-y
  media.py         sonda (klatka, długość), odtwarzacz dźwięku w dymku, jedno nagranie naraz
  media_viewer.py  okno podglądu: zdjęcia z powiększaniem, GIF-y, filmy, strzałki ← / →
  media_samples.py małe klipy MP4/WebM/MP3/GIF do testów i testu samoczynnego .exe
  worker.py        wątek roboczy do zapytań sieciowych (okno się nie zawiesza)
  texts.py         wszystkie teksty interfejsu i komunikaty błędów po polsku
  widgets.py       skracane napisy „…”, minimalny rozmiar okna dopasowany do treści
  icons.py         logo Necris rysowane w kodzie, wersja z czerwoną kropką
  app.py           uruchomienie: okno startowe → okno główne
  self_test.py     test samoczynny spakowanego programu (Necris.exe --self-test)
client/__main__.py uruchamianie: python -m client (albo test samoczynny)
tools/             budowa Necris.exe (PyInstaller) z ikoną .ico
Dockerfile         obraz serwera do Dockera
deploy/            serwer na VPS: docker-compose.yml, Caddyfile (HTTPS), .env.example
tests/             testy automatyczne (pytest) – opis w 05-testy.md
.github/workflows/ testy na Windows i Linux, test Dockera, budowa Necris.exe (GitHub Actions)
```

## Liczby (etap 11)

| | |
|---|---|
| Kod produkcyjny | ok. 7900 linii Pythona w 43 plikach (+ `Dockerfile`, `deploy/`) |
| Testy | 682 przypadki testowe (478 funkcji, część z parametrami); 3 testy Dockera uruchamiane w osobnym zadaniu CI |
| Czas wszystkich testów | ok. 50 s |
| `Necris.exe` | jeden plik, ok. 64 MB (51 MB przed etapem 10 – doszły biblioteki FFmpeg); obraz serwera Dockera 214 MB |
| Zależności | PyNaCl, FastAPI, Uvicorn, httpx, websockets, PySide6 (+ pytest, pytest-qt, ruff, pre-commit, trustme; do budowy PyInstaller) |
