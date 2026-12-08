# 05 – Testy i kontrola jakości

## Strategia

| Poziom | Co sprawdza | Pliki |
|---|---|---|
| **Jednostkowe** | pojedyncze funkcje: kryptografia, ID, kody, format wiadomości, limity | `test_identity.py`, `test_crypto.py`, `test_shortcode.py`, `test_messages.py`, `test_protocol.py`, `test_limits.py` |
| **Integracyjne** | serwer przez prawdziwe zapytania HTTP (bez sieci), baza klienta, logika komunikatora z serwerem w tym samym procesie | `test_server.py`, `test_server_codes.py`, `test_storage.py`, `test_messenger.py` |
| **End-to-end** | prawdziwy proces serwera (`python -m server`) i dwóch klientów po HTTP | `test_e2e.py`, `test_server_process.py` |
| **Architektury** | zasady podziału kodu (logika nie zależy od okien itd.) | `test_structure.py` |
| **Dokumentacji** | czy każdy test, plik, decyzja i link wymieniony w `docs/` istnieje | `test_docs.py` |
| **Okien** | pytest-qt: klikanie w prawdziwe okna połączone z prawdziwym serwerem | `test_gui.py`, `test_worker.py`, `test_texts.py` |
| **End-to-end w oknach** | dwóch użytkowników „klika” całą rozmowę: okno startowe → kod → prośba → odpowiedź | `test_gui_e2e.py` |
| **Multimediów** (etapy 10–11) | rozpoznanie filmów i dźwięków po treści, sonda, dźwięk w dymku, GIF, okno podglądu (zdjęcie, GIF, film, powiększanie, strzałki) | `test_media.py`, `test_media_gui.py`, `test_media_viewer.py` |
| **Rozmiarów okna** (odpowiednik RWD) | każde okno w kilku rozmiarach i przy powiększeniu 100/125/150% | `test_window_sizes.py` + `tests/layout_probe.py` |

Konwencje:
- nazwy testów to zdania opisujące oczekiwane zachowanie, np. `test_third_party_cannot_read_the_message`,
- postacie: `alice`, `bob` (uczciwi), `eve` (atakująca),
- dla każdej funkcji: działanie poprawne, złe dane, **próba ataku**, przypadki brzegowe,
- testy są powtarzalne: zależne od czasu używają sztucznego zegara (`FakeClock` w `tests/conftest.py`),
  zależne od losowości – stałego klucza.

## Bramka jakości

Przed **każdym** commitem (`.pre-commit-config.yaml`) automatycznie uruchamiają się:
1. `ruff check` – linter (styl, typowe błędy, reguły bezpieczeństwa Bandit),
2. `ruff format --check` – jednolite formatowanie,
3. `pytest` – **wszystkie** testy, nie tylko nowe (ochrona przed regresjami).

Jeśli cokolwiek nie przejdzie, commit jest zatrzymany. Wyjątki od lintera (`# noqa`) są dozwolone
tylko przy konkretnej linii, z komentarzem i po uzgodnieniu. Obecnie jest ich pięć:
dwa w `tests/helpers.py` (uruchamianie serwera w testach) i trzy w `client/gui/texts.py`
(etykiety ze słowem „hasło”, D-41).

## Testy na Windows i Linux (GitHub Actions)

Po każdym wysłaniu kodu na GitHuba (`.github/workflows/tests.yml`) ta sama bramka – ruff
i wszystkie testy – uruchamia się automatycznie na dwóch czystych maszynach: **Windows** i **Linux**.
Wynik widać przy każdym commicie (zielony ✓ / czerwony ✗) w zakładce *Actions* repozytorium.

Pierwsze uruchomienie (4.12.2026, commit `e21ecf8`):
```
Microsoft Windows Server 2025, Python 3.12.10
All checks passed!
51 files already formatted
tests/test_e2e.py::test_two_clients_full_conversation_through_real_server PASSED
tests/test_server_process.py::test_message_exchange_over_real_http_leaves_nothing_in_logs PASSED
======================= 194 passed, 1 warning in 38.64s =======================
```
Linux (ubuntu-latest): również wszystkie testy zaliczone.

Od etapu 8 są tam jeszcze dwa zadania:

- **Docker (serwer + Caddy)** – buduje obraz serwera i uruchamia całość tak jak na VPS
  (`docker compose`), po czym dwóch klientów rozmawia przez HTTPS (testy `tests/test_docker.py`,
  lokalnie tylko z `DOCKER_TESTS=1`);
- **Necris.exe (Windows)** – buduje `Necris.exe` (`tools/build_exe.py`), uruchamia na
  nim test samoczynny i udostępnia plik do pobrania (artefakt `necris-exe`);
- **Necris.app (macOS)** – to samo na macOS: buduje paczkę `Necris.app`, uruchamia na niej test
  samoczynny i udostępnia ją spakowaną do `Necris-macOS.zip` (artefakt `necris-macos`).

## Uruchamianie

```bash
pytest            # wszystkie testy, ok. 15 s
pytest -k e2e     # tylko test end-to-end
pytest tests/test_crypto.py -v   # jeden plik, z nazwami testów
```

## Mapa: wymaganie → test

Wymagania ze [spec.md](../spec.md) i testy, które je sprawdzają.

| Wymaganie (spec.md) | Testy |
|---|---|
| Losowe ID przy pierwszym uruchomieniu, brak danych osobowych | `test_each_new_identity_has_a_different_id`, `test_id_has_a_fixed_format` |
| Tylko właściciel ID odbiera swoje wiadomości | `test_eve_cannot_list_download_or_delete_bobs_packets`, `test_eve_cannot_read_bobs_packets_by_using_bobs_id_header` |
| Dodawanie kontaktu po ID | `test_message_between_contacts_goes_sent_then_delivered`, `test_id_tolerates_whitespace_and_uppercase_from_copy_paste` |
| Dodawanie po krótkim kodzie, ważnym 24 h, sprawdzanym przez klienta | `test_contact_can_be_added_by_short_code`, `test_code_expires_after_24_hours`, `test_substituted_id_behind_a_code_is_rejected` |
| Prośby o kontakt, przyjęcie, odrzucenie | `test_message_from_stranger_becomes_a_request_without_receipt`, `test_accepting_a_request_confirms_waiting_messages`, `test_rejecting_a_request_blocks_and_deletes_the_conversation` |
| Blokowanie | `test_messages_from_blocked_id_are_dropped_silently`, `test_after_unblocking_the_next_message_is_a_request` |
| Weryfikacja odcisku klucza | `test_fingerprint_has_readable_format`, `test_alias_and_verification_are_stored` |
| Tylko rozmowy 1 na 1, tekst | `test_reply_and_history_on_both_sides` |
| Pliki do 5 MB, szyfrowane razem z nazwą i typem | `test_five_megabyte_file_fits_in_one_packet`, `test_largest_allowed_file_goes_through_the_server`, `test_file_goes_sent_then_delivered_and_arrives_intact`, `test_too_large_file_is_refused_before_sending` |
| Nazwa pliku bez folderów i znaków zakazanych | `test_file_names_with_paths_or_forbidden_characters_are_rejected`, `test_file_with_a_path_or_bad_type_is_refused` |
| Odebrane pliki w zaszyfrowanej bazie, „Zapisz jako…” | `test_file_message_and_its_content_are_stored`, `test_deleting_a_conversation_removes_its_files_from_the_file`, `test_file_sent_with_the_paperclip_arrives_and_can_be_saved` |
| Wysyłanie przyciskiem 📎 i przeciąganiem (tylko do kontaktów) | `test_file_sent_with_the_paperclip_arrives_and_can_be_saved`, `test_dropped_files_wait_and_go_with_the_text_as_one_message`, `test_files_cannot_be_dropped_on_a_request_or_without_a_conversation` |
| Podgląd obrazków tylko od kontaktów | `test_picture_from_a_contact_gets_a_preview`, `test_picture_in_a_request_gets_no_preview` |
| Podgląd pod autorem i godziną; okno profilu o stałym rozmiarze | `test_picture_preview_is_drawn_below_the_author_and_time`, `test_profile_window_has_a_fixed_size_that_fits_its_content` |
| Dymki: moje po prawej, cudze po lewej; długi tekst się zawija | `test_my_messages_are_on_the_right_and_theirs_on_the_left`, `test_long_text_wraps_inside_the_bubble`, `test_bubble_colours_are_readable_in_both_themes` |
| Tryb ciemny wybierany w Ustawieniach i zapamiętany | `test_dark_mode_is_chosen_in_settings_and_remembered`, `test_label_with_its_own_style_follows_the_theme`, `test_theme_is_remembered_and_unknown_values_are_refused` |
| Małe formularze o stałym rozmiarze, Ustawienia rozciągalne | `test_small_forms_have_a_fixed_size`, `test_start_window_has_a_fixed_size`, `test_settings_can_still_be_resized` |
| Profil: nazwa i awatar, aktualizacja u kontaktów | `test_profile_reaches_contacts_who_know_me`, `test_profile_is_sent_once_per_change`, `test_removing_the_avatar_reaches_the_contact`, `test_profile_is_saved_and_contacts_see_name_and_avatar` |
| Profil tylko dla kontaktów, nie dla obcych | `test_profile_is_not_sent_to_someone_who_does_not_know_me`, `test_profile_from_a_stranger_alone_is_dropped` |
| Profil nadawcy prośby z dopiskiem „niesprawdzone” | `test_requester_profile_is_shown_after_their_first_message`, `test_request_shows_the_senders_name_with_a_warning` |
| Bezpieczne obrazki i awatary (format, rozmiar, liczba pikseli) | `test_avatar_must_be_a_small_png_or_jpeg`, `test_received_avatar_must_be_small_png_or_jpeg`, `test_picture_claiming_huge_dimensions_is_not_decoded`, `test_my_avatar_is_a_small_square_jpeg` |
| Plik i profil przez prawdziwy serwer, bez śladu na serwerze | `test_file_and_profile_through_real_server`, `test_two_users_talk_through_the_windows` |
| Szyfrowanie po stronie nadawcy | `test_third_party_cannot_read_the_message`, `test_ciphertext_does_not_contain_plaintext` |
| Stany „wysłano” i „dostarczono” | `test_message_between_contacts_goes_sent_then_delivered`, `test_two_clients_full_conversation_through_real_server` |
| Wysyłka po powrocie sieci | `test_offline_message_waits_and_is_sent_on_next_sync`, `test_server_refusals` |
| Serwer wie tylko: od kogo, do kogo, rozmiar, czas | `test_database_holds_only_the_minimum_metadata` |
| Usunięcie paczki po odebraniu | `test_full_delivery_flow`, `test_server_is_empty_after_everyone_synced` |
| Usunięcie po 24 h | `test_packet_is_available_just_before_24_hours`, `test_packet_disappears_after_24_hours_even_before_purge`, `test_purge_physically_removes_expired_packets` |
| Serwer nie zapisuje IP ani treści | `test_message_exchange_over_real_http_leaves_nothing_in_logs` (+ próba kontrolna) |
| Zaszyfrowana historia, hasło przy starcie | `test_wrong_password_is_rejected`, `test_database_file_reveals_nothing_readable`, `test_store_reopens_with_the_right_password` |
| Ręczne usuwanie rozmowy | `test_deleting_a_conversation_removes_only_that_conversation`, `test_deleted_conversation_leaves_no_trace_in_the_file` |
| Własny serwer (adres w ustawieniach) | `test_server_url_can_be_changed`, `test_server_address_is_validated_and_saved` |
| Okno: hasło przy starcie, adres serwera przy pierwszym uruchomieniu | `test_first_run_asks_for_server_and_creates_the_account`, `test_next_run_asks_only_for_the_password`, `test_setup_form_is_validated` |
| Okno: lista rozmów, prośby, przyjęcie, odrzucenie | `test_two_users_talk_through_the_windows`, `test_rejecting_a_request_blocks_and_settings_can_unblock` |
| Okno: ustawienia z kodem i odciskiem, bez pełnego ID | `test_settings_show_my_code_and_fingerprint_but_not_the_full_id`, `test_code_is_off_until_switched_on_for_24_hours` |
| Kod działa 24 h; opcjonalne automatyczne odnawianie | `test_code_is_inactive_until_shared_then_active_for_24_hours`, `test_without_auto_renewal_sync_does_not_register_the_code`, `test_code_is_renewed_when_less_than_12_hours_are_left`, `test_auto_renewal_checkbox_switches_the_code_on_and_is_remembered` |
| Pełne ID dalej działa pod spodem | `test_full_id_is_still_accepted_when_pasted` |
| Okno: weryfikacja odcisku, zmiana nazwy, usunięcie rozmowy | `test_rename_verify_and_delete_from_the_options_menu` |
| Okno: informacja o braku sieci | `test_offline_is_shown_in_the_status_line` |
| Okno działa w różnych rozmiarach i przy powiększeniu | `test_nothing_is_hidden_cut_or_overlapping` |
| Licznik nieprzeczytanych i czerwona kropka na ikonie | `test_unread_messages_show_a_counter_title_and_red_dot_until_read`, `test_incoming_messages_are_counted_as_unread_until_marked_read`, `test_unread_icon_has_a_red_dot_in_the_corner` |
| „Przeczytano” nie wychodzi poza komputer | `test_mark_read_sends_nothing_to_the_sender` |
| Kopia zapasowa: wszystko (klucze, kontakty, profil, ustawienia, historia, pliki, awatary) | `test_restored_database_holds_everything`, `test_a_message_of_the_maximum_size_survives` |
| Kopia: osobne hasło min. 12 znaków, mocniejsze niż baza | `test_short_backup_password_is_refused`, `test_password_of_exactly_the_minimum_length_is_accepted`, `test_default_cost_is_stronger_than_the_database`, `test_real_default_cost_works_end_to_end` |
| Kopia: złe hasło, zmiana, ucięcie, zamiana kawałków | `test_wrong_backup_password_is_detected`, `test_any_changed_byte_is_detected`, `test_cut_off_backup_is_detected`, `test_swapped_pieces_are_detected` |
| Odtworzenie z nowym hasłem bazy, bez nadpisywania konta | `test_restored_database_opens_with_the_new_password_only`, `test_existing_database_is_never_overwritten`, `test_restored_account_has_the_same_identity_and_server` |
| Odtworzone konto dalej rozmawia przez prawdziwy serwer | `test_restored_account_keeps_talking_through_real_server` |
| Okno: zapis kopii w Ustawieniach, ostrzeżenie o jednym komputerze | `test_backup_is_saved_from_the_settings`, `test_backup_passwords_are_checked_before_asking_for_a_file`, `test_backup_that_cannot_be_written_shows_an_error` |
| Okno: „Mam kopię zapasową” na ekranie startowym | `test_restore_link_is_offered_only_on_first_run`, `test_account_is_restored_from_the_start_screen`, `test_wrong_backup_password_is_reported_and_nothing_is_created`, `test_restore_form_is_validated` |
| Kopia i odtworzenie klikane w oknach (e2e) | `test_two_users_talk_through_the_windows` (kroki 7–8) |
| Okna kopii mają stały rozmiar | `test_backup_windows_have_a_fixed_size` |
| `http://` tylko lokalnie, w internecie `https://` (D-81) | `test_plain_http_to_the_internet_is_refused`, `test_local_host_means_this_computer_or_home_network`, `test_setup_form_is_validated`, `test_server_address_is_validated_and_saved` |
| Rozmowa działa przez HTTPS | `test_conversation_works_over_https` |
| Certyfikat od nieznanego wystawcy albo dla innej nazwy jest odrzucany (D-88) | `test_certificate_from_an_unknown_authority_is_refused`, `test_certificate_for_another_name_is_refused` |
| Serwer w Dockerze za Caddy: rozmowa dwóch klientów, przekierowanie http → https | `test_two_users_talk_through_caddy_and_the_server_container`, `test_plain_http_is_redirected_to_https` |
| Caddy nie zapisuje IP ani zapytań i nie przekazuje IP do serwera (D-82) | `test_caddy_error_messages_reveal_no_client_or_request`, `test_caddy_keeps_no_access_log`, `test_caddy_messages_have_addresses_and_requests_filtered_out`, `test_caddy_does_not_pass_client_addresses_to_the_server` |
| Na zewnątrz tylko Caddy; serwer jako zwykły użytkownik (D-83, D-84) | `test_only_caddy_is_reachable_from_outside`, `test_server_container_runs_as_an_ordinary_user_with_data_in_a_volume`, `test_image_gets_only_the_server_code` |
| `Necris.exe` działa po spakowaniu (D-87) | `test_self_test_passes_and_reports_every_check`, `test_a_broken_part_fails_the_self_test_and_names_the_part`, `test_no_fonts_fail_the_self_test` + zadanie CI „Necris.exe (Windows)” |
| Plik `.exe`: jeden plik, bez konsoli, z ikoną (D-86, D-90) | `test_windows_program_is_one_windowed_file_with_our_icon`, `test_icon_file_holds_every_size_as_a_readable_picture`, `test_build_includes_parts_pyinstaller_misses_by_itself` |
| Wersja na macOS: paczka `Necris.app` z ikoną `.icns`, dane w `~/Library/Application Support` (D-116) | `test_mac_program_is_an_app_bundle_with_our_icon`, `test_mac_icon_holds_every_size_up_to_1024_drawn_sharp`, `test_macos_uses_application_support` + zadanie CI „Necris.app (macOS)” |
| Wiadomość dochodzi od razu: kanał WebSocket tylko z sygnałem, podpisany, tylko do adresata (D-94, D-95) | `test_recipient_is_told_about_a_new_packet_and_nothing_more`, `test_nobody_else_is_told`, `test_push_channel_needs_a_valid_signature`, `test_replayed_opening_is_refused`, `test_client_cannot_send_anything_through_the_channel`, `test_message_arrives_within_a_second_through_the_push_channel` |
| Kanał wraca po zerwaniu i nic nie ginie (D-96) | `test_connecting_asks_for_one_sync_to_catch_up`, `test_lost_connection_is_opened_again`, `test_listener_reconnects_after_the_server_restarts`, `test_pause_between_failed_attempts_grows_up_to_the_limit` |
| Log serwera bez połączeń WebSocket i bez IP (D-97) | `test_lines_about_single_connections_are_dropped`, `test_any_address_left_in_a_line_is_blanked`, `test_message_exchange_over_real_http_leaves_nothing_in_logs` |
| Widok rozmowy: zaznaczanie i kopiowanie, płynne przewijanie, pełne długie wiadomości, pliki jak przyciski (D-98) | `test_text_can_be_selected_and_copied`, `test_context_menu_is_in_polish_and_copies_the_whole_message`, `test_one_wheel_notch_moves_by_a_few_lines_even_past_a_very_long_message`, `test_long_message_is_shown_in_full`, `test_file_button_looks_clickable_and_reports_which_file`, `test_scrolling_to_the_top_adds_older_messages_and_keeps_the_place` |
| Tekst i do 10 plików w jednej wiadomości, razem do 20 MB (D-99, D-100) | `test_dropped_files_wait_and_go_with_the_text_as_one_message`, `test_text_and_several_files_arrive_as_one_message`, `test_ten_files_are_allowed_eleven_are_not`, `test_files_together_over_twenty_megabytes_are_refused`, `test_largest_post_fits_in_one_packet` |
| Zgodność ze starszymi danymi: dawne pliki i kopie w wersji 1 (D-101) | `test_file_from_an_app_version_before_stage_9_is_still_received`, `test_backup_from_before_stage_9_still_opens` |
| Skrzynka 100 MB na ID (D-100) | `test_each_mailbox_holds_up_to_100_megabytes_by_default`, `test_full_mailbox_rejects_new_packets` |
| Nazwa Necris, ikona, przeniesienie konta z folderu „Komunikator” (D-92, D-93) | `test_unread_icon_has_a_red_dot_in_the_corner`, `test_icon_is_drawn_for_every_taskbar_size`, `test_account_from_the_old_komunikator_folder_is_moved_on_first_start`, `test_existing_necris_folder_is_never_overwritten`, `test_failed_move_keeps_using_the_old_folder` |
| Serwer z przypiętych wersji bibliotek (D-102) | `test_every_server_library_has_an_exact_version`, `test_server_image_installs_only_the_locked_versions` |
| Zdjęcia, GIF-y i filmy w oknie podglądu, strzałki, powiększanie (etap 11) | `test_click_on_a_photo_opens_it_instead_of_saving`, `test_viewer_goes_through_the_photos_and_films_of_the_conversation`, `test_wheel_and_keys_zoom_the_picture`, `test_photo_in_a_request_is_saved_not_opened` |
| Filmy, dźwięki i GIF-y w aplikacji; nic od nieznajomych (etap 10) | `test_film_from_a_contact_shows_its_first_frame_and_opens_in_the_player`, `test_sound_from_a_contact_plays_inside_the_bubble`, `test_animated_gif_from_a_contact_moves_in_the_bubble`, `test_nothing_plays_or_moves_in_a_request` |

## Dowody z uruchomienia

### Próby kontrolne – czy testy naprawdę coś łapią

Test, który przechodzi zawsze, niczego nie dowodzi. Dlatego dla kluczowych zabezpieczeń
sprawdziliśmy, że **po celowym zepsuciu kodu test zaczyna nie przechodzić** (tzw. testowanie
mutacyjne, wykonane ręcznie w etapie 4; kod po próbie przywrócony):

| Celowo zepsute w `client/core/messenger.py` | Test, który to wykrył |
|---|---|
| wyłączone sprawdzanie, czy ID pasuje do kodu | `test_substituted_id_behind_a_code_is_rejected` |
| potwierdzenia wysyłane także nieznajomym | `test_message_from_stranger_becomes_a_request_without_receipt` |
| ignorowanie blokady przy odbieraniu | `test_messages_from_blocked_id_are_dropped_silently` |
| brak sprawdzania nadawcy potwierdzenia | `test_forged_receipt_from_someone_else_is_ignored` |
| (etap 6) profil starszy nadpisuje nowszy | `test_older_profile_never_overwrites_a_newer_one` |
| (etap 6) profil od nieznanego ID nie jest wyrzucany | `test_profile_from_a_stranger_alone_is_dropped` |
| (etap 6) profil wysyłany także tym, którzy nas nie znają | `test_profile_is_not_sent_to_someone_who_does_not_know_me` (+2 inne) |
| (etap 6) brak limitu 5 MB przy wysyłce | `test_too_large_file_is_refused_before_sending` |
| (etap 6) brak sprawdzania nazwy i typu pliku | `test_file_with_a_path_or_bad_type_is_refused` (3 przypadki) |
| (etap 6, `main_window.py`) podgląd obrazków także w prośbach | `test_picture_in_a_request_gets_no_preview` |
| (etap 6, `main_window.py`) pole tekstowe przyjmuje upuszczony plik | `test_dropped_files_wait_and_go_with_the_text_as_one_message` |
| (etap 6, `images.py`) brak limitu pikseli przed dekodowaniem | `test_pixel_limit_is_checked_before_decoding` |
| (etap 6, po przeglądzie) podgląd zdjęcia z lewej strony tekstu | `test_picture_preview_is_drawn_below_the_author_and_time` |
| (etap 6, po przeglądzie) okno profilu znowu da się rozciągać | `test_profile_window_has_a_fixed_size_that_fits_its_content` |
| (etap 6, dymki) wszystkie dymki po lewej stronie | `test_my_messages_are_on_the_right_and_theirs_on_the_left` |
| (etap 6, dymki) zawijanie tylko na spacjach | `test_long_text_wraps_inside_the_bubble` |
| (etap 6, tryb ciemny) bez odświeżenia etykiet z własnym stylem | `test_label_with_its_own_style_follows_the_theme` |
| (etap 6, po przeglądzie) `fix_size_to_content()` nic nie robi | 5 testów stałego rozmiaru (profil, start, 3 formularze) |

W etapie 6 próba wykazała lukę: test „profil nie trafia do kogoś, kto nas nie zna” przechodził
także bez tego zabezpieczenia, bo odbiorca i tak wyrzucał profil. Test poprawiono – teraz sprawdza,
że do odbiorcy nie dotarło w ogóle nic.

Próby kontrolne zapisane na stałe jako testy:
- `test_control_uvicorn_with_access_log_would_leak_client_ip` – pokazuje, że test logów wykryłby wyciek IP.

Próba kontrolna `secure_delete` (etap 3):
```
secure_delete=ON:  znacznik w pliku po usunięciu -> False
secure_delete=OFF: znacznik w pliku po usunięciu -> True
```

### Bramka blokuje zły kod (etap 1)

```
ruff (linter)........................................Failed     ← plik z błędem: commit odrzucony
```
Przy wyłączonym środowisku commit też jest odrzucany (`Executable 'pytest' not found`), a nie
przepuszczany bez sprawdzenia.

### Koszt zgadywania hasła (Argon2id, etap 4)

| Poziom | Pamięć | Czas jednej próby |
|---|---|---|
| interactive | 64 MB | 0,06 s |
| **moderate (wybrany)** | 256 MB | 0,43 s |
| sensitive | 1 GB | 2,55 s |

Pomiar na środowisku deweloperskim (Linux, kontener w chmurze).

### Log serwera po wymianie wiadomości (etap 3)

```
INFO:     Started server process [421]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8765 (Press CTRL+C to quit)
INFO:     Shutting down
...
```
Brak adresów IP, ID użytkowników i treści.

### Test rozmiarów okna (etap 5)

`tests/layout_probe.py` otwiera każde okno w osobnym procesie dla każdego powiększenia. Sprawdzane
okna: startowe (dwa warianty), główne (puste, z rozmową, z prośbą) i 5 okien dialogowych,
a od dodania trybu ciemnego także rozmowa, prośba, Ustawienia i profil w ciemnych kolorach
(zrzuty `dark_*`).
Rozmiary w jednostkach Qt (D-42):

| Powiększenie | Rozmiary sprawdzane (oprócz minimalnego i za małego 640×480) |
|---|---|
| 100% | 1920×1080 (Full HD), 1366×768 (typowy laptop) |
| 125% | 1536×864 (Full HD przy 125%) |
| 150% | 1280×720 (Full HD przy 150%) |

Dla każdej widocznej kontrolki (przycisk, pole, lista, zakładki, napis) sprawdzane jest, że:
- mieści się w oknie,
- nie jest mniejsza niż jej minimalny rozmiar (tekst nie jest ucięty),
- nie nachodzi na inną kontrolkę.

Dodatkowo okno nie da się zmniejszyć poniżej minimum (okno główne 800×600). Minimum musi się
mieścić na każdym ze sprawdzanych ekranów. Test zapisuje zrzuty ekranu (90 na jedno
uruchomienie). Zmienna `LAYOUT_SCREENSHOTS_DIR` pozwala je zachować.

Próby kontrolne (etap 5, kod po próbie przywrócony):

| Celowo zepsute w `client/gui/main_window.py` | Wynik testu |
|---|---|
| panel boczny ściśnięty do 60 px | 48 problemów, np. `QPushButton('+ Dodaj kontakt') is squeezed to (40, 23) < (104, 23)` |
| przycisk „Wyślij” wyjęty z układu | 12 problemów, np. `QLineEdit overlaps QPushButton('Wyślij')` |
| bez zmian | 0 problemów |
| licznik zerowany mimo okna w tle | `test_unread_messages_show_a_counter_title_and_red_dot_until_read` nie przechodzi |
| ikona bez czerwonej kropki | `test_unread_icon_has_a_red_dot_in_the_corner` nie przechodzi |
| panel boczny zwężony do 150 px | `QTabBar: tabs need 161 px, only 130 px visible` (zakładka „Prośby” schowana za strzałkami) |

**Co wykrył test na Windows (GitHub Actions, 4.12.2026).** Na Linuksie wszystko przechodziło,
a na Windows test rozmiarów okna znalazł 7 problemów, np. ściśnięte pola w oknie dodawania
kontaktu i listę zablokowanych nachodzącą na przycisk „Odblokuj”. Przyczyny i poprawki:
1. Okna z zawijanym tekstem źle liczyły swoją minimalną wysokość. Teraz liczą ją dla swojej
   minimalnej szerokości i przeliczają przy każdej zmianie treści (`client/gui/widgets.py`,
   `test_minimum_height_follows_content_added_after_showing`).
2. Zrzuty ekranu z Windows pokazały puste kwadraty zamiast liter: w trybie bez ekranu Qt nie
   znajdował czcionek Windows. Testy wskazują mu teraz folder czcionek (`tests/conftest.py`).

Wynik po poprawkach:
```
Microsoft Windows Server 2025
tests/test_gui_e2e.py::test_two_users_talk_through_the_windows PASSED
tests/test_window_sizes.py::test_nothing_is_hidden_cut_or_overlapping[1.0] PASSED
tests/test_window_sizes.py::test_nothing_is_hidden_cut_or_overlapping[1.25] PASSED
tests/test_window_sizes.py::test_nothing_is_hidden_cut_or_overlapping[1.5] PASSED
======================= 257 passed, 1 warning in 58.25s =======================
```
Zrzuty ekranu z każdego uruchomienia można pobrać w zakładce *Actions* (artefakty
`zrzuty-windows-latest` i `zrzuty-ubuntu-latest`).

### Kopia zapasowa (etap 7)

Koszt klucza kopii zmierzony na kontenerze testowym (Argon2id, jedno wyliczenie):

```
sensitive (kopia): 3.02 s, 1 GB     moderate (baza): 0.41 s, 256 MB
```

Najważniejsze ataki na plik kopii (`pytest tests/test_backup.py -v`, wybór):

```
test_wrong_backup_password_is_detected PASSED
test_forged_huge_key_cost_is_refused_before_computing PASSED
test_any_changed_byte_is_detected[header] PASSED
test_any_changed_byte_is_detected[first piece] PASSED
test_any_changed_byte_is_detected[middle] PASSED
test_any_changed_byte_is_detected[last byte] PASSED
test_cut_off_backup_is_detected[1] PASSED
test_cut_off_backup_is_detected[100] PASSED
test_cut_off_backup_is_detected[5000] PASSED
test_swapped_pieces_are_detected PASSED
test_real_default_cost_works_end_to_end PASSED      (6.01 s: zapis + odczyt z prawdziwym kosztem)
```

Próby kontrolne – celowo zepsute zabezpieczenie, czy test je łapie:

| Zepsucie w `client/core/backup.py` | Wynik |
|---|---|
| brak górnej granicy pamięci Argon2id z nagłówka | `1 failed` (`test_forged_huge_key_cost_is_refused_before_computing`) |
| brak sprawdzenia danych po znaczniku końca | `1 failed` (`test_extra_data_after_the_end_is_detected`) |
| nieusuwanie tymczasowej bazy po błędzie | `5 failed` (testy ucięcia i zmiany bajtu sprawdzają, że nic nie zostaje) |

Test danych po końcu pliku znalazł prawdziwy błąd w pierwszej wersji: sprawdzenie stało po
przekazaniu ostatniego rekordu i nigdy się nie wykonywało. Test e2e w oknach znalazł drugi:
opóźnione przewinięcie listy wiadomości (`QTimer.singleShot`) mogło trafić w usunięte już okno.
Poprawka wiąże minutnik z listą, a test `test_window_deleted_right_after_opening_a_conversation_causes_no_error`
bez poprawki nie przechodzi.

### Wdrożenie i plik .exe (etap 8)

Serwer w Dockerze za Caddy (GitHub Actions, ubuntu-latest, 4.12.2026):

```
tests/test_docker.py::test_two_users_talk_through_caddy_and_the_server_container PASSED
tests/test_docker.py::test_plain_http_is_redirected_to_https PASSED
tests/test_docker.py::test_caddy_error_messages_reveal_no_client_or_request PASSED
tests/test_deploy.py::test_caddy_keeps_no_access_log PASSED
... (7 sprawdzeń konfiguracji)
============================= 10 passed in 16.51s ==============================
```

Próba kontrolna Caddy: z wyłączonym filtrem komunikatów Caddy zapisał w logu adres klienta
(`remote_ip 172.18.0.1`), adres zapytania z ID odbiorcy (`uri /packets?to=…`) i nagłówki
z podpisem. Z filtrem – nic z tego. Usunięcie filtra z `deploy/Caddyfile` daje `3 failed`.

Test samoczynny `Necris.exe --self-test raport.txt` na Windows Server 2025 (GitHub Actions,
4.12.2026; plik 51 MB):

```
pass qt: offscreen
pass account: ZA3I-HWQW-LQOA
pass encryption: 66 bytes
pass backup: saved and restored
pass pictures: bmp, gif, jpeg, png, webp
pass fonts: 56 families
pass https: 113 authorities (cacert.pem)
pass windows: 532x275, 800x600
OK
```

Ten test od razu znalazł prawdziwy błąd pakowania: w pierwszej budowie zabrakło modułu
`_cffi_backend`, przez który PyNaCl woła bibliotekę libsodium – program w ogóle by się nie
uruchomił, choć wszystkie zwykłe testy przechodziły. Poprawka: jawne dołączenie modułu
(`--hidden-import=_cffi_backend` w `tools/build_exe.py`). Drugi wniosek: pierwsza wersja kontroli
czcionek była za ostra (wymagała polskich liter w czcionce domyślnej, a Qt bierze brakujące znaki
z innych czcionek) – teraz sprawdza, czy **jakakolwiek** czcionka ma wszystkie polskie litery.

Duża kopia zapasowa (pomiar ręczny, kontener testowy 4 rdzenie; 5000 wiadomości + 57 plików
po 5 MB z losową zawartością):

| | Czas | Szczyt pamięci |
|---|---|---|
| zapis kopii (287 MB, prawdziwy koszt hasła) | 4,6 s | 1047 MB |
| odtworzenie (z nową bazą) | 13,4 s | 1046 MB |
| zapis bez kosztu hasła (dla porównania) | 1,4 s | 277 MB |
| odtworzenie bez kosztu hasła | 9,4 s | 78 MB |

Prawie cała pamięć to celowy koszt hasła: 1 GB dla hasła kopii (Argon2id „sensitive”, D-70),
256 MB dla hasła bazy. Same dane idą strumieniem po jednym pliku – obiekty Pythona przy zapisie
zajmowały najwyżej 23 MB (pomiar `tracemalloc`). Wniosek: kopia nie musi mieścić się w pamięci;
komputer z 4 GB RAM poradzi sobie z dowolnie dużą historią.

### Necris: WebSocket, widok rozmowy, kilka plików (etap 9)

Testy etapu 9 (Linux, 7.12.2026): kanał WebSocket po stronie serwera i klienta, filtr logów,
nowy widok rozmowy, folder danych i ikona:

```
pytest tests/test_server_push.py tests/test_push.py tests/test_logs.py \
       tests/test_conversation_view.py tests/test_config.py tests/test_icons.py
93 passed in 4.55s
pytest -k "post or files or twenty or eleven or before_stage_9 or 100_megabytes"
45 passed, 553 deselected in 3.87s
```

Serwer w Dockerze za Caddy, w tym sygnał WebSocket przechodzący przez Caddy (obraz zbudowany
z `server/requirements.lock`):

```
tests/test_docker.py::test_two_users_talk_through_caddy_and_the_server_container PASSED
tests/test_docker.py::test_plain_http_is_redirected_to_https PASSED
tests/test_docker.py::test_caddy_error_messages_reveal_no_client_or_request PASSED
============================== 3 passed in 14.40s ==============================
```

Testy znalazły po drodze prawdziwe błędy nowego widoku, zanim trafił do użytkownika:
- kółko myszy nad tekstem dymku nie przewijało rozmowy (Qt nie przekazuje dalej takiego
  zdarzenia) – teraz pole tekstu jawnie oddaje je rozmowie
  (`test_one_wheel_notch_moves_by_a_few_lines_even_past_a_very_long_message`);
- po dociągnięciu starszych wiadomości widok „skakał” – teraz pilnuje miejsca według dymka, który
  był na ekranie (`test_scrolling_to_the_top_adds_older_messages_and_keeps_the_place`);
- przy przełączaniu rozmów na zrzucie w trybie ciemnym zostawały „duchy” starych dymków
  (`test_switching_conversations_shows_only_the_new_one`);
- test zapomniany przy zmianie okna wyboru plików otwierał prawdziwe okno i czekał w nieskończoność
  – teraz każde nieprzygotowane okno wyboru pliku w testach kończy się od razu błędem
  (`tests/conftest.py`).

Ręczne uruchomienie testów na komputerze autora (Windows) znalazło prawdziwy błąd, którego nie
złapał szybszy komputer w CI: przy długiej rozmowie spóźnione „przewiń do najnowszej” potrafiło
zadziałać już **po** przewinięciu przez użytkownika do góry – widok skakał na dół, a dociągnięte
starsze wiadomości znikały z oczu. Poprawka: spóźnione przewinięcie jest pomijane, jeśli
użytkownik w międzyczasie przewinął (`client/gui/conversation.py`). Test odtwarzający tę
kolejność zdarzeń bez poprawki nie przechodzi
(`test_late_jump_to_the_newest_message_does_not_undo_scrolling_up`).

Dwa testy okien raz na kilka uruchomień w CI (raz Ubuntu, raz Windows) sprawdzały położenie
dymku, zanim Qt zdążył go ułożyć (wszystkie pozycje 0). To błąd testu, nie programu – użytkownik
widzi dymek dopiero po ułożeniu. Testy czekają teraz na ułożenie
(`test_my_messages_are_on_the_right_and_theirs_on_the_left`,
`test_dropped_files_wait_and_go_with_the_text_as_one_message`).

### Filmy, dźwięki i GIF-y (etap 10)

Testy etapu 10 (Linux, 7.12.2026): rozpoznanie formatów (`client/core/media.py`), sonda, okno
odtwarzacza, dźwięk w dymku, GIF, test samoczynny z punktami `video` i `sound`, oraz testy okien
z prawdziwym serwerem (film, dźwięk, GIF, prośba, zepsuty i przemianowany plik):

```
pytest tests/test_media.py tests/test_media_gui.py tests/test_self_test.py
63 passed in 3.45s
pytest tests/test_gui.py -k "film or sound or gif or nothing_plays"
7 passed, 63 deselected in 2.84s
```

Najważniejsze dowody:
- film od kontaktu ma klatkę z ▶ i otwiera się w odtwarzaczu
  (`test_film_from_a_contact_shows_its_first_frame_and_opens_in_the_player`), dźwięk gra
  w dymku (`test_sound_from_a_contact_plays_inside_the_bubble`), GIF rusza sam
  (`test_animated_gif_from_a_contact_moves_in_the_bubble`),
- w prośbie nic się nie odtwarza ani nie rusza (`test_nothing_plays_or_moves_in_a_request`),
- zepsuty film zostaje zwykłym plikiem (`test_broken_film_becomes_an_ordinary_file`),
- gra jedno nagranie naraz (`test_film_and_sound_do_not_play_at_the_same_time`),
- GIF staje poza widokiem i przy zminimalizowanym oknie (`test_gif_out_of_view_stops`,
  `test_gif_stops_while_the_window_is_minimised`),
- `.exe` bez dekodera filmów nie przejdzie testu samoczynnego
  (`test_a_film_the_packed_app_cannot_play_fails_the_self_test`).

Pierwszy przebieg CI po etapie 10.2 padł na Ubuntu jeszcze przed testami: Qt Multimedia
potrzebuje systemowej biblioteki VA-API (`libva-drm.so.2`), której nie ma na czystym serwerze
GitHuba. Lokalny kontener i Windows ją miały, więc błąd wyszedł dopiero w CI. Po jej dodaniu
drugi przebieg padł na następnej (`libpulse.so.0`, dźwięk w Linuksie). Zadania Linux instalują
teraz `libva2`, `libva-drm2`, `libva-x11-2`, `libvdpau1` i `libpulse0`, a osobny krok CI
sprawdza programem `ldd` wszystkie biblioteki Qt Multimedia naraz i wypisuje każdą brakującą –
kolejny brak wyjdzie od razu w całości, a nie po jednym na przebieg. Na Windows to niepotrzebne
(biblioteki są w PySide6).

Test rozmiarów okna sprawdza też okno odtwarzacza (jasne i ciemne) i rozmowę z filmem, dźwiękiem
i GIF-em. Zrzut pokazał, że w najmniejszym oknie suwak czasu ściskał się do kropki – dostał
najmniejszą szerokość. Testy GUI czekają na konkretny warunek (np. „klatka gotowa”), nie na
stały czas. Bez ekranu (CI) obraz filmu w oknie jest pusty – wygląd odtwarzanego filmu
sprawdza ręczna lista (D5–D9 w [11](11-test-reczny-windows.md)).

Przy zamykaniu etapu 10 pełne testy uruchomione 3 razy z rzędu dały:

```
658 passed, 3 skipped in 50.07s
1 failed, 657 passed, 3 skipped in 810.04s (0:13:30)
658 passed, 3 skipped in 47.18s
```

Błąd w drugim przebiegu to rzadkie zawieszenie kanału WebSocket z etapu 9
(`test_conversation_works_over_https`): serwer nie odpowiedział na otwarcie kanału w 10 s,
a biblioteka `websockets` czekała potem bez końca. Osobno test przeszedł 40 razy na 40, także przy
zajętym procesorze. Decyzją autora na razie tylko opisane – patrz
[07 – Ograniczenia](07-ograniczenia.md).

### Okno podglądu (etap 11)

Testy etapu 11 (Linux, 8.12.2026): samo okno na prawdziwych danych (zdjęcia rysowane przez Qt,
klipy MP4/WebM/GIF) oraz okna z prawdziwym serwerem:

```
pytest tests/test_media_viewer.py
24 passed in 1.30s
pytest tests/test_media_viewer.py tests/test_gui.py tests/test_gui_e2e.py \
       -k "viewer or photo or gif or two_users or picture or film or arrows or zoom"
40 passed, 61 deselected in 6.09s
```

- kliknięcie zdjęcia otwiera okno, a nie okno zapisu – test przerywa się, gdyby aplikacja
  zapytała o miejsce zapisu (`test_click_on_a_photo_opens_it_instead_of_saving`),
- strzałki idą po kolei i pomijają dźwięk i zwykły plik
  (`test_viewer_goes_through_the_photos_and_films_of_the_conversation`),
- zdjęcie z prośby dalej tylko się zapisuje, okno w ogóle nie powstaje
  (`test_photo_in_a_request_is_saved_not_opened`),
- test e2e w oknach (`test_two_users_talk_through_the_windows`) otwiera wysłane zdjęcie
  w podglądzie i zapisuje je stamtąd – zapisany plik jest bajt w bajt taki jak wysłany.

Test rozmiarów okna sprawdza okno podglądu ze zdjęciem i z filmem, w jasnym i ciemnym wyglądzie.
Test dokumentacji wyłapał odwołania do usuniętego pliku `video_player.py` i starej nazwy testu.

## Czego testy nie obejmują (jeszcze)

- działania na **Windows 10/11 dla użytkownika domowego** i wyglądu okien na prawdziwym
  ekranie (CI używa Windows Server 2025 bez ekranu) – do tego służy ręczna lista kontrolna
  [11 – Test ręczny na Windows](11-test-reczny-windows.md),
- certyfikatu od prawdziwego Let's Encrypt: testy używają certyfikatów z własnego urzędu
  testowego (trustme) i wewnętrznego urzędu Caddy; prawdziwy certyfikat sprawdza punkt B2 listy
  kontrolnej,
- prawdziwego dźwięku z głośników i płynności filmu – CI nie ma karty dźwiękowej ani ekranu
  (punkty D5–D9 listy kontrolnej),
- dużej kopii w testach automatycznych (byłyby zbyt wolne) – zmierzona ręcznie, wynik wyżej.
