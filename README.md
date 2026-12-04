# AgentWeather

10Pearls internship project — 24-hour weather and air-quality forecasting for Islamabad, Pakistan.

**Status:** Provider ingestion, historical adapters and offline contract tests are implemented. The feature pipeline, trained forecasting models, agents, monitoring, automation and deployment are pending.

## Local setup (Windows PowerShell)

```powershell
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m pip check
```

Use Python 3.11 as a starting point and verify dependency compatibility before pinning versions. If `venv\Scripts\python.exe` already reports Python 3.11, start with the dependency install command. Use the explicit environment interpreter to avoid picking up another project's Python from PATH.

If `.env` is missing, copy `.env.example` to `.env`. Populate credentials when testing the corresponding integrations. Never commit `.env`.

See [project requirements](PROJECT_REQUIREMENTS.md) and the [implementation checklist](IMPLEMENTATION_PLAN.md).

## Ingestion diagnostics

Run the status check first. It shows setting names and presence only. Provider probes are opt-in and report parsed row counts and quality flags without writing data or displaying credentials.

```powershell
.\venv\Scripts\python.exe -m src.ingestion.diagnostics
.\venv\Scripts\python.exe -m src.ingestion.diagnostics openmeteo
.\venv\Scripts\python.exe -m src.ingestion.diagnostics history
.\venv\Scripts\python.exe -m pytest -q
```

| Platform | Local `.env` settings | Check |
| --- | --- | --- |
| [OpenWeather API keys](https://home.openweathermap.org/api_keys) | Create an API key and set `OPENWEATHER_API_KEY`. | Run `python -m src.ingestion.diagnostics openweather` with the local interpreter. |
| [AQICN token page](https://aqicn.org/data-platform/token/) | Request the WAQI API token and set `AQICN_API_KEY`. | Run `python -m src.ingestion.diagnostics aqicn` with the local interpreter. |
| [Hopsworks project API keys](https://docs.hopsworks.ai/4.6/user_guides/projects/api_key/create_api_key/) | Create a scoped project API key and set `HOPSWORKS_API_KEY` and `HOPSWORKS_PROJECT`. | Run the status check. Authentication testing belongs to the feature-store phase. |
| [GroqCloud API Keys](https://console.groq.com/keys) | Create a project API key and set `GROQ_API_KEY` and `GROQ_MODEL` using a model enabled in your project. | Run the status check. Authentication testing belongs to the agent phase. |

See the [provider terms and schema notes](reports/data_sources.md) before storing or publishing provider data. Keep HTTP wire-level debugging disabled for requests with query-string credentials.

## Preview dashboard

```powershell
.\venv\Scripts\python.exe -m streamlit run dashboard/app.py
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
