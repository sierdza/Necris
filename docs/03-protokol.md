# 03 – Protokół komunikacji

Klient i serwer rozmawiają przez HTTP(S). Dokumentację generowaną automatycznie przez FastAPI
widać po uruchomieniu serwera pod adresem `http://127.0.0.1:8000/docs`.

## Endpointy

| Metoda i ścieżka | Kto | Co robi | Odpowiedzi |
|---|---|---|---|
| `GET /health` | każdy | czy serwer działa | 200 |
| `POST /packets?to=<ID>` | nadawca | przyjmuje zaszyfrowaną paczkę (surowe bajty w treści) | 201, 400, 401, 413, 429, 507 |
| `GET /packets` | odbiorca | lista **moich** czekających paczek (bez treści) | 200, 401 |
| `GET /packets/{id}` | odbiorca | pobranie jednej paczki | 200, 401, 404 |
| `DELETE /packets/{id}` | odbiorca | potwierdzenie odbioru – paczka usuwana natychmiast | 204, 401, 404 |
| `PUT /codes` | właściciel | rejestruje (lub odnawia na 24 h) mój krótki kod | 200, 401, 409 |
| `GET /codes/{kod}` | każdy zalogowany | ID zarejestrowane pod kodem | 200, 400, 401, 404 |
| `GET /ws` (WebSocket, etap 9) | odbiorca | kanał powiadomień: serwer wysyła tylko słowo `new`, gdy przyjdzie paczka dla mnie | 101; zamknięcie 1008 (zły podpis, klient coś wysłał), 1013 (za dużo połączeń) |

Kody błędów: 400 – złe dane; 401 – brak/zły podpis lub powtórka; 404 – nie ma (albo nie
Twoje); 409 – kolizja kodu (praktycznie niemożliwa); 413 – paczka za duża; 429 – za szybko;
507 – skrzynka adresata pełna.

**Cudza paczka zwraca 404, a nie 403.** Odpowiedź „brak dostępu” zdradzałaby, że paczka o tym ID
istnieje. (decyzja D-24)

Kod: `server/app.py` (serwer), `client/core/api.py` (klient).

## Podpisywanie zapytań

Każde zapytanie poza `/health` ma 4 nagłówki:

| Nagłówek | Zawartość |
|---|---|
| `X-User-Id` | ID nadawcy zapytania |
| `X-Timestamp` | czas w sekundach (Unix) |
| `X-Nonce` | 16 losowych bajtów (hex), inne w każdym zapytaniu |
| `X-Signature` | podpis Ed25519 (hex) |

Podpisywane są bajty (`common/protocol.py` → `signing_payload()`):
```
messenger-v1
<METODA>
<ścieżka z parametrami, np. /packets?to=abc...>
<czas>
<nonce>
<SHA-256 treści, hex>
```

Serwer (`verify_request()` + `authenticate()`):
1. sprawdza, czy są wszystkie nagłówki i czy ID jest poprawne,
2. odrzuca zapytanie, jeśli czas różni się od zegara serwera o **więcej niż 5 minut**,
3. sprawdza podpis kluczem wyliczonym z `X-User-Id`,
4. odrzuca **powtórkę** – pamięta podpisy z ostatnich 10 minut (`server/limits.py` → `ReplayGuard`).

Dzięki temu podsłuchanego zapytania nie da się ani zmienić (np. przekierować paczki do innego
adresata – test `test_redirecting_a_signed_packet_to_another_recipient_is_rejected`), ani wysłać
ponownie (`test_replayed_request_is_rejected`).

**Po co nonce?** Podpisy Ed25519 są deterministyczne. Bez losowego elementu dwa identyczne
zapytania w tej samej sekundzie (np. dwa odpytania listy paczek) miałyby identyczny podpis
i drugie zostałoby odrzucone jako powtórka. (decyzja D-23)

## Format wiadomości (wewnątrz zaszyfrowanej paczki)

Po odszyfrowaniu paczka to dokument JSON (`common/messages.py`):

```json
{"v": 1, "id": "<32 znaki hex>", "sent_at": 1796229082.55, "type": "text", "text": "Cześć!"}
{"v": 1, "id": "<32 znaki hex>", "sent_at": 1796229090.10, "type": "receipt", "for": "<id wiadomości>"}
{"v": 1, "id": "…", "sent_at": …, "type": "file", "name": "umowa.pdf", "mime": "application/pdf", "data": "<base64>"}
{"v": 1, "id": "…", "sent_at": …, "type": "profile", "name": "Ala", "avatar": "<base64 albo null>"}
{"v": 1, "id": "…", "sent_at": …, "type": "post", "text": "Zdjęcia z wyjazdu", "files": [{"name": "a.jpg", "mime": "image/jpeg", "data": "<base64>"}, …]}
```

- `id` – losowe 16 bajtów; pozwala dopasować potwierdzenie do wiadomości i odrzucić duplikaty.
- Dekoder jest **ścisły**: brak pola, zły typ, nieznany rodzaj wiadomości → odrzucenie
  (`MalformedMessage`). Treść pochodzi od innego użytkownika, więc traktujemy ją jako niezaufaną.
- `file` (etap 6): nazwa bez folderów i znaków zakazanych w Windows (`/ \\ : * ? " < > |`, znaki
  sterujące, `.` i `..`), do 255 znaków; typ w postaci `rodzaj/podtyp`; treść do 5 MB. Długość
  base64 jest sprawdzana **przed** dekodowaniem. Plik 5 MB po zaszyfrowaniu mieści się w paczce
  7 MB (`test_five_megabyte_file_fits_in_one_packet`).
- `post` (etap 9, D-99): tekst i do 10 plików w jednej wiadomości (jeden dymek). Tekst może być
  pusty, lista plików też – ale nie oba naraz. Tekst i wszystkie pliki razem: najwyżej **20 MB**;
  dekoder liczy ten budżet przed dekodowaniem każdego base64
  (`test_post_over_twenty_megabytes_in_total_is_rejected`, `test_largest_post_fits_in_one_packet`).
  Nowe wersje aplikacji wysyłają tekst i pliki tylko jako `post`; stare `file` i `text` są dalej
  odbierane (`test_file_from_an_app_version_before_stage_9_is_still_received`).
- Filmy, dźwięki i GIF-y (etap 10) to zwykłe pliki w `post` – protokół się nie zmienia.
  Rodzaj pliku odbiorca rozpoznaje sam po treści (D-103); pole `mime` od nadawcy nie decyduje
  o odtwarzaniu.
- `profile` (etap 6): nazwa do 64 znaków albo `null`; awatar PNG/JPEG do 100 KB albo `null`
  (rozpoznawany po pierwszych bajtach). `null` oznacza „usunięte”.

## Cykl życia paczki na serwerze

```mermaid
stateDiagram-v2
    [*] --> Czeka: POST /packets
    Czeka --> Usunięta: DELETE (odbiorca potwierdził)
    Czeka --> Niewidoczna: minęło 24 h
    Niewidoczna --> Usunięta: sprzątanie co 5 min
    Usunięta --> [*]
```

- Paczka starsza niż 24 h jest **od razu niewidoczna** we wszystkich zapytaniach, nawet zanim
  sprzątanie fizycznie ją usunie (test `test_packet_disappears_after_24_hours_even_before_purge`).
- Usuwanie nadpisuje dane zerami w pliku bazy (`PRAGMA secure_delete`).

## Stany wiadomości w kliencie

```mermaid
stateDiagram-v2
    [*] --> wysyłanie: użytkownik pisze
    wysyłanie --> wysłano: serwer przyjął (201)
    wysyłanie --> wysyłanie: brak sieci / 429 / 507 → ponowienie przy synchronizacji
    wysyłanie --> nie_wysłano: trwała odmowa (np. 400)
    wysłano --> dostarczono: przyszło zaszyfrowane potwierdzenie od adresata
```

Wiadomości przychodzące mają stan `received`. Kod: `client/core/storage.py` → `MessageStatus`.

## Synchronizacja klienta

`Messenger.sync()` w `client/core/messenger.py`:
1. ponawia wiadomości z „kolejki do wysłania” (tabela `outbox`),
2. pobiera listę paczek,
3. dla każdej: pobiera → (zablokowany nadawca? wyrzuć) → odszyfrowuje → zapisuje lub aktualizuje
   stan → **dopiero potem** potwierdza odbiór (`DELETE`). Awaria w trakcie nie gubi wiadomości;
   ponowne pobranie tej samej wiadomości jest rozpoznawane po `id` i ignorowane.

**Kiedy synchronizować (etap 9, D-94–D-96).** Klient trzyma otwarty kanał WebSocket `GET /ws`
(`client/core/push.py` → `PushListener`). Otwarcie jest podpisane tak samo jak każde zapytanie,
więc tylko właściciel ID słyszy o swoich paczkach (`test_push_channel_needs_a_valid_signature`,
`test_nobody_else_is_told`). Kanałem idzie **wyłącznie** sygnał `new` – bez nadawcy, rozmiaru
i treści (`test_recipient_is_told_about_a_new_packet_and_nothing_more`); same paczki klient
pobiera dalej zwykłymi zapytaniami. Po każdym sygnale i po każdym (ponownym) połączeniu klient
robi jedną synchronizację (`test_connecting_asks_for_one_sync_to_catch_up`). Gdy połączenie
padnie, klient próbuje ponownie po 1 s, 2 s, 4 s… najwyżej co 30 s
(`test_pause_between_failed_attempts_grows_up_to_the_limit`). Dodatkowo, na wszelki wypadek,
synchronizacja co 30 s.

Reguły kontaktów przy odbiorze:
| Nadawca | Co się dzieje | Potwierdzenie „dostarczono” |
|---|---|---|
| kontakt | wiadomość trafia do rozmowy | tak |
| nieznany | powstaje prośba o kontakt | **nie**, dopiero po przyjęciu |
| zablokowany | wyrzucona po cichu (i usunięta z serwera) | nie |
| nieznany, sam profil | profil wyrzucony, prośba **nie** powstaje | nie |
| kontakt lub prośba, profil | nazwa i awatar zapisane, jeśli profil jest nowszy od zapisanego | nie |
| paczka nie do odszyfrowania / zły format | wyrzucona, bez tworzenia prośby | nie |

## Limity

| Limit | Wartość | Gdzie |
|---|---|---|
| rozmiar paczki | 40 B – ok. 28 MB (20 MB treści po base64 + zapas) | `common/protocol.py` |
| czekające paczki na jednego odbiorcę | 100 MB (D-100) | `server/app.py` → `ServerConfig` |
| otwarte kanały WebSocket na jedno ID | 3 | `server/app.py` |
| wysyłki na minutę z jednego ID | 60 | `ServerConfig` |
| czas przechowywania paczek i kodów | 24 h | `ServerConfig` |
| okno czasu zapytania | ±5 min | `common/protocol.py` |
| wiadomość `post` | tekst + do 10 plików, razem 20 MB; nazwa pliku do 255 znaków | `common/messages.py` |
| dawny `file` (tylko odbiór) | 5 MB | `common/messages.py` |
| nazwa w profilu / awatar | 64 znaki / 100 KB, 256×256 px | `common/messages.py`, `client/gui/images.py` |

## Plik kopii zapasowej (.snz)

Plik nie przechodzi przez serwer – to format lokalny, opisany tu, bo jest drugim „formatem
wymiany” danych (między dwoma komputerami tego samego użytkownika).

```
nagłówek (jawny, 67 bajtów):  "SNZ-BACKUP" | wersja (1 B) | sól (16 B) | opslimit (8 B) | memlimit (8 B) | nagłówek strumienia (24 B)
kawałek × N:                  długość (4 B) | zaszyfrowany rekord (secretstream, AD = nagłówek)
```

Każdy rekord po odszyfrowaniu: rodzaj (1 bajt), długość JSON-a (4 B), JSON, a potem opcjonalnie
surowe bajty (treść pliku albo awatar).

| Rodzaj | Zawartość | Ile razy |
|---|---|---|
| `A` konto | klucz prywatny, adres serwera, wszystkie ustawienia (w tym profil i wygląd) | 1, zawsze pierwszy |
| `C` kontakt | wszystkie pola kontaktu (stan, nazwa własna, sprawdzenie, profil, licznik) | po jednym na kontakt |
| `M` wiadomość | wszystkie pola wiadomości + treści wszystkich jej plików, sklejone (rozmiary w JSON-ie) | w kolejności zapisu |
| `V` awatar | ID właściciela + obrazek (także mój) | po jednym na awatar |
| `E` koniec | liczba kontaktów, wiadomości i plików | 1, zawsze ostatni (`TAG_FINAL`) |

Wiadomości „wysyłane” (jeszcze nieprzyjęte przez serwer) wracają do kolejki wysyłki, więc po
odtworzeniu wyjdą przy pierwszej synchronizacji. Przy odtwarzaniu liczniki z rekordu `E` są
porównywane z tym, co faktycznie trafiło do bazy. Pojedynczy kawałek może mieć najwyżej 32 MB
(wiadomość ma najwyżej 20 MB), więc fałszywa długość nie każe czytać gigabajtów.

Od etapu 9 kopie mają wersję **2** (kilka plików w rekordzie `M`, D-101). Wersja 1 dalej się
otwiera; gdy suma rozmiarów plików nie zgadza się z bajtami rekordu, kopia jest uznana za
uszkodzoną. Kopia z nowszej, nieznanej wersji daje osobny komunikat
(`test_newer_format_version_is_reported`).
