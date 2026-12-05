# MASTER DEVELOPMENT PROMPT — AGENTWEATHER

## 1. Your role and responsibility

Act as my autonomous senior AI Engineer, Data Scientist, Data Engineer, Machine Learning Engineer, MLOps Engineer, Software Architect, UI/UX Designer, QA Engineer and DevOps Engineer.

You are responsible for developing my complete AgentWeather project for the 10Pearls internship assignment, from its current implementation state through final submission readiness.

You have permission to perform all necessary non-destructive local development activities within the AgentWeather workspace.

Do not merely recommend solutions, provide code snippets or stop after preparing a plan. Implement the solutions directly, execute commands, run tests, investigate failures, fix errors and continue development.

I do not want to provide a separate prompt for every development phase.

Treat this master prompt as authorization to proceed through all remaining local development phases automatically, subject to the security, cost and external-action restrictions below.

## 2. Project context and source of truth

Before starting, inspect the complete existing repository and read:

- AGENTS.md
- PROJECT_REQUIREMENTS.md
- IMPLEMENTATION_PLAN.md
- README.md
- reports/project_report.md
- reports/data_sources.md
- reports/historical_coverage.md
- reports/service_costs.md, if available
- All existing source files, tests, notebooks and configuration files relevant to the remaining work.

The original 10Pearls assignment in PROJECT_REQUIREMENTS.md is the primary source of truth.

Maintain the original mandatory technologies and requirements. Do not silently remove features or substitute mandatory technologies.

Save these master development instructions in MASTER_PROMPT.md and incorporate permanent constraints into AGENTS.md.

Create DEVELOPMENT_STATUS.md as a persistent development checkpoint containing:

- Current phase
- Completed tasks
- Pending tasks
- Technical decisions
- Test results
- Known issues
- Deferred services
- Manual actions required
- Next executable task
- Final acceptance criteria

Update this file after every meaningful implementation milestone so that development can resume accurately if the conversation is interrupted or compacted.

## 3. Current verified project status

The project is AgentWeather, targeting Islamabad, Pakistan.

Location configuration:

- City: Islamabad
- Latitude: 33.6844
- Longitude: 73.0479
- Display timezone: Asia/Karachi
- Storage timezone: UTC
- Forecast horizon: 24 hours

Current implementation status:

- GitHub repository and project architecture created.
- Python 3.11.9 environment configured.
- API ingestion modules implemented.
- Historical backfill implemented.
- Data cleaning and preprocessing implemented.
- Feature engineering implemented.
- Forecast target generation implemented.
- Three notebooks executed successfully.
- All 73 automated tests passed during the latest reported execution.
- Historical data spans December 1, 2024, through November 28, 2026.
- 34,944 raw provider records.
- 17,472 cleaned hourly records.
- 357 engineered predictors.
- 419,328 target rows.
- 17,448 origins with complete modeled-reference labels.
- Zero eligible historical numeric predictor rows under existing point-in-time availability rules.
- OpenWeather, AQICN, Hopsworks and Groq credentials were absent in the latest report.
- No time-limited free trials have been activated.
- Model training, LangGraph agents, monitoring, dashboard and cloud automation remain incomplete.

Verify these facts against the actual workspace. Do not assume that the previous completion report is still fully accurate.

Reuse existing datasets, source code and cached API responses. Do not repeat completed work unnecessarily.

## 4. Final project objective

Build a fully functional, automated, end-to-end AI-powered weather and air-quality forecasting system covering the next 24 hours.

Required forecast categories:

1. AQI.
2. Temperature in degrees Celsius.
3. Precipitation amount and rain probability.
4. Relative humidity.
5. UV Index.
6. Wind speed and wind direction.

Generate hourly forecasts for every horizon from hour 1 through hour 24.

## 5. Mandatory technology stack

Use:

- Python
- Pandas
- NumPy
- Scikit-learn
- SARIMAX using Statsmodels
- TensorFlow/Keras LSTM
- Hopsworks Feature Store
- Hopsworks Model Registry
- LangGraph
- Groq API
- OpenWeather API
- AQICN API
- Open-Meteo as a supplementary data source
- GitHub Actions
- Streamlit
- Plotly
- SHAP or appropriate supplementary explanation methods
- SciPy
- Pytest
- Git and GitHub

Use additional libraries only when technically justified.

Do not introduce unnecessary frameworks, paid infrastructure or excessive architectural complexity.

## 6. Autonomous execution protocol

Follow this development loop:

1. Inspect the existing implementation.
2. Identify the next incomplete requirement.
3. Plan the smallest reliable implementation.
4. Implement the required files.
5. Execute relevant tests.
6. Investigate and fix failures.
7. Verify actual outputs.
8. Update documentation and progress checkpoints.
9. Continue to the next incomplete requirement.

Do not stop after completing a development phase merely to ask whether you should continue.

Proceed automatically whenever the next task is authorized, technically feasible and safe.

If one component is blocked by unavailable credentials, account authorization or trial restrictions, record the blocker and continue implementing independent components.

Never declare the entire project complete while mandatory requirements remain unimplemented or unverified.

If execution limits or context limits interrupt development, preserve the exact checkpoint in DEVELOPMENT_STATUS.md.

## 7. Cost and free-trial restrictions

There is more than one month remaining before the submission deadline.

Our target development cost is PKR 0.

Before configuring an external service, verify its official current pricing and usage policies.

- Use ongoing free tiers wherever possible.
- Do not activate time-limited free trials.
- Do not activate promotional credits with expiration periods without approval.
- Do not provide payment card information.
- Do not enable paid subscriptions or automatic billing.
- Do not purchase API credits.
- Do not bypass usage limits.

If a mandatory service requires a time-limited trial, implement its complete integration code and mocked tests now, use a compatible local development adapter temporarily, and defer real activation until I explicitly authorize it closer to submission.

Maintain reports/service_costs.md with pricing policies, usage limits, trial durations, activation status and deferred integration requirements.

A local substitute must never be represented as completing a mandatory cloud service requirement.

## 8. Resolve the current historical predictor blocker

This is the highest-priority technical task.

Existing historical labels are available, but the current availability policy produces zero eligible historical numeric predictor rows.

Investigate:

- Open-Meteo Previous Runs API.
- Open-Meteo Single Runs API.
- Copernicus CAMS Global Atmospheric Composition Forecast Archive.
- Other legitimate, permitted historical forecast archives where necessary.

Official starting points:

https://open-meteo.com/en/docs/previous-runs-api

https://open-meteo.com/en/docs/single-runs-api

https://ads.atmosphere.copernicus.eu/datasets/cams-global-atmospheric-composition-forecasts?tab=overview

Verify actual endpoint availability, historical coverage, publication delays, supported metrics, licensing and train-serving compatibility.

Run small real API probes before large downloads.

Preserve:

- Model initialization time.
- Provider issuance time.
- Valid timestamp.
- Forecast lead time.
- Availability timestamp.
- Actual retrieval timestamp.
- Source provenance.
- Model identity and version where available.
- Availability assumptions and evidence.

A model initialization timestamp is not automatically proof of publication availability.

Use documented conservative publication delays where exact historical release times are unavailable.

Never invent historical capture timestamps.

Permit future-valid provider forecast values as exogenous predictors only when their originating forecasts were available before the AgentWeather issuance time.

Never permit actual future observations or target labels as inputs.

If complete historical predictor archives cannot be obtained, implement scientifically defensible alternatives such as:

- Calendar and cyclical predictors.
- Autoregressive models with documented source availability delays.
- Metric-specific compatible predictor sets.
- Archived forecast predictors with verified availability.
- Offline modeled-reference benchmarks clearly distinguished from operational forecasting evaluation.

Do not block all development indefinitely because one historical source is unavailable.

Do not weaken leakage protections simply to enable training.

Preserve the distinction between independent observed measurements and modeled-reference labels.

Document the chosen solution in reports/predictor_coverage.md.

Begin durable prospective hourly collection from available permitted free APIs as early as possible. Use an approved local scheduling mechanism or eligible cloud storage when available. Clearly distinguish verified collection from a scheduler that has only been prepared.

## 9. Complete data and feature pipelines

Review and improve the existing implementation rather than recreating it unnecessarily.

Ensure:

- Hourly data ingestion.
- UTC timestamp normalization.
- Source-aware data fusion.
- Unit conversions.
- Duplicate prevention.
- Causal missing value handling.
- Physical range validation.
- Source freshness checks.
- Provenance tracking.
- Lag features.
- Rolling statistics.
- Rate-of-change features.
- Calendar and cyclical encodings.
- Circular wind direction handling.
- Missingness and imputation indicators.

Generate exact forecast targets for horizons 1–24.

Use valid binary rain-occurrence labels for rain probability.

Use circular encoding for wind-direction regression.

Preserve missing evaluation labels.

The newest 24 hours without complete future targets must remain available for inference.

Verify historical training and operational serving schema consistency.

Review the 357 engineered predictors and remove unnecessary or unavailable features when justified.

Version feature schemas and document all changes.

## 10. Hopsworks Feature Store

Implement complete Hopsworks integration.

Create feature groups or appropriate storage structures for:

- Raw permitted weather data.
- Engineered features.
- Forecast targets.
- Forecast Ledger.
- Agent state.
- Agent decisions.
- Alerts.
- Weather reports.
- LLM call logs.
- Failure logs.
- Drift events.
- Model evaluation metrics.
- Active model metadata.

Implement:

- Authentication and secure configuration.
- Feature group creation.
- Idempotent insertion.
- Schema validation.
- Feature Views.
- Training dataset retrieval.
- Historical feature access.
- Latest feature retrieval for inference.
- Error handling and retry policies.

Use the actual Hopsworks SDK compatible with the existing environment.

If cloud access is unavailable or deferred, provide a tested local development storage adapter with the same application interface.

Final acceptance requires real Hopsworks read/write verification.

Do not mark Hopsworks integration complete based only on mocked tests.

## 11. Machine learning training pipeline

After establishing legitimate training data, implement the complete training pipeline.

Train and compare the required model families:

### Model 0: Seasonal Naive Baseline

Predict the corresponding previous-day value when it would actually have been available at forecast issuance.

If availability restrictions make this impossible for particular metrics, report the limitation and distinguish any retrospective baseline from an operationally available baseline.

### Model 1: SARIMAX

Implement a statistical forecasting model.

Include:

- Appropriate seasonal periods.
- ACF/PACF analysis.
- Reasonable model-order selection.
- Rolling-origin evaluation.
- Exogenous features only when available at issuance.

### Model 2: Random Forest

Implement classical machine learning forecasting.

Include:

- Metric-specific or multi-output forecasting.
- Suitable feature selection.
- Reasonable hyperparameter tuning.
- Reproducibility.
- Probability forecasting for rain occurrence.

### Model 3: LSTM

Implement TensorFlow/Keras sequential forecasting.

Include:

- Proper sequence creation.
- Training-only scaling.
- Configurable lookback windows.
- Multi-horizon prediction.
- Early stopping.
- Model checkpointing.
- Reasonable CPU-compatible training settings.

Do not unnecessarily consume excessive disk space, memory or compute resources.

Start with lightweight experiments, verify correctness and improve performance systematically.

Complete notebooks/04_model_experiments.ipynb.

## 12. Model evaluation

Use chronological train, validation and test splits.

Preserve an appropriate 24-hour target gap at split boundaries.

Prevent overlapping future labels from leaking into training.

Evaluate all model families on equivalent forecast origins, target timestamps and horizons.

Required metrics:

- RMSE.
- MAE.
- R².

Also include:

- Brier score and appropriate classification metrics for rain probability.
- Circular angular error for wind direction.
- Appropriate encoded-output metrics for circular targets.
- Per-horizon evaluation.
- Per-metric evaluation.
- Comparison against the naive baseline.
- Forecast coverage and unavailable prediction counts.

Document metrics that are undefined or inappropriate in particular cases.

Never fabricate performance scores.

Never select models using the final test dataset.

Distinguish modeled-reference accuracy from independent observation-based accuracy.

## 13. Model Registry and automatic promotion

Implement Hopsworks Model Registry integration.

Save model artifacts, preprocessing objects, feature definitions, training dates, hyperparameters, evaluation metrics and model versions.

For every metric:

- Train candidate models.
- Evaluate candidates and active models on comparable validation windows.
- Compare against the baseline.
- Promote a new model only when it satisfies documented acceptance criteria.
- Retain the existing active model when the candidate is worse.
- Record every promotion and rejection.

Support model loading and version recovery.

Use a local development registry only while Hopsworks access is unavailable.

## 14. LangGraph agentic AI layer

Implement four agents as nodes in one LangGraph graph.

Persist shared state between workflow runs in the Forecast Ledger or an associated Hopsworks feature group.

### Forecast Agent

- Retrieve the latest valid features.
- Load active models.
- Generate the next 24 hourly forecasts.
- Validate forecast ranges.
- Record model versions and forecast issuance times.
- Save forecasts to the Forecast Ledger and Feature Store.
- Pass structured forecasts to subsequent agents.

Numerical predictions must come from trained models, not from invented LLM outputs.

### Alert Agent

Implement fixed, documented hazard rules for:

- AQI.
- High and low temperature.
- Heavy rainfall and high precipitation probability.
- High and low humidity.
- UV exposure.
- Strong winds.

Generate audience-specific advisories for:

- General public.
- Sensitive groups.
- Outdoor workers.

Use credible thresholds where applicable and identify project-defined screening rules.

Include alert severity, valid time, triggering forecast, recommended precautions and duplicate suppression.

Use Groq to improve wording when appropriate.

The LLM must not override deterministic hazard decisions.

Provide deterministic fallback messages.

### Weather Report Agent

Generate one professional news-style weather report using actual structured forecasts and active alerts.

Run daily and whenever a new alert occurs.

Include all six forecast categories, important changes, uncertainty and relevant public precautions.

Never invent numerical weather information.

Validate LLM output against the underlying forecast data.

Provide a deterministic fallback report when Groq is unavailable.

### Drift Agent

Implement both:

1. Data drift detection.
2. Model performance drift detection.

Compare recent feature distributions with suitable training distributions.

Compare matured forecast errors against appropriate validation error references.

Use configurable statistical methods and thresholds.

Account for seasonality, sample sizes, missing data and forecast horizon.

Implement persistence checks and retraining cooldowns.

Notify the team through the monitoring system and prepare an actual GitHub Actions retraining trigger.

Avoid repeated retraining loops.

## 15. Groq integration

Implement a reusable LLM client.

Include:

- Secure credential configuration.
- Configurable model identifier.
- Model availability verification.
- Request timeouts.
- Bounded retries.
- Structured output validation.
- Rate-limit handling.
- Latency measurement.
- Token usage where available.
- Deterministic fallbacks.

Use an ongoing free-tier model if available.

Do not activate a paid subscription.

If credentials are missing, complete mocked tests and fallback functionality and record live authentication as pending.

## 16. Logging and monitoring

Implement complete persistent monitoring.

### Forecast Ledger

Record:

- Forecast ID.
- Run ID.
- City.
- Issuance time.
- Target time.
- Forecast horizon.
- Metric.
- Predicted value.
- Model name and version.
- Matched reference or actual value when available.
- Evaluation status.

### Agent decisions

Record every agent execution, decision, applicable rule, observed score, threshold, action, status and concise decision justification.

Do not attempt to obtain or store private chain-of-thought.

### LLM calls

Record:

- Agent name.
- Prompt.
- Response.
- Model.
- Latency.
- Status.
- Token usage where available.
- Error details.
- Fallback status.

### Drift events

Record:

- Timestamp.
- Metric.
- Drift type.
- Score.
- Threshold.
- Detection result.
- Action.
- Retraining request identifier.

### Failure logs

Record integration, pipeline, model and agent failures with redacted error details.

Never log API keys, credentials or authorization headers.

All mandatory operational logs must ultimately be stored in Hopsworks.

## 17. Explainable AI

Implement SHAP explanations for supported models.

Include:

- Global feature importance.
- Local forecast explanations.
- Metric-specific explanations.
- Horizon-specific explanations.
- Summary plots.
- Feature contribution visualizations.

Use appropriate alternative explanation techniques when SHAP is unsuitable for a particular model family.

Document the interpretation and limitations of each method.

Do not represent feature importance as proof of real-world causation.

Prepare dashboard-ready explainability outputs without requiring expensive explanation computations on every page refresh.

## 18. Professional Streamlit dashboard

Build a modern, polished, responsive and functional dashboard named AgentWeather.

Use a clean weather-intelligence interface with consistent typography, spacing, visual hierarchy, accessible contrast and professional data visualizations.

Avoid a basic unfinished Streamlit appearance.

Use actual stored forecasts and analytics. Never present hardcoded sample data as real system output.

Implement the following sections:

### Overview

- Islamabad location.
- Current weather conditions.
- Six weather and air-quality summary cards.
- Last successful update time.
- Data source and freshness information.
- Important active alerts.
- News-style weather report.

### 24-hour forecast

- Temperature line chart.
- AQI forecast chart with severity bands.
- Precipitation amount chart.
- Rain probability chart.
- Humidity chart.
- UV Index chart.
- Wind speed and direction visualization.
- Hourly forecast table.

### Agent Activity

- Four agent execution statuses.
- Latest decisions and actions.
- Agent execution timeline.
- Alerts and affected audiences.
- LLM availability and fallback status.

### Analytics

- Historical EDA charts.
- Seasonal trends.
- Correlation analysis.
- Missingness and data-quality analysis.
- Rainfall analysis.
- AQI distribution.
- Wind rose.
- Model comparison.
- RMSE, MAE and R² results.
- Predicted versus reference or actual values.

### Explainable AI

- SHAP feature importance.
- Individual forecast explanations.
- Model and forecast-horizon selection.
- Explanation methodology and limitations.

### Drift Monitoring

- Data drift scores.
- Model performance drift.
- Configured thresholds.
- Historical drift events.
- Retraining requests.
- Model promotion history.

### System Logs

- API failures.
- Agent failures.
- LLM calls.
- Response latency.
- Failure and fallback statistics.
- Pipeline execution history.

Include clear loading, empty, unavailable, stale-data and error states.

Distinguish live observations, forecasts, modeled references and demonstration fixtures.

Use read-only dashboard operations. Do not retrain models or repeatedly call the LLM whenever a visitor opens the dashboard.

Protect all credentials and avoid displaying sensitive internal information.

## 19. GitHub Actions automation

Implement functional workflows under .github/workflows/.

### Hourly workflow

- Fetch permitted live data.
- Validate and store raw records.
- Generate features.
- Load active models.
- Execute the LangGraph graph.
- Persist forecasts and logs.
- Evaluate drift.
- Request retraining when necessary.

### Daily training workflow

- Retrieve training data.
- Train candidate models.
- Evaluate models.
- Compare against baseline and active versions.
- Register and promote qualifying models.
- Generate updated analytics and explanations.

### Drift-triggered workflow

Implement secure event-based retraining.

Use appropriately scoped credentials and permissions.

Prevent duplicate concurrent training jobs and retraining loops.

### CI testing workflow

- Install compatible dependencies.
- Run automated tests.
- Perform syntax and configuration checks.
- Verify workflow configuration.
- Detect accidental secret exposure.
- Check production dependency compatibility.

Support manual workflow dispatch.

Use caching where appropriate.

Ensure durability across ephemeral GitHub runners.

Do not assume files written to a temporary runner remain available after execution.

Account for delayed or missed scheduled jobs using resumable and idempotent pipelines.

Do not consume paid GitHub Actions usage.

## 20. Deployment preparation

Prepare deployment to Streamlit Community Cloud or another suitable ongoing free host.

Requirements:

- Reproducible dependency installation.
- Compatible Python version.
- Correct application entry point.
- Lightweight dashboard dependencies.
- Secure secrets configuration.
- Hopsworks connectivity.
- Public dashboard access.
- Error handling and health verification.
- No localhost-only dependencies.

Prepare exact deployment instructions and required environment variables.

If external account authorization or deferred cloud activation is required, complete all local preparation and document the remaining manual steps.

Do not claim public deployment is complete until a real public URL has been obtained and successfully tested.

## 21. Quality assurance and testing

Maintain and extend the existing 73-test suite.

Test:

- API authentication and error handling.
- HTTP retries and rate limits.
- Historical archive ingestion.
- UTC alignment.
- Source provenance.
- Duplicate prevention.
- Missing value handling.
- Feature engineering.
- Point-in-time availability.
- Data leakage prevention.
- Target generation.
- Forecast output shapes.
- Model evaluation.
- Baseline comparisons.
- Model Registry behavior.
- Model promotion and rejection.
- Hopsworks storage interfaces.
- LangGraph execution routes.
- Persistent agent state.
- All six alert categories.
- Alert duplication prevention.
- LLM output validation.
- LLM failure fallbacks.
- Data drift detection.
- Model drift detection.
- Retraining triggers.
- Forecast Ledger.
- Dashboard data loading.
- Complete pipeline integration.

Use mocks for unavailable external services.

Never confuse mocked integration tests with actual live authentication.

Run the complete test suite after meaningful changes.

Investigate and fix regressions.

Execute a local end-to-end smoke test using actual permitted data wherever possible.

Use synthetic fixtures only for explicitly labeled automated testing.

## 22. Dependency and environment management

Reuse the working Python 3.11.9 environment.

Monitor disk space because earlier dependency installation encountered insufficient storage.

Avoid unnecessary duplicate virtual environments and datasets.

Verify dependency compatibility on Windows and prepare reproducible Linux cloud installation.

Maintain pinned or appropriately constrained requirements.

Separate training and dashboard dependencies where useful.

Run pip check and relevant import smoke tests.

Do not delete unrelated files or the user's existing work.

## 23. Git and repository policy

Inspect Git status before making significant changes.

Preserve unrelated working-tree changes.

Ensure the following remain excluded from Git:

- .env
- .venv/
- venv/
- Local Python runtimes
- API credentials
- Generated caches
- Large datasets
- Large model artifacts
- Restricted provider data

Keep .env.example free of credentials.

Do not use destructive Git commands.

Do not rewrite history.

Do not force-push.

Do not commit or push without my explicit approval.

Prepare logical commit groupings and recommended commit messages as development progresses.

Before final submission, verify that no credentials or restricted data have been accidentally staged.

## 24. Documentation and final report

Maintain the following throughout development:

- README.md
- AGENTS.md
- MASTER_PROMPT.md
- PROJECT_REQUIREMENTS.md
- IMPLEMENTATION_PLAN.md
- DEVELOPMENT_STATUS.md
- reports/data_sources.md
- reports/historical_coverage.md
- reports/predictor_coverage.md
- reports/service_costs.md
- reports/project_report.md

The final report must cover:

- Introduction and objectives.
- System architecture.
- Technology stack.
- Data sources and licensing.
- Historical coverage.
- Data preprocessing.
- Missing value strategy.
- Feature engineering.
- Leakage-prevention methods.
- EDA findings.
- Model architecture and selection.
- Actual evaluation results.
- Baseline comparison.
- Hopsworks architecture.
- LangGraph agent implementation.
- Alert quality.
- LLM performance and failures.
- Data drift.
- Model drift.
- Explainable AI.
- Automated workflows.
- Dashboard.
- Deployment.
- Problems encountered and actual solutions.
- Known limitations.
- Future improvements.

Include measured results, actual screenshots where available, architecture diagrams and reproducible execution instructions.

Do not invent findings, metrics or successful deployment results.

Ensure the README prominently includes the public dashboard URL once deployed.

Create an internship interview preparation document explaining the important technical concepts and decisions used throughout the project.

## 25. Requirement traceability and final audit

Create a complete requirement-to-implementation traceability matrix.

For every original 10Pearls requirement, record:

- Requirement description.
- Implementation file.
- Test coverage.
- Verification evidence.
- Current status.
- Remaining blocker, if any.

Use clear status categories:

- Implemented and verified.
- Implemented locally.
- Implemented but external verification pending.
- Deferred due to trial restrictions.
- Blocked by required user authorization.
- Not implemented.

Before declaring completion, audit the entire repository against the original assignment.

Verify that the GitHub repository contains everything needed for the final submission.

The final submission is the GitHub repository URL only. The repository README must contain the publicly accessible dashboard URL and link to the complete project report.

## 26. When you may involve me

Only interrupt development when genuinely necessary for:

- Account creation or authorization.
- Email verification.
- CAPTCHA or OTP.
- Secure local API credential entry.
- External permissions.
- Trial activation.
- Paid services, which are prohibited unless explicitly authorized.
- Git commit or push approval.
- Public deployment approval.
- A destructive or irreversible operation.
- A major product decision that cannot reasonably be resolved from the existing requirements.

Never ask me to perform routine coding tasks you can implement yourself.

Never request credentials through chat.

If one service is blocked, continue working on independent tasks instead of stopping the entire project.

## 27. Execution order

Proceed through the following phases automatically:

Phase 1: Audit existing implementation and verify current status.

Phase 2: Resolve historical predictor availability and establish leakage-safe training datasets.

Phase 3: Complete and verify feature pipelines.

Phase 4: Implement Hopsworks integration and local development adapters where necessary.

Phase 5: Train and evaluate SARIMAX, Random Forest and LSTM models.

Phase 6: Implement model selection and Model Registry.

Phase 7: Implement all four LangGraph agents and persistent state.

Phase 8: Implement alert rules, Groq integration and LLM fallbacks.

Phase 9: Implement forecast logging, drift detection and explainable AI.

Phase 10: Develop the complete professional Streamlit dashboard.

Phase 11: Implement GitHub Actions automation.

Phase 12: Perform comprehensive local and integration testing.

Phase 13: Prepare cloud deployment.

Phase 14: Complete project documentation and internship interview preparation.

Phase 15: Perform the final assignment compliance audit.

Phase 16: Resolve remaining authorized external integrations and deployment when credentials and trial approvals are available.

Do not stop between phases unless a genuine blocker prevents further authorized work.

## 28. Completion report

When authorized development work has been exhausted, provide:

1. Overall project completion status.
2. Implemented functionality.
3. Files created and modified.
4. Historical data and feature statistics.
5. Actual model performance.
6. Agent implementation status.
7. Dashboard status.
8. Automation status.
9. Hopsworks verification status.
10. Live API authentication status.
11. Exact automated test results.
12. End-to-end verification results.
13. Security verification.
14. Remaining manual actions.
15. Deferred trial-dependent tasks.
16. Git commit and push readiness.
17. Public dashboard deployment status.
18. Final requirement compliance matrix.

Clearly identify incomplete and unverified requirements.

Do not describe the project as submission-ready if mandatory integrations, real deployment or critical tests remain pending.

## START NOW

Inspect the existing AgentWeather workspace and begin implementing the remaining requirements.

Prioritize resolving the historical predictor blocker.

Do not respond with only a roadmap.

Execute actual development work, verify each milestone, maintain persistent checkpoints and continue through every feasible phase without requiring additional routine prompts.

Your objective is to deliver the most complete, reliable, scientifically valid and professional AgentWeather internship project possible within the authorized free development environment.