# AgentWeather independent project audit

Audit date December 5, 2026. The requirements come from [PROJECT_REQUIREMENTS.md](../PROJECT_REQUIREMENTS.md). **Verified completion is 46.9% (15 of 32 audit items).** The denominator is the list of separate implementation or acceptance checks below. It includes deployment and submission. PASS is the only status that earns credit. Three items are PARTIAL, nine are EXTERNAL VERIFICATION PENDING, five are DEFERRED, and zero are FAIL. This is an audit measure. The assignment supplies no official grading rubric.

**Submission readiness remains open.** The local system ran end to end. Hopsworks access, the required live keyed providers, hosted workflows, and a public Streamlit URL remain unverified.

## Final improvement verification

The same 32 requirements were rescored after the improvement. **15 remain PASS (46.9%), three are PARTIAL, nine are EXTERNAL VERIFICATION PENDING, and five are DEFERRED.** The earlier audit results below are retained as a dated baseline. The final matched comparisons, previous-day metrics, calibration results and advisory misses and false alarms are in the [project report](project_report.md#final-improvement-experiment).

- The 694-origin IFS holdout was preserved and all numerical fitting, calibration, and threshold selection preceded the earliest locked test. The as-of previous-day comparator had zero eligible lead rows on either test. A compatible live IFS shadow produced all 24 horizons with actual receipt and completion before the 15:00 PKT origin. The stable calendar registry remains active.
- Observed the registered collector finish successfully at 13:50 PKT. A manual 14:17 PKT verification returned 24 rows each for weather, CAMS and the IFS shadow, with file persistence verified. This verifies ongoing collection and one shadow issue. Operational outcomes for that issue are still maturing.
- Fresh local hourly verification used 216 finite forecasts at 24 leads, grouped 28 hourly triggers into two episodes, persisted all four decisions and one report, and replayed without duplicates. Simulated drift, cooldown, duplicate request controls and gap recovery are covered by tests. Actual drift status was insufficient.
- The final suite passed **109 tests in 34.96 s**. A fresh shallow local checkout overlaid with the reviewed uncommitted sources passed **109 tests in 33.22 s** without local keys or generated inputs, using the existing Windows interpreter. This is a source reproducibility check; Linux runtime acceptance remains open.
- Actionlint 1.7.12 passed on all three local workflows. The six old GitHub failure records all had zero jobs, and both associated commits contain comment-only workflow definitions. The corrected workflows are unpublished and their hosted execution remains unverified. Credentials and artifacts are ignored; the secret scan found zero recognizable matches.

## Repository, environment and security

- Read the master brief, development rules, assignment, plan, checkpoint, README and all existing reports. Inspected the Python packages, notebooks, workflows and local artifacts. Parsed application and test sources, imported the runtime modules, validated all notebook files and parsed the three workflow definitions. Empty files are package markers and dataset directory markers.
- Removed six unused source and dashboard stubs and filled the four placeholder test files. The dashboard uses seven tabs in one entry point. Project thresholds, historical window defaults and synthetic regression fixtures are explicit. The verified dashboard used real artifacts.
- The isolated interpreter is Python 3.11.9 on Windows. The baseline suite passed 91 tests in 25.73 s. After fixes, the full suite passed **102 tests in 28.19 s**. `pip check` reports no broken requirements. Direct dependencies are pinned to verified versions. Notebook-specific tooling remains for the supplied notebooks. Installed SDK signatures were checked where cloud verification was unavailable.
- Official PyPI metadata confirmed compatible Linux x86-64 Python 3.11 or universal wheels for all 22 direct versions and showed zero active advisories for those releases. TensorFlow 2.22.0 uses the `manylinux_2_27_x86_64` tag, which the initial dry-run target list omitted. The expanded resolver did not finish and was stopped after the direct-wheel check. A real Linux installation, transitive advisory scan, and Linux test execution remain unverified. Windows Subsystem for Linux was unavailable.
- Checked ignored paths, current tracked files, staged files and repository text for recognizable credential patterns. The index tracks only the `.gitkeep` directory markers in the data directories. The private environment, caches, credentials and model/data artifacts are ignored. The audit found no current tracked or staged `.env` or Streamlit secrets file and no committed AQICN payload in the inspected project. Old Git history and unrelated account state remain outside the local source safety checks.
- The audit used keyless Open-Meteo calls and local compute. Account billing and trial status require account access to verify. No subscription, trial, public deployment, commit or push was performed in this audit. Use local or confirmed ongoing free resources. [Open-Meteo terms](https://open-meteo.com/en/terms) · [Hopsworks Free plan](https://app.hopsworks.ai/) · [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)

## Historical data and availability

| Measure | Verified result |
|---|---|
| Window | 2024-12-01 00:00 through 2026-11-28 23:00 UTC |
| Raw and aligned data | 34,944 source records in 1,456 cached source-days; 17,472 aligned hours |
| Historical missingness | Zero nulls for the 15 expected raw/derived weather and CAMS reference metrics on the aligned grid. Independent station observations unavailable. |
| Point-in-time inputs | 357 general engineered predictors; zero historical origins with eligible numeric reference inputs for this contract |
| Target rows | 419,328 rows and 17 columns including ten forecast targets; 418,752 lead rows from 17,448 complete origins |
| Coverage before experiment sampling | 12,206 train, 2,597 validation and 2,597 complete test origins; 48 origin purges and 24 more origins with incomplete future labels |
| Experiment sampling | 3,200 train and 336 validation origins spread across their chronological folds; 168 complete test origins for the primary per-lead artifact |
| Supplemental evaluation | All 2,597 complete test origins, 62,328 lead rows including 7,214 rain-positive labels |
| IFS benchmark | 4,685 complete weather origins after purge, under a reconstructed publication guard. Separate from the active calendar contract. |

The reason for zero eligible retrospective numeric inputs is unchanged. ERA5 and CAMS references were retrieved later than their historical prediction origins. The verified 18-input calendar model avoids that problem because it uses only times known at issuance. The separate IFS benchmark adds reconstructed weather predictor coverage, and prospective collection preserves actual receipt times. Neither demonstrates full historical numeric coverage for all six metric categories.

The backfill executed against its cache and rebuilt the aligned grid, causal features and exact targets. It reported **1,456 cached source-days, zero incomplete, zero re-downloads**. The live archive diagnostics separately fetched 24 hourly rows per historical endpoint. Cutoff regressions test duplicates, exact leads, purges and train/serving calendar schema equality. See [historical coverage](historical_coverage.md), [predictor coverage](predictor_coverage.md) and the [source contracts](data_sources.md).

## Model performance after audit fixes

Version `20261205T081642122663Z` contains three fitted model families plus a fitted daily reference profile. The older SARIMAX experiment tried to infer annual coefficients from a 28-day window. This audit used more than one year of training reference for the annual terms and compared candidates on the wider validation sample. The selected AR(0) seasonal regression uses Statsmodels' SARIMAX fit and produces a frozen long-gap forecast. Rain results do not support reliable threshold alerts yet.

The table reports the recomputation using **all 2,597 complete held-out origins**. Values measure agreement with modeled references. RMSE uses the target's unit. Lower scores are better except recall.

| Holdout metric | Frozen daily profile | SARIMAX | Random Forest | LSTM |
|---|---:|---:|---:|---:|
| Modeled AQI RMSE | 43.5885 | 28.8353 | 28.0579 | 29.2106 |
| Temperature RMSE (°C) | 7.0221 | 3.1521 | 3.2336 | 3.6182 |
| Precipitation RMSE (mm) | 0.3502 | 0.3015 | 0.3035 | 0.3060 |
| Liquid rain RMSE (mm) | 0.3502 | 0.3015 | 0.3035 | 0.3118 |
| Relative humidity RMSE (percentage points) | 19.2019 | 11.2687 | 10.0833 | 11.3874 |
| UV index RMSE | 1.5166 | 1.1741 | 1.1280 | 1.4527 |
| Wind speed RMSE (km/h) | 3.9178 | 2.3893 | 2.3763 | 2.3710 |
| Wind angular MAE (°) | 51.2285 | 30.5863 | 35.3324 | 34.2914 |
| Rain occurrence Brier score | 0.2239 | 0.0992 | 0.1007 | 0.1012 |
| Wet-case recall at a 0.5 threshold | 25.28% | 0.00% | 1.00% | 2.72% |

Tests verified the exact-hour contract, a short-history stable statistical fallback, stored-model reload, and preservation of already stored forecasts and reference matches on retry. The live local promotion compared old and new artifacts on identical validation rows. The incumbent forest stayed active for precipitation; LSTM serves AQI and liquid rain; a frozen daily profile serves UV; SARIMAX serves temperature, rain occurrence, humidity, wind speed and direction. The holdout did not decide promotion. The [executed notebook](../notebooks/04_model_experiments.ipynb) and `artifacts/registry/20261205T081642122663Z/metrics.parquet` record the primary per-lead results. `supplemental_full_holdout.parquet` in that registry directory records the expanded scores.

TreeSHAP ran against the new forest. Its 4,320 records contain version, target, lead, sampled origin, global mean absolute contribution, and individual signed contribution. Reconstructed predictions had at most 1.14e-13 difference from the raw forest output. This is a model explanation for a validation forecast.

## Live pipeline, agent failure cases and dashboard

The isolated fresh test stored two keyless feeds with 24 records each. It wrote a 357-column operational feature row (64 populated columns with cold-start lookback gaps) and issued **216 finite forecasts** for 09:00 UTC, valid from 10:00 UTC on December 5 through 09:00 UTC on December 6. Actual source captures, versioned inference, persisted notices, report, audit logs and dashboard retrieval were exercised. Two runs of the same issue left 216 predictions, **28 unique advisories**, a single report and four node decisions. The 28 real rule outputs were 24 modeled AQI advisories and four modeled UV advisories. Tests separately exercise all six categories and all three audiences.

Advisories now have a per-issue snapshot, so a newer clear forecast supersedes a previous alert in the dashboard while history is retained. A report interrupted after alert persistence can resume on replay. Drift reported insufficient prospective data and insufficient matured errors for the fresh run. Simulated threshold regressions tested durable dispatch, retries and completion acknowledgement. Groq mocked success, invalid-response and transport-failure tests are separate from the live deterministic fallback. The live fallback reason was missing configuration.

The audited dashboard served `http://127.0.0.1:8502`; its health endpoint returned `ok`. All seven tabs, four rendered charts, six EDA images, metric and lead filter interactions, the empty state and the redacted storage error state were checked with Streamlit AppTest. A responsive layout rule is in the source. Browser automation could not establish a verified dashboard tab. Automatic review rejected selecting a window that had not been identified as the dashboard because unrelated private content could have been exposed. Visual and mobile inspection remain open.

For the running audited version, start the app with `ARTIFACT_DIR=artifacts/audit/e2e` and the port 8502 command below. For routine local use and a freshly trained version, use the [README commands](../README.md).

```powershell
$env:ARTIFACT_DIR='artifacts/audit/e2e'
.\venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8502 --server.headless true --browser.gatherUsageStats false
```

## External services and acceptance steps

| Service | Actual audit status | Required action |
|---|---|---|
| Open-Meteo | Forecast weather, forecast CAMS, ERA5 history and CAMS history succeeded, 24 rows per endpoint; keyless | Confirm the planned public use fits the API terms and retain attribution. |
| OpenWeather | `OPENWEATHER_API_KEY` missing; authentication skipped | At [OpenWeather API Keys](https://home.openweathermap.org/api_keys), generate an ongoing-Free key and put it into the ignored local `.env`. |
| AQICN | `AQICN_API_KEY` missing; authentication skipped | Obtain the token through [AQICN](https://aqicn.org/data-platform/token/) and put it into `.env`. Keep station reads transient under current permissions. |
| Hopsworks | Key, host and project missing; authentication skipped | Confirm Free availability and quotas. Set `HOPSWORKS_API_KEY`, `HOPSWORKS_PROJECT`, and `HOPSWORKS_HOST` only in `.env` or the authorized secret store, then use the diagnostic and write/reload acceptance steps. |
| Groq | `GROQ_API_KEY` missing; authentication skipped | Create a key for a verified [Free Groq project](https://console.groq.com/keys) and put it into `.env`. |
| GitHub Actions and Streamlit Community Cloud | The public Actions API listed six failed workflow records on commits `159d8cc` and `152e026`. Each of the three latest failed records had zero jobs. All three committed workflow files at `159d8cc` were placeholder comments. The updated local workflows are unpublished. The public dashboard URL is pending. | Authorize repository push, free-runner use and public deployment after local review and cloud acceptance. |

The cloud adapter now trains from a labeled Feature View and scopes registration, event logs and registry persistence. The SDK round trip was exercised with mocks. Hosted authorization, Feature Group inserts, Feature View retrieval, registry downloads and remote log persistence are separate acceptance checks. GitHub dispatch writes are scoped to a separate job, and provider secrets are scoped to the consuming steps. Daily training currently reuses a seeded reference cohort; once new mature reference data are available, rebuild and seed a refreshed purged cohort. See the [deployment runbook](deployment.md) and [service costs](service_costs.md).

## Requirement-to-evidence matrix

| # | Original requirement | Implementation | Verification method | Actual result | Status | Remaining issue |
|---:|---|---|---|---|---|---|
| 1 | Fetch and normalize raw weather and air data | `src/ingestion/`, `pipelines/cloud_pipeline.py` | Live diagnostics and fresh hourly run | Four Open-Meteo archive/forecast endpoints returned 24 rows each. The fresh run stored 48 source rows with UTC and provenance. | PASS | Optional Open-Meteo data supplement the required providers below. |
| 2 | OpenWeather API | `src/ingestion/openweather.py`, `src/ingestion/diagnostics.py` | Mocked tests and live diagnostic preflight | Current weather and separate 1–5 AQI adapters loaded. Live authentication was skipped because the key was absent. | DEFERRED | Authorize an ongoing Free account and enter the key locally. |
| 3 | AQICN API | `src/ingestion/aqicn.py`, `src/ingestion/diagnostics.py` | Mocked tests and restricted-input regressions | Token, station age and identity checks are implemented. Storage rejects AQICN rows. Live authentication was skipped. | DEFERRED | Obtain the token and confirm applicable public-use permissions if needed. |
| 4 | Time-align and fuse sources with documented priority and AQI scale separation | `src/features/alignment.py`, `reports/data_sources.md` | Reference rebuild and preprocessing tests | ERA5 and CAMS aligned to 17,472 UTC hours. AQI scales and product types stayed distinct. | PASS | — |
| 5 | Causal imputation and time, lag, rolling and change features | `src/features/cleaning.py`, `src/features/engineering.py` | Rebuild plus imputation and lookback tests | 357 feature columns generated. Short gaps use eligible past values only; raw reference labels stay unfilled. | PASS | — |
| 6 | Persist raw weather, air and engineered data in Hopsworks Feature Groups | `src/storage/feature_store.py`, `pipelines/cloud_pipeline.py` | Offline SDK signature check and mocked inserts | Current adapter and local equivalent exercised. Live Feature Group create, write, query and quota checks pending. | EXTERNAL VERIFICATION PENDING | Verify with a scoped ongoing Free project. |
| 7 | Share preprocessing between historical backfill and hourly features; collect sufficient history | `pipelines/backfill_pipeline.py`, `pipelines/feature_pipeline.py` | Executed complete cached backfill and fresh hourly run | Reused 1,456 source-days with zero incomplete days. Both paths called the same point-in-time feature builder. | PASS | — |
| 8 | Exact targets 1–24, reserve final incomplete origins, prevent leakage | `src/features/targets.py`, `src/features/training_data.py`, `pipelines/training_pipeline.py` | Target count, timestamp and cutoff regressions | 419,328 target rows. Final 24 incomplete origins stayed out of training; 48 other origins were purged at evaluation boundaries. | PASS | — |
| 9 | Forecast Agent uses the latest eligible features and best models | `src/agents/forecast_agent.py`, `src/features/ifs_serving.py`, `pipelines/weather_benchmark.py` | Matched IFS benchmark, strict live capture, and shadow scoring | The active calendar registry remains stable; an experimental 28-field numerical issue supplied all 24 horizons. | PARTIAL | Verify mature shadow outcomes, numerical CAMS parity, and validated promotion. |
| 10 | Read training features and targets from Hopsworks Feature View | `src/storage/feature_store.py`, `pipelines/cloud_pipeline.py` | Installed SDK contract review and mocked labeled retrieval | Training now reads a Feature View with primary keys and aligned labels. | EXTERNAL VERIFICATION PENDING | Live labeled read and dataset lineage. |
| 11 | Train SARIMAX, Random Forest and LSTM | `pipelines/training_pipeline.py`, `src/models/` | Refit and reload three actual model artifacts | All three families fit and scored; registry version 20261205T081642122663Z. The selected statistical specification uses Statsmodels AR(0) with seasonal terms. | PASS | — |
| 12 | Compare against a true 24-hour seasonal-naive forecast | `src/models/baseline.py`, `src/models/persistence.py`, `pipelines/weather_benchmark.py` | Exact target-minus-24-hour comparison and availability test | Retrospective baseline evaluated on both frozen cohorts alongside the daily profile and the trained families. The as-of baseline had zero populated lead rows. | PARTIAL | Evaluate live daily persistence when compatible values become timely. |
| 13 | Chronological folds; RMSE, MAE, R², rain probability and circular direction metrics | `src/models/evaluation.py`, `pipelines/training_pipeline.py` | Purged clock validation and artifact recomputation | All four families scored on 2,597 complete test origins. Per-lead metrics and coverage are persisted for the primary test. Constant-label R² stays undefined. | PASS | — |
| 14 | Promote only when comparable validation improves | `src/storage/model_registry.py` | Live local registry refit and re-scoring with an incumbent | Validation-only promotion kept the incumbent forest for total precipitation when the new candidate failed the joint baseline/incumbent gate. | PASS | — |
| 15 | Hopsworks model registration, versioned retrieval and evidence | `src/storage/model_registry.py`, `pipelines/cloud_pipeline.py` | Mocked upload, idempotent lookup and download | Registry adapter passes tests; new cloud registration and actual artifact download await authentication. | EXTERNAL VERIFICATION PENDING | Verify remote save, version and reload with project permissions. |
| 16 | Four LangGraph nodes and persistent shared state | `src/agents/graph.py`, `src/storage/feature_store.py` | Fresh run and same-origin replay | Forecast, Alerts, Report and Drift each left a persistent decision. Replay kept four decisions and one report. | PASS | — |
| 17 | Forecast all six categories at all 24 horizons | `src/agents/forecast_agent.py`, `src/storage/forecast_ledger.py` | Load saved models and check exact UTC forecast keys | 216 finite rows across nine output series with 24 exact leads, including hour 24. | PASS | — |
| 18 | Forecast Ledger and persistent agent state in Hopsworks | `src/storage/forecast_ledger.py`, `src/agents/` | Local persisted ledger, SDK-shape tests | Local replay kept the original forecast values and any matched reference results. Remote durability remains unverified. | EXTERNAL VERIFICATION PENDING | Verify actual Hopsworks round trips across independent runners. |
| 19 | Deterministic hazard rules for six metric categories and three audiences | `src/agents/alert_agent.py`, `config/alert_thresholds.yaml` | All-category tests, retrospective replay, and fresh forecast screening | Two episodes covered 28 flagged hours. Test evidence includes severity changes, misses, false alarms, and replay. | PASS | Rule advisories use modeled-reference forecasts. |
| 20 | Daily and alert-triggered factual weather report with deterministic fallback | `src/agents/report_agent.py` | Real fallback run and advisory recovery regression | One timestamped report persisted. A retry can finish reporting an alert that was already recorded. | PASS | — |
| 21 | Groq wording or emphasis from factual forecast data | `src/utils/llm_client.py`, `src/agents/report_agent.py` | Mocked accepted, invalid, timeout and rejected-response tests | Whitelisted emphasis and safe fallback exercised. Live response, latency and authentication are unverified. | DEFERRED | Authorize Free Groq and supply the key locally. |
| 22 | Live feature drift and measured model error drift detection | `src/agents/drift_agent.py`, `src/monitoring/` | Live scoring status, simulated gradual and sudden shifts, and durable retry tests | Cooldown, retry expiry and unchanged-evidence suppression passed. Actual run had insufficient mature errors. | PARTIAL | Accumulate applicable reference errors and verify drift prospectively. |
| 23 | Team notification and automatic drift-requested retraining | `src/agents/drift_agent.py`, `.github/workflows/hourly_pipeline.yml` | Local request replay and workflow inspection | Requests are durable and a gated dispatch job emits a GitHub warning and summary. Hosted notification and dispatch are unverified. | EXTERNAL VERIFICATION PENDING | Verify hosted dispatch and the team’s notification routing. |
| 24 | Hopsworks decision, LLM, failure, drift and retraining logs without secrets | `src/storage/feature_store.py`, `src/agents/`, `src/utils/llm_client.py` | Local ledger and failure/redaction tests | Local decisions, report fallback and drift statuses persisted. Public view omits prompts and responses. Remote log writes await authentication. | EXTERNAL VERIFICATION PENDING | Verify Hopsworks tables, access controls and retention. |
| 25 | Run the feature, forecast and agent workflow hourly on GitHub Actions | `.github/workflows/hourly_pipeline.yml` | YAML, permission and local execution checks | Hourly cron and manual dispatch configured. Serverless persistence is designed around Hopsworks instead of runner disks. | EXTERNAL VERIFICATION PENDING | Verify a hosted hourly run with authorized cloud secrets and quota. |
| 26 | Daily training and drift-triggered retraining | `.github/workflows/training_pipeline.yml`, `pipelines/cloud_pipeline.py` | YAML, concurrency and request replay checks | Daily cron and manual/drift dispatch defined. Training is serialized. It currently refits the seeded labeled reference snapshot. | EXTERNAL VERIFICATION PENDING | Verify hosted training and a refreshed mature reference cohort. |
| 27 | Automated tests on GitHub Actions | `.github/workflows/tests.yml`, `tests/` | Local suite, isolated checkout, Actionlint and Linux dependency review | All 109 local tests passed twice. Hosted Linux execution and the account billing gate are unverified. | EXTERNAL VERIFICATION PENDING | Authorize free runner usage and verify a hosted CI run. |
| 28 | Dashboard forecast, reports, alerts, activity, EDA, evaluation, drift and failure views | `dashboard/app.py`, `dashboard/data.py` | Loopback health, real-artifact AppTest and cold/error tests | Seven tabs rendered without exceptions. The viewed metric and lead filters changed; stored forecasts, reports, advisories and metrics were retrieved. | PASS | Mobile visual inspection awaits an authorized dashboard browser window. |
| 29 | SHAP global and individual explanation for the fitted model | `src/models/explainability.py`, `dashboard/app.py` | Regenerated and checked TreeSHAP against the fitted forest | 4,320 records. Per-origin base plus signed contributions reconstructed the raw output with maximum error 1.14e-13. | PASS | SHAP coverage applies to the forest. |
| 30 | Publicly accessible Streamlit dashboard | `dashboard/app.py`, `reports/deployment.md` | Loopback HTTP health only | The local process answered its health endpoint. The workspace has no verified public URL. | DEFERRED | Authorize Community Cloud deployment after hosted data acceptance. |
| 31 | Professional README and project report with required implementation findings | `README.md`, `reports/project_report.md`, `reports/final_project_audit.md` | Documentation walkthrough against source, artifacts and results | Run commands, evidence, architectural decisions and unresolved limitations are recorded. | PASS | — |
| 32 | Complete repository and final GitHub URL submission | `PROJECT_REQUIREMENTS.md`, `README.md`, `reports/deployment.md` | Git index and remotes reference check | Audit changes are local, hosted acceptance and the public link are outstanding. | DEFERRED | Authorize commit and push after review, obtain public URL, then submit repository URL. |

## Known limitations

- The active model contract is calendar-only. It can run at any issuance, but it cannot respond to changes in numerical weather predictors. Independent station accuracy, the true previous-day seasonal baseline, and prospective model drift still need evidence.
- Rain probabilities beat the frozen profile on Brier score but had low recall. Use the audit's separately recorded baseline comparisons when discussing model quality.
- The remote registries and local paths must stay restricted to trusted writers because the fitted Python artifact format uses joblib deserialization. The direct-version advisory and credential pattern scans are limited checks.
- New daily data integration, Linux execution, real provider access, visual mobile checks and hosted acceptance remain open.
