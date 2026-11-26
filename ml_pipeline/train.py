"""Train baseline and XGBoost dynamic pricing models with MLflow experiment tracking."""

from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml_pipeline.features import MODEL_FEATURES, TARGET_COLUMN
from ml_pipeline.ingest_real_data import PROCESSED_CSV, PROVENANCE_JSON, ingest_dataset

BASE_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
MODEL_PATH = ARTIFACTS_DIR / "xgb_pricing_model.json"
REFERENCE_DATA_PATH = ARTIFACTS_DIR / "reference_data.csv"
METADATA_PATH = ARTIFACTS_DIR / "model_metadata.json"

EXPERIMENT_NAME = "uber-clone-bengaluru-pricing"


def _eval_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(math.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred))
    denom = np.maximum(np.abs(y_true), 1.0)
    mape = float(np.mean(np.abs(y_true - y_pred) / denom) * 100.0)
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4),
        "mape_pct": round(mape, 2),
    }


def train_and_track(tracking_uri: str | None = None) -> dict:
    """Run 4 MLflow experiments comparing baselines against XGBoost and save best artifact."""
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    if not PROCESSED_CSV.exists():
        ingest_dataset()

    df = pd.read_csv(PROCESSED_CSV)
    provenance = {}
    if PROVENANCE_JSON.exists():
        provenance = json.loads(PROVENANCE_JSON.read_text(encoding="utf-8"))

    X = df[MODEL_FEATURES]
    y = df[TARGET_COLUMN].to_numpy()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42
    )

    uri = tracking_uri or os.getenv("MLFLOW_TRACKING_URI", f"file:{(BASE_DIR.parent / 'mlruns').as_posix()}")
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment(EXPERIMENT_NAME)

    runs_summary: list[dict] = []

    # Run 1: Mean Baseline
    with mlflow.start_run(run_name="baseline-dummy-mean"):
        dummy = DummyRegressor(strategy="mean")
        dummy.fit(X_train, y_train)
        preds = dummy.predict(X_test)
        metrics = _eval_metrics(y_test, preds)
        mlflow.log_params({"model_family": "DummyRegressor", "strategy": "mean"})
        mlflow.log_metrics(metrics)
        runs_summary.append({"run_name": "Dummy Mean Baseline", "model_type": "DummyRegressor", **metrics})

    # Run 2: Scikit-Learn Ridge Regression Pipeline
    with mlflow.start_run(run_name="baseline-sklearn-ridge"):
        ridge = Pipeline([("scaler", StandardScaler()), ("ridge", Ridge(alpha=1.0))])
        ridge.fit(X_train, y_train)
        preds = ridge.predict(X_test)
        metrics = _eval_metrics(y_test, preds)
        mlflow.log_params({"model_family": "Ridge", "alpha": 1.0})
        mlflow.log_metrics(metrics)
        runs_summary.append({"run_name": "Scikit-Learn Ridge", "model_type": "Ridge", **metrics})

    # Run 3 & 4: XGBoost configurations trained with native Booster for pred_contribs support
    dtrain = xgb.DMatrix(X_train, label=y_train, feature_names=MODEL_FEATURES)
    dtest = xgb.DMatrix(X_test, label=y_test, feature_names=MODEL_FEATURES)

    xgb_configs = [
        {
            "run_name": "XGBoost Standard",
            "mlflow_name": "xgboost-standard",
            "params": {
                "objective": "reg:squarederror",
                "max_depth": 5,
                "eta": 0.08,
                "subsample": 0.85,
                "colsample_bytree": 0.9,
                "seed": 42,
            },
            "num_boost_round": 120,
        },
        {
            "run_name": "XGBoost Regularized",
            "mlflow_name": "xgboost-regularized",
            "params": {
                "objective": "reg:squarederror",
                "max_depth": 4,
                "eta": 0.05,
                "subsample": 0.85,
                "colsample_bytree": 0.9,
                "min_child_weight": 12,
                "reg_alpha": 1.5,
                "reg_lambda": 6.0,
                "seed": 42,
            },
            "num_boost_round": 180,
        },
    ]

    best_booster: xgb.Booster | None = None
    best_rmse = float("inf")
    best_run_info: dict = {}

    for cfg in xgb_configs:
        with mlflow.start_run(run_name=cfg["mlflow_name"]):
            booster = xgb.train(
                params=cfg["params"],
                dtrain=dtrain,
                num_boost_round=cfg["num_boost_round"],
            )
            preds = booster.predict(dtest)
            metrics = _eval_metrics(y_test, preds)
            mlflow.log_params({**cfg["params"], "num_boost_round": cfg["num_boost_round"]})
            mlflow.log_metrics(metrics)
            run_entry = {"run_name": cfg["run_name"], "model_type": "XGBoost", **metrics}
            runs_summary.append(run_entry)
            if metrics["rmse"] < best_rmse:
                best_rmse = metrics["rmse"]
                best_booster = booster
                best_run_info = run_entry

    assert best_booster is not None
    best_booster.save_model(MODEL_PATH.as_posix())

    # Save reference sample from held-out test set for Evidently AI drift comparisons
    ref_df = X_test.copy()
    ref_df[TARGET_COLUMN] = y_test
    ref_df["predicted_fare_usd"] = best_booster.predict(dtest)
    ref_sample = ref_df.sample(n=min(2000, len(ref_df)), random_state=42)
    ref_sample.to_csv(REFERENCE_DATA_PATH, index=False)

    gain_scores = best_booster.get_score(importance_type="gain")
    total_gain = max(1e-6, sum(gain_scores.values()))
    feature_importances = [
        {
            "feature": feat,
            "importance_pct": round((gain_scores.get(feat, 0.0) / total_gain) * 100.0, 2),
        }
        for feat in MODEL_FEATURES
    ]
    feature_importances.sort(key=lambda item: item["importance_pct"], reverse=True)

    metadata = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "experiment_name": EXPERIMENT_NAME,
        "dataset_source": provenance.get("source", "unknown"),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "best_model": best_run_info,
        "runs": runs_summary,
        "feature_importances": feature_importances,
    }
    METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    result = train_and_track()
    print(json.dumps(result, indent=2))
