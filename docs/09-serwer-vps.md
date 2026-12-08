# 09 – Serwer w internecie (VPS z domeną) krok po kroku

Ta instrukcja prowadzi od zera do działającego serwera pod adresem
`https://necris.twoja-domena.pl`. Zajmuje ok. godziny, z czego większość to czekanie na
domenę i DNS. Nie trzeba znać Linuksa – wystarczy przepisywać polecenia.

Na serwerze działają dwa programy w kontenerach Docker (pliki w folderze `deploy/`):

- **serwer komunikatora** (`Dockerfile`) – ten sam co na próbę na własnym komputerze;
- **Caddy** (`deploy/Caddyfile`) – „bramka” od strony internetu: sam zdobywa darmowy certyfikat
  HTTPS od Let's Encrypt, sam go odnawia i przekazuje ruch do serwera. Nie zapisuje adresów IP
  (D-82).

```mermaid
flowchart LR
    K["Necris.exe<br/>(Twój komputer)"] -- "HTTPS (443)" --> C["Caddy<br/>certyfikat Let's Encrypt"]
    C -- "wewnętrzna sieć Dockera" --> S["serwer komunikatora<br/>(port 8000, niewidoczny z zewnątrz)"]
    S --- D[("wolumen /data<br/>paczki do 24 h")]
```

## 1. Co kupić

Potrzebne są dwie rzeczy: **VPS** (wirtualny komputer w internecie, włączony całą dobę) i
**domena** (nazwa, pod którą go znajdziesz). Mogą być u dwóch różnych firm – łączy je jeden wpis
DNS. Ceny sprawdzaj przy zakupie, zmieniają się.

| | Wybór autora (D-89) | Dlaczego |
|---|---|---|
| **VPS** | **Contabo Cloud VPS** (najmniejszy pakiet, centrum danych w Niemczech), system **Ubuntu 24.04**, okres **12 miesięcy** | tani, własny adres IPv4 i IPv6, pełny dostęp administratora; przy okresie krótszym niż 12 miesięcy Contabo dolicza opłatę za uruchomienie |
| **Domena** | dowolna z rozsądną ceną **odnowienia**, np. .pl w OVHcloud (ok. 21 zł brutto za 1. rok, potem ok. 73 zł/rok) | serwer komunikatora potrzebuje tylko subdomeny, np. `necris.twoja-domena.pl` – może to być domena, którą już masz |

Na co uważać:

- **Cena odnowienia domeny** – promocje „.pl za 1 zł” u niektórych firm kończą się odnowieniem
  za 200–300 zł (np. nazwa.pl, home.pl). Sprawdź cenę **drugiego** roku.
- **Własny adres IPv4** – na najtańszych serwerach ze wspólnym adresem (NAT, np. Mikr.us)
  porty 80 i 443 nie są Twoje i Caddy nie dostanie certyfikatu.
- **Inne dobre opcje VPS:** OVHcloud (panel po polsku; w grudniu 2026 najmniejszy pakiet w
  Polsce był niedostępny), Hetzner, DigitalOcean, Azure for Students.
  Darmowy Oracle Cloud odradzam – potrafi wyłączyć „bezczynny” serwer.

## 2. Zamówienie VPS (Contabo)

1. Na stronie Contabo wybierz **Cloud VPS**, okres **12 miesięcy**, region **European Union
   (Germany)**, system **Ubuntu 24.04**. Ustaw hasło administratora (`root`) – zapisz je.
2. Zapłać. Po kilku minutach – czasem kilku godzinach – przyjdzie e-mail z **adresem IPv4**
   serwera (np. `161.97.10.20`).
3. **Zapora w panelu Contabo** (jeśli jest włączona): w panelu klienta, w ustawieniach zapory
   serwera, zezwól na porty **22** (logowanie), **80** i **443**. Bez 80 i 443 Caddy nie dostanie
   certyfikatu.

## 3. Domena i wpis DNS

1. Kup domenę (np. `jankowalski.pl`) albo użyj tej, którą już masz.
2. W panelu firmy, w której jest domena, otwórz **strefę DNS** i dodaj rekord:
   - typ: **A**,
   - subdomena (nazwa, host): `necris`,
   - cel (wartość): **adres IPv4 Twojego VPS**.
   W OVHcloud: **Web Cloud → Nazwy domen → Twoja domena → Strefa DNS → Dodaj rekord**.
3. Jeśli w strefie jest rekord **AAAA** dla `necris` albo rekord **`*`** (wszystkie subdomeny)
   wskazujący gdzie indziej – usuń go. Let's Encrypt sprawdza oba adresy i nie wyda certyfikatu,
   gdy jeden prowadzi w złe miejsce.
4. Poczekaj 5–30 minut. Sprawdź na swoim komputerze w PowerShellu:

   ```powershell
   nslookup necris.jankowalski.pl
   ```

   W odpowiedzi musi być **tylko** adres IP Twojego VPS. Dopiero wtedy przejdź dalej.

Adres serwera będzie wtedy: `https://necris.jankowalski.pl`.

## 4. Logowanie na serwer

Na Windows 10/11 w PowerShellu:

```powershell
ssh root@161.97.10.20
```

(zamiast `161.97.10.20` wpisz adres IP z e-maila). Za pierwszym razem odpowiedz `yes`, potem
podaj hasło – **przy wpisywaniu i wklejaniu hasła nic się nie wyświetla**, to normalne; wklej je
prawym przyciskiem myszy i naciśnij Enter. Od tej chwili polecenia wpisujesz **na serwerze**.

Pierwsze porządki – aktualizacja systemu i zapora na serwerze (otwarte tylko SSH, 80 i 443):

```bash
apt update && apt upgrade -y
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable
```

## 5. Instalacja Dockera

Ubuntu 24.04 ma Dockera w swoich pakietach:

```bash
apt install -y docker.io docker-compose-v2 git
docker compose version
```

(Na serwerach, gdzie logujesz się zwykłym użytkownikiem, np. `ubuntu` w OVHcloud, dodaj
`sudo` przed poleceniami i dopisz się do grupy Dockera: `sudo usermod -aG docker ubuntu`,
potem wyloguj i zaloguj ponownie.)

## 6. Pobranie projektu

Repozytorium jest prywatne, więc serwer potrzebuje klucza tylko do odczytu:

1. Na GitHubie: **Settings → Developer settings → Personal access tokens → Fine-grained tokens
   → Generate new token**; „Repository access”: tylko `Necris`; „Permissions → Contents”:
   **Read-only**. Skopiuj token (zaczyna się od `github_pat_`).
2. Na serwerze:

   ```bash
   git clone https://github.com/sierdza/Necris.git
   ```

   Login: Twoja nazwa na GitHubie, hasło: **token** (nie hasło do GitHuba). Token się nie
   wyświetla przy wklejaniu (prawy przycisk myszy) – to normalne, naciśnij Enter.

## 7. Uruchomienie

```bash
cd Necris/deploy
cp .env.example .env
nano .env
```

W edytorze zmień linię na swoją domenę, np. `DOMAIN=necris.jankowalski.pl`, zapisz
(**Ctrl+O**, **Enter**) i wyjdź (**Ctrl+X**). Start:

```bash
docker compose up -d --build
```

Pierwszy raz trwa 2–3 minuty (budowa obrazu serwera, pobranie Caddy, certyfikat).
Sprawdzenie:

```bash
docker compose ps
```

Obie usługi mają stan `Up` (serwer także `healthy`). Na swoim komputerze otwórz w przeglądarce
`https://necris.jankowalski.pl/health` – ma się pokazać `{"status":"ok"}` i kłódka
w pasku adresu.

Gotowe: ten adres (`https://necris.jankowalski.pl`) wpisujesz w aplikacji jako adres
serwera (instrukcja: [10 – Instrukcja użytkownika](10-instrukcja-uzytkownika.md)).

Serwer włącza się sam po restarcie VPS (`restart: unless-stopped`). Certyfikat odnawia się sam.

## 8. Aktualizacja do nowej wersji

```bash
cd ~/Necris && git pull && cd deploy && docker compose up -d --build
```

Wiadomości czekające na odbiór zostają (są w wolumenie `server-data`, nie w obrazie).
Przerwa trwa kilka sekund; aplikacje w tym czasie pokażą „Brak połączenia z serwerem…” i same się połączą, a niewysłane wiadomości wyślą później.

**Aktualizacja do etapu 9 (Necris).** Te same polecenia co wyżej. Serwer dostaje kanał
WebSocket `/ws` (Caddy przekazuje go bez żadnych zmian w konfiguracji), większe paczki (do ok.
28 MB) i skrzynki po 100 MB. Sprawdzenie po aktualizacji:

```bash
docker compose ps
```

```bash
docker compose logs server --tail 20
```

W logu serwera nie ma linii o połączeniach WebSocket ani adresów IP. Po aktualizacji serwera
**każdy** użytkownik musi pobrać nowy `Necris.exe` – stara aplikacja nie rozumie wiadomości
z kilkoma plikami. Konto przenosi się samo (folder `Komunikator` → `Necris` przy pierwszym starcie).

## 9. Gdy coś nie działa

| Objaw | Co sprawdzić |
|---|---|
| przeglądarka: „nie można połączyć” | `docker compose ps` – czy obie usługi `Up`? Zapora: `ufw status` i zapora w panelu Contabo – czy 80 i 443 są `ALLOW`? |
| przeglądarka: błąd certyfikatu, aplikacja: „Serwer ma nieprawidłowy certyfikat HTTPS…” | DNS jeszcze nie wskazuje na serwer (`nslookup`, punkt 3) albo zły rekord AAAA. Po poprawce: `docker compose restart caddy` i poczekaj minutę. |
| co mówi Caddy? | `docker compose logs caddy --tail 50` – wpisy o certyfikacie (`certificate obtained successfully` = dobrze). Logi nie zawierają adresów IP. |
| co mówi serwer? | `docker compose logs server --tail 50` |
| `DOMAIN` – błąd przy starcie | brak pliku `.env` albo linii `DOMAIN=…` w nim (punkt 7) |
| Let's Encrypt: „too many certificates” | zbyt wiele prób z tą samą domeną – odczekaj godzinę; nie usuwaj wolumenu `caddy-data` (tam jest certyfikat) |

Zatrzymanie serwera: `docker compose down` (dane zostają). Usunięcie wszystkiego razem z
czekającymi paczkami i certyfikatem: `docker compose down -v`.

## Bezpieczeństwo i prywatność na VPS

- Na zewnątrz otwarte są tylko porty 80 (przekierowanie na HTTPS) i 443; serwer komunikatora jest
  osiągalny tylko przez Caddy (D-83).
- Serwer w kontenerze działa jako zwykły użytkownik, nie administrator (D-84).
- Ani serwer, ani Caddy nie zapisują adresów IP, adresów zapytań ani nagłówków; Caddy dodatkowo
  nie przekazuje adresu klienta do serwera (D-82). Pilnują tego testy
  `test_caddy_error_messages_reveal_no_client_or_request` i `test_caddy_keeps_no_access_log`.
- Firma hostingowa (OVH) technicznie może podsłuchać ruch na swoim serwerze – ale widzi tylko
  zaszyfrowane paczki E2E, tak jak sam serwer ([04 – Model zagrożeń](04-bezpieczenstwo.md)).
