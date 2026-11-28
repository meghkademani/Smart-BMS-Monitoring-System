"""
Simulated Hardware Implementation.

Tracks state in memory and synchronizes with database settings so that
all processes (Uvicorn workers, background threads, and CLI scripts)
share an identical live actuator state.
Contains clear integration points showing where physical UART / Serial,
MQTT, or GPIO drivers connect when deployed to real vehicle hardware.
"""

import logging
from typing import Dict, Any
from app.hardware.base import HardwareInterface

logger = logging.getLogger(__name__)


def _get_setting(key: str, default: str) -> str:
    """Retrieve setting from DB with graceful fallback."""
    try:
        from app.db import SessionLocal
        from app.models import Setting
        db = SessionLocal()
        s = db.query(Setting).filter(Setting.key == key).first()
        val = s.value if s else default
        db.close()
        return val
    except Exception:
        return default


def _set_setting(key: str, val: str):
    """Persist setting to DB for cross-process synchronization."""
    try:
        from app.db import SessionLocal
        from app.models import Setting
        db = SessionLocal()
        s = db.query(Setting).filter(Setting.key == key).first()
        if not s:
            s = Setting(key=key, value=str(val))
            db.add(s)
        else:
            s.value = str(val)
        db.commit()
        db.close()
    except Exception:
        pass


class SimulatedHardware(HardwareInterface):
    """
    Software simulation of BMS protection circuit actuators.

    TODO FOR PHYSICAL HARDWARE INTEGRATION:
    -------------------------------------------------------------
    To connect to a real circuit:
      1. Serial / UART:
         Use `pyserial`:
           `ser = serial.Serial('/dev/ttyUSB0', 115200)`
           `ser.write(b'RELAY_OPEN\\n')` or binary protocol frame.
      2. MQTT:
         Use `paho-mqtt`:
           `client.publish('bms/actuator/relay', 'OPEN', qos=1)`
      3. Direct GPIO (Raspberry Pi / Jetson / Embedded Linux):
         `import RPi.GPIO as GPIO`
         `GPIO.output(RELAY_PIN, GPIO.LOW)`
    -------------------------------------------------------------
    """

    def __init__(self):
        self._relay_open: bool = False
        self._charging_cut: bool = False
        self._load_reduction_pct: int = 0
        self._cooling_enabled: bool = False
        self._buzzer_sounding: bool = False
        self._emergency_stopped: bool = False

    @property
    def relay_open(self) -> bool:
        val = _get_setting("hw_relay_open", str(self._relay_open))
        return val.lower() == "true"

    @relay_open.setter
    def relay_open(self, value: bool):
        self._relay_open = value
        _set_setting("hw_relay_open", str(value).lower())

    @property
    def charging_cut(self) -> bool:
        val = _get_setting("hw_charging_cut", str(self._charging_cut))
        return val.lower() == "true"

    @charging_cut.setter
    def charging_cut(self, value: bool):
        self._charging_cut = value
        _set_setting("hw_charging_cut", str(value).lower())

    @property
    def load_reduction_pct(self) -> int:
        val = _get_setting("hw_load_reduction_pct", str(self._load_reduction_pct))
        try:
            return int(val)
        except ValueError:
            return 0

    @load_reduction_pct.setter
    def load_reduction_pct(self, value: int):
        self._load_reduction_pct = value
        _set_setting("hw_load_reduction_pct", str(value))

    @property
    def cooling_enabled(self) -> bool:
        val = _get_setting("hw_cooling_enabled", str(self._cooling_enabled))
        return val.lower() == "true"

    @cooling_enabled.setter
    def cooling_enabled(self, value: bool):
        self._cooling_enabled = value
        _set_setting("hw_cooling_enabled", str(value).lower())

    @property
    def buzzer_sounding(self) -> bool:
        val = _get_setting("hw_buzzer_sounding", str(self._buzzer_sounding))
        return val.lower() == "true"

    @buzzer_sounding.setter
    def buzzer_sounding(self, value: bool):
        self._buzzer_sounding = value
        _set_setting("hw_buzzer_sounding", str(value).lower())

    @property
    def emergency_stopped(self) -> bool:
        val = _get_setting("hw_emergency_stopped", str(self._emergency_stopped))
        return val.lower() == "true"

    @emergency_stopped.setter
    def emergency_stopped(self, value: bool):
        self._emergency_stopped = value
        _set_setting("hw_emergency_stopped", str(value).lower())

    def open_relay(self) -> bool:
        self.relay_open = True
        logger.warning("[HARDWARE] Main Contactor OPENED (Pack power cut).")
        return True

    def close_relay(self) -> bool:
        self.relay_open = False
        self.emergency_stopped = False
        self.charging_cut = False
        self.load_reduction_pct = 0
        self.cooling_enabled = False
        self.buzzer_sounding = False
        logger.info("[HARDWARE] Main Contactor CLOSED (Pack power restored).")
        return True

    def reset_all(self) -> bool:
        """Reset all protective overrides to nominal operating state."""
        self.relay_open = False
        self.emergency_stopped = False
        self.charging_cut = False
        self.load_reduction_pct = 0
        self.cooling_enabled = False
        self.buzzer_sounding = False
        return True

    def cut_charging(self) -> bool:
        self.charging_cut = True
        logger.warning("[HARDWARE] Charger Cutoff engaged.")
        return True

    def reduce_load(self, percent: int = 50) -> bool:
        self.load_reduction_pct = max(0, min(100, percent))
        logger.info(f"[HARDWARE] Inverter load derated by {self.load_reduction_pct}%.")
        return True

    def enable_cooling(self) -> bool:
        self.cooling_enabled = True
        logger.info("[HARDWARE] Thermal Management active cooling ENABLED.")
        return True

    def sound_buzzer(self) -> bool:
        self.buzzer_sounding = True
        logger.warning("[HARDWARE] Acoustic buzzer triggered.")
        return True

    def emergency_shutdown(self) -> bool:
        """
        Failsafe emergency sequence.
        Executes in strict priority order:
        1. Open relay (cut pack power)
        2. Cut charging circuit
        3. Reduce inverter load by 100% (zero load)
        4. Enable active cooling (fans/pumps)
        5. Sound alarm buzzer
        Continues even if any step encounters an error.
        """
        self.emergency_stopped = True
        steps = [
            ("open_relay", self.open_relay),
            ("cut_charging", self.cut_charging),
            ("reduce_load", lambda: self.reduce_load(100)),
            ("enable_cooling", self.enable_cooling),
            ("sound_buzzer", self.sound_buzzer),
        ]
        
        all_succeeded = True
        for step_name, step_fn in steps:
            try:
                res = step_fn()
                if not res:
                    all_succeeded = False
                    logger.error(f"[HARDWARE] Emergency shutdown step failed: {step_name}")
            except Exception as e:
                all_succeeded = False
                logger.error(f"[HARDWARE] Exception during emergency shutdown step '{step_name}': {e}")

        logger.critical("[HARDWARE] EMERGENCY SHUTDOWN EXECUTED across all actuators.")
        return all_succeeded

    def get_status(self) -> Dict[str, Any]:
        return {
            "relay_open": self.relay_open,
            "charging_cut": self.charging_cut,
            "load_reduction_pct": self.load_reduction_pct,
            "cooling_enabled": self.cooling_enabled,
            "buzzer_sounding": self.buzzer_sounding,
            "emergency_stopped": self.emergency_stopped,
            "mode": "simulated",
        }


# Global hardware actuator singleton instance
hardware = SimulatedHardware()

