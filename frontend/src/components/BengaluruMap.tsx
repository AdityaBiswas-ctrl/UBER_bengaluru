import { useMemo } from "react";
import L from "leaflet";
import { Circle, MapContainer, Marker, Polyline, Popup, TileLayer, useMapEvents } from "react-leaflet";
import type { Driver, Ride, Zone } from "../types";

interface BengaluruMapProps {
  zones: Zone[];
  drivers: Driver[];
  pickup?: { lat: number; lng: number; label: string } | null;
  dropoff?: { lat: number; lng: number; label: string } | null;
  activeRide?: Ride | null;
  highlightDriverId?: number | null;
  onMapClick?: (lat: number, lng: number) => void;
  height?: number;
}

function makeBadgeIcon(label: string, bg: string, border = "#ffffff") {
  return L.divIcon({
    className: "custom-map-badge",
    html: `<div style="
      background:${bg};
      color:#081018;
      border:2px solid ${border};
      border-radius:999px;
      padding:2px 7px;
      font-size:10px;
      font-weight:800;
      white-space:nowrap;
      box-shadow:0 2px 8px rgba(0,0,0,0.45);
      transform:translate(-50%,-50%);
      display:inline-block;
    ">${label}</div>`,
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });
}

function MapClickHandler({ onMapClick }: { onMapClick?: (lat: number, lng: number) => void }) {
  useMapEvents({
    click(e) {
      if (onMapClick) {
        onMapClick(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
      }
    },
  });
  return null;
}

function surgeColor(surge: number): string {
  if (surge >= 1.65) return "#ef4444";
  if (surge >= 1.25) return "#f59e0b";
  return "#10b981";
}

export function BengaluruMap({
  zones,
  drivers,
  pickup,
  dropoff,
  activeRide,
  highlightDriverId,
  onMapClick,
  height = 520,
}: BengaluruMapProps) {
  const pickupIcon = useMemo(() => makeBadgeIcon("PICKUP", "#10b981"), []);
  const dropoffIcon = useMemo(() => makeBadgeIcon("DROP", "#3b82f6"), []);

  const routePositions = useMemo<[number, number][]>(() => {
    if (activeRide) {
      return [
        [activeRide.pickup_lat, activeRide.pickup_lng],
        [activeRide.dropoff_lat, activeRide.dropoff_lng],
      ];
    }
    if (pickup && dropoff) {
      return [
        [pickup.lat, pickup.lng],
        [dropoff.lat, dropoff.lng],
      ];
    }
    return [];
  }, [activeRide, pickup, dropoff]);

  return (
    <div className="map-frame" style={{ height }}>
      <MapContainer
        center={[12.9716, 77.6146]}
        zoom={11}
        style={{ height: "100%", width: "100%" }}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png"
        />
        <MapClickHandler onMapClick={onMapClick} />

        {zones.map((z) => {
          const color = surgeColor(z.surge_multiplier);
          return (
            <Circle
              key={z.code}
              center={[z.lat, z.lng]}
              radius={z.radius_km * 550}
              pathOptions={{
                color,
                fillColor: color,
                fillOpacity: 0.16,
                weight: 1.5,
              }}
            >
              <Popup>
                <div style={{ color: "#0f172a", minWidth: 170 }}>
                  <strong>{z.name}</strong> ({z.code})<br />
                  Surge: <strong>{z.surge_multiplier.toFixed(2)}x</strong><br />
                  Demand: {z.active_demand_count} · Drivers: {z.active_driver_count}<br />
                  Weather: {(z.weather_severity * 100).toFixed(0)}%
                </div>
              </Popup>
            </Circle>
          );
        })}

        {drivers.map((d) => {
          const isHighlighted = highlightDriverId === d.id || activeRide?.driver_id === d.id;
          const bg = isHighlighted ? "#f59e0b" : d.is_available ? "#e2e8f0" : "#94a3b8";
          const icon = makeBadgeIcon(
            `${d.vehicle_type.toUpperCase()}${isHighlighted ? " ★" : ""}`,
            bg,
            isHighlighted ? "#111827" : "#0f172a"
          );
          return (
            <Marker key={d.id} position={[d.current_lat, d.current_lng]} icon={icon}>
              <Popup>
                <div style={{ color: "#0f172a" }}>
                  <strong>{d.name}</strong> ({d.vehicle_number})<br />
                  Tier: {d.vehicle_type.toUpperCase()} · ★ {d.rating}<br />
                  Status: {d.is_available ? "Available" : "On Trip"}<br />
                  Grid Cell: <code>{d.grid_cell}</code>
                </div>
              </Popup>
            </Marker>
          );
        })}

        {pickup && (
          <Marker position={[pickup.lat, pickup.lng]} icon={pickupIcon}>
            <Popup>{pickup.label}</Popup>
          </Marker>
        )}

        {dropoff && (
          <Marker position={[dropoff.lat, dropoff.lng]} icon={dropoffIcon}>
            <Popup>{dropoff.label}</Popup>
          </Marker>
        )}

        {routePositions.length === 2 && (
          <Polyline
            positions={routePositions}
            pathOptions={{ color: "#10b981", weight: 4, dashArray: "8 6" }}
          />
        )}
      </MapContainer>
    </div>
  );
}
