from pydantic_settings import BaseSettings
from pydantic import ConfigDict
from typing import List


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env")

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

    # Hardware & Safety Controls
    hardware_mode: str = "simulated"
    auto_protection_enabled: bool = True

    # Simulator Gradual Recovery Settings (decay alpha per second: 0.01 - 0.20)
    sim_recovery_speed_passive: float = 0.055   # Passive cooldown (relay open only, ~45-60s)
    sim_recovery_speed_cooling: float = 0.09    # Active cooling cooldown (~30-45s)
    sim_recovery_speed_gas: float = 0.038       # Passive gas decay (~50-60s)
    sim_recovery_speed_gas_fan: float = 0.065   # Active ventilation gas decay (~35-45s)
    sim_recovery_target_temp_c: float = 30.0    # Target baseline temperature (°C)
    sim_recovery_target_gas_raw: int = 2000     # Target baseline gas (ADC)


    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",")]


settings = Settings()
