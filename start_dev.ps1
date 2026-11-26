Write-Host "Starting Uber Bengaluru Full-Stack Dev Environment..." -ForegroundColor Green

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating Python virtual environment and installing dependencies..."
    python -m venv .venv
    .\.venv\Scripts\pip.exe install -r backend\requirements.txt
}

if (-not (Test-Path "ml_pipeline\artifacts\xgb_pricing_model.json")) {
    Write-Host "Running real-data ingestion and MLflow XGBoost training..."
    $env:PYTHONPATH = "."
    .\.venv\Scripts\python.exe ml_pipeline\ingest_real_data.py --max-rows 25000
    .\.venv\Scripts\python.exe ml_pipeline\train.py
}

Write-Host "Launching FastAPI backend on http://localhost:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:PYTHONPATH='.'; .\.venv\Scripts\uvicorn.exe backend.app.main:app --reload --port 8000"

Write-Host "Launching React/TypeScript frontend on http://localhost:5173 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd frontend; npm run dev"
