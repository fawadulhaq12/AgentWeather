# Architecture and engineering trade-offs

## System scope

AgentWeather generates an hourly Islamabad outlook for the next 24 hours across temperature, precipitation and rain probability, humidity, UV, wind and AQI. It separates numerical prediction, deterministic alert decisions and report wording.

## Point-in-time feature contract

The label at horizon 24 is the value at issue time plus 24 hours. A weather forecast valid in the future is an eligible predictor only when it comes from a timely issued and captured forecast. A future observed measurement is never a predictor. Model initialization, actual receipt and estimated availability are separate clocks.

## Calendar and IFS benchmarks

The calendar design works for every target without consulting any weather observation. The IFS weather design adds run-conditioned exogenous forecasts with an 18-hour offline guard. The archive samples before the operational 50r1 boundary are hindcasts, and AQI and UV lack equivalent run-level predictors. The local collector records actual receipt for future evaluation.

## Model comparison

Time-ordered training, validation and test origins are separated by 24-hour target purges. Scaling is fitted on training data, tuning uses validation, and the locked test is scored separately. Frozen daily values provide a baseline when recent reference labels are unavailable. Random Forest leaf averages provide an uncalibrated rain-occurrence probability, while LSTM reads a known-ahead hourly calendar sequence. SARIMAX can represent residual autocorrelation and seasonality through Fourier regressors. The evaluation uses Brier score for probability, wrapped angular error for wind direction, and MAE, RMSE and R² for scalar targets. Undefined R² stays missing.

## Inference and deployment

The graph loads active versioned artifacts, records forecasts, evaluates alert rules, generates a grounded report and checks drift. Local Parquet implements the table interface. The cloud adapter targets Hopsworks for persistence across runners. The Streamlit dashboard reads stored results. Hosted cloud processing and the public deployment remain pending.

## Interpretation and limits

The available ERA5 and CAMS labels are modeled references. Their scores measure agreement with those products. Live skill and independent station accuracy remain separate checks. A SHAP value measures contribution to one model prediction, not physical causation. Missing reference matches and inadequate samples need explicit status, and report wording must never fabricate forecasts.
