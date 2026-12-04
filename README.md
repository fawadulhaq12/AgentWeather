# AgentWeather

10Pearls internship project — 24-hour weather and air-quality forecasting for Islamabad, Pakistan.

**Status:** Starter scaffold only. Data collection, model training, agents, monitoring, CI/CD and deployment still need implementation. No live forecasts are available.

## Local setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Use Python 3.11 as a starting point and verify dependency compatibility before pinning versions. Populate `.env` with your own API credentials. Never commit `.env`.

## Preview dashboard

```powershell
streamlit run dashboard/app.py
```

## Implementation order

1. Ingestion and historical backfill
2. Cleaning, EDA, features and targets
3. Hopsworks feature storage
4. Baseline, SARIMAX, Random Forest and LSTM
5. Evaluation, explainability and model registry
6. Four LangGraph agents and persistent state
7. Logging, drift detection and retraining
8. Dashboard, automated tests and GitHub Actions
9. Deployment and project report

## Live dashboard

Pending deployment.

## Project report

See [reports/project_report.md](reports/project_report.md).
