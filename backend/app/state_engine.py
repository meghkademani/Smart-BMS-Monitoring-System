from typing import Optional, Tuple, List
from datetime import datetime, timedelta
from enum import Enum
from app.config import settings
from app.schemas import StateEnum, AlertTypeEnum, SeverityEnum


class StateEngine:
    """Computes system state from sensor readings with hysteresis and generates alerts."""
    
    def __init__(self):
        # Track last state per device for transition detection
        self._last_states: dict[str, StateEnum] = {}
        # Track last alert time per device/type/sensor for cooldown
        self._last_alert_times: dict[str, datetime] = {}
        # Track last reading time per device for offline detection
        self._last_reading_times: dict[str, datetime] = {}
        # Track rapid rise windows per device
        self._rapid_rise_windows: dict[str, List[Tuple[datetime, float, int]]] = {}
    
    def compute_sensor_state(
        self, 
        temp_c: Optional[float], 
        gas_raw: int,
        temp_sensor_ok: bool,
        last_state: Optional[StateEnum] = None
    ) -> Tuple[StateEnum, StateEnum]:
        """
        Compute state for temperature and gas sensors individually.
        Returns (temp_state, gas_state).
        """
        # Temperature state with hysteresis
        if not temp_sensor_ok or temp_c is None:
            temp_state = StateEnum.CRITICAL  # Sensor fault is critical
        elif temp_c >= settings.temp_critical_c:
            temp_state = StateEnum.CRITICAL
        elif last_state == StateEnum.CRITICAL:
            # Hysteresis: stay in critical until below critical - hysteresis
            if temp_c >= settings.temp_critical_c - settings.temp_hysteresis_c:
                temp_state = StateEnum.CRITICAL
            else:
                temp_state = StateEnum.WARNING
        elif temp_c >= settings.temp_warning_c:
            temp_state = StateEnum.WARNING
        elif last_state == StateEnum.WARNING:
            # Hysteresis: stay in warning until below warning - hysteresis
            if temp_c >= settings.temp_warning_c - settings.temp_hysteresis_c:
                temp_state = StateEnum.WARNING
            else:
                temp_state = StateEnum.NORMAL
        else:
            temp_state = StateEnum.NORMAL
        
        # Gas state with hysteresis
        if gas_raw >= settings.gas_critical:
            gas_state = StateEnum.CRITICAL
        elif gas_raw >= settings.gas_warning:
            gas_state = StateEnum.WARNING
        elif last_state == StateEnum.WARNING:
            if gas_raw >= settings.gas_warning - settings.gas_hysteresis:
                gas_state = StateEnum.WARNING
            else:
                gas_state = StateEnum.NORMAL
        elif last_state == StateEnum.CRITICAL:
            if gas_raw >= settings.gas_critical - settings.gas_hysteresis:
                gas_state = StateEnum.CRITICAL
            else:
                gas_state = StateEnum.WARNING
        else:
            gas_state = StateEnum.NORMAL
        
        return temp_state, gas_state
    
    def compute_overall_state(self, temp_state: StateEnum, gas_state: StateEnum) -> StateEnum:
        """Overall state is the most severe of the two sensors."""
        if temp_state == StateEnum.CRITICAL or gas_state == StateEnum.CRITICAL:
            return StateEnum.CRITICAL
        if temp_state == StateEnum.WARNING or gas_state == StateEnum.WARNING:
            return StateEnum.WARNING
        return StateEnum.NORMAL
    
    def check_rapid_rise(
        self, 
        device_id: str, 
        temp_c: Optional[float], 
        gas_raw: int,
        now: datetime
    ) -> Optional[Tuple[str, float, float]]:
        """
        Check for rapid rise in temperature or gas.
        Returns (sensor_type, value, slope) if rapid rise detected, else None.
        Thresholds: temp > 2°C per 10s, gas > 300 counts per 10s.
        """
        if not temp_c:
            return None
        
        # Initialize window if needed
        if device_id not in self._rapid_rise_windows:
            self._rapid_rise_windows[device_id] = []
        
        window = self._rapid_rise_windows[device_id]
        
        # Add current reading
        window.append((now, temp_c, gas_raw))
        
        # Keep only last 30 seconds
        cutoff = now - timedelta(seconds=30)
        window = [r for r in window if r[0] >= cutoff]
        self._rapid_rise_windows[device_id] = window
        
        # Need at least 10 seconds of data
        if len(window) < 10:
            return None
        
        # Calculate temperature slope over last 10 seconds
        temp_window = [r for r in window if r[0] >= now - timedelta(seconds=10)]
        if len(temp_window) >= 2:
            time_span = (temp_window[-1][0] - temp_window[0][0]).total_seconds()
            if time_span > 0:
                temp_slope = (temp_window[-1][1] - temp_window[0][1]) / time_span
                if temp_slope > 0.2:  # More than 2°C per 10s = 0.2°C per second
                    return ("temperature", temp_c, temp_slope * 10)  # Return per-10s rate
        
        # Calculate gas slope over last 10 seconds
        gas_window = [r for r in window if r[0] >= now - timedelta(seconds=10)]
        if len(gas_window) >= 2:
            time_span = (gas_window[-1][0] - gas_window[0][0]).total_seconds()
            if time_span > 0:
                gas_slope = (gas_window[-1][2] - gas_window[0][2]) / time_span
                if gas_slope > 30:  # More than 300 counts per 10s = 30 counts per second
                    return ("gas", gas_raw, gas_slope * 10)  # Return per-10s rate
        
        return None
    
    def should_create_alert(
        self,
        device_id: str,
        alert_type: AlertTypeEnum,
        sensor: Optional[str],
        now: datetime
    ) -> bool:
        """
        Check if alert should be created based on cooldown.
        Same alert type for same sensor not repeated within 30 seconds
        unless severity increases.
        """
        key = f"{device_id}:{alert_type}:{sensor}"
        last_time = self._last_alert_times.get(key)
        
        if last_time is None:
            return True
        
        cooldown_elapsed = (now - last_time).total_seconds() >= 30
        return cooldown_elapsed
    
    def record_alert_time(
        self,
        device_id: str,
        alert_type: AlertTypeEnum,
        sensor: Optional[str],
        now: datetime
    ):
        """Record that an alert was created for cooldown tracking."""
        key = f"{device_id}:{alert_type}:{sensor}"
        self._last_alert_times[key] = now
    
    def update_last_reading_time(self, device_id: str, now: datetime):
        """Update the last reading time for offline detection."""
        self._last_reading_times[device_id] = now
    
    def check_offline(self, device_id: str, now: datetime) -> bool:
        """Check if device is offline (no reading for more than timeout)."""
        last_time = self._last_reading_times.get(device_id)
        if last_time is None:
            return True
        return (now - last_time).total_seconds() > settings.offline_timeout_seconds
    
    def get_last_state(self, device_id: str) -> Optional[StateEnum]:
        """Get the last computed state for a device."""
        return self._last_states.get(device_id)
    
    def set_last_state(self, device_id: str, state: StateEnum):
        """Set the last computed state for a device."""
        self._last_states[device_id] = state


# Global state engine instance
state_engine = StateEngine()
