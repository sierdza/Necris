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

Na Windows z Pythonem 3.12:

```powershell
pip install -e ".[client,build]"
```

```powershell
python -m tools.build_exe
```

Wynik: `dist\Necris.exe`.

## Nowe wydanie

Wypchnięcie tagu `v*` uruchamia CI: testy, budowę i test samoczynny `Necris.exe`, a na końcu
utworzenie wydania z tym plikiem. To samo bez tagu: **Actions → Testy → Run workflow**,
w polu wersji wpisz np. `v1.1`.

```powershell
git tag v1.0
```

```powershell
git push origin v1.0
```
