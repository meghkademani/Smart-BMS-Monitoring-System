from sqlalchemy import Column, Integer, Float, String, Boolean, DateTime, Index
from sqlalchemy.sql import func
from app.db import Base


class Reading(Base):
    __tablename__ = "readings"
    
    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(50), index=True)
    ts_utc = Column(DateTime(timezone=True), server_default=func.utcnow(), index=True)
    uptime_ms = Column(Integer)
    temp_c = Column(Float, nullable=True)
    gas_raw = Column(Integer)
    temp_sensor_ok = Column(Boolean, default=True)
    device_state = Column(String(20))  # NORMAL, WARNING, CRITICAL
    server_state = Column(String(20))  # Recomputed by backend
    relay_open = Column(Boolean, default=False)
    buzzer_on = Column(Boolean, default=False)


class Alert(Base):
    __tablename__ = "alerts"
    
    id = Column(Integer, primary_key=True, index=True)
    ts_utc = Column(DateTime(timezone=True), server_default=func.utcnow(), index=True)
    device_id = Column(String(50), index=True)
    type = Column(String(50))  # STATE_CHANGE, THRESHOLD_WARNING, THRESHOLD_CRITICAL, etc.
    severity = Column(String(20))  # INFO, WARNING, CRITICAL
    sensor = Column(String(50), nullable=True)  # temperature, gas, system
    value = Column(Float, nullable=True)
    threshold = Column(Float, nullable=True)
    message = Column(String(500))
    acknowledged = Column(Boolean, default=False)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)


class Setting(Base):
    __tablename__ = "settings"
    
    key = Column(String(100), primary_key=True)
    value = Column(String(500))


class ControlLog(Base):
    __tablename__ = "control_logs"

    id = Column(Integer, primary_key=True, index=True)
    ts_utc = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    action = Column(String(50), nullable=False, index=True)
    source = Column(String(20), nullable=False)  # "manual" or "auto"
    result = Column(String(200), nullable=False)
    temp_c = Column(Float, nullable=True)
    gas_raw = Column(Integer, nullable=True)
    state = Column(String(20), nullable=True)
