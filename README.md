# OrbitWatch

OrbitWatch to aplikacja do wizualizacji pozycji satelitów i ich telemetrii w czasie zbliżonym do rzeczywistego. Na mapie pokazuje:

- **OrbitWatch SAT-1** — symulowanego satelitę z danymi o zasilaniu, baterii, temperaturze i łączności;
- **rzeczywiste satelity** z publicznego katalogu CelesTrak — wyszukiwane po nazwie lub numerze NORAD, z pozycją i parametrami orbity obliczonymi z elementów orbitalnych.

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/) [![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/) [![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat&logo=postgresql&logoColor=white)](https://www.postgresql.org/) [![Redis](https://img.shields.io/badge/Redis-7-DC382D?style=flat&logo=redis&logoColor=white)](https://redis.io/) [![React](https://img.shields.io/badge/React-18-61DAFB?style=flat&logo=react&logoColor=black)](https://react.dev/) [![Vite](https://img.shields.io/badge/Vite-5-646CFF?style=flat&logo=vite&logoColor=white)](https://vite.dev/) [![Leaflet](https://img.shields.io/badge/Leaflet-1.9-199900?style=flat&logo=leaflet&logoColor=white)](https://leafletjs.com/) [![Docker Compose](https://img.shields.io/badge/Docker_Compose-ready-2496ED?style=flat&logo=docker&logoColor=white)](https://docs.docker.com/compose/) [![Nginx](https://img.shields.io/badge/Nginx-alpine-009639?style=flat&logo=nginx&logoColor=white)](https://nginx.org/) [![SGP4](https://img.shields.io/badge/SGP4-2.x-6B7280?style=flat)](https://pypi.org/project/sgp4/)

Cały system działa w kontenerach Docker Compose i uruchamia się poleceniem `docker compose up -d`.

## Architektura systemu

Cały system jest uruchamiany przez Docker Compose:

- **Frontend** — aplikacja React z mapą Leaflet; Nginx serwuje zbudowaną aplikację i przekazuje żądania `/api/` do backendu.
- **Backend** — API FastAPI. Odczytuje dane z PostgreSQL i Redis, udostępnia endpointy dla interfejsu oraz pobiera elementy orbitalne z CelesTrak.
- **Worker** — symuluje OrbitWatch SAT-1, generuje pozycję i telemetrię, a następnie publikuje ramki w kolejce Redis.
- **Tracker** — pobiera elementy orbitalne satelitów z CelesTrak, oblicza ich pozycję za pomocą SGP4 i publikuje ramki w tej samej kolejce Redis.
- **Redis** — przechowuje kolejkę telemetrii, wybrane satelity oraz cache danych orbitalnych. Dane Redis są utrwalane w wolumenie.
- **PostgreSQL** — przechowuje ramki telemetrii; dane bazy są utrwalane w wolumenie.
- **Adminer** i **Redis Commander** — opcjonalne panele administracyjne dostępne przez przeglądarkę.

### Diagram architektury

```text
                       +-------------------------------+
Przegladarka -------->| frontend (React + Nginx)      |
                       | /      -> aplikacja webowa    |
                       | /api/  -> proxy do backendu   |
                       +---------------+---------------+
                                       |
                                       v
CelesTrak <-------> backend (FastAPI) -- SQL --> db (PostgreSQL)
                           ^   |
                BRPOP      |   | cache / lista satelitow
                           |   v
                     redis (kolejka + cache)
                        ^             ^
              LPUSH    |             |    LPUSH
worker (symulator) ----+             +---- tracker (SGP4)
                                              |
                                              v
                                   CelesTrak (elementy orbitalne)
```

Przepływ telemetrii: worker i tracker umieszczają ramki w kolejce Redis, konsument działający w backendzie pobiera je i zapisuje w PostgreSQL, a frontend pobiera dane przez API. Frontend odświeża widok co sekundę. Wyszukiwanie i śledzenie rzeczywistych satelitów korzysta z CelesTrak; kafelki mapy pochodzą z OpenStreetMap.

## Usługi

| Usługa | Obraz / budowanie | Rola | Wolumen | Port hosta |
|---|---|---|---|---|
| `frontend` | `./frontend` (Node, następnie Nginx) | Aplikacja React z mapą Leaflet i proxy `/api/` | — | `FRONTEND_PORT` (`3000`) |
| `backend` | `./backend` | API FastAPI, konsument Redis, zapis do PostgreSQL i wyszukiwanie CelesTrak | — | `BACKEND_PORT` (`8000`) |
| `worker` | `./worker` | Symulacja OrbitWatch SAT-1 | — | — |
| `tracker` | `./tracker` | Obliczanie pozycji rzeczywistych satelitów za pomocą SGP4 | — | — |
| `db` | `postgres:16` | Baza danych telemetrii | `pgdata` | — |
| `redis` | `redis:7` | Kolejka, cache i lista śledzonych satelitów | `redisdata` | — |
| `adminer` | `adminer` | Panel administracyjny PostgreSQL | — | `ADMINER_PORT` (`8080`) |
| `redis-ui` | `rediscommander/redis-commander` | Panel administracyjny Redis | — | `REDIS_UI_PORT` (`8081`) |

`db` i `redis` mają healthchecki. Backend czeka na ich gotowość, a frontend na healthcheck backendu (`GET /api/health`). Worker i tracker czekają na Redis. Usługi komunikują się przez nazwy Compose: `db`, `redis` i `backend`.

## Struktura projektu

```text
OrbitWatch_AP/
|-- compose.yaml
|-- .env
|-- README.md
|-- readme_eng.md
|-- frontend/       React, Vite, Leaflet i konfiguracja Nginx
|-- backend/        API FastAPI i konsument kolejki
|-- worker/         symulator satelity, orbita i model telemetrii
`-- tracker/        śledzenie rzeczywistych satelitów (CelesTrak + SGP4)
```

## Wymagania

- Docker z obsługą polecenia `docker compose`
- Dostęp do Internetu do pobierania obrazów, danych CelesTrak i kafelków OpenStreetMap

## Uruchomienie

W katalogu głównym projektu uruchom:

```bash
docker compose up -d
```

Docker Compose zbuduje obrazy aplikacji i uruchomi usługi w tle. Konfiguracja znajduje się w dostarczonym pliku `.env` (w projekcie nie ma pliku `.env.example`); przed uruchomieniem można zmienić wartości portów, hasło bazy i parametry symulacji.

Po uruchomieniu:

- Aplikacja: <http://localhost:3000>
- API: <http://localhost:8000>
- Dokumentacja API FastAPI: <http://localhost:8000/docs>
- Adminer: <http://localhost:8080>
- Redis Commander: <http://localhost:8081>

Porty powyżej są wartościami z dostarczonego pliku `.env`. Pierwszy start może potrwać dłużej, ponieważ Compose pobiera obrazy i buduje usługi aplikacji. Stan kontenerów sprawdzisz przez `docker compose ps`.

W Adminerze wybierz system `PostgreSQL`, serwer `db` oraz dane logowania z `.env`. Redis Commander jest skonfigurowany automatycznie.

Aby zatrzymać usługi, uruchom `docker compose down`. Wolumeny `pgdata` i `redisdata` pozostaną zachowane. `docker compose down -v` usuwa również te wolumeny i bezpowrotnie kasuje zapisane dane.

## Zmienne środowiskowe

Wartości poniżej odpowiadają konfiguracji dostarczonej w pliku `.env` i są wczytywane przez Docker Compose. Można je zmienić przed uruchomieniem.

| Zmienna | Wartość w `.env` | Opis |
|---|---:|---|
| `POSTGRES_DB` | `orbitwatch` | Nazwa bazy danych PostgreSQL. |
| `POSTGRES_USER` | `orbit` | Użytkownik PostgreSQL. |
| `POSTGRES_PASSWORD` | `orbitpass` | Hasło użytkownika PostgreSQL. Zmień je przed użyciem poza lokalnym środowiskiem demonstracyjnym. |
| `QUEUE_NAME` | `telemetry` | Nazwa kolejki Redis używanej do przesyłania ramek telemetrii. |
| `TIME_SCALE` | `60` | Skala czasu symulacji względem czasu rzeczywistego. |
| `INTERVAL_SEC` | `1` | Odstęp w sekundach pomiędzy ramkami symulowanego satelity. |
| `INCLINATION_DEG` | `97.6` | Nachylenie orbity symulowanego satelity w stopniach. |
| `INITIAL_SOC` | `15` | Początkowy poziom naładowania baterii symulowanego satelity w procentach. |
| `DEFAULT_TRACKED` | `25544` | Rozdzielona przecinkami lista identyfikatorów NORAD śledzonych domyślnie. |
| `TRACKER_INTERVAL_SEC` | `10` | Odstęp w sekundach pomiędzy ramkami rzeczywistych satelitów. |
| `TRACK_ORBITS` | `3` | Liczba orbit uwzględnianych w historii śledzenia. |
| `MAX_TRACK_MIN` | `360` | Maksymalna długość historii śledzenia w minutach. |
| `SIM_TRACK_POINTS` | `300` | Maksymalna liczba punktów historii symulowanego satelity zwracanych przez API. |
| `MAX_TRACK_POINTS` | `900` | Maksymalna liczba punktów historii każdego rzeczywistego satelity zwracanych przez API. |
| `MAX_TRACKED` | `10` | Maksymalna liczba rzeczywistych satelitów, które można śledzić jednocześnie. |
| `FRONTEND_PORT` | `3000` | Port hosta udostępniający frontend. |
| `BACKEND_PORT` | `8000` | Port hosta udostępniający API. |
| `ADMINER_PORT` | `8080` | Port hosta udostępniający Adminer. |
| `REDIS_UI_PORT` | `8081` | Port hosta udostępniający Redis Commander. |

W kontenerach usługi komunikują się przez nazwy Compose (`backend`, `db`, `redis`); nie trzeba konfigurować tych adresów w `.env`.

## Korzystanie z aplikacji

- Mapa pokazuje bieżącą pozycję i historię śladu śledzonych satelitów. Kliknięcie znacznika lub pozycji na liście wybiera satelitę.
- Wyszukiwanie przyjmuje nazwę lub numer NORAD; wybierz **Track**, aby rozpocząć śledzenie. Przycisk **×** usuwa rzeczywistego satelitę z listy.
- Panel telemetrii pokazuje pozycję, wysokość i oświetlenie. Dla rzeczywistych satelitów pokazuje również obliczone parametry orbity; dla OrbitWatch SAT-1 dodatkowo dane baterii, komputera pokładowego i łączności.
- Sekcja **System** pokazuje długość kolejki Redis i liczbę rekordów w bazie.

## API

Interaktywna dokumentacja jest dostępna pod adresem <http://localhost:8000/docs>.

| Metoda | Ścieżka | Opis |
|---|---|---|
| `GET` | `/api/health` | Stan backendu; używany przez healthcheck. |
| `GET` | `/api/satellites` | Lista symulowanego i śledzonych rzeczywistych satelitów. |
| `GET` | `/api/search?q=...` | Wyszukiwanie po nazwie lub numerze NORAD w CelesTrak. |
| `POST` | `/api/track` | Rozpoczęcie śledzenia; JSON: `{"norad_id": 25544}`. |
| `DELETE` | `/api/track/{norad_id}` | Zakończenie śledzenia. |
| `GET` | `/api/tracks` | Historia śladów wszystkich śledzonych satelitów. |
| `GET` | `/api/telemetry/latest?sat=...` | Najnowsza pełna ramka telemetrii; domyślnie dla `ORBITWATCH-1`. |
| `GET` | `/api/stats` | Długość kolejki Redis i liczba rekordów w PostgreSQL. |

## Model danych

Telemetria jest przechowywana w tabeli `telemetry`:

| Kolumna | Typ | Opis |
|---|---|---|
| `id` | `BIGSERIAL` | Klucz główny. |
| `sat_id`, `sat_name` | `TEXT` | Identyfikator i nazwa satelity. |
| `packet_seq` | `INTEGER` | Numer ramki. |
| `lat`, `lon` | `DOUBLE PRECISION` | Pozycja w stopniach. |
| `eclipse` | `BOOLEAN` | Informacja, czy satelita znajduje się w cieniu Ziemi. |
| `data` | `JSONB` | Pełna ramka telemetrii. |
| `created_at` | `TIMESTAMPTZ` | Czas ramki przekazany przez producenta. |

Schemat i indeksy są tworzone przez backend przy starcie.

Unikalny indeks `(sat_id, created_at)` oraz `ON CONFLICT DO NOTHING` zapobiegają zapisaniu tej samej ramki więcej niż raz.

## Symulator i tracker

### Symulator

- Modeluje kołową orbitę o okresie 95 minut i wysokości 420 km. `INCLINATION_DEG` określa nachylenie, a `TIME_SCALE` przyspiesza czas; przy wartości `60` minuta symulacji mija w sekundę rzeczywistą.
- Generuje ramki co `INTERVAL_SEC`. Pozycja, cień Ziemi, bateria i temperatura są obliczane z zegara symulacji.
- Model baterii zakłada pojemność 2000 mAh, ładowanie w świetle i rozładowanie w cieniu; tryb zmienia się na `SAFE`, gdy napięcie spadnie poniżej 6,5 V.
- Czas startu symulacji jest przechowywany w Redis, dlatego restart workera nie zeruje orbity, jeśli wolumen Redis nie został usunięty.

### Rzeczywiste satelity

Tracker pobiera elementy GP/OMM w formacie JSON z CelesTrak i cache'uje je w Redis. Model SGP4 oblicza pozycję, a aplikacja wyznacza m.in. wysokość, prędkość, okres, apogeum i perygeum. Po uruchomieniu tracker uzupełnia historię w granicach `TRACK_ORBITS` i `MAX_TRACK_MIN`. Wewnętrzne wartości telemetryczne, takie jak bateria rzeczywistego satelity, nie są dostępne — prezentowane są parametry wyliczone z orbity.

## Scenariusze demonstracyjne

1. **Trwałość danych:** uruchom `docker compose down`, a następnie `docker compose up -d`. Historia w PostgreSQL i stan Redis pozostaną zachowane w wolumenach.
2. **Buforowanie kolejki:** zatrzymaj backend poleceniem `docker compose stop backend`, sprawdź `docker compose exec redis redis-cli LLEN telemetry`, a następnie uruchom `docker compose start backend`. Podczas zatrzymania backendu worker i tracker nadal wytwarzają ramki, które gromadzą się w Redis.
3. **Wyszukiwanie satelity:** wyszukaj w aplikacji `hubble` lub NORAD `20580`, a następnie wybierz **Track**. ISS (NORAD `25544`) jest śledzona domyślnie.
4. **Tryb SAFE:** dostarczony `.env` ustawia `INITIAL_SOC=15`. Po ponownym utworzeniu workera (`docker compose up -d --force-recreate worker`) obserwuj baterię podczas kolejnych faz orbity.
5. **Czysty start:** `docker compose down -v && docker compose up -d` usuwa wolumeny i wszystkie zapisane dane. Używaj tylko wtedy, gdy chcesz wyczyścić stan projektu.

## Przydatne polecenia

```bash
docker compose ps
docker compose logs -f worker tracker backend
docker compose exec redis redis-cli ping
docker compose exec redis redis-cli LLEN telemetry
docker compose exec db psql -U orbit -d orbitwatch
docker compose up -d --build backend
```

## Rozwiązywanie problemów i ograniczenia

- **Brak połączenia z API:** sprawdź `docker compose ps` i `docker compose logs backend`; backend czeka na bazę i Redis podczas startu.
- **Mapa bez kafelków:** przeglądarka musi mieć dostęp do kafelków OpenStreetMap.
- **Błąd wyszukiwania lub HTTP 502:** sprawdź dostępność CelesTrak. Bez niego symulowany satelita nadal działa, ale wyszukiwanie i pobieranie nowych elementów orbitalnych są niedostępne.
- **Port zajęty:** zmień odpowiednią zmienną `*_PORT` w `.env`.
- **Reset danych:** `docker compose down -v` usuwa wolumeny bazy i Redis.

Symulator korzysta z uproszczonego modelu orbity, baterii i cienia. Dokładność pozycji rzeczywistych satelitów zależy od aktualności elementów orbitalnych. Mapa używa projekcji Web Mercator, która nie pokazuje obszarów powyżej około 85° szerokości geograficznej. Konsument usuwa ramkę z kolejki przed zapisem do PostgreSQL, więc awaria zapisu może spowodować utratę tej pojedynczej ramki.

## Źródła danych

- Elementy orbitalne: [CelesTrak](https://celestrak.org).
- Kafelki mapy: [OpenStreetMap](https://www.openstreetmap.org/copyright); mapa renderowana przez [Leaflet](https://leafletjs.com).
- Propagacja orbit: biblioteka [sgp4](https://pypi.org/project/sgp4/).
- Ikony obiektów orbitalnych (sondy i stacje): pochodzą z gry **Kerbal Space Program** (Squad / Private Division) i są używane wyłącznie w celach edukacyjnych oraz niekomercyjnych.