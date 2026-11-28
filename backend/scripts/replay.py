#!/usr/bin/env python3
"""
Replay the prepared NASA battery CSV as live BMS readings.

Usage:
    python scripts/replay.py                              # defaults
    python scripts/replay.py --file data/nasa/B0005_prepared.csv
    python scripts/replay.py --speed 10 --loop
    python scripts/replay.py --speed 2 --device NASA_B0006 --file data/nasa/B0006_prepared.csv

The script POSTs each row to POST /api/readings with:
  - Header: X-Api-Key: dev_key
  - JSON body matching ReadingCreate schema
"""

import argparse
import csv
import sys
import time
import math
from pathlib import Path

try:
    import requests
except ImportError:
    sys.exit("requests not installed.  Run: pip install requests")

ROOT = Path(__file__).parent.parent
DEFAULT_FILE = ROOT / "data" / "nasa" / "B0005_prepared.csv"
API_URL      = "http://localhost:8000/api/readings"
API_KEY      = "dev_key"


def state_from_label(label: int) -> str:
    return {0: "NORMAL", 1: "WARNING", 2: "CRITICAL"}.get(label, "NORMAL")


def relay_from_label(label: int) -> bool:
    return label == 2


def buzzer_from_label(label: int) -> bool:
    return label >= 1


def post_reading(session: "requests.Session", row: dict, device_id: str, uptime_ms: int) -> bool:
    label   = int(row.get("label", 0))
    temp_c  = float(row["temp_c"])
    gas_raw = int(row["gas_raw"])

    # Clamp to schema limits just in case
    temp_c  = max(-40.0, min(124.9, temp_c))
    gas_raw = max(0, min(4095, gas_raw))

    payload = {
        "device_id":     device_id,
        "uptime_ms":     uptime_ms,
        "temp_c":        round(temp_c, 4),
        "gas_raw":       gas_raw,
        "temp_sensor_ok": True,
        "state":         state_from_label(label),
        "relay_open":    relay_from_label(label),
        "buzzer_on":     buzzer_from_label(label),
    }

    try:
        resp = session.post(
            API_URL,
            json=payload,
            headers={"X-Api-Key": API_KEY},
            timeout=5,
        )
        if resp.status_code == 201:
            return True
        print(f"  [WARN] HTTP {resp.status_code}: {resp.text[:200]}")
        return False
    except requests.exceptions.ConnectionError:
        print("  [ERROR] Cannot connect to backend at http://localhost:8000")
        print("  Make sure the backend is running: uvicorn app.main:app --reload")
        return False
    except Exception as e:
        print(f"  [ERROR] {e}")
        return False


def replay(file: Path, device_id: str, speed: float, loop: bool):
    if not file.exists():
        sys.exit(f"File not found: {file}")

    session = requests.Session()
    delay   = 1.0 / speed  # seconds between rows

    iteration = 0
    while True:
        iteration += 1
        if iteration > 1:
            if not loop:
                break
            print(f"\n[LOOP] Replaying again (iteration {iteration}) ...")

        with open(file, newline="") as f:
            reader  = csv.DictReader(f)
            rows    = list(reader)

        total   = len(rows)
        ok      = 0
        fail    = 0
        start_t = time.monotonic()

        print(f"\n[REPLAY] {file.name}  device={device_id}  speed={speed} rows/s  total={total}")
        print(f"[REPLAY] Posting to {API_URL}  (Ctrl+C to stop)\n")

        for i, row in enumerate(rows):
            uptime_ms = int(float(row.get("time_s", i)) * 1000)
            success = post_reading(session, row, device_id, uptime_ms)

            if success:
                ok += 1
            else:
                fail += 1
                # Back off briefly on consecutive errors
                if fail > 5 and ok == 0:
                    print("[ABORT] Too many consecutive failures. Is the backend running?")
                    sys.exit(1)

            # Progress every 50 rows
            if (i + 1) % 50 == 0 or (i + 1) == total:
                label_str = state_from_label(int(row.get("label", 0)))
                elapsed   = time.monotonic() - start_t
                rate      = (i + 1) / elapsed if elapsed > 0 else speed
                print(
                    f"  [{i+1:>5}/{total}]  temp={row['temp_c']:>7} °C  "
                    f"gas={row['gas_raw']:>4}  state={label_str:<8}  "
                    f"ok={ok}  fail={fail}  {rate:.1f} rows/s"
                )

            time.sleep(delay)

        print(f"\n[DONE] Sent {ok}/{total} rows successfully ({fail} errors)")


def main():
    parser = argparse.ArgumentParser(description="Replay NASA battery data to BMS backend")
    parser.add_argument("--file",   default=str(DEFAULT_FILE), help="Path to prepared CSV")
    parser.add_argument("--device", default="NASA_B0005",      help="device_id to use")
    parser.add_argument("--speed",  type=float, default=5.0,   help="Rows per second (default 5)")
    parser.add_argument("--loop",   action="store_true",       help="Loop the file continuously")
    args = parser.parse_args()

    replay(
        file=Path(args.file),
        device_id=args.device,
        speed=args.speed,
        loop=args.loop,
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[STOP] Replay interrupted by user.")
