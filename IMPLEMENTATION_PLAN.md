# AgentWeather implementation plan

## Service activation and cost

- [x] Record official offers, quotas, payment requirements and project activation status for all seven providers in [the service cost report](reports/service_costs.md). Use only verified ongoing free options within PKR 0.
- [x] Verify live OpenWeather Current Weather and Air Pollution and authenticate the AQICN station API. Reuse the live-verified keyless Open-Meteo endpoints and keep AQICN records transient.
- [ ] Phase 5: Verify the actual Hopsworks Free account offer and capacity before creating a project or writing data. Continue storage integration and mocked checks locally while authorization or plan confirmation is pending.
- [ ] Phase 6: Activate live Groq requests only after confirming the organization is on Free. Develop and test deterministic fallback and mocked responses in parallel.
- [ ] Confirm hosted resource limits for scheduled workloads and complete the gated cloud acceptance checks in the [deployment runbook](reports/deployment.md).
- [ ] Verify the hosted Hopsworks Feature Store and Model Registry and the public Streamlit deployment before submission.

## Phase 1 — Repository and environment cleanup

- [x] Audit repository and provision the Windows Python 3.11 environment. Install dependencies and verify with `pip check`.
- [x] Record the assignment and maintain its traceability checklist in [PROJECT_REQUIREMENTS.md](PROJECT_REQUIREMENTS.md).
- [x] Exclude local environments, artifacts, credentials, caches and datasets from version control.
- [x] Pin the dependency set verified with Windows Python 3.11.9.
- [x] Reproduce the environment on the authorized standard Linux CI runner.

## Phase 2 — Data ingestion

- [x] Centralize settings, required credentials, retry policy, timestamps and paths.
- [x] Document provider terms, availability, attribution and normalization rules.
- [x] Implement OpenWeather current weather and air pollution, transient AQICN, and Open-Meteo weather/air forecast and historical adapters.
- [x] Reuse the normalization schema for chunked historical ingestion. Preserve gaps, AQI scales and station/model distinctions.
- [x] Add credential-presence and read-only diagnostics plus mocked ingestion and configuration tests.
- [x] Verify keyless Open-Meteo integration for Islamabad. Both forecast endpoints returned 24 future hours, and a one-day historical probe returned 24 ERA5 and 24 CAMS rows.
- [x] Add a combined live diagnostics command, Hopsworks SDK connection and Groq catalogue, minimal completion and deterministic fallback support.
- [ ] Confirm suitable fresh AQICN station coverage and licensed independent station data before choosing operational labels.
- [x] Verify Hopsworks project authentication and Feature Store and Model Registry metadata access.
- [ ] Confirm the actual Hopsworks plan and available storage, then independently verify Feature Store and Model Registry writes and read-back.
- [x] Check a bounded 48-row acceptance sample and active model artifacts locally. Prepare Feature Group and Feature View round trips and a registry restore that preserves the validated serving policy.

## Phase 3 — Historical backfill and preprocessing

- [x] Audit live boundaries and collect 728 days of ERA5 and CAMS for Islamabad. Verify local idempotency and interrupted backfill recovery.
- [x] Align UTC hours, validate physical ranges, retain source and availability, and apply bounded causal imputation.
- [x] Build exact hour 1–24 modeled-reference targets and reserve the final 24 origins for inference. Verify the original as-of replay excludes unavailable captures.
- [x] Recheck the existing 728-day archive, keyless forecast and live historical sample. Reuse all 1,456 cached source-days with zero incomplete source-days.
- [ ] Obtain point-in-time serving vintages and independent station evidence before production feature replay and observation-based evaluation.

## Phase 4 — Exploratory data analysis

- [x] Execute exploration and EDA notebooks against the measured historical reference.
- [x] Export dashboard aggregates, analysis figures and a coverage report.
- [x] Add Seaborn diagnostics and a standalone interactive Plotly monthly AQI view.

## Phase 5 — Feature storage, evaluation and registry

- [x] Implement shared calendar, lag, rolling, rate-of-change and quality features on point-in-time inputs. Exercise an actual keyless prospective capture and the same schema on historical replay.
- [x] Implement and exercise local feature batch storage and a storage interface for the Hopsworks phase.
- [ ] Expand prospective and as-issued coverage for numeric operational features. The calendar-only contract and IFS offline cohort provide separate verified training paths.
- [x] Probe Previous Runs, Single Runs and ADS access. Implement and verify the offline IFS 50r1 weather and calendar-only training interfaces with explicit availability evidence and chronological boundary purges.
- [x] Start hourly local prospective collection for weather, CAMS and the fixed IFS run policy. Keep data and logs in durable ignored local directories.
- [x] Verify an existing Windows scheduled capture and preserve actual UTC receipt at hour boundaries. Log missed primary-feed slots when a subsequent capture resumes collection.
- [x] Audit durable capture hours, internal gaps, source failures and reference matches. Implement and test prospective IFS scoring against unfilled ERA5 labels.
- [x] Run a matched IFS benchmark with exact previous-day baselines, separate pre-test calibration and validation, and weighted rain models. Verify a live shadow issue.
- [x] Compare calibrated IFS rain amount and a boosted classifier on the same frozen holdout. Keep both out of the serving registry pending prospective comparison.
- [ ] Gather mature verification outcomes for the shadow issues before numerical promotion. Improve precipitation recall and evaluate independent verification data.
- [ ] Validate a licensed ADS extract and a source-consistent operational AQI/UV feature contract if pursuing pollutant-based predictors.
- [ ] Match prospective captures with later verification data and repeat availability and drift checks outside the reconstructed archive.
- [ ] Store permitted raw inputs and versioned engineered features in Hopsworks. Verify idempotent storage, training reads and label coverage.

- [x] Compare SARIMAX, Random Forest and LSTM with an availability-safe frozen daily baseline on common chronological train, validation and test windows.
- [x] Report measured MAE, RMSE and R² by target and horizon, plus Brier score, classification accuracy and circular metrics. Fit preprocessing on training folds and enforce horizon cutoffs.
- [x] Generate Random Forest TreeSHAP and register measured artifacts locally. Validate fitted artifact reload and validation-only promotion.
- [ ] Verify Hopsworks registry publication, reload and version recovery. Reevaluate a live daily-lag baseline when enough eligible captures are available.

## Phase 6 — Inference, agents and monitoring

- [x] Issue and persist hours 1–24 in the local Forecast Ledger. Carry shared state across graph runs.
- [x] Implement and test four LangGraph nodes, deterministic rules, report cadence, constrained Groq formatting and deterministic fallback.
- [x] Implement forecast, agent, LLM and drift event storage. Verify insufficient-sample handling and mocked retraining decisions.
- [x] Group project advisories, quantify holdout misses and false alarms, guard retraining requests against stale evidence, and verify missed-hour recovery.
- [x] Timestamp recorded reference matches and exclude unavailable matches from historical drift replay.
- [x] Authenticate the Groq model catalogue and confirm that the configured model is enabled. Render the seven dashboard tabs against the authenticated Hopsworks project's empty state.
- [ ] Verify operational Hopsworks ledger writes, Groq report generation and hosted drift dispatch. Accumulate matured prospective errors and verify alert quality with independent data.

## Phase 7 — Automation and delivery

- [x] Write gated CI, hourly ingestion and forecasting, daily training and drift dispatch definitions.
- [x] Verify a local end-to-end run and replay, and render all seven Streamlit tabs. Record measured results and limitations.
- [x] Verify the source, tests and notebooks. Scan tracked content for credentials and generated data.
- [x] Make hosted hourly and training jobs require the `main` branch, free-runner and cloud readiness flags, Hopsworks connection variables and a secret-presence check before setup.
- [x] Enable standard free CI for the public repository. Verify the published workflow's dependency install, `pip check`, compile and 112 tests on GitHub Linux. [Hosted CI run](https://github.com/fawadulhaq12/AgentWeather/actions/runs/47511584190)
- [ ] Verify the hosted Linux run for the integration revision after publication.
- [ ] Verify hosted hourly forecasting, daily training and drift dispatch after Hopsworks and keyed-provider acceptance.
- [ ] Publish and verify the dashboard URL, record it in the README, and submit the repository URL.
