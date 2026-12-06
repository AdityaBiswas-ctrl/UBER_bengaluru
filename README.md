# Uber Bengaluru

A full-stack ride-hailing simulation for Bengaluru with rider booking, driver dispatch, dynamic pricing, live events, and MLOps monitoring.

**Live demo:** [https://uber-bengaluru-web.onrender.com](https://uber-bengaluru-web.onrender.com/)

> This is an educational simulation, not an Uber product or production transportation service. Driver locations, rides, demand, weather, and Bengaluru fare estimates are simulated.

## Project Overview

Uber Bengaluru combines a React interface with a FastAPI backend to demonstrate a complete ride-hailing workflow:

- Riders can view Bengaluru locations on a map, compare vehicle tiers, request quotes, and track rides.
- Drivers can update availability and location, accept rides, and advance the ride lifecycle.
- Operators can monitor rides and zones, adjust demand or weather inputs, compare pricing models, and review drift reports.
- The backend streams live updates and provides authentication, persistence, dispatch, pricing, and ride state management.

## Key Contributions

- Built REST APIs and JWT-based authentication with FastAPI and SQLAlchemy.
- Implemented spatial-grid driver matching and nearest-driver selection using a min-heap.
- Designed explicit ride lifecycle transitions for requested, matched, arriving, in-progress, completed, and cancelled rides.
- Trained and compared fare models using a 25,000-trip public NYC TLC Green Taxi sample.
- Integrated MLflow, Evidently, Kafka event streaming, WebSockets, Docker Compose, and GitHub Actions.

## Architecture

```text
React + TypeScript
        |
        | REST / WebSocket
        v
FastAPI + SQLAlchemy
        |
        +-- SQLite / MySQL
        +-- Kafka / in-memory events
        +-- XGBoost pricing service
        +-- MLflow / Evidently
```

## Machine Learning

The pricing pipeline uses the January 2024 public NYC TLC Green Taxi dataset. It trains a baseline, Ridge regression, standard XGBoost, and regularized XGBoost model.

| Model | MAE | RMSE | R2 |
|---|---:|---:|---:|
| Dummy Mean Baseline | 7.8062 | 11.7425 | -0.0008 |
| Ridge | 1.0610 | 3.1860 | 0.9263 |
| XGBoost Standard | 1.0639 | 3.2848 | 0.9217 |
| **XGBoost Regularized** | **1.0290** | **3.0746** | **0.9314** |

The serving model is evaluated on the held-out NYC trip split, not real Bengaluru fares. Bengaluru INR estimates are created through a separate simulated vehicle-tier calibration layer.

## Technology

**Backend:** Python, FastAPI, SQLAlchemy, SQLite, MySQL, JWT, Pydantic

**Frontend:** React, TypeScript, Vite, Leaflet, Recharts

**ML/Ops:** XGBoost, scikit-learn, MLflow, Evidently, Kafka, Docker, Docker Compose, GitHub Actions

## Running Locally

### Backend

```bash
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
$env:PYTHONPATH = "."
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs).

### Docker

```bash
docker compose up --build
```

The Compose stack starts MySQL, Kafka, MLflow, FastAPI, and the React frontend.

## Testing

```bash
.\.venv\Scripts\python.exe -m pytest backend\tests -v
cd frontend
npm run build
```
