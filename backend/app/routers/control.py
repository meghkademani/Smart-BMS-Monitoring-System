"""
Hardware & Safety Control Router.

Provides endpoints to trigger protective interventions, inspect hardware status,
and review execution audit logs.
"""

from fastapi import APIRouter, Depends, HTTPException, Header, status
from sqlalchemy.orm import Session
from datetime import datetime
from typing import List, Optional
import logging

from app.db import get_db
from app.config import settings
from app.models import ControlLog, Reading
from app.schemas import (
    ControlActionRequest,
    ControlLogResponse,
    HardwareStatusResponse,
    StateEnum,
)
from app.hardware import hardware

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/control", tags=["control"])


def verify_api_key(x_api_key: Optional[str] = Header(None)):
    """Verify API key for device/control endpoints."""
    if x_api_key != settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key"
        )
    return x_api_key


def execute_protection_action(
    action: str,
    source: str = "manual",
    percent: int = 50,
    db: Optional[Session] = None
) -> dict:
    """
    Core executor for hardware protective actions.
    Can be invoked manually via REST endpoint or automatically via auto-protection.
    """
    # Query latest reading for logging telemetry context
    latest = None
    if db:
        latest = db.query(Reading).order_by(Reading.ts_utc.desc()).first()

    temp_c = latest.temp_c if latest else None
    gas_raw = latest.gas_raw if latest else None
    current_state = latest.server_state if latest else "NORMAL"

    # Safety check: Cannot close relay while battery is in CRITICAL state!
    if action == "close_relay" and current_state == StateEnum.CRITICAL:
        msg = "Refused: Cannot close relay / restore power while system is in CRITICAL state."
        logger.warning(f"[CONTROL] {msg}")
        if db:
            log = ControlLog(
                ts_utc=datetime.utcnow(),
                action=action,
                source=source,
                result="Refused (System in CRITICAL)",
                temp_c=temp_c,
                gas_raw=gas_raw,
                state=str(current_state),
            )
            db.add(log)
            db.commit()
        raise HTTPException(status_code=400, detail=msg)

    # Route action to hardware abstraction driver
    success = False
    result_text = "Executed successfully"

    if action == "open_relay":
        success = hardware.open_relay()
    elif action == "close_relay":
        success = hardware.close_relay()
    elif action == "cut_charging":
        success = hardware.cut_charging()
    elif action == "reduce_load":
        success = hardware.reduce_load(percent)
        result_text = f"Load reduced by {percent}%"
    elif action == "enable_cooling":
        success = hardware.enable_cooling()
    elif action == "sound_buzzer":
        success = hardware.sound_buzzer()
    elif action == "emergency_shutdown":
        success = hardware.emergency_shutdown()
        result_text = "EMERGENCY SHUTDOWN executed: Relay opened, charging cut, load zeroed, cooling enabled, buzzer activated."
    else:
        raise HTTPException(status_code=400, detail=f"Unknown control action: {action}")

    # Record to DB audit log
    if db:
        log = ControlLog(
            ts_utc=datetime.utcnow(),
            action=action,
            source=source,
            result=result_text if success else "Failed",
            temp_c=temp_c,
            gas_raw=gas_raw,
            state=str(current_state),
        )
        db.add(log)
        db.commit()

    return {
        "status": "ok" if success else "failed",
        "action": action,
        "source": source,
        "result": result_text,
        "hardware_status": hardware.get_status()
    }


@router.post("/{action}")
def trigger_control(
    action: str,
    payload: Optional[ControlActionRequest] = None,
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db)
):
    """Trigger a protective hardware action."""
    pct = payload.percent if payload else 50
    return execute_protection_action(action=action, source="manual", percent=pct, db=db)


@router.get("/status", response_model=HardwareStatusResponse)
def get_hardware_status():
    """Get current physical/simulated hardware actuator states."""
    return hardware.get_status()


@router.get("/log", response_model=List[ControlLogResponse])
def get_control_log(limit: int = 50, db: Session = Depends(get_db)):
    """Get recent control action audit logs."""
    logs = db.query(ControlLog).order_by(ControlLog.ts_utc.desc()).limit(limit).all()
    return logs
