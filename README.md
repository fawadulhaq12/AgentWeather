# AgentWeather

AgentWeather is a 10Pearls internship project that produces 24 hourly weather and air-quality forecasts for Islamabad, Pakistan. It combines point-in-time data engineering, reproducible machine learning experiments, and a Streamlit dashboard for forecasts, advisories, and model monitoring.

## How it works

1. **Ingest and align.** Weather and air-quality feeds are normalized to UTC with provider and receipt-time metadata. The dashboard displays times in Asia/Karachi.
2. **Train and evaluate.** SARIMAX, Random Forest, and LSTM are compared on chronological holdouts with 24-hour boundary purges and baseline forecasts. Promotion uses comparable validation results. The active configuration uses calendar features. Numerical IFS models run separately as experimental challengers.
3. **Forecast and monitor.** A four-node LangGraph workflow generates forecasts, evaluates deterministic alert rules, produces grounded reports with a fallback, and monitors drift. The Forecast Ledger records issues, verification status, and agent activity.
4. **Explore and explain.** The seven-tab dashboard presents forecasts, data analysis, model comparisons, TreeSHAP explanations, advisories, and operational logs. Its visual standards are in the [design system](DESIGN_SYSTEM.md).

## Verification and limitations

The local pipeline produced **216 forecast values across nine series and 24 horizons**. The [published Linux CI run](https://github.com/fawadulhaq12/AgentWeather/actions/runs/47511584190) passed **112 tests** on commit `3fedba2`. Hopsworks write and read acceptance, authenticated providers, hosted forecast and training workflows, and a public dashboard URL remain pending.

Reported model scores measure agreement with ERA5 and CAMS modeled references. Independent station validation and mature prospective shadow outcomes remain open. Advisories screen forecast values against project thresholds. See the [project report](reports/project_report.md) and [implementation audit](reports/final_project_audit.md).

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

Use `python -m src.ingestion.diagnostics groq --list-models --catalogue-only` to check authentication and model availability without requesting a completion. Run the generation check once the organization is confirmed to use its ongoing Free plan.

See the [provider terms and schema notes](reports/data_sources.md) before storing or publishing provider data. Keep HTTP wire-level debugging disabled for requests with query-string credentials.

## Historical backfill and EDA

```powershell
.\venv\Scripts\python.exe -m pipelines.backfill_pipeline --start 2024-12-01 --end 2026-11-28
.\venv\Scripts\python.exe -m pipelines.backfill_pipeline --start 2024-12-01 --end 2026-11-28 --process-only
```

The first command resumes missing source-days and prepares Parquet outputs. The second processes existing captures offline. Start and end are inclusive UTC dates. Location is configurable with `--city`, `--city-id`, `--latitude` and `--longitude` or the environment template. ERA5 uses a configurable publication delay.

Raw data are stored under `data/raw/<location-id>/` and processed data under `data/processed/<location-id>/<start>_<end>/`. Run notebooks [01_data_exploration](notebooks/01_data_exploration.ipynb) and [02_eda](notebooks/02_eda.ipynb) to recreate the figures and dashboard summaries under `artifacts/eda/`. Set `EDA_START` and `EDA_END` to reuse the notebooks for a different prepared window.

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

The local Windows task `AgentWeatherHourlySnapshots` runs at minute 50 of each hour with the current user signed in and the machine available. Its snapshots and per-source JSONL log are under `data/raw/<location-id>/forecast_snapshots/`. Captures use actual UTC receipt hours. After a missed collection, the next successful primary-feed capture logs the missing interval and keeps the original gap. The [registration script](pipelines/register_hourly_snapshots.ps1) is available for another Windows installation. The weather benchmark uses explicit IFS cycles. The existing best-match feed stays a separate product. If an IFS run is late, the collector records the failure instead of substituting a different run. See the [predictor coverage report](reports/predictor_coverage.md) for the versioned cohort, release assumption and pending ADS authorization.

Run `python -m pipelines.prospective_status` to audit hourly receipts, gaps, failure logs, reference pairs and shadow leads. The default ledger is `artifacts/ledger/`. Use `--ledger <ledger-directory>` to inspect a separate ledger. The command scores forecast leads against cached, eligible ERA5 records by exact UTC valid hour. Add `--refresh-shadow` to fetch at most three eligible reference days per run. Evaluation results are saved under `artifacts/` and reviewed separately from model promotion.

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

## Numerical weather experiments

Start Streamlit from the project root to load the theme in `.streamlit/config.toml`.

The numerical IFS challenger and rain models are evaluated separately from the serving registry. With the prepared backfill and audited calendar artifact available, run:

```powershell
.\venv\Scripts\python.exe -m pipelines.weather_benchmark
.\venv\Scripts\python.exe -m pipelines.shadow_forecast
.\venv\Scripts\python.exe -m pipelines.rain_challenger
```

Use `--reuse` to score the saved numerical models without refitting. The local collector also saves shadow issues when the completed benchmark manifest is available and the captured IFS run satisfies the issuance cutoff. The Analytics tab shows the frozen test results and rain precision–recall curves. Advisory windows group adjacent forecast hours. See the [measured results](reports/project_report.md#final-improvement-experiment).

Public deployment awaits authorization and Hopsworks acceptance. See the [deployment runbook](reports/deployment.md) and [service costs](reports/service_costs.md).

The rain challenger fits on an earlier IFS period, calibrates on a separate period, and selects its threshold on validation. Scores and models are written to `artifacts/rain_challenger/`. It uses modeled rainfall references. See the [experimental results](reports/project_report.md#rain-classification-and-operational-monitoring).

On the public repository, `AGENTWEATHER_FREE_RUNNERS_CONFIRMED=true` enables the standard Ubuntu test job without API credentials. Cloud forecasting, training and drift dispatch require a separate readiness flag and Hopsworks configuration.

## Project documentation

- [Project report](reports/project_report.md), [architecture and engineering trade-offs](reports/interview_preparation.md), and [assignment verification matrix](reports/assignment_traceability.md)
- [Provider terms and data contracts](reports/data_sources.md), [historical coverage](reports/historical_coverage.md), and [predictor availability](reports/predictor_coverage.md)
- [Deployment runbook](reports/deployment.md) and [service costs](reports/service_costs.md)

AI-assisted development was used for portions of the implementation, documentation, and verification. The linked reports distinguish measured results, simulated tests, and integrations pending live acceptance.
