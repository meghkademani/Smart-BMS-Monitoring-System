from fastapi import APIRouter
from app.predictor import predictor
from app.schemas import ForecastResponse, ModelInfoResponse

router = APIRouter()


@router.get("/api/predictions/latest", response_model=ForecastResponse)
def get_latest_prediction():
    """Get the latest forecast (placeholder for Phase 5)."""
    return predictor.predict("device", [])


@router.get("/api/model/info", response_model=ModelInfoResponse)
def get_model_info():
    """Get model information (placeholder for Phase 5)."""
    info = predictor.get_model_info()
    return ModelInfoResponse(**info)
