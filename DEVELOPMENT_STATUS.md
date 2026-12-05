# AgentWeather development checkpoint

Updated December 5, 2026. The [independent final audit](reports/final_project_audit.md) verified 15 of 32 assignment items. The other items are partial, pending external verification, or deferred for authorization.

## Repository release checkpoint

- Reviewed the implementation, notebooks, design system and all GitHub Actions workflows for the authorized `main` release. The removed files were placeholder dashboard pages, logger and utility modules. The maintained files include their replacements.
- Ran the full Python 3.11.9 suite before release. **112 passed in 54.67 s**. Dependency checks passed. The running local Streamlit server answered its health endpoint. AppTest rendered seven tabs, six metric cards and five filter changes with the shared theme and 216 saved values for hours 1–24.
- Scanned the proposed repository for credential patterns and excluded files. The executed notebook outputs contain summaries and plots of permitted modeled references. Raw inputs, generated local data and model files stay outside Git.
- Hourly and training jobs require the `main` branch, both readiness flags and Hopsworks host and project settings. A secret-presence check stops an incorrectly enabled job before checkout, installation or provider calls. Hosted job execution, cloud acceptance and public deployment remain separate milestones.

## Final improvement checkpoint

- Recalculated the same 32-check audit at **46.9% (15 PASS, 3 partial, 9 external, 5 deferred)**. The partial items gained local evidence and retain their outstanding acceptance conditions.
- Fitted and scored an IFS numerical benchmark with 694 unchanged holdout origins and separate pre-test rain calibration and threshold selection. Added exact retrospective and as-of previous-day scores. No compatible prior day values were timely in either holdout. Raw IFS improved matched test temperature RMSE, while the validation-selected LSTM rain classifier recalled 2.67% of wet hours on the IFS test. The serving registry was preserved.
- Verified the hourly collector's scheduled 13:50 PKT run and one manual live shadow issue. The manual run at 14:17 PKT saved 24 weather rows, 24 CAMS rows and 24 IFS shadow horizons before the 15:00 PKT origin.
- Verified fresh local ingestion, 216 forecast values, two grouped advisories covering 28 advisory-hours, four agent decisions, one report and idempotent replay. Added alert severity updates, missed-hour logging and retraining protection. Mature operational drift remains unmeasured.
- Final suite **109 passed in 34.96 s**. An isolated shallow clone with the proposed source changes and no generated data or credentials passed **109 tests in 33.22 s** using the existing interpreter. Actionlint 1.7.12 passed locally. GitHub's six historical failures all had zero runnable jobs, and both historical commits had placeholder workflow definitions.
- Next acceptance steps are the Free Hopsworks account and required keyed API checks, hosted Linux and workflow acceptance, and a verified public Streamlit URL. See the [deployment runbook](reports/deployment.md).

## Dashboard design-system checkpoint

- [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) defines the navy theme, semantic and weather palettes, typography, spacing, controls, charts, tables, and accessibility rules. AGENTS.md requires it for later frontend changes.
- The seven dashboard tabs share the native Streamlit theme, stylesheet, cards, tables, and Plotly helpers. Historical analysis uses the existing data exports and retains downloads of the original plots.
- The design system includes navy dropdown menus, one shared control radius, accessible data-grid names, higher-contrast interactive borders, and visible focus on scrollable tabs and sliders. Dashboard tests passed **5 in 15.20 s** and the complete regression suite passed **112 in 55.55 s**. The loopback preview at `http://127.0.0.1:8504` answered its health endpoint. AppTest exercised all seven tabs and nine filter changes with 216 saved forecast values across 24 horizons. The in-app browser host was unavailable, and Windows browser automation could not verify the current URL. Visual viewport and manual keyboard checks remain open.
- The scheduled collector also ran at 14:50 PKT with exit code 0 and recorded all three source groups, including 24 shadow horizons. The production-readiness score is unchanged.

## Independent audit results

- Rebuilt the 1,456 cached historical source-days. Refit all three model families and the daily profile as version `20261205T081642122663Z`. The wider chronological training span stabilized the SARIMAX annual terms. The full test used 2,597 complete forecast origins.
- Fixed the cloud training read to use labeled Feature View data, scoped workflow permissions, made drift requests retryable, and persisted the advisory snapshot for each issue.
- The isolated fresh run stored 48 live Open-Meteo rows and a 357-column feature row. It produced 216 checked forecasts, 28 unique rule advisories, one fallback report and four agent decisions. Prospective drift had insufficient mature samples.
- The final suite passed 102 tests in 28.19 seconds. The audited dashboard answered its loopback health endpoint and passed AppTest for all seven tabs. Browser visual inspection remains pending.
- The operational model remains calendar-only. Rain recall remains weak. Hopsworks, keyed APIs, hosted workflows and the public URL are the remaining acceptance gates.

## Prior development checkpoint

- Backfilled 34,944 permitted provider rows across 17,472 UTC hours. Kept ERA5 and CAMS provenance and the licensed, durable prospective collector.
- Retained 357 engineered historical predictors and all ten reference targets. The original numeric point-in-time replay has zero eligible historical rows. Prepared a separate IFS weather cohort (4,685 purged origins) and a calendar-only reference cohort.
- Trained or fitted all four benchmark families on identical leakage-purged samples. Saved registry version `20261205T074809159215Z`, metrics, positive-class coverage, SHAP and executed notebook 04.
- Loaded fitted artifacts and ran the full LangGraph twice for the 08:00 UTC issue on December 5. Persisted 216 unique forecast rows, nine rule alerts, one report with deterministic fallback and four unique agent decisions.
- Live Open-Meteo diagnostics passed for all four endpoints. The 09:00 UTC hourly run wrote real raw captures, a complete 357-column feature contract, and 216 forecast rows at 24 horizons. The Windows snapshot task reported result code 0.
- Rendered all seven Streamlit dashboard tabs against the local ledger. Prepared gated CI, hourly ingestion and forecasts, daily training and drift dispatch workflows.
- Ran 91 tests on Python 3.11.9. The final suite finished with 91 passed in 26.78 seconds. The live calendar reference passed the new training-grid validation.
- Preserved the existing worktree. Changes remain local and unstaged.

## Decisions and limitations

- Run the same 18 calendar inputs for all four benchmark families and for local serving. Exclude retrospective ERA5/CAMS revisions from predictors. Keep the IFS weather benchmark separate.
- Promote only on common validation rows. The first test week was dry. On the expanded 2,597-origin holdout, the forest scored 0.110012 Brier with zero wet-case recall at the 0.5 threshold. Rain calibration, a daily baseline with eligible lagged observations and a stable seasonal statistical specification need work before operational use.
- Treat the local alerts as forecast rule signals. Observation-based accuracy, alert skill, prospective drift, external LLM latency and provider permissions await verification.

## External blockers and next executable work

1. Verify ongoing free Hopsworks availability for the account. Authorize project access and populate only the ignored local environment. Run diagnostics, scoped write and registry round-trip acceptance before enabling workflows.
2. Set optional keyed provider credentials locally as available. Verify OpenWeather, transient AQICN and one minimal Groq completion. Continue the local collector while credentials and permissions are pending.
3. After separate Git and deployment authorization, review and commit logical changes, verify hosted CI and cron on the actual free plan, deploy Streamlit, and add its verified public URL. Submit the repository URL once the [verification matrix](reports/assignment_traceability.md) is satisfied.

See the [deployment runbook](reports/deployment.md), [project report](reports/project_report.md) and [service costs](reports/service_costs.md). Any trial requires separate approval.
