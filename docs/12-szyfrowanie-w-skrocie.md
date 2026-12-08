# 12 – Szyfrowanie w skrócie (obrazkowo)

Ta strona pokazuje na rysunkach, **gdzie i czym** Necris szyfruje dane, od chwili napisania
wiadomości do jej odczytania, a także w bazie na dysku i w kopii zapasowej. Szczegóły techniczne
są w [02 – Kryptografia](02-kryptografia.md) i [03 – Protokół](03-protokol.md).

Wszystko robią gotowe funkcje biblioteki **PyNaCl** (libsodium). Nie ma tu własnej kryptografii.

## 1. Trzy „sejfy” w jednym obrazku

```mermaid
flowchart LR
    subgraph A["💻 Komputer Ali"]
        A_DB[("🔒 baza client.db<br/>SecretBox<br/>(klucz z hasła Ali)")]
        A_APP["Necris"]
    end
    subgraph S["🌐 Serwer (VPS)"]
        S_DB[("paczki E2E<br/>(serwer ich nie otworzy)<br/>usuwane po odebraniu / 24 h")]
    end
    subgraph B["💻 Komputer Bartka"]
        B_APP["Necris"]
        B_DB[("🔒 baza client.db<br/>SecretBox<br/>(klucz z hasła Bartka)")]
    end
    A_DB <--> A_APP
    A_APP ==>|"🔐 HTTPS (TLS)<br/>wewnątrz: 🔒 paczka E2E (Box)"| S_DB
    S_DB ==>|"🔐 HTTPS (TLS)<br/>wewnątrz: 🔒 paczka E2E (Box)"| B_APP
    B_APP <--> B_DB
    A_DB -.->|"kopia zapasowa<br/>🔒 secretstream (hasło kopii)"| K[/"💾 plik .snz"/]
```

| Sejf | Kto ma klucz | Chroni przed |
|---|---|---|
| **E2E** – każda wiadomość (Box) | tylko nadawca i odbiorca | serwerem, firmą hostingową, każdym po drodze |
| **TLS** – połączenie z serwerem (HTTPS, Let's Encrypt) | aplikacja i serwer, na czas połączenia | podsłuchem w sieci (np. Wi-Fi w kawiarni) – ukrywa nawet to, *kto* pyta serwer |
| **Baza na dysku** (SecretBox) | tylko właściciel – klucz z hasła | złodziejem laptopa lub pliku `client.db` |
| **Kopia zapasowa** (secretstream) | tylko właściciel – klucz z hasła kopii | kimś, kto znajdzie pendrive'a albo plik w chmurze |

## 2. Klucze – skąd się biorą

Przy zakładaniu konta Necris losuje **jedną parę kluczy**. Wszystko inne z niej wynika albo
pochodzi z haseł.

```mermaid
flowchart TD
    R["🎲 losowanie przy zakładaniu konta"] --> SK["🔑 klucz prywatny Ed25519<br/>(nigdy nie opuszcza komputera)"]
    SK --> PK["klucz publiczny Ed25519"]
    PK --> ID["🪪 ID (55 znaków)<br/>= klucz publiczny + suma kontrolna"]
    PK --> KOD["krótki kod XXXX-XXXX-XXXX<br/>(skrót BLAKE2b, 60 bitów)"]
    PK --> FP["odcisk 0965 CB00 …<br/>(do porównania na głos)"]
    SK --> X["klucz X25519 – do szyfrowania"]
    SK --> SIG["podpisy Ed25519 – do zapytań"]

    H["🔤 hasło do bazy"] --> A2["Argon2id ~0,4 s, 256 MB"]
    A2 --> DBK["klucz bazy (SecretBox)"]
    A2 --> IDX["klucz indeksów (BLAKE2b)"]

    HK["🔤 hasło kopii (≥ 12 znaków)"] --> A3["Argon2id ~3 s, 1 GB"]
    A3 --> BK["klucz kopii (secretstream)"]
```

**ID to klucz publiczny.** Kto zna Twoje ID, może od razu szyfrować do Ciebie i sprawdzać Twoje
podpisy. Serwer nie prowadzi „książki kluczy”, więc nie może podsunąć fałszywego.

## 3. Wysłanie wiadomości – krok po kroku

Tak samo idzie tekst, pliki, zdjęcia, filmy, profil (nazwa + zdjęcie) i potwierdzenie
„dostarczono”: wszystko to jest treścią **wewnątrz** zaszyfrowanej paczki.

```mermaid
sequenceDiagram
    autonumber
    participant A as 💻 Ala
    participant S as 🌐 Serwer
    participant B as 💻 Bartek
    Note over A: treść + pliki → JSON
    Note over A: 🔒 Box(klucz prywatny Ali,<br/>klucz publiczny Bartka, losowy nonce)
    A->>S: POST /packets?to=Bartek<br/>✍️ podpis Ali · 🔐 TLS
    Note over S: sprawdza podpis, czas, powtórkę<br/>zapisuje 🔒 paczkę – nie umie jej otworzyć
    S-->>B: kanał WebSocket: tylko słowo „new”
    B->>S: GET /packets, GET /packets/{id}<br/>✍️ podpis Bartka · 🔐 TLS
    S-->>B: 🔒 paczka
    Note over B: 🔓 Box(klucz prywatny Bartka,<br/>klucz publiczny Ali)<br/>Poly1305: czy nic nie zmieniono i czy to Ala
    B->>S: DELETE /packets/{id} – serwer kasuje paczkę
    Note over B: zapis w bazie 🔒 SecretBox
    B->>S: 🔒 potwierdzenie „dostarczono” (też paczka E2E)
    S-->>A: 🔒 potwierdzenie
    Note over A: ✓✓ dostarczono
```

Co daje Box (każda właściwość ma test):

| Właściwość | Test |
|---|---|
| 👀 tylko Bartek przeczyta | `test_third_party_cannot_read_the_message` |
| 🪪 Bartek wie, że to na pewno Ala | `test_impersonating_the_sender_is_detected` |
| ✂️ zmiana choćby bitu jest wykryta | `test_tampering_in_transit_is_detected` |
| 🎲 ta sama treść = za każdym razem inny szyfrogram | `test_same_plaintext_produces_different_ciphertexts` |

## 4. Rozmowa z serwerem – bez kont i haseł

Serwer nie ma kont użytkowników. Każde zapytanie jest **podpisane** kluczem prywatnym:

```mermaid
flowchart LR
    Q["zapytanie<br/>metoda · ścieżka · czas · nonce · SHA-256 treści"] --> P["✍️ podpis Ed25519"]
    P --> H["nagłówki X-User-Id, X-Timestamp,<br/>X-Nonce, X-Signature"]
    H --> SRV{"🌐 serwer"}
    SRV -->|zły podpis| X1["❌ 401"]
    SRV -->|czas ±5 min przekroczony| X2["❌ odrzucone"]
    SRV -->|ten sam podpis drugi raz| X3["❌ powtórka"]
    SRV -->|wszystko się zgadza| OK["✅ wykonane"]
```

- Podsłuchanego zapytania nie da się przerobić, np. przekierować paczki do kogoś innego
  (`test_redirecting_a_signed_packet_to_another_recipient_is_rejected`), ani wysłać drugi raz
  (`test_replayed_request_is_rejected`).
- Kanał WebSocket (wiadomości „od razu”) otwiera się takim samym podpisanym zapytaniem i niesie
  **tylko** słowo `new`: bez nadawcy, rozmiaru i treści.

### Co widzi serwer, a czego nie

| ✅ Serwer widzi | ❌ Serwer nie widzi |
|---|---|
| ID odbiorcy paczki i ID tego, kto ją wysłał | treści wiadomości, nazw plików, zdjęć, filmów |
| rozmiar paczki i godzinę wysłania | nazwy i zdjęcia z profilu |
| że ktoś teraz korzysta z aplikacji | listy kontaktów, aliasów, historii rozmów |
| | haseł (nie ma ich na serwerze) |
| | adresów IP w logach (filtrowane, D-97) |

Paczka leży na serwerze najwyżej 24 h i znika zaraz po odebraniu.

## 5. Dane na Twoim dysku

```mermaid
flowchart TD
    PW["🔤 hasło przy starcie aplikacji"] --> ARG["Argon2id<br/>(celowo wolny: ~0,4 s i 256 MB<br/>– tyle samo kosztuje każda próba złodzieja)"]
    ARG --> K1["klucz SecretBox"]
    ARG --> K2["klucz indeksów"]
    K1 --> REC["🔒 każdy rekord osobno:<br/>klucz prywatny, kontakty, wiadomości,<br/>pliki, awatary, ustawienia"]
    K2 --> IX["🔒 kolumny wyszukiwania:<br/>BLAKE2b(ID kontaktu) zamiast ID<br/>– plik nie zdradza, z kim piszesz"]
    REC --> F[("client.db")]
    IX --> F
```

- Odebrane pliki zostają w zaszyfrowanej bazie. Na dysk w zwykłej postaci trafiają **tylko**
  przez „Zapisz jako…” (D-51).
- Zdjęcia, filmy, dźwięki i GIF-y są odszyfrowywane do pamięci i stamtąd wyświetlane
  i odtwarzane, bez plików tymczasowych (D-108).

## 6. Kopia zapasowa (.snz)

```mermaid
flowchart LR
    DB[("🔒 client.db")] -->|odszyfrowane w pamięci| ST["dane konta"]
    HK["🔤 hasło kopii"] --> A["Argon2id<br/>~3 s, 1 GB"]
    A --> K["klucz kopii"]
    ST --> C1["kawałek 1 🔒"]
    ST --> C2["kawałek 2 🔒"]
    ST --> CN["… ostatni kawałek 🔒 + znacznik KONIEC"]
    K --> C1 & C2 & CN
    C1 & C2 & CN --> FILE[/"💾 kopia.snz"/]
```

**secretstream** (XChaCha20-Poly1305) szyfruje kopię kawałkami. Dzięki temu wykryje:
- zmianę choćby jednego bajtu,
- zamianę kolejności kawałków,
- **ucięcie pliku**, bo zabraknie kawałka ze znacznikiem końca.

Hasło kopii jest inne niż hasło bazy i kosztuje zgadującego kilka razy więcej (D-70, D-75).
Złe hasło i zmieniony plik dają ten sam komunikat (D-80).

## 7. Czego to szyfrowanie nie robi

- **Brak „forward secrecy”.** Kto ukradnie klucz prywatny, odczyta też przechwycone wcześniej
  wiadomości. Signal zmienia klucze przy każdej wiadomości, Necris nie.
- **Długość paczki jest widoczna** dla serwera, bo wiadomości nie są dopełniane do stałego
  rozmiaru.
- **Złośliwy program na Twoim komputerze** (np. keylogger) widzi to samo co Ty. Żadne
  szyfrowanie przed tym nie chroni.

Pełna lista: [07 – Ograniczenia](07-ograniczenia.md).
