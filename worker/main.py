import json
import os
import time

import redis

from telemetry import Satellite

TIME_SCALE = float(os.getenv("TIME_SCALE", 60))
INTERVAL = float(os.getenv("INTERVAL_SEC", 1))
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
QUEUE_NAME = os.getenv("QUEUE_NAME", "telemetry")

rds = redis.Redis(host=REDIS_HOST, port=REDIS_PORT)

# The simulation start time lives in Redis, so after a restart the satellite
# continues its orbit instead of jumping back to (0, 0).
rds.set("sim_start", time.time(), nx=True)
start = float(rds.get("sim_start"))

sat = Satellite()
sat.last_t = (time.time() - start) * TIME_SCALE   # do not integrate the battery over the downtime
seq = 0

print(f"Worker started, sending to {REDIS_HOST}:{REDIS_PORT}, queue '{QUEUE_NAME}'", flush=True)

while True:
    now = time.time()
    elapsed = (now - start) * TIME_SCALE
    frame = sat.frame(elapsed, seq)
    frame["ts"] = now            # real time of the frame (used by the map to detect gaps)
    rds.lpush(QUEUE_NAME, json.dumps(frame))
    seq += 1
    time.sleep(INTERVAL)