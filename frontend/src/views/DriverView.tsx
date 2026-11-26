import { useEffect, useState } from "react";
import { Car, CheckCircle2, Navigation, Power } from "lucide-react";
import { apiClient } from "../api/client";
import { BengaluruMap } from "../components/BengaluruMap";
import type { Driver, DriverWorkspace, Ride, Zone } from "../types";

interface DriverViewProps {
  token: string;
  zones: Zone[];
  drivers: Driver[];
  allRides: Ride[];
  onUpdated: () => void;
}

export function DriverView({
  token,
  zones,
  drivers,
  allRides,
  onUpdated,
}: DriverViewProps) {
  const [workspace, setWorkspace] = useState<DriverWorkspace | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadWorkspace() {
    try {
      const data = await apiClient.getDriverWorkspace(token);
      setWorkspace(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load driver workspace");
    }
  }

  useEffect(() => {
    void loadWorkspace();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, allRides.length]);

  const driver = workspace?.driver;
  const activeRide = workspace?.active_ride ?? null;

  async function toggleAvailability() {
    if (!driver) return;
    setBusy(true);
    try {
      await apiClient.updateDriverAvailability(token, !driver.is_available);
      await loadWorkspace();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Availability toggle failed");
    } finally {
      setBusy(false);
    }
  }

  async function moveDriver(lat: number, lng: number) {
    setBusy(true);
    try {
      await apiClient.updateDriverLocation(token, lat, lng);
      await loadWorkspace();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Location update failed");
    } finally {
      setBusy(false);
    }
  }

  async function advanceRide(rideId: number, targetStatus: string) {
    setBusy(true);
    setError(null);
    try {
      if (driver && activeRide?.id === rideId) {
        if (targetStatus === "ARRIVING") {
          const midLat = (driver.current_lat + activeRide.pickup_lat) / 2;
          const midLng = (driver.current_lng + activeRide.pickup_lng) / 2;
          await apiClient.updateDriverLocation(token, midLat, midLng);
        } else if (targetStatus === "IN_PROGRESS") {
          await apiClient.updateDriverLocation(token, activeRide.pickup_lat, activeRide.pickup_lng);
        }
      }
      await apiClient.transitionRide(token, rideId, targetStatus);
      await loadWorkspace();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "State transition failed");
    } finally {
      setBusy(false);
    }
  }

  async function claimRide(rideId: number) {
    setBusy(true);
    setError(null);
    try {
      await apiClient.claimRideAsDemoDriver(token, rideId);
      await loadWorkspace();
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to claim ride");
    } finally {
      setBusy(false);
    }
  }

  const fleetActiveRides = allRides.filter(
    (r) => !["COMPLETED", "CANCELLED"].includes(r.status) && r.id !== activeRide?.id
  );

  return (
    <div className="grid-2">
      <div className="stack-sm">
        <div className="card">
          <div className="card-title">
            <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Car size={16} color="#10b981" /> Driver Telemetry & Dispatch
            </span>
            {driver && (
              <span className={`pill ${driver.is_available ? "pill-green" : "pill-amber"}`}>
                {driver.is_available ? "ONLINE · AVAILABLE" : "ON ACTIVE TRIP"}
              </span>
            )}
          </div>

          {driver ? (
            <div className="stack-sm">
              <div className="row-wrap" style={{ justifyContent: "space-between", fontSize: 13 }}>
                <div>
                  <div style={{ fontWeight: 700, fontSize: 15 }}>{driver.name}</div>
                  <div className="muted">
                    {driver.vehicle_number} · {driver.vehicle_type.toUpperCase()} · ★ {driver.rating}
                  </div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div className="muted" style={{ fontSize: 11 }}>Today's Completed Earnings</div>
                  <div style={{ fontWeight: 800, fontSize: 18 }}>
                    ₹{(workspace?.today_earnings_inr ?? 0).toFixed(0)}
                  </div>
                </div>
              </div>

              <div className="row-wrap" style={{ fontSize: 12 }}>
                <span className="pill pill-blue">Zone: {driver.zone_code}</span>
                <span className="pill pill-blue">Spatial Cell: {driver.grid_cell}</span>
              </div>

              <button
                className={`btn ${driver.is_available ? "btn-amber" : "btn-primary"}`}
                disabled={busy || Boolean(activeRide)}
                onClick={() => void toggleAvailability()}
              >
                <Power size={14} />{" "}
                {activeRide
                  ? "Finish Active Ride Before Going Offline"
                  : driver.is_available
                    ? "Go Offline"
                    : "Go Online"}
              </button>
            </div>
          ) : (
            <div className="muted">Loading driver telemetry...</div>
          )}
        </div>

        {activeRide ? (
          <div className="card" style={{ borderColor: "var(--accent)" }}>
            <div className="card-title">
              <span>Assigned Ride #{activeRide.id}</span>
              <span className="pill pill-green">{activeRide.status}</span>
            </div>
            <div style={{ fontSize: 13, marginBottom: 12 }}>
              <div><strong>Pickup:</strong> {activeRide.pickup_label}</div>
              <div><strong>Dropoff:</strong> {activeRide.dropoff_label}</div>
              <div className="muted" style={{ marginTop: 4 }}>
                {activeRide.distance_km} km · Fare ₹{activeRide.final_fare_inr.toFixed(0)} ({activeRide.surge_multiplier.toFixed(2)}x surge)
              </div>
            </div>

            <div className="row-wrap">
              {activeRide.status === "MATCHED" && (
                <button
                  className="btn btn-blue"
                  disabled={busy}
                  onClick={() => void advanceRide(activeRide.id, "ARRIVING")}
                >
                  <Navigation size={14} /> Drive to Pickup (ARRIVING)
                </button>
              )}
              {(activeRide.status === "MATCHED" || activeRide.status === "ARRIVING") && (
                <button
                  className="btn btn-primary"
                  disabled={busy}
                  onClick={() => void advanceRide(activeRide.id, "IN_PROGRESS")}
                >
                  Start Trip (IN_PROGRESS)
                </button>
              )}
              {activeRide.status === "IN_PROGRESS" && (
                <button
                  className="btn btn-primary"
                  disabled={busy}
                  onClick={() => void advanceRide(activeRide.id, "COMPLETED")}
                >
                  <CheckCircle2 size={14} /> Complete Trip & Emit Kafka Event
                </button>
              )}
              <button
                className="btn btn-danger"
                disabled={busy}
                onClick={() => void advanceRide(activeRide.id, "CANCELLED")}
              >
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <div className="card">
            <div className="card-title">Open / Fleet Rides Available to Simulate</div>
            <div className="stack-sm">
              {fleetActiveRides.slice(0, 4).map((r) => (
                <div key={r.id} className="tier-item" style={{ cursor: "default" }}>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13 }}>
                      #{r.id}: {r.pickup_label} → {r.dropoff_label}
                    </div>
                    <div className="muted" style={{ fontSize: 12 }}>
                      {r.status} · ₹{r.final_fare_inr.toFixed(0)}
                    </div>
                  </div>
                  <button
                    className="btn btn-primary"
                    disabled={busy}
                    onClick={() => void claimRide(r.id)}
                  >
                    Take Over
                  </button>
                </div>
              ))}
              {fleetActiveRides.length === 0 && (
                <div className="muted" style={{ fontSize: 13 }}>
                  No active rides yet. Book a ride in the Rider App tab, then step through its lifecycle here!
                </div>
              )}
            </div>
          </div>
        )}

        {error && <div className="pill pill-red">{error}</div>}
      </div>

      <div className="card" style={{ padding: 12 }}>
        <div className="card-title" style={{ marginBottom: 8 }}>
          <span>Live Driver GPS Simulator (Click Map to Stream Kafka Location Ping)</span>
        </div>
        <BengaluruMap
          zones={zones}
          drivers={drivers}
          activeRide={activeRide}
          highlightDriverId={driver?.id ?? null}
          onMapClick={(lat, lng) => void moveDriver(lat, lng)}
          height={510}
        />
      </div>
    </div>
  );
}
