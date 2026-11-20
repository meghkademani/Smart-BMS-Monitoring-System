import pytest
from datetime import datetime, timedelta
from app.state_engine import StateEngine
from app.schemas import StateEnum, AlertTypeEnum


@pytest.fixture
def engine():
    """Create a fresh state engine for each test."""
    return StateEngine()


class TestSensorState:
    """Test individual sensor state computation with hysteresis."""
    
    def test_normal_temperature(self, engine):
        temp_state, gas_state = engine.compute_sensor_state(
            temp_c=40.0,
            gas_raw=1000,
            temp_sensor_ok=True,
            last_state=None
        )
        assert temp_state == StateEnum.NORMAL
        assert gas_state == StateEnum.NORMAL
    
    def test_warning_temperature(self, engine):
        temp_state, _ = engine.compute_sensor_state(
            temp_c=65.0,
            gas_raw=1000,
            temp_sensor_ok=True,
            last_state=None
        )
        assert temp_state == StateEnum.WARNING
    
    def test_critical_temperature(self, engine):
        temp_state, _ = engine.compute_sensor_state(
            temp_c=85.0,
            gas_raw=1000,
            temp_sensor_ok=True,
            last_state=None
        )
        assert temp_state == StateEnum.CRITICAL
    
    def test_warning_gas(self, engine):
        _, gas_state = engine.compute_sensor_state(
            temp_c=40.0,
            gas_raw=3600,
            temp_sensor_ok=True,
            last_state=None
        )
        assert gas_state == StateEnum.WARNING
    
    def test_critical_gas(self, engine):
        _, gas_state = engine.compute_sensor_state(
            temp_c=40.0,
            gas_raw=4000,
            temp_sensor_ok=True,
            last_state=None
        )
        assert gas_state == StateEnum.CRITICAL
    
    def test_temperature_hysteresis_down(self, engine):
        """Test that temperature stays in warning until below warning - hysteresis."""
        # First go to warning
        temp_state, _ = engine.compute_sensor_state(
            temp_c=65.0,
            gas_raw=1000,
            temp_sensor_ok=True,
            last_state=None
        )
        assert temp_state == StateEnum.WARNING
        
        # Drop to just below warning threshold
        temp_state, _ = engine.compute_sensor_state(
            temp_c=59.0,
            gas_raw=1000,
            temp_sensor_ok=True,
            last_state=StateEnum.WARNING
        )
        assert temp_state == StateEnum.WARNING  # Should stay in warning
        
        # Drop below warning - hysteresis (60 - 2 = 58)
        temp_state, _ = engine.compute_sensor_state(
            temp_c=57.0,
            gas_raw=1000,
            temp_sensor_ok=True,
            last_state=StateEnum.WARNING
        )
        assert temp_state == StateEnum.NORMAL
    
    def test_critical_hysteresis_down(self, engine):
        """Test that temperature stays in critical until below critical - hysteresis."""
        # First go to critical
        temp_state, _ = engine.compute_sensor_state(
            temp_c=85.0,
            gas_raw=1000,
            temp_sensor_ok=True,
            last_state=None
        )
        assert temp_state == StateEnum.CRITICAL
        
        # Drop to just below critical threshold
        temp_state, _ = engine.compute_sensor_state(
            temp_c=79.0,
            gas_raw=1000,
            temp_sensor_ok=True,
            last_state=StateEnum.CRITICAL
        )
        assert temp_state == StateEnum.CRITICAL  # Should stay in critical
        
        # Drop below critical - hysteresis (80 - 2 = 78)
        temp_state, _ = engine.compute_sensor_state(
            temp_c=77.0,
            gas_raw=1000,
            temp_sensor_ok=True,
            last_state=StateEnum.CRITICAL
        )
        assert temp_state == StateEnum.WARNING
    
    def test_sensor_fault(self, engine):
        temp_state, _ = engine.compute_sensor_state(
            temp_c=None,
            gas_raw=1000,
            temp_sensor_ok=False,
            last_state=None
        )
        assert temp_state == StateEnum.CRITICAL


class TestOverallState:
    """Test overall state computation (most severe wins)."""
    
    def test_both_normal(self, engine):
        state = engine.compute_overall_state(
            StateEnum.NORMAL,
            StateEnum.NORMAL
        )
        assert state == StateEnum.NORMAL
    
    def test_one_warning(self, engine):
        state = engine.compute_overall_state(
            StateEnum.NORMAL,
            StateEnum.WARNING
        )
        assert state == StateEnum.WARNING
        
        state = engine.compute_overall_state(
            StateEnum.WARNING,
            StateEnum.NORMAL
        )
        assert state == StateEnum.WARNING
    
    def test_one_critical(self, engine):
        state = engine.compute_overall_state(
            StateEnum.NORMAL,
            StateEnum.CRITICAL
        )
        assert state == StateEnum.CRITICAL
        
        state = engine.compute_overall_state(
            StateEnum.CRITICAL,
            StateEnum.NORMAL
        )
        assert state == StateEnum.CRITICAL
    
    def test_critical_overrides_warning(self, engine):
        state = engine.compute_overall_state(
            StateEnum.WARNING,
            StateEnum.CRITICAL
        )
        assert state == StateEnum.CRITICAL


class TestRapidRise:
    """Test rapid rise detection."""
    
    def test_no_rapid_rise_insufficient_data(self, engine):
        now = datetime.utcnow()
        result = engine.check_rapid_rise("test-device", 40.0, 1000, now)
        assert result is None
    
    def test_temperature_rapid_rise(self, engine):
        now = datetime.utcnow()
        device_id = "test-device"
        
        # Add readings with rapid temperature rise (> 2°C per 10s)
        # Need at least 10 seconds of data to detect
        for i in range(20):
            t = now + timedelta(seconds=i)
            temp = 40.0 + (i * 0.3)  # 6°C rise over 20s = 3°C per 10s
            result = engine.check_rapid_rise(device_id, temp, 1000, t)
        
        # Check at the end - should detect rapid rise
        result = engine.check_rapid_rise(device_id, 46.0, 1000, now + timedelta(seconds=20))
        assert result is not None
        assert result[0] == "temperature"
        assert result[2] > 2.0  # slope > 2°C per 10s
    
    def test_gas_rapid_rise(self, engine):
        now = datetime.utcnow()
        device_id = "test-device"
        
        # Add readings with rapid gas rise (> 300 counts per 10s)
        # Need at least 10 seconds of data to detect
        for i in range(20):
            t = now + timedelta(seconds=i)
            gas = 1000 + (i * 40)  # 800 counts rise over 20s = 400 counts per 10s
            result = engine.check_rapid_rise(device_id, 40.0, gas, t)
        
        # Check at the end - should detect rapid rise
        result = engine.check_rapid_rise(device_id, 40.0, 1800, now + timedelta(seconds=20))
        assert result is not None
        assert result[0] == "gas"
        assert result[2] > 300  # slope > 300 counts per 10s


class TestAlertCooldown:
    """Test alert cooldown mechanism."""
    
    def test_first_alert_allowed(self, engine):
        now = datetime.utcnow()
        allowed = engine.should_create_alert(
            "test-device",
            AlertTypeEnum.THRESHOLD_WARNING,
            "temperature",
            now
        )
        assert allowed is True
    
    def test_alert_cooldown(self, engine):
        now = datetime.utcnow()
        device_id = "test-device"
        
        # Record first alert
        engine.record_alert_time(
            device_id,
            AlertTypeEnum.THRESHOLD_WARNING,
            "temperature",
            now
        )
        
        # Check immediately - should be blocked
        allowed = engine.should_create_alert(
            device_id,
            AlertTypeEnum.THRESHOLD_WARNING,
            "temperature",
            now
        )
        assert allowed is False
        
        # Check after 20 seconds - still blocked
        allowed = engine.should_create_alert(
            device_id,
            AlertTypeEnum.THRESHOLD_WARNING,
            "temperature",
            now + timedelta(seconds=20)
        )
        assert allowed is False
        
        # Check after 31 seconds - should be allowed
        allowed = engine.should_create_alert(
            device_id,
            AlertTypeEnum.THRESHOLD_WARNING,
            "temperature",
            now + timedelta(seconds=31)
        )
        assert allowed is True
    
    def test_different_sensor_no_cooldown(self, engine):
        now = datetime.utcnow()
        device_id = "test-device"
        
        # Record alert for temperature
        engine.record_alert_time(
            device_id,
            AlertTypeEnum.THRESHOLD_WARNING,
            "temperature",
            now
        )
        
        # Alert for gas should still be allowed (different sensor)
        allowed = engine.should_create_alert(
            device_id,
            AlertTypeEnum.THRESHOLD_WARNING,
            "gas",
            now
        )
        assert allowed is True


class TestOfflineDetection:
    """Test device offline detection."""
    
    def test_no_reading_offline(self, engine):
        now = datetime.utcnow()
        offline = engine.check_offline("test-device", now)
        assert offline is True
    
    def test_recent_reading_online(self, engine):
        now = datetime.utcnow()
        device_id = "test-device"
        engine.update_last_reading_time(device_id, now)
        
        offline = engine.check_offline(device_id, now)
        assert offline is False
    
    def test_old_reading_offline(self, engine):
        now = datetime.utcnow()
        device_id = "test-device"
        engine.update_last_reading_time(device_id, now - timedelta(seconds=10))
        
        offline = engine.check_offline(device_id, now)
        assert offline is True


class TestStateTracking:
    """Test state tracking for transition detection."""
    
    def test_set_and_get_state(self, engine):
        device_id = "test-device"
        engine.set_last_state(device_id, StateEnum.WARNING)
        
        retrieved = engine.get_last_state(device_id)
        assert retrieved == StateEnum.WARNING
    
    def test_unknown_device_no_state(self, engine):
        retrieved = engine.get_last_state("unknown-device")
        assert retrieved is None
