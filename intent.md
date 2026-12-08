# Opis pomysłu (intent)

## Co budujemy

Komunikator z szyfrowaniem end-to-end, nastawiony maksymalnie na prywatność.
Składa się z dwóch części:
- **serwera**, który tylko przekazuje zaszyfrowane wiadomości i trzyma je chwilowo,
- **klienta** – aplikacji na komputer, która wysyła i odbiera wiadomości.

## Dla kogo

Dla osób, które nie ufają obecnym komunikatorom i uważają je za niewystarczające.

## Przed czym chroni

- przed wyciekiem treści wiadomości,
- przed niepewną, podsłuchiwaną lub podrabianą komunikacją.

## Najważniejsze założenia

1. **Żadnych danych osobowych.** Brak maila, nicku, numeru telefonu ani czegokolwiek, co pozwala powiązać użytkownika z konkretną osobą.
2. **Losowe ID.** Przy pierwszym uruchomieniu klient losuje użytkownikowi identyfikator. To jedyne, co go wyróżnia.
3. **Serwer wie minimum.** Serwer wie tylko tyle, że użytkownik o danym ID chce przekazać paczki danych użytkownikowi o innym ID. Treści nie zna.
4. **Wiadomości żyją najwyżej 24 godziny.** Jeśli odbiorca nie odbierze wiadomości w ciągu 24 h, serwer ją usuwa.
5. **Tylko komputer.** Klient to aplikacja desktopowa. Nie ma wersji na telefon ani w przeglądarce.
6. **Minimalizm.** Klient ma być lekki i prosty, bez zbędnych funkcji.

## Czego nie chcemy

- zbędnych funkcji i ciężkiego, rozbudowanego klienta,
- aplikacji mobilnej i wersji przeglądarkowej,
- zbierania jakichkolwiek danych o użytkownikach.
