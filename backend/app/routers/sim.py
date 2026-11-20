from fastapi import APIRouter, HTTPException
from app.schemas import ScenarioRequest
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

# Global simulator scenario state
current_scenario = "normal"


@router.post("/api/sim/scenario")
def set_scenario(request: ScenarioRequest):
    """Set the simulator scenario (for demo mode)."""
    global current_scenario
    
    valid_scenarios = ["normal", "overheat", "gas_leak", "thermal_runaway", "sensor_disconnect"]
    if request.scenario not in valid_scenarios:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid scenario. Must be one of: {', '.join(valid_scenarios)}"
        )
    
    current_scenario = request.scenario
    logger.info(f"Simulator scenario set to: {current_scenario}")
    
    return {"status": "ok", "scenario": current_scenario}


@router.get("/api/sim/scenario")
def get_scenario():
    """Get the current simulator scenario."""
    return {"scenario": current_scenario}
