# 04 – Model zagrożeń i bezpieczeństwo

Model zagrożeń odpowiada na trzy pytania: **kto** może atakować, **co** może zobaczyć lub
zrobić i **jak się bronimy**. Każda obrona ma test, który ją sprawdza.

## Kto może atakować

| Atakujący | Możliwości |
|---|---|
| **Obserwator sieci** (np. właściciel Wi-Fi) | widzi ruch klient–serwer, może go zapisywać, zmieniać i powtarzać |
| **Właściciel lub włamywacz na serwerze** | ma pełny dostęp do bazy i kodu serwera, może odpowiadać fałszywie |
| **Inny użytkownik** (Ewa w testach) | ma własne konto, zna cudze ID, wysyła dowolne paczki i zapytania |
| **Złodziej komputera / pliku bazy** | ma plik bazy klienta, nie zna hasła |

## Co widzi serwer

| Widzi | Nie widzi |
|---|---|
| ID nadawcy i adresata każdej paczki | treści wiadomości i plików |
| rozmiar paczki i czas jej przyjścia | nazw plików, nazw wyświetlanych, awatarów |
| kto zarejestrował krótki kod (24 h) | nazw, jakie użytkownicy nadali kontaktom |
| adres IP połączenia (w trakcie zapytania) | — adresów IP **nie zapisuje** w logach ani w bazie |

Dowody: `test_database_holds_only_the_minimum_metadata` (kolumny bazy serwera),
`test_message_exchange_over_real_http_leaves_nothing_in_logs` (log prawdziwego procesu serwera).

## Zagrożenia i obrony

### Obserwator sieci

| Zagrożenie | Obrona | Test |
|---|---|---|
| odczytanie treści | szyfrowanie E2E (Box) + HTTPS | `test_ciphertext_does_not_contain_plaintext` |
| zmiana treści w drodze | Poly1305 wykrywa każdą zmianę | `test_tampering_in_transit_is_detected` |
| przekierowanie paczki do siebie | podpis obejmuje adresata (`?to=`) | `test_redirecting_a_signed_packet_to_another_recipient_is_rejected` |
| powtórzenie podsłuchanego zapytania | okno 5 min + pamięć podpisów | `test_replayed_request_is_rejected`, `test_request_with_old_timestamp_is_rejected` |
| rozpoznanie powtórzonej wiadomości | losowy nonce w każdym szyfrogramie | `test_same_plaintext_produces_different_ciphertexts` |
| podgląd metadanych (kto, do kogo, ile) i zapytań | HTTPS obowiązkowy dla adresów w internecie; `http://` tylko lokalnie (D-81) | `test_plain_http_to_the_internet_is_refused` |
| podszycie się pod serwer (fałszywy certyfikat) | sprawdzanie certyfikatu przez listę zaufanych wystawców; osobny komunikat, brak „ufaj mimo to” (D-88) | `test_certificate_from_an_unknown_authority_is_refused`, `test_certificate_for_another_name_is_refused` |

### Nieuczciwy serwer

| Zagrożenie | Obrona | Test |
|---|---|---|
| odczytanie wiadomości | serwer nie ma kluczy prywatnych | (z konstrukcji; patrz 02 – Kryptografia) |
| podszycie się pod użytkownika | do podpisu potrzebny klucz prywatny, który nie opuszcza komputera | `test_someone_elses_signature_is_rejected` |
| podmiana kontaktu przy krótkim kodzie | klient sprawdza, czy ID daje ten sam kod (2⁶⁰ prób na podrobienie) | `test_substituted_id_behind_a_code_is_rejected` |
| sfałszowanie „dostarczono” | potwierdzenie jest zaszyfrowane i podpisane przez adresata | `test_forged_receipt_from_someone_else_is_ignored` |
| podsunięcie fałszywej wiadomości od kogoś | Box uwierzytelnia nadawcę | `test_impersonating_the_sender_is_detected` |
| zatrzymanie wiadomości (nie doręczy) | **brak obrony** – nadawca zobaczy tylko „wysłano”, bez „dostarczono” | — |

### Inny użytkownik (Ewa)

| Zagrożenie | Obrona | Test |
|---|---|---|
| odczyt cudzych paczek z serwera | lista i pobieranie tylko własnych; cudze = 404 | `test_eve_cannot_list_download_or_delete_bobs_packets` |
| wysyłanie jako ktoś inny | podpis musi pasować do `X-User-Id` | `test_eve_cannot_send_as_alice` |
| spam | prośba o kontakt zamiast zwykłej rozmowy, blokowanie, limit 60/min, skrzynka 100 MB (D-100), najwyżej 3 kanały WebSocket na ID (D-95) | `test_message_from_stranger_becomes_a_request_without_receipt`, `test_sending_too_fast_is_rate_limited`, `test_full_mailbox_rejects_new_packets`, `test_one_user_cannot_hold_unlimited_connections` |
| sprawdzenie, czy ktoś jest aktywny | brak „dostarczono” dla nieprzyjętych i zablokowanych | `test_messages_from_blocked_id_are_dropped_silently` |
| złośliwa paczka (śmieci, zły JSON) | ścisły dekoder, paczka wyrzucana bez skutków | `test_garbage_packet_is_dropped_and_creates_no_request`, `test_malformed_content_is_rejected` |
| plik z nazwą-ścieżką (`..\\..\\autostart.bat`) | nazwa bez folderów i znaków zakazanych, sprawdzana przy wysyłce i odbiorze; zapis tylko w miejscu wybranym przez użytkownika | `test_file_names_with_paths_or_forbidden_characters_are_rejected`, `test_file_with_a_path_or_bad_type_is_refused` |
| obrazek „bomba” lub celowo zepsuty (także w pełnym rozmiarze w oknie podglądu, D-114) | obrazki z próśb nie są otwierane; przed dekodowaniem sprawdzany format i liczba pikseli; limit pamięci Qt | `test_picture_in_a_request_gets_no_preview`, `test_picture_claiming_huge_dimensions_is_not_decoded`, `test_pixel_limit_is_checked_before_decoding` |
| wciśnięcie nazwy i zdjęcia bez pisania wiadomości | sam profil od nieznanego ID jest wyrzucany | `test_profile_from_a_stranger_alone_is_dropped` |
| podszycie się nazwą („Bank PKO”) w prośbie | dopisek „nazwę i zdjęcie podał nadawca – nie są sprawdzone” i kod nadawcy | `test_request_shows_the_senders_name_with_a_warning` |
| podmiana profilu starszą wersją | profil starszy od zapisanego jest pomijany | `test_older_profile_never_overwrites_a_newer_one` |
| film lub dźwięk przygotowany pod błąd w dekoderze FFmpeg | pliki z próśb nie trafiają do dekodera; rozpoznanie po treści, tylko znane formaty; odtwarzanie z pamięci, bez plików tymczasowych (D-103, D-108, D-109) | `test_nothing_plays_or_moves_in_a_request`, `test_garbage_pretending_to_be_media_is_rejected`, `test_broken_film_becomes_an_ordinary_file` |
| duży lub dziwny awatar | tylko PNG/JPEG, 100 KB, 256×256 px; inaczej litera zamiast zdjęcia | `test_avatar_must_be_a_small_png_or_jpeg`, `test_received_avatar_must_be_small_png_or_jpeg` |

### Złodziej pliku bazy klienta

| Zagrożenie | Obrona | Test |
|---|---|---|
| odczyt rozmów, kontaktów, klucza | wszystko zaszyfrowane kluczem z hasła | `test_database_file_reveals_nothing_readable` |
| ustalenie, z kim użytkownik pisze | kolumny wyszukiwania to skróty z kluczem, nie ID | `test_database_file_reveals_nothing_readable` |
| zgadywanie hasła | Argon2id: 256 MB i ok. 0,4 s na każdą próbę | (pomiar w [05 – Testy](05-testy.md#dowody-z-uruchomienia)) |
| odzyskanie usuniętej rozmowy | `secure_delete` nadpisuje zerami | `test_deleted_conversation_leaves_no_trace_in_the_file` |
| odczyt plików i awatarów | pliki i awatary leżą w zaszyfrowanej bazie, na dysk trafiają tylko przez „Zapisz jako…” | `test_deleting_a_conversation_removes_its_files_from_the_file`, `test_avatar_is_stored_encrypted_replaced_and_removed` |
| podmiana zawartości pliku | SecretBox wykrywa zmianę | `test_tampered_record_is_detected` |
| odczyt historii powiadomień Windows (zapisywanej bez szyfrowania) | aplikacja nie wysyła dymków; nowa wiadomość = tylko licznik i czerwona kropka na ikonie | (z konstrukcji; D-46) |

### Ktoś, kto zdobył plik kopii zapasowej

| Zagrożenie | Obrona | Test |
|---|---|---|
| odczyt kopii (klucze, rozmowy, pliki) | całość zaszyfrowana kluczem z osobnego hasła kopii | `test_backup_file_does_not_reveal_content`, `test_wrong_backup_password_is_detected` |
| zgadywanie hasła kopii | Argon2id 1 GB i ok. 3 s na próbę, hasło co najmniej 12 znaków | `test_default_cost_is_stronger_than_the_database`, `test_short_backup_password_is_refused` |
| podmiana fragmentu kopii | każdy kawałek uwierzytelniony, nagłówek jako dane dodatkowe | `test_any_changed_byte_is_detected`, `test_changed_salt_in_header_is_detected` |
| ucięcie kopii albo zamiana kawałków | znacznik końca i numeracja w strumieniu, liczniki w rekordzie końca | `test_cut_off_backup_is_detected`, `test_backup_cut_exactly_between_pieces_is_detected`, `test_swapped_pieces_are_detected`, `test_extra_data_after_the_end_is_detected` |
| plik, który każe zużyć ogromną pamięć | koszt Argon2id i długość kawałka z pliku mają górną granicę | `test_forged_huge_key_cost_is_refused_before_computing`, `test_oversized_piece_length_is_refused` |
| podsunięcie cudzej kopii (Ewy) | nie otwiera się hasłem ofiary | `test_eves_own_backup_does_not_open_with_alices_password` |
| zniszczenie istniejącego konta przy odtwarzaniu | odtwarzanie nigdy nie nadpisuje bazy; buduje nową pod tymczasową nazwą | `test_existing_database_is_never_overwritten`, `test_restore_does_not_overwrite_an_existing_account` |

**Czego kopia nie chroni:** kopia przechowywana razem z zapisanym hasłem jest tylko tak bezpieczna
jak to hasło. Konto odtworzone na dwóch komputerach naraz dzieli jedną skrzynkę na serwerze –
wiadomość odbierze ten komputer, który zsynchronizuje się pierwszy. Dlatego aplikacja wyraźnie
ostrzega przy zapisie i odtwarzaniu (D-72, [07 – Ograniczenia](07-ograniczenia.md)).

Serwer nie widzi plików ani profili: test e2e szuka treści pliku, nazwy pliku, nazwiska z profilu
i bajtów awatara w plikach bazy serwera i w jego logu (`test_file_and_profile_through_real_server`).

Licznik nieprzeczytanych nie zdradza nadawcy, czy wiadomość przeczytano: oznaczenie „przeczytane”
zmienia tylko lokalną bazę (`test_mark_read_sends_nothing_to_the_sender`).

## Prywatność na serwerze

- **Brak logów z IP:** wyłączony log dostępu Uvicorna (`server/__main__.py`). Próba kontrolna
  pokazuje, że z włączonym logiem adres byłby zapisany
  (`test_control_uvicorn_with_access_log_would_leak_client_ip`).
- **Kanał WebSocket też bez śladów (etap 9):** uvicorn zapisuje każde połączenie WebSocket
  z adresem klienta, nawet przy wyłączonym logu dostępu. Filtr `server/logs.py` usuwa takie linie
  i zaciera adresy IP w pozostałych (D-97, `test_lines_about_single_connections_are_dropped`,
  `test_any_address_left_in_a_line_is_blanked`); test prawdziwego procesu sprawdza, że w logu nie
  ma nawet słowa „WebSocket”. Kanałem idzie tylko słowo `new` – bez nadawcy i treści (D-94).
- **Minimum danych:** tabela paczek ma tylko 6 kolumn: id, nadawca, adresat, rozmiar, czas, treść.
- **Krótki czas życia:** paczki i kody znikają po odbiorze lub po 24 h.
- **Usunięte znaczy usunięte:** `secure_delete` (test `test_acknowledged_packet_leaves_no_trace_in_the_database_file`).
- **Caddy też nie zapisuje IP (etap 8):** bez logu zapytań; jego własne komunikaty przechodzą
  przez filtr, który usuwa adres klienta, adres zapytania i nagłówki; adres klienta nie trafia
  do serwera (D-82, test `test_caddy_error_messages_reveal_no_client_or_request` na prawdziwym
  kontenerze). Próba kontrolna bez filtra: w logu był adres IP i ID odbiorcy.
- **Bez telemetrii:** wbudowane w FastAPI pomiary zapytań (OpenTelemetry), które zapisywałyby adres
  klienta, są wyłączone (D-91, `test_server_never_runs_request_telemetry`).
- **Mniej drzwi:** na VPS z internetu widać tylko Caddy (porty 80 i 443); serwer działa w
  kontenerze jako zwykły użytkownik (D-83, D-84).

## Założenia

- Użytkownik dba o swój komputer (brak złośliwego oprogramowania, które odczyta pamięć lub
  przechwyci hasło z klawiatury).
- Użytkownicy są „w miarę uczciwi” – nie bronimy się przed zakładaniem tysięcy ID w celu
  obejścia limitów (decyzja D-25).
- Zegar komputera użytkownika jest ustawiony z dokładnością do 5 minut.
- Serwer produkcyjny działa za HTTPS z certyfikatem Let's Encrypt (Caddy, [09 – Serwer na VPS](09-serwer-vps.md)).
- Użytkownik pobiera `Necris.exe` z repozytorium projektu. Plik nie ma podpisu cyfrowego
  (D-86), więc to, skąd pochodzi, sprawdza sam użytkownik.

Pełna lista ograniczeń: [07 – Ograniczenia](07-ograniczenia.md).
