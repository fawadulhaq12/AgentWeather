# AgentWeather interview preparation

## What problem does it solve?

AgentWeather generates an hourly Islamabad outlook for the next 24 hours across temperature, precipitation and rain probability, humidity, UV, wind and AQI. It separates numerical prediction, deterministic alert decisions and report wording.

## Why use exact forecast origins?

The label at horizon 24 is the value at issue time plus 24 hours. A weather forecast valid in the future is an eligible predictor only when it comes from a timely issued and captured forecast. A future observed measurement is never a predictor. Model initialization, actual receipt and estimated availability are separate clocks.

## Why keep two benchmark designs?

The calendar design works for every target without consulting any weather observation. The IFS weather design adds run-conditioned exogenous forecasts with an 18-hour offline guard. The archive samples before the operational 50r1 boundary are hindcasts, and AQI and UV lack equivalent run-level predictors. The local collector records actual receipt for future evaluation.

## How did you compare models?

Use time-ordered train, validation and test origins with 24-hour target purges. Fit scaling only on training data, tune against validation and score the locked test separately. Frozen daily values provide a baseline when recent reference labels are unavailable. Random Forest leaf averages act as an uncalibrated rain-occurrence probability, while LSTM reads a known-ahead hourly calendar sequence. SARIMAX can represent correlation in the fitted residuals and deterministic seasonality through Fourier regressors. Evaluate probability by Brier score, direction by wrapped angular error, and scalar values by MAE, RMSE and R². Undefined R² stays missing.

## How does deployment differ from a notebook?

The graph loads active versioned artifacts, predicts and records numerical values, evaluates fixed alert rules, generates a grounded report and checks drift. Hopsworks persists operational artifacts across runners. Local Parquet implements the same table interface for offline development. A public Streamlit view reads stored data. GitHub Actions only starts once authorized zero-cost gates and cloud prerequisites are in place.

## What are the most important limitations?

The available ERA5 and CAMS labels are modeled references. Their scores measure agreement with those products. Live skill and independent station accuracy remain separate checks. A SHAP value measures contribution to one model prediction, not physical causation. Missing reference matches and inadequate samples need explicit status, and report wording must never fabricate forecasts.
