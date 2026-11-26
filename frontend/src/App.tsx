import { useCallback, useEffect, useState } from "react";
import { Activity, Car, Navigation, Wifi } from "lucide-react";
import { apiClient } from "./api/client";
import type { Driver, Ride, User, UserRole, Zone } from "./types";
import { DriverView } from "./views/DriverView";
import { OpsDashboardView } from "./views/OpsDashboardView";
import { RiderView } from "./views/RiderView";

type ActiveTab = "rider" | "driver" | "ops";

const TAB_TO_ROLE: Record<ActiveTab, UserRole> = {
  rider: "rider",
  driver: "driver",
  ops: "admin",
};

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("rider");
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [zones, setZones] = useState<Zone[]>([]);
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [rides, setRides] = useState<Ride[]>([]);
  const [wsConnected, setWsConnected] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);

  const refreshMarket = useCallback(async (authToken?: string | null) => {
    try {
      const [zData, dData] = await Promise.all([apiClient.getZones(), apiClient.getDrivers()]);
      setZones(zData);
      setDrivers(dData);
      const t = authToken ?? token;
      if (t) {
        const rData = await apiClient.getRides(t);
        setRides(rData);
      }
    } catch (err) {
      setBootError(err instanceof Error ? err.message : "Backend API unavailable");
    }
  }, [token]);

  const switchRoleAndTab = useCallback(async (tab: ActiveTab) => {
    setActiveTab(tab);
    setBootError(null);
    try {
      const auth = await apiClient.demoLogin(TAB_TO_ROLE[tab]);
      setToken(auth.access_token);
      setUser(auth.user);
      await refreshMarket(auth.access_token);
    } catch (err) {
      setBootError(err instanceof Error ? err.message : "Failed to switch role");
    }
  }, [refreshMarket]);

  useEffect(() => {
    void switchRoleAndTab("rider");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(apiClient.wsUrl());
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onmessage = () => {
        void refreshMarket();
      };
    } catch {
      setWsConnected(false);
    }
    return () => {
      if (ws) ws.close();
    };
  }, [refreshMarket]);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-badge">UB</div>
          <div>
            <h1 className="brand-title">Uber Bengaluru · Dynamic Pricing & Dispatch</h1>
            <p className="brand-sub">
              FastAPI · MySQL · Kafka · XGBoost · MLflow · Evidently AI · GenAI Copilot
            </p>
          </div>
        </div>

        <nav className="nav-tabs">
          <button
            className={`nav-tab ${activeTab === "rider" ? "active" : ""}`}
            onClick={() => void switchRoleAndTab("rider")}
          >
            <Navigation size={15} /> Rider App
          </button>
          <button
            className={`nav-tab ${activeTab === "driver" ? "active" : ""}`}
            onClick={() => void switchRoleAndTab("driver")}
          >
            <Car size={15} /> Driver Simulator
          </button>
          <button
            className={`nav-tab ${activeTab === "ops" ? "active" : ""}`}
            onClick={() => void switchRoleAndTab("ops")}
          >
            <Activity size={15} /> MLOps & Surge Center
          </button>
        </nav>

        <div className="row-wrap">
          <span className={`pill ${wsConnected ? "pill-green" : "pill-amber"}`}>
            <Wifi size={12} /> {wsConnected ? "Live WS" : "Polling"}
          </span>
          {user && (
            <span className="pill pill-blue">
              JWT: {user.name} ({user.role})
            </span>
          )}
        </div>
      </header>

      <main className="main-content">
        {bootError && (
          <div className="card" style={{ marginBottom: 16, borderColor: "var(--red)" }}>
            <strong>Connection Notice:</strong> {bootError}
          </div>
        )}

        {activeTab === "rider" && token && (
          <RiderView
            token={token}
            zones={zones}
            drivers={drivers}
            rides={rides}
            onRideChanged={() => void refreshMarket()}
          />
        )}

        {activeTab === "driver" && token && (
          <DriverView
            token={token}
            zones={zones}
            drivers={drivers}
            allRides={rides}
            onUpdated={() => void refreshMarket()}
          />
        )}

        {activeTab === "ops" && (
          <OpsDashboardView onZonesUpdated={() => void refreshMarket()} />
        )}
      </main>
    </div>
  );
}

export default App;
