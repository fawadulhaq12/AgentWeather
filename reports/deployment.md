# Deployment preparation

## Before cloud use

Confirm ongoing Free plans and GitHub standard-runner billing controls in the service cost report. Obtain Hopsworks project access and scoped credentials. Keep the local and deployed environment values in ignored files or provider secrets. Keyed OpenWeather, AQICN and Groq are separate integration checks. Never persist AQICN feed samples without applicable permission.

1. Run the per-provider diagnostics from the README. Verify Hopsworks Feature Store and Model Registry reads and small authorized writes.
2. From the workspace, run `python -m pipelines.cloud_pipeline seed` after verifying the project has capacity for the permitted reference data, Feature View and daily public aggregates. Execute an authorized `python -m pipelines.cloud_pipeline train`, then `python -m pipelines.cloud_pipeline hourly`. Verify the labeled Feature View dataset and registry lineage, then verify raw captures, operational and issued feature groups, selected model download, forecasts and agent tables. Daily training currently refits from the seeded reference snapshot. Extending that snapshot requires new mature labels and a new purged split. Use `python -m pipelines.cloud_pipeline hourly --local` for the same local pipeline without Hopsworks.
3. Set `AGENTWEATHER_FREE_RUNNERS_CONFIRMED=true` to enable CI once standard-runner eligibility is confirmed. Configure repository variables `HOPSWORKS_HOST` and `HOPSWORKS_PROJECT`, repository secret `HOPSWORKS_API_KEY`, and the corresponding keyed provider secrets. Set `AGENTWEATHER_CLOUD_READY=true` after cloud acceptance. Hourly and training jobs require both flags, the Hopsworks connection settings, and the `main` branch. A missing key stops the job before checkout or dependency installation. Reports have a deterministic fallback when Groq is unavailable. Run CI and a manual workflow dispatch before relying on schedules.
4. Create a Streamlit Community Cloud app with entry point `dashboard/app.py` and Python 3.11 after deployment approval. Configure top-level Streamlit secrets `HOPSWORKS_API_KEY`, `HOPSWORKS_PROJECT`, `HOPSWORKS_HOST` and `AGENTWEATHER_DASHBOARD_CLOUD = "true"`. Use a read-only project identity. The dashboard reads cached records and the pipelines write them.
5. Verify the public URL in a signed-out session, including a sleeping app restart and stale and empty states. Record the verified URL in the README. Public deployment is pending.

Standard Linux CI has passed. Hosted acceptance requires runs against the configured cloud services and evidence that state persists across independent workflow invocations.

## Hopsworks acceptance evidence

Use an ongoing Free project with enough capacity and a scoped identity. Keep the cloud-readiness variable unset while collecting this evidence. Start with `python -m src.ingestion.diagnostics hopsworks` for login and metadata access. A successful read-only probe does not establish write access.

| Acceptance check | Evidence after authorization |
| --- | --- |
| Feature groups and inserts | From the documented seed and hourly commands, verify permitted raw forecast groups and the operational and issue-time feature groups. Read rows back and compare city, source, recorded UTC time and keys. |
| Feature View and labels | Read a small labeled slice from the seeded `calendar_reference` Feature View. Verify exact horizons, feature and label separation, and chronological cutoffs. |
| Registry registration and download | Run the authorized training smoke, then download the registered version into a separate empty local registry cache. Compare artifact version and lineage and load a prediction. |
| Forecast Ledger and persistent state | Reopen the project independently and check the same issue's 24 leads across the nine series, timestamps and identifiers. Replay that issue and verify deduplication and retained reference fields. |
| Agent and monitoring records | Read back the agent decisions, report and LLM status, drift and failure groups. A controlled test event should be labeled as a test. Inspect the returned status, provenance and access controls without exposing secrets or persisting restricted AQICN values. |

No live Feature Store or Model Registry write/read acceptance has run against the current local configuration. Use the local adapters until the Free account and key are authorized.

## Operational recovery

For account setup and per-provider checks, use [ingestion diagnostics](../README.md#ingestion-diagnostics). Confirm free allowances and a successful manual run before enabling cloud schedules. When a schedule misses an issue, the next run records the gap and resumes at a new origin with actual captures. Prior forecasts remain available and mature reference reads are retried. Inspect the ledger and dispatch log before repeating a failed GitHub job.
