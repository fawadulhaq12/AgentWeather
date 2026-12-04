# Original 10Pearls internship assignment

## Objective and stack

Build an end-to-end automated ML and agentic AI system that forecasts weather and air quality for Islamabad, Pakistan, using a fully managed serverless stack. Generate forecasts for hourly horizons 1 through 24, including hour 24.

Forecast AQI, temperature (°C), precipitation amount (mm) and rain probability, humidity (%), UV Index, and wind speed and direction.

Required technologies are Python, Scikit-learn, TensorFlow/Keras, SARIMAX, Hopsworks Feature Store and Model Registry, LangGraph, Groq API, GitHub Actions, Streamlit, OpenWeather API, AQICN API, SHAP, Git and GitHub. Open-Meteo is an optional supplementary historical and weather data source.

## Feature pipeline and historical backfill

- Fetch raw weather and pollutants. Fuse and time-align multiple sources and document priority and fusion.
- Document and implement missing-data imputation. Generate time-based, rolling, lag and rate-of-change features.
- Store raw observations and engineered features in Hopsworks. Run the feature pipeline hourly.
- Use the same feature pipeline for historical and live data. Collect enough history for meaningful training.
- Shift targets 1 through 24 hours ahead. Reserve the newest 24 hours without complete targets for inference and prevent future data leakage.

## Training

- Retrieve training features and targets from Hopsworks. Train SARIMAX, Random Forest and LSTM and compare all three with a 24-hour seasonal naive baseline.
- Use chronological train, validation and test splits. Evaluate each metric with RMSE, MAE and R² plus appropriate rain-probability and circular wind-direction metrics.
- Register models in Hopsworks. Replace the active model only when a candidate improves on comparable validation data.
- Run training daily and on Drift Agent request.

## Agents and persistent state

Implement four nodes in one LangGraph graph. Persist shared state between runs in the Forecast Ledger or an associated Hopsworks feature group.

- **Forecast Agent** loads latest features and best models, produces all 24 forecasts, and saves them in Hopsworks and the Forecast Ledger. Run hourly after ingestion.
- **Alert Agent** applies deterministic hazard rules to all six metric categories for the public, sensitive groups and outdoor workers. Use an LLM for readable communication where appropriate and provide deterministic fallback.
- **Weather Report Agent** writes professional news-style reports grounded in forecasts and alerts. Run daily and after a new alert. Prevent fabricated weather information and provide a deterministic fallback.
- **Drift Agent** compares live and training feature distributions and recent errors against validation errors. Notify the team on drift and automatically request training when configured thresholds are exceeded.

## Logging, monitoring and CI/CD

- Store the Forecast Ledger, agent decisions and actions, LLM prompts and responses, LLM call latency and status, failed calls, drift events and metrics/scores/thresholds, and retraining actions in Hopsworks. Exclude credentials and sensitive authorization information.
- Use GitHub Actions for automated tests, hourly ingestion and feature processing, hourly forecasts and agent execution, daily model training and drift-triggered retraining.

## Public dashboard and submission

Deploy a publicly accessible Streamlit dashboard with all 24 hourly forecasts for all six metric categories, a news-style report, Agent Activity, hazard alerts, EDA, model evaluation and comparison, SHAP explanations, data and model drift events, and failed agent and LLM calls.

Submit only the GitHub repository URL. The repository must contain complete working source code, the automated end-to-end forecasting system, the agentic AI layer, the public dashboard URL, a professional README, and a report covering data sources, imputation, model choices, issues and fixes, agent performance, alert quality, drift detection and LLM failures. No separate grading rubric was provided.

## Requirement-to-implementation traceability

A checked item indicates implementation and verification for the stated scope.

| Status | Assignment requirement | Implementation or planned evidence |
| --- | --- | --- |
| [x] | Source adapters, standard units, timestamps and provenance | [Ingestion modules](src/ingestion), [provider contracts](reports/data_sources.md), mocked tests |
| [ ] | Confirm Islamabad source coverage, sufficient history and licensed station evidence | Live diagnostics and coverage audit |
| [ ] | Source fusion, imputation, engineered features, target shifts and reserved inference rows | `src/features/`, shared feature pipeline, point-in-time tests |
| [ ] | Store raw observations and engineered features | `src/storage/feature_store.py`, Hopsworks integration |
| [ ] | Three model families, seasonal baseline, chronological evaluation and all metrics | `src/models/`, training pipeline, measured notebook/report results |
| [ ] | Registry and validation-based promotion | `src/storage/model_registry.py`, comparable validation and promotion tests |
| [ ] | Four agents, 24-hour forecast, deterministic alerts/report fallbacks, team notifications and persistent state | `src/agents/`, Forecast Ledger, inference pipeline |
| [ ] | Complete logs, drift metrics and retraining actions in Hopsworks | `src/monitoring/`, Forecast Ledger integration |
| [ ] | Hourly runs, daily and drift-requested training, automated CI | `.github/workflows/`, GitHub Actions logs |
| [ ] | Public dashboard containing all requested views | `dashboard/`, deployed URL and smoke checks |
| [ ] | Complete report, README and repository URL submission | `reports/project_report.md`, README and GitHub repository |
