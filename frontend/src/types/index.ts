export type UserRole = "rider" | "driver" | "admin";

export interface User {
  id: number;
  email: string;
  name: string;
  role: UserRole;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Zone {
  code: string;
  name: string;
  lat: number;
  lng: number;
  radius_km: number;
  is_airport: boolean;
  congestion_factor: number;
  base_demand_index: number;
  active_demand_count: number;
  active_driver_count: number;
  weather_severity: number;
  surge_multiplier: number;
  description: string;
}

export interface FeatureContribution {
  feature: string;
  label: string;
  contribution: number;
  direction: "up" | "down";
}

export interface TierQuote {
  vehicle_type: "auto" | "mini" | "sedan" | "xl";
  display_name: string;
  capacity: number;
  base_fare_inr: number;
  surge_multiplier: number;
  final_fare_inr: number;
  eta_min: number;
  nearest_driver_km: number | null;
  available_drivers_nearby: number;
}

export interface QuoteResponse {
  pickup_zone: Zone;
  dropoff_zone: Zone;
  distance_km: number;
  duration_min: number;
  surge_multiplier: number;
  model_raw_usd: number;
  supply_demand_ratio: number;
  zone_demand_index: number;
  weather_severity: number;
  is_peak_hour: boolean;
  is_airport_trip: boolean;
  tiers: TierQuote[];
  feature_contributions: FeatureContribution[];
}

export interface Driver {
  id: number;
  user_id: number;
  name: string;
  vehicle_type: string;
  vehicle_number: string;
  rating: number;
  is_available: boolean;
  current_lat: number;
  current_lng: number;
  grid_cell: string;
  zone_code: string;
}

export type RideStatus =
  | "REQUESTED"
  | "MATCHED"
  | "ARRIVING"
  | "IN_PROGRESS"
  | "COMPLETED"
  | "CANCELLED";

export interface Ride {
  id: number;
  rider_id: number;
  driver_id: number | null;
  driver: Driver | null;
  vehicle_type: string;
  pickup_zone_code: string;
  dropoff_zone_code: string;
  pickup_label: string;
  dropoff_label: string;
  pickup_lat: number;
  pickup_lng: number;
  dropoff_lat: number;
  dropoff_lng: number;
  distance_km: number;
  duration_min: number;
  base_fare_inr: number;
  surge_multiplier: number;
  final_fare_inr: number;
  model_raw_usd: number;
  status: RideStatus;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface DriverWorkspace {
  driver: Driver;
  active_ride: Ride | null;
  pending_rides: Ride[];
  recent_completed: Ride[];
  today_earnings_inr: number;
}

export interface DriftReport {
  id?: number;
  dataset_drifted: boolean;
  drift_share: number;
  drifted_columns: string[];
  column_details: Array<{
    column: string;
    drift_detected: boolean;
    stattest_name?: string;
    drift_score?: number;
  }>;
  sample_size: number;
  summary_text: string;
  created_at?: string;
}

export interface MLflowRun {
  run_name: string;
  model_type: string;
  mae: number;
  rmse: number;
  r2: number;
  mape_pct: number;
}

export interface OpsOverview {
  mlflow: {
    trained_at_utc?: string;
    experiment_name?: string;
    dataset_source?: string;
    train_rows?: number;
    test_rows?: number;
    best_model?: MLflowRun;
    runs?: MLflowRun[];
    feature_importances?: Array<{ feature: string; importance_pct: number }>;
  };
  kafka: {
    mode: string;
    topics: string[];
    events_processed: number;
    recent_events: Array<Record<string, unknown>>;
  };
  sliding_window_demand: Record<string, number>;
  zones: Zone[];
  total_rides: number;
  active_rides: number;
  prediction_logs_count: number;
  ws_connections: number;
  latest_drift: DriftReport | null;
}

export interface CopilotResponse {
  answer: string;
  provider_used: string;
  parsed_intent: {
    intent: string;
    pickup_zone_code: string;
    dropoff_zone_code: string;
    vehicle_type: "auto" | "mini" | "sedan" | "xl";
  };
  suggested_quote: QuoteResponse | null;
}
