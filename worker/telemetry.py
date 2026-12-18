import math
import os
import random

from orbit import get_position, ORBIT_PERIOD_SEC

# orbit parameters
orbit_period_sec = ORBIT_PERIOD_SEC
eclipse_fraction = 0.35   # fraction of orbit in eclipse
ALTITUDE_KM = 420

# battery model
BATTERY_CAPACITY_MAH = 2000.0
CHARGE_CURRENT_MA = 320.0        # while sunlit
DISCHARGE_CURRENT_MA = 420.0     # while in eclipse
INTERNAL_RESISTANCE_OHM = 0.15   # voltage sag under load
INITIAL_SOC = float(os.getenv("INITIAL_SOC", 80))   # %, for demo of SAFE mode

# thermal model
TEMP_SUNLIT_C = 30.0             # temperature the battery tends to in sunlight
TEMP_ECLIPSE_C = 0.0             # ... and in the Earth's shadow
THERMAL_TAU_SEC = 1200.0         # thermal inertia


def is_in_eclipse(elapsed_sec: float) -> bool:
    """Determines whether the satellite is in the Earth's shadow."""
    phase = (elapsed_sec % orbit_period_sec) / orbit_period_sec
    return phase < eclipse_fraction


class Satellite:
    """Satellite with internal state (battery charge, temperature)."""

    def __init__(self):
        self.soc = INITIAL_SOC       # state of charge, %
        self.battery_temp = 12.0     # °C
        self.last_t = 0.0

    def frame(self, elapsed_sec: float, packet_seq: int) -> dict:
        dt = max(0.0, elapsed_sec - self.last_t)
        self.last_t = elapsed_sec

        eclipse = is_in_eclipse(elapsed_sec)
        lat, lon = get_position(elapsed_sec)

        # EPS (Electrical Power System)
        if eclipse:
            solar_voltage = 0.0
            solar_current = 0.0
            battery_current = -(DISCHARGE_CURRENT_MA + random.uniform(-15, 15))
        else:
            solar_voltage = round(random.uniform(4.5, 5.2), 2)
            solar_current = round(random.uniform(300, 900), 1)
            if self.soc >= 100.0:
                battery_current = random.uniform(0, 20)      # trickle charge
            else:
                battery_current = CHARGE_CURRENT_MA + random.uniform(-15, 15)

        # integrate charge: mA * s -> mAh -> %
        self.soc += battery_current * dt / 3600.0 / BATTERY_CAPACITY_MAH * 100.0
        self.soc = max(0.0, min(100.0, self.soc))

        # voltage follows charge (2S Li-ion: 6.0 V empty ... 8.4 V full)
        open_circuit = 6.0 + 2.4 * self.soc / 100.0
        sag = (battery_current / 1000.0) * INTERNAL_RESISTANCE_OHM
        battery_voltage = open_circuit + sag + random.uniform(-0.01, 0.01)
        battery_voltage = round(max(6.0, min(8.4, battery_voltage)), 2)

        # temperature moves smoothly towards the target of the current state
        target = TEMP_ECLIPSE_C if eclipse else TEMP_SUNLIT_C
        self.battery_temp += (target - self.battery_temp) * (1 - math.exp(-dt / THERMAL_TAU_SEC))
        battery_temp = round(self.battery_temp + random.uniform(-0.2, 0.2), 1)

        # OBC (On-Board Computer)
        cpu_temp = round(self.battery_temp + 5 + random.uniform(-0.5, 0.5), 1)
        uptime = int(elapsed_sec)
        system_mode = "SAFE" if battery_voltage < 6.5 else "NOMINAL"

        # ADCS (Attitude Determination and Control)
        gyro_x = round(random.uniform(-2.0, 2.0), 3)
        gyro_y = round(random.uniform(-2.0, 2.0), 3)
        gyro_z = round(random.uniform(-2.0, 2.0), 3)
        mag_x = round(random.uniform(-40, 40), 2)
        mag_y = round(random.uniform(-40, 40), 2)
        mag_z = round(random.uniform(-40, 40), 2)

        # COMMS
        rssi = round(random.uniform(-110, -70), 1)
        tx_power_dbm = round(random.uniform(27, 30), 1)

        return {
            "sat_id": "ORBITWATCH-1",            # NEW
            "sat_name": "OrbitWatch SAT-1",      # NEW
            "kind": "simulated",                 # NEW
            "packet_seq": packet_seq,
            "timestamp_sec": round(elapsed_sec, 2),
            "eclipse": eclipse,
            "position": {"lat": lat, "lon": lon, "alt_km": ALTITUDE_KM},
            "eps": {
                "battery_soc_pct": round(self.soc, 1),
                "battery_voltage_v": battery_voltage,
                "battery_current_ma": round(battery_current, 1),
                "battery_temp_c": battery_temp,
                "solar_voltage_v": solar_voltage,
                "solar_current_ma": solar_current,
            },
            "obc": {
                "uptime_sec": uptime,
                "cpu_temp_c": cpu_temp,
                "system_mode": system_mode,
            },
            "adcs": {
                "gyro_deg_s": {"x": gyro_x, "y": gyro_y, "z": gyro_z},
                "magnetometer_ut": {"x": mag_x, "y": mag_y, "z": mag_z},
            },
            "comms": {
                "rssi_dbm": rssi,
                "tx_power_dbm": tx_power_dbm,
            },
        }