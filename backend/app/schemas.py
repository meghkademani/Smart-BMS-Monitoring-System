from pydantic import BaseModel, Field, field_validator, ConfigDict
from typing import Optional, List
from datetime import datetime
from enum import Enum


class StateEnum(str, Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertTypeEnum(str, Enum):
    STATE_CHANGE = "STATE_CHANGE"
    THRESHOLD_WARNING = "THRESHOLD_WARNING"
    THRESHOLD_CRITICAL = "THRESHOLD_CRITICAL"
    PREDICTED_CRITICAL = "PREDICTED_CRITICAL"
    RAPID_RISE = "RAPID_RISE"
    SENSOR_DISCONNECTED = "SENSOR_DISCONNECTED"
    DEVICE_OFFLINE = "DEVICE_OFFLINE"
    STATE_MISMATCH = "STATE_MISMATCH"
    RELAY_OPENED = "RELAY_OPENED"


class SeverityEnum(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


# Input schemas
class ReadingCreate(BaseModel):
    device_id: str = Field(..., max_length=50)
    uptime_ms: int
    temp_c: float
    gas_raw: int = Field(..., ge=0, le=4095)
    temp_sensor_ok: bool = True
    state: StateEnum
    relay_open: bool = False
    buzzer_on: bool = False

    @field_validator('temp_c')
    @classmethod
    def validate_temp(cls, v):
        if not -40 <= v <= 125:
            raise ValueError('Temperature must be between -40 and 125 °C')
        return v


class ScenarioRequest(BaseModel):
    scenario: str = Field(..., description="normal, overheat, gas_leak, thermal_runaway, sensor_disconnect")


class SettingsUpdate(BaseModel):
    temp_warning_c: Optional[float] = None
    temp_critical_c: Optional[float] = None
    gas_warning: Optional[int] = None
    gas_critical: Optional[int] = None
    temp_hysteresis_c: Optional[float] = None
    gas_hysteresis: Optional[int] = None
    offline_timeout_seconds: Optional[int] = None
    prediction_horizon_seconds: Optional[int] = None
    alert_probability_threshold: Optional[float] = None

    @field_validator('temp_warning_c', 'temp_critical_c')
    @classmethod
    def validate_temp_thresholds(cls, v):
        if v is not None and (v < -40 or v > 125):
            raise ValueError('Temperature thresholds must be between -40 and 125 °C')
        return v

    @field_validator('gas_warning', 'gas_critical')
    @classmethod
    def validate_gas_thresholds(cls, v):
        if v is not None and (v < 0 or v > 4095):
            raise ValueError('Gas thresholds must be between 0 and 4095')
        return v


# Output schemas
class ReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    ts_utc: datetime
    uptime_ms: int
    temp_c: Optional[float]
    gas_raw: int
    temp_sensor_ok: bool
    device_state: StateEnum
    server_state: StateEnum
    relay_open: bool
    buzzer_on: bool


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ts_utc: datetime
    device_id: str
    type: AlertTypeEnum
    severity: SeverityEnum
    sensor: Optional[str]
    value: Optional[float]
    threshold: Optional[float]
    message: str
    acknowledged: bool
    acknowledged_at: Optional[datetime]


class SettingsResponse(BaseModel):
    temp_warning_c: float
    temp_critical_c: float
    gas_warning: int
    gas_critical: int
    temp_hysteresis_c: float
    gas_hysteresis: int
    offline_timeout_seconds: int
    prediction_horizon_seconds: int
    alert_probability_threshold: float


class HealthResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    status: str
    database_ok: bool
    model_loaded: bool
    last_reading_age_seconds: Optional[float]
    device_online: bool
    device_id: Optional[str]


class LatestReadingResponse(BaseModel):
    reading: Optional[ReadingResponse]
    state: StateEnum
    forecast: Optional[dict]
    device_online: bool


class ForecastResponse(BaseModel):
    status: str  # "ok", "warming_up", "model_not_loaded"
    temp_forecast: Optional[List[float]] = None  # [+10s, +30s, +60s]
    gas_forecast: Optional[List[float]] = None
    risk_probability: Optional[float] = None
    predicted_state: Optional[str] = None
    time_to_critical_s: Optional[float] = None
    confidence: Optional[str] = None
    top_factors: Optional[List[str]] = None


class ModelInfoResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_name: str
    trained_on: str
    training_date: Optional[str]
    metrics: Optional[dict]
    real_data_rows: int = 0
    synthetic_data_rows: int = 0


# Protection & Hardware Control schemas
class ControlActionRequest(BaseModel):
    percent: Optional[int] = Field(50, ge=0, le=100)


class ControlLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ts_utc: datetime
    action: str
    source: str
    result: str
    temp_c: Optional[float] = None
    gas_raw: Optional[int] = None
    state: Optional[str] = None


class HardwareStatusResponse(BaseModel):
    relay_open: bool
    charging_cut: bool
    load_reduction_pct: int
    cooling_enabled: bool
    buzzer_sounding: bool
    emergency_stopped: bool
    mode: str = "simulated"


# AI Safety Agent Advice schemas
class RecommendedAction(BaseModel):
    id: str
    action: str
    label: str
    reason: str
    dangerous: bool = False


class AgentAdviceResponse(BaseModel):
    situation: str
    likely_cause: str
    severity: str
    recommended_actions: List[RecommendedAction]
    confidence: str
    risk_probability: Optional[float] = None
    time_to_critical_s: Optional[float] = None


# WebSocket message types
class WSMessage(BaseModel):
    type: str  # "reading", "alert", "forecast", "device_status"
    payload: dict
