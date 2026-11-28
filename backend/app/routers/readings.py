from fastapi import APIRouter, Depends, HTTPException, Header, status
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional
from app.db import get_db
from app.models import Reading, Alert
from app.schemas import ReadingCreate, ReadingResponse, LatestReadingResponse, StateEnum, AlertTypeEnum, SeverityEnum
from app.config import settings
from app.state_engine import state_engine
from app.ws import manager
from app.predictor import predictor
from app.hardware import hardware
from app.routers.control import execute_protection_action
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


def verify_api_key(x_api_key: Optional[str] = Header(None)):
    """Verify API key for device endpoints."""
    if x_api_key != settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key"
        )
    return x_api_key


@router.post("/api/readings", response_model=ReadingResponse, status_code=status.HTTP_201_CREATED)
async def create_reading(
    reading: ReadingCreate,
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db)
):
    """Receive a reading from ESP32 or simulator."""
    now = datetime.utcnow()
    
    # Compute server-side state
    temp_state, gas_state = state_engine.compute_sensor_state(
        temp_c=reading.temp_c if reading.temp_sensor_ok else None,
        gas_raw=reading.gas_raw,
        temp_sensor_ok=reading.temp_sensor_ok,
        last_state=state_engine.get_last_state(reading.device_id)
    )
    server_state = state_engine.compute_overall_state(temp_state, gas_state)
    
    # Store reading
    db_reading = Reading(
        device_id=reading.device_id,
        ts_utc=now,
        uptime_ms=reading.uptime_ms,
        temp_c=reading.temp_c if reading.temp_sensor_ok else None,
        gas_raw=reading.gas_raw,
        temp_sensor_ok=reading.temp_sensor_ok,
        device_state=reading.state,
        server_state=server_state,
        relay_open=reading.relay_open,
        buzzer_on=reading.buzzer_on
    )
    db.add(db_reading)
    db.commit()
    db.refresh(db_reading)
    
    # Update state engine tracking
    last_state = state_engine.get_last_state(reading.device_id)
    state_engine.set_last_state(reading.device_id, server_state)
    state_engine.update_last_reading_time(reading.device_id, now)
    
    # Check for state transition and create alert
    if last_state != server_state:
        alert = Alert(
            device_id=reading.device_id,
            ts_utc=now,
            type=AlertTypeEnum.STATE_CHANGE,
            severity=SeverityEnum.CRITICAL if server_state == StateEnum.CRITICAL else SeverityEnum.WARNING,
            sensor="system",
            message=f"System state changed from {last_state.value if last_state else 'None'} to {server_state.value}"
        )
        db.add(alert)
        db.commit()
        
        # Broadcast alert via WebSocket
        await manager.broadcast("alert", {
            "id": alert.id,
            "ts_utc": alert.ts_utc.isoformat(),
            "device_id": alert.device_id,
            "type": alert.type,
            "severity": alert.severity,
            "sensor": alert.sensor,
            "message": alert.message,
            "acknowledged": alert.acknowledged
        })
    
    # Check for state mismatch
    if reading.state != server_state:
        alert = Alert(
            device_id=reading.device_id,
            ts_utc=now,
            type=AlertTypeEnum.STATE_MISMATCH,
            severity=SeverityEnum.WARNING,
            sensor="system",
            message=f"Device reported {reading.state.value if hasattr(reading.state, 'value') else reading.state}, server computed {server_state.value}. Threshold drift possible."
        )
        db.add(alert)
        db.commit()
    
    # Check for sensor disconnect
    if not reading.temp_sensor_ok:
        if state_engine.should_create_alert(reading.device_id, AlertTypeEnum.SENSOR_DISCONNECTED, "temperature", now):
            alert = Alert(
                device_id=reading.device_id,
                ts_utc=now,
                type=AlertTypeEnum.SENSOR_DISCONNECTED,
                severity=SeverityEnum.CRITICAL,
                sensor="temperature",
                message="Temperature sensor disconnected or returned error value"
            )
            db.add(alert)
            db.commit()
            state_engine.record_alert_time(reading.device_id, AlertTypeEnum.SENSOR_DISCONNECTED, "temperature", now)
    
    # Check for rapid rise
    rapid_rise = state_engine.check_rapid_rise(reading.device_id, reading.temp_c, reading.gas_raw, now)
    if rapid_rise:
        sensor_type, value, slope = rapid_rise
        if state_engine.should_create_alert(reading.device_id, AlertTypeEnum.RAPID_RISE, sensor_type, now):
            alert = Alert(
                device_id=reading.device_id,
                ts_utc=now,
                type=AlertTypeEnum.RAPID_RISE,
                severity=SeverityEnum.WARNING,
                sensor=sensor_type,
                value=value,
                message=f"Rapid rise detected in {sensor_type}: {slope:.1f} per 10s"
            )
            db.add(alert)
            db.commit()
            state_engine.record_alert_time(reading.device_id, AlertTypeEnum.RAPID_RISE, sensor_type, now)
    
    # Check for threshold crossings
    if server_state == StateEnum.CRITICAL:
        # Determine which sensor caused critical
        if temp_state == StateEnum.CRITICAL and state_engine.should_create_alert(reading.device_id, AlertTypeEnum.THRESHOLD_CRITICAL, "temperature", now):
            alert = Alert(
                device_id=reading.device_id,
                ts_utc=now,
                type=AlertTypeEnum.THRESHOLD_CRITICAL,
                severity=SeverityEnum.CRITICAL,
                sensor="temperature",
                value=reading.temp_c,
                threshold=settings.temp_critical_c,
                message=f"Temperature {reading.temp_c}°C crossed CRITICAL limit {settings.temp_critical_c}°C. Relay opened by device."
            )
            db.add(alert)
            db.commit()
            state_engine.record_alert_time(reading.device_id, AlertTypeEnum.THRESHOLD_CRITICAL, "temperature", now)
        
        if gas_state == StateEnum.CRITICAL and state_engine.should_create_alert(reading.device_id, AlertTypeEnum.THRESHOLD_CRITICAL, "gas", now):
            alert = Alert(
                device_id=reading.device_id,
                ts_utc=now,
                type=AlertTypeEnum.THRESHOLD_CRITICAL,
                severity=SeverityEnum.CRITICAL,
                sensor="gas",
                value=reading.gas_raw,
                threshold=settings.gas_critical,
                message=f"Gas {reading.gas_raw} crossed CRITICAL limit {settings.gas_critical}. Relay opened by device."
            )
            db.add(alert)
            db.commit()
            state_engine.record_alert_time(reading.device_id, AlertTypeEnum.THRESHOLD_CRITICAL, "gas", now)
    
    # Run ML prediction on the window
    forecast = predictor.predict(reading.device_id, {
        "ts": now,
        "temp_c": reading.temp_c if reading.temp_sensor_ok else 25.0,
        "gas_raw": reading.gas_raw,
        "uptime_ms": reading.uptime_ms,
        "voltage": 3.8,
        "current": -1.5,
        "soc": 60.0
    })

    # Predictive Early Warning Alert (if risk exceeds threshold)
    if forecast.risk_probability and forecast.risk_probability >= settings.alert_probability_threshold:
        if state_engine.should_create_alert(reading.device_id, AlertTypeEnum.PREDICTED_CRITICAL, "ml_forecast", now):
            pred_alert = Alert(
                device_id=reading.device_id,
                ts_utc=now,
                type=AlertTypeEnum.PREDICTED_CRITICAL,
                severity=SeverityEnum.CRITICAL if forecast.risk_probability >= 0.85 else SeverityEnum.WARNING,
                sensor="ml_forecast",
                value=forecast.risk_probability,
                threshold=settings.alert_probability_threshold,
                message=f"ML Early Warning: High probability ({int(forecast.risk_probability * 100)}%) of reaching CRITICAL within {settings.prediction_horizon_seconds}s."
            )
            db.add(pred_alert)
            db.commit()
            state_engine.record_alert_time(reading.device_id, AlertTypeEnum.PREDICTED_CRITICAL, "ml_forecast", now)

            # Broadcast alert via WebSocket
            await manager.broadcast("alert", {
                "id": pred_alert.id,
                "ts_utc": pred_alert.ts_utc.isoformat(),
                "device_id": pred_alert.device_id,
                "type": pred_alert.type,
                "severity": pred_alert.severity,
                "sensor": pred_alert.sensor,
                "message": pred_alert.message,
                "acknowledged": pred_alert.acknowledged
            })

    # Auto-protection: if state is CRITICAL or risk_probability >= 0.9, automatically open relay
    if settings.auto_protection_enabled:
        if server_state == StateEnum.CRITICAL or (forecast.risk_probability and forecast.risk_probability >= 0.9):
            if not hardware.relay_open:
                try:
                    execute_protection_action("open_relay", source="auto", db=db)
                except Exception as e:
                    logger.error(f"Auto-protection action failed: {e}")

    # Broadcast reading and forecast via WebSocket
    await manager.broadcast("reading", {
        "id": db_reading.id,
        "device_id": db_reading.device_id,
        "ts_utc": db_reading.ts_utc.isoformat(),
        "temp_c": db_reading.temp_c,
        "gas_raw": db_reading.gas_raw,
        "temp_sensor_ok": db_reading.temp_sensor_ok,
        "state": server_state,
        "relay_open": hardware.relay_open or db_reading.relay_open,
        "buzzer_on": hardware.buzzer_sounding or db_reading.buzzer_on,
        "forecast": forecast.model_dump()
    })
    
    return db_reading


@router.get("/api/readings", response_model=list[ReadingResponse])
def get_readings(
    minutes: int = 10,
    limit: int = 2000,
    db: Session = Depends(get_db)
):
    """Get historical readings for charts."""
    cutoff = datetime.utcnow() - timedelta(minutes=minutes)
    readings = db.query(Reading).filter(
        Reading.ts_utc >= cutoff
    ).order_by(Reading.ts_utc.desc()).limit(limit).all()
    
    # Return in chronological order
    return list(reversed(readings))


@router.get("/api/readings/latest", response_model=LatestReadingResponse)
def get_latest_reading(db: Session = Depends(get_db)):
    """Get the latest reading with state and forecast."""
    latest = db.query(Reading).order_by(Reading.ts_utc.desc()).first()
    
    if latest:
        device_online = not state_engine.check_offline(latest.device_id, datetime.utcnow())
        forecast_resp = predictor.get_latest_prediction(latest.device_id)
        forecast_dict = forecast_resp.model_dump() if forecast_resp else None
        return LatestReadingResponse(
            reading=latest,
            state=latest.server_state,
            forecast=forecast_dict,
            device_online=device_online
        )
    
    return LatestReadingResponse(
        reading=None,
        state=StateEnum.NORMAL,
        forecast=None,
        device_online=False
    )
