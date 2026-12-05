# AgentWeather project report

## Rain classification and operational monitoring

The experimental rain additions use the same 1,348 fitting origins, 335 calibration origins, 381 decision origins, and 694 locked test origins as the IFS benchmark. One method calibrates the provider's continuous liquid rain amount. The second fits histogram gradient boosting on the IFS design and rain amounts for neighboring leads of the same already available run. The calibration fold fits probability mappings. Thresholds maximize decision-fold F1 under a 10% false-positive budget. Decision F1 selected the first method at 0.4031 versus 0.2790. Test data did not set the winner or thresholds.

| Modeled-reference test challenger | Wet hits / 936 | Precision | Recall | F1 | Brier | Average precision | False-positive rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Calendar SARIMAX at 0.5 | 0 | 0.0% | 0.0% | 0.0000 | 0.05460 | 0.05596 | 0.000% |
| Earlier calibrated IFS LSTM | 25 | 100.0% | 2.67% | 0.0520 | 0.04960 | 0.25303 | 0.000% |
| Raw IFS wet flag | 561 | 76.3% | 59.94% | 0.6715 | 0.03296 | 0.47998 | 1.107% |
| Calibrated IFS rain amount, threshold 0.57222 | 393 | 88.9% | 41.99% | 0.5704 | 0.03674 | 0.56217 | 0.312% |
| IFS boosted, threshold 0.58043 | 548 | 35.9% | 58.55% | 0.4448 | 0.10646 | 0.47401 | 6.234% |

The calibrated amount produces a smaller, more precise wet-event set than raw IFS. Raw IFS had higher holdout F1 and lower Brier error, while its validation false-positive rate exceeded the prespecified budget. Both new candidates stay experimental. Wet-hour false positives in this table are classification errors. Operational hazard alerts follow the separately configured screening rules. A validated prospective comparison on mature references is still required for model or alert-policy changes.

The existing local collector produced complete keyless weather and CAMS snapshots and an IFS shadow issue. The reference ledger now stores when a reference match was recorded. Drift replay ignores later and undated legacy matches. Synthetic late-match and request-lifecycle regressions demonstrate the control. The new shadow outcomes have yet to mature.

The 16:00 PKT local issue returned 216 finite forecasts, two advisory windows and four agent decisions. AppTest rendered all seven tabs. The model and data drift events had insufficient samples. The complete local suite passed 117 tests in 30.31 s.

## Final improvement experiment

The calendar registry remains active. The numerical challenger uses the same 28-field IFS schema for archived and live shadow issues. Archived forecasts use the 00 UTC run, an 18-hour reconstruction delay, and exact target hours. When serving a shadow issue, the capture and finished prediction both precede its origin. The upstream API does not provide a per-run publication receipt or cycle ID. Current provider documentation and ECMWF's operational schedule support the 50r1 assumption. [Open-Meteo Single Runs](https://open-meteo.com/en/docs/single-runs-api) · [ECMWF operational cycles](https://confluence.ecmwf.int/plugins/viewsource/viewpagesrc.action?pageId=47286651)

Weather development used 1,348 fitting origins, 335 probability-calibration origins, and 381 validation origins. Each holdout was frozen before training. The last validation target was August 11, 2026 at 18:00 UTC, one hour before the locked calendar test began. The IFS comparison retained all 694 complete origins in the existing October–November IFS test. Availability is reconstructed for this historical comparison.

| Matched IFS test RMSE | Calendar SARIMAX | Raw IFS | IFS residual forest | Two-stage IFS |
|---|---:|---:|---:|---:|
| Temperature (°C) | 2.853 | 1.669 | 2.360 | 2.360 |
| Relative humidity (percentage points) | 12.093 | 12.581 | 15.464 | 15.464 |
| Total precipitation (mm) | 0.260 | 0.655 | 0.556 | 0.556 |
| Liquid rain (mm) | 0.260 | 0.655 | 0.556 | 0.242 |

The residual forest won temperature on validation. Raw IFS scored better on the held-out sample, and some other numerical metrics underperformed calendar models. The forecast registry was left unchanged. A passing live-schema check and one prospective issue provide engineering evidence; shadow outcomes still need to mature before promotion. The field experiment exports RMSE, MAE, R², coverage, circular wind error, predictions metadata and the model comparison in `artifacts/weather_benchmark/`.

The exact corresponding-hour baseline uses `target_time - 24 hours`, including the origin itself at lead 24. On the full calendar holdout its retrospective RMSE was **1.573 °C for temperature**, **18.863 for modeled AQI**, **0.414 mm for total precipitation** and **0.412 for UV Index**. There were **0 eligible previous-day lead rows per target** under actual receipt and issue-time evidence in either holdout. The operational persistence columns retain missing values and coverage counts. The frozen daily profile remains the available comparator.

Rain occurrence was modeled independently with a class-weighted forest and a weighted binary-cross-entropy LSTM. Logistic probability calibration used the earlier calibration split. Decision thresholds were selected only on validation, maximizing F1 within a 10% false-positive-rate budget. Wet prevalence changed from 28.2% on decision validation to 5.6% on the frozen IFS holdout. The validation-selected LSTM threshold was 0.467, above its holdout 99th-percentile probability of 0.324.

| IFS holdout rain occurrence | Brier | Precision | Recall | F1 | Average precision | False-positive rate |
|---|---:|---:|---:|---:|---:|---:|
| Calendar SARIMAX (0.5) | 0.0546 | 0.0000 | 0.0000 | 0.0000 | 0.0560 | 0.0000 |
| Weighted IFS forest (0.566) | 0.1002 | 0.2245 | 0.0705 | 0.1073 | 0.1778 | 0.0145 |
| Weighted IFS LSTM (0.467) | 0.0496 | 1.0000 | 0.0267 | 0.0520 | 0.2530 | 0.0000 |
| Raw IFS wet flag | 0.0330 | 0.7633 | 0.5994 | 0.6715 | 0.4800 | 0.0111 |

Raw IFS exceeded the validation alert budget (21.45% false positives). The validation-selected LSTM caught 25 of 936 wet lead rows on test. Its limited recall and the prevalence shift prevent serving promotion. The two-stage model multiplied the calibrated wet probability by a separately fitted positive-rain amount model and reduced liquid-rain RMSE on the frozen IFS holdout. Rain decisions and alert thresholds for the serving model stayed unchanged.

## Project advisories and drift

Adjacent hours from the same metric and hazard direction are grouped under the highest severity reached. A continuing episode preserves its ID unless its severity increases. Reports describe the group count and affected category while retaining numerical forecasts and deterministic fallbacks. AQI display levels follow AirNow. UV Index levels use the EPA scale. Temperature, precipitation, humidity and wind settings are project screening thresholds in °C, mm/hour or probability, %, and km/h. These are project advisories. [AirNow AQI scale](https://www.airnow.gov/aqi/aqi-basics/) · [EPA UV Index scale](https://www.epa.gov/sunsafety/uv-index-scale-0)

Historical replay of the audit-version calendar candidates on 62,328 origin/valid-hour pairs found 18,087 AQI false alarms and 2,365 misses, 7,496 UV false alarms and 72 misses, 339 temperature false alarms and 2,208 misses, 7,214 precipitation misses, and 1,199 humidity misses. The wind test had zero reference events. Multiple origins can verify against the same modeled hour. Grouping reduces repetition while leaving the hourly detection outcomes intact. These measurements were held-out diagnostics; they did not change the serving thresholds.

Drift tests separately simulate gradual and sudden shifts, check version-specific matured error, and verify cooldown, matching, replay and retry expiry. Maintenance records detected gaps and resumes future issues with actual timestamps. Requests require new evidence after a previous request, and stale requests stop dispatching after 48 hours. Actual field drift remains unmeasured while references mature.

## Scope and data

AgentWeather issues 24 hourly weather and air-quality forecasts for Islamabad. The local system includes data preparation, model comparison, a versioned registry, four agents and a read-only monitoring dashboard. Hopsworks and the hosted workflows await acceptance.

```mermaid
flowchart LR
  Providers[Weather and air providers] --> Raw[Permitted UTC captures]
  Raw --> Inputs[As-of feature engineering]
  Reference[ERA5 and CAMS archives] --> Labels[Exact 1–24h reference targets]
  Calendar[Known-ahead calendar] --> Train[Purged model comparison]
  Labels --> Train
  Train --> Registry[Versioned registry]
  Calendar --> Forecast
  Registry --> Forecast
  Forecast --> Alert --> Report --> Drift
  Forecast --> Ledger[Forecast Ledger]
  Alert --> Ledger
  Report --> Ledger
  Drift --> Ledger
  Ledger --> Dashboard[Streamlit]
  Drift --> Train
```

Python, Pandas, NumPy and Parquet handle processing. Statsmodels, scikit-learn and TensorFlow/Keras fit models. SHAP explains the forest, LangGraph orchestrates the agents and Groq can choose report emphasis. Local storage shares a boundary with the Hopsworks SDK adapters. The intended hosted environment uses gated GitHub Actions and Streamlit Community Cloud.

The persisted study window covers 2024-12-01 00:00 through 2026-11-28 23:00 UTC. It contains 17,472 ERA5 reanalysis and 17,472 CAMS archive records. There were no duplicate city/source/hour keys, timestamp gaps or nulls in the expected persisted source metrics. The [coverage audit](historical_coverage.md) records observed provider boundaries, units, provenance, licensing and missingness. The only evidence available for the forecast targets is a modeled reference, including ERA5-derived rain occurrence and modeled UV. The archive does not establish real station accuracy.

## Data storage and preprocessing

Raw data use atomic daily Parquet partitions under `data/raw/24e3581f31b1950b/`, split by source. They retain normalized values and an original provider row and units. Date windows are capped at 31 days and paced with retries. Complete partitions are skipped on reruns. Failed and incomplete windows are recorded in JSON Lines when they occur. Data and chart exports are ignored by Git.

Processed files are under `data/processed/24e3581f31b1950b/2024-12-01_2026-11-28/`. The UTC grid assigns a sub-hourly reading to its next whole hour to avoid pulling later-in-the-hour readings backward. Duplicate capture keys are removed and per-field source, kind, AQI scale, valid time, available time, issue time and stale status are retained. Source contracts keep incompatible scales and different rain and pressure definitions separate. Code flags invalid physical ranges and uses rolling IQR from the prior 168 hours (minimum 48 valid samples, nonzero IQR), applied to circular direction changes for the wind-direction screen. Valid statistical outliers remain in the reference.

The causal imputer uses a two-hour maximum gap for temperature, humidity and source-specific AQI, a recent median for wind speed, and a recent sine/cosine mean for direction when the direction vector has a stable resultant. It marks the fill and donor hour, honors source, kind and AQI scale changes, and does not chain imputed donors. Longer gaps, missing rain and missing UV remain null. The audited window used zero fills and physical validation removed zero populated values. Raw, unfilled reference, imputed reference and strict replay are separate files.

## Forecast labels and availability

`targets.parquet` contains 419,328 rows keyed by city, issue hour and leads 1–24, with exact `target_time`, ten target columns, a label basis and two completeness flags. The targets include both total precipitation and liquid-rain amount. Liquid rain > 0 mm supplies the binary occurrence label for a future probability estimator. Wind direction uses sine and cosine. Target labels use the pre-imputation reference. `complete_reference_targets.parquet` has 418,752 rows from 17,448 complete modeled-reference origins. The final 24 origins on 2026-11-28 UTC are excluded from this complete set and reserved in `inference_window.parquet`.

Availability uses actual project receipt and a known provider issue time when supplied. Revisions received after the origin and future-valid source rows are excluded. A prospectively captured live product can supply input at its valid hour even when the upstream issuance is absent, provided the recorded receipt was no later than that hour. An archive downloaded later cannot use this exception. None of the original backfilled origins has eligible numeric replay values. The complete-label file is an evaluation reference rather than a train-ready join. Hopsworks can receive historical reference data with a clearly tagged role after storage acceptance tests.

## Feature engineering and serving schema

`features_v1.parquet` has 17,472 origins, 357 predictors and two key columns. The schema orders all predictors deterministically and stores them as float32, with city and UTC issue time as keys. It includes 17 local-calendar and cyclical fields, 17 current modeled series, 30 missingness and imputation indicators, 119 lags, 168 rolling statistics and six one- or 24-hour changes. Lags cover 1, 3, 6, 12, 24, 48 and 168 hours. Rolling windows of 3, 6, 12 and 24 hours use all required timestamps with a full window and population standard deviation. Rolling minima and maxima are included for temperature, AQI, pressure and wind speed. Wind direction enters as sin/cos, and liquid-rain occurrence remains null when rain is unavailable.

Prospective weather and CAMS snapshots share the replay schema. At the 2026-12-04 16:00 UTC preview, two auto-captured provider batches contributed 48 source records and all 15 current source metrics. The preview was prepared before that origin. Precautions include strict source and AQI contracts, availability and valid-hour filtering, past-only lags, a provenance check at the feature boundary, and separate label construction. Cold-start lookbacks remain missing. A local Parquet adapter provides atomic, idempotent feature writes; Hopsworks must pass its separate live acceptance tests. See the executed [feature notebook](../notebooks/03_feature_engineering.ipynb).

## Exploratory analysis

The executed [data exploration](../notebooks/01_data_exploration.ipynb) and [EDA](../notebooks/02_eda.ipynb) notebooks contain computed diagnostics and interpretations. The EDA exports under `artifacts/eda/24e3581f31b1950b/2024-12-01_2026-11-28/` include aggregates, Matplotlib and Seaborn PNGs, a standalone Plotly monthly AQI chart and schema/quality summaries. Analysis uses unfilled values, local-time calendar groupings and circular direction summaries.

- ERA5 liquid rain occurred in 2,385 of 17,472 hours (13.65%). The median wet hour was 0.3 mm and the largest complete local-day total was 75.4 mm on July 1, 2025.
- ERA5 temperature ranged from 4.0 to 45.2 °C. June–August averaged 30.99 °C. Temperature and humidity had Pearson r = −0.485.
- CAMS modeled AQI had a median of 109 and a 95th percentile of 164. Its Pearson correlation with modeled PM2.5 was 0.530. The correlation describes partially shared modeled inputs, and independent station verification remains open.
- Mean modeled UV peaked at noon Asia/Karachi (5.40). The most frequent wind direction was northeast (36.90% of hours).
- Lag-24 autocorrelations were 0.971 for temperature and 0.822 for modeled AQI. The rolling-IQR screen flagged 2,337 metric-hours, including 722 wind-direction changes, without removing those values.

## Predictor blocker and model comparison

The independent audit supersedes the first experiment below. It refit on 3,200 train origins across the full training span, compared on 336 validation origins, and kept the same cutoff ahead of the final test. The detailed audit records results across all 2,597 complete test origins, the promotion outcomes, and continued operational rain limitations. See the [final project audit](final_project_audit.md).

The [predictor coverage report](predictor_coverage.md) documents the weather-only IFS 50r1 reconstruction and calendar-only benchmark. The weather contract has 4,685 complete modeled-reference origins after boundary purges. The frozen weekly baseline scored 8.722 °C MAE, raw IFS 1.351 °C and fixed Ridge 8.331 °C against ERA5. The offline IFS prototype uses an estimated publication guard. The original historical v1 replay lacks eligible numeric predictors because its files arrived after the forecast origins.

The common four-family experiment uses 18 known-ahead calendar predictors at each target hour. There are 1,600 train, 168 validation and 168 test origins (38,400, 4,032 and 4,032 rows). The fixed experiment samples the tails of purged chronological cohorts. No training target reaches the next fold, and the holdout week of November 21–27, 2026 UTC was excluded from tuning and promotion. No previous-day reference was available at issuance, so the baseline uses a frozen training-only daily profile. The forest selected depth eight on validation. AR(1) failed its convergence check, so the seasonal Fourier SARIMAX experiment ran with a fixed AR(0) fit. The LSTM consumed 24 known-ahead calendar steps and used training-only scaling, checkpointing and early stopping within a five-epoch budget. The fitted run used CPU.

Test RMSE pooled over lead hours 1–24, except where the row specifies another score. Lower values are better.

| Target and score | Frozen daily | SARIMAX | Random Forest | LSTM |
|---|---:|---:|---:|---:|
| Modeled US AQI RMSE | 65.941 | 259.719 | 53.778 | 64.513 |
| Temperature RMSE (°C) | 13.983 | 375.697 | 5.664 | 5.405 |
| Precipitation RMSE (mm) | 0.199 | 5.601 | 0.080 | 0.149 |
| Humidity RMSE (percentage points) | 23.354 | 71.605 | 12.825 | 17.168 |
| UV index RMSE | 2.294 | 15.057 | 1.018 | 1.273 |
| Wind speed RMSE (km/h) | 4.866 | 5.397 | 2.803 | 4.427 |
| Wind direction angular MAE (°) | 43.733 | 74.239 | 28.171 | 51.470 |
| Rain occurrence Brier score | 0.166667 | 0.000000 | 0.005160 | 0.008298 |

The test week contained zero rain events, so those Brier results show behavior on dry examples only. R² is undefined for constant labels. A supplemental score on all 2,597 complete test origins used the same frozen artifact version and contained 7,214 rain-positive forecast-lead rows out of 62,328. The forest's Brier score was 0.110012 versus 0.223880 for the daily profile. The forest, LSTM and SARIMAX each had zero wet-case recall at a 0.5 threshold, while the daily profile had 25.28%. This identifies a rain-probability calibration and alert-validation gap. On the expanded holdout, Random Forest temperature RMSE was 4.907 °C and modeled AQI RMSE was 39.417.

The Fourier SARIMAX setup extrapolated poorly over the calendar gaps and was never selected. Validation retained the baseline for temperature and UV, chose LSTM for humidity, and selected the forest for the other targets. A later test advantage cannot change that selection. The [executed experiment notebook](../notebooks/04_model_experiments.ipynb) and `artifacts/registry/20261205T074809159215Z/metrics.parquet` record per-lead MAE, RMSE, R², coverage and the supplementary scores. All accuracy figures describe modeled-reference agreement.

The registry persists fitted preprocessing, artifact metadata, folds and metric-specific pointers. Promotion re-scores the incumbent and candidate on the same validation rows and keeps the incumbent unless the candidate strictly beats it and the frozen baseline. TreeSHAP ran on forest validation predictions and produced 4,320 rows across 18 inputs, 24 horizons and the ten fitted targets. It describes how the forest uses calendar cues. It provides no causal attribution to the weather.

## Agents, monitoring and delivery

The local forecast graph ran twice for December 5 at 08:00 UTC. The Forecast Ledger retained 216 rows across nine forecast series, nine threshold-triggered hourly alerts, four agent decisions and one daily report. Replay produced no duplicate alert IDs. A second end-to-end hourly run for 09:00 UTC used real Open-Meteo captures, stored the 357-predictor operating feature row and issued another 216 rows over all 24 leads. Tests cover six hazard categories and three audiences. Their rules screen forecasts at configured project thresholds. Observation-based alert precision and warning lead-time validation need independent evidence.

The Report Agent builds all facts from the ledger. It accepts a whitelisted Groq choice of emphasis and retains a deterministic report on unconfigured, failed or invalid responses. The observed run used the unconfigured fallback. Live Groq authentication, latency and failure rate have no current measurements. The Drift Agent compares same-product calendar cohorts by hour and season, and compares matured errors against validation errors for the same model, metric and lead. The observed run lacked matured error samples. Per-source failures, agent decisions, LLM status and retraining events have separate persistence.

Streamlit rendered all seven tabs against saved artifacts using AppTest. The initial Python 3.11.9 suite reported 91 passed in 26.78 seconds. The later published Linux CI run passed 112 tests. Hourly forecasting, daily training and drift-requested training use a separate cloud-readiness gate. Hosted processing, Hopsworks write and reload acceptance, and a public dashboard URL remain pending. See the [local commands](../README.md), [deployment runbook](deployment.md) and [verification matrix](assignment_traceability.md).

## Remaining work

- Obtain past as-issued or prospectively collected live feature snapshots and verify date-wise availability and train-serving parity.
- Seek licensed historical station AQI and other independent reference values where available before claiming observation-based accuracy.
- Verify live Hopsworks operations and hosted workflows after account authorization. Expand prospective verification across dry and wet seasons and assess a more stable statistical specification and frozen daily baseline improvements.
