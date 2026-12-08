# Specyfikacja (spec)

Opisuje, **co** ma robić pierwsza wersja. **Jak** to zbudujemy (języki, biblioteki, szyfrowanie) ustalimy w `plan.md`.

## 1. Użytkownik i tożsamość

- Przy pierwszym uruchomieniu klient sam tworzy użytkownikowi losowe ID. Nie ma rejestracji, maila, nicku ani numeru telefonu.
- ID jest powiązane z kluczem kryptograficznym użytkownika. Tylko właściciel ID może odbierać wiadomości wysłane na to ID.
- Użytkownik **nie widzi** swojego pełnego ID. Znajomym podaje tylko **krótki kod** (patrz „Kontakty”). Pełne ID działa „pod spodem”.
- **Profil (opcjonalny):** użytkownik może ustawić sobie nazwę wyświetlaną i awatar. Widzą je jego kontakty.
  - Nazwa nie musi być unikalna i nie służy do wyszukiwania. Kontakty nadal dodaje się wyłącznie po kodzie (czyli po ID).
  - Profil jest wysyłany kontaktom w postaci zaszyfrowanej, tak jak wiadomość. Serwer go nie widzi.
  - Nieznajomy zobaczy profil dopiero wtedy, gdy przyjmiemy jego prośbę o kontakt.
  - Profil dostają tylko kontakty, które już znają nasze ID (wymieniliśmy choć jedną wiadomość). Sam profil od nieznanego ID jest odrzucany – nie otwiera prośby.
  - Gdy ktoś, kogo dodaliśmy, pisze do nieznajomego, jego profil trafia do zakładki „Prośby” z dopiskiem, że nazwę i zdjęcie podał nadawca i **nie są sprawdzone** (obok kod nadawcy).
  - Awatar od innej osoby to zawsze mały obrazek PNG albo JPEG (najwyżej 100 KB i 256×256 px). Inny jest pomijany i zamiast niego widać pierwszą literę nazwy.
  - Gdy użytkownik zmieni nazwę albo awatar, kontakty dostają aktualizację.

## 2. Kontakty

- Kontakt dodaje się, wpisując jego **krótki kod**: 12 znaków, np. `K7QM-4XPA-3TRD`, łatwy do podyktowania. To jedyny sposób widoczny dla użytkownika.
  - Kod jest wyliczany z ID, więc dla danej osoby jest **zawsze ten sam**.
  - Żeby kod działał, serwer musi go znać. Użytkownik sam decyduje, kiedy go włączyć: przycisk „Włącz kod na 24 h”, potem kod znika z serwera.
  - Opcjonalnie (przełącznik w ustawieniach, domyślnie wyłączony) aplikacja **sama odnawia** kod, więc działa on, dopóki aplikacja jest uruchamiana przynajmniej raz na dobę.
  - Po wpisaniu kodu aplikacja pobiera z serwera pełne ID i **sama sprawdza**, czy pasuje do kodu. Nieuczciwy serwer nie może więc podsunąć innej osoby.
  - Pod spodem nadal działa wklejenie pełnego ID (np. do testów albo gdy serwer kodów nie odpowiada), ale interfejs o tym nie mówi.
- Domyślnie widać jego nazwę wyświetlaną i awatar. Można też nadać mu własną nazwę, która jest widoczna **tylko lokalnie** i nigdy nie trafia na serwer.
- **Prośby o kontakt:** pierwsza wiadomość od nieznanego ID trafia do osobnej zakładki. Użytkownik może ją przyjąć albo odrzucić.
  - Dopóki prośba nie jest przyjęta, nadawca **nie dostaje** potwierdzeń „dostarczono” (nie dowie się, czy odbiorca jest aktywny). Po przyjęciu potwierdzenia dla czekających wiadomości wysyłają się same.
  - Na prośbę nie da się odpisać przed jej przyjęciem.
  - Odrzucenie prośby = zablokowanie nadawcy i usunięcie rozmowy.
- **Zablokowane ID:** wiadomości od nich klient po cichu odrzuca (i usuwa z serwera). Odblokowanie sprawia, że aplikacja „zapomina” tę osobę – jej następna wiadomość przyjdzie jako nowa prośba.
- **Weryfikacja (opcjonalna):** dla każdego kontaktu aplikacja pokazuje krótki odcisk klucza. Obie osoby mogą go porównać i oznaczyć kontakt jako zweryfikowany.

## 3. Wiadomości

- Tylko rozmowy 1 na 1, bez grup.
- Można wysyłać tekst i pliki. Jedna wiadomość może zawierać tekst i kilka plików (do 10), razem najwyżej **20 MB**.
- Wszystko, czyli treść, pliki, nazwy plików i ich typ, jest szyfrowane na komputerze nadawcy. Odszyfrować może tylko odbiorca.
- Pliki dodaje się przyciskiem 📎 albo przeciągając je do okna; pokazują się nad polem tekstowym i wychodzą dopiero po wysłaniu wiadomości (Enter / „Wyślij”), razem z tekstem. Odebrane pliki zostają w zaszyfrowanej bazie; użytkownik zapisuje je na dysk przez „Zapisz jako…” (albo dwuklik).
- Obrazki od przyjętych kontaktów mają podgląd w rozmowie. Obrazki z próśb (od nieznajomych) nie są nawet otwierane – widać tylko nazwę pliku.
- Nazwa pliku nie może zawierać folderów ani znaków zakazanych w Windows (np. `..\hasla.txt` jest odrzucana po obu stronach).
- Nadawca widzi stan wiadomości: **wysłano** (dotarła na serwer) i **dostarczono** (odebrał ją komputer adresata).
- Potwierdzenie dostarczenia wysyła klient adresata, zaszyfrowane. Nie ma informacji, czy adresat wiadomość przeczytał. Zgubione potwierdzenie nie jest wysyłane ponownie (nadawca widzi wtedy tylko „wysłano”).
- Wiadomość, której nie da się wysłać z powodu braku sieci, pełnej skrzynki adresata lub zbyt szybkiego wysyłania, czeka i jest wysyłana automatycznie później. Przy trwałej odmowie serwera dostaje stan **nie wysłano**.

## 4. Serwer

- Przyjmuje zaszyfrowane paczki i przechowuje je, dopóki odbiorca ich nie odbierze.
- Wie tylko: od jakiego ID, do jakiego ID, rozmiar paczki i kiedy przyszła.
- Po odebraniu przez odbiorcę paczka jest od razu usuwana.
- Paczka nieodebrana w ciągu **24 godzin** jest usuwana.
- Nie zapisuje adresów IP ani innych logów, które pozwalają zidentyfikować użytkownika.
- Każdy może postawić własny serwer. Klient ma wpisany serwer domyślny, ale w ustawieniach można podać adres innego.
- Połączenie klient–serwer jest dodatkowo szyfrowane (HTTPS). Zwykłe `http://` aplikacja przyjmuje tylko dla serwera na tym samym komputerze albo w sieci domowej, np. do testów i prezentacji.

## 5. Klient

- Nazwa aplikacji: **Necris**.
- Aplikacja na komputer, w pierwszej wersji **tylko Windows**.
- Lekka i minimalistyczna: lista rozmów, okno rozmowy, prośby o kontakt, ustawienia.
- **Nowe wiadomości:** licznik nieprzeczytanych przy rozmowie („Bartek (2)”) i w tytule okna, a ikona aplikacji (także na pasku zadań) dostaje czerwoną kropkę. Bez dymków Windows, bo Windows zapisuje ich historię na dysku bez szyfrowania. Licznik jest liczony tylko u odbiorcy; nadawca nie dostaje informacji „przeczytano”.
- Historia rozmów i kontakty są zapisywane na dysku w postaci zaszyfrowanej. Przy uruchomieniu aplikacja pyta o hasło. Klucz z hasła jest wyliczany celowo powoli (ok. 0,4 s, 256 MB pamięci), żeby zgadywanie hasła ze skradzionego pliku było kosztowne.
- Użytkownik może ręcznie usunąć pojedynczą rozmowę.
- Tekst wiadomości można zaznaczać myszą i kopiować (fragment albo całość).
- Nowe wiadomości docierają od razu (stałe połączenie z serwerem), a nie co kilka sekund.
- **Kopia zapasowa (opcjonalna):** użytkownik może zapisać do pliku **wszystko**: ID i klucze, kontakty (z nazwą własną, sprawdzeniem i blokadami), swój profil, adres serwera, ustawienia, całą historię i przesłane pliki. Plik jest zaszyfrowany osobnym hasłem kopii (co najmniej 12 znaków) i chroniony mocniej niż baza (ok. 2–3 s i 1 GB pamięci na jedną próbę hasła). Kopię zapisuje się w Ustawieniach, a odtwarza na ekranie startowym nowego komputera („Mam kopię zapasową”). Przy zapisie i odtwarzaniu aplikacja ostrzega: „Używaj konta tylko na jednym komputerze naraz. Na starym komputerze usuń konto lub przestań go używać.” Bez kopii utrata komputera oznacza utratę ID.

## 6. Poza pierwszą wersją

- grupy, rozmowy głosowe i wideo,
- Linux, macOS, telefony, przeglądarka,
- ukrywanie IP przez Tor; ukrycie adresu to sprawa użytkownika, np. przez VPN,
- potwierdzenia przeczytania, status „online”, informacja „pisze…”,
- używanie jednego ID na kilku komputerach naraz.

## 7. Do rozstrzygnięcia w planie

- konkretny sposób szyfrowania i biblioteki,
- język i technologia klienta oraz serwera,
- ochrona serwera przed zalewaniem go śmieciowymi paczkami (spam, przepełnienie dysku).
