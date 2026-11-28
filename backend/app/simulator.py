"""
Simulator module for EV Battery Fire Early-Warning System.

Generates realistic sensor readings based on the active scenario
('normal', 'overheat', 'gas_leak', 'thermal_runaway', 'sensor_disconnect')
and POSTs them to the backend ingestion endpoint.

Features smooth, exponential recovery towards baseline when any protective action
(open relay, emergency shutdown, stop charging, reduce load, start cooling) is taken
or when normal scenario is selected, with steady 1.0s timing cadence.
"""

import threading
import time
import random
import logging
from typing import Optional, Dict, Any
import requests

from app.config import settings

logger = logging.getLogger(__name__)

# Device ID for simulator
SIM_DEVICE_ID = "SIM_ESP32"


class BatterySimulator:
    """
    Simulates EV battery sensor readings for various operational scenarios.
    Implements continuous exponential smoothing for gradual, realistic cooldowns
    and recovery upon protective intervention or scenario reset.
    """

    def __init__(
        self,
        device_id: str = SIM_DEVICE_ID,
        target_temp_c: Optional[float] = None,
        target_gas_raw: Optional[int] = None,
    ):
        self.device_id = device_id
        self.uptime_ms = 0

        # Normal baselines
        self.target_temp_c = target_temp_c if target_temp_c is not None else getattr(settings, "sim_recovery_target_temp_c", 30.0)
        self.target_gas_raw = target_gas_raw if target_gas_raw is not None else getattr(settings, "sim_recovery_target_gas_raw", 1950)
        self.target_voltage = 3.85
        self.target_current = 10.0

        # Initialize from latest DB reading if available to prevent snapping on reload
        init_temp = self.target_temp_c
        init_gas = self.target_gas_raw
        init_uptime = 0
        try:
            from app.db import SessionLocal
            from app.models import Reading
            _db = SessionLocal()
            _latest = _db.query(Reading).order_by(Reading.ts_utc.desc()).first()
            if _latest and _latest.temp_c is not None:
                init_temp = float(_latest.temp_c)
                init_gas = int(_latest.gas_raw)
                init_uptime = int(_latest.uptime_ms or 0)
            _db.close()
        except Exception:
            pass

        self.temp_c = init_temp
        self.gas_raw = init_gas
        self.uptime_ms = init_uptime
        self.voltage = self.target_voltage
        self.current = self.target_current
        self.soc = 60.0
        self.temp_sensor_ok = True
        self.relay_open = False
        self.buzzer_on = False

    def step(self, scenario: str) -> Dict[str, Any]:
        """Generate next reading based on current scenario and hardware actuator status."""
        self.uptime_ms += 1000

        # Special Case: Sensor Disconnect
        if scenario == "sensor_disconnect":
            self.temp_sensor_ok = False
            gas_gap = self.target_gas_raw - self.gas_raw
            self.gas_raw += int(gas_gap * 0.05 + random.randint(-10, 10))
            state = "CRITICAL"
            self.relay_open = True
            self.buzzer_on = True

            self.temp_c = max(-40.0, min(124.9, round(self.temp_c, 2)))
            self.gas_raw = max(0, min(4095, int(self.gas_raw)))
            return {
                "device_id": self.device_id,
                "uptime_ms": self.uptime_ms,
                "temp_c": self.temp_c,
                "gas_raw": self.gas_raw,
                "temp_sensor_ok": False,
                "state": state,
                "relay_open": self.relay_open,
                "buzzer_on": self.buzzer_on,
                "voltage": round(self.voltage, 3),
                "current": round(self.current, 2),
                "soc": round(self.soc, 1),
            }

        self.temp_sensor_ok = True

        # Check hardware actuator status
        try:
            from app.hardware import hardware
            hw = hardware.get_status()
        except Exception:
            hw = {}

        relay_open = bool(hw.get("relay_open", False))
        emergency_stopped = bool(hw.get("emergency_stopped", False))
        cooling_enabled = bool(hw.get("cooling_enabled", False))
        charging_cut = bool(hw.get("charging_cut", False))
        load_reduction_pct = int(hw.get("load_reduction_pct", 0))

        # Mirror actuator states
        self.relay_open = relay_open
        self.buzzer_on = bool(hw.get("buzzer_sounding", False))

        is_protection_active = (
            relay_open
            or emergency_stopped
            or cooling_enabled
            or charging_cut
            or load_reduction_pct > 0
        )

        # -----------------------------------------------------------------
        # PROTECTIVE RECOVERY MODE: Only when an actuator is actively tripped
        # -----------------------------------------------------------------
        if is_protection_active:
            if cooling_enabled or emergency_stopped:
                alpha_temp = getattr(settings, "sim_recovery_speed_cooling", 0.09)
                alpha_gas = getattr(settings, "sim_recovery_speed_gas_fan", 0.065)
            elif relay_open:
                alpha_temp = getattr(settings, "sim_recovery_speed_passive", 0.055)
                alpha_gas = getattr(settings, "sim_recovery_speed_gas", 0.038)
            elif load_reduction_pct > 0 or charging_cut:
                alpha_temp = 0.045
                alpha_gas = 0.030
            else:
                alpha_temp = getattr(settings, "sim_recovery_speed_passive", 0.055)
                alpha_gas = getattr(settings, "sim_recovery_speed_gas", 0.038)

            temp_gap = self.target_temp_c - self.temp_c
            self.temp_c += temp_gap * alpha_temp + random.uniform(-0.12, 0.12)

            gas_gap = self.target_gas_raw - self.gas_raw
            self.gas_raw += int(gas_gap * alpha_gas + random.randint(-8, 8))

            if relay_open or emergency_stopped:
                self.current = 0.0
            elif load_reduction_pct > 0:
                target_current = self.target_current * (1.0 - load_reduction_pct / 100.0)
                self.current += (target_current - self.current) * 0.4 + random.uniform(-0.05, 0.05)
            else:
                self.current += (self.target_current - self.current) * 0.15 + random.uniform(-0.05, 0.05)

            self.voltage += (self.target_voltage - self.voltage) * 0.08 + random.uniform(-0.005, 0.005)

        # -----------------------------------------------------------------
        # SCENARIO MODES: Runs smoothly when no protective override is active
        # -----------------------------------------------------------------
        elif scenario == "normal":
            # Smooth exponential approach towards normal baseline (~30°C, ~1950 ADC)
            temp_gap = self.target_temp_c - self.temp_c
            self.temp_c += temp_gap * 0.06 + random.uniform(-0.1, 0.1)

            gas_gap = self.target_gas_raw - self.gas_raw
            self.gas_raw += int(gas_gap * 0.05 + random.randint(-6, 6))

            self.current += (self.target_current - self.current) * 0.15 + random.uniform(-0.05, 0.05)
            self.voltage += (self.target_voltage - self.voltage) * 0.08 + random.uniform(-0.005, 0.005)

        elif scenario == "overheat":
            # Temperature rises steadily toward and past 80°C (target 86°C)
            temp_target = 86.0
            temp_gap = temp_target - self.temp_c
            self.temp_c += max(0.5, temp_gap * 0.08) + random.uniform(0.2, 0.6)

            # Gas rises only slightly
            gas_target = 2350
            gas_gap = gas_target - self.gas_raw
            self.gas_raw += int(gas_gap * 0.04 + random.randint(-3, 6))

            self.current += (12.5 - self.current) * 0.15 + random.uniform(-0.1, 0.1)
            self.voltage += (3.65 - self.voltage) * 0.08 + random.uniform(-0.01, 0.01)

        elif scenario == "gas_leak":
            # Gas rises steadily toward and past 3900 ADC (target 4050 ADC)
            gas_target = 4050
            gas_gap = gas_target - self.gas_raw
            self.gas_raw += int(max(15, gas_gap * 0.09) + random.randint(15, 30))

            # Temperature rises only slightly (ambient / baseline ~31-33°C)
            temp_target = 32.5
            temp_gap = temp_target - self.temp_c
            self.temp_c += temp_gap * 0.03 + random.uniform(-0.05, 0.08)

            self.current += (10.0 - self.current) * 0.15 + random.uniform(-0.05, 0.05)
            self.voltage += (3.80 - self.voltage) * 0.08 + random.uniform(-0.005, 0.005)

        elif scenario == "thermal_runaway":
            # Both temperature and gas rise rapidly but smoothly
            temp_target = 92.0
            temp_gap = temp_target - self.temp_c
            self.temp_c += max(1.0, temp_gap * 0.11) + random.uniform(0.4, 1.0)

            gas_target = 4100
            gas_gap = gas_target - self.gas_raw
            self.gas_raw += int(max(30, gas_gap * 0.12) + random.randint(25, 45))

            self.current += (16.0 - self.current) * 0.2 + random.uniform(-0.2, 0.2)
            self.voltage += (3.45 - self.voltage) * 0.1 + random.uniform(-0.01, 0.01)

        # Update SOC smoothly
        self.soc = max(0.0, min(100.0, self.soc - (self.current / 3600.0) * 0.02))

        # Clamp bounds
        self.temp_c = max(-40.0, min(124.9, round(self.temp_c, 2)))
        self.gas_raw = max(0, min(4095, int(self.gas_raw)))
        self.voltage = round(max(2.5, min(4.35, self.voltage)), 3)
        self.current = round(max(0.0, min(50.0, self.current)), 2)
        self.soc = round(self.soc, 1)

        # Device-side state evaluation
        if self.temp_c >= settings.temp_critical_c or self.gas_raw >= settings.gas_critical:
            state = "CRITICAL"
        elif self.temp_c >= settings.temp_warning_c or self.gas_raw >= settings.gas_warning:
            state = "WARNING"
        else:
            state = "NORMAL"

        return {
            "device_id": self.device_id,
            "uptime_ms": self.uptime_ms,
            "temp_c": self.temp_c,
            "gas_raw": self.gas_raw,
            "temp_sensor_ok": self.temp_sensor_ok,
            "state": state,
            "relay_open": self.relay_open,
            "buzzer_on": self.buzzer_on,
            "voltage": self.voltage,
            "current": self.current,
            "soc": self.soc,
        }


# Background thread management
_simulator_thread: Optional[threading.Thread] = None
_stop_event = threading.Event()


def _simulator_worker(api_url: str, api_key: str):
    """Background worker loop sending simulated readings at a steady 1-second cadence."""
    sim = BatterySimulator()
    logger.info("Background simulator worker started.")

    # Give server 1.5 seconds to bind port
    _stop_event.wait(1.5)

    session = requests.Session()
    next_tick = time.monotonic()

    while not _stop_event.is_set():
        next_tick += 1.0

        # Dynamically read scenario on EVERY reading
        try:
            from app.db import SessionLocal
            from app.models import Setting
            _db = SessionLocal()
            _setting = _db.query(Setting).filter(Setting.key == "simulator_scenario").first()
            if _setting and _setting.value:
                scenario = _setting.value
            else:
                from app.routers.sim import current_scenario
                scenario = current_scenario
            _db.close()
        except Exception:
            try:
                from app.routers.sim import current_scenario
                scenario = current_scenario
            except Exception:
                scenario = "normal"

        payload = sim.step(scenario)

        try:
            resp = session.post(
                api_url,
                json=payload,
                headers={"X-Api-Key": api_key},
                timeout=2.0
            )
            if resp.status_code != 201:
                logger.warning(f"Simulator POST returned HTTP {resp.status_code}: {resp.text}")
        except requests.exceptions.RequestException:
            # Server might be reloading or shutting down; ignore and retry
            pass
        except Exception as e:
            logger.error(f"Simulator error: {e}")

        # Sleep remaining time until next exact 1.0s tick
        now = time.monotonic()
        sleep_dur = max(0.01, next_tick - now)
        _stop_event.wait(sleep_dur)

    logger.info("Background simulator worker stopped cleanly.")


def start_embedded_simulator(api_url: str = "http://127.0.0.1:8000/api/readings"):
    """Start embedded simulator in background thread if not already running."""
    global _simulator_thread, _stop_event

    if _simulator_thread is not None and _simulator_thread.is_alive():
        logger.info("Simulator thread already running; skipping start.")
        return

    _stop_event.clear()
    _simulator_thread = threading.Thread(
        target=_simulator_worker,
        args=(api_url, settings.api_key),
        daemon=True,
        name="BMS-Simulator"
    )
    _simulator_thread.start()
    logger.info("Embedded simulator thread launched.")


def stop_embedded_simulator():
    """Stop the background simulator cleanly."""
    global _simulator_thread, _stop_event

    if _simulator_thread is not None:
        _stop_event.set()
        _simulator_thread.join(timeout=2.0)
        _simulator_thread = None
        logger.info("Embedded simulator stopped.")
