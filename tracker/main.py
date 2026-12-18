import json
import math
import os
import time
from datetime import datetime, timezone

import redis
import requests
from sgp4 import omm
from sgp4.api import Satrec, jday

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
QUEUE_NAME = os.getenv("QUEUE_NAME", "telemetry")
CELESTRAK_URL = os.getenv("CELESTRAK_URL", "https://celestrak.org/NORAD/elements/gp.php")
INTERVAL = int(float(os.getenv("TRACKER_INTERVAL_SEC", 10)))   # whole seconds: frames sit on a fixed time grid
TRACK_ORBITS = float(os.getenv("TRACK_ORBITS", 3))             # how many orbits of history to keep
MAX_TRACK_MIN = float(os.getenv("MAX_TRACK_MIN", 360))         # cap for slow orbits (e.g. GEO)
DEFAULT_TRACKED = [s.strip() for s in os.getenv("DEFAULT_TRACKED", "25544").split(",") if s.strip()]

GP_TTL = 6 * 3600                      # how long orbital elements are cached
HEADERS = {"User-Agent": "OrbitWatch-student-project"}

MU = 398600.4418                       # km^3/s^2
R_EARTH = 6378.137                     # km (equatorial radius, WGS84)
E2 = 0.00669437999014                  # WGS84 eccentricity squared

rds = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
satrecs = {}                           # sat_id -> (epoch, Satrec)
last_tick = {}                         # sat_id -> last grid time that was sent


# ---------- CelesTrak ----------
def fetch_gp(sat_id):
    r = requests.get(CELESTRAK_URL, params={"CATNR": sat_id, "FORMAT": "json"},
                     headers=HEADERS, timeout=15)
    r.raise_for_status()
    try:
        data = r.json()
    except ValueError:                 # CelesTrak returns plain text when nothing is found
        return []
    return data if isinstance(data, list) else []


def load(sat_id):
    """Returns (Satrec, fields) for a satellite, using the Redis cache when possible."""
    raw = rds.get(f"gp:{sat_id}")
    if raw is None:
        if rds.exists(f"gpfail:{sat_id}"):          # recent failure -> do not hammer the API
            return None
        try:
            data = fetch_gp(sat_id)
        except requests.RequestException as e:
            print(f"CelesTrak error for {sat_id}: {e}", flush=True)
            data = []
        if not data:
            rds.set(f"gpfail:{sat_id}", 1, ex=300)
            return None
        raw = json.dumps(data[0])
        rds.set(f"gp:{sat_id}", raw, ex=GP_TTL)

    fields = json.loads(raw)
    cached = satrecs.get(sat_id)
    if cached and cached[0] == fields["EPOCH"]:
        return cached[1], fields

    satrec = Satrec()
    omm.initialize(satrec, fields)                  # build SGP4 model from OMM/JSON fields
    satrecs[sat_id] = (fields["EPOCH"], satrec)
    rds.hset("satnames", sat_id, fields.get("OBJECT_NAME", sat_id))
    return satrec, fields


# ---------- geometry ----------
def teme_to_geodetic(r, jd_full):
    """Inertial position (km) -> latitude, longitude (deg), altitude (km)."""
    x, y, z = r
    d = jd_full - 2451545.0
    gmst = math.radians((280.46061837 + 360.98564736629 * d) % 360.0)   # Earth rotation angle
    lon = math.atan2(y, x) - gmst
    lon = math.degrees((lon + math.pi) % (2 * math.pi) - math.pi)

    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - E2))
    alt = 0.0
    for _ in range(6):                               # iterate for the WGS84 ellipsoid
        sin_lat = math.sin(lat)
        n = R_EARTH / math.sqrt(1 - E2 * sin_lat ** 2)
        if abs(lat) > 1.5:                           # near the poles
            alt = abs(z) / abs(sin_lat) - n * (1 - E2)
        else:
            alt = p / math.cos(lat) - n
        lat = math.atan2(z, p * (1 - E2 * n / (n + alt)))
    return math.degrees(lat), lon, alt


def sun_unit(jd_full):
    """Approximate unit vector towards the Sun (low-precision almanac formulas)."""
    n = jd_full - 2451545.0
    mean_lon = (280.460 + 0.9856474 * n) % 360
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    lam = math.radians(mean_lon + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 0.0000004 * n)
    return (math.cos(lam), math.cos(eps) * math.sin(lam), math.sin(eps) * math.sin(lam))


def in_eclipse(r, jd_full):
    """Cylindrical Earth-shadow model."""
    s = sun_unit(jd_full)
    dot = r[0] * s[0] + r[1] * s[1] + r[2] * s[2]
    if dot >= 0:                                     # satellite is on the sunny side
        return False
    r2 = r[0] ** 2 + r[1] ** 2 + r[2] ** 2
    return math.sqrt(r2 - dot * dot) < R_EARTH


def make_frame(sat_id, name, satrec, fields, ts):
    """Telemetry frame for the moment ts (unix time, seconds)."""
    t = datetime.fromtimestamp(ts, timezone.utc)
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)
    err, r, v = satrec.sgp4(jd, fr)
    if err != 0:
        return None
    jd_full = jd + fr
    lat, lon, alt = teme_to_geodetic(r, jd_full)

    mean_motion = float(fields["MEAN_MOTION"])       # revolutions per day
    ecc = float(fields["ECCENTRICITY"])
    n = mean_motion * 2 * math.pi / 86400
    a = (MU / n ** 2) ** (1 / 3)                     # semi-major axis, km

    return {
        "sat_id": sat_id,
        "sat_name": name,
        "kind": "real",
        "packet_seq": int(ts // INTERVAL),
        "ts": ts,
        "eclipse": in_eclipse(r, jd_full),
        "position": {"lat": round(lat, 4), "lon": round(lon, 4), "alt_km": round(alt, 1)},
        "orbit": {
            "speed_kms": round(math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2), 3),
            "period_min": round(1440 / mean_motion, 2),
            "apogee_km": round(a * (1 + ecc) - R_EARTH, 1),
            "perigee_km": round(a * (1 - ecc) - R_EARTH, 1),
            "inclination_deg": float(fields["INCLINATION"]),
            "elements_epoch": fields["EPOCH"],
        },
    }


def window_ticks(fields):
    """How many grid steps make up TRACK_ORBITS orbits (capped)."""
    period_sec = 86400 / float(fields["MEAN_MOTION"])
    return int(min(TRACK_ORBITS * period_sec, MAX_TRACK_MIN * 60) // INTERVAL)


# ---------- main loop ----------
if not rds.exists("tracked") and DEFAULT_TRACKED:
    rds.sadd("tracked", *DEFAULT_TRACKED)

print(f"Tracker started, interval {INTERVAL}s, history {TRACK_ORBITS} orbits", flush=True)

while True:
    tick = math.floor(time.time() / INTERVAL) * INTERVAL     # current point of the time grid

    for sat_id in sorted(rds.smembers("tracked")):
        try:
            loaded = load(sat_id)
            if loaded is None:
                continue
            satrec, fields = loaded
            name = fields.get("OBJECT_NAME", sat_id)

            oldest = tick - window_ticks(fields) * INTERVAL
            prev = last_tick.get(sat_id)
            # first time (or after a restart): the whole window; otherwise only what is missing
            start = oldest if prev is None else max(prev + INTERVAL, oldest)

            frames = []
            t = start
            while t <= tick:
                frame = make_frame(sat_id, name, satrec, fields, float(t))
                if frame:
                    frames.append(json.dumps(frame))
                t += INTERVAL

            if frames:
                rds.lpush(QUEUE_NAME, *frames)               # oldest frame is consumed first
            if len(frames) > 1:
                print(f"{name}: sent {len(frames)} frames (history / gap fill)", flush=True)
            last_tick[sat_id] = tick
        except Exception as e:
            print(f"Tracker error for {sat_id}: {e}", flush=True)

    time.sleep(max(0.0, tick + INTERVAL - time.time()) + 0.05)   # wait for the next grid point