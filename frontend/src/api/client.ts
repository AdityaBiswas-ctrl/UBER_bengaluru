import type {
  AuthResponse,
  CopilotResponse,
  DriftReport,
  Driver,
  DriverWorkspace,
  OpsOverview,
  QuoteResponse,
  Ride,
  UserRole,
  Zone,
} from "../types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "";

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) {
        detail = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail);
      }
    } catch {
      // keep default detail
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const apiClient = {
  demoLogin(role: UserRole) {
    return request<AuthResponse>("/api/auth/demo-login", {
      method: "POST",
      body: JSON.stringify({ role }),
    });
  },
  login(email: string, password: string) {
    return request<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },
  register(email: string, name: string, password: string, role: UserRole) {
    return request<AuthResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, name, password, role }),
    });
  },
  getZones() {
    return request<Zone[]>("/api/zones");
  },
  getDrivers() {
    return request<Driver[]>("/api/drivers");
  },
  getQuote(payload: {
    pickup_lat: number;
    pickup_lng: number;
    dropoff_lat: number;
    dropoff_lng: number;
    hour_of_day?: number;
    weather_severity?: number;
  }) {
    return request<QuoteResponse>("/api/pricing/quote", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  getRides(token: string) {
    return request<Ride[]>("/api/rides", {}, token);
  },
  createRide(
    token: string,
    payload: {
      pickup_lat: number;
      pickup_lng: number;
      dropoff_lat: number;
      dropoff_lng: number;
      pickup_label: string;
      dropoff_label: string;
      vehicle_type: string;
      weather_severity?: number;
    }
  ) {
    return request<Ride>(
      "/api/rides",
      { method: "POST", body: JSON.stringify(payload) },
      token
    );
  },
  transitionRide(token: string, rideId: number, targetStatus: string) {
    return request<Ride>(
      `/api/rides/${rideId}/transition`,
      { method: "POST", body: JSON.stringify({ target_status: targetStatus }) },
      token
    );
  },
  getDriverWorkspace(token: string) {
    return request<DriverWorkspace>("/api/drivers/me", {}, token);
  },
  updateDriverLocation(token: string, lat: number, lng: number) {
    return request<Driver>(
      "/api/drivers/me/location",
      { method: "PATCH", body: JSON.stringify({ lat, lng }) },
      token
    );
  },
  updateDriverAvailability(token: string, is_available: boolean) {
    return request<Driver>(
      "/api/drivers/me/availability",
      { method: "PATCH", body: JSON.stringify({ is_available }) },
      token
    );
  },
  claimRideAsDemoDriver(token: string, rideId: number) {
    return request<Ride>(`/api/drivers/claim-active/${rideId}`, { method: "POST" }, token);
  },
  getOpsOverview() {
    return request<OpsOverview>("/api/ops/overview");
  },
  simulateSurge(zone_code: string, demand_delta: number, weather_severity?: number) {
    return request<Zone>("/api/ops/simulate-surge", {
      method: "POST",
      body: JSON.stringify({ zone_code, demand_delta, weather_severity }),
    });
  },
  runDriftCheck(inject_shift: boolean, sample_size = 250) {
    return request<DriftReport>("/api/ops/drift/run", {
      method: "POST",
      body: JSON.stringify({ inject_shift, sample_size }),
    });
  },
  askCopilot(payload: {
    prompt: string;
    pickup_zone_code?: string;
    dropoff_zone_code?: string;
    vehicle_type?: string;
  }) {
    return request<CopilotResponse>("/api/copilot/ask", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  wsUrl(): string {
    if (API_BASE) {
      return API_BASE.replace(/^http/, "ws") + "/ws/live";
    }
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.host}/ws/live`;
  },
  driftHtmlUrl(): string {
    return `${API_BASE}/api/ops/drift/html`;
  },
};
