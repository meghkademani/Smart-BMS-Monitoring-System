from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import Setting
from app.schemas import SettingsResponse, SettingsUpdate
from app.config import settings
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/settings", response_model=SettingsResponse)
def get_settings(db: Session = Depends(get_db)):
    """Get current settings (thresholds, hysteresis, etc.)."""
    # Check if settings exist in DB, otherwise use defaults from config
    db_settings = {s.key: s.value for s in db.query(Setting).all()}
    
    return SettingsResponse(
        temp_warning_c=float(db_settings.get("temp_warning_c", settings.temp_warning_c)),
        temp_critical_c=float(db_settings.get("temp_critical_c", settings.temp_critical_c)),
        gas_warning=int(db_settings.get("gas_warning", settings.gas_warning)),
        gas_critical=int(db_settings.get("gas_critical", settings.gas_critical)),
        temp_hysteresis_c=float(db_settings.get("temp_hysteresis_c", settings.temp_hysteresis_c)),
        gas_hysteresis=int(db_settings.get("gas_hysteresis", settings.gas_hysteresis)),
        offline_timeout_seconds=int(db_settings.get("offline_timeout_seconds", settings.offline_timeout_seconds)),
        prediction_horizon_seconds=int(db_settings.get("prediction_horizon_seconds", settings.prediction_horizon_seconds)),
        alert_probability_threshold=float(db_settings.get("alert_probability_threshold", settings.alert_probability_threshold))
    )


@router.put("/api/settings", response_model=SettingsResponse)
def update_settings(settings_update: SettingsUpdate, db: Session = Depends(get_db)):
    """Update settings."""
    # Validate that warning < critical
    current = get_settings(db)
    
    if settings_update.temp_warning_c is not None and settings_update.temp_critical_c is not None:
        if settings_update.temp_warning_c >= settings_update.temp_critical_c:
            raise ValueError("temp_warning_c must be less than temp_critical_c")
    
    if settings_update.gas_warning is not None and settings_update.gas_critical is not None:
        if settings_update.gas_warning >= settings_update.gas_critical:
            raise ValueError("gas_warning must be less than gas_critical")
    
    # Update settings in DB
    updates = settings_update.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setting = db.query(Setting).filter(Setting.key == key).first()
        if setting:
            setting.value = str(value)
        else:
            setting = Setting(key=key, value=str(value))
            db.add(setting)
    
    db.commit()
    
    return get_settings(db)
