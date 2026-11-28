#!/usr/bin/env python3
"""
Prepare NASA battery CSV for BMS replay and ML training.

Adds:
  - soc         : state-of-charge estimated from voltage (4.2V=100%, 2.7V=0%)
  - gas_raw     : synthetic gas sensor (1500 + temp*20 + noise), clipped 0-4095
  - label       : 0=NORMAL, 1=WARNING, 2=CRITICAL  (based on thresholds)
  - Injected overheating events (3-5 stretches) where temp→85°C, gas→4000+

Usage:
    python scripts/prepare_nasa.py --battery B0005
    python scripts/prepare_nasa.py --battery B0005 --data-dir data/nasa/

Output: data/nasa/B0005_prepared.csv
"""

import argparse
import sys
import csv
import random
import math
from pathlib import Path

ROOT = Path(__file__).parent.parent

# Thresholds (mirror config.py defaults)
TEMP_WARNING_C  = 60.0
TEMP_CRITICAL_C = 80.0
GAS_WARNING     = 3500
GAS_CRITICAL    = 3900

SEED = 42


def soc_from_voltage(v: float) -> float:
    """Linear SOC estimate: 4.2V→100%, 2.7V→0%."""
    soc = (v - 2.7) / (4.2 - 2.7) * 100.0
    return max(0.0, min(100.0, round(soc, 2)))


def gas_from_temp(temp_c: float, rng: random.Random) -> int:
    """Synthetic gas: 1500 + temp*20 + noise. Clipped to 0-4095."""
    raw = 1500 + temp_c * 20 + rng.gauss(0, 30)
    return int(max(0, min(4095, round(raw))))


def label_from_values(temp_c: float, gas_raw: int) -> int:
    if temp_c >= TEMP_CRITICAL_C or gas_raw >= GAS_CRITICAL:
        return 2  # CRITICAL
    if temp_c >= TEMP_WARNING_C or gas_raw >= GAS_WARNING:
        return 1  # WARNING
    return 0  # NORMAL


def inject_overheat_events(rows: list[dict], rng: random.Random) -> list[dict]:
    """
    Inject 4 simulated overheating stretches of 60-120 rows each.
    During each stretch temp ramps up to 82-88°C and gas toward 3900-4050,
    then recovers back to baseline over the same length.
    """
    n = len(rows)
    num_events = 8
    event_len = 150  # rows per event (ramp-up half + recovery half)

    # Pick random non-overlapping start indices (spaced at least event_len apart)
    min_gap = event_len + 100
    # Spread events roughly evenly across the dataset, avoid first/last 5%
    margin = n // 20
    zone = (n - 2 * margin) // num_events
    starts = []
    for i in range(num_events):
        s = margin + i * zone + rng.randint(0, max(1, zone - event_len))
        starts.append(min(s, n - event_len - 1))

    rows = [dict(r) for r in rows]  # copy

    for start in starts:
        half = event_len // 2
        peak_temp = rng.uniform(82.0, 88.0)
        peak_gas  = rng.randint(3900, 4050)

        for j in range(event_len):
            idx = start + j
            if idx >= n:
                break
            base_temp = rows[idx]["temp_c"]
            base_gas  = rows[idx]["gas_raw"]

            if j < half:
                # Ramp up
                frac = j / half
            else:
                # Ramp down
                frac = (event_len - j) / half

            rows[idx]["temp_c"] = round(
                base_temp + frac * (peak_temp - base_temp) + rng.gauss(0, 0.5), 4
            )
            rows[idx]["gas_raw"] = int(max(0, min(4095,
                base_gas + frac * (peak_gas - base_gas) + rng.gauss(0, 20)
            )))

    # Recompute labels after injection
    for r in rows:
        r["label"] = label_from_values(r["temp_c"], r["gas_raw"])

    return rows


def main():
    parser = argparse.ArgumentParser(description="Prepare NASA CSV for BMS replay + ML")
    parser.add_argument("--battery", default="B0005")
    parser.add_argument("--data-dir", default=None)
    args = parser.parse_args()

    data_dir = Path(args.data_dir) if args.data_dir else ROOT / "data" / "nasa"
    in_path  = data_dir / f"{args.battery}.csv"
    out_path = data_dir / f"{args.battery}_prepared.csv"

    if not in_path.exists():
        sys.exit(f"Input CSV not found: {in_path}  (run convert_nasa.py first)")

    rng = random.Random(SEED)

    # Load base CSV
    with open(in_path, newline="") as f:
        rows = list(csv.DictReader(f))

    print(f"Loaded {len(rows)} rows from {in_path}")

    # Cast numeric types
    for r in rows:
        r["cycle"]   = int(r["cycle"])
        r["time_s"]  = float(r["time_s"])
        r["voltage"] = float(r["voltage"])
        r["current"] = float(r["current"])
        r["temp_c"]  = float(r["temp_c"])

    # Add synthetic columns
    for r in rows:
        r["soc"]     = soc_from_voltage(r["voltage"])
        r["gas_raw"] = gas_from_temp(r["temp_c"], rng)
        r["label"]   = label_from_values(r["temp_c"], r["gas_raw"])

    # Inject overheating events
    rows = inject_overheat_events(rows, rng)

    # Summary
    label_counts = {0: 0, 1: 0, 2: 0}
    for r in rows:
        label_counts[r["label"]] += 1
    print(f"  NORMAL={label_counts[0]}  WARNING={label_counts[1]}  CRITICAL={label_counts[2]}")

    # Write prepared CSV
    fieldnames = ["cycle", "time_s", "voltage", "current", "temp_c", "soc", "gas_raw", "label"]
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Saved {len(rows)} rows → {out_path}")


if __name__ == "__main__":
    main()
