# AgentWeather

10Pearls internship project — 24-hour weather and air-quality forecasting for Islamabad, Pakistan.

**Status:** The local pipeline has passed independent verification. Hosted acceptance and public deployment remain open. Model scores measure agreement with ERA5 and CAMS modeled references. See the [final project audit](reports/final_project_audit.md).

## Local setup (Windows PowerShell)

```powershell
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m pip check
```

The pinned dependencies were verified with Python 3.11.9 on Windows. Use the explicit environment interpreter to avoid picking up another project's Python from PATH.

If `.env` is missing, copy `.env.example` to `.env`. Populate credentials when testing the corresponding integrations. Never commit `.env`.

See [project requirements](PROJECT_REQUIREMENTS.md) and the [implementation checklist](IMPLEMENTATION_PLAN.md).

## Ingestion diagnostics

Run the status check first. It shows setting names and presence only. Live diagnostics report credential presence, connectivity, authentication, elapsed time, data availability and corrective actions. The `all` command checks all five providers and exits nonzero if a required check fails or is skipped. Individual probes remain available.

```powershell
.\venv\Scripts\python.exe -m src.ingestion.diagnostics
.\venv\Scripts\python.exe -m src.ingestion.diagnostics all
.\venv\Scripts\python.exe -m src.ingestion.diagnostics openweather
.\venv\Scripts\python.exe -m src.ingestion.diagnostics aqicn
.\venv\Scripts\python.exe -m src.ingestion.diagnostics hopsworks
.\venv\Scripts\python.exe -m src.ingestion.diagnostics groq --list-models
.\venv\Scripts\python.exe -m src.ingestion.diagnostics openmeteo
.\venv\Scripts\python.exe -m src.ingestion.diagnostics history
.\venv\Scripts\python.exe -m pytest -q
```

| Platform | Local `.env` settings | Check |
| --- | --- | --- |
| [OpenWeather API keys](https://home.openweathermap.org/api_keys) | Sign in, verify your email if requested, then use **Generate** in API keys. Set `OPENWEATHER_API_KEY`. Use the free current weather and air pollution endpoints. | `openweather`. A 401 can mean the key is still activating or invalid. Missing hourly rain can be a valid provider response. |
| [AQICN token page](https://aqicn.org/data-platform/token/) | Submit the free token request and follow its email confirmation link. Set `AQICN_API_KEY`. | `aqicn`. The probe checks numeric AQI presence, station ID and timestamp freshness in memory. |
| [Hopsworks Free](https://app.hopsworks.ai/) | Use **Start Free**, create `agentweather` if available, then go to **Account Settings → API Keys → New API key**. Set `HOPSWORKS_API_KEY`, `HOPSWORKS_PROJECT` and `HOPSWORKS_HOST` (the project cluster DNS hostname, without a scheme or path). `HOPSWORKS_PORT` defaults to 443. | `hopsworks` authenticates to the project, lists Feature Store metadata and reads Model Registry metadata. Write access needs a separate acceptance test. |
| [GroqCloud API Keys](https://console.groq.com/keys) | On the Free plan, choose **Create API Key** and set `GROQ_API_KEY`. `GROQ_MODEL` defaults to `openai/gpt-oss-20b`. If that model is unavailable to the project, pick an enabled text model from the authenticated list and set `GROQ_MODEL`. | `groq --list-models` retrieves enabled model IDs and sends a one-word acknowledgement prompt with the selected model. |

For Hopsworks, the Python client guide lists `PROJECT`, `FEATURESTORE`, `JOB` and `KAFKA`. Model registration also needs `MODELREGISTRY`, and artifact uploads need the applicable dataset-write access. Select the required scopes and have a project administrator confirm the role can perform those writes. The read-only probes create no feature groups, model versions or training jobs. [Hopsworks Python integration](https://docs.hopsworks.ai/5.1/user_guides/integrations/python/), [API key scopes](https://docs.hopsworks.ai/dev/user_guides/projects/api_key/api_key_scopes/)

See the [provider terms and schema notes](reports/data_sources.md) before storing or publishing provider data. Keep HTTP wire-level debugging disabled for requests with query-string credentials.

## Historical backfill and EDA

```powershell
.\venv\Scripts\python.exe -m pipelines.backfill_pipeline --start 2024-12-01 --end 2026-11-28
.\venv\Scripts\python.exe -m pipelines.backfill_pipeline --start 2024-12-01 --end 2026-11-28 --process-only
```

The first command resumes missing source-days and prepares Parquet outputs. The second processes existing captures offline. Start and end are inclusive UTC dates. Location is configurable with `--city`, `--city-id`, `--latitude` and `--longitude` or the environment template. ERA5 uses a configurable publication delay.

For the audited Islamabad window, raw data are under `data/raw/24e3581f31b1950b/` and processed data under `data/processed/24e3581f31b1950b/2024-12-01_2026-11-28/`. Run notebooks [01_data_exploration](notebooks/01_data_exploration.ipynb) and [02_eda](notebooks/02_eda.ipynb) to recreate the figures and dashboard summaries under `artifacts/eda/`. Set `EDA_START` and `EDA_END` to reuse the notebooks for a different prepared window.

See [historical coverage](reports/historical_coverage.md) for the observed API availability and [the project report](reports/project_report.md) for preprocessing, target definitions and limitations.

## Point-in-time features

```powershell
.\venv\Scripts\python.exe -m pipelines.feature_pipeline --capture
.\venv\Scripts\python.exe -m pipelines.feature_pipeline
```

The first command collects one immutable keyless weather and CAMS forecast snapshot per source and capture hour and builds a serving row. The second rebuilds the latest closed UTC hour from local snapshots. Use `--origin` with a whole-hour timestamp and offset to replay an origin. The upcoming hour is a preview, and ingesting a forecast never changes its provider valid time or substitutes for a historical observation.

Both historical replay and live inference use the same versioned Parquet contract. Review [notebook 03](notebooks/03_feature_engineering.ipynb) for the predictor count, feature availability, schema comparison and label audit. The historical package contains reference labels, while usable training inputs must come from eligible prospective snapshots or a compatible as-issued archive. Local Parquet is a development adapter. Hopsworks remains required for final deployment.

## Offline training readiness

```powershell
.\venv\Scripts\python.exe -m pipelines.archive_backfill --start 2026-05-13 --end 2026-11-27
.\venv\Scripts\python.exe -m pipelines.prepare_training --smoke
.\venv\Scripts\python.exe -m pipelines.collect_snapshots
```

The backfill reuses IFS cache files and leaves the ERA5/CAMS archive untouched. If Open-Meteo returns an empty run, the command records the date and returns a nonzero status while retaining usable captures. The preparation command builds a labeled, offline IFS weather cohort and an independent calendar-only reference cohort. It stores Parquet tables and `readiness.json` under `training_v1/` inside the prepared history folder. `--smoke` runs only a frozen weekly baseline and a fixed Ridge check for temperature. These scores describe modeled-reference accuracy.

The local Windows task `AgentWeatherHourlySnapshots` runs at minute 50 of each hour with the current user signed in and the machine available. Its snapshots and per-source JSONL log are under `data/raw/<location-id>/forecast_snapshots/`. The [registration script](pipelines/register_hourly_snapshots.ps1) is available for another Windows installation. The planner's weather benchmark uses explicit IFS cycles. The existing best-match feed stays a separate product. If an IFS run is late, the collector records the failure instead of substituting a different run. See the [predictor coverage report](reports/predictor_coverage.md) for the versioned cohort, release assumption and pending ADS authorization.

## Run the local forecast and dashboard

Prepare the cached historical reference and calendar training table using the commands above. With the existing audited dates and city, run:

```powershell
.\venv\Scripts\python.exe -m pipelines.training_pipeline --epochs 5
$ModelVersion = (Get-ChildItem artifacts/registry -Directory |
    Where-Object { Test-Path (Join-Path $_.FullName 'manifest.json') } |
    Sort-Object Name | Select-Object -Last 1).Name
.\venv\Scripts\python.exe -m src.models.explainability $ModelVersion
.\venv\Scripts\python.exe -m pipelines.inference_pipeline --promote $ModelVersion
.\venv\Scripts\python.exe -m pipelines.cloud_pipeline hourly --local
.\venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
```

Open the local dashboard at `http://127.0.0.1:8501`. You can skip training and choose an existing model version in `$ModelVersion` when its artifacts are available. The hourly command fetches permitted provider data and executes the agents against local storage. Evaluation, fitted artifacts and SHAP live under `artifacts/registry/<MODEL_VERSION>/`. The four agents write forecasts, alerts, reports, decisions and drift results under `artifacts/ledger/`. View the executed [model experiments notebook](notebooks/04_model_experiments.ipynb) for comparison on common holdouts.

The active reference benchmark uses known-ahead calendar features. The richer weather and AQI features need compatible serving vintages and prospective validation before promotion. All nine public series have forecasts at leads 1–24, including rain probability and circular wind direction.

## Live dashboard

Dashboard work follows the [AgentWeather design system](DESIGN_SYSTEM.md). Run Streamlit from the project root to load the native theme in `.streamlit/config.toml`.

The numerical IFS challenger and rain models are evaluated separately from the serving registry. With the prepared backfill and audited calendar artifact available, run:

```powershell
.\venv\Scripts\python.exe -m pipelines.weather_benchmark
.\venv\Scripts\python.exe -m pipelines.shadow_forecast
```

Use `--reuse` to score the saved numerical models without refitting. The local collector also saves shadow issues when the completed benchmark manifest is available and the captured IFS run satisfies the issuance cutoff. The Analytics tab shows the frozen test results and rain precision–recall curves. Advisory windows group adjacent forecast hours. See the [measured results](reports/project_report.md#final-improvement-experiment).

Public deployment awaits authorization and Hopsworks acceptance. See the [deployment runbook](reports/deployment.md) and [service costs](reports/service_costs.md).

## Project report

See the [project report](reports/project_report.md), [assignment verification matrix](reports/assignment_traceability.md) and [interview preparation](reports/interview_preparation.md).
