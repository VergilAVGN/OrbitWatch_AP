import math
import os

ORBIT_PERIOD_SEC = 95 * 60
INCLINATION = math.radians(float(os.getenv("INCLINATION_DEG", "51.6")))
OMEGA_EARTH = 7.2921159e-5  # rad/s, Earth rotation


def get_position(elapsed_sec: float) -> tuple[float, float]:
    """Returns latitude and longitude of the sub-satellite point."""
    n = 2 * math.pi / ORBIT_PERIOD_SEC   # angular speed on orbit
    u = n * elapsed_sec                  # position angle on orbit

    lat = math.degrees(math.asin(math.sin(u) * math.sin(INCLINATION)))
    lon = math.degrees(
        math.atan2(math.sin(u) * math.cos(INCLINATION), math.cos(u))
        - OMEGA_EARTH * elapsed_sec
    )
    lon = (lon + 180) % 360 - 180        # normalize to [-180, 180]
    return round(lat, 4), round(lon, 4)