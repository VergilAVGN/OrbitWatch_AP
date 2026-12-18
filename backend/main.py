import json
import os
import threading
import time
import math
from contextlib import asynccontextmanager

import psycopg
import redis
import requests
from fastapi import FastAPI, HTTPException, Query
from psycopg.types.json import Jsonb
from pydantic import BaseModel

# --- configuration from environment variables ---
DB_DSN = (
    f"host={os.getenv('POSTGRES_HOST', 'db')} "
    f"port={os.getenv('POSTGRES_PORT', '5432')} "
    f"dbname={os.environ['POSTGRES_DB']} "
    f"user={os.environ['POSTGRES_USER']} "
    f"password={os.environ['POSTGRES_PASSWORD']}"
)
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
QUEUE_NAME = os.getenv("QUEUE_NAME", "telemetry")
CELESTRAK_URL = os.getenv("CELESTRAK_URL", "https://celestrak.org/NORAD/elements/gp.php")
MAX_TRACKED = int(os.getenv("MAX_TRACKED", 10))

SIM_ID = "ORBITWATCH-1"
SIM_NAME = "OrbitWatch SAT-1"
MAX_RESULTS = 25
TRACK_ORBITS = float(os.getenv("TRACK_ORBITS", 3))
MAX_TRACK_MIN = float(os.getenv("MAX_TRACK_MIN", 360))
SIM_TRACK_POINTS = int(os.getenv("SIM_TRACK_POINTS", 300))     # ~3 orbits of the simulator
MAX_TRACK_POINTS = int(os.getenv("MAX_TRACK_POINTS", 900))     # per satellite, sent to the browser
GP_TTL = 6 * 3600
HEADERS = {"User-Agent": "OrbitWatch-student-project"}

rds_api = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

INIT_SQL = [
    """
    CREATE TABLE IF NOT EXISTS telemetry (
        id          BIGSERIAL PRIMARY KEY,
        packet_seq  INTEGER          NOT NULL,
        lat         DOUBLE PRECISION NOT NULL,
        lon         DOUBLE PRECISION NOT NULL,
        eclipse     BOOLEAN          NOT NULL,
        data        JSONB            NOT NULL,
        created_at  TIMESTAMPTZ      NOT NULL DEFAULT now()
    )
    """,
    f"ALTER TABLE telemetry ADD COLUMN IF NOT EXISTS sat_id TEXT NOT NULL DEFAULT '{SIM_ID}'",
    f"ALTER TABLE telemetry ADD COLUMN IF NOT EXISTS sat_name TEXT NOT NULL DEFAULT '{SIM_NAME}'",
    "CREATE INDEX IF NOT EXISTS idx_telemetry_sat ON telemetry (sat_id, id DESC)",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_telemetry_sat_time ON telemetry (sat_id, created_at)",
]


def init_db(retries: int = 30, delay: float = 2.0) -> None:
    for attempt in range(1, retries + 1):
        try:
            with psycopg.connect(DB_DSN) as conn:
                for stmt in INIT_SQL:
                    conn.execute(stmt)
            print("Database ready", flush=True)
            return
        except psycopg.OperationalError as e:
            print(f"DB not ready (attempt {attempt}/{retries}): {e}", flush=True)
            time.sleep(delay)
    raise RuntimeError("Could not connect to the database")


def consume_queue(stop_event: threading.Event) -> None:
    """Background loop: Redis queue -> PostgreSQL."""
    rds = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
    conn = None
    while not stop_event.is_set():
        try:
            if conn is None or conn.closed:
                conn = psycopg.connect(DB_DSN, autocommit=True)

            item = rds.brpop(QUEUE_NAME, timeout=2)
            if item is None:
                continue

            frame = json.loads(item[1])
            conn.execute(
                "INSERT INTO telemetry (sat_id, sat_name, packet_seq, lat, lon, eclipse, data, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, to_timestamp(%s)) "
                "ON CONFLICT (sat_id, created_at) DO NOTHING",
                (
                    frame.get("sat_id", SIM_ID),
                    frame.get("sat_name", SIM_NAME),
                    frame["packet_seq"],
                    frame["position"]["lat"],
                    frame["position"]["lon"],
                    frame["eclipse"],
                    Jsonb(frame),
                    frame.get("ts", time.time()),
                ),
            )
        except Exception as e:
            print(f"Consumer error: {e}", flush=True)
            conn = None
            time.sleep(2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    stop_event = threading.Event()
    thread = threading.Thread(target=consume_queue, args=(stop_event,), daemon=True)
    thread.start()
    yield
    stop_event.set()


app = FastAPI(title="OrbitWatch API", lifespan=lifespan)


def celestrak_gp(**params):
    """Queries CelesTrak GP data (JSON). Returns a list (empty if nothing found)."""
    try:
        r = requests.get(CELESTRAK_URL, params={**params, "FORMAT": "json"},
                         headers=HEADERS, timeout=15)
        r.raise_for_status()
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="CelesTrak is not reachable")
    try:
        data = r.json()
    except ValueError:                  # plain text "No GP data found"
        return []
    return data if isinstance(data, list) else []


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ---------- satellites ----------
@app.get("/api/satellites")
def list_satellites():
    sats = [{"sat_id": SIM_ID, "name": SIM_NAME, "kind": "simulated"}]
    for sat_id in sorted(rds_api.smembers("tracked"), key=int):
        sats.append({
            "sat_id": sat_id,
            "name": rds_api.hget("satnames", sat_id) or sat_id,
            "kind": "real",
        })
    return sats


@app.get("/api/search")
def search(q: str = Query(..., min_length=2, max_length=60)):
    q = q.strip()
    cache_key = f"search:{q.lower()}"
    cached = rds_api.get(cache_key)
    if cached:
        return json.loads(cached)

    data = celestrak_gp(CATNR=q) if q.isdigit() else celestrak_gp(NAME=q)
    items = []
    for d in data[:MAX_RESULTS]:
        mm = float(d.get("MEAN_MOTION") or 0)
        items.append({
            "norad_id": int(d["NORAD_CAT_ID"]),
            "name": d.get("OBJECT_NAME"),
            "intl_designator": d.get("OBJECT_ID"),
            "inclination_deg": d.get("INCLINATION"),
            "period_min": round(1440 / mm, 1) if mm else None,
            "epoch": d.get("EPOCH"),
        })
    rds_api.set(cache_key, json.dumps(items), ex=3600)
    return items


class TrackIn(BaseModel):
    norad_id: int


@app.post("/api/track")
def track(body: TrackIn):
    sat_id = str(body.norad_id)
    if rds_api.sismember("tracked", sat_id):
        return {"status": "already tracked"}
    if rds_api.scard("tracked") >= MAX_TRACKED:
        raise HTTPException(status_code=400, detail=f"Limit of {MAX_TRACKED} tracked satellites reached")

    data = celestrak_gp(CATNR=sat_id)
    if not data:
        raise HTTPException(status_code=404, detail="Satellite not found in CelesTrak")

    rds_api.set(f"gp:{sat_id}", json.dumps(data[0]), ex=GP_TTL)
    rds_api.hset("satnames", sat_id, data[0].get("OBJECT_NAME", sat_id))
    rds_api.sadd("tracked", sat_id)
    return {"status": "tracked", "sat_id": sat_id}


@app.delete("/api/track/{norad_id}")
def untrack(norad_id: int):
    sat_id = str(norad_id)
    rds_api.srem("tracked", sat_id)
    rds_api.hdel("satnames", sat_id)
    return {"status": "removed"}


# ---------- telemetry ----------
def thin(rows, max_points):
    """Keeps at most max_points rows, spread evenly, always including the newest one."""
    if len(rows) <= max_points:
        return rows
    step = math.ceil(len(rows) / max_points)
    return rows[::-1][::step][::-1]


@app.get("/api/tracks")
def get_tracks():
    """About TRACK_ORBITS orbits of history for every tracked satellite (for the map)."""
    sat_ids = [SIM_ID] + sorted(rds_api.smembers("tracked"), key=int)
    result = {}
    with psycopg.connect(DB_DSN) as conn:
        for sat_id in sat_ids:
            if sat_id == SIM_ID:
                rows = conn.execute(
                    "SELECT lat, lon, eclipse, created_at FROM telemetry "
                    "WHERE sat_id = %s ORDER BY created_at DESC LIMIT %s",
                    (sat_id, SIM_TRACK_POINTS),
                ).fetchall()
                rows.reverse()
            else:
                # window = N orbits of this satellite (period comes from its latest frame)
                row = conn.execute(
                    "SELECT (data->'orbit'->>'period_min')::float FROM telemetry "
                    "WHERE sat_id = %s ORDER BY created_at DESC LIMIT 1",
                    (sat_id,),
                ).fetchone()
                period_min = row[0] if row and row[0] else 95.0
                window_sec = min(TRACK_ORBITS * period_min, MAX_TRACK_MIN) * 60
                rows = conn.execute(
                    "SELECT lat, lon, eclipse, created_at FROM telemetry "
                    "WHERE sat_id = %s AND created_at > now() - make_interval(secs => %s) "
                    "ORDER BY created_at",
                    (sat_id, window_sec),
                ).fetchall()
                rows = thin(rows, MAX_TRACK_POINTS)
            result[sat_id] = [
                {"lat": r[0], "lon": r[1], "eclipse": r[2], "ts": r[3].isoformat()}
                for r in rows
            ]
    return result


@app.get("/api/telemetry/latest")
def get_latest(sat: str = SIM_ID):
    with psycopg.connect(DB_DSN) as conn:
        row = conn.execute(
            "SELECT data FROM telemetry WHERE sat_id = %s ORDER BY created_at DESC LIMIT 1",
            (sat,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="No telemetry yet")
    return row[0]


@app.get("/api/stats")
def get_stats():
    with psycopg.connect(DB_DSN) as conn:
        total = conn.execute("SELECT count(*) FROM telemetry").fetchone()[0]
    return {"queue_length": rds_api.llen(QUEUE_NAME), "db_records": total}