import { useEffect, useState } from "react";
import { Activity, AlertTriangle, ExternalLink, Flame, RefreshCw } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiClient } from "../api/client";
import type { DriftReport, OpsOverview } from "../types";

interface OpsDashboardViewProps {
  onZonesUpdated: () => void;
}

export function OpsDashboardView({ onZonesUpdated }: OpsDashboardViewProps) {
  const [overview, setOverview] = useState<OpsOverview | null>(null);
  const [selectedZone, setSelectedZone] = useState("BLR-SLK");
  const [demandDelta, setDemandDelta] = useState(14);
  const [weatherSeverity, setWeatherSeverity] = useState(0.65);
  const [driftReport, setDriftReport] = useState<DriftReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadOverview() {
    try {
      const data = await apiClient.getOpsOverview();
      setOverview(data);
      if (data.latest_drift) setDriftReport(data.latest_drift);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Ops metrics");
    }
  }

  useEffect(() => {
    void loadOverview();
  }, []);

  async function handleSimulateSurge() {
    setBusy(true);
    setError(null);
    try {
      await apiClient.simulateSurge(selectedZone, demandDelta, weatherSeverity);
      await loadOverview();
      onZonesUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Surge simulation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleRunDrift(injectShift: boolean) {
    setBusy(true);
    setError(null);
    try {
      const report = await apiClient.runDriftCheck(injectShift, 250);
      setDriftReport(report);
      await loadOverview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evidently drift check failed");
    } finally {
      setBusy(false);
    }
  }

  const mlflowRuns = overview?.mlflow.runs ?? [];

  return (
    <div className="stack-sm" style={{ gap: 18 }}>
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Winning Pricing Model (MLflow)</div>
          <div className="kpi-value">
            {overview?.mlflow.best_model ? `RMSE ${overview.mlflow.best_model.rmse}` : "Loading..."}
          </div>
          <div className="kpi-sub">
            {overview?.mlflow.best_model
              ? `${overview.mlflow.best_model.run_name} · R² ${overview.mlflow.best_model.r2} · ${overview.mlflow.dataset_source}`
              : ""}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Event Stream Pipeline</div>
          <div className="kpi-value">{overview?.kafka.events_processed ?? 0}</div>
          <div className="kpi-sub">
            Mode: <strong>{overview?.kafka.mode ?? "..."}</strong>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Prediction Telemetry Logged</div>
          <div className="kpi-value">{overview?.prediction_logs_count ?? 0}</div>
          <div className="kpi-sub">
            Total Rides: {overview?.total_rides ?? 0} ({overview?.active_rides ?? 0} active)
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Evidently AI Drift Status</div>
          <div className="kpi-value">
            {driftReport
              ? driftReport.dataset_drifted
                ? "DRIFT ALERT"
                : "HEALTHY"
              : "NOT RUN"}
          </div>
          <div className="kpi-sub">
            {driftReport
              ? `${(driftReport.drift_share * 100).toFixed(0)}% features shifted`
              : "Run drift monitor below"}
          </div>
        </div>
      </div>

      {error && <div className="pill pill-red">{error}</div>}

      <div className="grid-equal-2">
        <div className="card">
          <div className="card-title">
            <span>MLflow Experiment Benchmark (Real Public Trip Data)</span>
            <button className="btn btn-secondary" onClick={() => void loadOverview()}>
              <RefreshCw size={13} /> Refresh
            </button>
          </div>
          <div style={{ height: 230 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={mlflowRuns}>
                <CartesianGrid strokeDasharray="3 3" stroke="#243047" />
                <XAxis dataKey="run_name" stroke="#94a3b8" tick={{ fontSize: 11 }} />
                <YAxis stroke="#94a3b8" tick={{ fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    background: "#121826",
                    border: "1px solid #243047",
                    borderRadius: 8,
                    color: "#f1f5f9",
                  }}
                />
                <Bar dataKey="mae" name="MAE ($)" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="rmse" name="RMSE ($)" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table>
              <thead>
                <tr>
                  <th>MLflow Run</th>
                  <th>MAE</th>
                  <th>RMSE</th>
                  <th>R²</th>
                </tr>
              </thead>
              <tbody>
                {mlflowRuns.map((run) => (
                  <tr key={run.run_name}>
                    <td>{run.run_name}</td>
                    <td>{run.mae}</td>
                    <td>{run.rmse}</td>
                    <td>{run.r2}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="stack-sm">
          <div className="card">
            <div className="card-title">
              <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <Flame size={16} color="#f59e0b" /> Surge & Kafka Stream Stress Simulator
              </span>
            </div>
            <div className="row-wrap" style={{ marginBottom: 10 }}>
              <select
                className="select-input"
                style={{ flex: 1 }}
                value={selectedZone}
                onChange={(e) => setSelectedZone(e.target.value)}
              >
                {(overview?.zones ?? []).map((z) => (
                  <option key={z.code} value={z.code}>
                    {z.name} ({z.surge_multiplier.toFixed(2)}x)
                  </option>
                ))}
              </select>
              <input
                type="number"
                className="text-input"
                style={{ width: 95 }}
                value={demandDelta}
                onChange={(e) => setDemandDelta(Number(e.target.value))}
                title="Demand burst"
              />
              <input
                type="number"
                step="0.1"
                min="0"
                max="1"
                className="text-input"
                style={{ width: 95 }}
                value={weatherSeverity}
                onChange={(e) => setWeatherSeverity(Number(e.target.value))}
                title="Rain/weather severity 0..1"
              />
            </div>
            <button
              className="btn btn-amber"
              disabled={busy}
              onClick={() => void handleSimulateSurge()}
            >
              Inject Demand Burst & Weather Shock
            </button>
          </div>

          <div className="card">
            <div className="card-title">
              <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <AlertTriangle size={16} color="#8b5cf6" /> Evidently AI Drift Monitor
              </span>
              {driftReport && (
                <a
                  href={apiClient.driftHtmlUrl()}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-secondary"
                  style={{ fontSize: 11, padding: "4px 9px", textDecoration: "none" }}
                >
                  HTML Report <ExternalLink size={12} />
                </a>
              )}
            </div>
            <div className="row-wrap" style={{ marginBottom: 10 }}>
              <button
                className="btn btn-primary"
                disabled={busy}
                onClick={() => void handleRunDrift(false)}
              >
                Run Drift Check (Normal Window)
              </button>
              <button
                className="btn btn-danger"
                disabled={busy}
                onClick={() => void handleRunDrift(true)}
              >
                Simulate Monsoon / Rush Drift
              </button>
            </div>
            {driftReport && (
              <div className="copilot-box">
                <div className="row-wrap" style={{ justifyContent: "space-between", marginBottom: 6 }}>
                  <span className={`pill ${driftReport.dataset_drifted ? "pill-red" : "pill-green"}`}>
                    {driftReport.dataset_drifted ? "DRIFT DETECTED" : "NO DRIFT"}
                  </span>
                  <span className="muted" style={{ fontSize: 12 }}>
                    Sample: {driftReport.sample_size} · Share: {(driftReport.drift_share * 100).toFixed(1)}%
                  </span>
                </div>
                <div style={{ fontSize: 13, lineHeight: 1.45 }}>{driftReport.summary_text}</div>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="grid-equal-2">
        <div className="card">
          <div className="card-title">Live Bengaluru Zone Pricing & Sliding Window Demand</div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Zone</th>
                  <th>Demand</th>
                  <th>Drivers</th>
                  <th>Window Events</th>
                  <th>Surge</th>
                </tr>
              </thead>
              <tbody>
                {(overview?.zones ?? []).map((z) => (
                  <tr key={z.code}>
                    <td>{z.name}</td>
                    <td>{z.active_demand_count}</td>
                    <td>{z.active_driver_count}</td>
                    <td>{overview?.sliding_window_demand[z.code] ?? 0}</td>
                    <td>
                      <span
                        className={`pill ${
                          z.surge_multiplier >= 1.5
                            ? "pill-red"
                            : z.surge_multiplier >= 1.2
                              ? "pill-amber"
                              : "pill-green"
                        }`}
                      >
                        {z.surge_multiplier.toFixed(2)}x
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-title">
            <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <Activity size={16} color="#3b82f6" /> Recent Event Stream ({overview?.kafka.mode ?? "stream"})
            </span>
          </div>
          <div className="stack-sm">
            {(overview?.kafka.recent_events ?? []).slice(0, 7).map((ev, idx) => (
              <div
                key={idx}
                style={{
                  background: "var(--bg-card)",
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                  padding: "8px 10px",
                  fontSize: 12,
                }}
              >
                <div className="row-wrap" style={{ justifyContent: "space-between" }}>
                  <strong style={{ color: "#93c5fd" }}>{String(ev.topic)}</strong>
                  <span className="muted">{String(ev.timestamp_utc ?? "").slice(11, 19)} UTC</span>
                </div>
                <div className="muted" style={{ marginTop: 2 }}>
                  {JSON.stringify(ev)}
                </div>
              </div>
            ))}
            {(overview?.kafka.recent_events ?? []).length === 0 && (
              <div className="muted" style={{ fontSize: 13 }}>
                Trigger a ride booking, driver GPS move, or surge simulation to inspect real-time events.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
