# 08 – Pytania na obronę

Prawdopodobne pytania komisji i recenzenta z krótką odpowiedzią i wskazaniem, gdzie pokazać
szczegóły.

---

**Dlaczego nie użyliście gotowego protokołu Signal?**
Biblioteka libsignal ma licencję AGPL (wymusza otwarcie całego projektu na tej licencji)
i jest trudna w użyciu poza ekosystemem Signala; biblioteki Double Ratchet w Pythonie są mało
popularne. Wybraliśmy prostszą, audytowaną konstrukcję Box z PyNaCl i świadomie opisaliśmy brak
forward secrecy jako ograniczenie. → [02](02-kryptografia.md), [07](07-ograniczenia.md), D-16

**Czy napisaliście własną kryptografię?**
Nie. Wszystkie algorytmy pochodzą z PyNaCl (libsodium). Nasza praca to ich złożenie
(np. ID z sumą kontrolną, podpisywanie zapytań, indeksy z kluczem) i testy, w tym testy ataków.
→ [02](02-kryptografia.md)

**Skąd użytkownik wie, że rozmawia z właściwą osobą?**
ID jest kluczem publicznym, więc podszywająca się osoba ma inne ID (a więc i inny kod). Kod
przekazuje się innym kanałem, a dodatkowo można porównać odcisk klucza (`0965 CB00 …`). Klient
sam sprawdza, czy ID z serwera pasuje do wpisanego kodu. → `test_substituted_id_behind_a_code_is_rejected`

**Co może zrobić złośliwy administrator serwera?**
Zobaczyć metadane (kto do kogo, kiedy, ile) i nie doręczyć wiadomości. Nie może odczytać treści,
podszyć się pod użytkownika ani podmienić kontaktu przy kodzie. → [04](04-bezpieczenstwo.md#nieuczciwy-serwer)

**Czy z krótkiego kodu na serwerze da się odtworzyć klucz i podpisywać jako ktoś inny?**
Nie. Kod to skrót klucza **publicznego**. Do podpisu potrzebny jest klucz prywatny, którego nie da
się wyliczyć z publicznego (na tym opiera się kryptografia klucza publicznego). Serwer i tak zna
wszystkie ID z adresowania paczek. → `test_someone_elses_signature_is_rejected`, `test_eve_cannot_send_as_alice`

**Jak serwer uwierzytelnia użytkownika bez hasła?**
Każde zapytanie jest podpisane kluczem prywatnym. Podpis obejmuje metodę, ścieżkę, czas, losowy
nonce i skrót treści. Serwer odrzuca zapytania starsze niż 5 minut i powtórzone.
→ [03](03-protokol.md#podpisywanie-zapytań)

**Co się stanie, gdy ktoś ukradnie laptopa?**
Baza jest zaszyfrowana kluczem z hasła (Argon2id, 256 MB, 0,4 s na próbę). Bez hasła plik nie
zdradza treści ani nawet tego, z kim użytkownik pisze. → `test_database_file_reveals_nothing_readable`

**Skąd pewność, że serwer nie zapisuje adresów IP?**
Test uruchamia prawdziwy proces serwera, wymienia wiadomości i przeszukuje cały jego log.
Próba kontrolna z włączonym logiem dostępu pokazuje, że test wykryłby wyciek.
→ `test_message_exchange_over_real_http_leaves_nothing_in_logs`, `test_control_uvicorn_with_access_log_would_leak_client_ip`

**Skąd pewność, że wiadomość naprawdę znika z serwera?**
Paczka jest usuwana po odbiorze lub po 24 h, a `secure_delete` nadpisuje dane zerami. Test
szuka treści w surowym pliku bazy po usunięciu. → `test_acknowledged_packet_leaves_no_trace_in_the_database_file`

**Jak zapewniliście jakość kodu?**
Linter (ruff, z regułami bezpieczeństwa) i wszystkie testy uruchamiają się automatycznie przed
każdym commitem. Dla kluczowych zabezpieczeń wykonano próby kontrolne – celowe zepsucie kodu
powoduje niezaliczenie odpowiedniego testu. → [05](05-testy.md)

**Dlaczego Python, a nie język „bezpieczniejszy”, np. Rust?**
Projekt ma być zrozumiały i możliwy do utrzymania przez studenta. Krytyczna kryptografia i tak
działa w libsodium (C, audytowane), a Python odpowiada tylko za logikę. → D-13

**Co jeśli użytkownik pomyli się przy przepisywaniu kodu?**
Kod z literówką to inny kod. Szansa, że należy do kogoś, kto akurat ma włączony kod, jest znikoma
(2⁶⁰ możliwych kodów), więc aplikacja odpowie „nie ma takiego kodu”. Pełne ID, używane pod spodem,
ma sumę kontrolną, która wykrywa literówki. → `test_unknown_code_is_reported`, `test_typo_in_id_is_detected`

**Dlaczego okno się nie zawiesza, gdy serwer nie odpowiada?**
Wszystkie zapytania do serwera idą w osobnym wątku roboczym. Okno dostaje tylko wynik (sygnał Qt)
i odświeża listy z lokalnej bazy. → [01](01-architektura.md#okna-etap-5), D-39

**Skąd wiadomo, że okno działa na laptopie z powiększeniem 150%?**
Test rozmiarów okna uruchamia każde okno przy 100%, 125% i 150% i w rozmiarach ekranów typowych
dla Windows. Sprawdza, czy nic nie wychodzi poza okno, nie jest ucięte i nie nachodzi na siebie.
Próby kontrolne pokazują, że test wykrywa zepsuty układ. → `test_nothing_is_hidden_cut_or_overlapping`, [05](05-testy.md)

**Dlaczego aplikacja nie pokazuje dymków Windows o nowej wiadomości?**
Windows zapisuje historię powiadomień w pliku na dysku bez szyfrowania. Treść albo nawet nadawca
w dymku trafiłyby tam poza naszą zaszyfrowaną bazę. Zamiast tego jest licznik nieprzeczytanych
i czerwona kropka na ikonie. → D-46, [04](04-bezpieczenstwo.md)

**Skoro użytkownik widzi tylko 12-znakowy kod, czy to nie osłabia bezpieczeństwa?**
Nie. Szyfrowanie i podpisy dalej używają pełnego klucza (ID). Kod służy tylko do znalezienia ID
na serwerze, a aplikacja sprawdza, czy ID z serwera daje ten sam kod. Podrobienie wymagałoby ok.
2⁶⁰ prób. → D-27, D-49, `test_substituted_id_behind_a_code_is_rejected`

**Czy obcy może przysłać złośliwy obrazek?**
Może przysłać plik, ale aplikacja nie otwiera obrazków z próśb – widać tylko nazwę. Od kontaktów
obrazek jest dekodowany dopiero po sprawdzeniu formatu i wymiarów z nagłówka („bomba
dekompresyjna” 100 000×100 000 px jest odrzucana). Awatar musi być małym PNG albo JPEG.
→ D-53, D-59, `test_picture_in_a_request_gets_no_preview`, `test_picture_claiming_huge_dimensions_is_not_decoded`

**Co jeśli ktoś w prośbie nazwie się „Bank PKO” i doda logo?**
Aplikacja pokazuje dopisek, że nazwę i zdjęcie podał nadawca i nie są sprawdzone, oraz jego kod.
Prawdziwą tożsamość potwierdza tylko kod przekazany innym kanałem albo odcisk klucza.
→ D-57, `test_request_shows_the_senders_name_with_a_warning`

**Czy plik o nazwie `..\\..\\autostart.bat` może się zapisać w złym miejscu?**
Nie. Nazwa z folderami lub znakami zakazanymi w Windows jest odrzucana i przy wysyłce, i przy
odbiorze. Odebrany plik w ogóle nie jest zapisywany sam – trafia na dysk tylko tam, gdzie wskaże
użytkownik w oknie „Zapisz jako…”. → D-51, `test_file_names_with_paths_or_forbidden_characters_are_rejected`

**Gdzie leżą odebrane pliki?**
W zaszyfrowanej bazie, tym samym kluczem co historia. Usunięcie rozmowy usuwa je i nadpisuje
zerami. → D-51, `test_deleting_a_conversation_removes_its_files_from_the_file`

**Co się stanie, jeśli ktoś ukradnie plik kopii zapasowej?**
Bez hasła kopii nie odczyta niczego – cały plik jest zaszyfrowany. Każda próba zgadnięcia hasła
kosztuje go 1 GB pamięci i ok. 3 s, a hasło ma co najmniej 12 znaków. → D-70,
`test_backup_file_does_not_reveal_content`, `test_wrong_backup_password_is_detected`

**Czy ktoś może zmienić kopię tak, żeby po odtworzeniu podmienić np. klucz kontaktu?**
Nie bez hasła. Każdy kawałek pliku ma znacznik uwierzytelnienia; zmiana bajtu, zamiana kolejności
albo ucięcie końca są wykrywane, a odtwarzanie przerywane bez zostawiania połowy konta.
→ D-75, D-77, `test_any_changed_byte_is_detected`, `test_swapped_pieces_are_detected`, `test_cut_off_backup_is_detected`

**Dlaczego nie zwykły SecretBox, jak w bazie?**
SecretBox szyfruje jedną wiadomość w całości, więc kopia na kilkaset MB musiałaby cała zmieścić się
w pamięci. secretstream (też z libsodium) dzieli dane na kawałki, a mimo to wykrywa ich zamianę
i ucięcie pliku. → D-75, [02](02-kryptografia.md#8-kopia-zapasowa)

**Co, jeśli użytkownik odtworzy konto na nowym komputerze, a stary dalej działa?**
Oba komputery mają ten sam klucz i tę samą skrzynkę na serwerze, więc wiadomość odbierze ten, który
pierwszy się zsynchronizuje. Dlatego aplikacja przy zapisie i odtwarzaniu wyraźnie ostrzega, żeby
na starym komputerze usunąć konto lub przestać go używać. Pełna obsługa wielu urządzeń to rozszerzenie
na przyszłość. → D-72, [07](07-ograniczenia.md)

**Wiadomości, które przyszły, gdy komputer był zepsuty – przepadły?**
Nie, jeśli konto zostanie odtworzone w ciągu 24 h: czekają na serwerze i trafiają do odtworzonego
konta przy pierwszej synchronizacji. → `test_restored_account_keeps_talking_through_real_server`

## Wdrożenie i aplikacja dla Windows (etap 8)

**Po co HTTPS, skoro wiadomości i tak są szyfrowane E2E?**
E2E chroni treść, ale bez HTTPS podsłuchujący widziałby metadane z zapytań (ID odbiorcy w adresie,
nagłówki, rozmiary paczek), a ktoś na trasie mógłby podszyć się pod serwer i np. odpowiadać, że
kod kontaktu wskazuje inne ID (to i tak wykrywa sprawdzenie kodu, ale lepiej nie dawać okazji).
Dlatego adres w internecie musi być `https://`, a `http://` działa tylko lokalnie.
→ D-81, `test_plain_http_to_the_internet_is_refused`

**Skąd aplikacja wie, że rozmawia z prawdziwym serwerem?**
Z certyfikatu HTTPS wystawionego przez Let's Encrypt dla domeny serwera; aplikacja sprawdza go
na liście zaufanych wystawców. Certyfikat od nieznanego wystawcy albo dla innej nazwy jest
odrzucany i aplikacja mówi to wprost. → D-88, `test_certificate_from_an_unknown_authority_is_refused`,
`test_certificate_for_another_name_is_refused`

**Caddy stoi przed serwerem – czy on nie zapisuje adresów IP?**
Domyślnie prowadziłby log błędów z adresem klienta. Konfiguracja wyłącza log zapytań, a komunikaty
Caddy przepuszcza przez filtr usuwający adres, port, adres zapytania i nagłówki; adresu klienta
nie przekazuje też serwerowi. Test uruchamia prawdziwe kontenery i przeszukuje ich logi; próba
kontrolna bez filtra pokazała IP i ID odbiorcy. → D-82,
`test_caddy_error_messages_reveal_no_client_or_request`

**Skąd wiadomo, że `.exe` działa, skoro testy chodzą na zwykłym Pythonie?**
Po spakowaniu plik sam się sprawdza (`--self-test`): zakłada próbne konto, szyfruje, robi kopię,
dekoduje obrazki, sprawdza czcionki i certyfikaty, rysuje okna. Pierwsza budowa od razu wykazała
brak modułu `_cffi_backend` – program by się nie uruchomił, choć wszystkie zwykłe testy przechodziły.
→ D-87, `test_self_test_passes_and_reports_every_check`, [05](05-testy.md#wdrożenie-i-plik-exe-etap-8)

**Dlaczego Windows ostrzega „Nieznany wydawca”? Czy to bezpieczne?**
Plik nie ma płatnego podpisu cyfrowego (kilkaset zł rocznie). Ostrzeżenie mówi tylko, że Microsoft
nie zna autora – nie że plik jest groźny. Instrukcja każe uruchamiać wyłącznie plik z repozytorium
projektu. → D-86, [10](10-instrukcja-uzytkownika.md)

**Czy firma hostingowa może czytać wiadomości?**
Nie. Ma fizyczny dostęp do VPS, więc widzi to co serwer: zaszyfrowane paczki i metadane (kto do
kogo, kiedy, ile), ale nie treść ani kluczy. → [04](04-bezpieczenstwo.md), [07](07-ograniczenia.md)

**Ile kosztuje utrzymanie?**
Ok. 262 zł w pierwszym roku (VPS ok. 20 zł/mies. + domena .pl), potem ok. 314 zł/rok.
→ D-89, [09](09-serwer-vps.md)

**Po co WebSocket, skoro i tak trzeba pobrać paczkę osobnym zapytaniem?**
Kanał mówi tylko „masz paczkę” – bez nadawcy, rozmiaru i treści. Pobieranie, odszyfrowanie
i potwierdzenie zostały takie same jak wcześniej i są już sprawdzone testami. Wiadomość dochodzi
od razu, a serwer dostaje kilka razy mniej zapytań niż przy odpytywaniu co 5 s.
→ D-94–D-96, [03](03-protokol.md)

**Czy otwarte połączenie WebSocket nie zdradza, kto jest teraz online?**
Serwer i tak widzi zapytania aktywnego klienta, więc kanał nie dodaje nowej wiedzy. Nie zapisuje
też połączeń w logach (filtr usuwa takie linie i adresy IP). Inni użytkownicy nie widzą niczego.
→ D-97, [04](04-bezpieczenstwo.md)

**Dlaczego limit 20 MB na wiadomość?**
Cała wiadomość jest szyfrowana jako jedna paczka i trzymana w pamięci. 20 MB mieści zdjęcia
z telefonu i dokumenty, a mały VPS obsłuży wielu użytkowników (skrzynka 100 MB na ID). Większe
pliki wymagałyby dzielenia na części. → D-100, [07](07-ograniczenia.md)

**Skąd nazwa i logo? Czy to nie naruszenie praw Epic Games?**
Nazwa i styl to nawiązanie do Unreal Tournament 99; logo jest narysowane od zera w kodzie (własne
kształty, bez grafik z gry). Do pracy inżynierskiej to wystarcza; przy wydaniu publicznym trzeba
by sprawdzić znaki towarowe albo zmienić nazwę. → D-92

## Filmy, dźwięki i GIF-y (etap 10)

**Czy odtwarzanie filmów nie osłabia prywatności?**
Film jest odszyfrowywany do pamięci i stamtąd odtwarzany (`QBuffer`), nie powstaje żaden plik
tymczasowy. Na dysk trafia tylko przez „Zapisz jako…”. → D-108, D-51

**Dlaczego film od nieznajomego się nie odtwarza?**
Dekoder FFmpeg to duży program w C. Specjalnie przygotowany plik mógłby wykorzystać błąd w nim.
Dopóki nie przyjmiesz prośby, plik w ogóle nie trafia do dekodera – tak samo jak zdjęcia.
→ D-109, D-53, [04](04-bezpieczenstwo.md)

**Skąd aplikacja wie, że plik to film, skoro nazwę wybiera nadawca?**
Z pierwszych bajtów pliku (np. `ftyp` w MP4, nagłówek EBML w WebM). Zmiana nazwy nic nie daje,
a nieznane formaty zostają zwykłym plikiem. → D-103, `test_renamed_film_is_recognised_by_its_content`

**Jak sprawdzacie, że w `.exe` nie brakuje bibliotek do filmów?**
Po zbudowaniu CI uruchamia `Necris.exe --self-test`. Punkty `video` i `sound` odczytują wbudowane
małe klipy MP4 i MP3 – bez dekodera test się nie powiedzie. → D-110

## Okno podglądu (etap 11)

**Czy powiększanie zdjęć w pełnym rozmiarze nie jest groźne?**
Pełne zdjęcie przechodzi przez ten sam czytnik co mały podgląd: najpierw sprawdzany jest format
i liczba pikseli (do ok. 40 mln), dopiero potem dekodowanie, z limitem pamięci Qt. Zdjęć od
nieznajomych okno w ogóle nie otwiera. → D-114, D-53
