from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Dict, Any

from app.db import get_db
from app.models import Reading, Alert
from app.predictor import predictor
from app.agent import safety_agent
from app.hardware import hardware
from app.schemas import ForecastResponse, ModelInfoResponse, AgentAdviceResponse

router = APIRouter()


@router.get("/api/predictions/latest", response_model=ForecastResponse)
def get_latest_prediction(db: Session = Depends(get_db)):
    """Get the latest ML forecast."""
    latest = db.query(Reading).order_by(Reading.ts_utc.desc()).first()
    device_id = latest.device_id if latest else "SIM_ESP32"
    return predictor.get_latest_prediction(device_id)


@router.get("/api/model/info", response_model=ModelInfoResponse)
def get_model_info():
    """Get model information and training metrics."""
    info = predictor.get_model_info()
    return ModelInfoResponse(**info)


@router.get("/api/agent/advice", response_model=AgentAdviceResponse)
def get_agent_advice(db: Session = Depends(get_db)):
    """
    Get plain-English situation evaluation, likely cause diagnosis,
    and prioritized recommended actions from the local AI Safety Agent.
    """
    latest = db.query(Reading).order_by(Reading.ts_utc.desc()).first()
    latest_dict = {
        "temp_c": latest.temp_c,
        "gas_raw": latest.gas_raw,
        "temp_sensor_ok": latest.temp_sensor_ok,
        "device_state": latest.device_state,
        "server_state": latest.server_state,
        "relay_open": latest.relay_open,
        "buzzer_on": latest.buzzer_on,
    } if latest else {}

    server_state = latest.server_state if latest else "NORMAL"
    device_id = latest.device_id if latest else "SIM_ESP32"

    forecast_resp = predictor.get_latest_prediction(device_id)
    forecast_dict = forecast_resp.model_dump()

    recent_alerts = db.query(Alert).order_by(Alert.ts_utc.desc()).limit(10).all()
    alerts_list = [
        {"type": a.type, "severity": a.severity, "sensor": a.sensor, "message": a.message}
        for a in recent_alerts
    ]

    hw_status = hardware.get_status()

    advice = safety_agent.evaluate(
        latest_reading=latest_dict,
        server_state=server_state,
        forecast=forecast_dict,
        recent_alerts=alerts_list,
        hardware_status=hw_status
    )
    return advice
