#!/usr/bin/env python3
"""
Standalone BMS Simulator Script.

Polls the active scenario from http://localhost:8000/api/sim/scenario
and POSTs generated readings to http://localhost:8000/api/readings.

Usage:
    python scripts/simulator.py
    python scripts/simulator.py --speed 2 --scenario overheat
"""

import argparse
import sys
import time
from pathlib import Path
import requests

# Add backend directory to sys.path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from app.simulator import BatterySimulator
from app.config import settings

API_READINGS_URL = "http://127.0.0.1:8000/api/readings"
API_SCENARIO_URL = "http://127.0.0.1:8000/api/sim/scenario"


def main():
    parser = argparse.ArgumentParser(description="Standalone EV Battery Simulator")
    parser.add_argument("--device", default="SIM_STANDALONE", help="Device ID")
    parser.add_argument("--speed", type=float, default=1.0, help="Readings per second")
    parser.add_argument("--scenario", default=None, help="Force a fixed scenario (e.g. overheat, normal)")
    args = parser.parse_args()

    sim = BatterySimulator(device_id=args.device)
    session = requests.Session()
    interval = 1.0 / args.speed

    print(f"Starting Standalone Simulator (device={args.device}, speed={args.speed} Hz)")
    print(f"Target URL: {API_READINGS_URL}")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            scenario = args.scenario
            if not scenario:
                try:
                    res = session.get(API_SCENARIO_URL, timeout=1.5)
                    if res.ok:
                        scenario = res.json().get("scenario", "normal")
                except Exception:
                    scenario = "normal"

            payload = sim.step(scenario)
            try:
                res = session.post(
                    API_READINGS_URL,
                    json=payload,
                    headers={"X-Api-Key": settings.api_key},
                    timeout=2.0
                )
                print(
                    f"[{scenario.upper():<16}] temp={payload['temp_c']:>5.1f}°C  "
                    f"gas={payload['gas_raw']:>4}  state={payload['state']:<8} "
                    f"relay={str(payload['relay_open']):<5} -> HTTP {res.status_code}"
                )
            except requests.exceptions.RequestException as e:
                print(f"[ERROR] Could not post to backend: {e}")

            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nSimulator stopped by user.")


if __name__ == "__main__":
    main()
