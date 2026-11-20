"""
ML Predictor module - placeholder for Phase 5.
For now, returns "model_not_loaded" status.
"""
from typing import Optional, Dict, List
from app.schemas import ForecastResponse


class Predictor:
    """ML predictor for forecasting and risk assessment."""
    
    def __init__(self):
        self.model_loaded = False
    
    def predict(self, device_id: str, readings_window: List[Dict]) -> ForecastResponse:
        """Run prediction on a window of readings."""
        if not self.model_loaded:
            return ForecastResponse(
                status="model_not_loaded",
                temp_forecast=None,
                gas_forecast=None,
                risk_probability=None,
                time_to_critical_s=None,
                confidence=None
            )
        
        # ML implementation will be added in Phase 5
        return ForecastResponse(
            status="warming_up",
            temp_forecast=None,
            gas_forecast=None,
            risk_probability=None,
            time_to_critical_s=None,
            confidence=None
        )
    
    def get_model_info(self) -> Dict:
        """Get model information."""
        return {
            "model_name": "Not trained yet",
            "trained_on": "N/A",
            "training_date": None,
            "metrics": None,
            "real_data_rows": 0,
            "synthetic_data_rows": 0
        }


# Global predictor instance
predictor = Predictor()
