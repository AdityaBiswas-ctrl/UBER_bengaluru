"""Evidently AI data drift monitoring between NYC TLC reference data and live Bengaluru requests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from evidently.metric_preset import DataDriftPreset
from evidently.report import Report

from ml_pipeline.features import MODEL_FEATURES
from ml_pipeline.train import ARTIFACTS_DIR, REFERENCE_DATA_PATH, train_and_track

LATEST_DRIFT_HTML = ARTIFACTS_DIR / "latest_drift_report.html"


def build_shifted_sample(reference_df: pd.DataFrame, sample_size: int = 250) -> pd.DataFrame:
    """Synthesize a Bengaluru monsoon/peak-hour shifted window for drift stress testing."""
    sample = reference_df[MODEL_FEATURES].sample(
        n=min(sample_size, len(reference_df)), replace=len(reference_df) < sample_size, random_state=7
    ).copy()
    sample["weather_severity"] = np.clip(sample["weather_severity"] + 0.65, 0.0, 1.0)
    sample["zone_demand_index"] = np.clip(sample["zone_demand_index"] * 1.85, 0.4, 4.0)
    sample["supply_demand_ratio"] = np.clip(sample["supply_demand_ratio"] * 0.55, 0.15, 3.0)
    sample["duration_min"] = np.clip(sample["duration_min"] * 1.45, 2.0, 150.0)
    sample["is_peak_hour"] = 1.0
    return sample.reset_index(drop=True)


def run_drift_evaluation(
    current_df: pd.DataFrame | None = None,
    *,
    inject_shift: bool = False,
    sample_size: int = 250,
) -> dict[str, Any]:
    """Run Evidently AI DataDriftPreset and return structured JSON metrics + HTML artifact."""
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    if not Path(REFERENCE_DATA_PATH).exists():
        train_and_track()

    ref_full = pd.read_csv(REFERENCE_DATA_PATH)
    ref_df = ref_full[MODEL_FEATURES].sample(
        n=min(500, len(ref_full)), random_state=42
    ).reset_index(drop=True)

    if inject_shift:
        cur_df = build_shifted_sample(ref_full, sample_size=sample_size)
    elif current_df is not None and len(current_df) >= 20:
        cur_df = current_df[MODEL_FEATURES].copy().reset_index(drop=True)
    else:
        cur_df = ref_full[MODEL_FEATURES].sample(
            n=min(sample_size, len(ref_full)), random_state=99
        ).reset_index(drop=True)

    report = Report(metrics=[DataDriftPreset()])
    report.run(reference_data=ref_df, current_data=cur_df)
    report.save_html(LATEST_DRIFT_HTML.as_posix())
    report_dict = report.as_dict()

    dataset_drifted = False
    drift_share = 0.0
    drifted_columns: list[str] = []
    column_details: list[dict[str, Any]] = []

    for metric in report_dict.get("metrics", []):
        metric_name = metric.get("metric", "")
        res = metric.get("result", {})
        if metric_name == "DatasetDriftMetric":
            dataset_drifted = bool(res.get("dataset_drift", False))
            drift_share = float(res.get("share_of_drifted_columns", 0.0))
        elif metric_name == "DataDriftTable":
            drift_by_cols = res.get("drift_by_columns", {})
            for col_name, col_info in drift_by_cols.items():
                detected = bool(col_info.get("drift_detected", False))
                if detected:
                    drifted_columns.append(col_name)
                column_details.append(
                    {
                        "column": col_name,
                        "drift_detected": detected,
                        "stattest_name": col_info.get("stattest_name", ""),
                        "drift_score": round(float(col_info.get("drift_score", 0.0)), 4),
                    }
                )

    return {
        "dataset_drifted": dataset_drifted,
        "drift_share": round(drift_share, 4),
        "drifted_columns": sorted(drifted_columns),
        "drifted_columns_json": json.dumps(sorted(drifted_columns)),
        "column_details": column_details,
        "sample_size": int(len(cur_df)),
        "report_html_path": LATEST_DRIFT_HTML.as_posix(),
    }
