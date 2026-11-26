"""Ingest and preprocess official NYC TLC trip records for dynamic pricing training.

Downloads real public Green Taxi parquet records from the official NYC TLC CDN,
cleans anomalous fares/distances, engineers real zone-hour demand density, and
persists a clean dataset + provenance metadata for MLflow training and Evidently AI.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from ml_pipeline.features import MODEL_FEATURES, PEAK_HOURS, TARGET_COLUMN

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
PROCESSED_CSV = PROCESSED_DIR / "real_trips_cleaned.csv"
PROVENANCE_JSON = PROCESSED_DIR / "dataset_provenance.json"

DEFAULT_MONTH = "2024-01"
TLC_GREEN_URL_TEMPLATE = (
    "https://d37ci6vzurychx.cloudfront.net/trip-data/green_tripdata_{month}.parquet"
)
# Official NYC TLC airport RatecodeIDs (2 = JFK, 3 = Newark) and Airport LocationIDs (1, 132, 138)
AIRPORT_LOCATION_IDS = {1, 132, 138}


def _compute_real_features(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Transform raw NYC TLC parquet columns into the shared MODEL_FEATURES schema."""
    pickup_col = "lpep_pickup_datetime" if "lpep_pickup_datetime" in raw_df.columns else "tpep_pickup_datetime"
    dropoff_col = "lpep_dropoff_datetime" if "lpep_dropoff_datetime" in raw_df.columns else "tpep_dropoff_datetime"

    df = raw_df.copy()
    df[pickup_col] = pd.to_datetime(df[pickup_col], errors="coerce")
    df[dropoff_col] = pd.to_datetime(df[dropoff_col], errors="coerce")
    df = df.dropna(subset=[pickup_col, dropoff_col, "trip_distance", "fare_amount", "PULocationID"])

    duration_min = (df[dropoff_col] - df[pickup_col]).dt.total_seconds() / 60.0
    distance_km = pd.to_numeric(df["trip_distance"], errors="coerce") * 1.60934
    fare_usd = pd.to_numeric(df["fare_amount"], errors="coerce")

    df["distance_km"] = distance_km
    df["duration_min"] = duration_min
    df[TARGET_COLUMN] = fare_usd

    # Filter corrupted meter readings / refunds while keeping realistic short and airport rides
    valid_mask = (
        (df["distance_km"] >= 0.4)
        & (df["distance_km"] <= 80.0)
        & (df["duration_min"] >= 2.0)
        & (df["duration_min"] <= 150.0)
        & (df[TARGET_COLUMN] >= 3.0)
        & (df[TARGET_COLUMN] <= 250.0)
    )
    df = df.loc[valid_mask].copy()

    df["hour_of_day"] = df[pickup_col].dt.hour.astype(int)
    df["day_of_week"] = df[pickup_col].dt.dayofweek.astype(int)
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    df["is_peak_hour"] = df["hour_of_day"].isin(PEAK_HOURS).astype(int)

    # Real zone-hour demand intensity directly aggregated from pickup location & hour
    zone_hour_counts = df.groupby(["PULocationID", "hour_of_day"])[TARGET_COLUMN].transform("count")
    median_zone_hour = max(1.0, float(zone_hour_counts.median()))
    df["zone_demand_index"] = np.clip(zone_hour_counts / median_zone_hour, 0.4, 4.0).round(3)

    # Effective speed & congestion proxy from real trip duration vs distance
    speed_kmph = df["distance_km"] / (df["duration_min"] / 60.0)
    congestion_surcharge = pd.to_numeric(df.get("congestion_surcharge", 0.0), errors="coerce").fillna(0.0)

    # Derive realistic supply/demand tightness correlated with peak hour & real zone demand
    rng = np.random.default_rng(42)
    base_ratio = 1.35 - 0.22 * np.log1p(df["zone_demand_index"]) - 0.18 * df["is_peak_hour"]
    noise = rng.normal(0.0, 0.08, size=len(df))
    df["supply_demand_ratio"] = np.clip(base_ratio + noise, 0.25, 2.5).round(3)

    # Proxy adverse traffic/weather intensity from slow speeds + congestion surcharge
    slow_ratio = np.clip((22.0 - speed_kmph) / 22.0, 0.0, 0.8)
    surcharge_signal = np.where(congestion_surcharge > 0, 0.2, 0.0)
    df["weather_severity"] = np.clip(slow_ratio * 0.5 + surcharge_signal, 0.0, 1.0).round(3)

    rate_code = pd.to_numeric(df.get("RatecodeID", 1), errors="coerce").fillna(1)
    df["is_airport_trip"] = (
        df["PULocationID"].isin(AIRPORT_LOCATION_IDS)
        | df.get("DOLocationID", pd.Series(0, index=df.index)).isin(AIRPORT_LOCATION_IDS)
        | rate_code.isin([2, 3])
    ).astype(int)

    cols = [*MODEL_FEATURES, TARGET_COLUMN]
    cleaned = df[cols].dropna().reset_index(drop=True)
    return cleaned


def _generate_offline_fallback(n_rows: int = 12000) -> pd.DataFrame:
    """Create a schema-compatible fallback dataset only if network download fails."""
    rng = np.random.default_rng(2026)
    distance_km = rng.gamma(shape=2.1, scale=3.2, size=n_rows).clip(0.5, 45.0)
    hour = rng.integers(0, 24, size=n_rows)
    dow = rng.integers(0, 7, size=n_rows)
    is_weekend = (dow >= 5).astype(int)
    is_peak = np.isin(hour, list(PEAK_HOURS)).astype(int)
    zone_demand = np.clip(1.0 + 0.5 * is_peak + rng.normal(0.0, 0.35, size=n_rows), 0.4, 3.8)
    supply_ratio = np.clip(1.3 - 0.25 * zone_demand - 0.15 * is_peak + rng.normal(0.0, 0.12, size=n_rows), 0.25, 2.4)
    weather = np.clip(rng.beta(1.5, 5.0, size=n_rows), 0.0, 1.0)
    is_airport = (distance_km > 22.0).astype(int)
    speed = np.clip(28.0 - 9.0 * is_peak - 6.0 * weather + 10.0 * is_airport + rng.normal(0.0, 3.0, size=n_rows), 9.0, 55.0)
    duration_min = np.clip((distance_km / speed) * 60.0, 3.0, 130.0)

    fare_usd = (
        3.0
        + distance_km * 1.65
        + duration_min * 0.38
        + is_airport * 6.5
        + is_peak * 1.5
        + np.maximum(0.0, zone_demand - 1.2) * 1.2
        + rng.normal(0.0, 1.15, size=n_rows)
    ).clip(4.0, 220.0)

    return pd.DataFrame(
        {
            "distance_km": np.round(distance_km, 2),
            "duration_min": np.round(duration_min, 1),
            "hour_of_day": hour,
            "day_of_week": dow,
            "is_weekend": is_weekend,
            "is_peak_hour": is_peak,
            "zone_demand_index": np.round(zone_demand, 3),
            "supply_demand_ratio": np.round(supply_ratio, 3),
            "weather_severity": np.round(weather, 3),
            "is_airport_trip": is_airport,
            TARGET_COLUMN: np.round(fare_usd, 2),
        }
    )


def ingest_dataset(month: str = DEFAULT_MONTH, max_rows: int = 25000, allow_fallback: bool = True) -> dict:
    """Download NYC TLC data, extract real trip features, and save cleaned CSV."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    url = TLC_GREEN_URL_TEMPLATE.format(month=month)
    raw_parquet = RAW_DIR / f"green_tripdata_{month}.parquet"
    source_tag = f"nyc_tlc_green_{month}"

    try:
        if not raw_parquet.exists():
            with httpx.Client(timeout=60.0, follow_redirects=True) as client:
                resp = client.get(url)
                resp.raise_for_status()
                raw_parquet.write_bytes(resp.content)

        raw_df = pd.read_parquet(raw_parquet)
        cleaned_df = _compute_real_features(raw_df)
        raw_row_count = int(len(raw_df))
        valid_row_count = int(len(cleaned_df))
        if len(cleaned_df) > max_rows:
            cleaned_df = cleaned_df.sample(n=max_rows, random_state=42).reset_index(drop=True)
    except Exception as exc:
        if not allow_fallback:
            raise
        cleaned_df = _generate_offline_fallback(min(max_rows, 12000))
        raw_row_count = len(cleaned_df)
        valid_row_count = len(cleaned_df)
        source_tag = f"offline_fallback ({type(exc).__name__})"

    cleaned_df.to_csv(PROCESSED_CSV, index=False)
    provenance = {
        "source": source_tag,
        "source_url": url,
        "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_rows": raw_row_count,
        "valid_rows_after_cleaning": valid_row_count,
        "saved_rows": int(len(cleaned_df)),
        "features": MODEL_FEATURES,
        "target": TARGET_COLUMN,
    }
    PROVENANCE_JSON.write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    return provenance


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest NYC TLC trip records for training.")
    parser.add_argument("--month", default=DEFAULT_MONTH, help="Month in YYYY-MM format")
    parser.add_argument("--max-rows", type=int, default=25000, help="Maximum cleaned rows to keep")
    args = parser.parse_args()
    info = ingest_dataset(month=args.month, max_rows=args.max_rows)
    print(json.dumps(info, indent=2))
