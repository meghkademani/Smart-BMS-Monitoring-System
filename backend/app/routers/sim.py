from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from app.schemas import ScenarioRequest
from app.db import get_db
from app.models import Setting
from app.hardware import hardware
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

# Global simulator scenario state
current_scenario = "normal"


@router.post("/api/sim/scenario")
def set_scenario(request: ScenarioRequest, db: Session = Depends(get_db)):
    """Set the simulator scenario and reset protective overrides to allow scenario execution."""
    global current_scenario
    
    valid_scenarios = ["normal", "overheat", "gas_leak", "thermal_runaway", "sensor_disconnect"]
    if request.scenario not in valid_scenarios:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid scenario. Must be one of: {', '.join(valid_scenarios)}"
        )
    
    current_scenario = request.scenario

    # When user selects a scenario, reset protective actuators so the scenario takes control
    if request.scenario in ["normal", "overheat", "gas_leak", "thermal_runaway"]:
        hardware.reset_all()

    try:
        s = db.query(Setting).filter(Setting.key == "simulator_scenario").first()
        if not s:
            s = Setting(key="simulator_scenario", value=request.scenario)
            db.add(s)
        else:
            s.value = request.scenario
        db.commit()
    except Exception as e:
        logger.warning(f"Failed to persist scenario to DB: {e}")

    logger.info(f"Simulator scenario set to: {current_scenario}")
    
    return {"status": "ok", "scenario": current_scenario}


@router.get("/api/sim/scenario")
def get_scenario():
    """Get the current simulator scenario."""
    return {"scenario": current_scenario}
