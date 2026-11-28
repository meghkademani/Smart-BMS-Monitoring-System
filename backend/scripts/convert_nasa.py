#!/usr/bin/env python3
"""
Convert NASA PCoE Li-ion Battery dataset .mat files to CSV.

Usage:
    python scripts/convert_nasa.py --battery B0005
    python scripts/convert_nasa.py --battery B0005 --mat-dir data/nasa/

Output: data/nasa/B0005.csv  (cycle, time_s, voltage, current, temp_c)
"""

import argparse
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).parent.parent  # backend/


def load_discharge_cycles(mat_path: Path) -> list[dict]:
    """
    Load discharge cycles from a NASA battery .mat file.
    Returns list of dicts with keys: cycle, time_s, voltage, current, temp_c
    """
    try:
        import scipy.io
    except ImportError:
        sys.exit("scipy not installed. Run: pip install scipy")

    print(f"Loading {mat_path} ...")
    mat = scipy.io.loadmat(str(mat_path), simplify_cells=True)

    # Navigate the MATLAB struct: mat[battery_name].cycle
    battery_name = mat_path.stem  # e.g. "B0005"
    if battery_name not in mat:
        # Try lowercase or first key that is not metadata
        candidates = [k for k in mat if not k.startswith("_")]
        if not candidates:
            sys.exit(f"Cannot find battery key in {mat_path}. Keys: {list(mat.keys())}")
        battery_name = candidates[0]
        print(f"  Using key '{battery_name}'")

    battery = mat[battery_name]
    cycles = battery["cycle"]

    # cycles is a list/array of dicts with 'type' and 'data'
    rows = []
    discharge_count = 0

    for cyc in cycles:
        if cyc.get("type", "").strip().lower() != "discharge":
            continue
        discharge_count += 1
        data = cyc["data"]

        # Extract arrays; handle scalar edge cases
        def to_arr(key):
            v = data.get(key, [])
            return np.atleast_1d(np.array(v, dtype=float))

        time_arr = to_arr("Time")
        voltage_arr = to_arr("Voltage_measured")
        current_arr = to_arr("Current_measured")
        temp_arr = to_arr("Temperature_measured")

        # Align lengths
        n = min(len(time_arr), len(voltage_arr), len(current_arr), len(temp_arr))
        if n == 0:
            continue

        for i in range(n):
            rows.append({
                "cycle": discharge_count,
                "time_s": round(float(time_arr[i]), 4),
                "voltage": round(float(voltage_arr[i]), 6),
                "current": round(float(current_arr[i]), 6),
                "temp_c": round(float(temp_arr[i]), 4),
            })

    print(f"  Found {discharge_count} discharge cycles, {len(rows)} total rows")
    return rows


def main():
    parser = argparse.ArgumentParser(description="Convert NASA battery .mat to CSV")
    parser.add_argument("--battery", default="B0005", help="Battery name (e.g. B0005)")
    parser.add_argument("--mat-dir", default=None, help="Directory containing .mat files")
    args = parser.parse_args()

    mat_dir = Path(args.mat_dir) if args.mat_dir else ROOT / "data" / "nasa"
    mat_path = mat_dir / f"{args.battery}.mat"

    if not mat_path.exists():
        print(f"ERROR: .mat file not found at {mat_path}")
        print(f"Download from: https://phm-datasets.s3.amazonaws.com/NASA/5.+Battery+Data+Set.zip")
        print(f"Extract B0005.mat (and others) into: {mat_dir}/")
        sys.exit(1)

    rows = load_discharge_cycles(mat_path)
    if not rows:
        sys.exit("No discharge data found in the .mat file.")

    import csv
    out_path = mat_dir / f"{args.battery}.csv"
    fieldnames = ["cycle", "time_s", "voltage", "current", "temp_c"]
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Saved {len(rows)} rows → {out_path}")


if __name__ == "__main__":
    main()
