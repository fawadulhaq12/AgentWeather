# AgentWeather implementation plan

## Phase 1 — Repository and environment cleanup

- [x] Audit repository and provision the Windows Python 3.11 environment. Install dependencies and verify with `pip check`.
- [x] Record the assignment and maintain its traceability checklist in [PROJECT_REQUIREMENTS.md](PROJECT_REQUIREMENTS.md).
- [x] Exclude local environments, artifacts, credentials, caches and datasets. Stage removal of the legacy environment from tracking while retaining local files.
- [ ] Reproduce the environment in Linux CI and pin the verified dependency set.

## Phase 2 — Data ingestion

- [x] Centralize settings, required credentials, retry policy, timestamps and paths.
- [x] Document provider terms, availability, attribution and normalization rules.
- [x] Implement OpenWeather current weather and air pollution, transient AQICN, and Open-Meteo weather/air forecast and historical adapters.
- [x] Reuse the normalization schema for chunked historical ingestion. Preserve gaps, AQI scales and station/model distinctions.
- [x] Add credential-presence and read-only diagnostics plus mocked ingestion and configuration tests.
- [x] Verify keyless Open-Meteo integration for Islamabad. Both forecast endpoints returned 24 future hours, and a one-day historical probe returned 24 ERA5 and 24 CAMS rows.
- [ ] Verify keyed live integrations, audit data coverage and quality over the full backfill window, and confirm licensed station data availability before choosing operational labels.

## Phase 3 — Fusion, features, backfill and Hopsworks

- [ ] Test UTC alignment, source precedence, pressure and precipitation semantics and causal missing-data handling before fusion.
- [ ] Implement shared live/backfill features (time, lags, rolling and rate of change). Construct labels for exact hours 1–24 and reserve the latest 24 without complete labels for inference.
- [ ] Record source availability and coverage. Prevent point-in-time leakage and keep reanalysis and archived forecasts identifiable.
- [ ] Store permitted raw inputs and versioned engineered features in Hopsworks. Verify idempotent storage, training reads and label coverage.

## Phase 4 — Evaluation and registry

- [ ] Compare SARIMAX, Random Forest and LSTM with a 24-hour seasonal naive baseline on common chronological train, validation and test windows.
- [ ] Report measured MAE, RMSE and R² by target and horizon, plus probability and circular metrics. Fit preprocessing on training folds, enforce horizon cutoffs and keep a final holdout.
- [ ] Produce SHAP explanations for an applicable fitted model and register artifacts and metrics. Validate model reload, comparable promotion and rollback.

## Phase 5 — Inference, agents and monitoring

- [ ] Issue and persist hours 1–24 in Hopsworks and the Forecast Ledger. Carry shared state across runs.
- [ ] Implement four LangGraph nodes. Test deterministic rules for all audiences and metrics, grounded Groq summaries, fallbacks and report cadence.
- [ ] Persist all assignment logs with sensitive fields redacted. Detect feature and realized-error drift, notify the team and request retraining at configured thresholds.

## Phase 6 — Automation and delivery

- [ ] Enable offline CI, hourly ingestion/forecasting, daily training and drift-triggered training with scoped secrets and concurrency controls.
- [ ] Deploy and verify the public Streamlit dashboard with all assignment panels and validate an end-to-end run and failed-job recovery.
- [ ] Complete the README and report with measured results and limitations. Verify the public dashboard URL and request permission to push. Submit only the repository URL.
