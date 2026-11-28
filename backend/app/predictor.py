"""
ML Predictor module for EV Battery Fire Early-Warning System.
Performs continuous horizon forecasting and risk assessment on sliding window data.
"""

import logging
import json
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, Dict, List, Any
import numpy as np

from app.schemas import ForecastResponse

logger = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent
MODEL_PATH = ROOT / "models" / "model.joblib"
META_PATH = ROOT / "models" / "model_meta.json"


class Predictor:
    """ML predictor for forecasting and risk assessment."""

    def __init__(self):
        self.model = None
        self.model_loaded = False
        self.metadata = {}
        self._device_windows: Dict[str, List[Dict[str, Any]]] = {}
        self._last_predictions: Dict[str, ForecastResponse] = {}
        self.load_model()

    def load_model(self):
        """Load trained scikit-learn model from disk."""
        if not MODEL_PATH.exists():
            logger.warning(f"Predictor model not found at {MODEL_PATH}")
            self.model_loaded = False
            return

        try:
            import joblib
            self.model = joblib.load(MODEL_PATH)
            self.model_loaded = True
            logger.info(f"Loaded ML model successfully from {MODEL_PATH}")

            if META_PATH.exists():
                try:
                    self.metadata = json.loads(META_PATH.read_text())
                except Exception as e:
                    logger.warning(f"Failed to read model metadata: {e}")
        except Exception as e:
            logger.error(f"Failed to load ML model: {e}")
            self.model = None
            self.model_loaded = False

    def add_reading(self, device_id: str, reading: Dict[str, Any]):
        """Record reading to device's sliding window."""
        if device_id not in self._device_windows:
            self._device_windows[device_id] = []

        window = self._device_windows[device_id]
        window.append({
            "t": reading.get("ts", datetime.now(timezone.utc)),
            "temp_c": reading.get("temp_c", 30.0),
            "gas_raw": reading.get("gas_raw", 2000),
            "voltage": reading.get("voltage", 3.8),
            "current": reading.get("current", -1.5),
            "soc": reading.get("soc", 60.0),
            "uptime_ms": reading.get("uptime_ms", 0),
        })

        # Keep last 30 readings
        if len(window) > 30:
            self._device_windows[device_id] = window[-30:]

    def predict(self, device_id: str, current_reading: Optional[Dict[str, Any]] = None) -> ForecastResponse:
        """Run continuous prediction on the sliding window for device_id."""
        if current_reading:
            self.add_reading(device_id, current_reading)

        if not self.model_loaded or self.model is None:
            return ForecastResponse(
                status="model_not_loaded",
                temp_forecast=None,
                gas_forecast=None,
                risk_probability=0.0,
                predicted_state="NORMAL",
                time_to_critical_s=None,
                confidence="LOW",
                top_factors=[]
            )

        window = self._device_windows.get(device_id, [])
        if not window:
            return ForecastResponse(
                status="warming_up",
                temp_forecast=None,
                gas_forecast=None,
                risk_probability=0.0,
                predicted_state="NORMAL",
                time_to_critical_s=None,
                confidence="LOW",
                top_factors=[]
            )

        latest = window[-1]
        temp_c = float(latest["temp_c"] if latest["temp_c"] is not None else 25.0)
        gas_raw = int(latest["gas_raw"])
        voltage = float(latest.get("voltage", 3.8))
        current = float(latest.get("current", -1.5))
        soc = float(latest.get("soc", 60.0))

        # Calculate rates of change over ~10 seconds
        temp_rate = 0.0
        gas_rate = 0.0
        if len(window) >= 2:
            oldest = window[0]
            dt_s = max(1.0, (len(window) - 1) * 1.0)
            if dt_s > 0:
                temp_rate = ((temp_c - float(oldest["temp_c"] or temp_c)) / dt_s) * 10.0
                gas_rate = ((gas_raw - int(oldest["gas_raw"] or gas_raw)) / dt_s) * 10.0

        # Model feature order: ["temp_c", "gas_raw", "voltage", "current", "soc", "temp_rate", "gas_rate"]
        features = np.array([[
            temp_c,
            gas_raw,
            voltage,
            current,
            soc,
            np.clip(temp_rate, -50.0, 50.0),
            np.clip(gas_rate, -500.0, 500.0)
        ]])

        try:
            proba = self.model.predict_proba(features)
            # Probability of target=1 (Critical within 60s)
            classes = list(self.model.classes_)
            if 1 in classes:
                crit_idx = classes.index(1)
                risk_probability = float(proba[0][crit_idx])
            else:
                risk_probability = 0.0
        except Exception as e:
            logger.error(f"Inference error: {e}")
            risk_probability = 0.0

        # Extrapolate sensor trajectories [+10s, +30s, +60s]
        temp_forecast = [
            round(temp_c + (temp_rate * 1.0), 1),
            round(temp_c + (temp_rate * 3.0), 1),
            round(temp_c + (temp_rate * 6.0), 1)
        ]
        gas_forecast = [
            round(gas_raw + (gas_rate * 1.0), 1),
            round(gas_raw + (gas_rate * 3.0), 1),
            round(gas_raw + (gas_rate * 6.0), 1)
        ]

        # Estimated time to critical (80°C threshold)
        time_to_critical_s = None
        if temp_c >= 80.0 or gas_raw >= 3900:
            time_to_critical_s = 0.0
        elif temp_rate > 0.3:
            deg_needed = 80.0 - temp_c
            rate_per_sec = temp_rate / 10.0
            est_s = deg_needed / rate_per_sec
            if 0 < est_s <= 180:
                time_to_critical_s = round(est_s, 1)

        # Top contributing factors
        top_factors = []
        if temp_c >= 60.0:
            top_factors.append(f"Elevated Temperature ({temp_c:.1f}°C)")
        if temp_rate > 2.0:
            top_factors.append(f"Rapid Temperature Rise (+{temp_rate:.1f}°C/10s)")
        if gas_raw >= 3500:
            top_factors.append(f"High Gas Concentration ({gas_raw} ADC)")
        if gas_rate > 150.0:
            top_factors.append(f"Rapid Gas Increase (+{gas_rate:.0f}/10s)")
        if risk_probability >= 0.7 and not top_factors:
            top_factors.append("Multi-parameter thermal pattern matching")

        # Predicted State
        if risk_probability >= 0.7 or temp_c >= 80.0 or gas_raw >= 3900:
            predicted_state = "CRITICAL"
        elif risk_probability >= 0.35 or temp_c >= 60.0 or gas_raw >= 3500:
            predicted_state = "WARNING"
        else:
            predicted_state = "NORMAL"

        confidence = "HIGH" if len(window) >= 8 else "MEDIUM"

        resp = ForecastResponse(
            status="ok",
            temp_forecast=temp_forecast,
            gas_forecast=gas_forecast,
            risk_probability=round(risk_probability, 3),
            predicted_state=predicted_state,
            time_to_critical_s=time_to_critical_s,
            confidence=confidence,
            top_factors=top_factors
        )

        self._last_predictions[device_id] = resp
        return resp

    def get_latest_prediction(self, device_id: str = "SIM_ESP32") -> ForecastResponse:
        """Get the latest computed prediction for a device."""
        if device_id in self._last_predictions:
            return self._last_predictions[device_id]
        if self._last_predictions:
            # Return any active prediction
            return next(iter(self._last_predictions.values()))
        return self.predict(device_id)

    def get_model_info(self) -> Dict[str, Any]:
        """Get model information."""
        return {
            "model_name": self.metadata.get("model_name", "RandomForest-Horizon60s" if self.model_loaded else "Not loaded"),
            "trained_on": self.metadata.get("trained_on", "NASA Battery B0005"),
            "training_date": self.metadata.get("training_date"),
            "metrics": self.metadata.get("metrics"),
            "real_data_rows": self.metadata.get("real_data_rows", 0),
            "synthetic_data_rows": 0,
        }


# Global predictor instance
predictor = Predictor()
