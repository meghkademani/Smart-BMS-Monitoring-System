"""
AI Safety Agent for EV Battery Monitoring System.

Provides deterministic, local reasoning and decision-making on battery telemetry,
ML predictions, and alert history.
Structured to allow swapping in an LLM reasoning engine in the future.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime


class AISafetyAgent:
    """Local, deterministic safety advisor and decision engine."""

    def evaluate(
        self,
        latest_reading: Optional[Dict[str, Any]],
        server_state: str,
        forecast: Optional[Dict[str, Any]],
        recent_alerts: List[Dict[str, Any]],
        hardware_status: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Analyze current pack situation and generate safety recommendations.
        Always returns actionable recommendations when state is CRITICAL or risk >= 0.7.
        """
        temp_c = float(latest_reading.get("temp_c", 25.0) if latest_reading and latest_reading.get("temp_c") is not None else 25.0)
        gas_raw = int(latest_reading.get("gas_raw", 2000) if latest_reading and latest_reading.get("gas_raw") is not None else 2000)
        sensor_ok = bool(latest_reading.get("temp_sensor_ok", True) if latest_reading else True)
        
        # Hardware actuator states
        relay_open = bool(hardware_status.get("relay_open", False) or (latest_reading.get("relay_open", False) if latest_reading else False))
        cooling_on = bool(hardware_status.get("cooling_enabled", False))
        charging_cut = bool(hardware_status.get("charging_cut", False))
        load_reduced = int(hardware_status.get("load_reduction_pct", 0))
        buzzer_sounding = bool(hardware_status.get("buzzer_sounding", False) or (latest_reading.get("buzzer_on", False) if latest_reading else False))
        emergency_stopped = bool(hardware_status.get("emergency_stopped", False))

        risk_prob = float(forecast.get("risk_probability", 0.0) if forecast else 0.0)
        time_to_crit = forecast.get("time_to_critical_s") if forecast else None

        # Normalize server state string
        raw_state = str(server_state.value if hasattr(server_state, "value") else server_state).upper()
        if "CRITICAL" in raw_state:
            state_str = "CRITICAL"
        elif "WARNING" in raw_state:
            state_str = "WARNING"
        else:
            state_str = "NORMAL"

        # Check for rapid rise alerts in last 60 seconds
        has_rapid_temp_rise = any(
            a.get("type") == "RAPID_RISE" and a.get("sensor") == "temperature"
            for a in recent_alerts[-5:]
        )
        has_rapid_gas_rise = any(
            a.get("type") == "RAPID_RISE" and a.get("sensor") == "gas"
            for a in recent_alerts[-5:]
        )

        # Determine severity: MUST strictly match state engine
        # CRITICAL state or sensor failure or extreme ML risk (>=0.85) is always CRITICAL
        if state_str == "CRITICAL" or not sensor_ok or temp_c >= 80.0 or gas_raw >= 3900:
            severity = "CRITICAL"
        elif risk_prob >= 0.85:
            severity = "CRITICAL"
        elif state_str == "WARNING" or risk_prob >= 0.7 or temp_c >= 60.0 or gas_raw >= 3500:
            severity = "WARNING"
        else:
            severity = "NORMAL"

        actions: List[Dict[str, Any]] = []

        # =========================================================================
        # CASE 1: Sensor Fault / Disconnection
        # =========================================================================
        if not sensor_ok:
            situation = "CRITICAL: Temperature sensor disconnected or invalid readings."
            likely_cause = "Damaged thermistor wiring, loose connector, or ADC communication failure."
            confidence = "HIGH"
            severity = "CRITICAL"

            if not relay_open:
                actions.append({
                    "id": "open_relay",
                    "action": "open_relay",
                    "label": "Open Relay (Isolate Pack)",
                    "reason": "Blind operation without thermal feedback is hazardous. Isolate battery.",
                    "dangerous": True
                })
            else:
                actions.append({
                    "id": "relay_already_open",
                    "action": "none",
                    "label": "Relay already open - power cut",
                    "reason": "Battery is isolated. Maintain safe idle status and inspect sensor wiring.",
                    "dangerous": False
                })
            actions.append({
                "id": "sound_buzzer",
                "action": "sound_buzzer",
                "label": "Sound Buzzer",
                "reason": "Alert service technician of sensor failure.",
                "dangerous": False
            })

        # =========================================================================
        # CASE 2: CRITICAL State or Extreme Risk (risk >= 0.9 or temp >= 80 or gas >= 3900)
        # =========================================================================
        elif severity == "CRITICAL" or state_str == "CRITICAL" or risk_prob >= 0.9 or temp_c >= 80.0 or gas_raw >= 3900:
            severity = "CRITICAL"
            situation = "CRITICAL: Thermal runaway emergency or extreme sensor excursion active."
            likely_cause = (
                "Internal dendrite short-circuit, catastrophic separator failure, or extreme gas venting."
                if (temp_c >= 80.0 and gas_raw >= 3900)
                else ("Extreme cell overheating (>80°C)" if temp_c >= 80.0 else "Severe volatile electrolyte vapor venting (>3900 ADC)")
            )
            confidence = "HIGH"

            # Priority 1: Emergency shutdown / open relay
            if not emergency_stopped:
                actions.append({
                    "id": "emergency_shutdown",
                    "action": "emergency_shutdown",
                    "label": "Emergency Shutdown",
                    "reason": "Execute complete isolation: open contactor, kill charging, derate load 100%, and run max cooling.",
                    "dangerous": True
                })

            if not relay_open:
                actions.append({
                    "id": "open_relay",
                    "action": "open_relay",
                    "label": "Open Relay (Cut Power)",
                    "reason": "De-energize circuit to stop resistive heat generation and prevent fire propagation.",
                    "dangerous": True
                })
            else:
                # If relay already open, show power cut status and recommend monitoring + cooling
                actions.append({
                    "id": "relay_already_open",
                    "action": "none",
                    "label": "Relay already open - power cut",
                    "reason": "Main contactor opened. Maintain continuous thermal monitoring and active cooling.",
                    "dangerous": False
                })

            # Temperature high or rising -> stop charging, reduce load, start cooling
            if not cooling_on:
                actions.append({
                    "id": "enable_cooling",
                    "action": "enable_cooling",
                    "label": "Start Cooling",
                    "reason": "Dissipate pack heat to protect adjacent healthy cells.",
                    "dangerous": False
                })

            if not charging_cut:
                actions.append({
                    "id": "cut_charging",
                    "action": "cut_charging",
                    "label": "Stop Charging",
                    "reason": "Halt charging immediately to remove electrical energy input.",
                    "dangerous": False
                })

            if load_reduced < 50:
                actions.append({
                    "id": "reduce_load",
                    "action": "reduce_load",
                    "label": "Reduce Load (50%)",
                    "reason": "Eliminate discharge current draw and stop Joule heating.",
                    "dangerous": False
                })

            # Gas high or rising -> sound buzzer
            if gas_raw >= 3500 or has_rapid_gas_rise:
                if not buzzer_sounding:
                    actions.append({
                        "id": "sound_buzzer",
                        "action": "sound_buzzer",
                        "label": "Sound Buzzer",
                        "reason": "Acoustic warning for explosive electrolyte vapor release.",
                        "dangerous": False
                    })

        # =========================================================================
        # CASE 3: High Predictive Risk (0.7 <= risk < 0.9)
        # =========================================================================
        elif risk_prob >= 0.7:
            time_str = f" in ~{int(time_to_crit)}s" if (time_to_crit and time_to_crit > 0) else " shortly"
            situation = f"High probability of critical thermal event predicted{time_str} (Risk: {int(risk_prob * 100)}%)."
            likely_cause = "Accelerating thermal-chemical breakdown detected across combined temperature and gas sensors."
            severity = "CRITICAL" if state_str == "CRITICAL" else "WARNING"
            confidence = "HIGH"

            # Emergency shutdown / open relay
            if not relay_open:
                actions.append({
                    "id": "open_relay",
                    "action": "open_relay",
                    "label": "Open Relay (Precautionary)",
                    "reason": "Cut pack power before uncontrollable thermal runaway begins.",
                    "dangerous": True
                })
            else:
                actions.append({
                    "id": "relay_already_open",
                    "action": "none",
                    "label": "Relay already open - power cut",
                    "reason": "Relay opened. Maintain cooling and monitor rate of thermal rise.",
                    "dangerous": False
                })

            # Temperature high or rising -> stop charging, reduce load, start cooling
            if not cooling_on:
                actions.append({
                    "id": "enable_cooling",
                    "action": "enable_cooling",
                    "label": "Start Cooling",
                    "reason": "Force active cooling to suppress thermal rise.",
                    "dangerous": False
                })

            if not charging_cut:
                actions.append({
                    "id": "cut_charging",
                    "action": "cut_charging",
                    "label": "Stop Charging",
                    "reason": "Eliminate exothermic charging reactions.",
                    "dangerous": False
                })

            if load_reduced < 50:
                actions.append({
                    "id": "reduce_load",
                    "action": "reduce_load",
                    "label": "Reduce Load (50%)",
                    "reason": "Curtail current draw to halt Joulean self-heating.",
                    "dangerous": False
                })

            if gas_raw >= 3500 or has_rapid_gas_rise:
                if not buzzer_sounding:
                    actions.append({
                        "id": "sound_buzzer",
                        "action": "sound_buzzer",
                        "label": "Sound Buzzer",
                        "reason": "Acoustic alarm for volatile gas buildup.",
                        "dangerous": False
                    })

        # =========================================================================
        # CASE 4: Temperature High or Rising (temp >= 60°C or rapid rise)
        # =========================================================================
        elif temp_c >= 60.0 or has_rapid_temp_rise:
            situation = f"Cell temperature elevated ({temp_c:.1f}°C) with active thermal rise."
            likely_cause = "High continuous discharge rate, elevated ambient temperature, or localized module hotspot."
            severity = "WARNING"
            confidence = "MEDIUM"

            if not cooling_on:
                actions.append({
                    "id": "enable_cooling",
                    "action": "enable_cooling",
                    "label": "Start Cooling",
                    "reason": "Engage cooling fans to stabilize pack temperature below 60°C.",
                    "dangerous": False
                })

            if not charging_cut:
                actions.append({
                    "id": "cut_charging",
                    "action": "cut_charging",
                    "label": "Stop Charging",
                    "reason": "Halt charging if active to reduce thermal input.",
                    "dangerous": False
                })

            if load_reduced < 50:
                actions.append({
                    "id": "reduce_load",
                    "action": "reduce_load",
                    "label": "Reduce Load (50%)",
                    "reason": "Reduce drive power to mitigate internal I²R cell heating.",
                    "dangerous": False
                })

            if relay_open:
                actions.append({
                    "id": "relay_already_open",
                    "action": "enable_cooling",
                    "label": "Relay already open - power cut",
                    "reason": "Pack de-energized. Monitor cooling and temperature recovery.",
                    "dangerous": False
                })

        # =========================================================================
        # CASE 5: Gas High or Rising (gas >= 3500 ADC or rapid rise)
        # =========================================================================
        elif gas_raw >= 3500 or has_rapid_gas_rise:
            situation = f"Volatile organic gas release detected ({gas_raw} ADC) inside pack enclosure."
            likely_cause = "Pouch/prismatic cell swelling, seal degradation, or early electrolyte solvent off-gassing."
            severity = "WARNING"
            confidence = "HIGH"

            if not charging_cut:
                actions.append({
                    "id": "cut_charging",
                    "action": "cut_charging",
                    "label": "Stop Charging",
                    "reason": "Halt charging immediately to prevent cell over-pressurization.",
                    "dangerous": False
                })

            if not relay_open:
                actions.append({
                    "id": "open_relay",
                    "action": "open_relay",
                    "label": "Open Relay (Isolate)",
                    "reason": "De-energize contacts to avoid electrical arcing in presence of flammable solvent fumes.",
                    "dangerous": True
                })
            else:
                actions.append({
                    "id": "relay_already_open",
                    "action": "enable_cooling",
                    "label": "Relay already open - power cut",
                    "reason": "Contactor open. Ventilate enclosure to purge volatile organic compounds.",
                    "dangerous": False
                })

            if not cooling_on:
                actions.append({
                    "id": "enable_cooling",
                    "action": "enable_cooling",
                    "label": "Start Cooling / Ventilation",
                    "reason": "Purge volatile fumes and circulate fresh air.",
                    "dangerous": False
                })

            if not buzzer_sounding:
                actions.append({
                    "id": "sound_buzzer",
                    "action": "sound_buzzer",
                    "label": "Sound Buzzer",
                    "reason": "Acoustic warning for vehicle occupants / technicians.",
                    "dangerous": False
                })

        # =========================================================================
        # CASE 6: Nominal Safe Operation
        # =========================================================================
        else:
            situation = "Battery pack operating within nominal parameters. Thermal and gas telemetry normal."
            likely_cause = "Healthy pack operating state."
            severity = "NORMAL"
            confidence = "HIGH"

            if relay_open:
                actions.append({
                    "id": "close_relay",
                    "action": "close_relay",
                    "label": "Close Relay (Restore Power)",
                    "reason": "Pack conditions are normal. Safe to re-energize contactor.",
                    "dangerous": False
                })

        # =========================================================================
        # GUARANTEED ACTION FALLBACK:
        # If state is CRITICAL or risk >= 0.7, ALWAYS return at least 1 action.
        # =========================================================================
        if (severity == "CRITICAL" or state_str == "CRITICAL" or risk_prob >= 0.7) and len(actions) == 0:
            if relay_open:
                actions.append({
                    "id": "relay_already_open",
                    "action": "enable_cooling",
                    "label": "Relay already open - power cut",
                    "reason": "Contactor open. Maintain active cooling and continuous thermal monitoring.",
                    "dangerous": False
                })
            else:
                actions.append({
                    "id": "open_relay",
                    "action": "open_relay",
                    "label": "Open Relay (Cut Power)",
                    "reason": "Critical state or high thermal risk. Isolate battery contactor immediately.",
                    "dangerous": True
                })

        # Deduplicate actions by id while preserving priority ordering
        seen_ids = set()
        deduped_actions: List[Dict[str, Any]] = []
        for a in actions:
            if a["id"] not in seen_ids:
                seen_ids.add(a["id"])
                deduped_actions.append(a)

        return {
            "situation": situation,
            "likely_cause": likely_cause,
            "severity": severity,
            "recommended_actions": deduped_actions,
            "confidence": confidence,
            "risk_probability": round(risk_prob, 3),
            "time_to_critical_s": time_to_crit
        }


# Global agent instance
safety_agent = AISafetyAgent()
