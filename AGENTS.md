# AgentWeather development instructions

Read `MASTER_PROMPT.md` for the full development brief and `DEVELOPMENT_STATUS.md` for the last verified checkpoint. Update the checkpoint after each significant implementation or validation change. Track local verification, external acceptance, blockers, and the next executable task.

- Read PROJECT_REQUIREMENTS.md and IMPLEMENTATION_PLAN.md before changing behavior. Keep the existing package layout and complete one verified phase at a time. Record assumptions and explain technical tradeoffs in the project report.
- Use Python 3.11 as the initial compatibility target. Use an isolated environment, record tested dependencies, and verify installs on local Windows and the Linux CI runner. Keep importable business logic in src/, runnable entry points in pipelines/, and presentation in dashboard/.
- Keep secrets in the ignored .env file locally and in provider secret stores in deployment. Keep .env.example free of credentials. Redact tokens, authorization headers, and credential-bearing URLs from logs, fixtures and reports. Never commit local environments or generated datasets and model artifacts.
- Verify provider coverage, attribution, retention and permitted use before collecting or publishing data. Prefer free-tier options that meet assignment requirements. Record timestamps, units, provenance and whether inputs are observations, forecasts or modeled estimates.
- Keep the project development budget at PKR 0. Before configuring any external provider or enabling live schedules, verify its current official pricing, actual account offer, quotas and overage behavior. Update [the service cost report](reports/service_costs.md) and distinguish ongoing free access, timed trials, promotional credits and paid subscriptions.
- Use only sufficient ongoing free tiers by default. Never start a time-limited trial without explicit user approval. Do not enter a payment card, turn on automatic billing, activate paid subscriptions or consume promotional credits unnecessarily. Defer live activation when the only offer is timed, credit-backed, paid or cannot be verified to stay within the budget.
- For deferred providers, complete integration code, configuration, reusable clients and mocked tests and continue independent work with local data or development adapters. Revisit trial-only activation near submission with explicit approval. Verify every mandatory provider before submission.
- Store time in UTC and display it in Asia/Karachi. Build point-in-time features from data available at forecast issuance. Fit preprocessing on training folds, use chronological walk-forward validation with horizon-aware cutoffs, and keep the final holdout separate from model selection.
- Preserve forecast initialization, provider issue, actual retrieval, valid time and availability evidence as distinct fields. Treat estimated archive availability as a labeled offline reconstruction. Exclude retrospective hindcasts from operational-origin cohorts. A future-valid value may enter predictors only as a forecast from an eligible run. Live rows must obey the actual capture cutoff.
- Compare all models with a seasonal naive baseline on the same targets, forecast origins and horizons. Version datasets, feature definitions, configuration and artifacts. Report only measured results from real data. Mock provider responses for tests and label them as test fixtures.
- Test each implemented component with Pytest. Include failure cases and leakage checks. Keep routine CI independent of credentials and use explicit integration tests for live services. Make scheduled writes idempotent and log freshness, failures and model versions.
- Keep forecast values and alert rules deterministic. Ground Groq summaries in validated forecasts and provide a deterministic fallback. Review threshold units and sources before enabling public alerts.
- Keep station observations, provider current estimates, forecasts and reanalysis distinguishable end to end. Preserve nulls and source timestamps before feature processing. Never average incompatible AQI scales or store or redistribute restricted provider data.
- Keep the requirement-to-implementation checklist current. Treat the supplied assignment as the official scope and label design decisions and assumptions as such. Complete only the phase the user authorizes.
- Preserve existing user changes, including staged work. Never rewrite Git history, discard work, commit or push without explicit user approval.

## Frontend design system

- Read [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) before implementing or modifying any frontend component. All UI changes must comply with it.
- Reuse centralized design tokens and existing reusable components for typography, colors, spacing, border radius and component styling. Every new table and chart must use the shared styles.
- Never introduce arbitrary colors, typography, spacing, border radii or component styles. Never create a table or chart with styling that conflicts with the design system.
- When a new design pattern is needed, update DESIGN_SYSTEM.md and the centralized styling resources first.
- Review visual consistency across every affected tab and verify responsive layout and accessibility.
- For each affected control, check the boundary and focus contrast against adjacent surfaces. Record browser-based viewport and keyboard checks separately from automated dashboard test results.
- Preserve existing functionality and scientific data accuracy. Run the dashboard tests after every frontend change.
