import { useEffect, useState } from "react";
import { MapPin, Navigation, ShieldCheck, XCircle } from "lucide-react";
import { apiClient } from "../api/client";
import { BengaluruMap } from "../components/BengaluruMap";
import { CopilotPanel } from "../components/CopilotPanel";
import { SurgeBreakdown } from "../components/SurgeBreakdown";
import type { Driver, QuoteResponse, Ride, Zone } from "../types";

interface RiderViewProps {
  token: string;
  zones: Zone[];
  drivers: Driver[];
  rides: Ride[];
  onRideChanged: () => void;
}

export function RiderView({
  token,
  zones,
  drivers,
  rides,
  onRideChanged,
}: RiderViewProps) {
  const [pickupCode, setPickupCode] = useState("BLR-KOR");
  const [dropoffCode, setDropoffCode] = useState("BLR-WFD");
  const [customPickup, setCustomPickup] = useState<{ lat: number; lng: number; label: string } | null>(null);
  const [customDropoff, setCustomDropoff] = useState<{ lat: number; lng: number; label: string } | null>(null);
  const [pinMode, setPinMode] = useState<"pickup" | "dropoff" | null>(null);

  const [selectedTier, setSelectedTier] = useState<"auto" | "mini" | "sedan" | "xl">("mini");
  const [quote, setQuote] = useState<QuoteResponse | null>(null);
  const [quoting, setQuoting] = useState(false);
  const [booking, setBooking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pickupZone = zones.find((z) => z.code === pickupCode) ?? zones[0];
  const dropoffZone = zones.find((z) => z.code === dropoffCode) ?? zones[2] ?? zones[0];

  const effectivePickup = customPickup ?? (pickupZone ? { lat: pickupZone.lat, lng: pickupZone.lng, label: pickupZone.name } : null);
  const effectiveDropoff = customDropoff ?? (dropoffZone ? { lat: dropoffZone.lat, lng: dropoffZone.lng, label: dropoffZone.name } : null);

  async function fetchQuote(pLat: number, pLng: number, dLat: number, dLng: number) {
    setQuoting(true);
    setError(null);
    try {
      const q = await apiClient.getQuote({
        pickup_lat: pLat,
        pickup_lng: pLng,
        dropoff_lat: dLat,
        dropoff_lng: dLng,
      });
      setQuote(q);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch quote");
    } finally {
      setQuoting(false);
    }
  }

  useEffect(() => {
    if (effectivePickup && effectiveDropoff) {
      void fetchQuote(
        effectivePickup.lat,
        effectivePickup.lng,
        effectiveDropoff.lat,
        effectiveDropoff.lng
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pickupCode, dropoffCode, customPickup?.lat, customPickup?.lng, customDropoff?.lat, customDropoff?.lng, zones.length]);

  const activeRide =
    rides.find((r) => !["COMPLETED", "CANCELLED"].includes(r.status)) ?? null;

  async function handleBookRide() {
    if (!effectivePickup || !effectiveDropoff) return;
    setBooking(true);
    setError(null);
    try {
      await apiClient.createRide(token, {
        pickup_lat: effectivePickup.lat,
        pickup_lng: effectivePickup.lng,
        dropoff_lat: effectiveDropoff.lat,
        dropoff_lng: effectiveDropoff.lng,
        pickup_label: effectivePickup.label,
        dropoff_label: effectiveDropoff.label,
        vehicle_type: selectedTier,
      });
      onRideChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to book ride");
    } finally {
      setBooking(false);
    }
  }

  async function handleCancelRide(rideId: number) {
    try {
      await apiClient.transitionRide(token, rideId, "CANCELLED");
      onRideChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel ride");
    }
  }

  function handleMapClick(lat: number, lng: number) {
    if (!pinMode) return;
    if (pinMode === "pickup") {
      setCustomPickup({ lat, lng, label: `Custom Pin (${lat.toFixed(3)}, ${lng.toFixed(3)})` });
    } else {
      setCustomDropoff({ lat, lng, label: `Custom Pin (${lat.toFixed(3)}, ${lng.toFixed(3)})` });
    }
    setPinMode(null);
  }

  return (
    <div className="grid-2">
      <div className="stack-sm">
        <div className="card">
          <div className="card-title">
            <span>Book a Bengaluru Ride</span>
            {quote && (
              <span
                className={`pill ${
                  quote.surge_multiplier >= 1.5
                    ? "pill-red"
                    : quote.surge_multiplier >= 1.2
                      ? "pill-amber"
                      : "pill-green"
                }`}
              >
                {quote.surge_multiplier.toFixed(2)}x Live Surge
              </span>
            )}
          </div>

          <div className="form-row">
            <label>Pickup Zone</label>
            <div className="row-wrap">
              <select
                className="select-input"
                style={{ flex: 1 }}
                value={pickupCode}
                onChange={(e) => {
                  setCustomPickup(null);
                  setPickupCode(e.target.value);
                }}
              >
                {zones.map((z) => (
                  <option key={z.code} value={z.code}>
                    {z.name} ({z.surge_multiplier.toFixed(2)}x)
                  </option>
                ))}
              </select>
              <button
                className={`btn ${pinMode === "pickup" ? "btn-primary" : "btn-secondary"}`}
                onClick={() => setPinMode(pinMode === "pickup" ? null : "pickup")}
                title="Drop custom pickup pin on map"
              >
                <MapPin size={14} /> {pinMode === "pickup" ? "Click Map..." : "Pin"}
              </button>
            </div>
          </div>

          <div className="form-row">
            <label>Dropoff Zone</label>
            <div className="row-wrap">
              <select
                className="select-input"
                style={{ flex: 1 }}
                value={dropoffCode}
                onChange={(e) => {
                  setCustomDropoff(null);
                  setDropoffCode(e.target.value);
                }}
              >
                {zones.map((z) => (
                  <option key={z.code} value={z.code}>
                    {z.name}
                  </option>
                ))}
              </select>
              <button
                className={`btn ${pinMode === "dropoff" ? "btn-blue" : "btn-secondary"}`}
                onClick={() => setPinMode(pinMode === "dropoff" ? null : "dropoff")}
                title="Drop custom dropoff pin on map"
              >
                <Navigation size={14} /> {pinMode === "dropoff" ? "Click Map..." : "Pin"}
              </button>
            </div>
          </div>

          {quote && (
            <>
              <div className="row-wrap muted" style={{ fontSize: 12, marginBottom: 6 }}>
                <span>Distance: <strong>{quote.distance_km} km</strong></span>
                <span>·</span>
                <span>ETA Duration: <strong>{quote.duration_min} min</strong></span>
                <span>·</span>
                <span>Supply/Demand: <strong>{quote.supply_demand_ratio.toFixed(2)}</strong></span>
              </div>

              <div className="tier-list">
                {quote.tiers.map((tier) => (
                  <div
                    key={tier.vehicle_type}
                    className={`tier-item ${selectedTier === tier.vehicle_type ? "selected" : ""}`}
                    onClick={() => setSelectedTier(tier.vehicle_type)}
                  >
                    <div>
                      <div style={{ fontWeight: 700, fontSize: 14 }}>
                        {tier.display_name}{" "}
                        <span className="muted" style={{ fontSize: 11, fontWeight: 500 }}>
                          ({tier.capacity} seats)
                        </span>
                      </div>
                      <div className="muted" style={{ fontSize: 12 }}>
                        {tier.eta_min} min away · {tier.available_drivers_nearby} nearby
                        {tier.nearest_driver_km !== null ? ` (${tier.nearest_driver_km} km)` : ""}
                      </div>
                    </div>
                    <div style={{ textAlign: "right" }}>
                      <div style={{ fontWeight: 800, fontSize: 16 }}>
                        ₹{tier.final_fare_inr.toFixed(0)}
                      </div>
                      {tier.surge_multiplier > 1.02 && (
                        <div className="muted" style={{ fontSize: 11, textDecoration: "line-through" }}>
                          ₹{tier.base_fare_inr.toFixed(0)}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}

          {error && <div className="pill pill-red" style={{ marginBottom: 10 }}>{error}</div>}

          <button
            className="btn btn-primary"
            style={{ width: "100%" }}
            disabled={quoting || booking || !effectivePickup || !effectiveDropoff || Boolean(activeRide)}
            onClick={() => void handleBookRide()}
          >
            {activeRide
              ? `Active Ride #${activeRide.id} (${activeRide.status})`
              : booking
                ? "Dispatching via Spatial Index..."
                : `Confirm ${selectedTier.toUpperCase()} Ride`}
          </button>
        </div>

        <CopilotPanel
          pickupZoneCode={pickupCode}
          dropoffZoneCode={dropoffCode}
          vehicleType={selectedTier}
          onApplySuggestion={(pCode, dCode, vType, suggestedQuote) => {
            setCustomPickup(null);
            setCustomDropoff(null);
            setPickupCode(pCode);
            setDropoffCode(dCode);
            setSelectedTier(vType);
            if (suggestedQuote) setQuote(suggestedQuote);
          }}
        />

        {quote && (
          <SurgeBreakdown
            surgeMultiplier={quote.surge_multiplier}
            modelRawUsd={quote.model_raw_usd}
            contributions={quote.feature_contributions}
          />
        )}
      </div>

      <div className="stack-sm">
        <div className="card" style={{ padding: 12 }}>
          <div className="card-title" style={{ marginBottom: 8 }}>
            <span>Live Bengaluru Dispatch Map</span>
            <span className="muted" style={{ fontSize: 12 }}>
              {pinMode ? `Click anywhere on Bengaluru map to place ${pinMode}` : `${drivers.filter((d) => d.is_available).length} available drivers online`}
            </span>
          </div>
          <BengaluruMap
            zones={zones}
            drivers={drivers}
            pickup={effectivePickup}
            dropoff={effectiveDropoff}
            activeRide={activeRide}
            onMapClick={handleMapClick}
            height={470}
          />
        </div>

        {activeRide && (
          <div className="card" style={{ borderColor: "var(--accent)" }}>
            <div className="card-title">
              <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <ShieldCheck size={16} color="#10b981" /> Active Ride #{activeRide.id}
              </span>
              <span className="pill pill-green">{activeRide.status}</span>
            </div>
            <div className="row-wrap" style={{ justifyContent: "space-between", fontSize: 13 }}>
              <div>
                <div>
                  <strong>{activeRide.pickup_label}</strong> → <strong>{activeRide.dropoff_label}</strong>
                </div>
                <div className="muted" style={{ marginTop: 4 }}>
                  {activeRide.driver
                    ? `Driver: ${activeRide.driver.name} · ${activeRide.driver.vehicle_number} (★ ${activeRide.driver.rating})`
                    : "Searching spatial grid for nearest driver..."}
                </div>
              </div>
              <div style={{ textAlign: "right" }}>
                <div style={{ fontWeight: 800, fontSize: 18 }}>
                  ₹{activeRide.final_fare_inr.toFixed(0)}
                </div>
                <button
                  className="btn btn-danger"
                  style={{ marginTop: 6, padding: "5px 10px", fontSize: 12 }}
                  onClick={() => void handleCancelRide(activeRide.id)}
                >
                  <XCircle size={13} /> Cancel Ride
                </button>
              </div>
            </div>
          </div>
        )}

        <div className="card">
          <div className="card-title">Recent Trips</div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Route</th>
                  <th>Tier</th>
                  <th>Fare</th>
                  <th>Surge</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {rides.slice(0, 6).map((r) => (
                  <tr key={r.id}>
                    <td>#{r.id}</td>
                    <td>{r.pickup_label} → {r.dropoff_label}</td>
                    <td>{r.vehicle_type.toUpperCase()}</td>
                    <td>₹{r.final_fare_inr.toFixed(0)}</td>
                    <td>{r.surge_multiplier.toFixed(2)}x</td>
                    <td><span className="pill pill-blue">{r.status}</span></td>
                  </tr>
                ))}
                {rides.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted">No trips yet — book a Bengaluru ride to see real-time dispatch!</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
