# Uber Bengaluru

### Real-time ride-hailing, driver dispatch, dynamic pricing, and MLOps

Uber Bengaluru is a portfolio-scale ride-hailing application built around Bengaluru locations. It combines a React rider and driver experience, a FastAPI service, nearest-driver matching, a machine-learning-assisted fare estimate, live event updates, and an operations dashboard.

> **Scope:** This is an educational simulation, not an Uber product or a production-ready transportation service. Prices, ETAs, driver locations, demand, and weather are demonstrative. The training fares come from New York City taxi data; the model is calibrated by application logic for Bengaluru and is not trained on real Bengaluru ride-hailing fares.

## The problem

A fare-prediction script can estimate a price, but it does not demonstrate how the rest of a ride-hailing system works. Riders also need to request a trip and follow its status; drivers need to report their availability and location; and operators need visibility into demand, model performance, and data drift. Those parts depend on each other and are hard to evaluate in isolation.

## The solution

This project connects those concerns in one runnable application:

- A **Rider** view to choose pickup and drop-off points on a Bengaluru map, compare vehicle tiers, request a ride, and follow its lifecycle.
- A **Driver Simulator** to change a driver's availability and simulated GPS location and progress a matched ride.
- An **Operations and MLOps** view to inspect zone activity, simulate demand and weather changes, review pricing-model comparisons, and run a drift check.
- A **FastAPI backend** that serves the web application, persists application state, matches drivers, enforces ride transitions, and streams events.
- An **ML pipeline** that trains and evaluates candidate fare models and produces the model and supporting artifacts used by the pricing service.

## My contributions


- Structured the backend as FastAPI route, schema, model, and service modules, with JWT-based authentication and role-aware application flows.
- Implemented spatial-grid driver lookup with a min-heap for nearest-driver selection, a rolling demand window, and an explicit ride state machine.
- Added a reusable pricing feature schema, XGBoost training and model comparison with MLflow, model feature attributions, and Evidently-based drift reporting.
- Integrated a Kafka event stream with a local in-memory fallback, and exposed live updates to the frontend over WebSockets.
- Added Dockerfiles and a Docker Compose stack for the web app, backend, database, event broker, and MLflow UI, plus GitHub Actions checks for backend, frontend, and image builds.

## Key features

### Rider experience

- Browse Bengaluru pickup and drop-off locations on an interactive Leaflet/OpenStreetMap map.
- Request a fare quote for Auto, Mini, Sedan, and XL vehicle tiers.
- See an estimate informed by distance, estimated duration, time, zone demand, driver supply, weather, and airport-trip features.
- Sign in with a demo rider account or register an account, request rides, and follow ride status.
- View the pricing model's feature-contribution explanation when available.

### Driver simulator

- Sign in with a demo driver account.
- Toggle driver availability and update the simulated GPS position using the map.
- View and claim rides and advance a ride through allowed lifecycle states.
- Publish driver telemetry and ride events to the event pipeline.

### Operations and MLOps

- Inspect zone, ride, driver, and event summaries.
- Simulate a change in zone demand or weather to see its pricing impact.
- Compare the tracked fare-model experiments.
- Run a drift check and inspect its summary or generated HTML report.
- View the recent event feed and live updates.

### Dispatch, state, and event processing

- **Spatial dispatch:** `SpatialGridIndex` groups available drivers into geographic cells, searches outward across grid rings, and uses a min-heap to rank nearby matches.
- **Demand tracking:** `SlidingWindowDemandTracker` keeps recent zone demand in time-ordered deques, evicting expired events as new counts are requested.
- **Ride lifecycle:** `RideStateMachine` validates permitted state changes, including `REQUESTED`, `MATCHED`, `ARRIVING`, `IN_PROGRESS`, `COMPLETED`, and `CANCELLED`.
- **Event transport:** Kafka is used when configured and reachable. Local development can fall back to an in-process asynchronous queue.
- **Live client updates:** The backend broadcasts updates over `/ws/live`; the Docker frontend's Nginx configuration proxies WebSocket connections to FastAPI.

## Architecture

```text
Browser
  React + TypeScript + Leaflet + Recharts
        │
        ├── REST: /api/*
        └── WebSocket: /ws/live
                │
     Local development: Vite :5173 ─────────┐
     Docker: Nginx :3000 (static UI + proxy) ├── FastAPI :8000
                                             │
                     ┌───────────────────────┼──────────────────────────┐
                     │                       │                          │
                  MySQL 8             Kafka / queue              Pricing service
               SQLAlchemy ORM          event stream         XGBoost + MLflow
                     │                       │                          │
                     └───────────────────────┼──────────────────────────┘
                                             │
                                  Evidently drift reporting
                                  and optional LLM provider

Docker Compose also starts an MLflow tracking UI on :5000.
```

In local development, the backend defaults to SQLite and file-based MLflow tracking. The Compose stack uses MySQL, Kafka, and an MLflow tracking server. Kafka has an in-process fallback; the model artifacts are stored under `ml_pipeline/artifacts/`.

## Machine-learning data and results

The training pipeline uses the public **NYC TLC Green Taxi trip record for January 2024**. Ingestion cleans the source records, engineers the shared pricing features, and saves a sample for training. The included provenance records **56,551** raw rows, **52,122** valid rows after cleaning, and **25,000** saved rows. The checked-in model metadata describes a 20,000-row training split and a 5,000-row test split.

The model's target is the source trip fare (`fare_usd`). The application uses a separate Bengaluru vehicle-tier calibration layer to present estimates in INR; these results should not be read as an evaluation on Bengaluru fare data.

| Experiment | MAE | RMSE | R² | MAPE |
|---|---:|---:|---:|---:|
| Dummy Mean Baseline | 7.8062 | 11.7425 | -0.0008 | 55.64% |
| Scikit-learn Ridge | 1.0610 | 3.1860 | 0.9263 | 6.03% |
| XGBoost Standard | 1.0639 | 3.2848 | 0.9217 | 5.71% |
| **XGBoost Regularized (served)** | **1.0290** | **3.0746** | **0.9314** | **5.63%** |

These are the experiment values recorded in `ml_pipeline/artifacts/model_metadata.json`; retraining may produce different results depending on the downloaded source data and software versions.

## Project layout

The descriptions below explain why each project file or directory exists. Most generated caches, installed dependencies, local databases, secrets, and MLflow run folders are excluded from Git.

### Repository root

| Path | Purpose |
|---|---|
| `.env.example` | Template for local environment variables. Copy it to `.env` to override defaults; do not commit real credentials. |
| `.gitignore` | Excludes virtual environments, caches, local database files, secrets, MLflow runs, raw downloaded data, and frontend build output from Git. |
| `README.md` | Project overview, architecture, development instructions, and file guide. |
| `docker-compose.yml` | Starts the complete local Docker stack and persistent MySQL/MLflow volumes. |
| `pyproject.toml` | Shared pytest configuration, including the project import path and test directory. |
| `render.yaml` | Render Blueprint for a free FastAPI web service and React static site. |
| `start_dev.ps1` | Windows helper that prepares missing Python/model prerequisites and opens local backend and frontend development servers. |

### `.github/workflows/`

| Path | Purpose |
|---|---|
| `ci.yml` | GitHub Actions workflow for backend/ML tests against MySQL, frontend build, and backend/frontend Docker image builds. Runs on pushes and pull requests targeting `main` or `master`. |

### `backend/`

| Path | Purpose |
|---|---|
| `Dockerfile` | Builds the Python backend image with its runtime dependencies and starts Uvicorn. |
| `requirements.txt` | Python dependencies for the API, database, Kafka, pricing model, MLOps, and tests. |
| `app/main.py` | Creates the FastAPI application, registers routes and middleware, manages startup/shutdown, exposes health, and handles live WebSocket connections. |
| `app/api/` | HTTP endpoint modules, grouped by application domain. |
| `app/api/auth.py` | Registration, login, demo login, and current-user endpoints. |
| `app/api/copilot.py` | Natural-language Copilot endpoint. |
| `app/api/drivers.py` | Driver workspace, location, availability, and ride-claim endpoints. |
| `app/api/ops.py` | Operations overview, surge simulation, and drift-check/report endpoints. |
| `app/api/pricing.py` | Fare-quote endpoint. |
| `app/api/rides.py` | Rider ride listing, ride creation, and ride status-transition endpoints. |
| `app/api/zones.py` | Bengaluru zone listing endpoint. |
| `app/core/` | Cross-cutting backend configuration, persistence, and authentication helpers. |
| `app/core/auth.py` | Password hashing, token handling, and authentication/authorization dependencies. |
| `app/core/config.py` | Typed application settings with `.env` loading and development defaults. |
| `app/core/database.py` | SQLAlchemy engine, declarative base, session factory, and request-scoped database dependency. |
| `app/models/` | Database entity definitions. |
| `app/__init__.py`, `app/api/__init__.py`, `app/core/__init__.py`, `app/models/__init__.py`, `app/schemas/__init__.py`, `app/services/__init__.py` | Python package markers that let the backend modules be imported consistently. |
| `app/models/domain.py` | SQLAlchemy models for users, drivers, rides, and Bengaluru zones. |
| `app/schemas/` | API request and response data contracts. |
| `app/schemas/api.py` | Pydantic schemas used to validate and serialize API data. |
| `app/services/` | Reusable application and domain logic called by the route handlers. |
| `app/services/bengaluru_zones.py` | Zone definitions and geographic helper functions. |
| `app/services/genai_copilot.py` | Local Bengaluru-aware prompt handling and optional external LLM provider integration. |
| `app/services/kafka_pipeline.py` | Kafka producer/consumer pipeline, event feed, and asynchronous queue fallback. |
| `app/services/matching.py` | Spatial grid, nearest-driver search, min-heap selection, and rolling-window demand tracking. |
| `app/services/pricing_service.py` | Loads and serves the trained model, calculates calibrated vehicle-tier quotes, and prepares feature attributions. |
| `app/services/ride_state.py` | Allowed ride states and transition validation. |
| `app/services/seed.py` | Seeds initial zones and demo application data on backend startup. |
| `app/services/ws_manager.py` | Manages connected WebSocket clients and broadcasts live events. |
| `tests/` | Backend pytest configuration and regression tests. |
| `tests/__init__.py` | Marks the test directory as a Python package. |
| `tests/conftest.py` | Shared fixtures and test application setup. |
| `tests/test_auth_and_rides.py` | Tests for authentication and ride requests/lifecycle. |
| `tests/test_copilot_and_kafka.py` | Tests for the Copilot and event pipeline behavior. |
| `tests/test_matching_and_state.py` | Tests for driver matching and ride-state rules. |
| `tests/test_pricing_and_mlops.py` | Tests for fare estimates and MLOps endpoints. |

### `frontend/`

| Path | Purpose |
|---|---|
| `Dockerfile` | Multi-stage build: compiles the React app and packages its static files into Nginx. |
| `index.html` | Browser document into which the React application is mounted. |
| `nginx.conf` | Serves the single-page app and proxies API, health, and WebSocket traffic to FastAPI in Docker. |
| `package.json` | Frontend scripts and direct JavaScript/TypeScript dependencies. |
| `package-lock.json` | Locks the npm dependency tree for repeatable `npm ci` installs. |
| `tsconfig.json` | TypeScript configuration for the application. |
| `tsconfig.node.json` | TypeScript configuration for Node-based Vite configuration. |
| `vite.config.ts` | Vite development/build configuration. |
| `src/main.tsx` | React application entry point. |
| `src/App.tsx` | App shell, navigation, and top-level view composition. |
| `src/index.css` | Shared application styling. |
| `src/vite-env.d.ts` | Vite client type declarations. |
| `src/api/client.ts` | Typed frontend API client and WebSocket/HTML-report URL helpers. |
| `src/components/BengaluruMap.tsx` | Reusable Leaflet map for Bengaluru interactions. |
| `src/components/CopilotPanel.tsx` | GenAI Copilot interface. |
| `src/components/SurgeBreakdown.tsx` | Fare and pricing-attribution display. |
| `src/types/index.ts` | Shared TypeScript types for API and UI data. |
| `src/views/RiderView.tsx` | Rider booking, quotes, and ride-status interface. |
| `src/views/DriverView.tsx` | Driver simulator interface. |
| `src/views/OpsDashboardView.tsx` | Operations, surge, event, and MLOps dashboard. |

`frontend/node_modules/`, `frontend/dist/`, and `frontend/*.tsbuildinfo` are generated by npm and the build; they are ignored by Git.

### `ml_pipeline/`

| Path | Purpose |
|---|---|
| `__init__.py` | Makes the ML pipeline importable as a Python package. |
| `requirements.txt` | Dependencies for data processing, model training, experiment tracking, and drift monitoring. |
| `features.py` | Shared model feature names, feature labels, vehicle-tier calibration, and feature-building logic used by training and serving. |
| `ingest_real_data.py` | Downloads the public NYC TLC source and cleans/engineers data for model training. |
| `train.py` | Trains and compares baseline, Ridge, and XGBoost experiments; records metrics and model artifacts. |
| `drift_monitor.py` | Runs Evidently drift analysis and writes a report from reference and current feature data. |
| `artifacts/xgb_pricing_model.json` | XGBoost model artifact loaded by the backend pricing service. |
| `artifacts/model_metadata.json` | Dataset, training, experiment metrics, and feature-importance metadata. |
| `artifacts/reference_data.csv` | Reference feature sample used for drift checks. |
| `artifacts/latest_drift_report.html` | Generated by a drift check and served by the API; ignored by Git because it can be regenerated. |
| `artifacts/.gitkeep` | Keeps the artifact directory in Git if generated artifacts are absent. |
| `data/raw/.gitkeep` | Keeps the raw-data directory present; the downloaded Parquet file is ignored by Git. |
| `data/processed/real_trips_cleaned.csv` | Reproducible cleaned training data produced by ingestion; ignored by Git. |
| `data/processed/dataset_provenance.json` | Records source, row counts, target, features, and ingestion time. |
| `data/processed/.gitkeep` | Keeps the processed-data directory present when generated data is absent. |

The trained XGBoost model, its metadata, and the reference feature sample are retained because the running API needs them. Raw downloads, cleaned training output, generated drift HTML, TypeScript build metadata, and MLflow run history are reproducible and intentionally not committed. MLflow run history is written under `mlruns/` by default in local development.

## Run locally on your computer

### Prerequisites

- Git
- Python **3.11**
- Node.js **22** and npm
- Windows PowerShell, macOS Terminal, or a Linux shell

The committed pricing model means you can run the app without Docker, MySQL, Kafka, external LLM credentials, or retraining. The map uses OpenStreetMap tiles and needs internet access to load them.

### 1. Get the project

```bash
git clone https://github.com/AdityaBiswas-ctrl/UBER_bengaluru.git
cd UBER_bengaluru
```

Optional: copy `.env.example` to `.env` if you want to configure settings. Defaults are intended for local development. Before exposing the app beyond your own computer, set a private `SECRET_KEY` and replace all demo credentials.

### 2. Install backend dependencies

**Windows PowerShell:**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

**macOS/Linux:**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

### 3. Install frontend dependencies

Open another terminal at the project root:

```bash
cd frontend
npm ci
```

### 4. Start the API and frontend

Start the backend from the project root in one terminal:

**Windows PowerShell:**

```powershell
$env:PYTHONPATH = "."
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

**macOS/Linux** (with the virtual environment activated):

```bash
export PYTHONPATH=.
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Start Vite from `frontend/` in a second terminal:

```bash
npm run dev
```

Open:

- Frontend: <http://localhost:5173>
- API documentation: <http://localhost:8000/docs>
- Backend health: <http://localhost:8000/health>

The API uses SQLite by default, creates its tables, and seeds initial/demo data at startup. Kafka is optional for local use: if the local broker cannot be reached, events use the in-memory fallback.

### Demo accounts

The backend seeds these accounts and a sample driver fleet the first time it initializes an empty database:

| Role | Email | Password |
|---|---|---|
| Rider | `rider@uberblr.dev` | `Rider@123` |
| Driver | `driver@uberblr.dev` | `Driver@123` |
| Operations admin | `ops@uberblr.dev` | `Ops@123` |

These are public demo credentials for local use only. Never reuse them or the development secret in a deployed environment.

### Windows convenience script

From the project root, run:

```powershell
.\start_dev.ps1
```

The script creates `.venv` and installs backend requirements if they are missing, then starts the backend and Vite development server in separate PowerShell windows. If the checked-in pricing model is missing, it attempts data ingestion and training first.

## Optional: retrain the pricing model

This downloads the public January 2024 NYC TLC Green Taxi Parquet file; internet access and additional disk space are required. The raw Parquet is ignored by Git.

From the project root:

**Windows PowerShell:**

```powershell
$env:PYTHONPATH = "."
.\.venv\Scripts\python.exe ml_pipeline\ingest_real_data.py --max-rows 25000
.\.venv\Scripts\python.exe ml_pipeline\train.py
```

**macOS/Linux** (with the virtual environment activated):

```bash
export PYTHONPATH=.
python ml_pipeline/ingest_real_data.py --max-rows 25000
python ml_pipeline/train.py
```

Training writes the cleaned data and model artifacts and records experiment runs under `mlruns/`. The backend serves the model artifact at `ml_pipeline/artifacts/xgb_pricing_model.json`.

## Run the complete Docker stack

### Prerequisites

- Docker Desktop on Windows/macOS, or Docker Engine with the Compose plugin on Linux
- Docker daemon running

From the project root:

```bash
docker compose up --build
```

The first build downloads base images and Python/npm packages, so it may take a few minutes. Compose starts MySQL 8, Kafka, MLflow, FastAPI, and the Nginx-hosted frontend.

| Service | Local URL |
|---|---|
| Frontend | <http://localhost:3000> |
| FastAPI docs | <http://localhost:8000/docs> |
| Backend health | <http://localhost:8000/health> |
| MLflow UI | <http://localhost:5000> |

Run in the background with `docker compose up --build -d`. Inspect service state and logs with:

```bash
docker compose ps
docker compose logs -f backend
```

Stop the containers and preserve database and MLflow data:

```bash
docker compose down
```

To also delete the named database and MLflow volumes, use `docker compose down -v`. **This permanently removes the data stored in those volumes.**

> The Compose file contains demo-only local credentials and publishes service ports to the host. Do not expose this stack publicly as-is. Use unique secrets, restrict network access, and configure production database, broker, CORS, and authentication settings before deployment.

## Deploy on Render

The root `render.yaml` defines two Render services:

- `uber-bengaluru-api`: a Python 3.11.9 FastAPI web service, with a generated signing secret, local Copilot mode, Kafka disabled, and SQLite.
- `uber-bengaluru-web`: a static React/Vite site whose build uses the API URL and whose requests go directly to the API service.

Both services use Render's free plan. This configuration is intended for a public demo, not durable production data: the free web service can spin down when idle, which can cause a cold start, and its filesystem is ephemeral. SQLite accounts and rides can be lost when the service is replaced or redeployed. The `SECRET_KEY` is generated by Render and is not stored in this repository.

To authorize and deploy the Blueprint from your Render account:

1. Sign in to the [Render Dashboard](https://dashboard.render.com/).
2. Select **New + → Blueprint** and connect `AdityaBiswas-ctrl/UBER_bengaluru`.
3. Choose the `main` branch and review the resources from `render.yaml`.
4. Select **Deploy Blueprint** and wait for both services to finish deploying.
5. Open the `uber-bengaluru-web` static-site URL. The Blueprint uses `uber-bengaluru-web.onrender.com` and `uber-bengaluru-api.onrender.com` as the expected frontend and API hostnames. If Render assigns different hostnames, update `VITE_API_BASE_URL` on the static site and `CORS_ORIGINS` on the API, then redeploy.

After the Blueprint is linked, Render can automatically redeploy the services when changes are pushed to `main`. For durable user and ride data, replace the free SQLite demo configuration with a persistent database and an appropriate paid Render plan before using the app beyond a demonstration.

## Tests and builds

Run the backend tests from the project root:

**Windows PowerShell:**

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

**macOS/Linux** (with the virtual environment activated):

```bash
python -m pytest backend/tests -v
```

Build and type-check the frontend from `frontend/`:

```bash
npm ci
npm run build
```

## Continuous integration

`.github/workflows/ci.yml` runs on pushes and pull requests targeting `main` or `master`. Its jobs:

1. Install Python dependencies, ingest a bounded sample of NYC TLC data, train the ML experiments, and run backend tests against a MySQL 8 service.
2. Install frontend dependencies and run the TypeScript/Vite production build.
3. Build the backend and frontend Docker images without publishing them to a registry.

Check the **Actions** tab of the GitHub repository for run status and logs. A local commit or Docker build does not itself run GitHub Actions; a push to a configured branch or a pull request is required.

## Environment variables

Settings are defined in `backend/app/core/config.py` and documented in `.env.example`.

| Variable | Purpose | Local default |
|---|---|---|
| `APP_ENV` | Environment label. | `development` |
| `SECRET_KEY` | Signing key for access tokens. Use a private random value outside local development. | Demo-only value |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime in minutes. | `720` |
| `DATABASE_URL` | SQLAlchemy connection string. | SQLite database in the project directory |
| `KAFKA_BOOTSTRAP_SERVERS` | Kafka broker address. | `localhost:9092` |
| `KAFKA_ENABLED` | Enables Kafka connection attempts; fallback is used if unavailable. | `true` |
| `MLFLOW_TRACKING_URI` | MLflow tracking store/server URL. | Local `mlruns/` directory |
| `LLM_PROVIDER` | Copilot mode: `local`, `gemini`, `openai`, or `anthropic`. | `local` |
| `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | Optional provider credentials; leave blank when using local mode. | Empty |
| `LLM_MODEL` | Optional provider-specific model selection. | Empty |
| `VITE_API_BASE_URL` | Optional frontend API base URL; leave empty to use same-origin relative requests and the Vite/Nginx proxy. | Empty in code; `.env.example` shows the direct local API URL |

The Docker Compose file supplies service-to-service database, broker, and MLflow addresses for its isolated network.

## Limitations

- This is a local demonstration; it does not connect to Uber services, payment providers, real driver GPS, or a production dispatch network.
- NYC TLC trips are the public source for model training. Bengaluru fares are simulated using local vehicle-tier calibration, not verified market rates.
- Driver GPS, ride progression, weather, and surge inputs are simulated by the user interface.
- The Compose setup is for local development and demonstration, not hardened production deployment.
- The local Copilot mode uses deterministic application logic; using an external LLM provider requires your own API key and network access.

## Resume-ready project summary

**Uber Bengaluru — Real-Time Ride-Hailing & Dynamic Pricing Platform**

*Python · FastAPI · React · TypeScript · Leaflet · Apache Kafka · XGBoost · MLflow · Evidently AI · Docker · GitHub Actions*

- Built a full-stack Bengaluru ride-hailing demo with rider, driver-simulator, and MLOps dashboards; JWT authentication, live WebSocket updates, and spatial-grid/min-heap nearest-driver dispatch. **Live demo:** [uber-bengaluru-web.onrender.com](https://uber-bengaluru-web.onrender.com/).
- Trained and compared four fare models using a 25,000-trip sample from the public NYC TLC Green Taxi January 2024 dataset. The served regularized XGBoost model achieved **MAE 1.0290, RMSE 3.0746, and R² 0.9314** on the held-out test split; the application calibrates estimates to simulated Bengaluru INR vehicle tiers.
- Added Kafka event streaming with an in-memory fallback, MLflow experiment tracking, Evidently drift reports, and a local Docker Compose stack. GitHub Actions tests the backend against MySQL, builds the frontend, and builds both Docker images.

## Technology

**Python · FastAPI · SQLAlchemy · SQLite/MySQL · JWT · Kafka · XGBoost · scikit-learn · MLflow · Evidently · React · TypeScript · Leaflet · Recharts · Nginx · Docker Compose · GitHub Actions**
