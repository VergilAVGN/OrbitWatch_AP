# OrbitWatch

OrbitWatch visualizes satellite positions and telemetry in near real time. The map shows:

- **OrbitWatch SAT-1** — a simulated satellite with power, battery, temperature, and communications telemetry;
- **real satellites** from the public CelesTrak catalog — searchable by name or NORAD ID, with positions and orbital parameters calculated from orbital elements.

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/) [![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/) [![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat&logo=postgresql&logoColor=white)](https://www.postgresql.org/) [![Redis](https://img.shields.io/badge/Redis-7-DC382D?style=flat&logo=redis&logoColor=white)](https://redis.io/) [![React](https://img.shields.io/badge/React-18-61DAFB?style=flat&logo=react&logoColor=black)](https://react.dev/) [![Vite](https://img.shields.io/badge/Vite-5-646CFF?style=flat&logo=vite&logoColor=white)](https://vite.dev/) [![Leaflet](https://img.shields.io/badge/Leaflet-1.9-199900?style=flat&logo=leaflet&logoColor=white)](https://leafletjs.com/) [![Docker Compose](https://img.shields.io/badge/Docker_Compose-ready-2496ED?style=flat&logo=docker&logoColor=white)](https://docs.docker.com/compose/) [![Nginx](https://img.shields.io/badge/Nginx-alpine-009639?style=flat&logo=nginx&logoColor=white)](https://nginx.org/) [![SGP4](https://img.shields.io/badge/SGP4-2.x-6B7280?style=flat)](https://pypi.org/project/sgp4/)

The full stack runs in Docker Compose containers and starts with `docker compose up -d`.

## Stack architecture

The full stack is managed by Docker Compose:

- **Frontend** — a React application with a Leaflet map; Nginx serves the built application and forwards `/api/` requests to the backend.
- **Backend** — a FastAPI service. It reads data from PostgreSQL and Redis, provides endpoints for the UI, and fetches orbital elements from CelesTrak.
- **Worker** — simulates OrbitWatch SAT-1, generates position and telemetry data, and publishes frames to the Redis queue.
- **Tracker** — fetches orbital elements for real satellites from CelesTrak, calculates their positions using SGP4, and publishes frames to the same Redis queue.
- **Redis** — stores the telemetry queue, selected satellites, and cached orbital data. Redis data is persisted in a volume.
- **PostgreSQL** — stores telemetry frames. Database data is persisted in a volume.
- **Adminer** and **Redis Commander** — optional browser-based administration panels.

### Architecture diagram

```text
                        +-------------------------------+
Browser  -------------> | frontend (React + Nginx)      |
                        | /      -> web application     |
                        | /api/  -> backend proxy       |
                        +---------------+---------------+
                                        |
                                        v
CelesTrak <-------> backend (FastAPI) -- SQL --> db (PostgreSQL)
                          ^   |
               BRPOP      |   | cache / tracked list
                          |   v
                    redis (queue + cache)
                       ^             ^
             LPUSH    |             |    LPUSH
worker (simulator) ---+             +---- tracker (SGP4)
                                             |
                                             v
                                  CelesTrak (orbital elements)
```

Telemetry flow: the worker and tracker push frames to the Redis queue, the consumer running in the backend reads them and stores them in PostgreSQL, and the frontend fetches data through the API. The frontend refreshes the view every second. Satellite search and tracking use CelesTrak; map tiles are provided by OpenStreetMap.

## Services

| Service | Image / build | Role | Volume | Host port |
|---|---|---|---|---|
| `frontend` | `./frontend` (Node, then Nginx) | React application with Leaflet map and `/api/` proxy | — | `FRONTEND_PORT` (`3000`) |
| `backend` | `./backend` | FastAPI, Redis queue consumer, PostgreSQL persistence, and CelesTrak search | — | `BACKEND_PORT` (`8000`) |
| `worker` | `./worker` | OrbitWatch SAT-1 simulator | — | — |
| `tracker` | `./tracker` | SGP4-based tracking of real satellites | — | — |
| `db` | `postgres:16` | Telemetry database | `pgdata` | — |
| `redis` | `redis:7` | Queue, cache, and tracked-satellite list | `redisdata` | — |
| `adminer` | `adminer` | PostgreSQL administration panel | — | `ADMINER_PORT` (`8080`) |
| `redis-ui` | `rediscommander/redis-commander` | Redis administration panel | — | `REDIS_UI_PORT` (`8081`) |

`db` and `redis` have healthchecks. The backend waits for them to become healthy, and the frontend waits for the backend healthcheck (`GET /api/health`). The worker and tracker wait for Redis. Services communicate using Compose service names: `db`, `redis`, and `backend`.

## Project structure

```text
OrbitWatch_AP/
|-- compose.yaml
|-- .env
|-- README.md
|-- readme_eng.md
|-- frontend/       React, Vite, Leaflet, and Nginx configuration
|-- backend/        FastAPI and queue consumer
|-- worker/         satellite simulator, orbit, and telemetry model
`-- tracker/        real-satellite tracking (CelesTrak + SGP4)
```

## Requirements

- Docker with support for the `docker compose` command
- Internet access to download images, fetch CelesTrak data, and load OpenStreetMap tiles

## Run

From the project root, run:

```bash
docker compose up -d
```

Docker Compose builds the application images and starts the services in the background. Configuration is stored in the supplied `.env` file (the project does not include an `.env.example`); you can change ports, the database password, and simulation parameters there before starting.

After startup:

- Application: <http://localhost:3000>
- API: <http://localhost:8000>
- FastAPI documentation: <http://localhost:8000/docs>
- Adminer: <http://localhost:8080>
- Redis Commander: <http://localhost:8081>

The ports above match the supplied `.env` file. The first startup may take longer while Compose downloads images and builds the application services. Check container status with `docker compose ps`.

In Adminer, select system `PostgreSQL`, server `db`, and the credentials from `.env`. Redis Commander is configured automatically.

To stop the services, run `docker compose down`. The `pgdata` and `redisdata` volumes are preserved. `docker compose down -v` also removes these volumes and permanently deletes their stored data.

## Environment variables

The values below match the supplied `.env` file, which is loaded by Docker Compose. You can change them before starting the services.

| Variable | Value in `.env` | Description |
|---|---:|---|
| `POSTGRES_DB` | `orbitwatch` | PostgreSQL database name. |
| `POSTGRES_USER` | `orbit` | PostgreSQL user. |
| `POSTGRES_PASSWORD` | `orbitpass` | PostgreSQL user password. Change it before using the project outside a local demo environment. |
| `QUEUE_NAME` | `telemetry` | Name of the Redis queue used to pass telemetry frames. |
| `TIME_SCALE` | `60` | Simulation time scale relative to real time. |
| `INTERVAL_SEC` | `1` | Interval in seconds between simulated satellite frames. |
| `INCLINATION_DEG` | `97.6` | Simulated satellite orbital inclination in degrees. |
| `INITIAL_SOC` | `15` | Initial battery state of charge for the simulated satellite, in percent. |
| `DEFAULT_TRACKED` | `25544` | Comma-separated list of NORAD IDs tracked by default. |
| `TRACKER_INTERVAL_SEC` | `10` | Interval in seconds between real-satellite frames. |
| `TRACK_ORBITS` | `3` | Number of orbits included in the tracking history. |
| `MAX_TRACK_MIN` | `360` | Maximum tracking-history duration in minutes. |
| `SIM_TRACK_POINTS` | `300` | Maximum number of simulated satellite history points returned by the API. |
| `MAX_TRACK_POINTS` | `900` | Maximum number of history points per real satellite returned by the API. |
| `MAX_TRACKED` | `10` | Maximum number of real satellites that can be tracked at once. |
| `FRONTEND_PORT` | `3000` | Host port for the frontend. |
| `BACKEND_PORT` | `8000` | Host port for the API. |
| `ADMINER_PORT` | `8080` | Host port for Adminer. |
| `REDIS_UI_PORT` | `8081` | Host port for Redis Commander. |

Within the Docker network, services communicate using their Compose service names (`backend`, `db`, and `redis`); these addresses do not need to be configured in `.env`.

## Using the application

- The map displays the current position and track history of tracked satellites. Click a marker or a satellite in the list to select it.
- Search by name or NORAD ID, then select **Track** to start tracking. The **×** button removes a real satellite from the list.
- The telemetry panel shows position, altitude, and illumination. For real satellites it also shows calculated orbital parameters; for OrbitWatch SAT-1 it additionally shows battery, onboard-computer, and communications data.
- The **System** section shows the Redis queue length and the number of records in the database.

## API

Interactive API documentation is available at <http://localhost:8000/docs>.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Backend health; used by the healthcheck. |
| `GET` | `/api/satellites` | Simulated satellite and tracked real satellites. |
| `GET` | `/api/search?q=...` | Search CelesTrak by name or NORAD ID. |
| `POST` | `/api/track` | Start tracking; JSON body: `{"norad_id": 25544}`. |
| `DELETE` | `/api/track/{norad_id}` | Stop tracking a satellite. |
| `GET` | `/api/tracks` | Track history for all tracked satellites. |
| `GET` | `/api/telemetry/latest?sat=...` | Latest full telemetry frame; defaults to `ORBITWATCH-1`. |
| `GET` | `/api/stats` | Redis queue length and PostgreSQL record count. |

## Data model

Telemetry is stored in the `telemetry` table:

| Column | Type | Description |
|---|---|---|
| `id` | `BIGSERIAL` | Primary key. |
| `sat_id`, `sat_name` | `TEXT` | Satellite ID and name. |
| `packet_seq` | `INTEGER` | Frame sequence number. |
| `lat`, `lon` | `DOUBLE PRECISION` | Position in degrees. |
| `eclipse` | `BOOLEAN` | Whether the satellite is in Earth's shadow. |
| `data` | `JSONB` | Full telemetry frame. |
| `created_at` | `TIMESTAMPTZ` | Frame timestamp supplied by the producer. |

The backend creates the schema and indexes at startup.

The unique index on `(sat_id, created_at)` and `ON CONFLICT DO NOTHING` prevent the same frame from being stored more than once.

## Simulator and tracker

### Simulator

- Models a circular orbit with a 95-minute period and 420 km altitude. `INCLINATION_DEG` sets its inclination, and `TIME_SCALE` speeds up simulation time; at `60`, one simulated minute passes per real second.
- Generates frames every `INTERVAL_SEC`. Position, eclipse, battery, and temperature are calculated from the simulation clock.
- The battery model assumes 2000 mAh capacity, charging in sunlight and discharging in eclipse; the system enters `SAFE` when voltage falls below 6.5 V.
- The simulation start time is stored in Redis, so restarting the worker does not reset the orbit unless the Redis volume is removed.

### Real satellites

The tracker fetches GP/OMM elements in JSON format from CelesTrak and caches them in Redis. SGP4 calculates position; the application derives altitude, speed, period, apogee, and perigee. On startup, the tracker fills the history window bounded by `TRACK_ORBITS` and `MAX_TRACK_MIN`. Internal telemetry such as battery readings is not available for real satellites; only values calculated from orbital data are displayed.

## Demo scenarios

1. **Data persistence:** run `docker compose down`, then `docker compose up -d`. PostgreSQL history and Redis state are preserved in their volumes.
2. **Queue buffering:** stop the backend with `docker compose stop backend`, check `docker compose exec redis redis-cli LLEN telemetry`, then run `docker compose start backend`. While the backend is stopped, the worker and tracker continue producing frames, which accumulate in Redis.
3. **Find a satellite:** search for `hubble` or NORAD ID `20580` in the UI, then select **Track**. The ISS (NORAD ID `25544`) is tracked by default.
4. **SAFE mode:** the supplied `.env` sets `INITIAL_SOC=15`. Recreate the worker with `docker compose up -d --force-recreate worker` and observe the battery through successive orbital phases.
5. **Clean start:** `docker compose down -v && docker compose up -d` removes the volumes and all stored data. Use this only when you want to reset the project state.

## Useful commands

```bash
docker compose ps
docker compose logs -f worker tracker backend
docker compose exec redis redis-cli ping
docker compose exec redis redis-cli LLEN telemetry
docker compose exec db psql -U orbit -d orbitwatch
docker compose up -d --build backend
```

## Troubleshooting and limitations

- **Cannot connect to the API:** check `docker compose ps` and `docker compose logs backend`; the backend waits for PostgreSQL and Redis during startup.
- **Map tiles are missing:** the browser needs access to OpenStreetMap tiles.
- **Search fails or returns HTTP 502:** check CelesTrak availability. The simulator continues to work without it, but search and fetching new orbital elements are unavailable.
- **Port is already in use:** change the corresponding `*_PORT` variable in `.env`.
- **Reset stored data:** `docker compose down -v` removes the database and Redis volumes.

The simulator uses simplified orbit, battery, and eclipse models. Real-satellite position accuracy depends on the freshness of the orbital elements. The map uses the Web Mercator projection, which does not display areas above approximately 85° latitude. The consumer removes a frame from the queue before writing it to PostgreSQL, so a failed database write can lose that individual frame.

## Data sources

- Orbital elements: [CelesTrak](https://celestrak.org).
- Map tiles: [OpenStreetMap](https://www.openstreetmap.org/copyright); map rendering by [Leaflet](https://leafletjs.com).
- Orbit propagation: the [sgp4](https://pypi.org/project/sgp4/) library.
- Orbital object icons (probes and stations): extracted from **Kerbal Space Program** (Squad / Private Division) and used strictly for non-commercial, educational purposes.