from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    api_key: str = "dev_key"
    database_url: str = "sqlite:///./ev_monitor.db"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"
    offline_timeout_seconds: int = 5
    prediction_horizon_seconds: int = 60
    alert_probability_threshold: float = 0.7
    
    # Thresholds (editable via settings API)
    temp_warning_c: float = 60.0
    temp_critical_c: float = 80.0
    gas_warning: int = 3500
    gas_critical: int = 3900
    
    # Hysteresis values
    temp_hysteresis_c: float = 2.0
    gas_hysteresis: int = 50
    
    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",")]
    
    class Config:
        env_file = ".env"


settings = Settings()
