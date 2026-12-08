# Necris – komunikator E2E

Komunikator z szyfrowaniem end-to-end, nastawiony na prywatność. Projekt inżynierski.

## Uruchomienie gotowego programu (Windows 10/11)

1. **Pobierz [`Necris.exe`](https://github.com/sierdza/Necris/releases/latest/download/Necris.exe)**
   (najnowsza wersja, wszystkie wersje: [Releases](https://github.com/sierdza/Necris/releases))
   i przenieś go np. na Pulpit. Program nie wymaga instalacji.
2. **Uruchom go dwuklikiem.** Przy pierwszym uruchomieniu Windows pokaże okno
   **„System Windows ochronił Twój komputer”**: kliknij **Więcej informacji** → **Uruchom mimo to**
   (program nie ma płatnego podpisu Microsoftu).
3. **Załóż konto**: wpisz adres serwera (np. `https://komunikator.example.pl`), hasło
   (co najmniej 8 znaków) i kliknij **Utwórz konto**. Hasła **nie da się odzyskać**.
4. **Dodaj kontakt**: jedna osoba włącza **Ustawienia → Włącz kod na 24 h → Kopiuj** i przekazuje kod,
   druga klika **+ Dodaj kontakt** i wkleja go.

Dane konta (zaszyfrowane) leżą w `%APPDATA%\Necris\client.db`. Kopię zapasową zrobisz w
**Ustawienia → Zapisz kopię zapasową…**.

Więcej:
- [Instrukcja użytkownika](docs/10-instrukcja-uzytkownika.md) – wszystkie funkcje krok po kroku.
- [Serwer na VPS](docs/09-serwer-vps.md) – jak postawić własny serwer z HTTPS.
- [Dokumentacja projektu](docs/README.md).

## Budowa `Necris.exe` ze źródeł

Na Windows z Pythonem 3.12, w folderze pobranego projektu:

```powershell
pip install -e ".[client,build]"
```

```powershell
python -m tools.build_exe
```

Wynik: `dist\Necris.exe`.

## macOS (Mac z procesorem Apple M1 i nowszym)

1. **Pobierz [`Necris-macOS.zip`](https://github.com/sierdza/Necris/releases/latest/download/Necris-macOS.zip)**,
   rozpakuj go dwuklikiem i przeciągnij `Necris.app` do folderu **Aplikacje**.
2. **Pierwsze uruchomienie:** program nie ma podpisu Apple, więc macOS go zablokuje. Kliknij
   **Gotowe**, otwórz **Ustawienia systemowe → Prywatność i ochrona**, przewiń w dół i przy Necris
   kliknij **Otwórz mimo to**, a potem potwierdź hasłem. Robisz to tylko raz.
3. Jeśli macOS pisze, że program „jest uszkodzony”, wpisz w Terminalu i uruchom go ponownie:

   ```bash
   xattr -dr com.apple.quarantine /Applications/Necris.app
   ```

Dalej tak samo jak na Windows: załóż konto i dodaj kontakt. Dane konta leżą w
`~/Library/Application Support/Necris/client.db`.

Budowa ze źródeł na Macu (Python 3.12 z python.org albo Homebrew):

```bash
git clone https://github.com/sierdza/Necris.git
```

```bash
cd Necris
```

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install ".[client,build]"
```

```bash
python -m tools.build_exe
```

Wynik: `dist/Necris.app`. Gotowa paczka z wydania działa tylko na Macach z procesorem Apple M.
Na Macu z procesorem Intel zbuduj ją sam powyższymi poleceniami (nie było to testowane).

## Klient na Linuxie (Ubuntu i inne)

Potrzebny jest Python 3.12 lub nowszy (Ubuntu 24.04 ma go od razu). Na Ubuntu i Debianie
zainstaluj Pythona, Gita i biblioteki, których wymaga Qt:

```bash
sudo apt install python3 python3-venv git libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 libpulse0
```

Na innych dystrybucjach zainstaluj odpowiedniki tych pakietów (`dnf`, `pacman` itd.).
Na zwykłym pulpicie większość z nich jest już zainstalowana.

Pobierz projekt i przygotuj środowisko:

```bash
git clone https://github.com/sierdza/Necris.git
```

```bash
cd Necris
```

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install ".[client,build]"
```

Zbuduj jeden plik wykonywalny:

```bash
python -m tools.build_exe
```

Wynik: `dist/Necris` (ok. 90 MB). Uruchom go poleceniem `./dist/Necris` albo dwuklikiem.
Plik zadziała na tej samej dystrybucji lub nowszej, bo nie uruchomi się na systemie
ze starszą biblioteką glibc niż ta, na której go zbudowano.

Bez budowania możesz też uruchomić klienta wprost ze źródeł: `python -m client`
(przy włączonym środowisku `.venv`).

Dane konta leżą w `~/.local/share/Necris/client.db`.
