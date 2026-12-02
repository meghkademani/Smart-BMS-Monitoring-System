"""
Simulator module for EV Battery Fire Early-Warning System.

Generates realistic sensor readings based on the active scenario
('normal', 'overheat', 'gas_leak', 'thermal_runaway', 'sensor_disconnect')
and POSTs them to the backend ingestion endpoint.

Thermal Runaway replays the digitized Han et al. (Energies 2023, 16, 3620,
Fig. 10) curve from backend/data/paper_fig10_thermal_runaway.csv, modeling CH4
in ppm and converting to ADC for the backend.

Features smooth, exponential recovery towards baseline when any protective action
(open relay, emergency shutdown, stop charging, reduce load, start cooling) is taken
or when normal scenario is selected, with steady 1.0s timing cadence.
"""

import csv
import threading
import time
import random
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
import requests

from app.config import settings

logger = logging.getLogger(__name__)

# Device ID for simulator
SIM_DEVICE_ID = "SIM_ESP32"

# Paper timeline scaling: paper_time_s = (time.monotonic() - scenario_start) * SCENARIO_TIME_SCALE
# At 15x, the 1500s paper event takes ~100 real seconds.
SCENARIO_TIME_SCALE = 15.0

# Noise scale: 1.0 = normal slowly varying low-pass noise, 0.0 = pure replay
SIM_NOISE_SCALE = 1.0

# Configurable max pack voltage multiplier during Phase IV spike
MAX_VOLTAGE_MULT = 1.6

# If True and relay opens at paper_time >= 1400s during Thermal Runaway,
# temperature, gas, and voltage follow the CSV's own post-cut curve while current = 0.
TR_POST_CUT_MOMENTUM = True

# Paper Fig. 10 CSV path
PAPER_CSV_PATH = Path(__file__).parent.parent / "data" / "paper_fig10_thermal_runaway.csv"

# Calibration table (piecewise-linear both ways; identical constants in frontend)
GAS_ADC_ZERO = 0
GAS_ADC_BASE = 1950
GAS_ADC_WARN = 3500
GAS_ADC_CRIT = 3900
GAS_ADC_FULL = 4095

GAS_PPM_ZERO = 0.0
GAS_PPM_BASE = 6000.0
GAS_PPM_WARN = 16000.0
GAS_PPM_CRIT = 25000.0
GAS_PPM_FULL = 42000.0

_CALIBRATION_POINTS: List[Tuple[int, float]] = [
    (GAS_ADC_ZERO, GAS_PPM_ZERO),
    (GAS_ADC_BASE, GAS_PPM_BASE),
    (GAS_ADC_WARN, GAS_PPM_WARN),
    (GAS_ADC_CRIT, GAS_PPM_CRIT),
    (GAS_ADC_FULL, GAS_PPM_FULL),
]


def adc_to_ppm(adc: float) -> float:
    """Piecewise-linear conversion from gas ADC (0..4095) to CH4 ppm."""
    if adc <= GAS_ADC_ZERO:
        return GAS_PPM_ZERO
    if adc >= GAS_ADC_FULL:
        return GAS_PPM_FULL
    for (a0, p0), (a1, p1) in zip(_CALIBRATION_POINTS, _CALIBRATION_POINTS[1:]):
        if a0 <= adc <= a1:
            return p0 + (adc - a0) * (p1 - p0) / (a1 - a0)
    return GAS_PPM_BASE


def ppm_to_adc(ppm: float) -> int:
    """Piecewise-linear conversion from CH4 ppm to gas ADC (0..4095)."""
    if ppm <= GAS_PPM_ZERO:
        return GAS_ADC_ZERO
    if ppm >= GAS_PPM_FULL:
        return GAS_ADC_FULL
    for (a0, p0), (a1, p1) in zip(_CALIBRATION_POINTS, _CALIBRATION_POINTS[1:]):
        if p0 <= ppm <= p1:
            val = a0 + (ppm - p0) * (a1 - a0) / (p1 - p0)
            return max(GAS_ADC_ZERO, min(GAS_ADC_FULL, int(round(val))))
    return GAS_ADC_BASE


def _load_paper_csv() -> Dict[str, List[float]]:
    """Load digitized Fig. 10 CSV once at module startup."""
    times: List[float] = []
    ch4: List[float] = []
    temp: List[float] = []
    volt: List[float] = []
    try:
        with open(PAPER_CSV_PATH, "r", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                times.append(float(row["time_s"]))
                ch4.append(float(row["ch4_ppm"]))
                temp.append(float(row["temperature_c"]))
                volt.append(float(row["cell_voltage_v"]))
        logger.info(f"Loaded paper Fig. 10 CSV ({len(times)} rows) from {PAPER_CSV_PATH}")
    except Exception as e:
        logger.error(f"Failed to load paper CSV {PAPER_CSV_PATH}: {e}")
    return {"time_s": times, "ch4_ppm": ch4, "temperature_c": temp, "cell_voltage_v": volt}


_PAPER_DATA = _load_paper_csv()


def _interp_series(times: List[float], values: List[float], t: float) -> float:
    """Piecewise-linear interpolation on sorted times (clamped at ends, no overshoot)."""
    if not times or not values:
        return 0.0
    if t <= times[0]:
        return values[0]
    if t >= times[-1]:
        return values[-1]
    lo, hi = 0, len(times) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if times[mid] <= t:
            lo = mid
        else:
            hi = mid
    t0, t1 = times[lo], times[hi]
    if t1 == t0:
        return values[lo]
    frac = (t - t0) / (t1 - t0)
    return values[lo] + frac * (values[hi] - values[lo])


class BatterySimulator:
    """
    Simulates EV battery sensor readings for various operational scenarios.
    Implements paper-based Thermal Runaway replay and continuous exponential smoothing
    for gradual, realistic cooldowns and recovery upon protective intervention.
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
        self.target_gas_raw = target_gas_raw if target_gas_raw is not None else getattr(settings, "sim_recovery_target_gas_raw", GAS_ADC_BASE)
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
        self.gas_ppm = adc_to_ppm(init_gas)
        self.uptime_ms = init_uptime
        self.voltage = self.target_voltage
        self.current = self.target_current
        self.soc = 60.0
        self.temp_sensor_ok = True
        self.relay_open = False
        self.buzzer_on = False

        # Independent random streams per channel (no shared noise, no sine)
        self._rng_temp = random.Random()
        self._rng_gas = random.Random()
        self._rng_volt = random.Random()
        self._rng_curr = random.Random()

        # Low-pass filtered random-walk noise states
        self._rw_temp = 0.0
        self._rw_gas_rel = 0.0

        # Monotonic scenario clock and start-value anchors (captured ONCE per scenario start)
        self._active_scenario: Optional[str] = None
        self._scenario_start_mono: float = time.monotonic()
        self._start_temp_c: float = self.temp_c
        self._start_gas_ppm: float = self.gas_ppm
        self._start_voltage: float = self.voltage
        self._was_relay_open: bool = False
        self._post_cut_csv_mode: bool = False
        self._csv_completed: bool = False
        self._blend_seconds: float = 4.0

    def _reset_scenario_clock(self):
        self._scenario_start_mono = time.monotonic()
        self._start_temp_c = self.temp_c
        self._start_gas_ppm = self.gas_ppm
        self._start_voltage = self.voltage
        self._post_cut_csv_mode = False
        self._csv_completed = False

    def _step_lowpass_gas_noise(self, base_ppm: float) -> float:
        """Slowly varying low-pass filtered random-walk noise: +/-0.5% of value * SIM_NOISE_SCALE."""
        if SIM_NOISE_SCALE == 0.0:
            return 0.0
        self._rw_gas_rel = 0.85 * self._rw_gas_rel + self._rng_gas.gauss(0.0, 0.002)
        self._rw_gas_rel = max(-0.005, min(0.005, self._rw_gas_rel))
        return base_ppm * self._rw_gas_rel * SIM_NOISE_SCALE

    def _step_lowpass_temp_noise(self) -> float:
        """Slowly varying low-pass filtered random-walk noise: +/-0.3 C * SIM_NOISE_SCALE."""
        if SIM_NOISE_SCALE == 0.0:
            return 0.0
        self._rw_temp = 0.85 * self._rw_temp + self._rng_temp.gauss(0.0, 0.12)
        self._rw_temp = max(-0.3, min(0.3, self._rw_temp))
        return self._rw_temp * SIM_NOISE_SCALE

    def step(self, scenario: str, _sim_time_s: Optional[float] = None) -> Dict[str, Any]:
        """Generate next reading based on current scenario and hardware actuator status."""
        self.uptime_ms += 1000
        now_mono = _sim_time_s if _sim_time_s is not None else time.monotonic()

        # Detect scenario switch -> restart monotonic clock from current values
        if scenario != self._active_scenario:
            self._active_scenario = scenario
            self._scenario_start_mono = now_mono
            self._start_temp_c = self.temp_c
            self._start_gas_ppm = self.gas_ppm
            self._start_voltage = self.voltage
            self._post_cut_csv_mode = False
            self._csv_completed = False

        elapsed_real_s = max(0.0, now_mono - self._scenario_start_mono)
        times = _PAPER_DATA["time_s"]
        max_paper_t = times[-1] if times else 3000.0
        raw_paper_t = elapsed_real_s * SCENARIO_TIME_SCALE
        paper_t = min(raw_paper_t, max_paper_t)

        # Special Case: Sensor Disconnect
        if scenario == "sensor_disconnect":
            self.temp_sensor_ok = False
            self.gas_ppm = adc_to_ppm(self.gas_raw)
            gas_gap_ppm = GAS_PPM_BASE - self.gas_ppm
            self.gas_ppm += gas_gap_ppm * 0.05 + self._step_lowpass_gas_noise(max(GAS_PPM_BASE, self.gas_ppm))
            self.gas_raw = ppm_to_adc(self.gas_ppm)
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

        # Detect relay open/close transitions during thermal_runaway
        if relay_open and not self._was_relay_open:
            if (
                scenario == "thermal_runaway"
                and TR_POST_CUT_MOMENTUM
                and paper_t >= 1400.0
                and not emergency_stopped
            ):
                self._post_cut_csv_mode = True
            else:
                self._post_cut_csv_mode = False
        elif not relay_open and self._was_relay_open:
            # Relay closed again in a hot scenario -> restart replay from current values
            self._post_cut_csv_mode = False
            self._scenario_start_mono = now_mono
            self._start_temp_c = self.temp_c
            self._start_gas_ppm = self.gas_ppm
            self._start_voltage = self.voltage
            self._csv_completed = False
            elapsed_real_s = 0.0
            paper_t = 0.0
        self._was_relay_open = relay_open

        if scenario == "thermal_runaway" and raw_paper_t >= max_paper_t:
            self._csv_completed = True

        is_protection_active = (
            relay_open
            or emergency_stopped
            or cooling_enabled
            or charging_cut
            or load_reduction_pct > 0
            or self._csv_completed
        )

        # -----------------------------------------------------------------
        # THERMAL RUNAWAY POST-CUT CSV REPLAY (until end of CSV, then recovery)
        # -----------------------------------------------------------------
        if (
            scenario == "thermal_runaway"
            and self._post_cut_csv_mode
            and not self._csv_completed
            and relay_open
            and not emergency_stopped
        ):
            csv_ch4 = _interp_series(times, _PAPER_DATA["ch4_ppm"], paper_t)
            csv_temp = _interp_series(times, _PAPER_DATA["temperature_c"], paper_t)
            csv_volt = _interp_series(times, _PAPER_DATA["cell_voltage_v"], paper_t)

            self.gas_ppm = max(0.0, csv_ch4 + self._step_lowpass_gas_noise(csv_ch4))
            self.gas_raw = ppm_to_adc(self.gas_ppm)
            self.temp_c = csv_temp + self._step_lowpass_temp_noise()

            target_v = min(
                self.target_voltage * MAX_VOLTAGE_MULT,
                self.target_voltage * (csv_volt / 3.4),
            )
            self.voltage = target_v + self._rng_volt.uniform(-0.005, 0.005) * SIM_NOISE_SCALE
            self.current = 0.0

        # -----------------------------------------------------------------
        # PROTECTIVE RECOVERY MODE: Existing gradual exponential recovery
        # -----------------------------------------------------------------
        elif is_protection_active:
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
            self.temp_c += temp_gap * alpha_temp + self._step_lowpass_temp_noise() * 0.4

            gas_gap = self.target_gas_raw - self.gas_raw
            self.gas_raw += int(gas_gap * alpha_gas + self._rng_gas.randint(-4, 4) * SIM_NOISE_SCALE)
            self.gas_ppm = adc_to_ppm(self.gas_raw)

            if relay_open or emergency_stopped:
                self.current = 0.0
            elif load_reduction_pct > 0:
                target_current = self.target_current * (1.0 - load_reduction_pct / 100.0)
                self.current += (target_current - self.current) * 0.4 + self._rng_curr.uniform(-0.05, 0.05) * SIM_NOISE_SCALE
            else:
                self.current += (self.target_current - self.current) * 0.15 + self._rng_curr.uniform(-0.05, 0.05) * SIM_NOISE_SCALE

            self.voltage += (self.target_voltage - self.voltage) * 0.08 + self._rng_volt.uniform(-0.005, 0.005) * SIM_NOISE_SCALE

        # -----------------------------------------------------------------
        # SCENARIO MODES: Runs smoothly when no protective override is active
        # -----------------------------------------------------------------
        elif scenario == "normal":
            temp_gap = self.target_temp_c - self.temp_c
            self.temp_c += temp_gap * 0.06 + self._step_lowpass_temp_noise() * 0.4

            self.gas_ppm = adc_to_ppm(self.gas_raw)
            gas_gap_ppm = GAS_PPM_BASE - self.gas_ppm
            self.gas_ppm += gas_gap_ppm * 0.05 + self._step_lowpass_gas_noise(GAS_PPM_BASE)
            self.gas_raw = ppm_to_adc(self.gas_ppm)

            self.current += (self.target_current - self.current) * 0.15 + self._rng_curr.uniform(-0.05, 0.05) * SIM_NOISE_SCALE
            self.voltage += (self.target_voltage - self.voltage) * 0.08 + self._rng_volt.uniform(-0.005, 0.005) * SIM_NOISE_SCALE

        elif scenario == "overheat":
            paper_rate_c_per_s = (2.8 / 60.0) * SCENARIO_TIME_SCALE
            temp_target = 92.0
            if self.temp_c < temp_target:
                step_t = min(paper_rate_c_per_s, (temp_target - self.temp_c) * 0.08)
                self.temp_c += max(0.0, min(paper_rate_c_per_s, step_t + self._step_lowpass_temp_noise() * 0.3))
            else:
                self.temp_c += self._step_lowpass_temp_noise() * 0.4

            if self.temp_c < 75.0:
                gas_target_ppm = GAS_PPM_BASE + 500.0
            else:
                excess = min(1.0, (self.temp_c - 75.0) / 15.0)
                gas_target_ppm = GAS_PPM_BASE + excess * (GAS_PPM_CRIT - GAS_PPM_BASE)
            self.gas_ppm = adc_to_ppm(self.gas_raw)
            self.gas_ppm += (gas_target_ppm - self.gas_ppm) * 0.08 + self._step_lowpass_gas_noise(max(GAS_PPM_BASE, self.gas_ppm))
            self.gas_raw = ppm_to_adc(self.gas_ppm)

            self.current += (12.5 - self.current) * 0.15 + self._rng_curr.uniform(-0.1, 0.1) * SIM_NOISE_SCALE
            self.voltage += (3.65 - self.voltage) * 0.08 + self._rng_volt.uniform(-0.01, 0.01) * SIM_NOISE_SCALE

        elif scenario == "gas_leak":
            w = min(1.0, elapsed_real_s / self._blend_seconds)
            csv_ch4 = _interp_series(times, _PAPER_DATA["ch4_ppm"], paper_t)
            base_ppm = (1.0 - w) * self._start_gas_ppm + w * csv_ch4
            self.gas_ppm = max(0.0, base_ppm + self._step_lowpass_gas_noise(max(GAS_PPM_BASE, base_ppm)))
            self.gas_raw = ppm_to_adc(self.gas_ppm)

            temp_target = min(self._start_temp_c + 2.5, self._start_temp_c + 4.5)
            self.temp_c += (temp_target - self.temp_c) * 0.04 + self._step_lowpass_temp_noise() * 0.3

            self.current += (10.0 - self.current) * 0.15 + self._rng_curr.uniform(-0.05, 0.05) * SIM_NOISE_SCALE
            self.voltage += (3.80 - self.voltage) * 0.08 + self._rng_volt.uniform(-0.005, 0.005) * SIM_NOISE_SCALE

        elif scenario == "thermal_runaway":
            # Replay Han et al. Fig. 10 CSV independently per column on monotonic clock
            w = min(1.0, elapsed_real_s / self._blend_seconds)

            csv_ch4 = _interp_series(times, _PAPER_DATA["ch4_ppm"], paper_t)
            csv_temp = _interp_series(times, _PAPER_DATA["temperature_c"], paper_t)
            csv_volt = _interp_series(times, _PAPER_DATA["cell_voltage_v"], paper_t)

            # Gas: blend from captured start_gas_ppm into CSV over first 4s, then low-pass noise
            base_ppm = (1.0 - w) * self._start_gas_ppm + w * csv_ch4
            self.gas_ppm = max(0.0, base_ppm + self._step_lowpass_gas_noise(max(GAS_PPM_BASE, base_ppm)))
            self.gas_raw = ppm_to_adc(self.gas_ppm)

            # Temperature: offset so start matches T0, fading to 0 offset by paper t=1400 (csv_temp == 60C)
            if paper_t <= 1400.0:
                f_t = (csv_temp - 15.0) / (60.0 - 15.0)
                target_t = self._start_temp_c + (60.0 - self._start_temp_c) * f_t
            else:
                target_t = csv_temp
            base_temp = (1.0 - w) * self._start_temp_c + w * target_t
            self.temp_c = base_temp + self._step_lowpass_temp_noise()

            # Voltage: pack_V = nominal_pack_V * cell_voltage_v / 3.4, capped at MAX_VOLTAGE_MULT * nominal
            scaled_v = min(
                self.target_voltage * MAX_VOLTAGE_MULT,
                self.target_voltage * (csv_volt / 3.4),
            )
            base_v = (1.0 - w) * self._start_voltage + w * scaled_v
            self.voltage = base_v + self._rng_volt.uniform(-0.005, 0.005) * SIM_NOISE_SCALE

            # Current: steady until relay opens
            self.current += (12.0 - self.current) * 0.2 + self._rng_curr.uniform(-0.05, 0.05) * SIM_NOISE_SCALE

        # Update SOC smoothly
        self.soc = max(0.0, min(100.0, self.soc - (self.current / 3600.0) * 0.02))

        # Clamp bounds
        max_pack_v = max(4.35, self.target_voltage * MAX_VOLTAGE_MULT)
        self.temp_c = max(-40.0, min(124.9, round(self.temp_c, 2)))
        self.gas_raw = max(0, min(4095, int(self.gas_raw)))
        self.voltage = round(max(2.5, min(max_pack_v, self.voltage)), 3)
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
