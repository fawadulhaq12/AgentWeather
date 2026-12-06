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

Run `python -m pipelines.cloud_acceptance --source-artifacts <artifact-directory>` to check the local training sample and active model bundles before connecting. For live acceptance, add `--project-id` with the intended numeric project ID and `--confirm-free-project` after confirming ongoing free account access and sufficient storage. The command checks the connected project ID, writes a 48-row sample to `agentweather_readiness_calendar` version 1, and verifies retrieval from that group and `agentweather_readiness_calendar_view` version 1. This sample stays separate from the production training cohort.

After the sample passes, add `--restore-models` to register the existing approved serving bundles, download them into an empty cache, and compare numerical predictions across the saved families. The command restores the existing local serving pointers only after the comparison passes and stops if the cloud ledger already has a different active policy.

In [GitHub Actions settings](https://github.com/fawadulhaq12/AgentWeather/settings/secrets/actions), configure repository secrets `HOPSWORKS_API_KEY`, `OPENWEATHER_API_KEY`, `AQICN_API_KEY`, and `GROQ_API_KEY`. Configure `HOPSWORKS_PROJECT`, `HOPSWORKS_HOST`, and optionally `GROQ_MODEL` under Variables. Routine tests use `AGENTWEATHER_FREE_RUNNERS_CONFIRMED` and require no provider secrets. Configure `AGENTWEATHER_CLOUD_READY` only after live acceptance and explicit authorization to activate the cloud schedules.

| Acceptance check | Evidence after authorization |
| --- | --- |
| Feature groups and inserts | From the documented seed and hourly commands, verify permitted raw forecast groups and the operational and issue-time feature groups. Read rows back and compare city, source, recorded UTC time and keys. |
| Feature View and labels | Read a small labeled slice from the seeded `calendar_reference` Feature View. Verify exact horizons, feature and label separation, and chronological cutoffs. |
| Registry registration and download | Run the authorized training smoke, then download the registered version into a separate empty local registry cache. Compare artifact version and lineage and load a prediction. |
| Forecast Ledger and persistent state | Reopen the project independently and check the same issue's 24 leads across the nine series, timestamps and identifiers. Replay that issue and verify deduplication and retained reference fields. |
| Agent and monitoring records | Read back the agent decisions, report and LLM status, drift and failure groups. A controlled test event should be labeled as a test. Inspect the returned status, provenance and access controls without exposing secrets or persisting restricted AQICN values. |

Project authentication, Feature Store and Model Registry metadata, and all seven dashboard tabs in the authenticated empty-store state have passed. The project metadata API did not expose the billing plan or available storage. Cloud writes and downloads require confirmation of the ongoing Free plan and capacity. Existing local artifacts remain available for development and testing.

## Operational recovery

For account setup and per-provider checks, use [ingestion diagnostics](../README.md#ingestion-diagnostics). Confirm free allowances and a successful manual run before enabling cloud schedules. When a schedule misses an issue, the next run records the gap and resumes at a new origin with actual captures. Prior forecasts remain available and mature reference reads are retried. Inspect the ledger and dispatch log before repeating a failed GitHub job.
