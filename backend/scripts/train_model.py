#!/usr/bin/env python3
"""
Train a predictive classifier on NASA Li-ion battery data.

Predicts whether the battery will reach a CRITICAL state within
prediction_horizon_seconds (default 60s).

Features extracted per window:
  - temp_c
  - gas_raw
  - voltage
  - current
  - soc
  - temp_rate  (°C per 10s)
  - gas_rate   (counts per 10s)

Target:
  - reaches_critical_in_60s (0 or 1)
"""

import argparse
import sys
import json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).parent.parent

try:
    import pandas as pd
    import numpy as np
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import classification_report, accuracy_score, roc_auc_score
    import joblib
except ImportError as e:
    sys.exit(f"Missing dependency: {e}\nRun: pip install scikit-learn pandas numpy joblib")

MODEL_PATH = ROOT / "models" / "model.joblib"
META_PATH  = ROOT / "models" / "model_meta.json"
HORIZON_S  = 60.0


def build_dataset(df: pd.DataFrame, horizon_seconds: float = HORIZON_S) -> pd.DataFrame:
    """Extract sliding window rates and future critical target."""
    print("Building features and future-critical target...")
    df = df.copy()

    # Sort by cycle and time
    df = df.sort_values(by=["cycle", "time_s"]).reset_index(drop=True)

    # Compute rates of change (over 10s span)
    dt = df.groupby("cycle")["time_s"].diff().replace(0, np.nan)
    dtemp = df.groupby("cycle")["temp_c"].diff()
    dgas = df.groupby("cycle")["gas_raw"].diff()

    # Rate per 10s: (delta / dt) * 10
    df["temp_rate"] = ((dtemp / dt) * 10.0).fillna(0.0).clip(-50.0, 50.0)
    df["gas_rate"] = ((dgas / dt) * 10.0).fillna(0.0).clip(-500.0, 500.0)

    # Fill any missing sensors with reasonable baselines if absent
    if "voltage" not in df.columns:
        df["voltage"] = 3.8
    if "current" not in df.columns:
        df["current"] = -1.5
    if "soc" not in df.columns:
        df["soc"] = 60.0

    # Determine future critical target: does label == 2 occur within [t, t + horizon_seconds]?
    critical_mask = (df["label"] == 2).values
    cycles = df["cycle"].values
    times = df["time_s"].values
    n = len(df)
    target = np.zeros(n, dtype=int)

    # Find indices where critical occurs
    crit_indices = np.where(critical_mask)[0]

    for c_idx in crit_indices:
        c_cycle = cycles[c_idx]
        c_time = times[c_idx]

        # Look backwards in the same cycle within horizon
        back_idx = c_idx
        while back_idx >= 0 and cycles[back_idx] == c_cycle:
            if 0 <= (c_time - times[back_idx]) <= horizon_seconds:
                target[back_idx] = 1
            elif (c_time - times[back_idx]) > horizon_seconds:
                break
            back_idx -= 1

    df["target"] = target
    return df


def main():
    parser = argparse.ArgumentParser(description="Train BMS predictive risk model")
    parser.add_argument("--file", default=None, help="Path to prepared CSV")
    parser.add_argument("--estimators", type=int, default=120)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    data_file = Path(args.file) if args.file else ROOT / "data" / "nasa" / "B0005_prepared.csv"
    if not data_file.exists():
        sys.exit(f"Data file not found: {data_file}")

    print(f"Loading {data_file}...")
    df_raw = pd.read_csv(data_file)
    df = build_dataset(df_raw, horizon_seconds=HORIZON_S)

    feature_cols = ["temp_c", "gas_raw", "voltage", "current", "soc", "temp_rate", "gas_rate"]
    X = df[feature_cols].values
    y = df["target"].values

    counts = np.bincount(y)
    print(f"Dataset target distribution: Safe={counts[0]}  CriticalWithin60s={counts[1]}")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=args.seed, stratify=y
    )

    print(f"Training RandomForestClassifier ({args.estimators} trees)...")
    clf = RandomForestClassifier(
        n_estimators=args.estimators,
        max_depth=12,
        class_weight="balanced",
        random_state=args.seed,
        n_jobs=-1
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    y_prob = clf.predict_proba(X_test)[:, 1]
    acc = accuracy_score(y_test, y_pred)
    roc = roc_auc_score(y_test, y_prob)

    print(f"\nEvaluation:")
    print(f"  Accuracy: {acc:.4f}")
    print(f"  ROC-AUC:  {roc:.4f}")
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, target_names=["Safe", "CriticalWithin60s"]))

    # Feature importances
    importances = {k: round(float(v), 4) for k, v in zip(feature_cols, clf.feature_importances_)}
    print("Feature Importances:", importances)

    # Save model
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, MODEL_PATH)
    print(f"Saved model -> {MODEL_PATH}")

    # Save metadata
    meta = {
        "model_name": "RandomForest-Horizon60s",
        "trained_on": data_file.name,
        "training_date": datetime.now(timezone.utc).isoformat(),
        "horizon_seconds": HORIZON_S,
        "features": feature_cols,
        "accuracy": round(acc, 4),
        "roc_auc": round(roc, 4),
        "feature_importances": importances,
        "metrics": classification_report(y_test, y_pred, output_dict=True),
        "real_data_rows": int(len(df)),
    }
    META_PATH.write_text(json.dumps(meta, indent=2))
    print(f"Saved metadata -> {META_PATH}")


if __name__ == "__main__":
    main()
