# ScreenDeck - niezależny przegląd kodu

Zakres: HEAD `a0a90457a0f4659ff873841e27e6f91bf18362ea`, gałąź `main`. Porównanie zmian do `f5ba172`.

CodeRabbit został uwierzytelniony i uruchomiono przegląd zakresu `f5ba172..HEAD`. Wynik automatyczny może być dostępny dopiero po zakończeniu analizy. Poniższy raport zawiera weryfikację ręczną aktualnego kodu i testów.

| severity | plik:linia | problem | propozycja poprawki | test |
|---|---|---|---|---|
| blocker | `screendeck/web/server.py:41-49,173-175` | `/api/state` nie jest chroniony PINem i zwraca pełne konfiguracje providerów, w tym potencjalnie pola `headers` z tokenami. Przy `bind` poza loopbackem to ujawnia sekrety konfiguracji osobie bez PINu. | Zwrócić z publicznego state tylko bezpieczne pola providerów albo wymagać PINu dla `/api/state`; trwale usunąć/zasłonić `headers`, URL-e z hasłami i ścieżki socketów. | Test state bez PINu z providerem HTTP mającym `Authorization`; potwierdzić brak tokenu i pól sekretów. |
| major | `screendeck/devices/ly.py:51-69` | Aktualny chunk counter nadal ma bug przy dokładnej wielokrotności payloadu 496 B: `count = total // payload + 1`, więc 496 B daje 2 chunki i ostatni chunk ma `dlen=0`. Ten sam warunek nie został naprawiony ani objęty testem exact multiple. | Zastosować `count = (total + payload - 1) // payload`; dla `total == 0` ustawić sensowną klatkę lub odrzucić pusty JPEG. | Testy dla 496, 992, 496×16 i porównać liczbę, indeks, `dlen` oraz długość po paddingu. |
| major | `screendeck/providers/http.py:38-47`, `screendeck/web/server.py:48-75` | HTTP provider nadal akceptuje dowolny `http://`/`https://` URL i może dotrzeć do loopbacka, prywatnych IP lub cloud metadata. Ten sam zapis można ustawić przez `/api/config` i `/api/provider`, więc dostaje się SSRF. | Dodać jawną allowlistę hostów lub domyślnie blokować loopback, private/link-local/reserved; obsługiwać przekierowania i IPv4/IPv6. | Testy dla 127.0.0.1, 10/8, 169.254.169.254, `[::1]` i przekierowania. |
| major | `screendeck/providers/images.py:27-58`, `screendeck/providers/docker.py:28-46` | Provider images może wskazać dowolny dostępny katalog, a Docker dowolny socket. Dostęp jest zapisowy i od użytkownika wymagany PIN przy zdalnym bindzie, ale przy tym ma szeroki wpływ lokalny. | Ustawić allowlistę katalogów i socketów albo pozostawić je wyłącznie w trybie operatora poza API. | Testy dla katalogu poza allowlistą i socketu innego niż `/var/run/docker.sock`. |
| major | `screendeck/web/server.py:126-127` | CSP pozwala na `script-src 'unsafe-inline'` i `style-src 'unsafe-inline'`. New code nie używa `innerHTML`, ale CSP nie zatrzyma skryptu inline po nowej regresji XSS. | Przenieść skrypt do osobnego pliku lub użyć nonce/hash i usunąć `unsafe-inline`; rozważyć `object-src 'none'`, `base-uri 'none'`, `frame-ancestors 'none'`. | Test przeglądarkowy z injectem przez provider i test polityki CSP bez inline. |
| minor | `screendeck/web/server.py:116-127` | Odpowiedzi mają `Cache-Control: no-store` i podstawowe nagłówki bezpieczeństwa, ale CSP nadal jest osłabiona przez `unsafe-inline`, a brak HSTS pozostaje bez znaczenia dla domyślnego HTTP. | Po przejściu na bezpieczny skrypt dodać HSTS dopiero przy realnym HTTPS. | Test nagłówków i test CSP. |
| minor | `screendeck/config.py:151-156` | PIN wymagany dla zdalnego bindu, ale wartość PINu jest min. 4 znaki i nadal trafia do `localStorage` oraz nagłówka `X-Pin`. To jest PIN, nie silny mechanizm sesji. | Długie losowe hasło/hasz PINu po stronie serwera i krótkie sesje z cookie `HttpOnly; Secure; SameSite=Strict`. | Test HTTP; no PIN in logs/state, anty-brute force. |
| minor | `screendeck/devices/ly.py:164-184` | Retry po rozłączeniu działa, ale retry następuje po dowolnym błędzie, gdy panel był wcześniej otwarty, nie tylko po rozpoznaniu rozłączenia; bezpośrednie `open()` może ponownie zakończyć się błędem i jest to już obsłużone. | Zawęzić ponowienie do `_disconnected` lub domyślnych błędów USB, zachowując limit jeden raz. | Test timeoutu, zającego endpointu i trwałego rozłączenia. |
| minor | `screendeck/providers/system.py:56-60` | Zero `disk.total` jest obsłużone jako `percent=None`, ale test nie sprawdza, że brak limitu alarmu nie wywołuje porównania `None`. | Dodać kontrolę procentu jako opcjonalnego i test alarmów dla `None`. | Test zero disk z alarmem. |
| major | `install.sh:54` | Instalator próbuje wywołać `cfg["device"].update(...)`, gdy konfiguracja nie zawiera obiektu `device`. Taką konfigurację akceptuje `Config.load`, więc instalacja może przerwać się `KeyError`. | Użyć `cfg.setdefault("device", {}).update(...)`, zachowując istniejące pola. | Test installera dla `{theme:"matrix"}` z wykrytym panelem. |
| major | `scripts/preflight.sh:21-32` | Ścieżka tylko z pakietem `build` buduje wheel, ale potem bezwarunkowo używa `${UV}` do clean install; brak `uv` kończy preflight mimo działającego `build`. | Dodać fallback `python -m venv` + `pip`, albo wymusić `uv` przed startem. | Preflight z obecnym `build` i brakującym `uv`. |
| major | `screendeck/devices/registry.py:48-58` | Bare all-digit PID jest interpretowany dziesiętnie. Zgodnie z USB opisem `0416:5408` użytkownik może wpisać `5408` jako tekst i dostać PID 5408 decimal zamiast `0x5408`. | Zdefiniować jednoznaczny format: liczbę całkowitą traktować dziesiętnie, tekst heksadecymalnie dla 0416/5408/1a86 albo wymagać `0x`; dokumentować i testować. | Testy `_num("5408") == 0x5408` oraz `_num("1046") == 1046` zgodnie z wybranym formatem. |
| minor | `docs/QUICKSTART.md:102` | Polecenie `docker compose up` występuje przed instrukcją ustawienia bindu/PINu i grup. Kontener startuje z poprzednią konfiguracją. | Przenieść konfigurację przed start kontenera i napisać restart po edycji. | Uruchomienie quickstart od katalogu bez istniejącego configu. |
| minor | `docs/QUICKSTART.md:13` | Quickstart zawiera nieterminujący `https://github.com/OWNER/screendeck`. | Podmienić placeholder na rzeczywisty URL repozytorium przed publikacją. | Wykonanie sklonowania i wejścia do repo zgodnie z dokumentem. |
| minor | `CONTRIBUTING.md:14` | Instaluje się zależności przez `pip` bez aktywacji nowego `.venv`, co może wskazać systemowy pip. | Aktywować `.venv` przed `pip install -e ".[dev]"`. | Przy kaskadzie z externally-managed Python potwierdzić instalację w `.venv`. |
| minor | `screendeck/render/validate.py:31` | Widget z `type=[]` lub `type={}` łamie `kind not in WIDGETS` przez `TypeError`, zamiast zwrócić diagnostykę tematu. | Najpierw sprawdzić `isinstance(kind, str)`. | Test lintu dla typu listy i słownika. |
| minor | `themes/amber.json:50`, `aurora.json:50`, `matrix.json:50` | Dodatnia liczba unhealthy Dockerów ma ustawiony stały kolor `good`. | Użyć stanu neutralnego lub warning dla >0. | Render dla 0 i 3 unhealthy i porównanie klasy/color. |
| minor | `install.sh:58-59` | Config jest zapisany bezpośrednio przez `open(..., "w")`; błąd write może zostawić partial JSON. | Zapis przez temp file i `os.replace`, zachowanie oryginału przy błędzie. | Symulowany błąd write/disk full. |

## Weryfikacja poprawek

- Test web, 62 testy: przechodzą.
- Ruff: czysto.
- XSS: brak użycia `innerHTML` w aktualnym `index.html`; dane są wstawiane przez `textContent` i `replaceChildren`.
- Limit body: 64 KiB i brak ciała >64 KiB.
- Origin/rate: 60 zapisów/min od IP i blokada cross-origin.
- Walidacja preview: nieznany `screen` daje 404, `w` jest ograniczane.
- Config: panel max 4096 px, 20 providerów/profili, 32 ekrany, 100 alarmów, fps/dwell z limitem.
- Health: missing alarm obsługiwany i przetestowany.
- Disk 0: brak wyjątku.
- LY reconnect: jeden retry i test.
- Start bez panelu: test przetrwania.
- Rotacja: domyślna dla referencyjnego panelu.

## Pozostałe ryzyka wydajności i odporności

- 1920×462 jest renderowane do 3840×924 przy supersampling 2× i później downscale.
- Cache obrazów ma 12 wpisów i ograniczenie długiego boku do 2400 px.
- Preview ma limit 1920 px i 2,2 mln pikseli.
- HTTP provider nadal wykonuje blokujące żądanie w wątku providerowym z timeoutem.
- ThreadingHTTPServer obsługuje równoległe requesty bez osobnego limitu GET; preview może być kosztowny przy wielu URL-ach.
- Testy nie weryfikują exact multiple 496 B ani pełnego powiązania reconnect+handshake.

## 5 rzeczy do wykonania przed GitHubem

1. Naprawić chunking LY dla dokładnych wielokrotności 496 B i dodać testy.
2. Chronić `/api/state`/maskować sekrety i pełne nagłówki providerów.
3. Zablokować SSRF dla providerów HTTP i ograniczyć sockety/katalogi.
4. Usunąć `unsafe-inline` z CSP przez osobny skrypt i nonce/hash.
5. Wstawić testy łącznego przepływu `state` bez PINu, SSRF i exact chunków do CI.

## Wyniki lokalne

- `pytest -q`: 62 testy przechodzą.
- `ruff check .`: przechodzi.
- CodeRabbit: zakończony; 8 potwierdzonych findings i 5 findings nieweryfikowalnych. Znaleziona m.in. ścieżka installera bez obiektu `device`, błąd preflight bez `uv`, walidacja typu widgetu i problemy w dokumentacji.

## Status po wdrożeniu poprawek (HEAD `5a9d97e`)

| Znalezisko | Status | Dowód / decyzja |
|---|---|---|
| `/api/state` ujawnia konfigurację providerów | **naprawione** | state zwraca tylko theme/profile/alarms; pełny config jest w `/api/config` za PIN-em. Test `test_state_hides_provider_secrets_and_config_needs_pin`. |
| Chunk LY przy dokładnej wielokrotności 496 B | **świadomie bez zmian** | Zachowany algorytm z działającej implementacji referencyjnej (nie zmieniamy protokołu bez testu na panelu); wpis w `docs/PANELS.md`, test sprzętowy w planie. |
| SSRF w providerze HTTP | **zaakceptowane ryzyko** | Provider służy do wewnętrznych usług (Home Assistant, eksportery); config jest zaufany, zapisy wymagają PIN-u, domyślny bind to loopback. Opisane w SECURITY.md. |
| Dowolne katalogi / sockety w images i docker | **zaakceptowane** | To świadoma funkcja dla operatora; dostęp tylko przez konfigurację, nie przez dane z sieci. |
| CSP z `unsafe-inline` | **naprawione** | Skrypt przeniesiony do `app.js`, `script-src 'self'`, dodane `object-src`/`base-uri`/`frame-ancestors`. |
| PIN w localStorage, brak sesji | **zaakceptowane na 0.1** | PIN to zamek przed przypadkiem, nie silna autoryzacja; opisane w SECURITY.md. |
| Retry po każdym błędzie, nie tylko rozłączeniu | **zaakceptowane** | Jedno ponowienie, tylko gdy urządzenie było otwarte; test `test_ly_retries_once_after_disconnect`. |
| `disk.total = 0` i alarmy dla `None` | **naprawione** | `percent=None`, reguła `missing`, testy. |
| `install.sh`: brak `device`, nieatomowy zapis | **naprawione** | `setdefault`, zapis przez plik tymczasowy i `os.replace`. |
| `preflight.sh` wymaga `uv` | **naprawione** | Fallback `venv` + `pip`. |
| `5408` bez `0x` czytane dziesiętnie | **udokumentowane** | `0416`, `0x0416`, `1a86` = hex; `1046` = decimal. Test `test_usb_ids_accept_hex_strings`. |
| Kolejność Docker quickstart | **naprawione** | Konfiguracja i `.env` przed `docker compose up`. |
| `OWNER` w URL-ach | **do zrobienia przy publikacji** | Placeholder celowy, zastąpimy przy tworzeniu repo. |
| `CONTRIBUTING` bez aktywacji venv | **naprawione** | Dodane `. .venv/bin/activate`. |
| `validate.py` dla `type` innego niż string | **naprawione** | Osobny komunikat lintu. |
| Kolor „unhealthy” zawsze zielony | **naprawione** | `docker.health_state` + szablony kolorów w `text`. |

Wynik na HEAD: `pytest -q` 120 testów, `ruff check .` czysto, `scripts/preflight.sh` (testy, lint, motywy, wheel, czysty install, smoke) — OK. Panel nie był podłączony podczas pracy, więc test sprzętowy LY pozostaje otwarty.
