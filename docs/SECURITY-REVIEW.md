# ScreenDeck - przegląd bezpieczeństwa

Zakres: HEAD `a0a90457a0f4659ff873841e27e6f91bf18362ea`, commit przed publikacją open-source.

## Model zagrożeń

| element | aktor | aktywa | możliwy skutek |
|---|---|---|---|
| Serwer web | osoba w sieci lokalnej lub zdalnej | config, provider tokens, urządzenie USB, klatki panelu | zmiana configu, SSFR/odczyt hosta, ujawnienie sekretów |
| Provider HTTP | operator, zdalny host | lokalne URL-e i cloud metadata | SSRF i odczyt lokalnej treści |
| Provider Docker | operator | Docker socket | odczyt i sterowanie kontenerami |
| Provider images | operator | katalogi zdjęć | odczyt plików i ścieżek |
| Sterownik LY | proces lokalny | USB panel | uszkodzenie transmisji lub crash |
| Motywy i konfiguracja | lokalny operator | JSON, ścieżki fontów/obrazów | XSS w UI, crash renderera, DoS pamięci |

Granice zaufania: loopback jest domyślnym bindem. Bind poza loopback wymaga PINu. Dostępne operacje POST są zabezpieczone Origin i limitem 60 zapisów/min. Dane providerów i motywów są jednak nadal potencjalnie niesprawdzonymi danymi.

## Ryzyka

### Krytyczne

Brak krytycznej podatności potwierdzanej przez bieżący test. Jeden **blocker wydania** pozostaje: `/api/state` nie chroniony PINem i zwraca pełne provider config, więc gdy provider HTTP ma nagłówki z tokenem, bez autoryzacji może je ujawnić osobom z dostępem do zdalnego bindu.

### Majory

1. **Wycieczenie sekretów przez `/api/state`.** `state["config"]["providers"]` zwraca pełne obiekty providerów. Nie ma maskowania `headers`, URL-i z credentialami ani ścieżek. Dotknięte: `web/server.py:41-49,173-175`.
2. **SSRF przez provider HTTP.** `urllib.request.urlopen()` akceptuje dowolny URL z obsługą HTTP/HTTPS. Brakuje blokady loopback/prywatnych/range, rezerwowanych zakresów i przekierowań. Dotknięte: `providers/http.py:38-47`, `web/server.py:48-75`.
3. **Szeroki dostęp do systemowych zasobów.** Images wybiera dowolny katalog, Docker dowolny socket. Dotknięte: `providers/images.py:27-58`, `providers/docker.py:28-46`.
4. **CSP nadal pozwala na inline script.** `script-src 'unsafe-inline'` osłabia ochronę przed regresją XSS mimo braku `innerHTML`. Dotknięte: `web/server.py:126-127`.

### Minory

1. `X-Pin` i PIN w `localStorage` są mechanizmem prostego hasła, nie sesją; brak HttpOnly i Secure.
2. `GET /api/themes` i preview nie wymagają PINu, ale preview i nazwy są nieszkodliwsze niż state.
3. Brak osobnego limitu częstotliwości dla kosztownego GET/preview; 2,2 mln pikseli i JPEG są częściowo ograniczone.
4. Odpowiedzi 500 nie ujawniają treści wyjątków, co poprawiono.
5. CSP HTTP nie ma HSTS, ale HSTS należy włączyć dopiero po HTTPS.

## Rekomendacje

1. W `/api/state` zwracać tylko typ, nazwę i status providerów; nigdy `headers`, `url`, `socket` i `dirs`.
2. Chronić `/api/state` PINem przy zdalnym bindzie i odseparować dane write/read.
3. Dodać SSRF guard dla HTTP: zablokować loopback, private/link-local/reserved, lokalne adresy IPv6 i przekierowania do nich; zapewnić DNS rebinding protection.
4. Zastąpić arbitrary socket/katalog allowlistą, domyślne katalogi i jawny tryb operatora.
5. Przenieść inline JS do osobnego pliku lub użyć nonce; usunąć `unsafe-inline` z `script-src`.
6. Zamienić PIN na krótką sesję z cookie `HttpOnly`, `Secure`, `SameSite=Strict` i krótki timeout.
7. Dodać osobne limity na `/api/preview.jpg` i preview po stronie GET.

## Poprawki zweryfikowane

- Brak `innerHTML` w aktualnym `index.html`; dane są textContent i createElement.
- Limit `Content-Length` 64 KiB i brak short body.
- Origin check dla POST i HTTP 403 cross-origin.
- 60 zapisów/min na adres IP i HTTP 429.
- Walidacja `screen` i limit `w` dla preview.
- Odpowiedzi 500 bez treści wyjątku.
- Config: limity panelu, providerów, profili, ekranów i alarmów.
- Remote bind wymaga PINu.
- Zero disk nie wywala providera.
- Missing alarm działa.
- Brak sekretów potwierdzonych w sprawdzonym diffie; to nie jest pełny skan historii.

## Kontrole do dodania

- State bez PINu z `Authorization`, `Cookie`, `X-Api-Key` i provider URL; potwierdzić maskowanie.
- SSRF IPv4/IPv6, DNS rebinding i przekierowania.
- XSS przez nazwy tematów/providerów/profili po wyłączeniu `unsafe-inline`.
- Long-lived zdalny bind, brak HSTS, sesja i wyciek przez cache/log.
- Exact 496 B chunk test i retry handshaking.

## Wyniki lokalne

- `pytest -q`: 62 testy przechodzą.
- `ruff check .`: All checks passed.
- CodeRabbit: przegląd zakończony; 8 potwierdzonych i 5 niezweryfikowanych uwag. Dla bezpieczeństwa istotne pozostają state z sekretami, SSRF i CSP, niezależnie od wyników dokumentacyjnych CodeRabbit.
