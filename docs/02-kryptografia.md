# 02 – Kryptografia

**Zasada nadrzędna:** nie projektujemy własnych algorytmów. Używamy wyłącznie gotowych,
sprawdzonych konstrukcji z biblioteki **PyNaCl** (nakładka na libsodium). Nasza praca polega na
ich poprawnym złożeniu i przetestowaniu.

## Przegląd

| Do czego | Konstrukcja | Gdzie |
|---|---|---|
| Tożsamość, podpisy | Ed25519 | `common/identity.py`, `common/crypto.py` |
| Szyfrowanie wiadomości | Box = X25519 + XSalsa20-Poly1305 | `common/crypto.py` |
| ID, odcisk, krótki kod, indeksy | BLAKE2b (z parametrem `person`) | `common/identity.py`, `common/shortcode.py`, `client/core/storage.py` |
| Hasło → klucz bazy lokalnej | Argon2id | `client/core/storage.py` |
| Szyfrowanie bazy lokalnej | SecretBox = XSalsa20-Poly1305 | `client/core/storage.py` |
| Skrót treści zapytania | SHA-256 | `common/protocol.py` |

## 1. Tożsamość i ID użytkownika

- Przy pierwszym uruchomieniu klient generuje **parę kluczy Ed25519** (`Identity.generate()`).
- Klucz do szyfrowania (X25519) jest **wyliczany z klucza Ed25519** (`to_curve25519_private_key`).
  Jedna para kluczy wystarcza więc do podpisów i szyfrowania.
- **ID = klucz publiczny Ed25519** (32 bajty) + 2 bajty sumy kontrolnej BLAKE2b, zapisane w base32
  małymi literami bez znaków `=` → **55 znaków**, np.
  `62f425eiud7yk3xi45cnr7bdrax3qjscr4ounfpfvbycdsf4r46qicq`.

**Dlaczego ID to klucz?** Znając czyjeś ID, od razu można do tej osoby szyfrować i sprawdzać jej
podpisy. Serwer nie musi prowadzić „książki kluczy”, więc nie może też podsunąć fałszywego
klucza. Podszywająca się osoba miałaby po prostu *inne* ID.

**Dlaczego suma kontrolna?** ID przepisuje się lub wkleja ręcznie. Bez sumy literówka dałaby
inne, poprawne z pozoru ID i wiadomość trafiłaby donikąd. Suma 16-bitowa wykrywa literówkę
z prawdopodobieństwem 65535/65536 (test: `test_typo_in_id_is_detected` sprawdza każdą pozycję).

## 2. Odcisk klucza

`fingerprint(user_id)` → 10 bajtów BLAKE2b, zapisane jako 5 grup po 4 znaki szesnastkowe, np.
`0965 CB00 6DF6 4346 23A0`. Służy do porównania „na głos” lub na kartce, że ID kontaktu
naprawdę należy do tej osoby (opcjonalna weryfikacja ze `spec.md`).

## 3. Krótki kod kontaktu

`short_code(user_id)` → pierwsze **60 bitów** BLAKE2b z klucza publicznego, 12 znaków base32,
wyświetlane jako `XXXX-XXXX-XXXX`.

- Serwer przechowuje parę kod → ID przez 24 h (`PUT /codes`), ale **sam wylicza kod z ID
  zgłaszającego** – nie da się zarejestrować kodu cudzego ID.
- Klient po pobraniu ID **przelicza kod i porównuje** (`code_matches()`). Nieuczciwy serwer, żeby
  podmienić kontakt, musiałby znaleźć klucz o tych samych 60 bitach skrótu – ok. 2⁶⁰ prób.
- Kod zawiera tylko informację publiczną (skrót klucza publicznego). Nie daje możliwości
  podpisywania ani odszyfrowywania – do tego potrzebny jest klucz prywatny, który nie opuszcza
  komputera użytkownika.

## 4. Szyfrowanie wiadomości

`encrypt(nadawca, id_odbiorcy, treść)` używa **Box**:
- uzgodnienie klucza X25519 między kluczem prywatnym nadawcy a publicznym odbiorcy,
- szyfrowanie XSalsa20 i uwierzytelnienie Poly1305,
- **losowy 24-bajtowy nonce** dla każdej paczki (generowany przez bibliotekę).

Właściwości (każda ma test w `tests/test_crypto.py`):
| Właściwość | Test |
|---|---|
| tylko adresat odczyta | `test_third_party_cannot_read_the_message` |
| adresat ma pewność, kto jest nadawcą | `test_impersonating_the_sender_is_detected` |
| zmiana choćby bitu jest wykrywana | `test_tampering_in_transit_is_detected` |
| ta sama treść → inny szyfrogram | `test_same_plaintext_produces_different_ciphertexts` |

Najmniejsza możliwa paczka to 40 bajtów (24 nonce + 16 znacznik Poly1305) – serwer odrzuca
mniejsze jako na pewno niepoprawne (`MIN_PACKET_SIZE`, test
`test_min_packet_size_equals_an_encrypted_empty_message`).

## 5. Podpisy zapytań do serwera

Nie ma kont ani haseł na serwerze. Każde zapytanie jest podpisane kluczem Ed25519 użytkownika.
Szczegóły (co dokładnie jest podpisywane i jak serwer odrzuca powtórki): [03 – Protokół](03-protokol.md#podpisywanie-zapytań).

## 6. Baza lokalna klienta

1. Hasło użytkownika → **Argon2id** (poziom „moderate”: 256 MB pamięci, ok. 0,4 s) → 64 bajty.
2. Pierwsze 32 bajty: klucz **SecretBox**, którym szyfrowany jest każdy rekord (klucz prywatny,
   kontakty, wiadomości, adres serwera).
3. Kolejne 32 bajty: klucz do **indeksów** – zamiast ID kontaktu w kolumnie wyszukiwania leży
   `BLAKE2b(ID, klucz=indeksowy)`. Pozwala to znaleźć rozmowę bez odszyfrowywania całej bazy,
   a plik nie zdradza, z kim użytkownik pisze.
4. Sól Argon2id (16 losowych bajtów) i parametry kosztu są zapisane jawnie – to standard,
   nie są tajemnicą.

**Dlaczego Argon2id i dlaczego powoli?** Złodziej pliku bazy może próbować zgadywać hasło.
Każda próba kosztuje go tyle samo czasu i pamięci co nas przy logowaniu. 0,4 s jest niezauważalne
dla użytkownika, a spowalnia zgadywanie (decyzja D-32 w [06 – Decyzje](06-decyzje.md)).

## 7. Rozdzielenie zastosowań skrótów

Każde użycie BLAKE2b ma inny parametr `person` (`messenger-id`, `messenger-fp`,
`messenger-code`, `peer`, `message`). To standardowa technika separacji domen: skrót policzony do
jednego celu nie może zostać pomylony ani podstawiony w innym.

## 8. Kopia zapasowa

1. Hasło kopii (co najmniej 12 znaków, inne niż hasło bazy) → **Argon2id** na poziomie
   „sensitive”: 1 GB pamięci i ok. 3 s → 32-bajtowy klucz. To 4 razy więcej pamięci i kilka razy
   więcej czasu niż przy bazie (D-70). Kopia jest plikiem, który łatwo zgubić albo wysłać w złe
   miejsce, więc zgadywanie jej hasła ma być droższe.
2. Treść szyfruje **secretstream XChaCha20-Poly1305** z PyNaCl (libsodium). Zaszyfrowany jest
   ciąg kawałków; każdy ma własny znacznik uwierzytelnienia i numer w strumieniu, a ostatni ma
   znacznik końca (`TAG_FINAL`). Dzięki temu (D-75):
   - zmiana choćby jednego bajtu jest wykryta (jak przy SecretBox),
   - zamiana kolejności kawałków jest wykryta,
   - **ucięcie pliku** jest wykryte – brakuje kawałka ze znacznikiem końca,
   - kopia na kilkaset MB nie musi mieścić się w pamięci naraz.
3. Jawny nagłówek: znacznik formatu `SNZ-BACKUP`, wersja, sól, koszt Argon2id i nagłówek strumienia.
   Cały nagłówek jest dołączany do każdego kawałka jako „dane dodatkowe” (AD), więc też nie da się
   go zmienić bez wykrycia.
4. Koszt Argon2id odczytany z pliku jest przycinany: najwyżej poziom „sensitive” (D-76). Inaczej
   spreparowany plik mógłby kazać aplikacji zająć np. 64 GB pamięci.

Złe hasło i zmieniony początek pliku dają ten sam komunikat („Nieprawidłowe hasło kopii albo plik
został zmieniony”) – kryptograficznie nie da się ich odróżnić, i to jest zamierzone (D-80).

## Czego świadomie NIE ma

- **Forward secrecy** (zmiana kluczy co wiadomość, jak w Signalu – Double Ratchet). Wyciek klucza
  prywatnego pozwala odczytać przechwycone wcześniej wiadomości. Opisane w [07 – Ograniczenia](07-ograniczenia.md).
- **Ukrywania długości wiadomości** (padding). Serwer widzi rozmiar paczki.
