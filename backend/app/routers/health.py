from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime
from pathlib import Path
from app.db import get_db
from app.models import Reading
from app.schemas import HealthResponse, StateEnum
from app.state_engine import state_engine
from app.config import settings
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

MODEL_PATH = Path(__file__).parent.parent.parent / "models" / "model.joblib"


@router.get("/api/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)):
    """Health check endpoint."""
    # Check database
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_ok = False

    # Check model — True only when model is successfully loaded in memory
    from app.predictor import predictor
    model_loaded = predictor.model_loaded

    # Get last reading
    latest = db.query(Reading).order_by(Reading.ts_utc.desc()).first()

    if latest:
        last_reading_age = (datetime.utcnow() - latest.ts_utc).total_seconds()
        device_online = not state_engine.check_offline(latest.device_id, datetime.utcnow())
        device_id = latest.device_id
    else:
        last_reading_age = None
        device_online = False
        device_id = None

    return HealthResponse(
        status="healthy" if db_ok else "unhealthy",
        database_ok=db_ok,
        model_loaded=model_loaded,
        last_reading_age_seconds=last_reading_age,
        device_online=device_online,
        device_id=device_id
    )
